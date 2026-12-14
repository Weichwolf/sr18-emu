#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare short and held factory pads before testing a one-shot decay setting."""

import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path

from pad_effect_replay import passes
from pad_note_off import compare, verify
from pad_send_bank import write_bank
from preset_capture import VELOCITIES, acquisition
from program_coverage import build_coverage
from sample_capture import RATE, write_plan
from sound_rom import PROGRAM_HEADER_BYTES, PROGRAM_PAD_BYTES, inspect
from stock_multisample import inventory
from stock_replay import key, read, score, session, summarize


def schedule(programs, selected, velocity=112, held_ms=800, window_ms=None):
    window = held_ms + 850 if window_ms is None else window_ms
    return acquisition(programs, dict(drum=10, percussion=10, bass=1), range(1, 13), [],
                       [velocity], 1, window, 650, 0, ["drum", "percussion"], bypass_effects=True,
                       mapped=selected, pad_gate_ms=(150, held_ms), restore_first=True)


def measurements(selected, folders, velocity=112, held_ms=800):
    groups = {}
    required = {k for k in selected if k[-1] == velocity}
    for folder in folders:
        path = folder / "extracted" / "manifest.json"
        samples = read(path)["samples"]
        captured = read(folder / "capture-plan.json")
        targets = {key(take) for take in captured["takes"]}
        if not targets or not targets <= required:
            raise ValueError("unexpected pad gate targets")
        programs = sorted({target[0] for target in targets})
        window_frames, = {take["window_frames"] for take in captured["takes"]}
        window_ms = (1000 * window_frames + RATE - 1) // RATE
        events, plan = schedule(programs, targets, velocity, held_ms, window_ms)
        actual = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
        if actual != events or captured != json.loads(json.dumps(plan)):
            raise ValueError("unexpected pad gate schedule")
        pairs = defaultdict(list)
        for row in samples:
            target = key(row)
            if target not in targets:
                raise ValueError("unexpected pad gate take")
            pairs[target].append((row["note_off_frame"] - row["midi_frame"], path, row))
        for target, pair in pairs.items():
            if [gate for gate, _, _ in pair] != [g * RATE // 1000 for g in (150, held_ms)]:
                raise ValueError("expected one short and one held note")
            if all(row.get("usable") is True for _, _, row in pair):
                if target in groups:
                    raise ValueError("duplicate usable hardware pad")
                groups[target] = pair
    if groups.keys() != required:
        raise ValueError("incomplete pad gate survey")
    verify(groups.values())
    return [compare(*pair) for pair in groups.values()]


def sustained(row):
    """Require audible agreement before and after the early Note Off."""
    score = row["score"]
    if "unresolved" in score or not (score["note_db"] <= .5 and score["band_db"] <= 1.5
                                     and score["tail_db"] <= 1):
        return False
    levels = row["levels_dbfs"]
    for part in ("pre", "post"):
        values = list(zip(levels["short_" + part], levels["long_" + part], strict=True))
        if len(values) != 2 or not all(math.isfinite(a) and math.isfinite(b) for a, b in values):
            raise ValueError("invalid stereo gate levels")
        if not any(min(a, b) > -80 for a, b in values):
            return False
        if any(max(a, b) > -80 and abs(a - b) > 1 for a, b in values):
            return False
    return True


def trial(baseline, output, rows):
    original = bytearray((baseline / "pads.rom").read_bytes())
    decoded = inspect(bytes(original))
    coverage = read(baseline / "coverage.json")
    if decoded["sha256"] != coverage["rom_sha256"]:
        raise ValueError("incorrect coverage")
    plan = read(baseline / "rom-plan.json")
    programs = decoded["program_tables"]["drum_percussion"]["programs"]
    changes = []
    for row in rows:
        if not sustained(row):
            continue
        program, layer, pad = row["program"], row["layer"], row["pad"]
        slot = pad + (12 if layer == "percussion" else 0)
        kit = programs[program]
        if kit["midi_program_number"] != program:
            raise ValueError("unexpected program order")
        offset = kit["offset"] + PROGRAM_HEADER_BYTES + (slot - 1) * PROGRAM_PAD_BYTES + 12
        if original[offset] != 0:
            continue
        edit, = [p for p in plan["programs"]["drum_percussion"][program]["pads"] if p["slot"] == slot]
        edit["decay"] = original[offset] = 99
        changes.append(dict(program=program, layer=layer, pad=pad, offset=offset))
    image, _, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if image != original or coverage["targets"] != rebuilt["targets"]:
        raise ValueError("unexpected changes outside measured decay bytes")
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(sha256=rebuilt["rom_sha256"], baseline=decoded["sha256"], changes=changes, rows=rows)


def paired_results(rows, short, held):
    """Report which durations passed for each verified hardware pad."""
    by_target = {}
    seen = set()
    for row in rows:
        target = key(row)
        if target in by_target:
            raise ValueError("duplicate hardware pad")
        by_target[target] = row
    by_gate = []
    for strikes, field in ((short, "short_sha256"), (held, "long_sha256")):
        indexed = {}
        for strike in strikes:
            target = key(strike)
            digest = strike["sha256"]
            if (target not in by_target or target in indexed or digest in seen
                    or digest != by_target[target][field]):
                raise ValueError("changed short or held recordings")
            indexed[target] = strike
            seen.add(digest)
        if indexed.keys() != by_target.keys():
            raise ValueError("incomplete gate replay")
        by_gate.append(indexed)
    outcomes = Counter()
    pairs = []
    for target, row in by_target.items():
        a, b = (indexed[target] for indexed in by_gate)
        if "unresolved" in a or "unresolved" in b:
            outcome = "unresolved"
        else:
            match passes(a), passes(b):
                case True, True:
                    outcome = "both"
                case True, False:
                    outcome = "short_only"
                case False, True:
                    outcome = "held_only"
                case False, False:
                    outcome = "neither"
        outcomes[outcome] += 1
        pairs.append(dict(program=row["program"], layer=row["layer"], pad=row["pad"],
                          note=row["note"], velocity=row["velocity"], sustained=sustained(row),
                          outcome=outcome, short_tail_db=a.get("tail_db"), held_tail_db=b.get("tail_db")))
    return dict(outcomes=outcomes, rows=pairs)


def replay(action, bank, folders, output, rows, held_ms=800):
    """Score short and held notes separately since they share factory keys."""
    digest = read(bank / "coverage.json")["rom_sha256"]
    receipts = {row[field] for row in rows for field in ("short_sha256", "long_sha256")}
    if len(receipts) != 2 * len(rows):
        raise ValueError("changed short or held recordings")
    groups = {gate: [] for gate in (150, held_ms)}
    for folder in folders:
        path = folder / "extracted" / "manifest.json"
        selected = [row for row in read(path)["samples"] if row["sha256"] in receipts]
        if not selected:
            continue
        wire, stop, takes = session(path, selected, profile="preset-bypass")
        directory = output / folder.name
        case = dict(rom=str((bank / "pads.rom").resolve()), sha256=digest, stop_cycle=stop)
        if action == "prepare":
            directory.mkdir(parents=True, exist_ok=False)
            (directory / "events.txt").write_text(wire)
            (directory / "cases.json").write_text(json.dumps(case))
            print(directory, stop)
            continue
        if read(directory / "cases.json") != case or (directory / "events.txt").read_text() != wire:
            raise ValueError("changed pad gate replay")
        for take, result in zip(takes, score(path, takes, directory, stop), strict=True):
            gate = take["note_off_frame"] - take["midi_frame"]
            groups[gate * 1000 // RATE].append(result)
    if action == "prepare":
        return
    paired = paired_results(rows, groups[150], groups[held_ms])
    results = {}
    for gate, strikes in groups.items():
        totals = summarize(strikes)["totals"]
        del totals["missing"]
        results[gate] = dict(totals=totals, rows=strikes)
    return dict(sha256=digest, gates=results, pairs=paired)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "build", "prepare", "score"))
    parser.add_argument("bank", type=Path)
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--indices", nargs="+", type=int, required=True)
    parser.add_argument("--programs", nargs="+", type=int, default=range(100))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--velocity", type=int, choices=VELOCITIES, default=112)
    parser.add_argument("--held-ms", type=int, choices=(800, 900), default=800)
    parser.add_argument("--window-ms", type=int, help="Capture duration per strike for the plan action")
    args = parser.parse_args()
    selected = set().union(*(inventory(args.bank, i)[0] for i in args.indices))
    selected = {k for k in selected if k[0] in args.programs}
    if not selected:
        parser.error("no factory pads selected")
    if args.action == "plan":
        if len(args.folders) != 1:
            parser.error("expected one new capture folder")
        events, plan = schedule(sorted({k[0] for k in selected}), selected, args.velocity, args.held_ms,
                                args.window_ms)
        write_plan(args.folders[0], events, plan, 10, 0, plan["program_change_channels"])
    else:
        if not args.output:
            parser.error("provide the bank or replay output directory")
        rows = measurements(selected, args.folders, args.velocity, args.held_ms)
        if args.action == "build":
            report = trial(args.bank, args.output, rows)
        else:
            report = replay(args.action, args.bank, args.folders, args.output, rows, args.held_ms)
        if report is not None:
            print(json.dumps(report, allow_nan=False, indent=2))
