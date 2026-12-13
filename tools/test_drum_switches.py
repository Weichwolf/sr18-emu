# SPDX-License-Identifier: GPL-3.0-only
import unittest

import numpy as np

from drum_switch_bank import resolved_targets
from drum_switches import boundaries, classify
from match_preset_audio import CLIP_FRAMES


class DrumSwitchTest(unittest.TestCase):
    def test_bracketed(self):
        matches = {20: "x", 87: "x", 88: "y", 127: "y"}
        self.assertEqual(boundaries(matches), [(1, "x"), (88, "y")])

    def test_missing_measurements(self):
        for rows in ({}, {48: "x", 127: "x"}, {20: "x", 112: "x"},
                     {0: "x", 127: "x"}, {True: "x", 127: "x"},
                     {20: "x", 87: "x", 89: "y", 127: "y"}, {20: "x", 127: None}):
            with self.assertRaises(ValueError):
                boundaries(rows)

    def test_matching(self):
        rng = np.random.default_rng(413)
        audio = rng.normal(size=(3, CLIP_FRAMES, 2)).astype(np.float32)
        voice = dict(kind="drum", layers=[
            dict(sample=name, keys=[64, 64], velocity=[v, v], root=64, level=99)
            for v, name in ((48, "a"), (80, "a"), (112, "b"))])
        samples = {v: (str(v), audio[k] * (v/127))
                   for v, k in ((48, 0), (80, 0), (112, 1), (125, 2), (127, 2))}
        rows = classify(voice, samples)
        self.assertEqual([r["sample"] for r in rows], ["a", "a", "b", None, None])
        rows = classify(voice, samples, "c")
        self.assertEqual([r["sample"] for r in rows], ["a", "a", "b", "c", "c"])
        samples[125] = ("125", audio[2] * 0.3)
        self.assertIsNone(classify(voice, samples, "c")[3]["sample"])

    def test_directory_reorder(self):
        a = dict(samples=[dict(name="a"), dict(name="b")])
        b = dict(samples=[dict(name="a"), dict(name="added"), dict(name="b")])
        def resolve(inventory, index):
            return list(resolved_targets(inventory, [dict(sample_indices=[index], program=1)]))
        self.assertEqual(resolve(a, 1), resolve(b, 2))
        self.assertNotEqual(resolve(a, 1), resolve(b, 1))
        with self.assertRaises(ValueError):
            resolve(b, -1)
