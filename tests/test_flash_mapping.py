"""Check shared cuts and grouping without requiring yt or a FLASH checkpoint."""
import importlib.util
from pathlib import Path
import unittest

import numpy as np

path = Path(__file__).resolve().parents[1] / "z37_model/generate_input/flash_mapping.py"
spec = importlib.util.spec_from_file_location("flash_mapping", path)
mapping = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mapping)


class MappingTests(unittest.TestCase):
    def test_groups_cover_every_cell_once_including_short_tail(self):
        for count in (1, 8, 15):
            for keep in (0, count // 2, count):
                for factor in (1, 2, 3, count + 2):
                    blocks = mapping.make_blocks(count, factor, keep)
                    self.assertEqual([i for start, end in blocks for i in range(start, end)],
                                     list(range(count)))
                    self.assertEqual(blocks[:keep], [(i, i + 1) for i in range(keep)])
                    self.assertTrue(all(0 < end-start <= factor for start, end in blocks))

    def test_invalid_controls_are_rejected(self):
        for args in (["nan", "97", "2"], ["-1", "97", "2"],
                     ["100", "-1", "2"], ["100", "97", "0"],
                     ["100", "1.5", "2"], ["100"]):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                mapping.settings(args)
        with self.assertRaises(ValueError):
            mapping.make_blocks(5, 2, 6)

    def test_cut_is_strict_and_keeps_later_negative_velocities(self):
        r = np.arange(5, dtype=float) + .5
        dr, rho = np.ones(5), np.ones(5)
        v = np.array([0, 1e7, 1.1e7, -1e7, 2e7])
        start = mapping.select_start(r, dr, rho, v, 100)
        self.assertEqual(start, 2)
        self.assertEqual(v[start:].tolist(), [1.1e7, -1e7, 2e7])
        with self.assertRaisesRegex(ValueError, "No FLASH cell"):
            mapping.select_start(r, dr, rho, v, 200)
        with self.assertRaisesRegex(ValueError, "increasing radius"):
            mapping.select_start(r[::-1], dr, rho, v, 100)

    def test_names_encode_all_mapping_controls(self):
        a = mapping.settings(["100", "97", "2"])
        b = mapping.settings(["100", "98", "2"])
        self.assertNotEqual(a[3], b[3])
        self.assertIn("v100_k97_c2", a[3])


if __name__ == "__main__":
    unittest.main()
