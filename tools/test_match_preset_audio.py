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
    def test_attack_leaders_choose_distinct_indices_and_keep_tail_evidence(self):
        from match_preset_audio import rank_indices

        rows = [dict(index=7, score=0.81, attack_correlation=1.0),
                dict(index=7, score=0.997, attack_correlation=0.999),
                dict(index=9, score=0.998, attack_correlation=0.998),
                dict(index=8, score=0.82, attack_correlation=0.998)]
        self.assertEqual(rank_indices(rows, "attack_correlation"), [rows[0], rows[3], rows[2]])
        self.assertEqual(rank_indices(rows), [rows[2], rows[1], rows[3]])

    def test_fractional_windows_preserve_frames_and_channels(self):
        import numpy as np
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, PHASES, WINDOW, ReferenceAudio

        reference = ReferenceAudio(np.zeros((3, CLIP_FRAMES, 2), dtype=np.float32))
        shape = (3, PHASES, CLIP_FRAMES, 2)
        reference.subframes = np.arange(np.prod(shape), dtype=np.float32).reshape(shape)
        rows = np.array([2, 0, 2, 1])
        frames = np.array([0, ALIGNMENT, 2 * ALIGNMENT, 1])
        phases = np.array([0, PHASES - 1, 3, 6])
        for offset in (0, WINDOW):
            expected = np.stack([reference.subframes[r, p, f + offset:f + offset + WINDOW]
                                 for r, f, p in zip(rows, frames, phases, strict=True)])
            np.testing.assert_array_equal(reference.fractional_samples(rows, frames, phases, offset), expected)

    def test_calibration_precedes_absolute_onset_floor(self):
        import numpy as np
        from capture_audio import file_hash, PRE_ROLL
        from match_preset_audio import CLIP_FRAMES, MissingAttack, load_attack

        with TemporaryDirectory() as folder:
            recording = Path(folder) / "quiet.wav"
            with wave.open(str(recording), "wb") as stream:
                stream.setparams((2, 3, RATE, 0, "NONE", "not compressed"))
                stream.writeframes(bytes(6 * PRE_ROLL))
                stream.writeframes((512).to_bytes(3, "little") * (4 * CLIP_FRAMES))
            take = dict(file=recording.name, sha256=file_hash(recording), frames=PRE_ROLL + 2 * CLIP_FRAMES)
            manifest = recording.parent / "manifest.json"
            with self.assertRaises(MissingAttack):
                load_attack(manifest, take)
            clip, onset = load_attack(manifest, take, calibration_gain=-4.0)
            self.assertGreaterEqual(onset, PRE_ROLL)
            self.assertEqual(clip.shape, (CLIP_FRAMES, 2))
            self.assertEqual(clip.min(), -4 * 512 / 2**23)
            for gain in (0, np.nan, np.inf):
                with self.assertRaisesRegex(ValueError, "calibration gain"):
                    load_attack(manifest, take, calibration_gain=gain)

    def test_constant_stereo_offset_does_not_mask_an_attack(self):
        import numpy as np
        from capture_audio import PRE_ROLL
        from match_preset_audio import CLIP_FRAMES, attack_samples

        def pcm24(samples):
            return b"".join(int(value).to_bytes(3, "little", signed=True) for value in samples.flat)

        signal = np.zeros((PRE_ROLL + 2 * CLIP_FRAMES, 2), dtype=np.int32)
        first = PRE_ROLL + 2 * (RATE // 1000)
        signal[first::2] = (12000, -11000)
        signal[first + 1::2] = (-12000, 11000)
        offset = (4700, -5100)
        _, clean_onset = attack_samples(pcm24(signal))
        samples, biased_onset = attack_samples(pcm24(signal + offset))
        self.assertEqual(clean_onset, biased_onset)
        np.testing.assert_allclose(samples[0], np.asarray(offset) / 2**23)

    def test_repeat_averages_preserve_a_different_decay(self):
        import numpy as np
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, WINDOW, repeat_correlations

        rng = np.random.default_rng(12)
        original = rng.normal(0, .04, (CLIP_FRAMES, 2)).astype(np.float32)
        other = original.copy()
        other[ALIGNMENT + WINDOW:] *= -1
        factory = [np.roll(original, i, axis=0) for i in range(4)]
        indexed = [np.roll(other, i, axis=0) for i in range(6)]
        attack, decay = repeat_correlations(factory, indexed, .995)
        self.assertAlmostEqual(attack["combined"], 1, places=5)
        self.assertAlmostEqual(decay["combined"], -1, places=5)
        self.assertAlmostEqual(decay["factory_halves"], 1, places=5)
        self.assertAlmostEqual(decay["indexed_halves"], 1, places=5)
        np.testing.assert_allclose(decay["cross_halves"], [-1, -1], atol=1e-5)
        self.assertIsNone(repeat_correlations(factory, [-x for x in indexed], .995))
        with self.assertRaises(ValueError):
            repeat_correlations(factory[:3], indexed, .995)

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

    def test_full_alignment_includes_both_limits_across_batches(self):
        import numpy as np
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, ReferenceAudio

        signal = np.random.default_rng(464).normal(size=(CLIP_FRAMES, 2)).astype(np.float32)
        delays = [-ALIGNMENT, 0, ALIGNMENT] * 6
        reference = ReferenceAudio([np.roll(signal, delay, axis=0) for delay in delays])
        shift, attack, decay, gain = reference.compare(signal, exhaustive=True)
        np.testing.assert_array_equal(shift, delays)
        np.testing.assert_allclose(attack, 1, atol=1e-6)
        np.testing.assert_allclose(decay, 1, atol=1e-6)
        np.testing.assert_allclose(gain, 0, atol=1e-5)

    def test_full_alignment_finds_peak_between_integer_candidates(self):
        import numpy as np
        from match_preset_audio import CLIP_FRAMES, ReferenceAudio

        def tones(t):
            left = np.sin(2 * np.pi * 0.35 * t) * np.exp(-t / 1500)
            right = 0.4 * np.sin(2 * np.pi * 0.29 * t)
            return np.column_stack((left, right)).astype(np.float32)

        timeline = np.arange(CLIP_FRAMES)
        observation = tones(timeline + 0.5)
        # The best whole-frame correlation occurs on a different cycle.
        comparison = ReferenceAudio([tones(timeline), tones(timeline + 3)])
        coarse = comparison.compare(observation)[0]
        self.assertGreater(abs(coarse[0] - 0.5), 1)
        shift, attack, decay, gain = comparison.compare(observation, exhaustive=True)
        np.testing.assert_array_equal(shift, [0.5, -2.5])
        np.testing.assert_allclose(attack, 1, atol=1e-5)
        np.testing.assert_allclose(decay, 1, atol=1e-5)
        np.testing.assert_allclose(gain, 0, atol=1e-3)

    def test_fractional_alignment_preserves_both_windows(self):
        import numpy as np
        from match_preset_audio import CLIP_FRAMES, ReferenceAudio

        def stereo(frames):
            phase = 2 * np.pi * frames * (0.18 + 0.125 * frames / CLIP_FRAMES)
            return np.column_stack((np.sin(phase), np.sin(phase * 0.78))).astype(np.float32)

        timeline = np.arange(CLIP_FRAMES)
        comparison = ReferenceAudio([stereo(timeline)])
        signal = stereo(timeline + 0.375)
        self.assertLess(comparison.compare(signal)[1][0], 0.995)
        shift, attack, decay, gain = comparison.compare(signal, fractional=True)
        np.testing.assert_equal(shift, [0.375])
        np.testing.assert_allclose(attack, [1], atol=1e-5)
        np.testing.assert_allclose(decay, [1], atol=1e-5)
        np.testing.assert_allclose(gain, [0], atol=1e-3)

    def test_reused_fractional_metrics_match_centered_windows(self):
        import numpy as np
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, PHASES, ReferenceAudio, WINDOW

        rng = np.random.default_rng(101)
        quiet_decay = rng.normal(0.1, 0.015, (CLIP_FRAMES, 2))
        quiet_decay[WINDOW:] *= 1e-4
        signals = [quiet_decay, rng.normal(-0.15, 0.02, (CLIP_FRAMES, 2)),
                   np.full((CLIP_FRAMES, 2), 0.25)]
        comparison = ReferenceAudio(signals)
        comparison.prepare_subframes()
        starts = np.array([0, ALIGNMENT * PHASES + 5, 2 * ALIGNMENT * PHASES])
        probe = rng.normal(0.19, 0.06, (WINDOW, 2))
        for window in (0, 1):
            centered = comparison.fractional_window(starts, window * WINDOW)
            expected_dots = (centered * probe).sum(axis=(1, 2))
            expected_power = np.square(centered).sum(axis=(1, 2))
            dots, power = comparison.fractional_metrics(starts, probe, window)
            np.testing.assert_allclose(dots, expected_dots, rtol=1e-9, atol=1e-10)
            np.testing.assert_allclose(power, expected_power, rtol=1e-9, atol=1e-10)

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
                    "layer": "drum", "pad": 1, "channel": 10, "repeat": 1, "usable": True, **fields,
                    "sha256": hashlib.sha256(wav_path.read_bytes()).hexdigest(), "file": wav_path.name,
                    "frames": len(samples),
                })
            path.write_text(json.dumps(header | {
                "profile": profile, "pad_properties": properties, "samples": rows,
            }), encoding="utf-8")

        with TemporaryDirectory() as directory:
            root = Path(directory)
            reference = root / "corpus/indexed/extracted/manifest.json"
            long_tail = {"usable": False, "attack_detected": True, "clipped": False, "tail_above_threshold": True}
            short_gate = {"midi_frame": 80000, "note_off_frame": 80000 + RATE * 95 // 1000}
            write_manifest(reference, "dry", {"40": 72}, [
                (attack, {"requested_multisample_index": 8, "velocity": 48, "note": 36}),
                (attack // 2, {"requested_multisample_index": 9, "velocity": 48, "note": 36, **long_tail}),
                (overlapping, {"requested_multisample_index": 10, "velocity": 48, "note": 36}),
                (attack, {"requested_multisample_index": 11, "velocity": 48, "note": 36, **short_gate}),
                (attack, {"requested_multisample_index": 8, "velocity": 112, "note": 36}),
                (another, {"requested_multisample_index": 9, "velocity": 112, "note": 36}),
            ])
            preset = root / "preset/manifest.json"
            write_manifest(preset, "preset-dry", {"drum": {"40": 72}, "bass": {"40": 72}}, [
                (np.roll(attack, 81, axis=0), {"program": 6, "velocity": 48, "note": 41}),
                (attack, {"program": 6, "velocity": 112, "note": 41, **long_tail}),
                (another, {"program": 6, "velocity": 48, "note": 41, **short_gate}),
                (attack, {"program": 6, "pad": 2, "velocity": 48, "note": 38}),
                (attack, {"program": 6, "pad": 2, "velocity": 80, "note": 38}),
                (attack, {"program": 6, "layer": "bass", "pad": None, "channel": 1, "velocity": 80, "note": 52}),
            ])
            local = root / "corpus/local/extracted/manifest.json"
            fields = {"kit": 6, "program": 6, "layer": "bass", "pad": None,
                      "channel": 1, "velocity": 80, "note": 52}
            write_manifest(local, "preset-indexed", {"bass": {"40": 72}}, [
                (attack, fields | {"requested_multisample_index": 625}),
                (attack, fields | {"requested_multisample_index": 626, "program": 7, "kit": 7}),
                (attack, fields | {"requested_multisample_index": 627, "channel": 2}),
                (attack, fields | {"requested_multisample_index": 628, "note": 60}),
                (another, fields | {"requested_multisample_index": 629}),
                (attack, fields | {"requested_multisample_index": 630, **short_gate}),
            ])
            report = compare_presets(root / "corpus", [preset], 0.995)
            bass = compare_presets(root / "corpus", [preset], 0.995, layer="bass")
            self.assertEqual(bass["takes"], [report["takes"][-1]])
            self.assertEqual(bass["pads"], [report["pads"][-1]])
            self.assertEqual(bass["excluded_reference_takes"], [])
            self.assertEqual(bass["takes"][0]["reference_indices_compared"], 0)
            matched = compare_presets(root / "corpus", [preset], 0.995, layer="bass", same_program=True)
            diagnostic = compare_presets(root / "corpus", [preset], 0.995, layer="bass",
                                         same_program=True, attack_leaders=True, all_attacks=True)
            scores = diagnostic["takes"][0].pop("attack_scores")
            self.assertEqual({row["index"] for row in scores}, {625, 629})
            leaders = diagnostic["takes"][0].pop("attack_leaders")
            self.assertEqual({row["index"] for row in leaders}, {625, 629})
            self.assertEqual(diagnostic, matched)
            self.assertEqual(matched["reference_profile"], "preset-indexed")
            self.assertEqual(matched["takes"][0]["reference_indices_compared"], 2)
            self.assertEqual(matched["pads"][0]["consistent_indices"], [625])
            paired = compare_presets(root / "corpus", [preset], 0.995, layer="bass", same_program=True,
                                     require_indices=[625, 629])
            self.assertEqual(paired["pads"], matched["pads"])
            scores = paired["takes"][0]["required_comparisons"]
            self.assertEqual([row["index"] for row in scores], [625, 629])
            self.assertLess(scores[1]["score"], 0.995)
            for missing in (626, 627, 628, 630):
                with self.assertRaisesRegex(ValueError, "missing comparison"):
                    compare_presets(root / "corpus", [preset], 0.995, layer="bass", same_program=True,
                                    require_indices=[625, missing])
            with self.assertRaisesRegex(ValueError, "same-program"):
                compare_presets(root / "corpus", [preset], 0.995, require_indices=[625])
            with self.assertRaisesRegex(ValueError, "no preset probes"):
                compare_presets(root / "corpus", [preset], 0.995, layer="percussion")
            self.assertEqual(report["pads"][0]["consistent_indices"], [8])
            self.assertEqual(report["pads"][0]["uncompared_probes"], [])
            self.assertEqual(report["pads"][1]["uncompared_probes"], [{"note": 38, "velocity": 80}])
            self.assertEqual(report["pads"][1]["consistent_indices"], [])
            self.assertEqual(
                {candidate["index"] for candidate in report["takes"][0]["candidates"]}, {8, 9},
            )
            self.assertEqual(report["takes"][0]["best_candidate"]["reference_delay_frames"], -81)
            long_take = next(row for row in report["takes"] if row["velocity"] == 112)
            self.assertEqual(long_take["reference_indices_compared"], 2)
            self.assertFalse(long_take["usable"])
            self.assertEqual(report["takes"][1]["reason"], "Note Off falls inside the comparison window")
            self.assertEqual([(row["index"], row["velocity"]) for row in report["excluded_reference_takes"]],
                             [(10, 48), (11, 48)])

            changed = reference.parent / "0.wav"
            changed.write_bytes(changed.read_bytes() + b"\0")
            with self.assertRaisesRegex(ValueError, "recording hash changed"):
                compare_presets(root / "corpus", [preset], 0.995)


if __name__ == "__main__":
    unittest.main()
