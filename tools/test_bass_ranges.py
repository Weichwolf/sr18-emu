# SPDX-License-Identifier: GPL-3.0-only
import unittest

from bass_ranges import expand
from sound_rom import LAYER


def anchors(note):
    return [dict(sample="bass", keys=[note, note], velocity=[v, v], level=99, root=52)
            for v in (80, 48, 112)]


def packed(layers):
    return b"".join(LAYER.pack(t["sample"].encode(), 0, t["level"], *t["velocity"], *t["keys"],
                               0, t["root"], 0) for t in layers)


class BassRangesTest(unittest.TestCase):
    def test_interleaved_keys(self):
        layers = [item for pair in zip(anchors(43), anchors(52), strict=True) for item in pair]
        result, raw = expand(layers, packed(layers))
        self.assertEqual(result, [dict(layer, velocity=[1, 127]) for layer in layers[:2]])
        self.assertEqual(raw, packed(result) + bytes(4 * LAYER.size))
        self.assertEqual(layers[0]["velocity"], [80, 80])

    def test_preserve_different_layers(self):
        for change in (dict(level=98), dict(sample="other"), dict(root=43), dict(velocity=[1, 80])):
            layers = anchors(52)
            layers[0].update(change)
            self.assertEqual(expand(layers, packed(layers)), (layers, packed(layers)))

    def test_preserve_overlapping_key_map(self):
        layers = anchors(52) + [dict(anchors(43)[0], keys=[40, 60])]
        self.assertEqual(expand(layers, packed(layers)), (layers, packed(layers)))

    def test_reject_changed_packed_byte(self):
        layers = anchors(60)
        raw = bytearray(packed(layers))
        raw[LAYER.size + 8] = 1
        with self.assertRaisesRegex(ValueError, "packed anchor"):
            expand(layers, raw)
