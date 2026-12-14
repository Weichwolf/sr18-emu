# SPDX-License-Identifier: GPL-3.0-only
"""Check sparse layer expansion and packed ROM invariants."""

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from drum_range_bank import selectors, verify as verify_ranges
from drum_velocity import assign_ranges, audition, expand, share_anchors, verify, verify_audition
from program_coverage import VELOCITIES, build_coverage
from test_build_sound_rom import plan_fixture


def voice():
    return dict(name="DRUM", kind="drum", layers=[
        dict(sample="AMONO", velocity=[v, v], keys=[64, 64], root=64) for v in VELOCITIES])


class DrumVelocityTest(unittest.TestCase):
    def test_share_anchors_uses_one_firmware_level_and_preserves_other_users(self):
        import math

        gains = [i * i for i in range(100)]
        plan = dict(multisamples=[voice(), voice()],
                    samples=[dict(name=n) for n in ("AMONO", "SOFT", "HARD")])
        plan["multisamples"][0]["layers"][2]["sample"] = "HARD"
        plan["multisamples"][0]["velocity_to_start"] = 5
        original = deepcopy(plan)
        ratio = 20 * math.log10(gains[69] / gains[99])
        first = share_anchors(plan, gains, 0, "AMONO", "SOFT", ratio + .01)
        self.assertEqual(plan, original)
        self.assertEqual(first["samples"], plan["samples"])
        self.assertEqual(first["multisamples"][0]["velocity_to_start"], 5)
        self.assertEqual(first["multisamples"][1], voice())
        before = plan["multisamples"][0]["layers"]
        after = first["multisamples"][0]["layers"]
        self.assertEqual(after[:2], [dict(r, sample="SOFT", level=69) for r in before[:2]])
        self.assertEqual(after[2], before[2])
        second = share_anchors(first, gains, 1, "AMONO", "SOFT", ratio)
        self.assertEqual([s["name"] for s in second["samples"]], ["SOFT", "HARD"])
        for delta, tolerance in ((.03, .02), (0, 1), (float("nan"), .02)):
            with self.assertRaisesRegex(ValueError, "one firmware level"):
                share_anchors(plan, gains, 0, "AMONO", "SOFT", ratio + delta, tolerance_db=tolerance)
        with self.assertRaisesRegex(ValueError, "distinct"):
            share_anchors(plan, gains, 0, "AMONO", "MISSING", ratio)
        with self.assertRaisesRegex(ValueError, "level table"):
            share_anchors(plan, gains[:-1], 0, "AMONO", "SOFT", ratio)

    def test_measured_ranges_cover_every_velocity_and_keep_each_voice_separate(self):
        plan = dict(multisamples=[voice(), voice(), voice()],
                    samples=[dict(name=n) for n in ("AMONO", "MID", "A", "B")])
        original = deepcopy(plan)
        shared = [(1, "AMONO"), (101, "MID")]
        trial = assign_ranges(plan, {0: shared + [(113, "A")], 1: shared + [(113, "B")]})
        self.assertEqual(plan, original)
        self.assertEqual(trial["samples"], plan["samples"])
        self.assertEqual(trial["multisamples"][2], plan["multisamples"][2])
        for index, hard in enumerate(("A", "B")):
            layers = trial["multisamples"][index]["layers"]
            for velocity in range(1, 128):
                active = [r for r in layers if r["velocity"][0] <= velocity <= r["velocity"][1]]
                expected = "AMONO" if velocity <= 100 else "MID" if velocity <= 112 else hard
                self.assertEqual([r["sample"] for r in active], [expected])
                self.assertEqual(active[0]["root"], 64)
        for starts in ([], [2], [True], [1, 1], [1, 3, 2], [1, 128]):
            with self.assertRaisesRegex(ValueError, "velocity"):
                assign_ranges(plan, {0: [(v, "A") for v in starts]})
        with self.assertRaisesRegex(ValueError, "unknown"):
            assign_ranges(plan, {1: [(1, "UNKNOWN")]})
        with self.assertRaisesRegex(ValueError, "fixed drum"):
            assign_ranges(trial, {0: shared})

    def test_measured_switches_survive_packing(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan.update(programs={}, compact=True, overlap_empty_slots=True)
            plan["multisamples"].insert(1, voice())
            trial = assign_ranges(plan, {1: [(1, "AMONO"), (101, "ZSTEREO"), (113, "AMONO")]})
            _, inventory, _ = build_coverage(trial, root, [], VELOCITIES, False)
            layers = inventory["multisamples"][1]["layers"]
            self.assertEqual([(r["velocity_low"], r["velocity_high"], r["name"]) for r in layers if r["name"]],
                             [(1, 100, "AMONO"), (101, 112, "ZSTEREO"), (113, 127, "AMONO")])

    def test_expand_only_identical_fixed_drum_anchors(self):
        drum = voice()
        skip = [dict(drum, kind="bass"), dict(drum, layers=[]), dict(drum, velocity_to_start=1),
                dict(drum, velocity_to_filter=1), dict(drum, layers=drum["layers"][:2])]
        for change in (dict(velocity=[49, 49]), dict(sample="ZSTEREO"), dict(root=65), dict(level=98),
                       dict(tuning_cents=1), dict(velocity_to_tune=1), dict(keys=[63, 64])):
            other = voice()
            other["layers"][1].update(change)
            skip.append(other)
        for change in (dict(level=0), dict(velocity_to_tune=1), dict(keys=[63, 65])):
            skip.append(dict(drum, layers=[dict(layer, **change) for layer in drum["layers"]]))
        initial = dict(multisamples=[drum, *skip])
        original = deepcopy(initial)
        result, indices = expand(initial)
        self.assertEqual(initial, original)
        self.assertEqual(indices, [0])
        self.assertEqual(result["multisamples"][1:], skip)
        self.assertEqual(result["multisamples"][0]["layers"], [dict(drum["layers"][0], velocity=[1, 127])])
        self.assertEqual(expand(result), (result, []))

    def test_audition_keeps_shared_and_unrelated_records(self):
        drum = voice()
        drum["layers"][1]["sample"] = "OTHER"
        drum["layers"][2]["sample"] = "HARD"
        plan = dict(multisamples=[drum, voice()],
                    samples=[dict(name=n) for n in ("AMONO", "OTHER", "HARD", "UNUSED")])
        original = deepcopy(plan)
        trial, removed = audition(plan, 0, 112)
        self.assertEqual(plan, original)
        self.assertEqual(removed, ["OTHER"])
        self.assertEqual([s["name"] for s in trial["samples"]], ["AMONO", "HARD", "UNUSED"])
        self.assertEqual(trial["multisamples"][0]["layers"], [dict(drum["layers"][2], velocity=[1, 127])])
        for args in [(-1, 48), (2, 48), (0, 64)]:
            with self.assertRaises(ValueError):
                audition(plan, *args)
        drum["layers"][1]["level"] = 80
        with self.assertRaises(ValueError):
            audition(plan, 0, 112)

    def test_audition_checks_packed_records(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan.update(programs={})
            drum = voice()
            drum["layers"][1]["sample"] = "ZSTEREO"
            plan["multisamples"].insert(1, drum)
            trial, removed = audition(plan, 1, 112)
            before, after = [build_coverage(p, root, [], VELOCITIES, False) for p in (plan, trial)]
            report = verify_audition(before, after, 1, "AMONO", removed)
            self.assertEqual(report["changes"]["removed"], [])
            with self.assertRaisesRegex(ValueError, "sample changes"):
                verify_audition(before, after, 1, "AMONO", ["ZSTEREO"])

    def test_preserve_slots_at_measured_switches(self):
        drum = voice()
        drum["layers"][-1]["sample"] = "HARD"
        self.assertEqual(selectors(drum, [(1, "AMONO"), (106, "HARD")]),
                         [(1, "AMONO"), (80, "AMONO"), (106, "HARD")])
        for ranges in ([(1, "HARD")], [(1, "AMONO")],
                       [(1, "AMONO"), (81, "OTHER"), (91, "HARD")],
                       [(1, "AMONO"), (106, "HARD"), (125, "OTHER")]):
            with self.assertRaises(ValueError):
                selectors(drum, ranges)

    def test_range_bank_limits_edits_to_selected_slots(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan.update(programs={})
            plan["multisamples"].insert(1, voice())
            assignments = {1: selectors(voice(), [(1, "AMONO")])}
            trial = assign_ranges(plan, assignments)
            before, after = [build_coverage(p, root, [], VELOCITIES, False)[0]
                             for p in (plan, trial)]
            verify_ranges(before, after, assignments)
            with self.assertRaisesRegex(ValueError, "unexpected"):
                verify_ranges(before, before, assignments)
            altered = bytearray(after)
            altered[-1] ^= 1
            with self.assertRaisesRegex(ValueError, "unexpected"):
                verify_ranges(before, altered, assignments)

    def test_overlap_preserves_active_layers_and_all_unrelated_bytes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = plan_fixture(root)
            plan.update(programs={}, compact=True, overlap_empty_slots=True)
            plan["multisamples"].insert(1, voice())
            plan["multisamples"].insert(2, dict(voice(), name="ALIAS"))
            trial, indices = expand(plan)
            before, after = [build_coverage(p, root, [], VELOCITIES, False) for p in (plan, trial)]
            report = verify(before, after, indices)
            self.assertEqual(report["expanded_indices"], [1, 2])
            with self.assertRaisesRegex(ValueError, "unselected"):
                verify(before, after, [1])
            altered = bytearray(after[0])
            altered[-1] ^= 1
            with self.assertRaisesRegex(ValueError, "unexpected ROM"):
                verify(before, (altered, *after[1:]), indices)
            with self.assertRaisesRegex(ValueError, "anchor mappings"):
                verify(before, (*after[:2], dict(targets=[{}])), indices)

    def test_indexed_evidence_checks_all_velocities_and_digests(self):
        from importlib.util import find_spec
        if not find_spec("numpy"):
            self.skipTest("NumPy is required for matching dry strikes")
        import json
        from capture_audio import file_hash
        from drum_velocity import verify_recordings
        from sample_capture import acquisition, write_plan

        with TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "dry"
            events, plan = acquisition([1], "drum", 1, 10, 36, 0, VELOCITIES, 900, 500, profile="dry")
            write_plan(folder, events, plan, 10, 0)
            dest = folder / "extracted"
            dest.mkdir()
            rows = []
            for take in plan["takes"]:
                path = dest / str(take["velocity"])
                path.write_bytes(bytes([take["velocity"]]))
                rows.append(dict(take, file=path.name, sha256=file_hash(path), usable=True))
            manifest = dict(plan, samples=rows, preamp=[28, 28], octa_inputs=[5, 6], channels=2, pcm_bits=24,
                            xruns=0, dropped_midi_events=0, events_sha256=file_hash(folder / "events.txt"))
            meta = dest / "manifest.json"
            meta.write_text(json.dumps(manifest))
            self.assertEqual(set(verify_recordings(root, [1])[1]), set(VELOCITIES))
            with self.assertRaisesRegex(ValueError, "missing comparable"):
                verify_recordings(root, [1, 2])
            rows[0]["note"] = 52
            meta.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "incorrect MIDI"):
                verify_recordings(root, [1])
            rows[0]["note"] = 36
            meta.write_text(json.dumps(manifest))
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "changed recording"):
                verify_recordings(root, [1])
