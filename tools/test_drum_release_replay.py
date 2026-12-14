# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from drum_release_replay import compare
from stock_replay import RATE


class DrumReleaseReplayTest(unittest.TestCase):
    def setUp(self):
        self.keys = [(427, 80)]
        signal = np.full((RATE, 2), .1)
        signal += np.random.default_rng(11).normal(0, .02, signal.shape)
        signal[RATE // 2 - RATE // 50:] = .1
        self.control = dict(hardware=signal, firmware=signal, gate=RATE)
        self.gate = RATE // 2
        self.short = dict(hardware=signal.copy(), firmware=signal.copy(), gate=self.gate)
        self.short["hardware"][self.gate + 441:] = 0
        self.short["firmware"][self.gate:] = 0

    def data(self, name, clip):
        return self.keys, [dict(index=427, velocity=80, sha256=name)], {name: clip}

    def test_earlier_release_does_not_move_the_attack(self):
        row, = compare(self.data("a", self.short), self.data("b", self.control))
        self.assertAlmostEqual(row["crossing_delta_ms"], -10)
        self.assertEqual(row["gate_frames"], self.gate)
        self.assertEqual(row["sustain_lag"]["lag_frames"], 0)
        self.assertNotIn("unresolved", row)

    def test_unresolved_and_unrelated_pairs(self):
        held = self.data("b", self.control)
        for clip in ({}, dict(self.control, gate=self.gate)):
            row, = compare(self.data("a", clip), held)
            self.assertIn("unresolved", row)
        for other in (self.data("a", self.control), self.data("b", self.short),
                      ([(427, 81)], *held[1:])):
            with self.assertRaises(ValueError):
                compare(self.data("a", self.short), other)
