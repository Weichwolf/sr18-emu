# SPDX-License-Identifier: GPL-3.0-only
"""Round-trip independently constructed local PCM and program fixtures."""

from ctypes.util import find_library
from hashlib import sha256
from importlib.util import find_spec
import math
from pathlib import Path
from struct import pack, pack_into
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

from build_sound_rom import (build, place_samples_before_directory, program_record, wave_record,
                             with_benchmark_pattern)
from sample_capture import property_message
from sound_rom import MULTISAMPLE_BYTES, NO_LOOP, SAMPLE, U32, inspect


def wave_fixture(directory, name, rate, channels, width, payload):
    path = directory / name
    with wave.open(str(path), "wb") as wav:
        wav.setparams((channels, width, rate, 0, "NONE", "uncompressed"))
        wav.writeframes(payload)
    return {"wav": name, "sha256": sha256(path.read_bytes()).hexdigest()}


def plan_fixture(directory):
    stereo = b"".join(value.to_bytes(3, "little", signed=True)
                      for value in (99, 99, -256, 0x456688, 511, -257))
    return {
        "samples": [
            {"name": "ZSTEREO", "frames": [1, 3], "loop_frame": 2,
             **wave_fixture(directory, "stereo.wav", 44100, 2, 3, stereo)},
            {"name": "AMONO", "frames": [0, 2],
             **wave_fixture(directory, "mono.wav", 32000, 1, 2, pack("<2h", -19, 21))},
        ],
        "multisamples": [
            {"name": "GAP", "kind": "drum", "layers": []},
            {"name": "TWO", "kind": "drum", "velocity_to_start": 7, "layers": [
                {"sample": "ZSTEREO", "velocity": [1, 100], "keys": [64, 64], "root": 64},
                {"sample": "AMONO", "velocity": [101, 127], "keys": [64, 64], "root": 64,
                 "tuning_cents": -25, "velocity_to_tune": 12},
            ]},
            {"name": "BASS", "kind": "bass", "layers": [
                {"sample": "ZSTEREO", "velocity": [1, 127], "keys": [40, 45], "root": 43},
            ]},
        ],
        "programs": {"drum_percussion": [{"name": "CHECK", "record": "kit.bin"}]},
    }


