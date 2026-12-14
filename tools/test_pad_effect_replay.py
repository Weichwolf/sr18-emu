# SPDX-License-Identifier: GPL-3.0-only

from itertools import product
import unittest

from pad_effect_replay import SWITCHES, passes, switch_pairs


class EffectReplayTest(unittest.TestCase):
    def setUp(self):
        self.runs = []
        for bits in product((False, True), repeat=3):
            disabled = [k for k, v in zip(SWITCHES, bits, strict=True) if v]
            row = dict(program=3, layer="percussion", pad=9, note=65, velocity=48,
                       note_db=.5, band_db=1.5, tail_db=1 if "reverb" in disabled else 2)
            self.runs.append(dict(disabled=disabled, restored=False, rows=[row]))
        self.runs.append(dict(disabled=[], restored=True, rows=[]))

    def test_only_one_switch_changes_per_pair(self):
        pairs = switch_pairs(self.runs)
        self.assertEqual(len(pairs), 12)
        for row in pairs:
            self.assertNotIn(row["switch"], row["other_disabled"])
            self.assertEqual(row["enabled_pass"] != row["disabled_pass"], row["switch"] == "reverb")

    def test_unresolved_remains_in_comparison(self):
        row = self.runs[0]["rows"][0]
        row.update(unresolved="window")
        del row["tail_db"]
        self.assertFalse(passes(row))
        self.assertEqual(sum(r["enabled_tail_db"] is None for r in switch_pairs(self.runs)), 3)

    def test_missing_duplicate_or_mismatched(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            switch_pairs(self.runs[1:])
        with self.assertRaisesRegex(ValueError, "repeated"):
            switch_pairs(self.runs + self.runs[:1])
        self.runs[1]["rows"][0]["velocity"] = 80
        with self.assertRaisesRegex(ValueError, "different"):
            switch_pairs(self.runs)


class EffectControlTest(unittest.TestCase):
    def setUp(self):
        from sample_capture import property_message

        self.eq = {k: 1 for k in range(26, 37)}
        self.comp = {k: 1 for k in range(20, 26)}
        self.groups = {}
        self.records = {}
        for group, fields in (("eq", self.eq), ("compressor", self.comp)):
            self.groups[group] = [dict(name=str(k), id=k) for k in fields]
            self.records[group] = dict(presets=[dict(sysex_hex=property_message(fields).hex())])
        self.kit = dict(midi_program_number=80, eq_compressor_preset=1)
        self.inventory = dict(program_tables=dict(drum_percussion=dict(programs=[self.kit])),
                              effect_tables=self.records)

    def test_explicit_packet_order_and_timing(self):
        from pad_effect_controls import schedule
        from pad_effects import plan
        from sample_capture import RATE, property_message

        pads = [(80, "percussion", 9)]
        events, meta = schedule("explicit", pads, 48, 250, 1800, self.inventory, self.groups)
        packets = [e for e in events if e[2] == 240]
        self.assertEqual([bytes(e[2:]) for e in packets],
                         [property_message(self.eq), property_message({1: 0, **self.comp})])
        self.assertEqual(packets[1][0] - packets[0][0], RATE // 10)
        baseline, _ = plan(pads, ["reverb"], 48, 250, 1800)
        self.assertEqual([e for e in events if e[2] != 240], [e for e in baseline if e[2] != 240])
        self.assertEqual(meta["takes"][0]["edits"], {1: 0, **self.eq, **self.comp})

    def test_band_controls_and_invalid_selector(self):
        from pad_effect_controls import edits

        self.assertEqual(edits("lowflat", 80, self.inventory, self.groups), {1: 0, 28: 0})
        self.assertEqual(edits("onlylow", 80, self.inventory, self.groups), {1: 0, 30: 0, 33: 0, 36: 0})
        self.kit["eq_compressor_preset"] = 0
        with self.assertRaisesRegex(ValueError, "selector"):
            edits("eq", 80, self.inventory, self.groups)
