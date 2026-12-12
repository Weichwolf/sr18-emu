# SPDX-License-Identifier: GPL-3.0-only
"""Check full-capture filtering and attack timing independently of the MIDI offset."""
from importlib.util import find_spec
import math
import unittest

from sample_capture import RATE


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the attack measurements")
class AttackAudioTest(unittest.TestCase):
    def test_causal_response_does_not_wrap_into_pre_note_floor(self):
        import numpy as np
        from attack_audio import audible_capture

        signal = np.zeros((RATE, 2))
        signal[-10:, 0] = 1
        output = audible_capture(signal)
        self.assertLess(np.max(np.abs(output[:-10])), 1e-12)
        self.assertFalse(output[:, 1].any())
        k = math.tan(20 * math.pi / RATE)
        gain = 1 / (1 + math.sqrt(2) * k + k*k)
        self.assertAlmostEqual(output[-10, 0], gain, places=12)
        self.assertAlmostEqual(output[-9, 0], -gain - 2*(k*k - 1)*gain*gain, places=12)

    def test_event_window_and_full_rise_are_distinct(self):
        import numpy as np
        from attack_audio import audible_capture, measure_attack

        expected = RATE // 10
        results = []
        for delay in (0, 3200):
            signal = np.zeros((RATE, 2))
            phase = np.arange(RATE // 2)
            signal[expected + delay:expected + delay + len(phase), 0] = np.sin(phase * 2 * np.pi * 440 / RATE)
            results.append(measure_attack(signal, audible_capture(signal), expected))
        first, later = results
        self.assertAlmostEqual(later["onset_ms"] - first["onset_ms"], 3200000 / RATE)
        self.assertGreater(later["rise_ms"] - first["rise_ms"], 5)
        self.assertAlmostEqual(first["relative_rise_ms"], later["relative_rise_ms"], places=8)
        self.assertAlmostEqual(first["relative_unfiltered_rise_ms"], later["relative_unfiltered_rise_ms"])

    def test_rejects_silence_truncation_and_bad_pcm(self):
        import numpy as np
        from attack_audio import audible_capture, measure_attack

        quiet = np.zeros((RATE, 2))
        with self.assertRaisesRegex(ValueError, "sustained onset"):
            measure_attack(quiet, quiet, RATE // 10)
        for frame in (0, RATE - 1):
            with self.assertRaisesRegex(ValueError, "incomplete onset"):
                measure_attack(quiet, quiet, frame)
        with self.assertRaisesRegex(ValueError, "stereo"):
            audible_capture(quiet[:, 0])
        quiet[0, 1] = np.nan
        with self.assertRaisesRegex(ValueError, "finite"):
            audible_capture(quiet)
