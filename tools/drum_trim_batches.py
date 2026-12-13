#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build and schedule dry before/after checks of candidate attack crossings."""

import argparse
import json
from pathlib import Path

from drum_trim_bank import pack
from drum_trim_survey import survey
from sample_capture import acquisition, write_plan
from stock_replay import read


def batches(rows, limit):
    """Keep all aliases in one session and test each at a matching velocity."""
    groups, current = [], []
    seen = set()
    for row in rows:
        velocities = row["velocities"]
        if not velocities or not 1 <= len(row["indices"]) <= limit:
            raise ValueError("expected a probe velocity and room for every alias")
        velocity = 80 if 80 in velocities else max(velocities)
        if len(current) + len(row["indices"]) > limit:
            groups.append(current)
            current = []
        for index in row["indices"]:
            if (index, velocity) in seen:
                raise ValueError("ambiguous probe assignment")
            seen.add((index, velocity))
            current.append(dict(index=index, sample=row["name"], velocity=velocity))
    if current:
        groups.append(current)
    return groups


def schedule(group, gate_ms):
    indices = [probe["index"] for probe in group]
    events, meta = acquisition(indices, "drum", 1, 10, 36, 0, [80], 1300, gate_ms, profile="dry")
    by_frame = {}
    for take, probe in zip(meta["takes"], group, strict=True):
        velocity = probe["velocity"]
        if type(velocity) is not int or not 1 <= velocity <= 127:
            raise ValueError("invalid probe velocity")
        take["velocity"] = velocity
        by_frame[take["midi_frame"]] = velocity
    for i, event in enumerate(events):
        if event[0] in by_frame:
            if event[1:] != (3, 153, 36, 80):
                raise ValueError("unexpected dry note")
            events[i] = (*event[:-1], by_frame.pop(event[0]))
    if by_frame:
        raise ValueError("missing dry note")
    return events, meta


def verify_schedule(group, plan, wire):
    if not group or not plan["takes"]:
        raise ValueError("empty probe session")
    take = plan["takes"][0]
    frames = take["note_off_frame"] - take["midi_frame"]
    gate = round(frames * 1000 / plan["sample_rate_hz"])
    events, expected = schedule(group, gate)
    if plan != json.loads(json.dumps(expected)) or wire != "".join(" ".join(map(str, event)) + "\n" for event in events):
        raise ValueError("changed probe schedule")


def build(baseline, output, limit):
    review = survey(baseline)
    rows = review["rows"]
    groups = batches(rows, limit)
    cuts = {r["name"]: r["frames"] for r in rows}
    if not cuts or len(cuts) != len(rows):
        raise ValueError("expected distinct trim candidates")
    old, new, offsets = pack(baseline, output, read(baseline / "rom-plan.json"), set(cuts))
    if old != review["rom_sha256"] or offsets != cuts:
        raise ValueError("trim plan differs from the surveyed sources")
    for i, group in enumerate(groups):
        report = dict(baseline=old, rom_sha256=new, probes=group)
        (output / f"batch-{i:02}.json").write_text(json.dumps(report, indent=2) + "\n")
    return dict(baseline=old, rom_sha256=new, trimmed_frames=offsets,
                targets=review["targets"], batches=len(groups), strikes=sum(map(len, groups)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    bank = actions.add_parser("build")
    bank.add_argument("baseline", type=Path)
    bank.add_argument("output", type=Path)
    bank.add_argument("--limit", type=int, default=14)
    plan = actions.add_parser("plan")
    plan.add_argument("report", type=Path)
    plan.add_argument("output", type=Path)
    plan.add_argument("--gate-ms", type=int, required=True)
    args = parser.parse_args()
    if args.action == "build":
        print(json.dumps(build(args.baseline, args.output, args.limit), indent=2))
    else:
        events, meta = schedule(read(args.report)["probes"], args.gate_ms)
        write_plan(args.output, events, meta, 10, 0)
