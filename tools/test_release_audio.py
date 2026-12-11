# SPDX-License-Identifier: GPL-3.0-only
from importlib.util import find_spec
import unittest

from sample_capture import RATE


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the audio comparison")
class ReleaseAudioTest(unittest.TestCase):
    def test_preserves_gate_error_after_transport_calibration(self):
        import numpy as np
        from release_audio import compare_release

        gate = RATE // 2
        signal = np.zeros((2 * RATE, 2))
        signal[:gate + RATE // 50] = 0.1
        shifted = np.pad(signal, ((500, 0), (0, 0)))
        report = compare_release(signal, shifted, gate, gate + 59)
        self.assertAlmostEqual(report["firmware_crossing_ms"] - report["hardware_crossing_ms"],
                               10, places=2)
        self.assertAlmostEqual(report["windows"][0]["error_db"][0], 1.7609, places=3)
        self.assertEqual(report["windows"][1]["error_db"], [None, None])

    def test_one_sided_tail_and_missing_sustain(self):
        import numpy as np
        from release_audio import compare_release

        silent = np.zeros((RATE, 2))
        tail = silent.copy()
        tail[-1, 1] = 0.4
        report = compare_release(silent, tail, RATE // 4, RATE // 4)
        self.assertIsNone(report["hardware_crossing_ms"])
        left, right = report["windows"][-1]["error_db"]
        self.assertIsNone(left)
        self.assertGreater(right, 1)
        with self.assertRaises(ValueError):
            compare_release(silent, tail[:-1], RATE // 4, RATE // 4)
