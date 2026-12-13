# SPDX-License-Identifier: GPL-3.0-only

from importlib.util import find_spec
from itertools import combinations
import unittest
from unittest.mock import patch

from pad_effects import SWITCHES, compare, plan
from sample_capture import property_message


class PadEffectsTest(unittest.TestCase):
    def test_switches_preserve_timing_and_kit_reload(self):
        pads = [(42, "drum", 10), (45, "percussion", 3)]
        stock, original = plan(pads, [])
        for size in range(4):
            for disabled in combinations(SWITCHES, size):
                events, meta = plan(pads, disabled)
                self.assertEqual(meta["takes"], original["takes"])
                self.assertEqual([row for row in events if row[2] != 240], stock)
                edits = [row for row in events if row[2] == 240]
                self.assertEqual(len(edits), 2 if disabled else 0)
                for edit, take in zip(edits, meta["takes"]):
                    self.assertEqual(edit[2:], tuple(property_message({SWITCHES[d]: 0 for d in disabled})))
                    self.assertLess(edit[0], take["midi_frame"])
        for invalid in (["compressor", "compressor"], ["bad"]):
            with self.assertRaises(ValueError):
                plan(pads, invalid)
        with self.assertRaises(ValueError):
            plan(pads * 2, [])

    @unittest.skipUnless(find_spec("numpy"), "requires NumPy")
    def test_verified_combinations_require_independent_restoration(self):
        import numpy as np
        from match_preset_audio import CLIP_FRAMES

        pads = [(42, "drum", 10)]
        modes = [combo for n in range(4) for combo in combinations(SWITCHES, n)] + [()]
        runs = []
        for i, mode in enumerate(modes):
            _, meta = plan(pads, mode)
            row, = meta["takes"]
            runs.append((mode, dict(samples=[row | dict(sha256=str(i))], preamp=[28, 28], jack_period_frames=512)))
        source = np.random.default_rng(502).normal(size=(CLIP_FRAMES, 2))
        with (patch("pad_effects.verified_run", side_effect=runs.__getitem__),
              patch("match_preset_audio.load_attack", side_effect=lambda i, _: (source * (2 if i == 1 else 1), 0))):
            report = compare(range(9))
            self.assertTrue(report[-1]["restored"])
            self.assertAlmostEqual(report[1]["strikes"][0]["gain_db"], 6.0206, places=4)
            with self.assertRaisesRegex(ValueError, "reused"):
                compare([*range(8), 0])
            with self.assertRaisesRegex(ValueError, "combination"):
                compare([0, 1, 1, *range(3, 9)])
            runs[-1][1]["preamp"] = [27, 28]
            with self.assertRaisesRegex(ValueError, "settings"):
                compare(range(9))
