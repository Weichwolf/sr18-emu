# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from reverb_timing import RATE, measure, predelay
from kit_effects import acquisition
from sample_capture import property_message


class ReverbTimingTest(unittest.TestCase):
    def test_probe_edits_only_predelay(self):
        active, first = acquisition([11, 85], "send")
        zero, second = acquisition([11, 85], "zero-predelay")
        self.assertEqual(first["pad_properties"], second["pad_properties"])
        edits = tuple(property_message({20: 0, 26: 0}))
        value = property_message({10: 0, 20: 0, 26: 0})
        self.assertEqual(sum(e[2:] == edits for e in active), 2)
        self.assertEqual(zero, [(e[0], len(value), *value) if e[2:] == edits else e for e in active])

    def test_delay_is_relative_to_direct_arrival(self):
        dry = np.zeros((RATE, 2))
        dry[256] = 1.
        wet = dry.copy()
        wet[8400] = [.5, -.25]
        later = dry.copy()
        later[9230] = [.5, -.25]
        row = measure(dry, np.roll(later, -9, axis=0), np.roll(wet, 28, axis=0))
        self.assertEqual(row["direct_frames"], [-9, 28])
        self.assertEqual(row["delay_frames"], 830)
        self.assertEqual(row["tail_frames"], 830)
        self.assertEqual(measure(dry, wet, wet)["delay_frames"], 0)
        self.assertIsNone(measure(dry, dry, dry)["delay_frames"])
        with self.assertRaisesRegex(ValueError, "silent"):
            measure(dry * [1, 0], later, wet)

    def test_first_stereo_peak_precedes_louder_reflection(self):
        dry = np.zeros((RATE, 2))
        dry[256] = 1.
        wet = dry.copy()
        wet[264] = [2., 1.5]
        wet[8400] = [.5, -.25]
        self.assertEqual(measure(dry, wet, wet)["direct_frames"], [0, 0])
        dry[8300] = 1.
        self.assertIsNone(measure(dry, dry, dry)["delay_frames"])

    def test_firmware_units_and_minimum_delay(self):
        self.assertEqual(predelay(822, "zero-predelay"), 19)
        self.assertEqual(predelay(394, "ten-predelay"), 19)
        self.assertEqual(predelay(-429, "ten-predelay"), 0)
        self.assertIsNone(predelay(830, "zero-predelay"))
        self.assertIsNone(predelay(None, "zero-predelay"))
        self.assertIsNone(predelay(0, "send-minus6"))
