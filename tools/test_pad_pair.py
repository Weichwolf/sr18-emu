# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from match_preset_audio import CLIP_FRAMES
from pad_pair import RATE, compare, compare_strikes, relative_gains, tail_metrics


class PadPairTest(unittest.TestCase):
    def test_prediction_is_independent_of_measured_gain(self):
        audio = np.random.default_rng(512).normal(0, .01, (RATE // 3, 2))
        quiet = audio[:CLIP_FRAMES], audio
        loud = audio[:CLIP_FRAMES] * 2, audio * 2
        for a, b, ratio in ((quiet, loud, 2), (loud, quiet, .5)):
            score = compare_strikes(a, b, ratio)
            self.assertAlmostEqual(score["residual_db"], 0, places=5)
            self.assertAlmostEqual(score["max_block_db"], 0)
            wrong = compare_strikes(a, b, ratio * 1.1)
            self.assertAlmostEqual(wrong["residual_db"], -20 * np.log10(1.1), places=5)
            self.assertAlmostEqual(wrong["max_block_db"], 20 * np.log10(1.1))
        raw = compare_strikes(quiet, loud)
        self.assertNotIn("expected_db", raw)
        self.assertAlmostEqual(raw["max_block_db"], 20 * np.log10(2))

    def test_layer_table_uses_capture_order(self):
        table = [2 * i for i in range(100)]
        indices = [373, 374, 387]
        self.assertEqual(relative_gains(indices, [69, 99, 64], table), {373: 138, 374: 198, 387: 128})
        for levels in (None, [69], [0, 1, 2], [1, 2, 100], [1, 2, True]):
            with self.assertRaises(ValueError):
                relative_gains(indices, levels, table)
        for invalid in (None, table[:-1], [0] * 100):
            with self.assertRaises(ValueError):
                relative_gains(indices, [69, 99, 64], invalid)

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
