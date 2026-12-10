# SPDX-License-Identifier: GPL-3.0-only
"""Check sample alignment and retain competing firmware indices."""

import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from sample_capture import RATE


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the preset matcher")
class MatchPresetAudioTest(unittest.TestCase):
    def test_alignment_and_second_window(self):
        import numpy as np
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, ReferenceAudio, WINDOW

        rng = np.random.default_rng(72)
        samples = rng.normal(0, 0.01, (CLIP_FRAMES, 2)).astype(np.float32)
        shifted = np.roll(samples * 2, shift=53, axis=0)
        different_decay = shifted.copy()
        different_decay[ALIGNMENT + WINDOW + 53 :] *= -1
        comparison = ReferenceAudio([shifted, different_decay])
        shift, attack, decay, gain = comparison.compare(samples)
        self.assertEqual(list(shift), [53, 53])
        np.testing.assert_allclose(attack, [1, 1], atol=1e-6)
        np.testing.assert_allclose(decay, [1, -1], atol=1e-6)
        np.testing.assert_allclose(gain, [-6.0206, -6.0206], atol=1e-5)

    def test_aliases_survive_until_another_velocity_distinguishes_them(self):
        import numpy as np
        from match_preset_audio import compare_presets

        rng = np.random.default_rng(18)
        quiet = np.zeros((2400, 2), dtype=np.int32)
        first = rng.integers(-500000, 500000, (11000, 2), dtype=np.int32)
        second = rng.integers(-500000, 500000, (11000, 2), dtype=np.int32)
        attack = np.concatenate([quiet, first, quiet])
        another = np.concatenate([quiet, second, quiet])
        overlapping = attack.copy()
        overlapping[:500] = first[:500] * 3
        header = {
            "sample_rate_hz": RATE, "octa_inputs": [5, 6], "channels": 2, "pcm_bits": 24,
            "xruns": 0, "dropped_midi_events": 0, "effect_properties": {}, "preamp": [],
        }

        def write_manifest(path, profile, properties, takes):
            path.parent.mkdir(parents=True)
            rows = []
            for index, (samples, fields) in enumerate(takes):
                wav_path = path.parent / f"{index}.wav"
                pcm = samples.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
                with wave.open(str(wav_path), "wb") as wav:
                    wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                    wav.writeframes(pcm)
                rows.append({
                    **fields, "layer": "drum", "pad": 1, "repeat": 1, "usable": True,
                    "sha256": hashlib.sha256(wav_path.read_bytes()).hexdigest(), "file": wav_path.name,
                    "frames": len(samples),
                })
            path.write_text(json.dumps(header | {
                "profile": profile, "pad_properties": properties, "samples": rows,
            }), encoding="utf-8")

        with TemporaryDirectory() as directory:
            root = Path(directory)
            reference = root / "corpus/indexed/extracted/manifest.json"
            write_manifest(reference, "dry", {"40": 72}, [
                (attack, {"requested_multisample_index": 8, "velocity": 48, "note": 36}),
                (attack // 2, {"requested_multisample_index": 9, "velocity": 48, "note": 36}),
                (overlapping, {"requested_multisample_index": 10, "velocity": 48, "note": 36}),
                (attack, {"requested_multisample_index": 8, "velocity": 112, "note": 36}),
                (another, {"requested_multisample_index": 9, "velocity": 112, "note": 36}),
            ])
            preset = root / "preset/manifest.json"
            write_manifest(preset, "preset-dry", {"drum": {"40": 72}}, [
                (np.roll(attack, 81, axis=0), {"program": 6, "velocity": 48, "note": 41}),
                (attack, {"program": 6, "velocity": 112, "note": 41}),
            ])
            report = compare_presets(root / "corpus", [preset], 0.995)
            self.assertEqual(report["pads"][0]["consistent_indices"], [8])
            self.assertEqual(
                {candidate["index"] for candidate in report["takes"][0]["candidates"]}, {8, 9},
            )
            self.assertEqual(report["takes"][0]["best_candidate"]["reference_delay_frames"], -81)
            self.assertEqual(report["takes"][1]["reference_indices_compared"], 2)
            excluded, = report["excluded_reference_takes"]
            self.assertEqual((excluded["index"], excluded["velocity"]), (10, 48))

            changed = reference.parent / "0.wav"
            changed.write_bytes(changed.read_bytes() + b"\0")
            with self.assertRaisesRegex(ValueError, "recording hash changed"):
                compare_presets(root / "corpus", [preset], 0.995)


if __name__ == "__main__":
    unittest.main()
