"""Fast regression checks; real Fortran smoke-test instructions are in the guide."""
import math
from pathlib import Path
import tempfile
import unittest

import run_stella as runner
from tools import run_stella_local as engine


class StellaRunnerTests(unittest.TestCase):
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
        audit = runner.inspect_inputs(self.stem)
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
            runner.inspect_inputs(self.stem)

    def test_no_decay_conserves_composition_and_stable_nickel(self):
        path = self.stem.with_suffix(".abn")
        before = [runner.numbers(line) for line in path.read_text().splitlines()]
        engine.zero_ni56(path)
        after = [runner.numbers(line) for line in path.read_text().splitlines()]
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
        self.assertEqual(runner.dat_record(path, "abs(NSTA)")[3], 300)

    def test_opacity_epochs_allow_old_flash_snapshot(self):
        initial = 5 * 86400
        first, last = runner.opacity_epochs(initial, 300 * 86400)
        self.assertGreater(first * 86400, initial)
        self.assertGreaterEqual(last, 300)
        epochs = [10**(math.log10(first) + (math.log10(last)-math.log10(first))*i/5) for i in range(6)]
        self.assertTrue(all(epoch * 86400 >= initial for epoch in epochs))

    def test_long_step_budget_does_not_enable_jacobian_debug_dumps(self):
        path = self.stem.with_suffix(".dat")
        engine.set_step_limit(path, 1000000)
        fields = runner.dat_record(path, "NSTMAX")
        self.assertEqual(fields[0], 1000000)
        self.assertGreater(fields[1], fields[0] + fields[4])

    def test_grid_metadata_reports_actual_frequency_dimension(self):
        grid = engine.grid_counts((engine.ROOT / "src/zoneSample.inc").read_text())
        self.assertEqual(grid["frequency_groups"], grid["frequency_base_alias"] + 4)
        self.assertEqual(grid["frequency_groups"], 100)
        self.assertEqual(grid["observer_frequency_capacity"], 130)
        self.assertEqual(grid["opacity_epochs"], 6)
        self.assertEqual(grid["opacity_temperature_points"], 14)


if __name__ == "__main__":
    unittest.main()
