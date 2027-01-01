"""Checkpoint corruption and continuation-output regression checks."""
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest import mock

import restart_stella
from tools import stella_restart as restart


class RestartTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def write_records(self, path, payloads):
        with path.open("wb") as stream:
            for payload in payloads:
                marker = struct.pack("<i", len(payload))
                stream.write(marker + payload + marker)

    def test_truncated_payload_or_marker_is_rejected(self):
        path = self.root / "test.prf"
        for content in (b"\x04", struct.pack("<i", 8) + b"short",
                        struct.pack("<i", 4) + b"abcd" + struct.pack("<i", 3)):
            with self.subTest(content=content):
                path.write_bytes(content)
                with self.assertRaisesRegex(ValueError, "Truncated|Mismatched"):
                    list(restart.records(path))

    def checkpoint_set(self):
        # A small instance of the field sequence in src/stradio.trf.
        nz, nf, mf = 12, 40, 70
        header = struct.pack("<d7i", 1., 10, 0, nz, 1, 0, nz, nf)
        regimes = struct.pack(f"<{nz}i", *([3] * nz))
        units = [1.] * 25
        units[13] = 1000.
        static = struct.pack(f"<{25 + 2*nz + 4 + 15*nz}d",
                             *(units + [1.] * (2*nz + 4 + 15*nz)))
        state = struct.pack(f"<{3*nz}d", *range(1, nz + 1), *([0.] * nz), *([1.] * nz))
        continued = bytes(4 * (15 + nf + nf*nz) + 8 * (18 + 5 + 3 + nf + 1 + 2*nf + mf + 7))
        prf = header + regimes + static + state + continued
        crv = struct.pack("<i8f", 1, .01, *([1.] * 7))
        dep = struct.pack("<id", 1, 1.)
        flx = struct.pack(f"<ifi{mf}d", 1, .01, nf, *([1.] * mf))
        folder = self.root / "run/strad"
        folder.mkdir(parents=True)
        for ext, payload in zip(("prf", "crv", "dep", "flx"), (prf, crv, dep, flx)):
            self.write_records(folder / f"model.{ext}", [payload])
        return {"zones": nz, "frequency_groups": nf, "observer_frequency_capacity": mf}

    def test_checkpoint_time_comes_from_saved_unit_and_step(self):
        setup = self.checkpoint_set()
        checkpoint = restart.inspect_checkpoints(self.root, "model", setup)
        self.assertEqual(checkpoint, {"step": 10, "time_seconds": 1000., "zones": 12, "records": 1})
        with self.assertRaisesRegex(ValueError, "layout"):
            restart.inspect_checkpoints(self.root, "model", {**setup, "zones": 13})

    def test_unpaired_save_is_rejected(self):
        setup = self.checkpoint_set()
        path = self.root / "run/strad/model.prf"
        with path.open("ab") as stream:
            stream.write(path.read_bytes())
        with self.assertRaisesRegex(ValueError, "record counts"):
            restart.inspect_checkpoints(self.root, "model", setup)

    def test_mixed_curve_and_flux_times_are_rejected(self):
        setup = self.checkpoint_set()
        path = self.root / "run/strad/model.flx"
        payload, = restart.records(path)
        payload = bytearray(payload)
        struct.pack_into("<f", payload, 4, .02)
        self.write_records(path, [payload])
        with self.assertRaisesRegex(ValueError, "do not match"):
            restart.inspect_checkpoints(self.root, "model", setup)

    def test_restart_skips_past_times_instead_of_extrapolating_backward(self):
        path = self.root / "model.dat"
        path.write_text("NTO then DATA TO\n4\n0.01\n0.05\n0.1\n1.0\ntrailing\n")
        restart.skip_old_outputs(path, .05 * 86400, 2 * 86400)
        self.assertEqual(path.read_text().splitlines()[-1], "trailing")
        lines = path.read_text().splitlines()
        self.assertEqual(int(lines[1]), 2)
        self.assertEqual(list(map(float, lines[2:4])), [.1, 1.])
        restart.skip_old_outputs(path, 1.1 * 86400, 2 * 86400)
        self.assertEqual(float(path.read_text().splitlines()[2]), 2.)

    def test_unrecorded_run_is_not_copied(self):
        destination = self.root / "new"
        with self.assertRaisesRegex(ValueError, "stopped run"):
            restart.prepare_restart({**restart_stella.SETTINGS, "source_dir": str(self.root),
                                     "output_dir": str(destination)})
        self.assertFalse(destination.exists())

    def test_staging_preserves_source_and_uses_its_executable(self):
        setup = self.checkpoint_set()
        setup["fixed_form_flags"] = restart.workflow.engine.FIXED
        (self.root / "setup.json").write_text(json.dumps(setup))
        (self.root / "run_status.json").write_text('{}')
        folder = self.root / "run/strad"
        (folder / "model.dat").write_text(
            "abs(NSTA)\n-2000 -1 0 2\nNSTMAX\n10 11 100 -10 10\n"
            "THRMAT\n1e-30 1 F T T F\nNTO then DATA TO\n2\n0.01\n1.0\n")
        (folder / "xstella6y12m.exe").write_bytes(b"source binary STELLA_RESTART_IO_V1")
        destination = self.root / "new"
        run = restart.workflow.Run(mock.Mock(model="model"), destination, {}, {}, 2000., 40)
        original = {p.name: p.read_bytes() for p in folder.iterdir()}

        def stage(selected):
            import shutil
            shutil.copytree(folder, destination / "run/strad")

        with mock.patch.object(restart.workflow, "load_prepared_run", return_value=run) as load, \
             mock.patch.object(restart.workflow, "stage_run_files", side_effect=stage), \
             mock.patch.object(restart.workflow, "update_run_controls"):
            restart.prepare_restart({**restart_stella.SETTINGS, "source_dir": str(self.root),
                                     "output_dir": str(destination)})
        self.assertEqual(load.call_args.args[0]["build_dir"], str(self.root))
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, original)
        self.assertEqual((destination / "run/strad/xstella6y12m.exe").read_bytes(), b"source binary STELLA_RESTART_IO_V1")
        self.assertEqual(restart.workflow.dat_record(destination / "run/strad/model.dat", "abs(NSTA)")[:2], [-12., -1.])
        self.assertGreater(restart.workflow.dat_record(destination / "run/strad/model.dat", "NSTMAX")[1], 30)


if __name__ == "__main__":
    unittest.main()
