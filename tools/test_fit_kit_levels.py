# SPDX-License-Identifier: GPL-3.0-only
"""Verify firmware gain lookup, joint fits and candidate exclusion."""

from hashlib import sha256
import json
import math
from struct import pack
import unittest
from unittest.mock import patch

from fit_kit_levels import analyze_reports, bass_estimates, fit_levels, gain_compatible_assignments, level_table


class FitKitLevelsTest(unittest.TestCase):
    def test_fit_reports_keeps_each_reference_table_local_to_its_kit_batch(self):
        def report(program, gain):
            pad = dict(program=program, layer="drum", pad=1)
            candidate = dict(index=3, manifest="dry", sha256="sample", score=1,
                             observation_over_reference_db=gain)
            take = dict(pad, note=36, velocity=80, sha256="take", candidates=[candidate])
            return json.dumps(dict(pads=[dict(pad, consistent_indices=[3])], takes=[take])).encode()

        first = report(0, 6.02)
        second = report(1, -6.02)
        archive = {"sample": {"kit": 0, "layer": "drum"}}
        with (patch("fit_kit_levels.indexed_recordings", return_value=archive),
              patch("fit_kit_levels.level_table", return_value=[0, 100, 200])):
            single = analyze_reports(b"fw", [first], 0.05)
            self.assertEqual(single["matches_sha256"], sha256(first).hexdigest())
            self.assertNotIn("batches", single)
            merged = analyze_reports(b"fw", iter([first, second]), 0.05)
            self.assertNotIn("matches_sha256", merged)
            self.assertEqual(merged["batches"], [
                dict(matches_sha256=sha256(data).hexdigest(), programs=[i])
                for i, data in enumerate([first, second])])
            self.assertEqual([s["tables"][0]["reference_level"] for s in merged["sources"]], [1, 2])
            self.assertEqual([r["program"] for r in merged["assignments"]], [0, 1])
            with self.assertRaisesRegex(ValueError, "overlapping"):
                analyze_reports(b"fw", [first, report(0, -6.02)], 0.05)
            for reports in ([], [b'{"pads": []}']):
                with self.assertRaises(ValueError):
                    analyze_reports(b"fw", reports, 0.05)

    def test_bass_header_estimates_preserve_residual_and_skip_ambiguities(self):
        gains = [0, 100, 200, 400]
        rows = [{"program": p, "layer": "bass", "median_gain_db": db}
                for p, db in [(1, 7), (2, -0.2), (3, 1), (4, 3)]]
        source = {"reference_program": 0, "reference_layer": "bass", "measured": rows}
        assignments = [{"program": p, "layer": "bass", "gain_compatible_indices": ids}
                       for p, ids in [(1, [602]), (2, [603]), (3, [604, 605]), (4, [])]]
        estimates = bass_estimates(gains, [source, source | {"reference_program": 5}], assignments, 2)
        first, second = estimates["programs"]
        self.assertEqual((first["index"], first["drum_bass_level"]), (602, 3))
        self.assertAlmostEqual(first["residual_db"], 7 - 20 * math.log10(2))
        self.assertEqual((second["index"], second["drum_bass_level"]), (603, 2))
        self.assertAlmostEqual(second["residual_db"], -0.2)
        for invalid in (0, len(gains)):
            with self.assertRaises(ValueError):
                bass_estimates(gains, [source], assignments, invalid)

    def test_loader_level_lookup_uses_the_firmware_indices(self):
        raw = [-1] * 201
        raw[0] = 0
        for index in range(1, 100):
            raw[2 * (index + 1)] = 16383 * index // 99
        table = pack("<201h", *raw)
        image = pack("<IIH", 0x42d450, len(table), 0x8000) + table
        gains = level_table(image)
        self.assertEqual(len(gains), 100)
        self.assertEqual((gains[0], gains[1], gains[72], gains[99]), (0, 330, 23828, 32766))
        missing = pack("<IIH", 0x42d450, len(table), 0x8001)
        with self.assertRaisesRegex(ValueError, "initialized"):
            level_table(missing)

    def test_fit_retains_each_reference_level_that_explains_the_data(self):
        gains = [0, 100, 200, 400, 800]
        measurements = {(1, "drum"): 20 * math.log10(2)}
        self.assertEqual([x["reference_level"] for x in fit_levels(gains, measurements, 0.05)], [1, 2, 3])
        measurements[2, "percussion"] = 20 * math.log10(8)
        self.assertEqual(fit_levels(gains, measurements, 0.05), [
            {"reference_level": 1, "program_levels": [{"program": 1, "layer": "drum", "levels": [2]},
                                                       {"program": 2, "layer": "percussion", "levels": [4]}]},
        ])
        measurements[0, "bass"] = 1.0
        self.assertEqual(fit_levels(gains, measurements, 0.05), [])

    def test_rejects_only_candidates_with_inconsistent_known_gains(self):
        def candidate(index, gain, digest="ref"):
            return {"index": index, "observation_over_reference_db": gain, "manifest": "test", "sha256": digest}

        pad = {"program": 0, "layer": "percussion", "pad": 4}
        matches = {"pads": [pad | {"consistent_indices": [100, 101, 102, 103]}],
                   "takes": [pad | {"candidates": [candidate(100, 6.03), candidate(101, 1.12),
                                                   candidate(102, 1.12, "other"), candidate(103, 0.01)]}]}
        sources = [{"reference_program": 0, "reference_layer": "drum",
                    "tables": [{"reference_level": code, "program_levels": [{"program": 0, "layer": "percussion",
                                                                           "levels": [2]}]} for code in (1, 2)]}]
        archive = {"ref": {"kit": 0, "layer": "drum"}, "other": {"kit": 1, "layer": "drum"}}
        with patch("fit_kit_levels.indexed_recordings", return_value=archive):
            self.assertEqual(gain_compatible_assignments([0, 100, 200], matches, sources, 0.10),
                             [pad | {"gain_compatible_indices": [100, 102, 103]}])


if __name__ == "__main__":
    unittest.main()
