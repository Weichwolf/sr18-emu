# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from kit_effects import acquisition
from reverb_early import characterize, level, stage_count
from reverb_timing import RATE
from sample_capture import property_message


class EarlyTest(unittest.TestCase):
    def test_only_early_properties_change(self):
        active, first = acquisition([0, 1, 85], "send")
        base = tuple(property_message({20: 0, 26: 0}))
        modes = {"early-minus90": {12: -90}, "early-minus12": {12: -12}}
        modes.update({f"early-count{n}": {11: n, 12: -12} for n in range(3)})
        for mode, props in modes.items():
            events, meta = acquisition([0, 1, 85], mode)
            packet = property_message(props | {20: 0, 26: 0})
            self.assertEqual(first["pad_properties"], meta["pad_properties"])
            self.assertEqual(events, [(e[0], len(packet), *packet) if e[2:] == base else e for e in active])

    def test_level_rejects_silence_and_channel_disagreement(self):
        x = np.ones((256, 2))
        self.assertIsNone(level(x, x * 0., x)["candidate_db"])
        self.assertIsNone(level(x * [1., .8], x, x)["candidate_db"])
        self.assertIsNone(level(-x, x, x)["candidate_db"])
        self.assertEqual(level(-x, x, x)["level_db"], [None, None])
        self.assertEqual(level(x, x, x)["candidate_db"], -12)

    def test_measure_relative_to_common_dry_and_late_components(self):
        dry = np.zeros((RATE, 2))
        dry[256] = 1.
        common = dry.copy()
        common[4000] = [.35, .2]

        def take(db, offset):
            mixed = common.copy()
            mixed[1086] = 10 ** (db / 20)
            return np.roll(mixed, offset, axis=0)

        row = characterize(dry, take(-4, -2), take(-12, 7), take(-90, 10), 19)
        self.assertEqual(row["candidate_db"], -4)
        np.testing.assert_allclose(row["level_db"], [-4., -4.], atol=1e-6)
        self.assertEqual(row["count"], 0)

    def test_stage_count_rejects_ambiguous_arrivals(self):
        for count, peak in enumerate((0, 1, 4)):
            taps = np.full((5, 2), -20.)
            taps[peak] = -12.
            self.assertEqual(stage_count(taps), count)
            taps[2, 0] = -10.
            self.assertIsNone(stage_count(taps))
            taps[2, 0] = -14.
            self.assertIsNone(stage_count(taps))
            taps[2] = -5.
            self.assertIsNone(stage_count(taps))

    def test_network_signatures_after_resampling(self):
        from render_sport import RATE_RATIO

        dry = np.zeros((RATE, 2))
        dry[256] = 1.
        for count, coefficients in enumerate(((1., 0., 0., 0., 0.),
                                              (-.5, 1., .5, 0., 0.),
                                              (.25, -.5, -.25, -.5, 1.))):
            signal = np.zeros_like(dry)
            for offset, value in zip((0, 430, 860, 989, 1419), coefficients, strict=True):
                signal[256 + round((43 * 29 + offset) * RATE_RATIO)] = value
            quiet = dry + signal * 10 ** (-90 / 20)
            reference = dry + signal * 10 ** (-12 / 20)
            original = dry + signal * 10 ** (-24 / 20)
            row = characterize(dry, original, reference, quiet, 29)
            self.assertEqual(row["count"], count)
            self.assertEqual(row["candidate_db"], -24)

    def test_no_effect_yields_no_candidate(self):
        dry = np.zeros((RATE, 2))
        dry[256] = 1.
        row = characterize(dry, dry, dry, dry, 20)
        self.assertIsNone(row["candidate_db"])
        self.assertIsNone(row["count"])