class BuildSoundRomTest(unittest.TestCase):
    def test_effect_records_and_program_selections_round_trip(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            (root / "kit.bin").write_bytes(bytes(504))
            packets = {"eq": property_message(dict.fromkeys(range(26, 37), 0)),
                       "compressor": property_message(dict.fromkeys(range(20, 26), 0)),
                       "reverb": (property_message(dict.fromkeys(range(1, 12), 0))[:-1] +
                                  property_message(dict.fromkeys(range(12, 20), 0))[6:])}
            plan["effect_presets"] = {}
            for group, packet in packets.items():
                (root / f"{group}.syx").write_bytes(packet)
                name = "REV" if group == "reverb" else "DYN"
                plan["effect_presets"][group] = [{"name": name, "record": f"{group}.syx"}]
            header = plan["programs"]["drum_percussion"][0].setdefault("header", {})
            header.update(eq_compressor_preset=1, reverb_preset=0)
            image, _ = build(plan, root)
            decoded = inspect(image)
            for group, packet in packets.items():
                preset, = decoded["effect_tables"][group]["presets"]
                self.assertEqual(preset["preset_index"], 1)
                self.assertEqual(preset["offset"] % 2, 0)
                self.assertEqual(preset["bytes"], len(packet))
                self.assertEqual(preset["sysex_hex"], packet.hex())
            program, = decoded["program_tables"]["drum_percussion"]["programs"]
            self.assertEqual(bytes.fromhex(program["header_hex"])[0x16:0x18], b"\x00\x01")
            self.assertEqual(program["eq_compressor_preset"], 1)
            self.assertEqual(program["reverb_preset"], 0)
            plan["effect_presets"]["eq"][0]["name"] = "OTHER"
            with self.assertRaisesRegex(ValueError, "same names in the same order"):
                build(plan, root)
            plan["effect_presets"]["eq"][0]["name"] = "DYN"
            header["reverb_preset"] = 2
            with self.assertRaisesRegex(ValueError, "missing reverb_preset 2"):
                build(plan, root)
            header["reverb_preset"] = 1
            (root / "reverb.syx").write_bytes(property_message({1: 0}))
            with self.assertRaisesRegex(ValueError, "invalid reverb SysEx record"):
                build(plan, root)

    def test_sample_can_wrap_to_the_space_before_the_directory(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            large = wave_fixture(root, "large.wav", 8000, 1, 2, bytes(2500))
            small = wave_fixture(root, "small.wav", 8000, 1, 2, pack("<h", -37) * 256)
            plan = {"samples": [dict(large, name="LARGE", frames=[0, 1250]),
                                dict(small, name="SMALL", frames=[0, 256])],
                    "multisamples": [], "programs": {}}
            with (patch.multiple("build_sound_rom", ROM_BYTES=0x1000, DIRECTORY_OFFSET=0x400),
                  patch.multiple("sound_rom", ROM_BYTES=0x1000, DIRECTORY_OFFSET=0x400)):
                image, _ = build(plan, root)
                large_sample, small_sample = inspect(image)["samples"]
                plan["samples"][1] = dict(large, name="SMALL", frames=[0, 1250])
                with self.assertRaisesRegex(ValueError, "cannot pack its records in 4096 bytes"):
                    build(plan, root)

        self.assertGreater(large_sample["offset"], 0x400)
        self.assertEqual(small_sample["offset"], 0)
        entry = small_sample["directory_entry_offset"]
        self.assertEqual(U32.unpack_from(image, entry)[0], (1 << 32) - entry)
        self.assertEqual(image[SAMPLE.size:SAMPLE.size + 512], pack("<h", -37) * 256)

    def test_sample_placement_can_fit_two_smaller_records(self):
        with patch("build_sound_rom.DIRECTORY_OFFSET", 22):
            offsets = place_samples_before_directory(
                [("large", bytes(14)), ("first", bytes(10)), ("second", bytes(10))], 20)
        self.assertEqual(offsets, {"first": 0, "second": 10})

    def test_compact_prefix_uses_largest_reachable_total(self):
        records = [("large", bytes(14)), ("first", bytes(10)), ("second", bytes(10))]
        with patch("build_sound_rom.DIRECTORY_OFFSET", 22):
            self.assertEqual(place_samples_before_directory(records, 12), {"large": 0})
            self.assertEqual(place_samples_before_directory(records, 12, maximize=True),
                             {"first": 0, "second": 10})
            with self.assertRaisesRegex(ValueError, "cannot pack"):
                place_samples_before_directory(records, 22, maximize=True)
        with patch("build_sound_rom.DIRECTORY_OFFSET", 24):
            self.assertEqual(place_samples_before_directory(records, 12, maximize=True),
                             {"large": 0, "first": 14})

    def test_compact_size_check_counts_a_shared_body_once(self):
        plan = {"samples": [], "programs": {},
                "multisamples": [dict(name=name, kind="drum", layers=[]) for name in ("A", "B")]}
        with (patch.multiple("build_sound_rom", ROM_BYTES=0x610, DIRECTORY_OFFSET=0x400),
              patch.multiple("sound_rom", ROM_BYTES=0x610, DIRECTORY_OFFSET=0x400)):
            with self.assertRaisesRegex(ValueError, "cannot pack"):
                build(plan, Path("."))
            image, end = build(dict(plan, compact=True), Path("."))
            self.assertLessEqual(end, len(image))
            self.assertEqual([row["name"] for row in inspect(image)["multisamples"]], ["A", "B"])

    def test_compact_image_shares_only_identical_bodies_and_keeps_program_indices(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            voice = plan["multisamples"][1]
            plan["multisamples"] = [voice, dict(voice, name="ALIAS"),
                                    dict(voice, name="START", velocity_to_start=8),
                                    dict(voice, name="BASS", kind="bass")]
            kit = bytearray(504)
            kit[21] = 2
            pack_into("<9s", kit, 24, b"TWO")
            pack_into("<9s", kit, 44, b"ALIAS")
            (root / "kit.bin").write_bytes(kit)
            regular, end = build(plan, root)
            compact, used = build(dict(plan, compact=True), root)
            with self.assertRaisesRegex(ValueError, "boolean"):
                build(dict(plan, compact="false"), root)
        self.assertEqual(end - used, MULTISAMPLE_BYTES)
        self.assertEqual(len({v["offset"] for v in inspect(regular)["multisamples"]}), 4)
        decoded = inspect(compact)
        first, alias, start, bass = decoded["multisamples"]
        self.assertEqual(first["offset"], alias["offset"])
        self.assertEqual(len({first["offset"], start["offset"], bass["offset"]}), 3)
        pads = decoded["program_tables"]["drum_percussion"]["programs"][0]["pads"]
        self.assertEqual([pad["multisample_index"] for pad in pads], [0, 1])

    def test_overlap_preserves_layer_indices_trailers_and_aliases(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan["programs"] = {}
            _, drum, bass = plan["multisamples"]
            first = dict(drum, velocity_to_start=0)
            second = dict(first, name="SECOND", layers=first["layers"][::-1])
            third = dict(first, name="THIRD", layers=first["layers"][:1])
            plan.update(compact=True, multisamples=[
                first, second, dict(first, name="COPY"), third, dict(drum, name="START"), bass])
            plain, end = build(plan, root)
            packed, used = build(dict(plan, overlap_empty_slots=True), root)
            for invalid in (dict(plan, compact=False, overlap_empty_slots=True),
                            dict(plan, overlap_empty_slots=1)):
                with self.assertRaisesRegex(ValueError, "overlap_empty_slots"):
                    build(invalid, root)
        self.assertEqual(end - used, 2 * 138)
        voices = inspect(packed)["multisamples"]
        start = voices[0]["offset"]
        self.assertEqual([v["offset"] - start for v in voices], [0, 154, 0, 308, 600, 892])
        for before, after in zip(inspect(plain)["multisamples"], voices, strict=True):
            for voice in (before, after):
                del voice["offset"]
                for layer in voice["layers"]:
                    if layer["sample_index"] is None:
                        self.assertEqual(layer["name"], "")
                voice["layers"] = [l for l in voice["layers"] if l["sample_index"] is not None]
            self.assertEqual(before, after)

    def test_two_byte_names_protect_four_earlier_voices(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan["samples"][0]["name"] = "L1"
            layer = dict(plan["multisamples"][1]["layers"][0], sample="L1", tuning_cents=-25)
            voices = [dict(name=f"M{i}", kind="drum",
                           layers=[dict(layer, level=i + j) for j in range(2 + (i % 5 >= 3))])
                      for i in range(15)]
            voices.insert(1, dict(voices[0], name="ALIAS"))
            voices.insert(3, dict(voices[0], name="START", velocity_to_start=9))
            voices.insert(6, dict(voices[0], name="LONG", layers=[dict(layer, sample="AMONO")]))
            plan.update(compact=True, programs={}, multisamples=voices)
            plain, _ = build(plan, root)
            packed, _ = build(dict(plan, overlap_empty_slots=True), root)
        decoded = inspect(packed)["multisamples"]
        offsets = {v["name"]: v["offset"] for v in decoded}
        self.assertEqual(offsets["ALIAS"], offsets["M0"])
        self.assertEqual([offsets[f"M{i+1}"] - offsets[f"M{i}"] for i in range(14)],
                         ([52, 52, 52, 70, 70] * 3)[:-1])
        for before, after in zip(inspect(plain)["multisamples"], decoded, strict=True):
            for voice in (before, after):
                del voice["offset"]
                voice["layers"] = [l for l in voice["layers"] if l["name"]]
            self.assertEqual(before, after)

    def test_short_names_survive_three_overlapping_bodies(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan["samples"][0]["name"] = "D123"
            layer = dict(plan["multisamples"][1]["layers"][0], sample="D123")
            voices = [dict(name=f"M{i}", kind="drum", layers=[
                dict(layer, level=i + j) for j in range(4)]) for i in range(10)]
            voices.insert(3, dict(voices[0], name="COPY"))
            voices.insert(5, dict(voices[0], name="FILTER", velocity_to_filter=15))
            voices.append(dict(voices[0], name="TUNE", layers=[dict(layer, tuning_cents=-1)]))
            plan.update(programs={}, compact=True, multisamples=voices)
            plain, _ = build(plan, root)
            packed, _ = build(dict(plan, overlap_empty_slots=True), root)
            # A lone short record still benefits from sharing with a long one.
            mixed = [voices[0], dict(voices[1], layers=[dict(layer, sample="AMONO")])]
            _, end = build(dict(plan, multisamples=mixed), root)
            _, used = build(dict(plan, multisamples=mixed, overlap_empty_slots=True), root)
            self.assertEqual(end - used, 138)
        decoded = inspect(packed)["multisamples"]
        offsets = {v["name"]: v["offset"] for v in decoded}
        self.assertEqual(offsets["COPY"], offsets["M0"])
        self.assertEqual([offsets[f"M{i+1}"] - offsets[f"M{i}"] for i in range(9)],
                         [94, 100, 112, 100, 94, 100, 112, 100, 94])
        for before, after in zip(inspect(plain)["multisamples"], decoded, strict=True):
            for voice in (before, after):
                del voice["offset"]
                voice["layers"] = [l for l in voice["layers"] if l["name"]]
            self.assertEqual(before, after)

    def test_overlap_never_overwrites_a_live_slot_or_control(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan.update(programs={}, compact=True)
            layer = dict(plan["multisamples"][1]["layers"][0], velocity=[0, 0], keys=[0, 0], root=0)
            for left, right, depth, saved in [(8, 7, 0, 138), (9, 7, 0, 0), (8, 8, 0, 0), (8, 7, 1, 0)]:
                with self.subTest(left=left, right=right, depth=depth):
                    plan["multisamples"] = [
                        dict(name="ONE", kind="drum", layers=[layer] * left, velocity_to_filter=depth),
                        dict(name="TWO", kind="drum", layers=[layer] * right)]
                    _, end = build(plan, root)
                    _, used = build(dict(plan, overlap_empty_slots=True), root)
                    self.assertEqual(end - used, saved)

    def test_sparse_multisamples_preserve_live_slots_and_trailers(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan["samples"][0]["name"] = "L1"
            layer = dict(plan["multisamples"][1]["layers"][0], sample="L1", tuning_cents=-25)
            voices = [dict(name=f"M{i}", kind="drum",
                           layers=[dict(layer, level=i + j) for j in range(1 if i < 24 else 4)])
                      for i in range(60)]
            voices.extend((dict(voices[0], name="COPY"),
                           dict(voices[0], name="START", velocity_to_start=9),
                           dict(voices[1], name="BASS", kind="bass")))
            plan.update(compact=True, overlap_empty_slots=True, programs={}, multisamples=voices)
            plain, before = build(plan, root)
            packed, after = build(dict(plan, pack_sparse_multisamples=True), root)
            for invalid in (dict(plan, pack_sparse_multisamples=1),
                            dict(plan, overlap_empty_slots=False, pack_sparse_multisamples=True)):
                with self.assertRaisesRegex(ValueError, "pack_sparse_multisamples"):
                    build(invalid, root)
        self.assertLess(after, before)
        decoded = inspect(packed)["multisamples"]
        self.assertEqual(decoded[0]["offset"], decoded[60]["offset"])
        self.assertTrue(all(voice["offset"] % 2 == 0 for voice in decoded))
        for original, candidate in zip(inspect(plain)["multisamples"], decoded, strict=True):
            for voice in (original, candidate):
                del voice["offset"]
                for slot in voice["layers"]:
                    if slot["sample_index"] is None:
                        self.assertEqual(slot["name"], "")
                voice["layers"] = [slot for slot in voice["layers"] if slot["sample_index"] is not None]
            self.assertEqual(original, candidate)

    def test_sample_count_at_firmware_playback_limit(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = wave_fixture(root, "hit.wav", 8000, 1, 2, pack("<h", 0))
            samples = [dict(source, name=f"S{index:03d}", frames=[0, 1]) for index in range(1000)]
            plan = {"samples": samples[:-1], "multisamples": [], "programs": {}}
            image, _ = build(plan, root)
            self.assertEqual(len(inspect(image)["samples"]), 999)
            plan["samples"] = samples
            with self.assertRaisesRegex(ValueError, "999-entry capacity"):
                build(plan, root)

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for PCM edge alignment")
    def test_zero_crossing_option_preserves_the_oneshot_interior(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            samples = [200, 800, 900, -220, -450, -500, 170]
            spec = {"frames": [0, len(samples)],
                    **wave_fixture(root, "hit.wav", 8000, 1, 2, pack("<7h", *samples))}
            record = wave_record(spec, root, align_pcm=True)
            self.assertEqual(SAMPLE.unpack_from(record), (7, 8000, 1, 2, NO_LOOP))
            self.assertEqual(record[SAMPLE.size:], pack("<7h", 0, *samples[1:-1], 0))

    def test_playback_rate_changes_only_the_stored_rate(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            spec = plan_fixture(root)["samples"][0]
            original = wave_record(spec, root)
            calibrated = wave_record(spec | {"playback_rate_hz": 44105}, root)
            frames, _, channels, width, loop = SAMPLE.unpack_from(original)
            self.assertEqual(calibrated, SAMPLE.pack(frames, 44105, channels, width, loop)
                             + original[SAMPLE.size:])
            for rate in (True, 0, -1, 65536, 44105.0, None):
                with self.subTest(rate=rate), self.assertRaisesRegex(ValueError, "playback rate"):
                    wave_record(spec | {"playback_rate_hz": rate}, root)
            with self.assertRaisesRegex(ValueError, "loop prepared"):
                wave_record(spec | {"sample_rate_hz": 22050, "playback_rate_hz": 44100}, root)

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for PCM edge alignment")
    def test_stereo_loop_moves_both_endpoints_at_the_same_phase(self):
        import numpy as np

        with TemporaryDirectory() as directory:
            root = Path(directory)
            loop, period = 160, 320
            phase = 2 * np.pi * (np.arange(loop + period) - loop) / period + np.pi / 2
            signal = np.sin(phase)
            stereo = np.rint(np.column_stack((4000 * signal, 3000 * signal))).astype("<i2")
            spec = {"frames": [0, len(stereo)], "loop_frame": loop,
                    **wave_fixture(root, "held.wav", 8000, 2, 2, stereo.tobytes())}
            record = wave_record(spec, root, align_pcm=True)
            calibrated = wave_record(spec | {"playback_rate_hz": 8005}, root, align_pcm=True)
            self.assertEqual(SAMPLE.unpack_from(calibrated)[1], 8005)
            self.assertEqual(calibrated[:4] + calibrated[6:], record[:4] + record[6:])
            frames, rate, channels, width, start = SAMPLE.unpack_from(record)
            self.assertEqual((rate, channels, width), (8000, 2, 2))
            self.assertEqual(frames - start, period)
            self.assertIn(start, (80, 81))
            planes = np.frombuffer(record, dtype="<i2", offset=SAMPLE.size).reshape(2, frames)
            np.testing.assert_array_equal(planes[:, [0, start, -1]], 0)
            np.testing.assert_array_equal(planes[:, 1:10], stereo[1:10].T)
            self.assertTrue(np.all(planes[:, -2] < 0) and np.all(planes[:, start + 1] > 0))

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for PCM edge alignment")
    def test_forward_loop_cut_keeps_frames_and_preserves_the_period(self):
        import numpy as np

        with TemporaryDirectory() as directory:
            root = Path(directory)
            period = 320
            phase = 2 * np.pi * np.arange(period) / period + np.pi / 2
            mono = np.rint(4000 * np.sin(phase)).astype("<i2")
            spec = {"frames": [0, period], "loop_frame": 0,
                    **wave_fixture(root, "from-start.wav", 8000, 1, 2, mono.tobytes())}
            record = wave_record(spec, root, align_pcm=True)
            frames, _, _, _, start = SAMPLE.unpack_from(record)
            self.assertEqual(frames - start, period)
            self.assertIn(start, (80, 81))
            packed = np.frombuffer(record, dtype="<i2", offset=SAMPLE.size)
            np.testing.assert_array_equal(packed[[0, start, -1]], 0)
            np.testing.assert_array_equal(packed[1:70], mono[1:70])
            self.assertGreater(packed[-2], 0)
            self.assertLess(packed[start + 1], 0)

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for PCM edge alignment")
    def test_loop_entry_and_wrap_must_cross_in_the_same_direction(self):
        import numpy as np

        with TemporaryDirectory() as directory:
            root = Path(directory)
            mono = np.array([0, 3, 2, 1, 1, 2, 3, 4, 1, 3, 10, 6, 2, -3, -9, -5, -2, -1],
                            dtype="<i2")
            stereo = np.column_stack((mono, -mono))
            spec = {"frames": [0, len(stereo)], "loop_frame": 8,
                    **wave_fixture(root, "held.wav", 1000, 2, 2, stereo.tobytes())}
            # The old seam crosses from negative to positive on wrap only.
            default = wave_record(spec, root, align_pcm=True)
            self.assertEqual(SAMPLE.unpack_from(default)[-1], 8)
            strict = spec | {"match_loop_entry": True}
            record = wave_record(strict, root)
            self.assertEqual(record, wave_record(strict, root, align_pcm=True))
            frames, _, _, _, start = SAMPLE.unpack_from(record)
            self.assertEqual((start, frames - start), (13, 10))
            pcm = np.frombuffer(record, dtype="<i2", offset=SAMPLE.size).reshape(2, frames)
            np.testing.assert_array_equal(pcm[:, [0, start, -1]], 0)
            np.testing.assert_array_equal(np.sign(pcm[:, start - 1]), [1, -1])
            np.testing.assert_array_equal(np.sign(pcm[:, -2]), [1, -1])
            np.testing.assert_array_equal(np.sign(pcm[:, start + 1]), [-1, 1])

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for PCM edge alignment")
    def test_matched_loop_rejects_missing_crossing_in_one_channel(self):
        import numpy as np

        with TemporaryDirectory() as directory:
            root = Path(directory)
            pcm = np.column_stack((np.tile([-2, -1, 1, 2], 16), np.ones(64))).astype("<i2")
            spec = {"frames": [0, len(pcm)], "loop_frame": 32, "match_loop_entry": True,
                    **wave_fixture(root, "one.wav", 8000, 2, 2, pcm.tobytes())}
            with self.assertRaisesRegex(ValueError, "no common zero"):
                wave_record(spec, root)
            with self.assertRaisesRegex(ValueError, "loop with a lead-in"):
                wave_record(spec | {"loop_frame": None}, root)
            with self.assertRaisesRegex(ValueError, "boolean"):
                wave_record(spec | {"match_loop_entry": "false"}, root)

    def test_one_shot_tail_fade_preserves_prefix_and_stereo_balance(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stereo = pack("<12h", *([800, -400] * 6))
            spec = {"frames": [1, 6], "tail_fade_frames": 3,
                    **wave_fixture(root, "stereo.wav", 44100, 2, 2, stereo)}
            record = wave_record(spec, root)
            self.assertEqual(SAMPLE.unpack_from(record), (5, 44100, 2, 2, NO_LOOP))
            self.assertEqual(record[SAMPLE.size:],
                             pack("<10h", 800, 800, 800, 400, 0, -400, -400, -400, -200, 0))
            for length in (None, True, 0, 1, 6, 3.0):
                with self.subTest(length=length), self.assertRaisesRegex(ValueError, "tail_fade_frames"):
                    wave_record(spec | {"tail_fade_frames": length}, root)
            with self.assertRaisesRegex(ValueError, "one-shot"):
                wave_record(spec | {"loop_frame": 2}, root)

    def test_source_gain_scales_full_input_precision_before_packing(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stereo = b"".join(value.to_bytes(3, "little", signed=True)
                              for value in (100, 100, -230, 230, 511, -511))
            spec = {"frames": [1, 3], "loop_frame": 2, "source_gain_db": 20 * math.log10(2),
                    **wave_fixture(root, "stereo.wav", 44100, 2, 3, stereo)}
            record = wave_record(spec, root)
            self.assertEqual(SAMPLE.unpack_from(record), (2, 44100, 2, 2, 1))
            self.assertEqual(record[SAMPLE.size:], pack("<4h", -2, 4, 2, -4))

            mono = {"frames": [0, 2], "source_gain_db": -20 * math.log10(2),
                    **wave_fixture(root, "mono.wav", 32000, 1, 2, pack("<2h", -3000, 2000))}
            self.assertEqual(wave_record(mono, root)[SAMPLE.size:], pack("<2h", -1500, 1000))

    def test_source_gain_rejects_clipping_and_invalid_gain(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            spec = {"frames": [0, 2],
                    **wave_fixture(root, "mono.wav", 32000, 1, 2, pack("<2h", 50, 20000))}
            with self.assertRaisesRegex(ValueError, "clips .* at selected frame 1, channel 1"):
                wave_record(spec | {"source_gain_db": 20 * math.log10(2)}, root)
            for invalid in ("2", True, math.nan, math.inf, -math.inf, 10000):
                with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "invalid source gain"):
                    wave_record(spec | {"source_gain_db": invalid}, root)

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for PCM conversion")
    def test_mono_conversion_averages_channels_before_quantization(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stereo = b"".join(value.to_bytes(3, "little", signed=True)
                              for value in (100, 100, -710, 250, 730, 290))
            spec = {"frames": [1, 3], "loop_frame": 2, "channels": 1,
                    **wave_fixture(root, "stereo.wav", 44100, 2, 3, stereo)}
            record = wave_record(spec, root)
            self.assertEqual(SAMPLE.unpack_from(record), (2, 44100, 1, 2, 1))
            self.assertEqual(record[SAMPLE.size:], pack("<2h", -1, 2))
            with self.assertRaisesRegex(ValueError, "use a loop prepared at the target rate"):
                wave_record(spec | {"sample_rate_hz": 22050}, root)
            with self.assertRaisesRegex(ValueError, "conversion clips .* at selected frame 0, channel 1"):
                wave_record(spec | {"source_gain_db": 100}, root)

    @unittest.skipUnless(find_spec("numpy") and find_library("samplerate"),
                         "sample-rate conversion requires NumPy and libsamplerate")
    def test_rate_conversion_filters_before_packing(self):
        import numpy as np

        with TemporaryDirectory() as directory:
            root = Path(directory)
            rate = 44100
            phase = np.arange(rate // 10) * (2 * np.pi / rate)
            samples = np.rint(2000 * np.column_stack((np.sin(1000 * phase), np.sin(15000 * phase))))
            spec = {"frames": [0, len(samples)], "sample_rate_hz": rate // 2,
                    **wave_fixture(root, "stereo.wav", rate, 2, 2, samples.astype("<i2").tobytes())}
            record = wave_record(spec, root)
            count, output_rate, channels, width, loop = SAMPLE.unpack_from(record)
            self.assertEqual((count, output_rate, channels, width, loop), (2205, 22050, 2, 2, NO_LOOP))
            planes = np.frombuffer(record, dtype="<i2", offset=SAMPLE.size).reshape(2, count)
            expected = 2000 * np.sin(1000 * np.arange(count) * (2 * np.pi / output_rate))
            np.testing.assert_allclose(planes[0, 256:-256], expected[256:-256], atol=2)
            self.assertLess(np.max(np.abs(planes[1, 256:-256])), 2)

    def test_wave_planes_loop_velocity_boundary_and_table_indices(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            kit = bytearray(504)
            kit[:2] = bytes((84, 69))
            kit[21] = 1
            pack_into("<9s", kit, 24, b"TWO")
            (root / "kit.bin").write_bytes(kit)
            image, used = build(plan, root)

        self.assertEqual(len(image), 32 * 1024 * 1024)
        self.assertTrue(not any(image[used:]))
        decoded = inspect(image)
        mono, stereo = decoded["samples"]
        self.assertEqual((mono["name"], mono["sample_rate_hz"], mono["loop_index"]),
                         ("AMONO", 32000, None))
        self.assertEqual((stereo["name"], stereo["frames_per_channel"], stereo["loop_index"]),
                         ("ZSTEREO", 2, 1))
        left, right = stereo["channel_offsets"]
        self.assertEqual(right, left + 4)
        self.assertEqual(image[left:right + 4], pack("<4h", -1, 1, 0x4566, -2))

        gap, drum, bass = decoded["multisamples"]
        self.assertEqual((gap["name"], drum["index"], bass["instrument_type"]), ("GAP", 1, 1))
        self.assertEqual(drum["velocity_to_start"], 7)
        self.assertEqual([(row["sample_index"], row["velocity_low"], row["velocity_high"])
                          for row in drum["layers"][:2]], [(1, 1, 100), (0, 101, 127)])
        self.assertEqual(drum["layers"][1]["velocity_to_tune"], 12)
        kit, = decoded["program_tables"]["drum_percussion"]["programs"]
        self.assertEqual((kit["drum_bass_level"], kit["pads"][0]["multisample_index"]), (84, 1))

    def test_program_edits_pack_only_the_recovered_native_fields(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            kit = bytearray(504)
            kit[2:18] = b"unmeasured-data!"
            kit[21:24] = b"\x01\xab\xcd"
            kit[24:33] = b"GAP\x00\x00\x00\x00\x00\x00"
            kit[35] = 12
            kit[44:] = b"\x5a" * (len(kit) - 44)
            (root / "kit.bin").write_bytes(kit)
            spec = plan["programs"]["drum_percussion"][0]
            spec.update(
                header={"drum_bass_level": 84, "midi_program_number": 8},
                pads=[{"slot": 1, "multisample_name": "TWO", "level": 99, "pan": 100,
                       "tune": -25, "effect_send": 100}],
            )
            image, _ = build(plan, root)
        decoded, = inspect(image)["program_tables"]["drum_percussion"]["programs"]
        start = decoded["offset"]
        self.assertEqual(decoded["midi_program_number"], 8)
        self.assertEqual(decoded["pads"][0]["multisample_index"], 1)
        self.assertEqual(decoded["pads"][0]["tune"], -25)
        kit[0], kit[20] = 84, 8
        kit[24:33] = b"TWO\x00\x00\x00\x00\x00\x00"
        kit[33], kit[34], kit[38], kit[43] = 99, 100, 231, 100
        self.assertEqual(image[start:start + len(kit)], kit)

    def test_program_edits_reject_unknown_controls_and_invalid_slots(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            kit = bytearray(504)
            kit[21] = 1
            (root / "kit.bin").write_bytes(kit)
            spec = {"name": "CHECK", "record": "kit.bin"}
            for edit, message in (
                ({"pads": [{"pan": 50}]}, "expected a pad edit with a slot"),
                ({"pads": [{"slot": 2, "pan": 50}]}, "expected an active pad slot"),
                ({"pads": [{"slot": 1}, {"slot": 1}]}, "duplicate pad slot"),
                ({"pads": [{"slot": 1, "level": 100}]}, "integer from 0 through 99"),
                ({"header": {"unknown": 2}}, "unknown field"),
            ):
                with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, message):
                    program_record(spec | edit, root)

    def test_bass_overlap_preserves_active_pads_and_full_reads(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            (root / "empty.bin").write_bytes(bytes(504))
            (root / "authored.bin").write_bytes(bytes(503) + b"X")
            pad = {"slot": 1, "multisample_name": "BASS", "level": 72}
            one = {"name": "B", "record": "empty.bin", "header": {"pad_count": 1}, "pads": [pad]}
            two = dict(one, header={"pad_count": 2}, pads=[pad, dict(pad, slot=2)])
            # Duplicate directory names are legal. Preserve their order and distinct offsets.
            plan.update(compact=True, programs={"bass": [
                one, dict(one, record="authored.bin"), two, one, dict(one, pads=[dict(pad, level=0)])]})
            plain, end = build(plan, root)
            packed, used = build(dict(plan, overlap_bass_pads=True), root)
            self.assertEqual(end - used, 2 * 460)
            original = inspect(plain)["program_tables"]["bass"]["programs"]
            actual = inspect(packed)["program_tables"]["bass"]["programs"]
            start = actual[0]["offset"]
            self.assertEqual([p["offset"] - start for p in actual], [0, 44, 548, 1052, 1096])
            self.assertEqual(actual[-1]["offset"] + 504, used)
            for before, after in zip(original, actual, strict=True):
                self.assertEqual(after, dict(before, offset=after["offset"]))
                self.assertEqual(after["directory_word_04"], 504)
            self.assertEqual(packed[start + 547], ord("X"))
            for invalid in (dict(plan, compact=False, overlap_bass_pads=True),
                            dict(plan, overlap_bass_pads=1)):
                with self.assertRaisesRegex(ValueError, "overlap_bass_pads"):
                    build(invalid, root)

    def test_bass_program_requires_an_active_pad_even_when_muted(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            (root / "kit.bin").write_bytes(bytes(504))
            bass = {"name": "MUTED", "record": "kit.bin", "header": {"perc_synth": 1}}
            plan["programs"]["bass"] = [bass]
            with self.assertRaisesRegex(ValueError, "bass program MUTED needs an active pad"):
                build(plan, root)

            bass["header"]["pad_count"] = 1
            bass["pads"] = [{"slot": 1, "multisample_name": "BASS", "level": 0}]
            image, _ = build(plan, root)
            program, = inspect(image)["program_tables"]["bass"]["programs"]
            self.assertEqual(program["pad_count"], 1)
            self.assertEqual(program["pads"][0]["level"], 0)

    def test_benchmark_pattern_is_additive_and_preserves_plan(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            (root / "kit.bin").write_bytes(bytes(504))
            benchmark = with_benchmark_pattern(plan)
            self.assertNotIn("patterns", plan)
            with self.assertRaisesRegex(ValueError, "replace existing patterns"):
                with_benchmark_pattern(benchmark)
            image, _ = build(benchmark, root)
        pattern, = inspect(image)["patterns"]
        self.assertEqual(pattern["length"], 114)
        self.assertEqual((pattern["tempo_tenths_bpm"], pattern["beats_per_bar"],
                          pattern["beat_unit"], pattern["bars"]), (1200, 4, 4, 1))
        events = pattern["tracks"][0]["events"]
        self.assertEqual([(e["tick"], e["payload_hex"]) for e in events],
                         [(0, "00500c00"), (96, "00500c00"), (192, "01500c00")])

    def test_pattern_table_round_trip_preserves_track_and_event_bytes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            (root / "kit.bin").write_bytes(bytes(504))
            header = bytearray(48)
            header[16:24] = bytes.fromhex("b004040402000000")
            header[28:37] = b"CHECK\0\0\0\0"
            tracks = [{"header_word": 0, "events": []} for _ in range(12)]
            tracks[0] = {"header_word": 0x4321, "events": [
                {"tick": 0, "payload_hex": "00500c00"},
                {"tick": 96, "payload_hex": "015a1800"},
            ]}
            tracks[11]["events"] = [{"tick": 72, "payload_hex": "b9020304"}]
            plan["patterns"] = [{"name": "TIMING", "header_hex": header.hex(), "tracks": tracks}]
            image, _ = build(plan, root)
            tracks[0]["events"].reverse()
            with self.assertRaisesRegex(ValueError, "out-of-order events"):
                build(plan, root)

        pattern, = inspect(image)["patterns"]
        start = pattern["offset"]
        self.assertEqual((pattern["name"], pattern["length"], pattern["directory_word_04"]),
                         ("TIMING", 114, 114))
        self.assertEqual(image[start + 24:start + 28], b"\x72\0\0\0")
        self.assertEqual(pattern["bars"], 2)
        self.assertEqual(image[start + 48:start + 64], bytes.fromhex("21430200000000500c006000015a1800"))
        self.assertEqual(image[start + 104:start + 114], bytes.fromhex("000001004800b9020304"))
        self.assertEqual(pattern["tracks"][0]["events"][1]["tick"], 96)
        self.assertEqual(pattern["tracks"][11]["events"][0]["payload_hex"], "b9020304")
        pack_into("<I", image, start + 24, 116)
        with self.assertRaisesRegex(ValueError, "pattern length mismatch"):
            inspect(image)

    def test_rejects_changed_source_bad_loop_and_reordered_bass(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan["multisamples"].reverse()
            with self.assertRaisesRegex(ValueError, "before the bass"):
                build(plan, root)
            plan["multisamples"].reverse()

            stereo = plan["samples"][0]
            stereo["loop_frame"] = 3
            with self.assertRaisesRegex(ValueError, "loop must be within"):
                build(plan, root)
            stereo["loop_frame"] = 2

            (root / "mono.wav").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "WAV hash changed"):
                build(plan, root)


if __name__ == "__main__":
    unittest.main()
