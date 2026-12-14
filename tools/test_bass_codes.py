# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path

from bass_code_bank import edit, select
from bass_codes import compare, plan
from sample_capture import pad_selection, property_message, write_plan
from sound_rom import PROGRAM_HEADER_BYTES


class BassCodesTest(unittest.TestCase):
    def setUp(self):
        self.candidate = dict(program=17, decay=59, release=54)
        self.match = dict(self.candidate, factory_sha256="a", replay_sha256="b",
                          note_db=0.014, tail_db=0.166, band_db=0.016)

    def test_only_decay_and_release(self):
        events, meta = plan([self.candidate], 700, 2200)
        take, = meta["takes"]
        self.assertEqual((take["program"], take["note"], take["velocity"]), (17, 52, 80))
        self.assertEqual(take["window_frames"], 127890)
        self.assertEqual(take["note_off_frame"] - take["midi_frame"], 30870)
        message = property_message(pad_selection("bass", 1) | {44: 59, 45: 54})
        self.assertIn((take["midi_frame"] - 3528, len(message), *message), events)

    def test_invalid_plans(self):
        for bad in [[], [self.candidate] * 2, [dict(self.candidate, decay=-1)],
                    [dict(self.candidate, release=True)], [dict(self.candidate, program=100)]]:
            with self.assertRaises(ValueError):
                plan(bad, 650)

    def test_modified_midi(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "test"
            events, meta = plan([self.candidate], 700)
            write_plan(root, events, meta, 10, 0, meta["program_change_channels"])
            (root / "events.txt").write_text("")
            with self.assertRaisesRegex(ValueError, "schedule"):
                compare(root, [self.candidate], 700, [])

    def test_reject_incomplete_or_failed_controls(self):
        failed = dict(self.match, release=53, note_db=0.007, tail_db=1.142, replay_sha256="c")
        self.assertEqual(select([failed, dict(program=17, unresolved="tail"), self.match]), {17: self.match})
        with self.assertRaisesRegex(ValueError, "reused"):
            select([self.match, self.match])

    def test_only_unset_envelopes(self):
        first = dict(slot=1, multisample_name="bass", decay=64, release=20)
        second = dict(first, decay=0, release=0)
        programs = [dict(midi_program_number=i, offset=128*i, pads=[pad])
                    for i, pad in enumerate((first, second))]
        entries = [dict(pads=[row["pads"][0].copy()]) for row in programs]
        expected = bytearray(128 + PROGRAM_HEADER_BYTES + 16)
        with self.assertRaisesRegex(ValueError, "unverified"):
            edit(programs, entries, expected, {})
        edit(programs, entries, expected, {1: dict(self.match, program=1)})
        self.assertEqual(entries[0]["pads"], [first])
        self.assertEqual(entries[1]["pads"], [dict(second, decay=59, release=54)])
        self.assertEqual(expected, bytes(len(expected)-4) + bytes([59, 54, 0, 0]))


class BassCodeReplayTest(unittest.TestCase):
    def test_no_property_override(self):
        from unittest.mock import patch
        from bass_code_replay import prepare
        from sample_capture import DRY_EFFECT_PROPERTIES
        from stock_replay import schedule

        def source(_, identity):
            return Path("manifest.json"), dict(identity, sha256=str(identity["note"]), midi_frame=0,
                                               note_off_frame=30870, window_frames=66150)

        with patch("bass_code_replay.factory", side_effect=source):
            report = dict(programs={"17": dict(factory_sha256="52")})
            wire, _, cases = prepare(report, [])
            self.assertEqual([t["note"] for _, t in cases], [43, 52, 60])
            edits = bytes(int(line.split()[1]) for line in wire.splitlines())
            self.assertEqual(edits.count(b"\xf0"), 2)
            self.assertIn(property_message(DRY_EFFECT_PROPERTIES), edits)
            self.assertTrue(wire.startswith(schedule(b"", 2)[0]))
            report["programs"]["17"]["factory_sha256"] = "changed"
            with self.assertRaisesRegex(ValueError, "changed"):
                prepare(report, [])
