# SPDX-License-Identifier: GPL-3.0-only
"""Exercise SR-18 backup framing, page assembly, kits and patterns."""

from struct import pack
import unittest

from inspect_backup import inspect_backup, read_uart
from preset_pattern import preset_pattern
from sound_rom import PATTERN_METER, PATTERN_METER_OFFSET


def message(command, payload):
    return b"\xf0\x00\x00\x0e\x2d" + bytes([command]) + payload + b"\xf7"


def encode(payload):
    groups = []
    for start in range(0, len(payload), 7):
        group = payload[start : start + 7]
        mask = sum(2 ** (6 - index) for index, byte in enumerate(group) if byte >= 128)
        groups.append(bytes([mask, *(byte % 128 for byte in group)]))
    return b"".join(groups)


def checksum(payload):
    return (255 - sum(payload)) % 256


def page(file_type, slot, logical_page, contents):
    header = 0x80000000 + file_type + slot * 16 + logical_page * 2048 + len(contents) * 0x800000
    return pack("<I60s", header, contents.ljust(60, b"\xff"))


def file_pages(file_type, slot, contents):
    contents += bytes([checksum(contents)])
    return [
        page(file_type, slot, index, contents[start : start + 60])
        for index, start in enumerate(range(0, len(contents), 60))
    ]


def backup(pages):
    header = message(4, b"V1.02\0V1.04\n\0")
    messages = []
    for index, payload in enumerate(pages):
        prefix = pack("<HBBH", index, 0, 0, 10 + 2 * index)
        prefix = pack("<HBBH", index, checksum(prefix + payload), 0, 10 + 2 * index)
        messages.append(message(5, encode(prefix + payload)))
    return header + b"".join(messages) + message(6, encode(pack("<H", len(pages))))


