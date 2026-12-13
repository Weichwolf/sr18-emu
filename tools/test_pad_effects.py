# SPDX-License-Identifier: GPL-3.0-only

from importlib.util import find_spec
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from pad_effects import SWITCHES, compare, compare_gates, plan
from sample_capture import RATE, property_message


class PadEffectsTest(unittest.TestCase):
    @unittest.skipUnless(find_spec("numpy"), "requires NumPy")
    def test_matched_hardware_gates(self):
        import numpy as np
        from capture_audio import PRE_ROLL

        signal = np.zeros((PRE_ROLL + RATE * 6 // 5, 2))
        signal[PRE_ROLL + 1000:] = np.random.default_rng(516).normal(0, .02, (RATE * 6 // 5 - 1000, 2))
        runs = {}
        with TemporaryDirectory() as tmp, patch("pad_effects.verified_run", side_effect=runs.__getitem__):
            for gate in (350, 120):
                _, meta = plan([(1, "drum", 1)], ["reverb"], 112, gate, 1200)
                take, = meta["takes"]
                take.update(file=f"{gate}.wav", sha256=str(gate))
                if gate == 120:
                    signal[-RATE // 4:, 0] *= .5
                with wave.open(str(Path(tmp) / take["file"]), "wb") as audio:
                    audio.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                    pcm = np.rint(signal * (1 << 23)).astype("<i4")
                    audio.writeframes(pcm.view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
                runs[Path(tmp) / str(gate)] = (("reverb",), dict(samples=[take], preamp=[28, 28],
                                                               jack_period_frames=512))
            long, short = runs
            row, = compare_gates(long, short)
            self.assertAlmostEqual(row["attack_gain_db"][0], 0, places=4)
            self.assertAlmostEqual(row["tail_db"], 6.0206, places=3)
            block = row["worst_block"]
            self.assertLess(block["short_dbfs"][0], block["long_dbfs"][0])
            with self.assertRaisesRegex(ValueError, "longer"):
                compare_gates(short, long)
            take["velocity"] -= 1
            with self.assertRaisesRegex(ValueError, "targets"):
                compare_gates(long, short)
            take["velocity"] += 1
            take["sha256"] = "350"
            with self.assertRaisesRegex(ValueError, "reused"):
                compare_gates(long, short)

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
