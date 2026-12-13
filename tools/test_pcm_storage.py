# SPDX-License-Identifier: GPL-3.0-only
import unittest

import numpy as np

from bass_step import phase_step
from pcm_storage import refit, render
from sound_rom import PLAYER_RATE


class PcmStorageTest(unittest.TestCase):
    def test_refit_keeps_stereo_timing_and_zero_endpoints(self):
        frames = np.arange(PLAYER_RATE // 10)
        left = np.sin(2 * np.pi * 1130 * frames / PLAYER_RATE)
        right = np.sin(2 * np.pi * 2170 * frames / PLAYER_RATE + .5)
        samples = np.rint(np.hanning(len(frames))[:, None] * np.stack((left, right), axis=1) * 18000)
        samples = samples.astype("<i2")

        rate = 31250
        fitted = refit(samples, PLAYER_RATE, rate)
        self.assertEqual(fitted.dtype, samples.dtype)
        self.assertLess(len(fitted), len(samples))
        np.testing.assert_array_equal(fitted[[0, -1]], np.zeros((2, 2), dtype="<i2"))

        original = render(samples, phase_step(PLAYER_RATE, 0))
        compact = render(fitted, phase_step(rate, 0))
        self.assertLessEqual(abs(len(original) - len(compact)), 2)
        count = min(len(original), len(compact))
        np.testing.assert_allclose(np.linalg.norm(compact, axis=0), np.linalg.norm(original, axis=0), rtol=.01)
        for a, b in zip(original[:count].T, compact[:count].T, strict=True):
            self.assertGreater(np.corrcoef(a, b)[0, 1], .999)

    def test_refit_requires_a_shorter_pcm16_record(self):
        samples = np.zeros((2, 1), dtype="<i2")
        with self.assertRaisesRegex(ValueError, "does not shorten"):
            refit(samples, 26000, 25999)
        with self.assertRaisesRegex(ValueError, "mono or stereo PCM16"):
            refit(samples.astype(np.float32), 26000, 22050)
        with self.assertRaisesRegex(ValueError, "lower storage rate"):
            refit(samples, 22050, 26000)
