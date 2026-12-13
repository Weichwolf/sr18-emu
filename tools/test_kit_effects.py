# SPDX-License-Identifier: GPL-3.0-only

import unittest
from unittest.mock import patch

import numpy as np

from kit_effects import (MODES, PAD, REVERB_PAD, acquisition, cluster, group_reverb, reverb,
                         input_response, reverb_inputs, reverb_survey)
from match_preset_audio import CLIP_FRAMES
from sample_capture import RATE, property_message, sound_message


class KitEffectsTest(unittest.TestCase):
    def test_group_reverb_ignores_only_mutually_inaudible_windows(self):
        reference = np.array([[-70., -64.], [-74., -77.], [-80., -90.]])
        other = reference.copy()
        other[-1] = [-79.5, -98.]
        changed = reference.copy()
        changed[-1, 1] = -79.
        quiet = reference - 30.
        profiles = {4: (quiet, quiet), 2: (other, other), 1: (reference, reference),
                    3: (changed, changed)}
        self.assertEqual(group_reverb(profiles), dict(groups={1: [1, 2], 3: [3]}, unresolved=[4]))

    def test_survey_requires_complete_and_distinct_matched_sessions(self):
        def capture(mode, programs):
            return dict(samples=[dict(program=p, sha256=f"{mode}-{p}") for p in programs],
                        preamp=[28, 28], jack_period_frames=512)

        runs = [capture("dry", range(100)), capture("send", range(50)), capture("send", range(50, 100))]

        def levels(path, take):
            values = np.full((9, 2), -95.)
            values[0] = -35.
            if path:
                values[2] = [-60., -72.]
                values[6:] = -55.
            return values

        with (patch("kit_effects.load", side_effect=lambda path, mode: runs[path]),
              patch("kit_effects.reverb_levels", side_effect=levels)):
            report = reverb_survey(0, [2, 1])
            self.assertEqual(report["groups"], {0: list(range(100))})
            self.assertEqual(report["rows"][0]["early_change_db"][2], [35., 23.])
            self.assertEqual(report["rows"][0]["relative_db"], [[-20., -20.]] * 3)
            with self.assertRaisesRegex(ValueError, "missing"):
                reverb_survey(0, [2])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                reverb_survey(0, [1, 1])
            runs[1]["samples"][0]["sha256"] = "dry-0"
            with self.assertRaisesRegex(ValueError, "reused"):
                reverb_survey(0, [1, 2])
            runs[1]["preamp"] = [27, 28]
            with self.assertRaisesRegex(ValueError, "settings"):
                reverb_survey(0, [1, 2])

    def test_reverb_is_relative_to_the_muted_attack_on_each_channel(self):
        runs = [dict(samples=[dict(program=3, sha256=str(i))], preamp=[28, 28], jack_period_frames=512)
                for i in range(3)]
        levels = np.full((3, 9, 2), -92.)
        levels[1, 0] = [-35., -37.]
        levels[0, 6:] = levels[2, 6:] = [-50., -48.]
        levels[2, 8, 1] += .25
        with (patch("kit_effects.load", side_effect=lambda path, mode: runs[path]),
              patch("kit_effects.reverb_levels", side_effect=lambda path, take: levels[path])):
            row, = reverb(0, 1, 2)
            self.assertEqual(row["relative_db"], [[-15., -11.]] * 3)
            self.assertEqual(row["repeat_error_db"], .25)
            with self.assertRaisesRegex(ValueError, "reused"):
                reverb(0, 1, 0)
            levels[1, 6, 1] = -80.
            with self.assertRaisesRegex(ValueError, "audible"):
                reverb(0, 1, 2)

    def test_reverb_probe_keeps_the_factory_setting_until_muted(self):
        programs = [0, 2, 81]
        active, first = acquisition(programs, "send")
        muted, second = acquisition(programs, "muted")
        self.assertEqual(first["pad_properties"], REVERB_PAD)
        self.assertEqual(second["pad_properties"], REVERB_PAD)
        self.assertEqual(REVERB_PAD[49], 99)
        self.assertEqual(REVERB_PAD[50], 0)
        self.assertTrue(all(t["window_frames"] == 43 * RATE // 10 for t in first["takes"]))
        edits = tuple(property_message({20: 0, 26: 0}))
        silence = property_message({1: 0, 20: 0, 26: 0})
        self.assertEqual(sum(e[2:] == edits for e in active), len(programs))
        self.assertEqual([(e[0], len(silence), *silence) if e[2:] == edits else e for e in active], muted)

    def test_input_probe_changes_only_reverb_input_level(self):
        programs = [0, 11, 39, 85]
        active, first = acquisition(programs, "send")
        edits = tuple(property_message({20: 0, 26: 0}))
        for db in (6, 12):
            events, meta = acquisition(programs, f"send-minus{db}")
            self.assertEqual(first["pad_properties"], meta["pad_properties"])
            value = property_message({2: -db, 20: 0, 26: 0})
            self.assertEqual(sum(e[2:] == tuple(value) for e in events), len(programs))
            self.assertEqual(events, [(e[0], len(value), *value) if e[2:] == edits else e for e in active])

    def test_input_probe_requires_independent_matched_recordings(self):
        def capture(programs, label):
            return dict(samples=[dict(program=p, sha256=f"{label}-{p}") for p in programs],
                        preamp=[28, 28], jack_period_frames=512)

        runs = [capture([3, 5], "a"), capture([5], "b"), capture([5], "c"), capture([5], "dry")]
        with (patch("kit_effects.load", side_effect=lambda path, mode: runs[path]),
              patch("kit_effects.reverb_levels", return_value=np.full((9, 2), -96.))):
            self.assertEqual(reverb_inputs(3, [0], [1], [2])[0]["program"], 5)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                reverb_inputs(3, [0], [1], [1])
            with self.assertRaisesRegex(ValueError, "missing"):
                reverb_inputs(3, [0], [1], [])
            runs[2]["jack_period_frames"] = 64
            with self.assertRaisesRegex(ValueError, "settings"):
                reverb_inputs(3, [0], [1], [2])

    def test_input_response_requires_stereo_headroom_and_linear_step(self):
        factory = np.full((9, 2), -50.)
        dry = np.full((9, 2), -95.)
        high, low = factory - 3., factory - 9.
        low[8, 0] = -81.
        row = input_response(5, dry, factory, high, low)
        self.assertEqual(row["candidate_db"], -3)
        self.assertEqual(row["block_ms"], [300, 350])
        short = low.copy()
        short[6:] = -85.
        dry[3, 1] = -69.
        self.assertEqual(input_response(5, dry, factory, high, short)["block_ms"], [200, 250])
        self.assertIsNone(input_response(5, factory, factory, high, low)["candidate_db"])
        high[7, 1] += .3
        low[7, 1] -= .3
        self.assertIsNone(input_response(5, dry, factory, high, low)["candidate_db"])
        self.assertIsNone(input_response(5, dry, factory, high, low - 40.)["candidate_db"])
        self.assertIsNone(input_response(5, dry, factory + 5., factory - 6., factory - 12.)["candidate_db"])
        self.assertIsNone(input_response(5, dry, factory - .5, factory - 6., factory - 12.)["candidate_db"])

    def test_only_master_edits_change_between_schedules(self):
        common = None
        for mode, settings in MODES.items():
            events, meta = acquisition(range(100), mode)
            self.assertEqual([r["program"] for r in meta["takes"]], list(range(100)))
            self.assertTrue(all(a[0] < b[0] for a, b in zip(events, events[1:])))
            self.assertEqual(meta["pad_properties"][50], 1)
            self.assertEqual(meta["pad_properties"][49], 0)
            packets = [event for event in events if event[2] == 240]
            self.assertEqual(len(packets), 300)
            for i, row in enumerate(meta["takes"]):
                self.assertEqual(row["edits"], settings)
                expected = (sound_message("drum", 1, 191), property_message(PAD), property_message(settings))
                for msg, packet in zip(expected, packets[3*i:3*i+3], strict=True):
                    self.assertEqual(tuple(msg), packet[2:])
                    self.assertEqual(len(msg), packet[1])
                    self.assertLess(packet[0], row["midi_frame"])
                self.assertEqual(row["midi_frame"] - packets[3*i+2][0], round(.15 * RATE))
            fixed = [e for e in events if e[2] != 240]
            if common is None:
                common = fixed
            self.assertEqual(fixed, common)
            self.assertEqual(fixed[-1][2:], (201, 0))

    def test_cluster_distinguishes_shape_from_master_level(self):
        rng = np.random.default_rng(8)
        x, y = rng.normal(0, .02, (2, CLIP_FRAMES, 2))
        self.assertEqual(cluster({2: y, 1: x * .25, 45: x, 3: y * 2}),
                         {1: 45, 2: 2, 3: 2, 45: 45})
        # Identical first windows do not justify joining different decays.
        altered = x.copy()
        altered[len(x) // 2:] = y[len(x) // 2:]
        self.assertEqual(cluster({1: x, 2: altered}), {1: 1, 2: 2})

    def test_reject_ambiguous_probes(self):
        for programs, mode in (([], "eq"), ([3, 2], "dry"), ([0, 0], "chain"), ([100], "dry"), ([0], "stock")):
            with self.assertRaises(ValueError):
                acquisition(programs, mode)
