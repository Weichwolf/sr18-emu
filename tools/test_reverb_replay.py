# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from kit_effects import NETWORK_PROBES, acquisition
from reverb_replay import RATE, compare
from sample_capture import property_message


class ReplayTest(unittest.TestCase):
    def test_replay_sets_only_five_additional_properties_per_kit(self):
        programs = sorted(NETWORK_PROBES)
        active, original = acquisition(programs, "send")
        events, edited = acquisition(programs, "network-replay")
        self.assertEqual(original["pad_properties"], edited["pad_properties"])
        packets = []
        for k, row in zip(programs, edited["takes"], strict=True):
            settings = dict(zip((7, 8, 9, 13, 14), NETWORK_PROBES[k], strict=True)) | {20: 0, 26: 0}
            self.assertEqual(row["program"], k)
            self.assertEqual(row["edits"], settings)
            packets.append(property_message(settings))
        old = tuple(property_message({20: 0, 26: 0}))
        expected = []
        for event in active:
            if event[2:] == old:
                packet = packets.pop(0)
                event = (event[0], len(packet), *packet)
            expected.append(event)
        self.assertEqual(packets, [])
        self.assertEqual(events, expected)
        with self.assertRaisesRegex(ValueError, "no measured"):
            acquisition([85], "network-replay")

    def test_stereo_tail_requires_shape_and_late_level(self):
        dry = np.zeros((RATE, 2))
        dry[256] = 1.
        wet = np.zeros((4 * RATE, 2))
        wet[256] = 1.
        self.assertFalse(compare(dry, wet, wet)["consistent"])
        wet[RATE // 4] = .1
        wet[3 * RATE] = .02
        self.assertTrue(compare(dry, wet, np.roll(wet, 8, axis=0))["consistent"])
        later = wet.copy()
        later[3 * RATE, 1] *= .5
        self.assertFalse(compare(dry, wet, later)["consistent"])
        inverted = wet.copy()
        inverted[RATE // 4, 0] *= -1
        self.assertFalse(compare(dry, wet, inverted)["consistent"])
