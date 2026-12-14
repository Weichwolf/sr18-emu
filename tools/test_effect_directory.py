# SPDX-License-Identifier: GPL-3.0-only

from struct import pack
import unittest

from effect_directory import EDITORS, GROUPS, decode_record, directory
from firmware import BLOCK_HEADER, FINAL, IGNORE, ZERO_FILL
from sample_capture import property_message


def block(address, data, flags=0):
    return BLOCK_HEADER.pack(address, len(data), flags) + (b"" if flags & ZERO_FILL else data)


def fixture():
    stream = bytearray()
    number = 0
    for index, (group, count) in enumerate(zip(GROUPS, (19, 6, 11), strict=True)):
        editor = 0x1000 + 16 * index
        pages = 0x2000 + 128 * index
        stream += block(EDITORS + 4 * index, pack("<I", editor))
        stream += block(editor + 8, pack("<II", pages, count))
        for slot in range(count):
            number += 1
            page = 0x3000 + 16 * number
            widget = 0x4000 + 8 * number
            descriptor = (0xff803000 if number <= 14 else 0x5000) + 24 * number
            string = 0x6000 + 32 * number
            stream += block(pages + 4 * slot, pack("<I", page))
            stream += block(page + 12, pack("<I", widget))
            stream += block(widget + 4, pack("<I", descriptor))
            stream += block(descriptor, pack("<4I", 0x8000 + number * 2, 0, string, number))
            stream += block(string, f"FX_{group.upper()}_{number}\0".encode())
    return stream


class EffectDirectoryTest(unittest.TestCase):
    def test_sparse_loader_and_overlays(self):
        stream = fixture()
        result = directory(stream + block(EDITORS, bytes(4), FINAL | IGNORE))
        self.assertEqual([len(result[name]) for name in GROUPS], [19, 6, 11])
        self.assertEqual(result["reverb"][13]["descriptor"], 0xff803150)
        self.assertEqual(result["reverb"][14]["descriptor"], 0x5168)
        self.assertEqual(result["eq"][-1]["id"], 36)
        for address, data, flags in ((EDITORS, bytes(1), ZERO_FILL),
                                     (EDITORS, pack("<I", 3), 0),
                                     (0x100c, pack("<I", 18), 0),
                                     (0x5168 + 12, pack("<I", 20), 0)):
            with self.assertRaises(ValueError):
                directory(stream + block(address, data, FINAL | flags))

    def test_record_order_and_signed_encoding(self):
        entries = [dict(id=i, name=f"x{i}") for i in (20, 21, 22)]
        data = property_message({20: 1, 21: -90, 22: 2000})
        self.assertEqual(decode_record(data, entries), dict(x20=1, x21=-90, x22=2000))
        for index, replacement in ((0, 1), (6, 1), (7, 21), (8, 128), (9, 128), (10, 4), (-1, 0)):
            broken = bytearray(data)
            broken[index] = replacement
            with self.assertRaises(ValueError):
                decode_record(broken, entries)
        with self.assertRaises(ValueError):
            decode_record(data[:-1], entries)
