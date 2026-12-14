# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from pad_eq import RATE, estimate, response


class PadEqTest(unittest.TestCase):
    def test_recover_isolated_bands(self):
        frequencies = np.maximum(np.arange(RATE + 1) / 2, 0.01)
        power = np.column_stack((1 / (1 + frequencies / 4000), np.ones_like(frequencies)))
        for band, hz, gain, quality in ((28, 80, 9, 1.41), (30, 5600, 3, 1), (30, 1500, 5, 6),
                                        (30, 4000, 2, 100), (33, 5500, 2, 50),
                                        (33, 8500, 4, 1), (36, 10100, 12, 1.41),
                                        (36, 11100, -20, 1.42)):
            with self.subTest(band=band):
                db = response(frequencies, band, hz, gain, quality)
                self.assertAlmostEqual(db[2 * hz], gain if band in (30, 33) else gain / 2)
                self.assertAlmostEqual(db[0], gain if band == 28 else 0, places=4)
                self.assertAlmostEqual(db[-1], gain if band == 36 else 0, places=4)
                result = estimate(power * 10**(db[:, None] / 10), power, band)
                self.assertAlmostEqual(result["hz"], hz, delta=1)
                self.assertAlmostEqual(result["effective_q"], quality, delta=0.02)
                self.assertAlmostEqual(result["gain_db"], gain, delta=0.05)
                self.assertLess(result["residual_db"], 0.05)

    def test_unresolved_and_invalid_data(self):
        power = np.ones((RATE + 1, 2))
        flat = estimate(power, power, 33)
        self.assertIsNone(flat["hz"])
        self.assertIsNone(flat["effective_q"])
        for invalid in (power[:-1], power * np.nan, power * 0, -power):
            with self.assertRaises(ValueError):
                estimate(power, invalid, 28)
        with self.assertRaises(ValueError):
            estimate(power, power, 25)
