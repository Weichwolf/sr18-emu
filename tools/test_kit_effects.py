# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from kit_effects import MODES, PAD, acquisition, cluster
from match_preset_audio import CLIP_FRAMES
from sample_capture import RATE, property_message, sound_message


class KitEffectsTest(unittest.TestCase):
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
