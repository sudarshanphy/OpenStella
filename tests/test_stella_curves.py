"""Check binary layout, live-copy truncation, and the solver's unit conversion."""
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np

from plot_stella_curves import curve_quantities, read_crv


class CurveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "model.crv"

    def record(self, order="<"):
        # Known physical values: 2 observer days, 6000 K, 3.86e33 erg/s.
        payload = struct.pack(order + "i8f", 1, 2., 6., 1., 0., 4.75, 0., 0., 0.)
        marker = struct.pack(order + "i", len(payload))
        return marker + payload + marker

    def test_both_byte_orders_and_multiple_records(self):
        for order in ("<", ">"):
            with self.subTest(order=order):
                self.path.write_bytes(self.record(order) * 2)
                data = read_crv(self.path)
                self.assertEqual(data.shape, (2, 8))
                time, temperature, luminosity = curve_quantities(data)
                np.testing.assert_equal(time, [2., 2.])
                np.testing.assert_equal(temperature, [6000., 6000.])
                np.testing.assert_allclose(luminosity, [3.86e33, 3.86e33])

    def test_incomplete_final_record_keeps_saved_points(self):
        for tail in (self.record()[:2], self.record()[:-2]):
            self.path.write_bytes(self.record() + tail)
            with self.assertWarnsRegex(UserWarning, "incomplete final record"):
                self.assertEqual(read_crv(self.path).shape, (1, 8))

    def test_corrupt_record_is_rejected(self):
        self.path.write_bytes(self.record()[:-4] + struct.pack("<i", 4))
        with self.assertRaisesRegex(ValueError, "mismatched record markers"):
            read_crv(self.path)
        record = bytearray(self.record())
        struct.pack_into("<i", record, 4, 2)
        self.path.write_bytes(record)
        with self.assertRaisesRegex(ValueError, "invalid saved-point count"):
            read_crv(self.path)

    def test_empty_file_has_actionable_error(self):
        self.path.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "copy again later"):
            read_crv(self.path)


if __name__ == "__main__":
    unittest.main()
