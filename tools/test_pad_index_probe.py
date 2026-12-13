# SPDX-License-Identifier: GPL-3.0-only
"""Check transient factory pad substitution and MIDI evidence."""

from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import extract, file_hash
from pad_index_probe import attack_candidates, compare, identify_attack, plan, verify_schedule
from sample_capture import RATE, acquisition, sound_message, write_plan


class PadIndexTest(unittest.TestCase):
    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for audio comparisons")
    def test_pitched_pair_finds_fractional_peak_on_the_correct_cycle(self):
        from unittest.mock import patch

        import numpy as np
        from match_preset_audio import CLIP_FRAMES
        from pad_index_probe import paired_scores

        def strike(offset):
            t = np.arange(CLIP_FRAMES) + offset
            left = np.sin(2 * np.pi * .35 * t) * np.exp(-t / 1500)
            right = .4 * np.sin(2 * np.pi * .29 * t)
            return np.column_stack((left, right)).astype(np.float32), 0

        factory = dict(program=84, layer="percussion", pad=11, velocity=48, sha256="a")
        edited = dict(requested_multisample_index=510, sha256="b")
        with patch("match_preset_audio.load_attack", side_effect=[strike(0), strike(5.5)]):
            row, = paired_scores(None, dict(samples=[factory, edited]))
        self.assertEqual(row["shift_frames"], 5.5)
        self.assertGreater(row["attack"], .9999)
        self.assertGreater(row["second"], .9999)
        self.assertAlmostEqual(row["gain_db"], 0, places=3)

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for audio comparisons")
    def test_shared_onset_keeps_real_midi_relative_delays(self):
        import numpy as np
        from match_preset_audio import MissingAttack
        from pad_index_probe import paired_scores

        with TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            rng = np.random.default_rng(422)
            noise = rng.integers(-100, 101, size=4000)

            def hit(name, start, precursor=False):
                pcm = np.zeros((10000, 2, 3), dtype=np.uint8)
                pcm[start:start + len(noise), :, 2] = noise[:, None].astype(np.uint8)
                if precursor:
                    pcm[880:968, :, 2] = 3
                with wave.open(str(path.parent / name), "wb") as raw:
                    raw.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                    raw.writeframes(pcm.tobytes())
                return dict(program=32, layer="percussion", pad=11, velocity=80, file=name,
                            frames=len(pcm), sha256=file_hash(path.parent / name),
                            requested_multisample_index=422)

            first = hit("a.wav", 1320, True)
            second = hit("b.wav", 1320)
            pair = dict(samples=[first, second])
            self.assertLess(paired_scores(path, pair)[0]["attack"], .995)
            row, = paired_scores(path, pair, shared_onset=True)
            self.assertEqual(row["detected_onsets"], (880, 1320))
            self.assertEqual(row["window_onset"], 880)
            self.assertEqual(row["shift_frames"], 0)
            self.assertGreater(row["attack"], .999)
            delayed = hit("c.wav", 1760)
            row, = paired_scores(path, dict(samples=[second, delayed]), shared_onset=True)
            self.assertLess(row["attack"], .995)
            with self.assertRaises(MissingAttack):
                paired_scores(path, dict(samples=[first, hit("d.wav", 4400)]), shared_onset=True)

    def test_grid_combines_separate_velocity_and_gain_evidence(self):
        from pad_index_probe import grid_winner

        def row(velocity):
            probes = [dict(index=i, attack=.999, gain_db=.01) for i in (349, 351, 352)]
            repeats = [dict(indices=pair, attack=.999, gain_db=.02)
                       for pair in [(349, 351), (349, 352), (351, 352)]]
            return dict(velocity=velocity, probes=probes, repeats=repeats)

        rows = [row(v) for v in (48, 80, 112)]
        rows[0]["probes"][0]["attack"] = .98
        rows[1]["probes"][2]["gain_db"] = -.5
        self.assertEqual(grid_winner(rows), 351)
        for change in (dict(attack=.989, gain_db=1), dict(gain_db=-.49), dict(gain_db=float("inf"))):
            ambiguous = deepcopy(rows)
            ambiguous[1]["probes"][2].update(change)
            self.assertIsNone(grid_winner(ambiguous))
        unstable = deepcopy(rows)
        unstable[2]["repeats"][1]["gain_db"] = .051
        self.assertIsNone(grid_winner(unstable))
        conflict = row(127)
        conflict["probes"][1]["attack"] = .97
        self.assertIsNone(grid_winner(rows + [conflict]))
        for incomplete in (rows[:-1], rows + [row(112)]):
            with self.assertRaisesRegex(ValueError, "velocity"):
                grid_winner(incomplete)
        for field in ("probes", "repeats"):
            incomplete = deepcopy(rows)
            incomplete[1][field].pop()
            with self.assertRaises(ValueError):
                grid_winner(incomplete)

    def test_single_gain_candidate_requires_independent_matching_pairs(self):
        from pad_index_probe import corroborate_index

        rows = [dict(program=38, layer="percussion", pad=11, index=514, velocity=v,
                     original_sha256=f"a{v}", edited_sha256=f"b{v}", attack=.995, gain_db=-.05)
                for v in (48, 80, 112)]
        self.assertEqual(corroborate_index([514], rows), 514)
        self.assertIsNone(corroborate_index([514, 515], rows))
        self.assertIsNone(corroborate_index([514], rows[:-1]))
        for change in (dict(index=515), dict(program=39), dict(attack=.9949), dict(gain_db=.051),
                       dict(edited_sha256="a48"), dict(velocity=127)):
            with self.subTest(change=change):
                self.assertIsNone(corroborate_index([514], [*rows[:-1], rows[-1] | change]))
        extra = rows[0] | dict(original_sha256="c", edited_sha256="d", gain_db=.2)
        self.assertIsNone(corroborate_index([514], [*rows, extra]))

    def test_gain_winner_requires_a_repeatable_original_and_one_separated_rival(self):
        from pad_index_probe import gain_winner

        a = dict(index=227, attack=.995, gain_db=-.05, original_sha256="a", edited_sha256="b")
        b = dict(index=229, attack=.999, gain_db=.5, original_sha256="c", edited_sha256="d")
        self.assertEqual(gain_winner([b, a], .995, .05), 227)
        for field, value in (("attack", .994), ("gain_db", -.49), ("gain_db", float("inf"))):
            self.assertIsNone(gain_winner([a, b | {field: value}], 1, 0))
        self.assertIsNone(gain_winner([a, b], 1, .051))
        self.assertIsNone(gain_winner([a, b], .994, 0))
        self.assertIsNone(gain_winner([a | {"gain_db": .051}, b], 1, 0))
        for duplicate in ({"index": 227}, {"edited_sha256": "a"}):
            with self.assertRaises(ValueError):
                gain_winner([a, b | duplicate], 1, 0)


    def test_repeated_dry_votes_reject_ambiguity_and_missing_evidence(self):
        rows = [(412, "a"), (412, "b"), (424, "c"), (424, "d")]
        scores = [.995, .999, .92, .93]
        self.assertEqual(identify_attack(rows, scores)["index"], 412)
        self.assertIsNone(identify_attack(rows[:-1], scores[:-1])["index"])
        self.assertIsNone(identify_attack(rows, [.99, .999, .92, .93])["index"])
        self.assertIsNone(identify_attack(rows, [.995, .999, .995, .93])["index"])
        with self.assertRaises(ValueError):
            identify_attack(rows, [.995, .999, float("nan"), .93])

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for audio comparisons")
    def test_identification_requires_the_edited_strike_to_confirm_the_requested_index(self):
        import numpy as np

        def record(folder, events, meta, indices, *, scale=1, marker=0):
            write_plan(folder, events, meta, 10, 0, meta.get("program_change_channels", []))
            frames = meta["seconds"] * RATE
            (folder / "capture.log").write_text(
                f"JACK period 512\nWrote {frames} frames, 0 xruns, 0 dropped MIDI events\n")
            (folder / "preamp.json").write_text(json.dumps([{"sensitivity_index": 28}] * 2))
            pcm = bytearray(6 * frames)
            for take, index in zip(meta["takes"], indices, strict=True):
                start = 6 * (take["midi_frame"] + 800)
                samples = np.random.default_rng(index).integers(-300000, 300000, 3000)
                if take["repeat"] == 2:
                    samples *= scale
                samples[0] += take["repeat"] + marker
                burst = b"".join(int(sample).to_bytes(3, "little", signed=True) * 2 for sample in samples)
                pcm[start:start + len(burst)] = burst
            with wave.open(str(folder / "octa-5-6-raw.wav"), "wb") as raw:
                raw.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                raw.writeframes(pcm)
            extract(folder)
            return folder / "extracted/manifest.json"

        with TemporaryDirectory() as directory:
            root = Path(directory)
            dry = acquisition([412, 424], "drum", 1, 10, 36, 0, [127], 1050, 250, profile="dry", repeats=2)
            reference = record(root / "dry", *dry, [412, 412, 424, 424])
            probe = plan({(11, "percussion", 6): 424}, 127)
            original, = compare(record(root / "probe", *probe, [412, 424]), reference)
            self.assertEqual(original["identified_index"], 412)
            failed, = compare(record(root / "unchanged", *probe, [412, 412]), reference)
            self.assertIsNone(failed["identified_index"])

            from pad_index_probe import corroborate_runs, resolve_attacks, resolve_gain, resolve_grid

            rival = plan({(11, "percussion", 6): 412}, 127)
            first = record(root / "first", *probe, [412, 412])
            second = record(root / "second", *rival, [412, 412], scale=2, marker=20)
            winner, = resolve_gain(first, second)
            self.assertEqual(winner["index"], 424)
            self.assertAlmostEqual(winner["probes"][1]["gain_db"], 6.0206, places=3)
            self.assertIsNone(resolve_attacks([first, second])[0]["index"])
            alt = record(root / "alt", *rival, [412, 413], marker=30)
            third = plan({(11, "percussion", 6): 425}, 127)
            other = record(root / "third", *third, [412, 425], marker=40)
            result, = resolve_attacks([other, first, alt])
            self.assertEqual(result["index"], 424)
            self.assertEqual(len(result["repeats"]), 3)
            unstable = record(root / "unstable", *third, [400, 425], marker=50)
            self.assertIsNone(resolve_attacks([first, alt, unstable])[0]["index"])
            with self.assertRaisesRegex(ValueError, "at least two"):
                resolve_attacks([first])
            groups = []
            for v in (48, 80, 112):
                paths = []
                for index in (424, 412):
                    schedule = plan({(11, "percussion", 6): index}, v)
                    paths.append(record(root / f"v{v}-{index}", *schedule, [412, 412],
                                        marker=v * 10 + index, scale=2 if index == 412 and v == 80 else 1))
                groups.append(paths)
            self.assertEqual(resolve_grid(groups)[0]["index"], 424)
            consistent, changed_gain = zip(*groups)
            self.assertEqual(corroborate_runs(consistent, shared_onset=True)[0]["index"], 424)
            self.assertIsNone(corroborate_runs(changed_gain)[0]["index"])
            with self.assertRaisesRegex(ValueError, "velocities"):
                corroborate_runs(consistent[:-1])
            with self.assertRaisesRegex(ValueError, "reused strike"):
                corroborate_runs(consistent + consistent[:1])
            with self.assertRaisesRegex(ValueError, "multiple substitutions"):
                corroborate_runs(consistent + changed_gain)
            with self.assertRaisesRegex(ValueError, "reused strike"):
                resolve_grid(groups + groups[:1])
            with self.assertRaisesRegex(ValueError, "different substitutions"):
                resolve_gain(first, first)
            changed = plan({(11, "percussion", 6): 412}, 112)
            wrong = record(root / "other", *changed, [412, 412], scale=2, marker=21)
            with self.assertRaisesRegex(ValueError, "velocities"):
                resolve_gain(first, wrong)

    def test_intersection_uses_every_index_and_every_repeat(self):
        def take(velocity, indices):
            return dict(program=7, layer="drum", pad=4, velocity=velocity, usable=True,
                        reference_indices_compared=4, attack_scores=[
                            dict(index=i, attack_correlation=0.995 if i in indices else 0.9)
                            for i in (1, 2, 3, 4)])

        rows = [take(48, [1, 2, 3]), take(80, [2, 3]), take(112, [1, 3])]
        self.assertEqual(attack_candidates(rows, intersect=True), {(7, "drum", 4): 3})
        self.assertEqual(attack_candidates(rows), {})
        isolated = [take(48, [3]), *rows[1:]]
        self.assertEqual(attack_candidates(isolated, intersect=True, unique_at=48), {(7, "drum", 4): 3})
        self.assertEqual(attack_candidates(isolated, intersect=True, unique_at=112), {})
        self.assertEqual(attack_candidates(isolated + rows[:1], intersect=True, unique_at=48), {})
        with self.assertRaises(ValueError):
            attack_candidates(isolated, intersect=True, unique_at=127)
        with self.assertRaises(ValueError):
            attack_candidates(isolated, unique_at=48)
        absent = take(112, [1, 3])
        del absent["attack_scores"][1]
        absent["reference_indices_compared"] -= 1
        for bad in (rows[:-1], rows[:2] + [absent], rows[:2] + [take(112, [2, 3])], rows + [take(48, [1])],
                    rows + [rows[0] | {"reference_indices_compared": 5}],
                    rows + [rows[0] | {"usable": False}], rows + [rows[0] | {"attack_scores": []}]):
            self.assertEqual(attack_candidates(bad, intersect=True), {})

    def test_attack_suggestions_require_every_velocity_and_repeat(self):
        def take(velocity, index=179, rival=0.8):
            return dict(program=7, layer="drum", pad=4, velocity=velocity, usable=True, attack_leaders=[
                dict(index=index, attack_correlation=0.999),
                dict(index=180, attack_correlation=rival),
            ])

        rows = [take(v) for v in (48, 80, 112)]
        self.assertEqual(attack_candidates(rows), {(7, "drum", 4): 179})
        self.assertEqual(attack_candidates(rows[:-1]), {})
        for bad in (take(80, 178), take(48, rival=0.995), take(80, rival=float("nan")),
                    take(48) | {"usable": False}, take(80) | {"attack_leaders": []}):
            self.assertEqual(attack_candidates([*rows, bad]), {})

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for audio comparisons")
    def test_identical_short_hits_and_replaced_clip(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory) / "probe"
            events, meta = plan({(7, "drum", 4): 179})
            write_plan(folder, events, meta, 10, 0, meta["program_change_channels"])
            frames = meta["seconds"] * RATE
            (folder / "capture.log").write_text(
                f"JACK period 512\nWrote {frames} frames, 0 xruns, 0 dropped MIDI events\n")
            (folder / "preamp.json").write_text(json.dumps([{"sensitivity_index": 28}] * 2))
            pcm = bytearray(6 * frames)
            burst = b"\x00\x00\x10" * 1024
            for take in meta["takes"]:
                start = 6 * (take["midi_frame"] + 800)
                pcm[start:start + len(burst)] = burst
            with wave.open(str(folder / "octa-5-6-raw.wav"), "wb") as raw:
                raw.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                raw.writeframes(pcm)
            rows = extract(folder)
            manifest = folder / "extracted/manifest.json"
            match, = compare(manifest)
            from fit_pad_mix import recordings

            _, _, source, factory = next(iter(recordings([manifest], ("preset-bypass",))))
            self.assertEqual(source["samples"], [factory])
            self.assertEqual(factory["repeat"], 1)
            self.assertGreater(match["attack"], 0.999)
            self.assertIsNone(match["second"])
            self.assertAlmostEqual(match["gain_db"], 0, places=4)
            clip = manifest.parent / rows[0]["file"]
            with clip.open("r+b") as stream:
                stream.seek(-1, 2)
                stream.write(b"X")
            with self.assertRaisesRegex(ValueError, "changed index"):
                compare(manifest)
            changed = json.loads(manifest.read_text())
            changed["samples"][0]["sha256"] = file_hash(clip)
            manifest.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "original capture"):
                compare(manifest)

    def test_only_second_strike_uses_selected_sound(self):
        choices = {(7, "drum", 4): 179, (7, "percussion", 5): 434, (42, "drum", 4): 180}
        events, meta = plan(choices)
        self.assertEqual(len(meta["takes"]), 6)
        verify_schedule(meta["takes"], events)
        self.assertEqual(sorted(events), events)
        for first, second in zip(meta["takes"][::2], meta["takes"][1::2], strict=True):
            self.assertNotIn("requested_multisample_index", first)
            layer, pad = first["layer"], first["pad"]
            index = choices[first["program"], layer, pad]
            self.assertEqual(second["requested_multisample_index"], index)
            message = sound_message(layer, pad, index)
            frame = second["midi_frame"] - RATE // 4
            self.assertGreater(frame, first["midi_frame"] + first["window_frames"])
            self.assertIn((frame, len(message), *message), events)
        self.assertLess(events[-1][0], meta["seconds"] * RATE)

    def test_reject_missing_restore_and_mislabeled_hits(self):
        events, meta = plan({(0, "drum", 4): 179})
        rows = meta["takes"]
        with self.assertRaisesRegex(ValueError, "schedule"):
            verify_schedule(rows, events[:-1])
        for target, field in ((0, "velocity"), (0, "requested_multisample_index"),
                              (1, "requested_multisample_index"), (1, "note_off_frame")):
            changed = deepcopy(rows)
            changed[target][field] = 64
            with self.assertRaises(ValueError):
                verify_schedule(changed, events)

    def test_bad_targets(self):
        with self.assertRaisesRegex(ValueError, "hold the note"):
            plan({(0, "drum", 1): 10}, gate_ms=100)
        for choices in ({}, {(0, "bass", 1): 10}, {(0, "percussion", 13): 100},
                        {(0, "drum", 1): 585}, {(100, "drum", 1): 1}):
            with self.assertRaises(ValueError):
                plan(choices)
