# SPDX-License-Identifier: GPL-3.0-only
"""Independent stereo attack averages and evidence checks."""

from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from capture_audio import RATE


@unittest.skipUnless(find_spec("numpy"), "requires NumPy")
class PadRepeatsTest(unittest.TestCase):
    def test_alignment_keeps_level_and_detects_a_single_changed_hit(self):
        import numpy as np
        from match_preset_audio import CLIP_FRAMES
        from pad_repeats import compare_repeats

        rng = np.random.default_rng(500)
        source = rng.normal(size=(CLIP_FRAMES, 2))
        source[:300] = source[-300:] = 0
        pairs = []
        for i in range(6):
            a = np.roll(source, i * 7, axis=0)
            b = np.roll(source, -i * 5, axis=0)
            pairs.append(((a, a), (b, b)))
        self.assertTrue(compare_repeats(pairs)["passed"])
        with self.assertRaisesRegex(ValueError, "six independent"):
            compare_repeats(pairs[:-1])
        a, b = pairs[-1]
        louder = b[1] * 1.02
        result = compare_repeats(pairs[:-1] + [(a, (b[0], louder))])
        self.assertFalse(result["passed"])
        self.assertGreater(result["individual"]["paired"][-1]["gain_db"], .16)
        self.assertLess(result["checks"]["substitution"]["gain_db"], .05)
        # Agreement after filtering alone must not suffice.
        changed = [(x, (y[0] * 1.02, y[1])) for x, y in pairs]
        self.assertFalse(compare_repeats(changed)["passed"])

    def test_constant_baseline_cannot_hide_or_impersonate_an_attack(self):
        import numpy as np
        from pad_repeats import fixed_attack
        from capture_audio import PRE_ROLL

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            take = dict(file="clip.wav", midi_frame=100, note_off_frame=RATE)
            samples = np.full(RATE // 2, 40000)
            for audible in (False, True):
                if audible:
                    samples[PRE_ROLL + 1536:PRE_ROLL + 3536] += np.tile([-3000, 3000], 1000)
                with wave.open(str(path.parent / take["file"]), "wb") as wav:
                    wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                    wav.writeframes(b"".join(int(s).to_bytes(3, "little", signed=True) * 2 for s in samples))
                if not audible:
                    with self.assertRaisesRegex(ValueError, "pre-roll"):
                        fixed_attack(path, take, 1536)
                else:
                    raw, filtered = fixed_attack(path, take, 1536)
                    self.assertGreater(np.std(raw), .0001)
                    self.assertGreater(np.std(filtered), .0001)
            with self.assertRaisesRegex(ValueError, "note off"):
                fixed_attack(path, take | dict(note_off_frame=5000), 1536)
            with self.assertRaisesRegex(ValueError, "outside"):
                fixed_attack(path, take, 0)

    def test_recorded_preamp_and_period_must_match_the_manifest(self):
        from pad_repeats import checked_run

        manifest = dict(source_frame_count=44100, jack_period_frames=512, preamp=[28, 28])
        with TemporaryDirectory() as tmp, patch("pad_repeats.verified_probe", return_value=manifest):
            folder = Path(tmp)
            path = folder / "extracted" / "manifest.json"
            (folder / "capture.log").write_text(
                "JACK period 512\nWrote 44100 frames, 0 xruns, 0 dropped MIDI events\n")
            (folder / "preamp.json").write_text("[28,28]")
            self.assertEqual(checked_run(path), manifest)
            (folder / "preamp.json").write_text("[29,28]")
            with self.assertRaisesRegex(ValueError, "preamp"):
                checked_run(path)
            manifest["jack_period_frames"] = 64
            with self.assertRaisesRegex(ValueError, "receipt"):
                checked_run(path)

    def test_grid_checks_independence_balance_setup_and_index(self):
        from pad_repeats import analyze

        def run(n):
            rows = [dict(program=42, layer="drum", pad=10, midi_frame=100, note_off_frame=40000,
                         window_frames=RATE, velocity=(48, 80, 112)[n % 3], sha256=f"{n}-{i}")
                    for i in range(2)]
            rows[1]["requested_multisample_index"] = 351
            return dict(preamp=[28, 28], jack_period_frames=512, samples=rows)

        runs = [run(i) for i in range(18)]
        with (patch("pad_repeats.checked_run", side_effect=runs.__getitem__),
              patch("pad_repeats.fixed_attack"),
              patch("pad_repeats.compare_repeats", return_value=dict(passed=True)) as compare):
            self.assertEqual(analyze(range(18), 1536)[0]["index"], 351)
            compare.return_value = dict(passed=False)
            self.assertIsNone(analyze(range(18), 1536)[0]["index"])
            with self.assertRaisesRegex(ValueError, "reused"):
                analyze([0, 0], 1536)
            with self.assertRaisesRegex(ValueError, "balanced"):
                analyze(range(17), 1536)
            runs[-1]["samples"][1]["requested_multisample_index"] = 352
            with self.assertRaisesRegex(ValueError, "single proposed"):
                analyze(range(18), 1536)
            runs[-1]["preamp"] = [29, 29]
            with self.assertRaisesRegex(ValueError, "settings"):
                analyze(range(18), 1536)
