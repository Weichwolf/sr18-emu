# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic ROMs with literal offsets independent of the inventory code."""

from struct import pack_into
import unittest

from sound_rom import inspect


def fixture():
    image = bytearray(32 * 1024 * 1024)
    pack_into("<I", image, 0x80084, 0x100)
    pack_into("<I", image, 0x80184, 2)
    pack_into("<II8s", image, 0x80188, 0x7FE6C, 0x10203040, b"first\0ab")
    pack_into("<II8s", image, 0x80198, 0x8FE68, 0, b"second")
    # The first sample header ends at a bank boundary. Its two planes
    # must be contiguous in the next bank, with six bytes per plane.
    pack_into("<IHBBI6h", image, 0xFFFF4, 3, 32000, 2, 2, 1, -1, 0, 1, 22, 23, 24)
    pack_into("<IHBBI2h", image, 0x110000, 2, 44100, 1, 2, 0xFFFFFFFF, 100, -100)
    pack_into("<I", image, 0x80054, 0x200)
    pack_into("<I", image, 0x80254, 1)
    pack_into("<II8s", image, 0x80258, 0x9FDA8, 0xAABBCCDD, b"velocity")
    pack_into("<8sBBBBBBhBB", image, 0x120000, b"first\0cd", 8, 89, 1, 62, 24, 67, -300, 48, 45)
    pack_into("<8sBBBBBBhBB", image, 0x120012, b"second", 0, 92, 63, 127, 48, 96, 150, 72, 57)
    pack_into("<BBBB", image, 0x120120, 14, 41, 77, 99)
    # These offsets are relative to the directory field, then relative to
    # each entry. Give the programs distinct MIDI numbers and table indices.
    pack_into("<I", image, 0x80034, 0x300)
    pack_into("<I", image, 0x80334, 1)
    pack_into("<II8s", image, 0x80338, 0xAFCC8, 504, b"testkit")
    pack_into("<BB", image, 0x130000, 95, 78)
    pack_into("<BBBB", image, 0x130012, 0, 0, 62, 24)
    pack_into("<9sBBBBBbBBBBB", image, 0x130018, b"velocity", 92, 50, 0, 99, 11, -3, 99, 4, 0, 1, 25)
    pack_into("<9s", image, 0x130108, b"missing")
    pack_into("<I", image, 0x80014, 0x400)
    pack_into("<I", image, 0x80414, 1)
    pack_into("<II8s", image, 0x80418, 0xBFBE8, 504, b"testbass")
    pack_into("<BBBB", image, 0x140012, 1, 1, 10, 1)
    pack_into("<9s", image, 0x140018, b"velocity")
    return image


class SoundRomTest(unittest.TestCase):
    def test_planes_and_multisample_links(self):
        image = fixture()
        result = inspect(image)
        self.assertEqual(result["sample_table_offset"], 0x80184)
        self.assertEqual(result["multisample_table_offset"], 0x80254)
        first, second = result["samples"]
        self.assertEqual(first["name_bytes_hex"], "6669727374006162")
        self.assertEqual(first["directory_word_04"], 0x10203040)
        self.assertEqual(first["sample_rate_hz"], 32000)
        self.assertEqual(first["channel_offsets"], [0x100000, 0x100006])
        self.assertEqual(first["bytes_per_channel"], 6)
        self.assertEqual(first["loop_index"], 1)
        self.assertEqual(second["channel_offsets"], [0x11000C])
        self.assertIsNone(second["loop_index"])
        program, = result["multisamples"]
        self.assertEqual(program["name"], "velocity")
        self.assertEqual(program["velocity_to_start"], 14)
        self.assertEqual(program["velocity_to_filter"], 41)
        self.assertEqual(program["instrument_type"], 77)
        self.assertEqual(program["unidentified_trailer_hex"], "63")
        layer_a, layer_b, *empty = program["layers"]
        self.assertEqual(layer_a["sample_index"], 0)
        self.assertEqual(layer_a["tune"], -300)
        self.assertEqual(layer_a["unidentified_bytes_hex"], "08")
        self.assertEqual((layer_a["key_low"], layer_a["key_high"], layer_a["root_key"]), (24, 67, 48))
        self.assertEqual(layer_b["sample_index"], 1)
        self.assertEqual(layer_b["velocity_low"], 63)
        self.assertEqual(layer_b["velocity_high"], 127)
        self.assertEqual((layer_b["key_low"], layer_b["key_high"], layer_b["root_key"]), (48, 96, 72))
        self.assertEqual(len(empty), 14)
        self.assertTrue(all(layer["sample_index"] is None for layer in empty))

    def test_program_pad_assignments(self):
        result = inspect(fixture())
        tables = result["program_tables"]
        self.assertEqual(tables["drum_percussion"]["table_offset"], 0x80334)
        self.assertEqual(tables["bass"]["table_offset"], 0x80414)
        self.assertEqual(tables["metronome"]["programs"], [])
        kit, = tables["drum_percussion"]["programs"]
        self.assertEqual(kit["offset"], 0x130000)
        self.assertEqual(kit["index"], 0)
        self.assertEqual((kit["drum_bass_level"], kit["percussion_level"]), (95, 78))
        self.assertEqual(kit["midi_program_number"], 62)
        self.assertEqual(kit["pad_count"], 24)
        drum = kit["pads"][0]
        self.assertEqual((drum["layer"], drum["pad"], drum["multisample_index"]), ("drum", 1, 0))
        self.assertEqual((drum["level"], drum["pan"], drum["tune"], drum["effect_send"]), (92, 50, -3, 25))
        percussion = kit["pads"][12]
        self.assertEqual((percussion["layer"], percussion["pad"]), ("percussion", 1))
        self.assertEqual(percussion["multisample_name"], "missing")
        self.assertIsNone(percussion["multisample_index"])
        bass, = tables["bass"]["programs"]
        self.assertEqual((bass["offset"], bass["midi_program_number"], bass["perc_synth"]), (0x140000, 10, 1))
        self.assertEqual(bass["pads"][0]["multisample_index"], 0)

    def test_invalid_sample_payload_and_format(self):
        image = fixture()
        pack_into("<I", image, 0xFFFF4, 0x2000000)
        with self.assertRaisesRegex(ValueError, "read outside the ROM"):
            inspect(image)
        pack_into("<I", image, 0xFFFF4, 3)
        image[0xFFFFB] = 3
        with self.assertRaisesRegex(ValueError, "unsupported sample format"):
            inspect(image)

    def test_invalid_directory(self):
        image = fixture()
        pack_into("<I", image, 0x80184, 1001)
        with self.assertRaisesRegex(ValueError, "capacity 1000"):
            inspect(image)
        pack_into("<I", image, 0x80184, 2)
        pack_into("<I", image, 0x80198, 0x8FE69)
        with self.assertRaisesRegex(ValueError, "unaligned record offset"):
            inspect(image)

    def test_application_update_cannot_be_used_as_a_sound_rom(self):
        with self.assertRaisesRegex(ValueError, "expected a flat 33554432-byte sound ROM"):
            inspect(bytes(327632))


if __name__ == "__main__":
    unittest.main()
