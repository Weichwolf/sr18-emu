# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from kit_effects import acquisition
from render_sport import RATE_RATIO
from reverb_filters import FILTER_RATE, estimate
from sample_capture import property_message


class FilterTest(unittest.TestCase):
    def test_gate_only_probe_preserves_input_filters(self):
        events, plan = acquisition([11, 12, 13], "gate-off-long")
        packet = property_message({15: 0, 20: 0, 26: 0})
        self.assertEqual(sum(e[2:] == tuple(packet) for e in events), 3)
        self.assertEqual(plan["takes"][0]["window_frames"], 264600)

    def test_recover_both_single_and_cascaded_filters(self):
        source = np.random.default_rng(1).normal(size=(32768, 2))
        z = np.exp(-2j * np.pi * np.fft.rfftfreq(len(source)) * float(RATE_RATIO))
        for hp, lp in ((0, 0), (700, 0), (0, 850), (200, 5000)):
            output = np.fft.rfft(source, axis=0)
            for freq in (hp, lp):
                if freq:
                    k = np.tan(np.pi * freq / FILTER_RATE)
                    numerator = (1 - z) if freq == hp else k * (1 + z)
                    output *= (numerator / (1 + k + (k - 1) * z))[:, None]
            result = estimate(source, np.fft.irfft(output, axis=0))
            self.assertTrue(result["resolved"])
            self.assertAlmostEqual(result["best"]["highpass_hz"], hp, places=3)
            self.assertAlmostEqual(result["best"]["lowpass_hz"], lp, places=3)
        with self.assertRaisesRegex(ValueError, "silent"):
            estimate(source, source * 0.)
        self.assertFalse(estimate(source, source[:, ::-1])["resolved"])
