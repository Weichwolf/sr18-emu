# SPDX-License-Identifier: GPL-3.0-only
import unittest

import numpy as np

from drum_switch_bank import attack_start, common_start, resolved_targets, verify_trim
from drum_switch_replay import derived_bank
from drum_trim_bank import selected_names
from drum_trim_survey import candidate_cut
from drum_switches import boundaries, classify
from match_preset_audio import CLIP_FRAMES
from sound_rom import NO_LOOP, SAMPLE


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

    def test_pre_roll_candidates_require_a_crossing_at_the_cut(self):
        pcm = np.zeros(100, dtype="<i2")
        pcm[25:28] = [4, -500, 100]
        self.assertEqual(candidate_cut(pcm, 5000), 25)
        self.assertIsNone(candidate_cut(pcm, 10000))
        pcm[25] = -4
        self.assertIsNone(candidate_cut(pcm, 5000))
        self.assertIsNone(candidate_cut(np.zeros_like(pcm), 5000))

    def test_trim_survey_requires_all_uses_of_a_shared_sample(self):
        shared = dict(sample="a", velocity=[1, 90])
        other = dict(sample="b", velocity=[91, 127])
        voices = [dict(kind="drum", layers=[shared, other]),
                  dict(kind="drum", layers=[dict(sample="a", velocity=[1, 127])])]
        self.assertEqual(selected_names(voices, [0, 1], 80), {0: "a", 1: "a"})
        for indices, velocity in (([0], 80), ([0, 1], 112), ([0, 0], 80), ([1, 2], 80)):
            with self.assertRaises(ValueError):
                selected_names(voices, indices, velocity)

    def test_stereo_cut_uses_one_frame_and_preserves_both_planes(self):
        pcm = np.array([[0, 0], [1, 1], [1, 1], [1, 1], [1, 1], [-2, -1],
                        [1000, -500], [0, 0]], dtype="<i2")
        self.assertEqual(common_start(pcm, 1000), 4)

        def record(data):
            return SAMPLE.pack(len(data), 1000, 2, 2, NO_LOOP) + data.T.tobytes()

        trimmed = pcm[4:].copy()
        trimmed[0] = 0
        verify_trim(record(pcm), record(trimmed), 4)
        trimmed[2, 1] += 1
        with self.assertRaises(ValueError):
            verify_trim(record(pcm), record(trimmed), 4)
        pcm[4, 1] = -1
        with self.assertRaisesRegex(ValueError, "common"):
            common_start(pcm, 1000)

    def test_trim_only_replaces_the_crossing_frame(self):
        def record(samples, rate=5200):
            return SAMPLE.pack(len(samples), rate, 1, 2, NO_LOOP) + np.asarray(samples, "<i2").tobytes()

        original = record([0, -3, 4, -300, 100, 0])
        verify_trim(original, record([0, -300, 100, 0]), 2)
        for changed in (record([0, -300, 100, 0], 4400), record([1, -300, 100, 0]),
                        record([0, -300, 99, 0]), record([0, -300, 100, 1])):
            with self.assertRaises(ValueError):
                verify_trim(original, changed, 2)
        with self.assertRaises(ValueError):
            verify_trim(record([0, 3, -4, -300, 100, 0]), record([0, -300, 100, 0]), 2)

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
