# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from pad_pair import RATE, compare, tail_metrics


class PadPairTest(unittest.TestCase):
    def test_global_alignment_and_stereo_gain(self):
        audio = np.random.default_rng(510).normal(0, .01, (RATE // 4, 2))
        delayed = np.pad(audio * [1, .5], ((13, 0), (0, 0)))
        for x, y, shift in ((audio, delayed, -13), (delayed, audio, 13)):
            result = tail_metrics(x, y, shift)
            np.testing.assert_allclose(result["correlation"], [1, 1])
            self.assertAlmostEqual(result["max_block_db"], 20 * np.log10(2))

    def test_tail_divergence_in_partial_block(self):
        audio = np.random.default_rng(511).normal(0, .01, (RATE // 10 + 300, 2))
        edited = audio.copy()
        edited[-300:, 1] *= 2
        self.assertAlmostEqual(tail_metrics(audio, edited, 0)["max_block_db"], 20 * np.log10(2))

    def test_invalid_pairs(self):
        for indices, velocities, repeats in (([1, 1], [80], 2), ([1, 2], [80, 80], 2), ([1, 2], [80], 1)):
            with self.assertRaises(ValueError):
                compare(None, indices, velocities, 4000, 5100, repeats)
        silence = np.zeros((RATE, 2))
        for invalid in (silence, silence[:100], silence[:, :1]):
            with self.assertRaises(ValueError):
                tail_metrics(silence, invalid, 0)
