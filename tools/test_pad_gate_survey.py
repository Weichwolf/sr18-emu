# SPDX-License-Identifier: GPL-3.0-only
import unittest

import numpy as np

from pad_gate_survey import RATE, late_levels


class GateSurveyTests(unittest.TestCase):
    def setUp(self):
        self.width = RATE // 20
        self.gate = RATE // 4
        self.signal = np.zeros((self.gate + 3 * self.width, 2))
        self.signal[:self.gate + self.width] = 1

    def test_late_signal_must_persist_on_the_same_channel(self):
        self.assertFalse(late_levels(self.signal, self.gate)[0])
        self.signal[-2 * self.width:-self.width, 1] = .001
        self.signal[-self.width:, 0] = .001
        self.assertFalse(late_levels(self.signal, self.gate)[0])
        self.signal[-self.width:, 1] = .0002
        active, levels = late_levels(self.signal, self.gate)
        self.assertTrue(active)
        self.assertAlmostEqual(levels[0][1], -60)
        self.assertAlmostEqual(levels[1][1], 20 * np.log10(.0002))

    def test_reject_incomplete_or_invalid_intervals(self):
        for data in (self.signal[:-1], self.signal[:, 0]):
            with self.assertRaises(ValueError):
                late_levels(data, self.gate)
        self.signal[-1, 1] = np.nan
        with self.assertRaises(ValueError):
            late_levels(self.signal, self.gate)
