# SPDX-License-Identifier: GPL-3.0-only
import unittest

import numpy as np

from bass_long_loop import measure
from bass_source import playback_ratio
from capture_audio import RATE


class LongLoopTest(unittest.TestCase):
    def test_late_sustain(self):
        rate = 39568
        t = np.arange(9 * RATE)
        signal = np.sin(2 * np.pi * t / 441) * np.interp(t, [0, RATE, 2 * RATE], [0.1, 0.1, 0.04])
        stereo = np.column_stack((signal, signal))
        pcm = np.interp(np.arange(14000) / float(playback_ratio(rate)), t, signal * 2)
        match, period, repeat = measure(stereo, pcm, rate)
        self.assertAlmostEqual(match["gain_db"], 6.02, places=2)
        self.assertAlmostEqual(period / 441, round(period / 441), places=3)
        self.assertGreaterEqual(repeat["start_frame"], int(1.9 * RATE))
        self.assertLessEqual(repeat["start_frame"], int(2.1 * RATE))

    def test_bad_references(self):
        noise = np.random.default_rng(601).normal(0, 0.01, (9 * RATE, 2))
        with self.assertRaisesRegex(ValueError, "short"):
            measure(noise, noise[:100, 0], 39568)
        with self.assertRaisesRegex(ValueError, "different"):
            measure(noise, noise[:14000, 1], 39568)
