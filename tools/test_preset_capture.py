# SPDX-License-Identifier: GPL-3.0-only
"""Validate preset capture routing and isolation without MIDI hardware."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import PRE_ROLL, RATE, write_takes
from preset_capture import acquisition, mapped_targets, pending_targets


class PresetCaptureTest(unittest.TestCase):
    def test_initial_reload_uses_both_channels_without_rescheduling_strikes(self):
        channels = {"drum": 10, "percussion": 10, "bass": 1}
        for restore in (0, 45):
            args = ([45], channels, [1], [43], [112], 1, 2600, 650, restore, list(channels))
            original, baseline = acquisition(*args)
            events, meta = acquisition(*args, restore_first=True)
            self.assertEqual(meta, baseline | {"restore_first": True})
            self.assertNotIn("restore_first", baseline)
            self.assertEqual(events[12:], original)
            self.assertEqual([e[1:] for e in events[:12]], [e[1:] for e in events[-12:]])
            alternate = 0 if restore else 10
            self.assertEqual([e[2:] for e in events[:12] if e[1] == 2],
                             [(201, alternate), (192, alternate), (201, restore), (192, restore)])
            self.assertEqual([events[i][0] for i in (0, 6, 12)], [4410, 17640, 44100])
            self.assertTrue(all(a[0] < b[0] for a, b in zip(events, events[1:])))

    def test_factory_strikes_precede_each_pads_temporary_decay_edits(self):
        from pad_decay_capture import plan
        from sample_capture import property_message

        events, meta = plan(32, {9: 98, 7: 97})
        self.assertEqual(meta["profile"], "preset-decay-test")
        self.assertTrue(all(a[0] < b[0] for a, b in zip(events, events[1:])))
        expected = [(pad, code, velocity) for pad, codes in [(7, [None, 96, 97, 98]), (9, [None, 97, 98])]
                    for code in codes for velocity in (64, 96)]
        takes = meta["takes"]
        self.assertEqual([(t["pad"], t["test_decay"], t["velocity"]) for t in takes], expected)
        by_frame = {frame: list(data) for frame, _, *data in events}
        for take in takes:
            start = take["midi_frame"]
            self.assertEqual(by_frame[start], [0x99, take["note"], take["velocity"]])
            self.assertEqual(take["note_off_frame"] - start, RATE * 95 // 100)
            if take["velocity"] == 64 and take["test_decay"] is not None:
                self.assertEqual(by_frame[start - RATE // 5], list(property_message({44: take["test_decay"]})))
        for program, centers in [(100, {1: 80}), (0, {}), (0, {13: 50}), (0, {1: 99}), (0, {1: 0})]:
            with self.assertRaises(ValueError):
                plan(program, centers)

    def test_percussion_decay_sweep_routes_edits_and_clips_code_range(self):
        from pad_decay_capture import plan
        from sample_capture import pad_selection, property_message

        events, meta = plan(85, {12: 2}, layer="percussion", radius=2)
        takes = meta["takes"]
        self.assertEqual([t["test_decay"] for t in takes[::2]], [None, 1, 2, 3, 4])
        self.assertTrue(all(t["layer"] == "percussion" and t["note"] == 80 for t in takes))
        self.assertEqual(meta["program_change_channels"], [10])
        messages = {f: bytes(data) for f, _, *data in events}
        self.assertEqual(len(messages), len(events))
        for t in takes[2::2]:
            on = t["midi_frame"]
            self.assertEqual(messages[on - 3 * RATE // 10], property_message(pad_selection("percussion", 12)))
            self.assertEqual(messages[on - RATE // 5], property_message({44: t["test_decay"]}))
            self.assertEqual(messages[on], bytes([0x99, 80, 64]))
        for options in (dict(layer="bass"), dict(radius=0), dict(radius=98)):
            with self.assertRaises(ValueError):
                plan(85, {12: 2}, **options)

    def test_envelope_selection_checks_fields_and_includes_shared_pads(self):
        row = dict(program=1, layer="drum", pad=1, note=36, velocity=80,
                   status="shared_pcm", sample_indices=[1])
        edit = dict(program=1, layer="drum", pad=1, fields={"release": [0, 23]})
        with TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"

            def select(pads):
                changes = dict(baseline_sha256="a" * 64, pads=pads)
                path.write_text(json.dumps(dict(rom_sha256="b" * 64, targets=[row], envelope_changes=changes)))
                return mapped_targets(path, envelopes=True)[1]

            self.assertEqual(select([edit]), {(1, "drum", 1, 36, 80)})
            for invalid in ([], [edit, edit], [dict(edit, pad=None)], [dict(edit, layer="bass")],
                            [dict(edit, fields={"pan": [0, 5]})], [dict(edit, fields={"attack": [0, 0]})],
                            [dict(edit, fields={"release": [0, 100]})]):
                with self.assertRaises(ValueError):
                    select(invalid)

    def test_individual_tunings_select_pads_and_follow_midi_order(self):
        from sample_capture import dry_pad_properties, property_message
        channels = {"drum": 10, "percussion": 10, "bass": 1}
        args = ([39, 40], channels, [1, 2], [52], [48, 80], 1, 1300, 650, 0, list(channels))
        drum = dict(program=40, layer="drum", pad=2, tune=1)
        perc = dict(program=40, layer="percussion", pad=1, tune=-3)
        events, plan = acquisition(*args, dry=True, dry_tunes=[perc, drum])
        self.assertEqual(plan["profile"], "preset-tuned")
        self.assertEqual(plan["programs"], [40])
        self.assertEqual([(t["layer"], t["pad"], t["dry_tune"]) for t in plan["takes"]],
                         [("drum", 2, 1)] * 2 + [("percussion", 1, -3)] * 2)
        for row, take in zip((drum, perc), plan["takes"][::2], strict=True):
            self.assertNotIn(42, plan["pad_properties"][row["layer"]])
            message = property_message(dry_pad_properties(row["layer"], tune=row["tune"]))
            frame, = [event[0] for event in events if bytes(event[2:]) == message]
            self.assertEqual(frame, take["midi_frame"] - 230 * RATE // 1000)
        for invalid in ([], [drum, drum], [dict(drum, layer="bass")], [dict(drum, tune=13)],
                        [dict(drum, program=41)], [dict(drum, pad=True)], [None]):
            with self.assertRaises(ValueError):
                acquisition(*args, dry=True, dry_tunes=invalid)
        for options in ({}, dict(dry=True, dry_tune=1), dict(dry=True, mapped=set())):
            with self.assertRaises(ValueError):
                acquisition(*args, dry_tunes=[drum], **options)

    def test_tuned_dry_reference_changes_only_the_tune_field(self):
        args = ([54], {"drum": 10, "percussion": 10}, [8], [], [80], 1, 1300, 650, 0, ["percussion"])
        original, dry = acquisition(*args, dry=True)
        for tune, encoded in [(-4, b"\x7c\x7f\x03"), (1, b"\x01\x00\x00")]:
            events, plan = acquisition(*args, dry=True, dry_tune=tune)
            self.assertEqual(plan["pad_properties"]["percussion"][42], tune)
            self.assertEqual(plan["takes"], dry["takes"])
            changes = [(a, b) for a, b in zip(original, events, strict=True) if a != b]
            (before, after), = changes
            self.assertEqual(before[:2], after[:2])
            expected = bytes(before[2:]).replace(bytes([2, 42, 0, 0, 0]), bytes([2, 42]) + encoded)
            self.assertEqual(bytes(after[2:]), expected)
        self.assertEqual(acquisition(*args, dry=True), (original, dry))

    def test_dry_tuning_rejects_incompatible_profiles_and_layers(self):
        args = ([54], {"drum": 10, "bass": 1}, [8], [52], [80], 1, 1300, 650, 0)
        for options in ({}, {"bypass_effects": True}):
            with self.assertRaisesRegex(ValueError, "dry tuning"):
                acquisition(*args, ["drum"], dry_tune=1, **options)
        for layers, tune in [(["bass"], 1), (["drum", "bass"], -1), (["drum"], -13), (["drum"], 13)]:
            with self.assertRaisesRegex(ValueError, "dry tuning"):
                acquisition(*args, layers, dry=True, dry_tune=tune)

    def test_temporary_reference_preserves_program_and_changes_only_sound_selection(self):
        args = ([12], {"drum": 10, "bass": 1}, [1], [52, 60], [48, 112], 1, 1800, 750, 0, ["bass"])
        with self.assertRaisesRegex(ValueError, "dry tuning"):
            acquisition(*args, dry=True, reference_index=625, dry_tune=1)
        original, dry = acquisition(*args, dry=True)
        events, reference = acquisition(*args, dry=True, reference_index=625)
        self.assertEqual(reference["profile"], "preset-indexed")
        self.assertEqual(reference["kit"], 0)
        self.assertEqual(reference["takes"], [row | {"kit": 12, "requested_multisample_index": 625}
                                              for row in dry["takes"]])
        differences = [(before, after) for before, after in zip(original, events, strict=True) if before != after]
        self.assertEqual(len(differences), 2)
        for before, after in differences:
            self.assertEqual(before[0], after[0])
            self.assertEqual(bytes(after[2:]), bytes(before[2:-1]) + bytes([2, 39, 113, 4, 0, 247]))
        for options in ({}, {"dry": True, "mapped": set()}, {"dry": True, "bypass_effects": True}):
            with self.assertRaisesRegex(ValueError, "indexed reference"):
                acquisition(*args, reference_index=625, **options)

    def test_mapped_dry_notes_follow_each_program_and_velocity(self):
        rows = [
            dict(program=29, layer="bass", note=43, pad=None, velocity=80,
                 status="mapped", sample_indices=[0]),
            dict(program=29, layer="bass", note=52, pad=None, velocity=80, status="missing_layer"),
            dict(program=30, layer="bass", note=43, pad=None, velocity=80, status="no_explicit_assignment"),
            dict(program=31, layer="bass", note=52, pad=None, velocity=48,
                 status="mapped", sample_indices=[3]),
        ]
        with TemporaryDirectory() as folder:
            report = Path(folder) / "coverage.json"
            report.write_text(json.dumps({"rom_sha256": "a" * 64, "targets": rows}))
            digest, mapped = mapped_targets(report)
        self.assertEqual(digest, "a" * 64)
        args = ([29, 30, 31], {"drum": 10, "bass": 1}, [1], [43, 52], [48, 80],
                1, 1800, 650, 0, ["bass"])
        events, plan = acquisition(*args, dry=True, mapped=mapped)
        self.assertEqual(plan["programs"], [29, 31])
        self.assertEqual([event[2:] for event in events if event[2] == 0x90],
                         [(0x90, 43, 80), (0x90, 52, 48)])
        with self.assertRaisesRegex(ValueError, "no mapped"):
            acquisition(*args, mapped=set())
        with self.assertRaisesRegex(ValueError, "choose"):
            acquisition(*args, pending=set(), mapped=mapped)

    def test_shared_targets_require_explicit_selection(self):
        row = dict(program=39, layer="percussion", note=67, pad=7, velocity=80,
                   status="shared_pcm", sample_indices=[0], candidate_indices=[408, 411])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "report.json"
            path.write_text(json.dumps({"rom_sha256": "a" * 64, "targets": [row, dict(
                row, program=40, status="mapped")]}))
            self.assertEqual(mapped_targets(path)[1], {(40, "percussion", 7, 67, 80)})
            self.assertEqual(mapped_targets(path, shared=True)[1], {(39, "percussion", 7, 67, 80)})

    def test_changed_selection_includes_shared_and_excludes_removed_and_unchanged(self):
        row = dict(program=13, layer="percussion", pad=7, note=67, velocity=80,
                   status="mapped", sample_indices=[5])
        shared = dict(row, program=40, status="shared_pcm")
        removed = dict(row, program=41, status="missing_layer", sample_indices=[])
        affected = [dict(item, before_samples=["a"], after_samples=["a"]) for item in (row, shared)]
        affected.append(dict(removed, before_samples=["a"], after_samples=[]))
        changes = dict(baseline_sha256="b" * 64, modified=["a"], targets=affected)
        report = dict(rom_sha256="c" * 64, targets=[row, shared, removed, dict(row, velocity=112)])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "comparison.json"
            path.write_text(json.dumps(report | {"sample_changes": changes}))
            digest, selected = mapped_targets(path, changed=True)
            self.assertEqual(digest, report["rom_sha256"])
            self.assertEqual(selected, {(13, "percussion", 7, 67, 80), (40, "percussion", 7, 67, 80)})
            with self.assertRaises(ValueError):
                mapped_targets(path, changed=True, shared=True)
            for patch in ({"baseline_sha256": "bad"}, {"modified": []}, {"modified": "a"},
                          {"targets": affected * 2}, {"targets": [dict(affected[0], program=12)]},
                          {"targets": [dict(affected[0], sample_indices=[6])]},
                          {"targets": [dict(affected[0], after_samples=[])]}):
                path.write_text(json.dumps(report | {"sample_changes": changes | patch}))
                with self.subTest(patch=patch), self.assertRaises(ValueError):
                    mapped_targets(path, changed=True)

    def test_mapped_report_requires_digest_unique_keys_and_samples(self):
        row = dict(program=29, layer="bass", note=43, pad=None, velocity=80,
                   status="mapped", sample_indices=[0])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            for digest, rows in [("bad", [row]), ("b" * 64, [row, row]),
                                 ("b" * 64, [dict(row, sample_indices=[])])]:
                path.write_text(json.dumps({"rom_sha256": digest, "targets": rows}))
                with self.assertRaises(ValueError):
                    mapped_targets(path)

    def test_program_selection_and_pad_order(self):
        events, plan = acquisition(
            [100, 2], {"drum": 10, "percussion": 10, "bass": 1}, range(1, 13), [43],
            [48, 112], 2, 1500, 650, 0, ["drum", "percussion", "bass"],
        )
        self.assertEqual([event[2:] for event in events[:3]], [(0xB9, 0, 0), (0xB9, 32, 0), (0xC9, 100)])
        self.assertEqual([event[2:] for event in events[3:6]], [(0xB0, 0, 0), (0xB0, 32, 0), (0xC0, 100)])
        self.assertEqual([event[2:] for event in events if event[2] in (0xC9, 0xC0)][-4:],
                         [(0xC9, 10), (0xC0, 10), (0xC9, 0), (0xC0, 0)])
        self.assertEqual(plan["program_change_channels"], [10, 1])
        self.assertEqual(len(plan["takes"]), 200)
        first_program = plan["takes"][:100]
        self.assertEqual(
            [take["note"] for take in first_program[::4]],
            [36, 38, 37, 42, 44, 46, 48, 47, 41, 49, 51, 53,
             60, 61, 63, 64, 62, 75, 67, 68, 65, 66, 69, 80, 43],
        )
        self.assertEqual([(take["velocity"], take["repeat"]) for take in first_program[:4]],
                         [(48, 1), (48, 2), (112, 1), (112, 2)])
        self.assertEqual((first_program[-1]["layer"], first_program[-1]["channel"], first_program[-1]["pad"]),
                         ("bass", 1, None))
        self.assertEqual(plan["takes"][100]["program"], 2)
        self.assertEqual([event[2] & 0xF0 for event in events].count(0xF0), 0)
        for previous, current in zip(plan["takes"], plan["takes"][1:]):
            self.assertLessEqual(previous["midi_frame"] + previous["window_frames"],
                                 current["midi_frame"] - PRE_ROLL)
        self.assertLess(events[-1][0], plan["seconds"] * RATE)

    def test_extractor_retains_program_and_pad_labels(self):
        event = {
            "program": 2, "layer": "percussion", "pad": 3, "note": 63,
            "velocity": 80, "midi_frame": PRE_ROLL, "note_off_frame": RATE // 4,
            "window_frames": RATE,
        }
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            wav_file = directory / "raw.wav"
            raw = bytes((RATE + PRE_ROLL) * 6)
            with wave.open(str(wav_file), "wb") as wav:
                wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                wav.writeframes(raw)
            with wave.open(str(wav_file), "rb") as wav:
                take, = write_takes(wav, [event], [1000, 1000], directory / "takes")
            self.assertEqual((take["program"], take["layer"], take["pad"]), (2, "percussion", 3))
            self.assertEqual(take["file"], "takes/0001-program002-percussion-note063-vel080.wav")
            self.assertFalse(take["usable"])
            with wave.open(str(directory / take["file"]), "rb") as wav:
                self.assertEqual(wav.readframes(RATE + PRE_ROLL), raw)

    def test_dry_profile_preserves_the_selected_sound_and_restores_the_preset(self):
        events, plan = acquisition(
            [0], {"drum": 10, "percussion": 10, "bass": 1}, [12], [52], [80],
            1, 1800, 650, 0, ["percussion", "bass"], dry=True,
        )
        self.assertEqual(plan["profile"], "preset-dry")
        self.assertEqual(plan["pad_properties"]["bass"][45], 0)
        self.assertNotIn(45, plan["pad_properties"]["percussion"])
        packets = [bytes(event[2:]) for event in events if event[2] == 0xF0]
        property_ids = [[packet[i] for i in range(7, len(packet) - 1, 5)] for packet in packets]
        self.assertEqual(property_ids[0], [1, 20, 26])
        self.assertEqual(property_ids[1], [37, 38])
        self.assertEqual(property_ids[3], [37, 38])
        self.assertEqual(packets[1].hex(), "f000000e2d07022501000002260b0000f7")
        self.assertEqual(packets[3].hex(), "f000000e2d0702250200000226000000f7")
        self.assertTrue(all(39 not in ids for ids in property_ids))
        self.assertEqual([event[3] for event in events if event[2] == 0xC9], [10, 0, 10, 0])
        self.assertEqual([event[3] for event in events if event[2] == 0xC0], [10, 0, 10, 0])
        self.assertEqual([(take["layer"], take["note"]) for take in plan["takes"]],
                         [("percussion", 80), ("bass", 52)])

    def test_bypass_profile_preserves_pad_controls(self):
        events, plan = acquisition([2], {"drum": 10, "percussion": 10, "bass": 1}, [1], [52], [80],
                                   1, 1800, 650, 0, ["drum", "bass"], bypass_effects=True)
        self.assertEqual(plan["profile"], "preset-bypass")
        self.assertEqual(plan["pad_properties"], {})
        packets = [bytes(event[2:]) for event in events if event[2] == 0xF0]
        self.assertEqual(len(packets), 1)
        self.assertEqual([packets[0][i] for i in range(7, len(packets[0]) - 1, 5)], [1, 20, 26])
        self.assertEqual([event[3] for event in events if event[2] == 0xC9], [0, 2, 10, 0])
        self.assertEqual([event[3] for event in events if event[2] == 0xC0], [0, 2, 10, 0])

    def test_pending_stock_retakes_preserve_the_exact_target_combinations(self):
        keys = ("program", "layer", "pad", "note", "velocity")
        expected = [(4, "drum", 2, 38, 80), (6, "bass", None, 52, 112)]
        excluded = [(7, "drum", 2, 38, 80), (6, "drum", 2, 38, 48)]
        args = ([4, 5, 6], {"drum": 10, "percussion": 10, "bass": 1}, range(1, 13),
                [43, 52, 60], [80, 112], 1, 7000, 650, 0, ["drum", "percussion", "bass"])
        with TemporaryDirectory() as folder:
            report = Path(folder) / "coverage.json"
            report.write_text(json.dumps({
                "pending": [dict(zip(keys, row, strict=True)) for row in expected + excluded],
            }), encoding="utf-8")
            events, plan = acquisition(*args, pending=pending_targets(report))

        self.assertEqual(plan["programs"], [4, 6])
        self.assertEqual([tuple(take[key] for key in keys) for take in plan["takes"]], expected)
        self.assertTrue(all(take["window_frames"] == 7 * RATE for take in plan["takes"]))
        self.assertEqual([event[3] for event in events if event[2] == 0xC9], [4, 6, 10, 0])
        self.assertEqual([event[3] for event in events if event[2] == 0xC0], [4, 6, 10, 0])
        with self.assertRaisesRegex(ValueError, "no pending"):
            acquisition(*args, pending=set())

    def test_pad_gate_sweep_preserves_repeats_filters_and_bass(self):
        args = ([1], {"drum": 10, "percussion": 10, "bass": 1}, [8], [52], [48, 112],
                2, 1700, 650, 0, ["percussion", "bass"])
        selected = {(1, "percussion", 8, 68, 112), (1, "bass", None, 52, 48)}
        gates = [450, 150, 950]
        events, plan = acquisition(*args, mapped=selected, pad_gate_ms=gates)
        self.assertEqual(plan["programs"], [1])
        self.assertEqual([take["velocity"] for take in plan["takes"]], [112] * 6 + [48] * 2)
        self.assertEqual([take["repeat"] for take in plan["takes"]], [1, 2] * 4)
        for take, gate in zip(plan["takes"], [450, 450, 150, 150, 950, 950, 650, 650], strict=True):
            off = take["midi_frame"] + gate * RATE // 1000
            self.assertEqual(take["note_off_frame"], off)
            self.assertIn((off, 3, 0x80 + take["channel"] - 1, take["note"], 0), events)
        self.assertEqual(acquisition(*args, pad_gate_ms=[250]), acquisition(*args))
        with self.assertRaisesRegex(ValueError, "750 ms"):
            acquisition(*args, pad_gate_ms=[150, 951])
        for invalid in ([], [450, 450]):
            with self.assertRaisesRegex(ValueError, "distinct"):
                acquisition(*args, pad_gate_ms=invalid)

    def test_long_pad_gate_changes_only_pad_note_offs(self):
        args = ([45], {"drum": 10, "percussion": 10, "bass": 1}, [6], [52], [80, 112],
                2, 3350, 650, 0, ["drum", "percussion", "bass"])
        original, old = acquisition(*args, bypass_effects=True)
        events, plan = acquisition(*args, bypass_effects=True, pad_gate_ms=2600)
        self.assertEqual([e for e in original if e[2] != 0x89], [e for e in events if e[2] != 0x89])
        for before, take in zip(old["takes"], plan["takes"], strict=True):
            gate = 650 if take["layer"] == "bass" else 2600
            self.assertEqual(take["note_off_frame"] - take["midi_frame"], RATE * gate // 1000)
            self.assertEqual(before | {"note_off_frame": take["note_off_frame"]}, take)
            self.assertIn((take["note_off_frame"], 3, 0x80 + take["channel"] - 1, take["note"], 0), events)
        for invalid in (0, -1, 2601):
            with self.assertRaisesRegex(ValueError, "750 ms"):
                acquisition(*args, pad_gate_ms=invalid)
        with self.assertRaisesRegex(ValueError, "750 ms"):
            acquisition(*args, layer_windows_ms={"percussion": 3349}, pad_gate_ms=2600)

    def test_layer_windows_preserve_tails_and_schedule_the_next_note(self):
        args = ([15], {"drum": 10, "percussion": 10, "bass": 1}, [1], [52], [80],
                1, 2550, 650, 0, ["drum", "percussion", "bass"])
        _, plan = acquisition(*args, layer_windows_ms={"percussion": 1150, "bass": 1400})
        drum, percussion, bass = plan["takes"]
        for take, duration in zip((drum, percussion, bass), (2550, 1150, 1400), strict=True):
            self.assertEqual(take["window_frames"], RATE * duration // 1000)
        for previous, current in ((drum, percussion), (percussion, bass)):
            self.assertEqual(current["midi_frame"] - previous["midi_frame"],
                             previous["window_frames"] + RATE // 10)
        self.assertEqual(bass["window_frames"] - (bass["note_off_frame"] - bass["midi_frame"]),
                         RATE * 750 // 1000)
        with self.assertRaisesRegex(ValueError, "750 ms after every note-off"):
            acquisition(*args, layer_windows_ms={"bass": 1399})


if __name__ == "__main__":
    unittest.main()
