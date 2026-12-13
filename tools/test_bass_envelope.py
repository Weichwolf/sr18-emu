# SPDX-License-Identifier: GPL-3.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bass_envelope as bass
from bass_envelope_bank import edit
from sound_rom import PROGRAM_HEADER_BYTES


class BassEnvelopeTest(unittest.TestCase):
    def test_schedule(self):
        factory, meta = bass.plan(81, "factory", [0, 59, 24], "abc")
        explicit, other = bass.plan(81, "explicit", [0, 59, 24], "abc")
        self.assertEqual(meta["takes"], other["takes"])
        self.assertEqual({(t["note"], t["velocity"]) for t in meta["takes"]},
                         {(k, v) for k in (43, 52, 60) for v in (48, 80, 112)})
        msg = bass.property_message(bass.pad_selection("bass", 1) | {43: 0, 44: 59, 45: 24})
        explicit.remove((meta["takes"][0]["midi_frame"] - 3528, len(msg), *msg))
        self.assertEqual(explicit, factory)
        for env in ([0, 100, 1], [1, 2], [False, 0, 0]):
            with self.assertRaises(ValueError):
                bass.plan(81, "explicit", env, "abc")

    def test_changed_plan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "trial"
            args = (81, "factory", [0, 59, 24])
            events, meta = bass.plan(*args, "abc")
            bass.write_plan(root, events, meta, 10, 0, meta["program_change_channels"])
            with self.assertRaisesRegex(ValueError, "schedule or ROM"):
                bass.verified(root, *args, "def")
            (root / "events.txt").write_text("")
            with self.assertRaisesRegex(ValueError, "schedule or ROM"):
                bass.verified(root, *args, "abc")

    def test_duplicate(self):
        row = dict(program=81, layer="bass", pad=1, note=43, velocity=48, sha256="abc")
        with patch.object(bass, "verified", return_value=(None, None, None, [row])):
            with self.assertRaisesRegex(ValueError, "reused"):
                bass.compare([1, 2, 3], 81, [0, 59, 24], "abc")

    def test_selective_edit(self):
        pad = dict(slot=1, attack=0, decay=0, release=0, multisample_name="MB000600")
        programs = [dict(offset=0, midi_program_number=i, pads=[dict(pad, multisample_index=600+i)])
                    for i in range(2)]
        entries = [dict(pads=[pad.copy()]) for _ in programs]
        before = bytearray(PROGRAM_HEADER_BYTES + 16)
        self.assertEqual(edit(programs, entries, before), [0])
        self.assertEqual(before, bytes(PROGRAM_HEADER_BYTES + 12) + bytes([59, 24, 0, 0]))
        self.assertEqual(entries[1]["pads"][0], pad)
        with self.assertRaises(ValueError):
            edit(programs, entries, before)
