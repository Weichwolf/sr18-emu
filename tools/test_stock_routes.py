# SPDX-License-Identifier: GPL-3.0-only

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from sample_capture import DRY_EFFECT_PROPERTIES, property_message
from stock_routes import bypass_frames, choose


class StockRoutesTest(unittest.TestCase):
    def test_master_bypass_ends_on_reload(self):
        def packet(properties):
            data = property_message(properties)
            return " ".join(map(str, (5, len(data), *data))) + "\n"

        payload = ("0 3 153 36 80\n" + packet(DRY_EFFECT_PROPERTIES)
                   + "8 3 153 36 80\n10 2 201 42\n12 3 153 36 80\n")
        self.assertEqual(bypass_frames(payload.encode()), {8})
        with self.assertRaises(ValueError):
            bypass_frames(packet({26: 0}).encode())

    def test_choose_nearest_valid_gate_without_audio_fitting(self):
        row = dict(program=2, layer="drum", pad=1, note=36, velocity=80, midi_frame=0,
                   note_off_frame=11025, usable=True)
        stock = {(2, "drum", 1, 36, 80): (None, row)}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaises(ValueError):
                choose(root, stock)
            for name, delta, gain in (("bypass-a", 20, 28), ("bypass-b", 10, 28), ("bypass-c", 0, 25)):
                path = root / name / "extracted"
                path.mkdir(parents=True)
                manifest = dict(profile="preset-bypass", preamp=[dict(sensitivity_index=gain)] * 2,
                                samples=[row | dict(note_off_frame=11025 + delta), row | dict(usable=False)])
                (path / "manifest.json").write_text(json.dumps(manifest))
            path, = choose(root, stock)
            self.assertEqual(path.parents[1].name, "bypass-b")
