#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the same broadband drum through the factory effects of different SR-18 kits."""

import argparse
import json
import math
from pathlib import Path

from capture_audio import capture_receipt
from match_preset_audio import ReferenceAudio, load_attack
from pad_effects import plan
from pad_index_probe import verified_capture
from pad_eq import BANDS, estimate, power
from sample_capture import DRY_PAD_PROPERTIES, RATE, property_message, sound_message, write_plan

MODES = {"eq": {1: 0, 20: 0}, "chain": {1: 0}, "dry": {1: 0, 20: 0, 26: 0}}
MODES.update({f"flat{band}": {1: 0, 20: 0, band: 0} for band in BANDS})
PAD = DRY_PAD_PROPERTIES | {50: 1}


def acquisition(programs, mode):
    """Change a volatile pad after each kit reload. Keep the original program gain."""
    if mode not in MODES or not programs or list(programs) != sorted(set(programs)):
        raise ValueError("expected an effect mode and increasing program numbers")
    events, meta = plan([(p, "drum", 1) for p in programs], ["reverb"], 112, 250, 1100)
    edits = MODES[mode]
    result = []
    for event in events:
        if event[2:] != tuple(property_message({1: 0})):
            result.append(event)
            continue
        for ms, message in ((-240, sound_message("drum", 1, 191)), (-120, property_message(PAD)),
                            (0, property_message(edits))):
            result.append((event[0] + round(ms * RATE / 1000), len(message), *message))
    for row in meta["takes"]:
        row.update(edits=edits, sound=191)
    meta.update(profile="effect-parameter-test", effect_properties=edits, pad_properties=PAD)
    return result, meta


def load(path, mode):
    manifest = verified_capture(path, "effect-parameter-test")
    folder = path.parents[1]
    if (capture_receipt(folder) != (manifest["source_frame_count"], manifest["jack_period_frames"])
            or json.loads((folder / "preamp.json").read_text()) != manifest["preamp"]):
        raise ValueError("changed recording settings")
    programs = [t["program"] for t in manifest["samples"]]
    events, meta = acquisition(programs, mode)
    recorded = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
    expected = json.loads(json.dumps(meta))
    if recorded != events or json.loads((folder / "capture-plan.json").read_text()) != expected:
        raise ValueError("changed kit probe schedule")
    for take, target in zip(manifest["samples"], expected["takes"], strict=True):
        if any(take[k] != v for k, v in target.items()):
            raise ValueError("changed kit probe strike")
    return manifest


def match(reference, signal):
    shift, early, late, gain = reference.compare(signal, exhaustive=True)
    return dict(shift=float(shift[0]), early=float(early[0]), gain_db=float(gain[0]),
                late=None if math.isnan(late[0]) else float(late[0]))


def cluster(clips):
    """Find candidate EQ families from shape, ignoring kit master gain."""
    refs = {p: ReferenceAudio([clips[p]]) for p in (42, 45, 63) if p in clips}
    assignments = {}
    for p in sorted(clips):
        if p in refs:
            assignments[p] = p
            continue
        scores = {i: match(ref, clips[p]) for i, ref in refs.items()}
        candidates = [(min(r["early"], r["late"]), i) for i, r in scores.items() if r["late"] is not None]
        best, label = max(candidates, default=(-1, None))
        if best < .998:
            label = p
            refs[p] = ReferenceAudio([clips[p]])
        assignments[p] = label
    return assignments


def compare(eq, chain, dry):
    clips = {}
    seen = set()
    for mode, path in (("eq", eq), ("chain", chain), ("dry", dry)):
        manifest = load(path, mode)
        rows = manifest["samples"]
        targets = [t["program"] for t in rows]
        settings = targets, manifest["preamp"], manifest["jack_period_frames"]
        if mode == "eq":
            baseline = settings
        elif settings != baseline:
            raise ValueError("different programs or recording settings")
        clips[mode] = {}
        for t in rows:
            if t["sha256"] in seen:
                raise ValueError("reused hardware strike")
            seen.add(t["sha256"])
            clips[mode][t["program"]] = load_attack(path, t)[0]
    # Keep correlations and gain separate. The kit master level survives a pad edit.
    refs = {p: ReferenceAudio([clips["eq"][p]]) for p in targets}
    control = ReferenceAudio([clips["dry"][targets[0]]])
    labels = cluster(clips["eq"])
    return [dict(program=p, eq_reference=labels[p], dry=match(control, clips["dry"][p]),
                 eq=match(ReferenceAudio([clips["dry"][p]]), clips["eq"][p]),
                 compressor=match(refs[p], clips["chain"][p]),
                 references={i: match(refs[i], clips["eq"][p]) for i in (42, 45, 63) if i in refs})
            for p in targets]


def isolate(active, neutral, band):
    """Compare matched transfers before and after clearing a single EQ gain."""
    if band not in BANDS:
        raise ValueError("unknown EQ band")
    original = load(active, "eq")
    edited = load(neutral, f"flat{band}")
    for field in ("preamp", "jack_period_frames"):
        if original[field] != edited[field]:
            raise ValueError("different capture settings")
    result = []
    seen = set()
    for a, b in zip(original["samples"], edited["samples"], strict=True):
        if a["program"] != b["program"]:
            raise ValueError("inconsistent kit order")
        for take in (a, b):
            if take["sha256"] in seen:
                raise ValueError("reused hardware strike")
            seen.add(take["sha256"])
        result.append(dict(program=a["program"], band=band,
                           **estimate(power(active, a, frames=RATE), power(neutral, b, frames=RATE), band)))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("plan")
    capture.add_argument("output", type=Path)
    capture.add_argument("mode", choices=MODES)
    capture.add_argument("--program", type=int, action="append")
    check = commands.add_parser("compare")
    for name in ("eq", "chain", "dry"):
        check.add_argument(name, type=Path)
    probe = commands.add_parser("isolate")
    probe.add_argument("active", type=Path)
    probe.add_argument("neutral", type=Path)
    probe.add_argument("band", type=int, choices=BANDS)
    args = parser.parse_args()
    if args.command == "plan":
        events, meta = acquisition(args.program or range(100), args.mode)
        write_plan(args.output, events, meta, 10, 0, meta["program_change_channels"])
    elif args.command == "isolate":
        print(json.dumps(isolate(args.active, args.neutral, args.band), indent=2, allow_nan=False))
    else:
        print(json.dumps(compare(args.eq, args.chain, args.dry), indent=2, allow_nan=False))
