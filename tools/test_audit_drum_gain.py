# SPDX-License-Identifier: GPL-3.0-only
"""Check drum calibration comparisons on packed images."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from audit_drum_gain import compare, reference
from build_sound_rom import build
from test_program_coverage import kit_fixture


class DrumGainTest(unittest.TestCase):
    def test_keep_only_unchanged_drum_sources_and_controls(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            gains = list(range(100))

            def packed():
                image, _ = build(plan, root)
                return reference(image, 0)

            before = packed()
            plan["programs"]["drum_percussion"][0]["header"] = {"drum_bass_level": 76}
            plan["samples"].reverse()
            report = compare(gains, before, packed())
            self.assertAlmostEqual(report["reference_delta_db"], 1.93820026)
            self.assertEqual(report["unchanged_layers"], {
                "ZSTEREO": [{"index": 1, "slot": 0}], "AMONO": [{"index": 1, "slot": 1}]})
            plan["samples"][0]["source_gain_db"] = -6
            self.assertEqual(list(compare(gains, before, packed())["unchanged_layers"]), ["ZSTEREO"])
            plan["multisamples"][1]["velocity_to_start"] = 8
            self.assertFalse(compare(gains, before, packed())["unchanged_layers"])
            plan["programs"]["drum_percussion"][0]["header"]["drum_bass_level"] = 0
            with self.assertRaisesRegex(ValueError, "audible"):
                compare(gains, before, packed())
