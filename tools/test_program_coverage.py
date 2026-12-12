# SPDX-License-Identifier: GPL-3.0-only
"""Check factory mapping coverage independently of valid template links."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from build_sound_rom import build
from capture_audio import RATE, extract, file_hash
from preset_capture import acquisition, mapped_targets
from program_coverage import program_coverage, verify_capture, verify_indexed_events
from sample_capture import write_plan
from test_build_sound_rom import plan_fixture, wave_fixture


def kit_fixture(root):
    plan = plan_fixture(root)
    kit = bytearray(504)
    kit[0:2] = bytes([95, 86])
    kit[21] = 24
    for offset in range(24, len(kit), 20):
        kit[offset:offset + 3] = b"TWO"
        kit[offset + 9] = 99
    (root / "kit.bin").write_bytes(kit)
    return plan


class ProgramCoverageTest(unittest.TestCase):
    def test_envelope_only_replay_uses_active_pads_in_packed_tables(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            plan.update(compact=True, overlap_bass_pads=True)
            (root / "bass.bin").write_bytes(bytes(504))
            plan["programs"]["bass"] = [
                dict(name=f"B{i}", record="bass.bin", header=dict(pad_count=1, drum_bass_level=99,
                     midi_program_number=i), pads=[dict(slot=1, level=72, multisample_name="BASS")])
                for i in range(2)]
            pads = [dict(slot=i, multisample_name="TWO") for i in (1, 13, 14)]
            plan["programs"]["drum_percussion"][0]["pads"] = pads
            baseline, _ = build(plan, root)

            def compare():
                return program_coverage(plan, root, [0, 1], [80], envelope_baseline=baseline)

            with self.assertRaisesRegex(ValueError, "no envelope changes"):
                compare()
            pads[1]["attack"] = 3
            plan["programs"]["bass"][1]["pads"][0].update(decay=64, release=18)
            report = compare()
            self.assertEqual(report["envelope_changes"]["pads"], [
                dict(program=0, layer="percussion", pad=1, fields={"attack": [0, 3]}),
                dict(program=1, layer="bass", pad=None, fields={"decay": [0, 64], "release": [0, 18]})])
            path = root / "report.json"
            path.write_text(json.dumps(report))
            self.assertEqual(mapped_targets(path, envelopes=True)[1],
                             {(0, "percussion", 1, 60, 80), (1, "bass", None, 43, 80)})
            pads[1]["pan"] = 51
            with self.assertRaisesRegex(ValueError, "outside active pad"):
                compare()

    def test_repacked_samples_follow_names_and_include_both_channel_planes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            plan["programs"]["drum_percussion"][0]["pads"] = [{"slot": 1, "multisample_name": "TWO"}]
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps(plan))

            def changes():
                report = program_coverage(plan, root, iter([0]), iter([100, 101]), sample_baseline=baseline)
                path = root / "coverage.json"
                path.write_text(json.dumps(report))
                digest, selected = mapped_targets(path, changed=True)
                self.assertEqual(digest, report["rom_sha256"])
                self.assertEqual(selected, {(0, "drum", 1, 36, row["velocity"])
                                            for row in report["sample_changes"]["targets"]})
                return report["sample_changes"]

            # Removing the first directory entry also moves ZSTEREO from index 1 to 0.
            plan["samples"].pop(1)
            plan["multisamples"][1]["layers"][1]["sample"] = "ZSTEREO"
            result = changes()
            self.assertEqual(result["removed"], ["AMONO"])
            self.assertEqual(result["modified"], [])
            target, = result["targets"]
            self.assertEqual((target["velocity"], target["before_samples"], target["after_samples"]),
                             (101, ["AMONO"], ["ZSTEREO"]))

            # Change only the right channel of the last frame in the new plan.
            payload = bytearray((root / "stereo.wav").read_bytes())
            payload[-1] ^= 1
            altered = root / "altered.wav"
            altered.write_bytes(payload)
            plan["samples"][0].update(wav=altered.name, sha256=file_hash(altered))
            result = changes()
            self.assertEqual(result["modified"], ["ZSTEREO"])
            self.assertEqual([row["velocity"] for row in result["targets"]], [100, 101])

    def test_mono_replacement_measures_each_channel_and_the_original_mean(self):
        from struct import pack

        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            sample = plan["samples"][0]
            stereo = pack("<6h", -6, 5, -8, -2, 3, 3)
            sample.update(frames=[0, 3], **wave_fixture(root, "before.wav", 44100, 2, 2, stereo))
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps(plan))

            def changes(rate=44100):
                mono = pack("<4h", 0, -5, 3, 0)
                sample.update(wave_fixture(root, "after.wav", rate, 1, 2, mono))
                report = program_coverage(plan, root, [0], [80], sample_baseline=baseline)
                return report["sample_changes"]["mono_reductions"]

            self.assertEqual(changes(), [dict(name="ZSTEREO", frames=3, saved_pcm_bytes=6,
                                              peak_error_pcm16=6, rms_error_pcm16=(79 / 6) ** 0.5,
                                              peak_mean_error_pcm16=0.5)])
            self.assertEqual(changes(22050), [])
            del sample["loop_frame"]
            self.assertEqual(changes(), [])
            sample["loop_frame"] = 2
            sample["frames"] = [0, 4]
            self.assertEqual(changes(), [])

    def test_rate_changes_use_duration_and_both_plane_sizes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            sample = plan["samples"][0]
            del sample["loop_frame"]
            sample.update(frames=[0, 4], **wave_fixture(root, "before.wav", 40000, 2, 2, bytes(16)))
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps(plan))

            def changes():
                report = program_coverage(plan, root, [0], [80], sample_baseline=baseline)
                return report["sample_changes"]["one_shot_rate_changes"]

            self.assertEqual(changes(), [])
            sample.update(frames=[0, 3], **wave_fixture(root, "after.wav", 20000, 1, 2, bytes(6)))
            self.assertEqual(changes(), [dict(name="ZSTEREO", before_rate_hz=40000, after_rate_hz=20000,
                                              before_frames=4, after_frames=3, duration_delta_ms=0.05,
                                              saved_pcm_bytes=10)])
            sample["loop_frame"] = 1
            self.assertEqual(changes(), [])

    def test_longer_one_shots_compare_both_packed_planes_at_the_original_rate(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            sample = plan["samples"][0]
            del sample["loop_frame"]
            sample.update(frames=[0, 3])
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps(plan))
            with wave.open(str(root / "stereo.wav"), "rb") as wav:
                pcm = bytearray(wav.readframes(3) + bytes(12))

            def changes(rate=44100):
                sample.update(frames=[0, 5], **wave_fixture(root, "long.wav", rate, 2, 3, pcm))
                report = program_coverage(plan, root, [0], [80], sample_baseline=baseline)
                return report["sample_changes"]["extensions"]

            self.assertEqual(changes(), [dict(name="ZSTEREO", before_frames=3, after_frames=5,
                                              unchanged_prefix_frames=3)])
            pcm[2 * 6 + 1] ^= 1  # Left channel, last old frame.
            pcm[6 + 5] ^= 1  # Right channel, second frame.
            self.assertEqual(changes()[0]["unchanged_prefix_frames"], 1)
            self.assertEqual(changes(32000), [])
            sample["loop_frame"] = 1
            self.assertEqual(changes(), [])

    def test_equal_length_one_shots_report_first_changed_frame_across_channels(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            sample = plan["samples"][0]
            del sample["loop_frame"]
            sample["frames"] = [0, 3]
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps(plan))
            with wave.open(str(root / "stereo.wav"), "rb") as wav:
                pcm = bytearray(wav.readframes(3))

            def changes(rate=44100):
                sample.update(wave_fixture(root, "refit.wav", rate, 2, 3, pcm))
                report = program_coverage(plan, root, [0], [80], sample_baseline=baseline)
                changes = report["sample_changes"]
                self.assertFalse(changes["extensions"] or changes["shortenings"])
                return changes["one_shot_refits"]

            self.assertEqual(changes(), [])
            pcm[2 * 6 + 1] ^= 1
            pcm[6 + 5] ^= 1
            self.assertEqual(changes(), [dict(name="ZSTEREO", frames=3, unchanged_prefix_frames=1,
                                              sample_rate_hz=44100)])
            pcm[1] ^= 1
            self.assertEqual(changes()[0]["unchanged_prefix_frames"], 0)
            self.assertEqual(changes(32000), [])
            sample["loop_frame"] = 1
            self.assertEqual(changes(), [])

    def test_shorter_one_shots_report_stereo_suffix_and_old_peak(self):
        from struct import pack

        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            sample = plan["samples"][0]
            del sample["loop_frame"]
            words = [0, 0, 2, -7, 5, -9, 101, -32768, 0, 0]
            sample.update(frames=[0, 5], **wave_fixture(root, "full.wav", 44100, 2, 2, pack("<10h", *words)))
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps(plan))

            def changes(rate=44100):
                sample.update(frames=[2, 5], **wave_fixture(root, "cut.wav", rate, 2, 2, pack("<10h", *words)))
                report = program_coverage(plan, root, [0], [80], sample_baseline=baseline)
                self.assertFalse(report["sample_changes"]["extensions"])
                return report["sample_changes"]["shortenings"]

            self.assertEqual(changes(), [dict(name="ZSTEREO", before_frames=5, after_frames=3,
                                              unchanged_suffix_frames=3, old_prefix_peak_pcm16=7)])
            words[4] = 0
            self.assertEqual(changes()[0]["unchanged_suffix_frames"], 2)
            self.assertEqual(changes()[0]["old_prefix_peak_pcm16"], 9)
            words[7] += 1
            self.assertEqual(changes()[0]["unchanged_suffix_frames"], 1)
            self.assertEqual(changes()[0]["old_prefix_peak_pcm16"], 32768)
            words[8] = 1
            self.assertEqual(changes()[0]["unchanged_suffix_frames"], 0)
            self.assertEqual(changes(22050), [])
            sample["loop_frame"] = 3
            self.assertEqual(changes(), [])

    def test_shared_bass_keeps_unmapped_keys_and_checks_whole_record(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            (root / "bass.bin").write_bytes(bytes(504))
            plan["programs"]["bass"] = [dict(name="B", record="bass.bin",
                header=dict(pad_count=1, drum_bass_level=99),
                pads=[dict(slot=1, level=72, multisample_name="BASS")])]
            plan["multisamples"].append(plan["multisamples"][2] | {"name": "OTHER"})
            spec = dict(program=0, layer="bass", pad=None, candidates=[3, 2])
            plan["shared_pcm_pads"] = [spec]
            report = program_coverage(plan, root, [0], [80])
            rows = [t for t in report["targets"] if t["layer"] == "bass"]
            self.assertEqual([t["status"] for t in rows], ["shared_pcm", "missing_layer", "missing_layer"])
            self.assertEqual(rows[0]["candidate_indices"], [2, 3])
            for invalid in (spec | {"pad": 1}, spec | {"candidates": [1, 2]}):
                with self.assertRaisesRegex(ValueError, "shared PCM"):
                    program_coverage(plan | {"shared_pcm_pads": [invalid]}, root, [0], [80])
            plan["multisamples"][3]["velocity_to_start"] = 2
            with self.assertRaisesRegex(ValueError, "different multisample"):
                program_coverage(plan, root, [0], [80])

    def test_shared_pcm_preserves_ambiguity_and_requires_matching_controls(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            plan["programs"]["drum_percussion"][0]["pads"] = [
                {"slot": 19, "multisample_name": "TWO"}]
            plan["multisamples"][0] = plan["multisamples"][1] | {"name": "OTHER"}
            spec = dict(program=0, layer="percussion", pad=7, candidates=[1, 0])
            plan["shared_pcm_pads"] = [spec]
            result = program_coverage(plan, root, [0], [100, 101])
            shared = [t for t in result["targets"] if t["status"] == "shared_pcm"]
            self.assertEqual(len(shared), 2)
            for row in shared:
                self.assertEqual(row["candidate_indices"], [0, 1])
                self.assertEqual(row["multisample_index"], 1)
            self.assertNotIn("mapped", result["counts"])
            for indices in ([0], [1, 1], [0, 2], [0, -1], [0, 1, 99], [False, 1]):
                spec["candidates"] = indices
                with self.assertRaisesRegex(ValueError, "invalid shared PCM"):
                    program_coverage(plan, root, [0], [100])
            spec["candidates"] = [0, 1]
            for invalid in ({}, [None], [spec, spec], [spec | {"pad": 8}]):
                with self.assertRaisesRegex(ValueError, "shared PCM"):
                    program_coverage(plan | {"shared_pcm_pads": invalid}, root, [0], [100])
            plan["multisamples"][0]["velocity_to_start"] = 6
            with self.assertRaisesRegex(ValueError, "different multisample"):
                program_coverage(plan, root, [0], [100])

    def test_indexed_events_require_sound_and_dry_settings_after_program_change(self):
        args = ([45, 47], {"drum": 10, "percussion": 10}, [6, 12], [], [48, 80],
                2, 1550, 650, 0, ["percussion"])
        events, plan = acquisition(*args, dry=True, reference_index=439, pad_gate_ms=650)

        def payload(rows):
            return "".join(" ".join(map(str, row)) + "\n" for row in rows).encode()

        verify_indexed_events(payload(events), plan["takes"])
        other, _ = acquisition(*args, dry=True, reference_index=437, pad_gate_ms=650)
        with self.assertRaisesRegex(ValueError, "indexed sound"):
            verify_indexed_events(payload(other), plan["takes"])
        for index, event in enumerate(events):
            if event[2] == 0xF0:
                with self.assertRaisesRegex(ValueError, "indexed sound"):
                    verify_indexed_events(payload(events[:index] + events[index + 1:]), plan["takes"])
        with self.assertRaisesRegex(ValueError, "missing indexed attack"):
            verify_indexed_events(payload(events), plan["takes"] * 2)

    def test_tuned_indexed_reference_requires_matching_sysex_and_neutral_controls(self):
        args = ([13], {"drum": 10, "percussion": 10}, [1], [], [48, 80, 112],
                1, 1400, 650, 0, ["percussion"])
        events, plan = acquisition(*args, dry=True, reference_index=524, dry_tune=-12)
        payload = "".join(" ".join(map(str, row)) + "\n" for row in events).encode()
        controls = json.loads(json.dumps(plan["pad_properties"]))
        self.assertEqual(controls["percussion"]["42"], -12)
        self.assertEqual(plan["profile"], "preset-indexed")
        self.assertEqual([t["requested_multisample_index"] for t in plan["takes"]], [524] * 3)
        verify_indexed_events(payload, plan["takes"], pad_properties=plan["pad_properties"])
        verify_indexed_events(payload, plan["takes"], pad_properties=controls)
        with self.assertRaisesRegex(ValueError, "differ from plan"):
            verify_indexed_events(payload, plan["takes"])
        for patch in ({"42": 1}, {"42": -13}, {"42": True}, {"44": 99}, {"42": -12.0}):
            changed = {"percussion": controls["percussion"] | patch}
            with self.assertRaises(ValueError):
                verify_indexed_events(payload, plan["takes"], pad_properties=changed)

    def test_capture_is_bound_to_playable_target_and_image(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory) / "session"
            events, plan = acquisition([29], {"drum": 10, "bass": 1}, [1], [43], [80],
                                       1, 1500, 650, 0, ["bass"], dry=True)
            plan["rom_sha256"] = "a" * 64
            write_plan(folder, events, plan, 10, 0, [1])
            frames = plan["seconds"] * RATE
            (folder / "preamp.json").write_text(json.dumps([{"sensitivity_index": 28}] * 2))
            (folder / "capture.log").write_text(
                f"JACK period 1024\nWrote {frames} frames, 0 xruns, 0 dropped MIDI events\n")
            take, = plan["takes"]
            with wave.open(str(folder / "octa-5-6-raw.wav"), "wb") as wav:
                wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                wav.writeframes(bytes(6 * take["midi_frame"]))
                wav.writeframes(b"\x00\x00\x10" * 2000)
                wav.writeframes(bytes(6 * (frames - take["midi_frame"] - 1000)))
            extract(folder)
            report = {"rom_sha256": plan["rom_sha256"], "targets": [take | {"status": "mapped"}]}
            self.assertEqual(verify_capture(folder, report)["takes"], 1)
            with self.assertRaisesRegex(ValueError, "ROM mismatch"):
                verify_capture(folder, report | {"rom_sha256": "b" * 64})
            with self.assertRaisesRegex(ValueError, "unmapped"):
                verify_capture(folder, report | {"targets": []})
            path = folder / "extracted/manifest.json"
            manifest = json.loads(path.read_text())
            row, = manifest["samples"]
            clip = path.parent / row["file"]
            altered = bytearray(clip.read_bytes())
            altered[-1] ^= 1
            clip.write_bytes(altered)
            row["sha256"] = file_hash(clip)
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "differs from raw"):
                verify_capture(folder, report)
            (folder / "events.txt").write_text("")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                verify_capture(folder, report)

    def test_explicit_slots_and_layer_ranges(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = kit_fixture(root)
            plan["programs"]["drum_percussion"][0]["pads"] = [
                {"slot": 1, "level": 84},
                {"slot": 2, "multisample_name": "GAP"},
                {"slot": 3, "multisample_name": "TWO", "level": 0},
                {"slot": 13, "multisample_name": "TWO"},
            ]
            plan["programs"]["bass"] = [
                {"name": "LOW", "record": "kit.bin", "header": {"pad_count": 1},
                 "pads": [{"slot": 1, "multisample_name": "BASS"}]}
            ]
            result = program_coverage(plan, root, [0], [100, 101])
            baseline, _ = build(plan, root)
            with self.assertRaisesRegex(ValueError, "no playback rate changes"):
                program_coverage(plan, root, [0], [100, 101], rate_baseline=baseline)
            plan["samples"][0]["playback_rate_hz"] = 44097
            trial = program_coverage(plan, root, [0], [100, 101], rate_baseline=baseline)
            changes = trial["playback_changes"]
            self.assertEqual(changes["baseline_sha256"], result["rom_sha256"])
            self.assertEqual(changes["samples"], [
                {"index": 1, "name": "ZSTEREO", "before_hz": 44100, "after_hz": 44097}])
            self.assertEqual([(r["layer"], r["velocity"]) for r in changes["targets"]],
                             [("percussion", 100), ("bass", 100), ("bass", 101)])
            plan["multisamples"][1]["layers"][0]["level"] = 90
            with self.assertRaisesRegex(ValueError, "outside playback rate fields"):
                program_coverage(plan, root, [0], [100, 101], rate_baseline=baseline)
        self.assertEqual(result["counts"], {
            "mapped": 4, "muted": 2, "missing_layer": 6, "no_explicit_assignment": 42,
        })
        mapped = [row for row in result["targets"] if row["status"] == "mapped"]
        self.assertEqual([(r["layer"], r["pad"], r["sample_indices"]) for r in mapped],
                         [("percussion", 1, [1]), ("percussion", 1, [0]),
                          ("bass", None, [1]), ("bass", None, [1])])
