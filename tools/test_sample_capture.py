# SPDX-License-Identifier: GPL-3.0-only
"""Verify the MIDI bytes and spacing of the sample capture plan."""

import unittest

from sample_capture import acquisition, sound_message


class SampleCaptureTest(unittest.TestCase):
    def test_sound_selection_matches_hardware_probe(self):
        self.assertEqual(sound_message("drum", 1, 72), bytes.fromhex(
            "f0 00 00 0e 2d 07 02 25 00 00 00 02 26 00 00 00 02 27 48 00 00 f7"
        ))
        self.assertEqual(sound_message("bass", 1, 572), bytes.fromhex(
            "f0 00 00 0e 2d 07 02 25 02 00 00 02 26 00 00 00 02 27 3c 04 00 f7"
        ))

    def test_one_sound_per_window_and_factory_reload(self):
        events, plan = acquisition((65, 72), "drum", 1, 10, 36, 0, (48, 80), 1500, 500)
        self.assertEqual([take["requested_multisample_index"] for take in plan["takes"]], [65, 65, 72, 72])
        self.assertEqual([take["velocity"] for take in plan["takes"]], [48, 80, 48, 80])
        self.assertEqual([take["midi_frame"] for take in plan["takes"]], [48510, 119070, 194040, 264600])
        self.assertEqual(events[0][1:], (3, 0xB9, 0, 0))
        self.assertEqual(events[2][1:], (2, 0xC9, 0))
        self.assertEqual(events[-4][1:], (2, 0xC9, 10))
        self.assertEqual(events[-1][1:], (2, 0xC9, 0))
        self.assertLess(events[-1][0], plan["seconds"] * 44100)

    def test_rejects_values_outside_firmware_index_space(self):
        with self.assertRaises(ValueError):
            sound_message("drum", 1, 1500)
        with self.assertRaises(ValueError):
            sound_message("drum", 0, 72)


if __name__ == "__main__":
    unittest.main()
