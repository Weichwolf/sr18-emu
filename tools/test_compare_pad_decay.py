# SPDX-License-Identifier: GPL-3.0-only
"""Verify paired measurements and conservative decay selection."""

from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave


@unittest.skipUnless(find_spec("numpy"), "NumPy is required for decay matching")
class DecayTest(unittest.TestCase):
    def test_both_velocities_must_resolve_the_same_code(self):
        from compare_pad_decay import select

        scores = [dict(velocity=v, decay=c, attack=.995, rms_error_db=error)
                  for v in (64, 96) for c, error in [(70, .02), (71, .12)]]
        self.assertEqual(select(scores), 70)
        self.assertIsNone(select(scores[:2]))
        for update in (dict(attack=.994), dict(rms_error_db=.03), dict(rms_error_db=None)):
            self.assertIsNone(select([scores[0] | update, *scores[1:]]))
        for error in (.08, .001):
            self.assertIsNone(select([*scores[:3], scores[3] | dict(rms_error_db=error)]))

    def test_decay_selection_checks_all_requested_velocities(self):
        from compare_pad_decay import select

        velocities = (48, 80, 112)
        rows = [dict(velocity=v, decay=c, attack=.999, rms_error_db=error)
                for v in velocities for c, error in ((76, .025), (77, .003), (78, .021))]
        self.assertEqual(select(rows, velocities), 77)
        self.assertIsNone(select(rows[:-3], velocities))
        rows[-1]["rms_error_db"] = .0005
        self.assertIsNone(select(rows, velocities))

    def test_short_fractional_comparison_of_a_fast_strike(self):
        import numpy as np
        from compare_pad_decay import FRAMES, compare
        from match_preset_audio import ALIGNMENT, RATE

        def strike(delay):
            t = (np.arange(FRAMES) - ALIGNMENT - delay) / RATE
            envelope = np.exp(-100 * np.maximum(0, t)) * np.clip(2000 * t, 0, 1)
            mono = envelope * (np.sin(2 * np.pi * 2543 * t) + np.sin(2 * np.pi * 1331 * t))
            return mono[:, None] * [0.01, 0.005]

        original, shifted = strike(0), strike(0.375)
        self.assertIsNone(compare(original, shifted)["rms_error_db"])
        score = compare(original, shifted, short=True)
        self.assertGreaterEqual(score["bins"], 4)
        self.assertLess(score["rms_error_db"], 0.01)
        quieter = compare(original, shifted * 0.9, short=True)
        self.assertGreater(quieter["rms_error_db"], 0.9)
        self.assertAlmostEqual(quieter["attack_gain_db"], 20 * np.log10(.9), places=2)

    def test_long_stereo_comparison(self):
        import numpy as np
        from capture_audio import file_hash, PRE_ROLL, RATE
        from compare_pad_decay import analyze

        rng = np.random.default_rng(12)
        samples = []
        manifest = dict(sample_rate_hz=RATE, octa_inputs=[5, 6], channels=2, pcm_bits=24, xruns=0,
                        dropped_midi_events=0, profile="preset-decay-test", samples=samples,
                        effect_properties={"1": 0, "20": 0, "26": 0})
        with TemporaryDirectory() as folder:
            path = Path(folder) / "manifest.json"
            for velocity in (64, 96):
                source = rng.normal(0, 100000, (RATE, 2))
                for code in (None, 70, 71):
                    signal = source.copy()
                    if code == 71:
                        signal[RATE // 3:] *= .8
                    signal += rng.normal(0, 1, signal.shape)
                    raw = signal.astype("<i4").view("u1").reshape(-1, 4)[:, :3].tobytes()
                    wav = path.parent / f"{velocity}-{code}.wav"
                    with wave.open(str(wav), "wb") as stream:
                        stream.setparams((2, 3, RATE, 0, "NONE", "not compressed"))
                        stream.writeframes(bytes(6 * PRE_ROLL) + raw)
                    samples.append(dict(program=3, layer="drum", pad=2, note=38, velocity=velocity,
                                        test_decay=code, usable=True, midi_frame=0, note_off_frame=RATE,
                                        frames=PRE_ROLL + RATE, file=wav.name, sha256=file_hash(wav)))
            path.write_text(json.dumps(manifest))
            self.assertEqual(analyze(path)["pads"][0]["decay"], 70)
            short = analyze(path, short=True)
            self.assertEqual(short["window_ms"], 10)
            self.assertIsNone(short["pads"][0]["decay"])
            samples.pop()
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "both velocities"):
                analyze(path)
