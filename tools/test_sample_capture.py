# SPDX-License-Identifier: GPL-3.0-only
"""Verify the MIDI bytes and spacing of the sample capture plan."""

import unittest

from sample_capture import acquisition, property_message, restore_midi, sound_message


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

    def test_signed_values_and_packet_limit(self):
        self.assertEqual(property_message({42: -12}), bytes.fromhex("f0 00 00 0e 2d 07 02 2a 74 7f 03 f7"))
        with self.assertRaises(ValueError):
            property_message(dict.fromkeys(range(1, 13), 0))
        with self.assertRaises(ValueError):
            property_message({42: 32768})

    def test_dry_bass_profile_and_repeat_spacing(self):
        events, plan = acquisition([585], "bass", 1, 1, 52, 0, (48, 112), 2400, 1700,
                                   profile="dry", repeats=2)
        self.assertEqual([take["repeat"] for take in plan["takes"]], [1, 2, 1, 2])
        self.assertEqual([take["velocity"] for take in plan["takes"]], [48, 48, 112, 112])
        self.assertEqual(plan["pad_properties"][45], 0)
        self.assertEqual(plan["effect_properties"], {1: 0, 20: 0, 26: 0})
        self.assertEqual(events[4][1:], (57, *property_message(plan["pad_properties"])))
        self.assertEqual(events[5][1:], (22, *property_message(plan["effect_properties"])))
        self.assertEqual(events[6], (62622, 3, 0x90, 52, 48))
        self.assertEqual(events[7], (137592, 3, 0x80, 52, 0))
        self.assertEqual(events[-1][1:], (2, 0xC0, 0))

    def test_interleaves_note_lengths_for_each_repeat(self):
        events, plan = acquisition([1], "drum", 1, 10, 36, 0, (80,), 2000,
                                   (95, 250, 1100), profile="dry", repeats=2)
        self.assertEqual([take["repeat"] for take in plan["takes"]], [1, 1, 1, 2, 2, 2])
        expected_lengths = [4190, 11025, 48510] * 2
        for take, length in zip(plan["takes"], expected_lengths, strict=True):
            start, end = take["midi_frame"], take["note_off_frame"]
            self.assertEqual(end - start, length)
            self.assertIn((start, 3, 0x99, 36, 80), events)
            self.assertIn((end, 3, 0x89, 36, 0), events)
        self.assertLess(events[-1][0], plan["seconds"] * 44100)

    def test_requires_a_capture_window_beyond_each_note_length(self):
        for lengths in ((), (95, 0), (95, 2000), (95, 2100)):
            with self.subTest(lengths=lengths), self.assertRaisesRegex(ValueError, "each positive note length"):
                acquisition([1], "drum", 1, 10, 36, 0, (80,), 2000, lengths)

    def test_restore_file_reloads_factory_kit(self):
        self.assertEqual(restore_midi(10, 0), bytes.fromhex(
            "4d546864 00000006 0000 0001 007d 4d54726b 0000001a "
            "00 b9 00 00 02 b9 20 00 02 c9 0a 47 b9 00 00 02 b9 20 00 02 c9 00 19 ff 2f 00"
        ))

    def test_restore_file_reloads_each_distinct_channel(self):
        self.assertEqual(restore_midi(10, 0, [10, 1]), bytes.fromhex(
            "4d546864 00000006 0000 0001 007d 4d54726b 00000030 "
            "00 b9 00 00 02 b9 20 00 02 c9 0a 02 b0 00 00 02 b0 20 00 02 c0 0a "
            "41 b9 00 00 02 b9 20 00 02 c9 00 02 b0 00 00 02 b0 20 00 02 c0 00 19 ff 2f 00"
        ))


if __name__ == "__main__":
    unittest.main()
