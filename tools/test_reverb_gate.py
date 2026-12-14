# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from kit_effects import GATE_TIMES, acquisition
from reverb_gate import TIME, estimate
from sample_capture import property_message


class GateTest(unittest.TestCase):
    def test_timing_replay_leaves_detector_unchanged(self):
        for program, (attack, hold, release) in GATE_TIMES.items():
            events, _ = acquisition([program], "gate-times")
            packet = property_message({17: attack, 18: hold, 19: release, 20: 0, 26: 0})
            self.assertEqual(sum(e[2:] == tuple(packet) for e in events), 1)
        with self.assertRaisesRegex(ValueError, "no measured gate"):
            acquisition([0], "gate-times")

    def test_exponential_envelope(self):
        reference = -30 - TIME / 40
        rise = 1 - np.exp(-2.2 * TIME / 83)
        fall = np.exp(-2.2 * (TIME - 250) / 123)
        active = reference + 20 * np.log10(np.minimum(rise, fall))
        result = estimate(active, reference)
        self.assertEqual(result["method"], "slope")
        self.assertAlmostEqual(result["start_ms"], 250)
        self.assertAlmostEqual(result["release_ms"], 123)
        self.assertAlmostEqual(result["attack_ms"], 83)

    def test_sharp_edge_and_missing_gate(self):
        reference = np.full_like(TIME, -40.)
        result = estimate(reference - 50 * (TIME > 211), reference)
        self.assertEqual(result["method"], "edge")
        self.assertAlmostEqual(result["start_ms"], 211, delta=1.)
        self.assertIsNone(result["release_ms"])
        for level in (-40., -110.):
            flat = np.full_like(TIME, level)
            with self.assertRaisesRegex(ValueError, "no measurable gate"):
                estimate(flat, flat)

    def test_gate_bank_profiles_keep_measurements_separate(self):
        from reverb_bank import EARLY, DETECTOR_DB, parameters
        from kit_effects import gate_properties

        filters = {k: (150, 12000) for k in EARLY}
        with self.assertRaisesRegex(ValueError, "filters"):
            parameters(12, gates="hardware")
        for program in GATE_TIMES:
            fields = gate_properties(program)
            measured = parameters(program, filters, "hardware")
            self.assertEqual(measured[14:], [1, fields[16], fields[17], fields[18], fields[19]])
            diagnostic = parameters(program, filters, "detector")
            self.assertEqual(diagnostic[15], DETECTOR_DB[program])
            self.assertEqual(measured[:15] + measured[16:], diagnostic[:15] + diagnostic[16:])
            self.assertEqual(parameters(program, filters)[14], 0)
            _, plan = acquisition([program], "gate-replay")
            self.assertEqual(plan["takes"][0]["edits"], fields | {20: 0, 26: 0})
        self.assertEqual(parameters(0, filters), parameters(0, filters, "hardware"))

    def test_common_offset_changes_only_enabled_thresholds(self):
        import argparse
        from reverb_bank import EARLY, gate_arguments, parameters

        parser = argparse.ArgumentParser()
        gate_arguments(parser)
        self.assertEqual(parser.parse_args(["--gate-offset-db", "-13"]).gates, -13)
        self.assertEqual(parser.parse_args(["--gates", "hardware"]).gates, "hardware")
        filters = {k: (0, 0) for k in EARLY}
        for program in EARLY:
            measured = parameters(program, filters, "hardware")
            self.assertEqual(parameters(program, filters, 0), measured)
            if program in GATE_TIMES:
                measured[15] -= 13
            self.assertEqual(parameters(program, filters, -13), measured)
        for offset in (-32, 60, True, 3.5):
            with self.assertRaises(ValueError):
                parameters(82, filters, offset)

    def test_reject_gate_override_during_rom_comparison(self):
        from reverb_firmware import run
        with self.assertRaisesRegex(ValueError, "overwrite"):
            run("score", None, "gate-191-v48-replay", None, None, {}, -13)

    def test_last_stereo_windows_use_final_crossing_and_flag_censoring(self):
        from reverb_edges import FRAMES, LEVELS, RATE, WIDTH, last_windows

        samples = np.zeros((FRAMES, 2))
        self.assertEqual(last_windows(samples), [None] * len(LEVELS))
        samples[:5000, 0] = .1
        samples[10000, 1] = -.1
        self.assertEqual(last_windows(samples), [(10000 + WIDTH / 2) * 1000 / RATE] * len(LEVELS))
        samples[-1] = .1
        self.assertEqual(last_windows(samples), [None] * len(LEVELS))
        with self.assertRaisesRegex(ValueError, "short"):
            last_windows(samples[:-1])
