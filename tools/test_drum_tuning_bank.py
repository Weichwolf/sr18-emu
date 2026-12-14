# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from drum_tuning_bank import assign_tuning, classify_tuning, shifted
from match_preset_audio import CLIP_FRAMES


class DrumTuningTest(unittest.TestCase):
    def test_detuning_requires_unique_evidence_in_both_windows(self):
        rng = np.random.default_rng(427)
        x = rng.normal(size=(CLIP_FRAMES, 2))
        candidates = [(48, -10), (48, 0)]
        ref = {48: x}
        down = shifted(x, -10) / 2
        rows = classify_tuning(ref, {24: ("down", down), 48: ("same", x)}, candidates)
        self.assertEqual([r["tuning_cents"] for r in rows], [-10, 0])
        for bad in (down * 1.1, np.vstack((down[:len(x) // 2], x[len(x) // 2:]))):
            with self.assertRaises(ValueError):
                classify_tuning(ref, {24: ("bad", bad)}, candidates)
        with self.assertRaises(ValueError):
            classify_tuning(ref, {24: ("down", down)}, candidates * 2)

    def test_pitched_layers_preserve_anchor_assignments(self):
        layers = [dict(sample=name, velocity=[v, v], root=64, keys=[64, 64])
                  for name, v in zip("abc", (48, 80, 112))]
        plan = dict(samples=[dict(name=n) for n in "abc"], multisamples=[dict(kind="drum", layers=layers)])
        rows = [dict(velocity=v, anchor=a, tuning_cents=c) for v, a, c in [
            (20, 48, -10), (25, 48, -10), (26, 48, 0), (48, 48, 0),
            (49, 80, 0), (80, 80, 0), (81, 112, 0), (112, 112, 0), (127, 112, 0)]]
        result = assign_tuning(plan, 0, rows)["multisamples"][0]["layers"]
        self.assertEqual([r["velocity"] for r in result], [[1, 25], [26, 48], [49, 80], [81, 127]])
        self.assertEqual(result[0]["tuning_cents"], -10)
        self.assertEqual([r["sample"] for r in result], list("aabc"))
        self.assertEqual(len(layers), 3)
        for bad in (rows + rows[:1], rows[:1] + rows[2:], rows[:3] + rows[4:]):
            with self.assertRaises(ValueError):
                assign_tuning(plan, 0, bad)
