# SPDX-License-Identifier: GPL-3.0-only
import unittest

import numpy as np

from bass_stereo_attack import splice


class StereoAttackTest(unittest.TestCase):
    def setUp(self):
        self.pcm = np.random.default_rng(90).integers(-4000, 4000, size=(1200, 2), dtype=np.int16)
        self.source = np.roll(self.pcm, 36, axis=0) / 65536.

    def test_shared_delay_and_gain(self):
        self.source[136:236] *= -1
        original = self.pcm.copy()
        result, offset, gain = splice(self.pcm, self.source)
        self.assertEqual(offset, 36)
        self.assertAlmostEqual(gain, 2)
        np.testing.assert_array_equal(self.pcm, original)
        original[100:200] *= -1
        np.testing.assert_array_equal(result, original)

    def test_ramp_and_endpoints(self):
        self.source[36:536] = 0
        result, _, _ = splice(self.pcm, self.source)
        np.testing.assert_array_equal(result[:9], self.pcm[:9])
        np.testing.assert_array_equal(result[32:500], 0)
        np.testing.assert_array_equal(result[799:], self.pcm[799:])

    def test_one_channel_shifted(self):
        self.source[:, 1] = np.roll(self.source[:, 1], 1)
        with self.assertRaisesRegex(ValueError, "coherent"):
            splice(self.pcm, self.source)

    def test_no_fit(self):
        for bad in (self.source[:1000], self.source[:, 0], self.source * np.nan, self.source * 0):
            with self.assertRaises(ValueError):
                splice(self.pcm, bad)

    def test_clipping(self):
        self.source[100, 1] = 0.6
        with self.assertRaisesRegex(ValueError, "clip"):
            splice(self.pcm, self.source)