class InspectBackupTest(unittest.TestCase):
    def test_compact_kit_and_interleaved_sectors(self):
        header = pack("<8B8s", 3, 0, 24, 14, 2, 3, 103, 80, b"My kit")
        pad = pack("<8sBBHBB", b"Kick", 0xFC, 0xB2, 0xE2A0, 0xFF, 0xD0)
        pages = file_pages(4, 99, header + pad * 24)
        pages.insert(2, file_pages(2, 0, b"unidentified record")[0])
        result = inspect_backup(backup(pages[::-1]))
        self.assertEqual((result["application_version"], result["sound_rom_version"]), ("V1.02", "V1.04"))
        self.assertEqual(result["packet_count"], 7)
        first, last = result["files"]
        self.assertEqual((first["type"], first["bytes"], first["sectors"]), (2, 19, [18]))
        self.assertEqual((last["type"], last["bytes"], last["sectors"]), (4, 352, [22, 20, 16, 14, 12, 10]))
        kit, = result["user_kits"]
        self.assertEqual((kit["slot"], kit["name"], kit["group"]), (99, "My kit", "drum_percussion"))
        self.assertEqual((kit["drum_bass_level"], kit["percussion_level"], kit["effects_indices"]), (99, 80, [2, 3]))
        self.assertEqual(len(kit["pads"]), 24)
        first = kit["pads"][0]
        self.assertEqual(
            first,
            {
                "layer": "drum",
                "pad": 1,
                "multisample_name": "Kick",
                "level": 99,
                "pan": 50,
                "attack": 0,
                "decay": 80,
                "release": 0,
                "tune": -4,
                "filter_frequency": 99,
                "assignment_mode": 5,
                "output": 1,
                "mix_eq": 1,
                "effect_send": 32,
                "raw_hex": pad.hex(),
            },
        )
        self.assertEqual((kit["pads"][12]["layer"], kit["pads"][12]["pad"]), ("percussion", 1))

    def test_bass_and_legacy_version(self):
        header = pack("<8B8s", 1, 0, 1, 16, 0, 0, 0, 0, b"Bass kit")
        pad = pack("<8sBBHBBBB", b"Bass", 72, 80, 0xEA80, 32, 50, 10, 49)
        kit, = inspect_backup(backup(file_pages(5, 7, header + pad)))["user_kits"]
        self.assertEqual((kit["drum_bass_level"], kit["percussion_level"]), (99, 99))
        decoded, = kit["pads"]
        self.assertEqual((decoded["layer"], decoded["attack"], decoded["release"]), ("bass", 10, 49))
        self.assertEqual((decoded["tune"], decoded["assignment_mode"]), (-2, 2))

    def test_user_pattern_tracks_and_tagged_ticks(self):
        header = bytearray(34)
        header[0] = 1
        header[10:18] = b"Probe\0\0\0"
        tracks = pack("<HH4sH4s", 2, 1, b"\x00\x50\x0c\x00", (96 << 2) | 3, b"\x02\x23\x04\x00")
        tracks += pack("<HH4s", 1, (192 << 2) | 1, b"\x01\x50\x0c\x00")
        tracks += bytes(20)
        pattern, = inspect_backup(backup(file_pages(2, 12, bytes(header) + tracks)))["user_patterns"]
        self.assertEqual((pattern["slot"], pattern["name"], pattern["header_hex"]), (12, "Probe", header.hex()))
        self.assertEqual(len(pattern["tracks"]), 12)
        self.assertEqual(pattern["tracks"][0], {"track": 0, "events": [
            {"tick": 0, "tag": 1, "payload_hex": "00500c00"},
            {"tick": 96, "tag": 3, "payload_hex": "02230400"},
        ]})
        self.assertEqual(pattern["tracks"][1]["events"], [{"tick": 192, "tag": 1, "payload_hex": "01500c00"}])
        self.assertTrue(all(not track["events"] for track in pattern["tracks"][2:]))

    def test_copied_pattern_converts_to_preset_track_order(self):
        header = bytearray(34)
        header[:6] = pack("<BBBBH", 1, 5, 8, 3, 109)
        header[10:18] = b"OddMeter"
        tracks = b"".join(pack("<HH4s", 1, (tick << 2) | 1, bytes([tick, 80, 12, 0]))
                          for tick in range(12))
        source, = inspect_backup(backup(file_pages(2, 5, bytes(header) + tracks)))["user_patterns"]
        pattern = preset_pattern(source, "KIT26", "BASS14")
        native = bytes.fromhex(pattern["header_hex"])
        self.assertEqual(pattern["name"], "OddMeter")
        self.assertEqual(PATTERN_METER.unpack_from(native, PATTERN_METER_OFFSET), (1090, 5, 8, 3))
        self.assertEqual(native[0x1c:0x2e], b"KIT26\0\0\0\0BASS14\0\0\0")
        self.assertEqual([t["events"] for t in pattern["tracks"]], [
            [{"tick": tick, "payload_hex": bytes([tick, 80, 12, 0]).hex()}]
            for tick in (0, 1, 2, 3, 4, 8, 5, 6, 7, 9, 10, 11)
        ])
        source["tracks"][8]["events"][0]["tag"] = 3
        with self.assertRaisesRegex(ValueError, "User track 8"):
            preset_pattern(source, "KIT26", "BASS14")

        header[22] = 2
        transposed, = inspect_backup(backup(file_pages(2, 5, bytes(header) + tracks)))["user_patterns"]
        with self.assertRaisesRegex(ValueError, "User transpose"):
            preset_pattern(transposed, "KIT26", "BASS14")

    def test_user_pattern_requires_complete_tracks(self):
        header = b"\x01" + bytes(33)
        for data, error in ((header + b"\x01\x00", "truncated events"),
                            (header + bytes(22), "incomplete track count"),
                            (header + bytes(25), "trailing data")):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                inspect_backup(backup(file_pages(2, 5, data)))

    def test_empty_backup(self):
        result = inspect_backup(backup([]))
        self.assertEqual((result["packet_count"], result["files"], result["user_kits"]), (0, [], []))

    def test_uart_backup_with_empty_rom_version_and_realtime_bytes(self):
        data = backup(file_pages(2, 0, b"data")).replace(b"V1.04\n", b"")
        wire = data[:9] + b"\xf8" + data[9:] + b"\xfe"
        decoded = read_uart(f"{cycle} {byte}\n" for cycle, byte in enumerate(wire, 1))
        self.assertEqual(decoded, data)
        result = inspect_backup(decoded)
        self.assertEqual(result["application_version"], "V1.02")
        self.assertIsNone(result["sound_rom_version"])
        self.assertEqual(result["packet_count"], 1)

    def test_invalid_uart_rows(self):
        for line in ("0", "1 1 1", "2 0xF0", "2 256", "2 -1", "18446744073709551616 2", "0 247"):
            with self.subTest(line=line):
                with self.assertRaisesRegex(ValueError, "line 2"):
                    read_uart(["1 240", line])

    def test_bad_frame_or_packet_count(self):
        data = backup(file_pages(2, 0, b"data"))
        with self.assertRaisesRegex(ValueError, "frame"):
            inspect_backup(data[:-1])
        with self.assertRaisesRegex(ValueError, "packet count"):
            inspect_backup(data[:-10] + message(6, b"\x00\x00\x00"))

    def test_distinguishes_packet_and_file_checksums(self):
        data = bytearray(backup(file_pages(2, 0, b"data")))
        data[data.index(b"\x64", data.index(b"\xf7"))] ^= 1
        with self.assertRaisesRegex(ValueError, "checksum for packet"):
            inspect_backup(data)
        with self.assertRaisesRegex(ValueError, "file checksum"):
            inspect_backup(backup([page(2, 0, 0, b"data\0")]))

    def test_missing_and_duplicate_logical_pages(self):
        first, second = file_pages(2, 0, bytes(range(72)))
        for pages in ([second], [first, first, second]):
            with self.subTest(page_count=len(pages)):
                with self.assertRaisesRegex(ValueError, "missing or duplicate logical page"):
                    inspect_backup(backup(pages))


if __name__ == "__main__":
    unittest.main()
