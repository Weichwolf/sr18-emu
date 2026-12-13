# SPDX-License-Identifier: GPL-3.0-only
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pad_gate_bank import measurements, paired_results, replay, schedule, sustained
from sample_capture import RATE, write_plan
from stock_replay import key


class GateBankTests(unittest.TestCase):
    def setUp(self):
        self.selected = {(80, "percussion", p, note, v)
                         for p, note in ((9, 65), (10, 66)) for v in (48, 80, 112)}
        self.levels = dict(short_pre=[-70, -90], long_pre=[-70, -85],
                           short_post=[-76, -82], long_post=[-75, -83])
        self.score = dict(note_db=.5, tail_db=1, band_db=1.5)
        self.row = dict(score=self.score, levels_dbfs=self.levels)

    def test_schedule(self):
        _, plan = schedule([80], self.selected)
        self.assertEqual(plan["profile"], "preset-bypass")
        self.assertTrue(plan["restore_first"])
        self.assertEqual([key(t) for t in plan["takes"]],
                         [k for k in sorted(self.selected) if k[-1] == 112 for _ in range(2)])
        self.assertEqual([t["note_off_frame"] - t["midi_frame"] for t in plan["takes"]],
                         [RATE * 150 // 1000, RATE * 800 // 1000] * 2)
        _, quiet = schedule([80], self.selected, velocity=48, held_ms=900)
        self.assertEqual([t["velocity"] for t in quiet["takes"]], [48] * 4)
        self.assertEqual([t["note_off_frame"] - t["midi_frame"] for t in quiet["takes"]],
                         [RATE * 150 // 1000, RATE * 900 // 1000] * 2)
        _, longer = schedule([80], self.selected, window_ms=2901)
        self.assertEqual({t["window_frames"] for t in longer["takes"]}, {RATE * 2901 // 1000})

    def test_audibility(self):
        self.assertTrue(sustained(self.row))
        self.levels["short_post"][0] = -76.01
        self.assertFalse(sustained(self.row))
        self.levels.update(short_post=[-81, -85], long_post=[-81, -86])
        self.assertFalse(sustained(self.row))
        self.levels["short_pre"][1] = float("nan")
        with self.assertRaises(ValueError):
            sustained(self.row)

    def test_all_limits_required(self):
        for name, value in self.score.items():
            self.assertFalse(sustained(dict(self.row, score={**self.score, name: value + .01})))
        self.assertFalse(sustained(dict(score=dict(unresolved="window"))))

    def test_schedule_must_match(self):
        events, plan = schedule([80], self.selected)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "pair"
            write_plan(folder, events, plan, 10, 0, plan["program_change_channels"])
            (folder / "extracted").mkdir()
            path = folder / "extracted" / "manifest.json"
            path.write_text(json.dumps(dict(samples=plan["takes"][:-1])))
            with self.assertRaisesRegex(ValueError, "one short"):
                measurements(self.selected, [folder])
            path.write_text(json.dumps(dict(samples=plan["takes"][:2])))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                measurements(self.selected, [folder])
            (folder / "events.txt").write_text("0 2 201 80\n")
            with self.assertRaisesRegex(ValueError, "schedule"):
                measurements(self.selected, [folder])

    def test_longer_retake_replaces_an_unusable_pair(self):
        selected = {(80, "percussion", 9, 65, 112), (81, "percussion", 9, 65, 112)}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)

            def capture(name, programs, window, rejected):
                folder = root / name
                events, plan = schedule(programs, selected, window_ms=window)
                write_plan(folder, events, plan, 10, 0, plan["program_change_channels"])
                (folder / "extracted").mkdir()
                samples = [dict(t, usable=i != rejected, sha256=f"{name}{i}")
                           for i, t in enumerate(plan["takes"])]
                (folder / "extracted/manifest.json").write_text(json.dumps(dict(samples=samples)))
                return folder

            initial = capture("initial", [80, 81], None, 3)
            retake = capture("retake", [81], 2901, None)
            with (patch("pad_gate_bank.verify"),
                  patch("pad_gate_bank.compare", side_effect=lambda *pair: [t["sha256"] for _, _, t in pair])):
                self.assertEqual(measurements(selected, [initial, retake]),
                                 [["initial0", "initial1"], ["retake0", "retake1"]])
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    measurements(selected, [initial])

    def test_pads_in_one_program_can_use_different_windows(self):
        targets = sorted(k for k in self.selected if k[-1] == 112)
        with TemporaryDirectory() as tmp:
            folders = []
            for i, (target, window) in enumerate(zip(targets, (1750, 2950), strict=True)):
                folder = Path(tmp) / str(i)
                events, plan = schedule([80], {target}, window_ms=window)
                write_plan(folder, events, plan, 10, 0, plan["program_change_channels"])
                (folder / "extracted").mkdir()
                samples = [dict(t, usable=True, sha256=f"{i}-{j}") for j, t in enumerate(plan["takes"])]
                (folder / "extracted/manifest.json").write_text(json.dumps(dict(samples=samples)))
                folders.append(folder)
            with (patch("pad_gate_bank.verify"),
                  patch("pad_gate_bank.compare", side_effect=lambda *pair: key(pair[0][2]))):
                self.assertEqual(measurements(self.selected, folders), targets)
                with self.assertRaisesRegex(ValueError, "unexpected pad gate targets"):
                    measurements({targets[0]}, folders)

    def test_gate_pairs_require_matching_pad_and_distinct_recordings(self):
        _, plan = schedule([80], self.selected)
        rows = [dict(t, **self.row, short_sha256=f"s{i}", long_sha256=f"h{i}")
                for i, t in enumerate(plan["takes"][::2])]
        short = [dict(t, **self.score, sha256=t["short_sha256"]) for t in rows]
        held = [dict(t, **self.score, sha256=t["long_sha256"]) for t in rows]
        self.assertEqual(paired_results(rows, short, held[::-1])["outcomes"], {"both": 2})
        short[0]["tail_db"] = 10
        held[1]["unresolved"] = "window"
        self.assertEqual(paired_results(rows, short, held)["outcomes"], {"held_only": 1, "unresolved": 1})
        with self.assertRaisesRegex(ValueError, "incomplete"):
            paired_results(rows, short[:1], held)
        held[0]["sha256"], held[1]["sha256"] = held[1]["sha256"], held[0]["sha256"]
        with self.assertRaisesRegex(ValueError, "changed short"):
            paired_results(rows, short, held)
        held[0]["sha256"] = rows[0]["long_sha256"] = short[0]["sha256"]
        with self.assertRaisesRegex(ValueError, "changed short"):
            paired_results(rows, short, held)

    def test_replay_separates_identical_keys_by_gate(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "capture"
            (folder / "extracted").mkdir(parents=True)
            (root / "coverage.json").write_text(json.dumps(dict(rom_sha256="rom")))
            _, plan = schedule([80], self.selected)
            takes = [dict(t, sha256=digest) for t, digest in zip(plan["takes"][:2], ("first", "second"))]
            manifest_samples = takes + [dict(plan["takes"][2], sha256="rejected")]
            (folder / "extracted/manifest.json").write_text(json.dumps(dict(samples=manifest_samples)))
            rows = [dict(takes[0], **self.row, short_sha256="first", long_sha256="second")]
            scored = [dict(t, sha256=d, **self.score) for t, d in zip(takes, ("first", "second"))]
            scored[1]["tail_db"] = 2
            args = root, [folder], root / "out", rows
            with (patch("pad_gate_bank.session", return_value=("wire", 42, takes)) as session,
                  patch("pad_gate_bank.score", return_value=scored), patch("builtins.print")):
                replay("prepare", *args)
                self.assertEqual(session.call_args.args[1], takes)
                result = replay("score", *args)
                self.assertEqual(result["gates"][150]["totals"]["within_limits"], 1)
                self.assertEqual(result["gates"][800]["totals"]["within_limits"], 0)
                self.assertEqual(result["pairs"]["outcomes"], {"short_only": 1})
                rows[0]["short_sha256"] = "second"
                with self.assertRaisesRegex(ValueError, "changed short"):
                    replay("score", *args)
                rows[0]["short_sha256"] = "first"
                (root / "out/capture/events.txt").write_text("other")
                with self.assertRaisesRegex(ValueError, "changed pad"):
                    replay("score", *args)
