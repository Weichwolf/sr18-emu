# SPDX-License-Identifier: GPL-3.0-only

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from stock_multisample import inventory, key, plan, selection, verify_capture


class StockMultisampleTest(unittest.TestCase):
    def setUp(self):
        self.programs = [dict(midi_program_number=p, pads=[]) for p in range(100)]
        self.programs[3]["pads"] = [
            dict(layer="percussion", pad=6, multisample_index=483),
            dict(layer="drum", pad=6, multisample_index=205),
            dict(layer="percussion", pad=11, multisample_index=483)]
        self.programs[17]["pads"] = [dict(layer="drum", pad=5, multisample_index=483)]

    def test_complete_velocity_grid_and_unchanged_programs(self):
        selected = selection(self.programs, 483)
        self.assertEqual(len(selected), 9)
        events, meta = plan(selected, 80)
        self.assertEqual(meta["programs"], [3, 17])
        self.assertEqual(meta["profile"], "stock")
        self.assertFalse(any(e[2] == 240 for e in events))
        self.assertEqual([key(t) for t in meta["takes"]], [
            (3, "percussion", 6, 75, 80), (3, "percussion", 11, 69, 80), (17, "drum", 5, 44, 80)])
        with self.assertRaisesRegex(ValueError, "100 factory"):
            selection(self.programs[:-1], 483)
        with self.assertRaisesRegex(ValueError, "no drum"):
            selection(self.programs, 484)
        self.programs[3]["pads"].append(self.programs[3]["pads"][0])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            selection(self.programs, 483)

    def test_reject_incomplete_coverage_even_when_digest_matches(self):
        decoded = dict(sha256="abc", program_tables={"drum_percussion": dict(programs=self.programs)})
        with TemporaryDirectory() as tmp, patch("stock_multisample.inspect", return_value=decoded):
            root = Path(tmp)
            (root / "pads.rom").write_bytes(b"")
            (root / "coverage.json").write_text(json.dumps(dict(rom_sha256="abc", targets=[])))
            with self.assertRaisesRegex(ValueError, "decoded"):
                inventory(root, 483)

    def test_reject_changed_midi_before_scoring(self):
        selected = selection(self.programs, 483)
        _, meta = plan(selected, 80)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "capture-plan.json").write_text(json.dumps(meta))
            (root / "events.txt").write_text("0 2 201 17\n")
            with self.assertRaisesRegex(ValueError, "schedule"):
                verify_capture(root, selected, 80)
