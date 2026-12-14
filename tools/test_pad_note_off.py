# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from pad_note_off import WIDTH, check_bypass, gate_windows, pair
from sample_capture import DRY_EFFECT_PROPERTIES, property_message


class PadNoteOffTest(unittest.TestCase):
    def test_gate_selection(self):
        first = (WIDTH, "first", {"window_frames": 20 * WIDTH})
        last = (3 * WIDTH, "last", {"window_frames": 20 * WIDTH})
        middle = (3 * WIDTH - 1, "middle", first[2])
        shorter = (WIDTH, "other", {"window_frames": 19 * WIDTH})
        self.assertIsNone(pair([first, middle]))
        self.assertEqual(pair([shorter, middle, first, last]), (first, last))

    def test_bypass_lost_on_program_change(self):
        bypass = property_message(DRY_EFFECT_PROPERTIES)
        strike = [153, 36, 112]
        check_bypass([[201, 0], bypass, strike])
        for messages in ([strike], [bypass, [201, 1], strike], [bypass, [240, 247]]):
            with self.assertRaises(ValueError):
                check_bypass(messages)

    def test_stereo_windows_skip_first_release_block(self):
        held = np.ones((3 * WIDTH, 2))
        short = held.copy()
        short[WIDTH:2 * WIDTH] = 0
        short[2 * WIDTH:] = [0.1, 0.01]
        result = gate_windows(short, held, WIDTH)
        np.testing.assert_allclose(result["short_post"], [-20, -40])
        for field in ("long_post", "short_pre", "long_pre"):
            self.assertEqual(result[field], [0, 0])
        with self.assertRaises(ValueError):
            gate_windows(short[:-1], held, WIDTH)
