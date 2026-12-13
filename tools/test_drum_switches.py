# SPDX-License-Identifier: GPL-3.0-only
import unittest

import numpy as np

from drum_switch_bank import attack_start, resolved_targets
from drum_switch_replay import derived_bank
from drum_switches import boundaries, classify
from match_preset_audio import CLIP_FRAMES


class DrumSwitchTest(unittest.TestCase):
    def test_derived_bank_preserves_source_exclusions(self):
        original = dict(rom_sha256="a", sources={"413": ["hard"]})
        gate = dict(baseline="a", sha256="b", rows=[dict(short_sha256="x", long_sha256="y")])
        tail = dict(baseline="b", sha256="c", probe={"sha256": ["dry"]})
        report = derived_bank(original, gate, tail)
        self.assertEqual(report["rom_sha256"], "c")
        self.assertEqual(report["sources"], {"413": ["hard"], "pad_gates": ["x", "y"], "pad_tail": ["dry"]})
        self.assertEqual(original["sources"], {"413": ["hard"]})
        with self.assertRaisesRegex(ValueError, "unrelated"):
            derived_bank(original, gate, dict(tail, baseline="a"))
        second = dict(baseline="c", sha256="d", probe={"sha256": ["soft"]}, aliases=[{"sha256": ["alias"]}])
        updated = derived_bank(original, gate, tail, second)
        self.assertEqual(updated["rom_sha256"], "d")
        self.assertEqual(updated["sources"]["pad_tail"], ["dry", "soft", "alias"])
        self.assertEqual(tail["probe"]["sha256"], ["dry"])
        last = dict(baseline="d", sha256="e", rows=[dict(short_sha256="z", long_sha256="w")])
        complete = derived_bank(original, gate, tail, second, last)
        self.assertEqual(complete["sources"]["pad_gates"], ["x", "y", "z", "w"])
        self.assertEqual(complete["rom_sha256"], "e")
        with self.assertRaisesRegex(ValueError, "unrelated"):
            derived_bank(original, gate, tail, tail)

    def test_attack_threshold(self):
        pcm = np.array([0, 5, -327, 328, -32768, 0], dtype="<i2")
        self.assertEqual(attack_start(pcm, 5200), 2)
        self.assertEqual(attack_start(np.array([0, -10, 1000, 0]), 4450), 1)

    def test_reject_unexpected_lead_in(self):
        for pcm in (np.zeros(8), np.array([300, 0]), np.r_[np.zeros(101), 100]):
            with self.assertRaises(ValueError):
                attack_start(pcm, 10000)

    def test_coarse_attack_crossing(self):
        pcm = np.array([0, 0, 30, -200, -1000, 0], dtype="<i2")
        self.assertEqual(attack_start(pcm, 4450), 1)
        self.assertEqual(attack_start(pcm, 4450, crossing=True), 2)
        self.assertEqual(attack_start(-pcm, 5200, crossing=True), 2)
        self.assertEqual(attack_start(pcm, 20000, crossing=True), 1)
        for precursor in (31, -30):
            pcm[2] = precursor
            self.assertEqual(attack_start(pcm, 4450, crossing=True), 1)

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
