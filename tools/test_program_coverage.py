# SPDX-License-Identifier: GPL-3.0-only
"""Check factory mapping coverage independently of valid template links."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from program_coverage import program_coverage
from test_build_sound_rom import plan_fixture


class ProgramCoverageTest(unittest.TestCase):
    def test_explicit_slots_and_layer_ranges(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            kit = bytearray(504)
            kit[0:2] = bytes([95, 86])
            kit[21] = 24
            for offset in range(24, len(kit), 20):
                kit[offset:offset + 3] = b"TWO"
                kit[offset + 9] = 99
            (root / "kit.bin").write_bytes(kit)
            plan["programs"]["drum_percussion"][0]["pads"] = [
                {"slot": 1, "level": 84},
                {"slot": 2, "multisample_name": "GAP"},
                {"slot": 3, "multisample_name": "TWO", "level": 0},
                {"slot": 13, "multisample_name": "TWO"},
            ]
            plan["programs"]["bass"] = [
                {"name": "LOW", "record": "kit.bin", "header": {"pad_count": 1},
                 "pads": [{"slot": 1, "multisample_name": "BASS"}]}
            ]
            result = program_coverage(plan, root, [0], [100, 101])
        self.assertEqual(result["counts"], {
            "mapped": 4, "muted": 2, "missing_layer": 6, "no_explicit_assignment": 42,
        })
        mapped = [row for row in result["targets"] if row["status"] == "mapped"]
        self.assertEqual([(r["layer"], r["pad"], r["sample_indices"]) for r in mapped],
                         [("percussion", 1, [1]), ("percussion", 1, [0]),
                          ("bass", None, [1]), ("bass", None, [1])])
