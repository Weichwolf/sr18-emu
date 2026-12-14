# SPDX-License-Identifier: GPL-3.0-only
"""Exercise pad reconstruction using synthetic stereo capture data."""

from ctypes.util import find_library
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import PRE_ROLL, RATE, file_hash


@unittest.skipUnless(find_spec("numpy") and find_library("samplerate"), "requires NumPy and libsamplerate")
class PadSourceTest(unittest.TestCase):
    def test_anchor_response_preserves_phase_and_blends_on_capture_grid(self):
        import numpy as np
        from pad_source import RATE, shape_anchor

        time = np.arange(RATE) / RATE
        audio = np.column_stack([np.sin(2 * np.pi * f * time) for f in (1000, 15000)])
        boost = 20 * np.log10(2)
        shaped = shape_anchor(audio, response=[[0, 0], [8000, 0], [12000, boost], [22050, boost]],
                              tail_response=[[0, 0], [22050, 0]], blend_ms=[250, 750])
        target = audio.copy()
        target[:, 1] *= 2 - np.clip((time - .25) / .5, 0, 1)
        np.testing.assert_allclose(shaped[1000:-1000], target[1000:-1000], atol=1e-6)
        ramp = shape_anchor(audio, blend_ms=[250, 750], tail_gain_db=-boost)
        np.testing.assert_allclose(ramp, audio * 2**(-np.clip((time - .25) / .5, 0, 1)[:, None]))
        np.testing.assert_array_equal(shape_anchor(audio), audio)

    def test_invalid_anchor_responses(self):
        import numpy as np
        from pad_source import shape_anchor

        audio = np.zeros((4410, 2))
        for points in ([], [[0, 0], [0, 2], [22050, 1]], [[1, 0], [22050, 2]],
                       [[0, 0], [22050, np.nan]], [[0, 0], [22051, 2]], [[0, 0], [22050, 100]]):
            with self.assertRaises(ValueError):
                shape_anchor(audio, response=points)
        for interval in (None, [1], [30, 30], [30, 20], [-1, 99], [0, 101]):
            with self.assertRaises(ValueError):
                shape_anchor(audio, blend_ms=interval, tail_gain_db=-1)
        with self.assertRaises(ValueError):
            shape_anchor(audio, tail_response=[[0, 0], [22050, 0]])

    def test_calibrated_gain_checks_every_strike_and_schedule(self):
        from pad_source import calibrated_anchor_gain
        from sample_capture import acquisition

        events, manifest = acquisition([369], "drum", 1, 10, 36, 0, [80], 1250, 400,
                                       profile="dry", repeats=2)
        channel = dict(sensitivity_index=28, phase_inverted=False, low_cut=False,
                       compressor=dict(enabled=False))
        with TemporaryDirectory() as folder:
            path = Path(folder) / "extracted" / "manifest.json"
            path.parent.mkdir()
            schedule = Path(folder) / "events.txt"
            schedule.write_text("".join(" ".join(map(str, e)) + "\n" for e in events))
            manifest.update(octa_inputs=[5, 6], channels=2, pcm_bits=24, xruns=0,
                            dropped_midi_events=0, preamp=[channel, channel],
                            events_sha256=file_hash(schedule),
                            samples=[dict(t, usable=True, sha256=str(i))
                                     for i, t in enumerate(manifest["takes"])])

            def gain():
                path.write_text(json.dumps(manifest))
                return calibrated_anchor_gain(path, ["0", "1"], list(range(100)))

            self.assertAlmostEqual(gain(), 13.464995931538521)
            manifest["samples"][1]["velocity"] = 48
            with self.assertRaisesRegex(ValueError, "velocity"):
                gain()
            manifest["samples"][1]["velocity"] = 80
            manifest["pad_properties"]["40"] = 99
            with self.assertRaisesRegex(ValueError, "MIDI schedule"):
                gain()
            schedule.write_text("")
            with self.assertRaisesRegex(ValueError, "changed dry"):
                gain()

    def test_anchor_gain_uses_firmware_level_and_velocity_at_calibrated_inputs(self):
        from pad_source import anchor_gain_db
        from sample_capture import DRY_EFFECT_PROPERTIES, dry_pad_properties

        take = dict(layer="drum", velocity=80)
        channel = dict(sensitivity_index=28, phase_inverted=False, low_cut=False,
                       compressor=dict(enabled=False))
        manifest = dict(profile="dry", preamp=[channel, channel],
                        pad_properties={str(k): v for k, v in dry_pad_properties("drum").items()},
                        effect_properties={str(k): v for k, v in DRY_EFFECT_PROPERTIES.items()})
        gains = list(range(99)) + [144]
        reference = anchor_gain_db(manifest, take, gains)
        self.assertAlmostEqual(reference, 13.464995931538521)
        manifest["pad_properties"]["40"] = 99
        self.assertAlmostEqual(anchor_gain_db(manifest, take, gains), reference - 6.020599913)
        self.assertAlmostEqual(anchor_gain_db(manifest, take | dict(velocity=40), gains), reference)
        for prop, value in (("40", 0), ("41", 51), ("42", -1), ("46", 72)):
            altered = manifest | dict(pad_properties=manifest["pad_properties"] | {prop: value})
            with self.assertRaises(ValueError):
                anchor_gain_db(altered, take, gains)
        for change in (dict(velocity=0), dict(layer="bass")):
            with self.assertRaises(ValueError):
                anchor_gain_db(manifest, take | change, gains)
        channel["sensitivity_index"] = 27
        with self.assertRaises(ValueError):
            anchor_gain_db(manifest, take, gains)

    def test_trim_keeps_both_channels_in_phase_and_preserves_quiet_attack(self):
        import numpy as np
        from pad_source import trim_anchor_preroll

        pcm = np.array([[0, 0], [1, 1], [0, 0], [0, 32], [33, 0], [0, 0],
                        [0, -32768], [0, 0]], dtype="<i2")
        np.testing.assert_array_equal(trim_anchor_preroll(pcm), pcm[2:])
        np.testing.assert_array_equal(trim_anchor_preroll(pcm[:, 1:]), pcm[5:, 1:])
        for invalid in (np.zeros_like(pcm), pcm[3:]):
            with self.assertRaises(ValueError):
                trim_anchor_preroll(invalid)

    def test_average_dry_repeats_aligns_before_encoding(self):
        import numpy as np
        from pad_source import aligned_repeats, average_anchor, compensate_envelope, fit_anchor

        with TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.json"
            signal = np.zeros((RATE, 2), dtype="<i4")
            start = PRE_ROLL + 500
            signal[start:start + 4000] = np.random.default_rng(226).integers(-500000, 500000, (4000, 2))
            takes = []
            for i, delay in enumerate((0, 13)):
                path = root / f"{i}.wav"
                audio = np.roll(signal, delay, axis=0)
                with wave.open(str(path), "wb") as wav:
                    wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                    wav.writeframes(audio.view("u1").reshape(-1, 4)[:, :3].tobytes())
                takes.append(dict(file=path.name, sha256=file_hash(path), frames=RATE, layer="drum",
                                  requested_multisample_index=226, velocity=127, kit=0, pad=1, channel=10,
                                  note=36, usable=True, midi_frame=RATE, note_off_frame=RATE + RATE // 4))

            def save():
                manifest.write_text(json.dumps(dict(samples=takes, sample_rate_hz=RATE, octa_inputs=[5, 6],
                                                    channels=2, pcm_bits=24, xruns=0, dropped_midi_events=0,
                                                    profile="dry")))

            save()
            hashes = [t["sha256"] for t in takes]
            for stereo in (True, False):
                pcm = average_anchor(manifest, hashes, 32000, 0, 150, stereo=stereo)
                expected = fit_anchor(manifest, takes[0], 32000, 0, stereo, 150)
                np.testing.assert_allclose(pcm, expected, atol=1)
                _, mean = aligned_repeats(manifest, hashes, 150, stereo=stereo)
                corrected = average_anchor(manifest, hashes, 32000, 0, 150, stereo=stereo, compensate=True)
                np.testing.assert_array_equal(corrected, compensate_envelope(mean, pcm, 32000, 0))
                np.testing.assert_array_equal(corrected[[0, -1]], 0)
                self.assertGreater(np.linalg.norm(corrected.astype(float)), np.linalg.norm(pcm.astype(float)))
            filtered = average_anchor(manifest, hashes, 32000, 0, 150, stereo=True, highpass_hz=20)
            with self.assertRaisesRegex(ValueError, "high-pass"):
                average_anchor(manifest, hashes, 32000, 0, 150, highpass_hz=0)
            for take, delay in zip(takes, (0, 13)):
                path = root / take["file"]
                audio = np.roll(signal, delay, axis=0)
                audio += np.array([1600, -2400], dtype="<i4")
                with wave.open(str(path), "wb") as wav:
                    wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                    wav.writeframes(audio.view("u1").reshape(-1, 4)[:, :3].tobytes())
                take["sha256"] = file_hash(path)
            save()
            hashes = [t["sha256"] for t in takes]
            corrected = average_anchor(manifest, hashes, 32000, 0, 150, stereo=True, highpass_hz=20)
            np.testing.assert_array_equal(corrected, filtered)
            with self.assertRaisesRegex(ValueError, "distinct"):
                average_anchor(manifest, hashes[:1] * 2, 32000, 0, 150)
            with self.assertRaisesRegex(ValueError, "held note"):
                average_anchor(manifest, hashes, 32000, 0, 250)
            takes[1]["velocity"] = 80
            save()
            with self.assertRaisesRegex(ValueError, "velocity"):
                average_anchor(manifest, hashes, 32000, 0, 150)

    def test_extend_stored_wave_uses_linked_gain_and_checks_alignment(self):
        import numpy as np
        from pad_source import extend_wav

        with TemporaryDirectory() as directory:
            path = Path(directory) / "prefix.wav"
            rng = np.random.default_rng(466)
            longer = rng.integers(-5000, 5000, size=(80, 2), dtype="<i2")
            prefix = longer[3:43] * 2
            with wave.open(str(path), "wb") as wav:
                wav.setparams((2, 2, RATE, 0, "NONE", "uncompressed"))
                wav.writeframes(prefix.tobytes())
            splice = (3, 32, 39, 64)
            result = extend_wav(path, longer, RATE, splice)
            np.testing.assert_allclose(result, longer[3:67] * 2)
            with self.assertRaisesRegex(ValueError, "attack"):
                extend_wav(path, longer, RATE, (2, 32, 39, 64))
            with self.assertRaisesRegex(ValueError, "attack"):
                extend_wav(path, longer * [1, -1], RATE, splice)
            with self.assertRaisesRegex(ValueError, "longer"):
                extend_wav(path, longer, RATE, (3, 32, 39, 40))
            with self.assertRaisesRegex(ValueError, "channels"):
                extend_wav(path, longer[:, :1], RATE, splice)

    def test_tail_splice_keeps_channels_in_phase_and_preserves_prefix(self):
        import numpy as np
        from pad_source import splice_tail

        prefix = np.zeros((12, 2))
        other = np.column_stack((np.arange(22), -np.arange(22)))
        options = dict(rate=1000, offset=2, start=6, stop=11, end=20)
        output = splice_tail(prefix, other, **options)
        np.testing.assert_array_equal(output[:7], prefix[:7])
        np.testing.assert_array_equal(output[10:], other[12:])
        np.testing.assert_allclose(output[8], [5, -5])
        np.testing.assert_array_equal(output[:, 0], -output[:, 1])
        filtered = splice_tail(prefix, other, **options, reject_below_hz=10)
        np.testing.assert_allclose(filtered[10:], other[12:] - other.mean(axis=0))
        for bad in (dict(stop=7), dict(offset=-7), dict(end=21), dict(stop=13)):
            with self.assertRaisesRegex(ValueError, "frames"):
                splice_tail(prefix, other, **(options | bad))
        with self.assertRaisesRegex(ValueError, "channel"):
            splice_tail(prefix, other[:, :1], **options)

    def test_tail_refit_checks_both_attack_windows_in_every_channel(self):
        import numpy as np
        from pad_source import verify_attack

        with TemporaryDirectory() as directory:
            path = Path(directory) / "reference.wav"
            pcm = np.arange(300, dtype="<i2").reshape(-1, 2)
            with wave.open(str(path), "wb") as source:
                source.setparams((2, 2, 1000, 0, "NONE", "uncompressed"))
                source.writeframes(pcm.tobytes())
            pcm[120:] = 0
            verify_attack(pcm, 1000, path)
            for frame, channel in ((0, 0), (119, 1)):
                changed = pcm.copy()
                changed[frame, channel] += 1
                with self.assertRaisesRegex(ValueError, "changed"):
                    verify_attack(changed, 1000, path)
            for candidate, rate in ((pcm[:, :1], 1000), (pcm, 2000)):
                with self.assertRaisesRegex(ValueError, "format"):
                    verify_attack(candidate, rate, path)
            with self.assertRaisesRegex(ValueError, "need 120 ms"):
                verify_attack(pcm[:119], 1000, path)

    def test_local_tail_correction_preserves_attack_and_channel_timing(self):
        import numpy as np
        from pad_source import remove_tail_offset

        pcm = np.tile(np.array([40, -10], dtype="<i2"), (100, 1))
        pcm[0] = [1200, -900]
        fixed = remove_tail_offset(pcm, 1000, 50)
        np.testing.assert_array_equal(fixed[:51], pcm[:51])
        np.testing.assert_array_equal(fixed[60], [20, -5])
        self.assertFalse(fixed[70:].any())
        for start in (-1, 80):
            with self.assertRaises(ValueError):
                remove_tail_offset(pcm, 1000, start)
        pcm[85, 0] = -32768
        pcm[80:85, 0] = 32767
        with self.assertRaisesRegex(ValueError, "clip"):
            remove_tail_offset(pcm, 1000, 50)

    def test_gain_curve_interpolates_db_and_preserves_stereo_edges(self):
        import numpy as np
        from pad_source import apply_gain_curve

        pcm = np.array([[0, 0], [100, -50], [100, -50], [100, -50], [0, 0]], dtype="<i2")
        result = apply_gain_curve(pcm, 2000, [(0, 0), (1, 20)])
        np.testing.assert_array_equal(result, [[0, 0], [316, -158], [1000, -500], [1000, -500], [0, 0]])
        for points in ([(1, 0)], [(0, 0), (0, 1)], [(0, 0), (2.5, 0)], [(0, float("nan"))], [(0, 60)]):
            with self.assertRaises(ValueError):
                apply_gain_curve(pcm, 2000, points)

    def test_stereo_curve_rounds_each_channel_once_on_the_same_grid(self):
        import numpy as np
        from pad_source import apply_gain_curve

        pcm = np.array([[0, 0], [99.7, -49.6], [100, -50], [25, -10], [0, 0]])
        points = [(0, 0, 0), (1, -20, 20)]
        result = apply_gain_curve(pcm, 2000, points)
        np.testing.assert_array_equal(result, [[0, 0], [32, -157], [10, -500], [2, -100], [0, 0]])
        self.assertEqual(result.dtype, np.dtype("<i2"))
        for side in (0, 1):
            linked = [(p[0], p[side + 1]) for p in points]
            np.testing.assert_array_equal(result[:, side], apply_gain_curve(pcm, 2000, linked)[:, side])
        with self.assertRaisesRegex(ValueError, "stereo"):
            apply_gain_curve(pcm[:, :1], 2000, points)
        for invalid in ([], [(0, 1, 2, 3)], [(0, 0, float("inf"))], [(0, 0, 60)]):
            with self.assertRaises(ValueError):
                apply_gain_curve(pcm, 2000, invalid)

    def test_anchor_extension_preserves_the_attack_and_zero_endpoints(self):
        import numpy as np
        from pad_source import encode_anchor
        from sound_rom import PLAYER_RATE

        time = np.arange(RATE // 2) / RATE
        audio = np.column_stack([0.1 * np.sin(2 * np.pi * hz * time) for hz in (230, 370)])
        for rate in (4450, 22050, PLAYER_RATE):
            short = encode_anchor(audio[:RATE // 4], rate, 6)
            long = encode_anchor(audio, rate, 6)
            self.assertGreater(len(long), len(short))
            self.assertGreater(np.max(short), 5000)
            self.assertEqual(long.shape[1], 1)
            self.assertFalse(np.any(long[[0, -1]]))
            np.testing.assert_array_equal(short[:len(short) // 2], long[:len(short) // 2])
        with self.assertRaisesRegex(ValueError, "would clip"):
            encode_anchor(audio, 22050, 30)

    def test_stereo_anchor_keeps_channel_order_and_shared_timing(self):
        import numpy as np
        from pad_source import encode_anchor
        from sound_rom import PLAYER_RATE

        audio = np.zeros((RATE // 8, 2))
        audio[100:350, 0] = 0.05
        audio[500:850, 1] = -0.1
        for rate in (11025, PLAYER_RATE):
            stereo = encode_anchor(audio, rate, 6, stereo=True)
            self.assertEqual(stereo.shape[1], 2)
            self.assertFalse(np.any(stereo[[0, -1]]))
            for channel in range(2):
                expected = encode_anchor(audio[:, channel:channel + 1], rate, 6)
                # libsamplerate may emit one more silent frame for interleaved input.
                self.assertLessEqual(abs(len(expected) - len(stereo)), 1)
                size = max(len(stereo), len(expected))
                np.testing.assert_array_equal(np.pad(stereo[:, channel], (0, size - len(stereo))),
                                              np.pad(expected[:, 0], (0, size - len(expected))))

    def test_interpolation_loss_uses_one_bounded_stereo_gain(self):
        import numpy as np
        from pad_source import compensate_envelope

        audio = np.zeros((RATE, 2))
        audio[:RATE // 2] = (0.5, -0.25)
        pcm = np.tile(np.array([8000, -4000], dtype="<i2"), (8000, 1))
        result = compensate_envelope(audio, pcm, 8000, 0)
        np.testing.assert_array_equal(result[100], np.rint(pcm[100] * 10 ** 0.1))
        np.testing.assert_array_equal(result[-100:], pcm[-100:])
        self.assertLessEqual(np.max(np.abs(result[:, 0] + 2 * result[:, 1])), 1)
        np.testing.assert_array_equal(compensate_envelope(audio, pcm[:40], 8000, 0), pcm[:40])

    def test_mono_compensation_checks_downmix_and_clipping(self):
        import numpy as np
        from pad_source import compensate_envelope

        audio = np.tile([0.9, -0.9], (RATE // 10, 1))
        pcm = np.full((800, 1), 30000, dtype="<i2")
        np.testing.assert_array_equal(compensate_envelope(audio, pcm, 8000, 6), pcm)
        with self.assertRaisesRegex(ValueError, "would clip"):
            compensate_envelope(abs(audio), pcm, 8000, 6)

    def test_rumble_filter_preserves_phase_and_rejects_invalid_cutoffs(self):
        import numpy as np
        from pad_source import remove_rumble

        time = np.arange(RATE) / RATE
        tones = np.column_stack([np.sin(2 * np.pi * f * time) for f in (20, 70, 2580)])
        signal = np.column_stack([tones.sum(axis=1), -tones.sum(axis=1)])
        result = remove_rumble(signal, 70)
        self.assertEqual(result.shape, signal.shape)
        np.testing.assert_allclose(result[:, 0], -result[:, 1], atol=1e-12)
        middle = slice(RATE // 5, -RATE // 5)
        expected = tones @ np.array([1 / (1 + (70 / f) ** 4) for f in (20, 70, 2580)])
        np.testing.assert_allclose(result[middle, 0], expected[middle], atol=1e-9)
        for cutoff in (0, -1, RATE // 2):
            with self.assertRaisesRegex(ValueError, "frequency"):
                remove_rumble(signal, cutoff)

    def test_stereo_phase_and_held_window(self):
        import numpy as np
        from pad_source import prepare

        with TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.json"
            recording = root / "pad.wav"
            gate = RATE // 4
            frames = RATE
            data = np.zeros((frames, 2), dtype="<i4")
            start = PRE_ROLL + 500
            stop = PRE_ROLL + gate
            data[start:stop, 0] = np.rint(500000 * np.sin(np.arange(stop - start) * 0.1))
            data[start:stop, 1] = -data[start:stop, 0]

            def save():
                with wave.open(str(recording), "wb") as wav:
                    wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                    wav.writeframes(data.view("u1").reshape(-1, 4)[:, :3].tobytes())
                digest = file_hash(recording)
                take = dict(file=recording.name, frames=frames, sha256=digest, layer="drum",
                            requested_multisample_index=203, velocity=80, note=36, usable=True, midi_frame=RATE,
                            note_off_frame=RATE + gate)
                manifest.write_text(json.dumps(dict(samples=[take], sample_rate_hz=RATE, octa_inputs=[5, 6],
                                                    channels=2, pcm_bits=24, xruns=0, dropped_midi_events=0,
                                                    profile="dry")))
                return digest

            digest = save()
            stereo = prepare(manifest, digest, 36000, 8000, 0, stereo=True)
            self.assertEqual(stereo.shape, (8000, 2))
            self.assertTrue(np.any(stereo[:, 0]))
            np.testing.assert_array_equal(stereo[:, 0], -stereo[:, 1])
            mono = prepare(manifest, digest, 36000, 8000, 0)
            self.assertEqual(mono.shape, (8000, 1))
            self.assertFalse(np.any(mono))
            anchor = prepare(manifest, digest, 4450, None, 0, anchor_ms=100)
            self.assertFalse(np.any(anchor))
            with self.assertRaisesRegex(ValueError, "Note Off"):
                prepare(manifest, digest, 4450, None, 0, anchor_ms=300)
            pair = prepare(manifest, digest, 4450, None, 0, anchor_ms=100, stereo=True)
            self.assertEqual(pair.shape, (len(anchor), 2))
            self.assertTrue(np.any(pair))
            np.testing.assert_array_equal(pair[:, 0], -pair[:, 1])
            # A second manifest may originate from a different recording session.
            from pad_source import joined_anchors, splice_tail

            second = root / "long.json"
            second.write_bytes(manifest.read_bytes())
            options = dict(rate=4450, gain_db=0, stereo=True, anchor_ms=100, tail_ms=200,
                           splice_frames=(-1, 200, 350, 800), cutoff_hz=40)
            joined = joined_anchors(manifest, digest, second, digest, **options)
            longer = prepare(second, digest, 4450, None, 0, anchor_ms=200, stereo=True)
            expected = splice_tail(pair, longer, 4450, offset=-1, start=200, stop=350, end=800,
                                   reject_below_hz=40)
            np.testing.assert_array_equal(joined, expected)
            np.testing.assert_array_equal(joined[:200], pair[:200])
            with self.assertRaisesRegex(ValueError, "Note Off"):
                joined_anchors(manifest, digest, second, digest, **(options | dict(tail_ms=300)))
            for field in ("preamp", "pad_properties", "effect_properties"):
                other = json.loads(manifest.read_text())
                other[field] = {"setting": 1}
                second.write_text(json.dumps(other))
                with self.assertRaisesRegex(ValueError, field):
                    joined_anchors(manifest, digest, second, digest, **options)
            for field, value in (("velocity", 81), ("note", 38), ("layer", "percussion"),
                                 ("requested_multisample_index", 204)):
                other = json.loads(manifest.read_text())
                other["samples"][0][field] = value
                second.write_text(json.dumps(other))
                with self.assertRaisesRegex(ValueError, field):
                    joined_anchors(manifest, digest, second, digest, **options)
            for invalid in (dict(highpass_hz=10), dict(compensate=True)):
                with self.assertRaisesRegex(ValueError, "anchor fit"):
                    prepare(manifest, digest, 4450, None, 0, anchor_ms=100, **invalid)
            data[stop:] = 2000000
            changed = save()
            np.testing.assert_array_equal(stereo, prepare(manifest, changed, 36000, 8000, 0, stereo=True))
            with self.assertRaisesRegex(ValueError, "too short"):
                prepare(manifest, changed, 36000, 10000, 0)
            with self.assertRaisesRegex(ValueError, "one dry recording"):
                prepare(manifest, digest, 36000, 8000, 0)
            recording.write_bytes(b"altered")
            with self.assertRaisesRegex(ValueError, "hash changed"):
                prepare(manifest, changed, 36000, 8000, 0)


if __name__ == "__main__":
    unittest.main()
