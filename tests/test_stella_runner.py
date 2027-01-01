"""Fast regression checks; real Fortran smoke-test instructions are in the guide."""
import math
import contextlib
import io
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest import mock

import build_stella as builder
import run_stella as runner
from tools import stella_workflow as workflow
from tools import run_stella_local as engine


class StellaRunnerTests(unittest.TestCase):
    def test_long_profile_name_fits_fortran_driver_record(self):
        model = "z37_2575_0490_comb02_v100"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "strad.1"
            engine.write_stella_driver(path, model)
            record = path.read_text().splitlines()[1]
            self.assertLessEqual(len(record), 160)
            self.assertEqual(record[:160].split(),
                             [model, model + ".res", model, model, model + ".1"])
            with self.assertRaisesRegex(ValueError, "160-character"):
                engine.write_stella_driver(path, "x" * 40)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.stem = Path(self.temporary.name) / "test"
        hyd = ["332.246474 12 1.0 1.0e10 1.0e-8"]
        abn = []
        left = 1e10
        for i in range(1, 13):
            right = left + 1e9
            mass = 4 * math.pi / 3 * (right**3 - left**3) * 1e-8 / 1.989e33
            hyd.append(f"{i} {mass:.15e} {right:.15e} 1e-8 1e5 -1e4 1.0 0")
            row = [0.0] * 20
            row[0], row[4], row[17], row[18], row[19] = i, .7, .1, .05, .15
            abn.append(" ".join(map(str, row)))
            left = right
        self.stem.with_suffix(".hyd").write_text("\n".join(hyd) + "\n")
        self.stem.with_suffix(".abn").write_text("\n".join(abn) + "\n")
        source = engine.ROOT / "z37_model/generate_input/z37_2575_0490_comb02.dat"
        self.stem.with_suffix(".dat").write_text(source.read_text())

    def test_inward_velocity_is_valid_and_reported(self):
        audit = workflow.inspect_inputs(self.stem)
        self.assertEqual(audit["inward_zones"], 12)
        self.assertEqual(audit["hyd_start_seconds"], 332.246474)

    def test_nonphysical_shell_geometry_is_rejected(self):
        path = self.stem.with_suffix(".hyd")
        lines = path.read_text().splitlines()
        row = lines[2].split()
        row[2] = "1e9"
        lines[2] = " ".join(row)
        path.write_text("\n".join(lines) + "\n")
        with self.assertRaisesRegex(ValueError, "increasing radii"):
            workflow.inspect_inputs(self.stem)

    def test_no_decay_conserves_composition_and_stable_nickel(self):
        path = self.stem.with_suffix(".abn")
        before = [workflow.numbers(line) for line in path.read_text().splitlines()]
        engine.zero_ni56(path)
        after = [workflow.numbers(line) for line in path.read_text().splitlines()]
        for old, new in zip(before, after):
            self.assertEqual(new[19], 0)
            self.assertAlmostEqual(sum(new[4:]), sum(old[4:]), places=12)
            self.assertEqual(new[18], old[18])
            self.assertAlmostEqual(new[17], old[17] + old[19])

    def test_output_schedule_covers_three_hundred_days(self):
        path = self.stem.with_suffix(".dat")
        engine.edit_dat(path, "abs(NSTA)", {3: "300"})
        engine.extend_output_times(path, 300)
        lines = path.read_text().splitlines()
        i = next(i for i, line in enumerate(lines) if line.strip().startswith("NTO then"))
        count = int(lines[i + 1])
        times = list(map(float, lines[i + 2:i + 2 + count]))
        self.assertLessEqual(count, 80)
        self.assertEqual(times[-1], 300)
        self.assertEqual(times[:2], [.01, .05])
        self.assertTrue(all(a < b for a, b in zip(times, times[1:])))
        self.assertEqual(workflow.dat_record(path, "abs(NSTA)")[3], 300)

    def test_opacity_epochs_allow_old_flash_snapshot(self):
        initial = 5 * 86400
        first, last = workflow.opacity_epochs(initial, 300 * 86400)
        self.assertGreater(first * 86400, initial)
        self.assertGreaterEqual(last, 300)
        epochs = [10**(math.log10(first) + (math.log10(last)-math.log10(first))*i/5) for i in range(6)]
        self.assertTrue(all(epoch * 86400 >= initial for epoch in epochs))

    def test_long_step_budget_does_not_enable_jacobian_debug_dumps(self):
        path = self.stem.with_suffix(".dat")
        engine.set_step_limit(path, 1000000)
        fields = workflow.dat_record(path, "NSTMAX")
        self.assertEqual(fields[0], 1000000)
        self.assertGreater(fields[1], fields[0] + fields[4])

    def test_grid_metadata_reports_actual_frequency_dimension(self):
        grid = engine.grid_counts((engine.ROOT / "src/zoneSample.inc").read_text())
        self.assertEqual(grid["frequency_groups"], grid["frequency_base_alias"] + 4)
        self.assertEqual(grid["frequency_groups"], 100)
        self.assertEqual(grid["observer_frequency_capacity"], 130)
        self.assertEqual(grid["opacity_epochs"], 6)
        self.assertEqual(grid["opacity_temperature_points"], 14)

    def test_frequency_override_sets_transport_and_observer_dimensions(self):
        template = (engine.ROOT / "src/zoneSample.inc").read_text()
        for groups in (40, 60, 100, 200):
            with self.subTest(groups=groups):
                selected = engine.configure_frequency_grid(template, groups)
                grid = engine.grid_counts(selected)
                self.assertEqual(grid["frequency_groups"], groups)
                self.assertEqual(grid["frequency_base_alias"], groups - 4)
                self.assertEqual(grid["observer_frequency_capacity"], groups + 30)
                self.assertEqual(grid["opacity_epochs"], 6)
                self.assertIn("--        @Nfreq   196", selected)
        self.assertEqual(engine.configure_frequency_grid(template, None), template)

    def test_frequency_override_rejects_invalid_counts_and_ambiguous_template(self):
        template = (engine.ROOT / "src/zoneSample.inc").read_text()
        for groups in (0, 39, 201, 40.5, True):
            with self.subTest(groups=groups), self.assertRaisesRegex(ValueError, "40 through 200"):
                engine.configure_frequency_grid(template, groups)
        with self.assertRaisesRegex(ValueError, "one active @Nfreq"):
            engine.configure_frequency_grid(template + "\n @Nfreq 96\n", 40)

    def prepared(self):
        work = Path(self.temporary.name) / "prepared"
        for folder in ("src", "run/strad", "run/eve", "run/vladsf", "logs", "res"):
            (work / folder).mkdir(parents=True, exist_ok=True)
        grid = engine.configure_frequency_grid((engine.ROOT / "src/zoneSample.inc").read_text(), 40)
        (work / "src/zone.inc").write_text(grid)
        setup = {"model": "test", "frequency_groups": 40, "no_decay": True,
                 "hyd_start_seconds": 332.246474, "zones": 12,
                 "opacity_time_bounds_days": [1, 300], "input_dir": "/missing/original/inputs"}
        (work / "setup.json").write_text(json.dumps(setup))
        marker = {key: setup[key] for key in ("model", "frequency_groups", "opacity_time_bounds_days")}
        (work / "build_complete.json").write_text(json.dumps(marker))
        (work / "run/strad/test.dat").write_text(self.stem.with_suffix(".dat").read_text())
        for name in ("run/strad/xstella6y12m.exe", "run/strad/strad.1", "run/eve/test.mod", "run/eve/test.xni"):
            (work / name).write_bytes(b"prepared test fixture")
        for suffix in ("1", "2", "3", "4", "5", "6", "ab"):
            (work / "run/vladsf" / ("test." + suffix)).write_bytes(b"table fixture")
        (work / "logs/stella.log").write_text("")
        return work

    def test_builder_paths_use_code_root_for_inputs_and_launch_directory_for_output(self):
        output = Path.cwd() / "unused_settings_test_output"
        with mock.patch.object(workflow.shutil, "which", return_value="/usr/bin/tool"):
            run = workflow.configure_build(workflow.merge_settings(builder.SETTINGS,
                       {"frequency_groups": 100, "end_days": 300, "end_time_seconds": None}))
        self.assertEqual(run.args.input_dir, engine.ROOT / "z37_model/generate_input")
        self.assertEqual(run.work.parent, workflow.BUILD_ROOT)
        self.assertNotIn("output_dir", builder.SETTINGS)
        self.assertEqual(run.target_seconds, 300*86400)
        self.assertEqual(run.frequency_groups, 100)
        self.assertFalse(output.exists())

    def test_builder_rejects_invalid_settings_without_creating_output(self):
        output = Path(self.temporary.name) / "never_created"
        for invalid in ({"end_days": 0}, {"end_days": float("nan")}, {"no_decay": "False"},
                        {"end_time_seconds": 500}, {"opacity_skip": 1.5}, {"stage": "run"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                builder.main({"model_file": str(self.stem), **invalid})
        self.assertFalse(output.exists())

    def test_build_runs_preparation_through_tables_but_never_hydro(self):
        names = ["prepare_files", "compile_programs", "initialize_model",
                 "generate_opacity_tables", "finish_build"]
        tasks = mock.Mock()
        patches = {name: mock.Mock() for name in names}
        for name, function in patches.items():
            tasks.attach_mock(function, name)
        with mock.patch.object(workflow, "configure_build", return_value=mock.Mock()), \
             mock.patch.object(workflow, "print_summary"), \
             mock.patch.object(workflow, "run_hydrodynamics") as hydro, \
             mock.patch.multiple(workflow, **patches):
            self.assertEqual(builder.main(), 0)
        self.assertEqual([call[0] for call in tasks.mock_calls], names)
        hydro.assert_not_called()

    def test_failed_build_does_not_mark_ready(self):
        with mock.patch.object(workflow, "configure_build", return_value=mock.Mock()), \
             mock.patch.object(workflow, "print_summary"), \
             mock.patch.object(workflow, "prepare_files"), \
             mock.patch.object(workflow, "compile_programs", side_effect=ValueError("build failed")), \
             mock.patch.object(workflow, "finish_build") as finish:
            with self.assertRaisesRegex(ValueError, "build failed"):
                builder.main()
        finish.assert_not_called()

    def test_runner_reads_prepared_physics_without_original_inputs_or_compilers(self):
        work = self.prepared()
        for suffix in (".hyd", ".abn", ".dat"):
            self.stem.with_suffix(suffix).unlink()
        with mock.patch.object(workflow.shutil, "which", side_effect=AssertionError("compiler lookup")):
            run = workflow.load_prepared_run(workflow.merge_settings(runner.SETTINGS, {"build_dir": str(work), "output_dir": str(work.parent / "run"), "end_days": None, "end_time_seconds": None}))
        self.assertEqual(run.args.model, "test")
        self.assertEqual(run.frequency_groups, 40)
        self.assertEqual(run.target_seconds, 30*86400)
        self.assertTrue(run.args.no_decay)

    def test_runner_rejects_build_settings(self):
        with self.assertRaisesRegex(ValueError, "Unknown settings: frequency_groups"):
            runner.main({"frequency_groups": 40})

    def test_runner_requires_successful_build_and_complete_tables(self):
        work = self.prepared()
        (work / "run/vladsf/test.6").unlink()
        with self.assertRaisesRegex(SystemExit, "Missing or empty opacity table"):
            workflow.load_prepared_run(workflow.merge_settings(runner.SETTINGS, {"build_dir": str(work), "output_dir": str(work.parent / "run")}))
        (work / "build_complete.json").unlink()
        with self.assertRaisesRegex(ValueError, "finish build_stella.py first"):
            workflow.load_prepared_run(workflow.merge_settings(runner.SETTINGS, {"build_dir": str(work), "output_dir": str(work.parent / "run")}))

    def test_runner_rejects_changed_grid_and_excess_age_before_editing_dat(self):
        work = self.prepared()
        dat = work / "run/strad/test.dat"
        original = dat.read_text()
        with self.assertRaisesRegex(ValueError, "exceeds prepared opacity coverage"):
            workflow.load_prepared_run(workflow.merge_settings(runner.SETTINGS,
                                      {"build_dir": str(work), "output_dir": str(work.parent / "run"), "end_days": 301}))
        (work / "src/zone.inc").write_text((engine.ROOT / "src/zoneSample.inc").read_text())
        with self.assertRaisesRegex(ValueError, "differs from the completed build"):
            workflow.load_prepared_run(workflow.merge_settings(runner.SETTINGS, {"build_dir": str(work), "output_dir": str(work.parent / "run")}))
        self.assertEqual(dat.read_text(), original)

    def test_runner_never_calls_build_tasks_and_checks_completion(self):
        work = self.prepared()
        def evolve(args, destination, env):
            (destination / "logs/stella.log").write_text("")
            return {"exit_code": 0, "last_progress": [10,30*86400,1,1], "reason": "process_exit"}
        with mock.patch.object(engine, "prepare_files") as prepare, \
             mock.patch.object(engine, "compile_programs") as compile_code, \
             mock.patch.object(engine, "initialize_model") as eve, \
             mock.patch.object(engine, "opacity") as opacity, \
             mock.patch.object(engine, "evolve", side_effect=evolve), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(runner.main({"build_dir": str(work), "output_dir": str(work.parent / "run")}), 0)
        for task in (prepare, compile_code, eve, opacity):
            task.assert_not_called()
        destination=work.parent / "run"
        self.assertTrue(json.loads((destination / "run_status.json").read_text())["completed"])
        self.assertTrue((destination / "run_settings.json").exists())
        self.assertFalse((work / "run_status.json").exists())
        self.assertFalse((destination / "eve").exists())
        self.assertEqual(list((destination / "src").iterdir()), [destination / "src/zone.inc"])
        with self.assertRaisesRegex(ValueError, "Refusing to overwrite existing run directory"):
            runner.main({"build_dir": str(work), "output_dir": str(work.parent / "run")})

    def test_latest_build_selection_and_runtime_copies_are_independent(self):
        source=self.prepared()
        original=(source / "run/strad/test.dat").read_bytes()
        cache=Path(self.temporary.name) / "cache"
        cache.mkdir()
        (cache / "latest.json").write_text(json.dumps({"build_dir":str(source)}))
        with mock.patch.object(workflow,"BUILD_ROOT",cache):
            for name,days in (("run1",10),("run2",20)):
                run=workflow.load_prepared_run(workflow.merge_settings(runner.SETTINGS,
                      {"output_dir":str(source.parent/name),"end_days":days}))
                workflow.stage_run_files(run)
                workflow.update_run_controls(run)
                self.assertEqual(workflow.dat_record(run.work / "run/strad/test.dat","abs(NSTA)")[3],days)
                self.assertNotEqual((run.work / "run/strad/test.dat").stat().st_ino,
                                    (source / "run/strad/test.dat").stat().st_ino)
                self.assertFalse((run.work / "trefor").exists())
        self.assertEqual((source / "run/strad/test.dat").read_bytes(),original)

    def test_only_completed_build_is_published_as_latest(self):
        source=self.prepared()
        cache=Path(self.temporary.name) / "cache"
        args=mock.Mock(model="test",opacity_time_bounds=[1,300])
        build=workflow.Run(args,source,{}, {},300*86400,40)
        with mock.patch.object(workflow,"BUILD_ROOT",cache), contextlib.redirect_stdout(io.StringIO()):
            workflow.finish_build(build)
            selected=(cache/"latest.json").read_bytes()
            self.assertEqual(json.loads(selected)["build_dir"],str(source))
            (source / "run/vladsf/test.6").unlink()
            with self.assertRaises(SystemExit):
                workflow.finish_build(build)
            self.assertEqual((cache/"latest.json").read_bytes(),selected)

    def test_named_build_directory_and_existing_directory_guard(self):
        destination = Path(self.temporary.name) / "named_build"
        options = workflow.merge_settings(builder.SETTINGS,
                      {"model_file": str(self.stem), "build_dir": str(destination),
                       "opacity_skip": 4})
        with mock.patch.object(workflow.shutil, "which", return_value="/usr/bin/tool"):
            build = workflow.configure_build(options)
        self.assertEqual(build.work, destination)
        self.assertFalse(destination.exists())
        destination.mkdir()
        with self.assertRaisesRegex(ValueError, "already exists"):
            workflow.configure_build(options)

    def test_runtime_rejects_invalid_values(self):
        for invalid in ({"max_steps": 1.5}, {"small_dt_steps": 0}, {"stall_seconds": float("inf")},
                        {"end_days": 1, "end_time_seconds": 500}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                runner.main(invalid)

    def test_entry_points_reject_obsolete_cli(self):
        for filename in ("build_stella.py", "run_stella.py"):
            result = subprocess.run([sys.executable, str(engine.ROOT / filename), "--days", "300"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Edit SETTINGS", result.stderr)


if __name__ == "__main__":
    unittest.main()
