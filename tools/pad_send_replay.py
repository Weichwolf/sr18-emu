#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay measured send values on the original sounds and compare physical strikes."""

import argparse
import json
from pathlib import Path
import wave

from capture_audio import PRE_ROLL, capture_receipt
from pad_index_probe import verified_capture
from pad_send_bank import assignments
from sample_capture import RATE, pad_selection, property_message, write_plan
from stock_replay import grouped, key, read, screen_gates, session, summarize


def prepare(plan, events, sends, extend=None):
    """Allow three seconds for the edits and extend one incomplete drum tail."""
    program, = plan["programs"]
    if plan["profile"] != "stock" or plan["program_change_channels"] != [10, 1]:
        raise ValueError("expected a single stock kit with drum and bass channels")
    first = plan["takes"][0]["midi_frame"]
    cut = plan["seconds"] * RATE
    extra = 0
    if extend is not None:
        row, = [t for t in plan["takes"] if t["layer"] == "drum" and t["pad"] == extend]
        cut = row["midi_frame"] + row["window_frames"]
        extra = round(2.4 * RATE)
        row["window_frames"] += extra

    def shift(frame):
        return frame + (3 * RATE if frame >= first else 0) + (extra if frame >= cut else 0)

    result = [(shift(e[0]), *e[1:]) for e in events]
    for row in plan["takes"]:
        for field in ("midi_frame", "note_off_frame"):
            row[field] = shift(row[field])
    values = []
    for slot in range(24):
        layer = "drum" if slot < 12 else "percussion"
        value = sends[program, slot + 1]
        values.append(value)
        for j, fields in enumerate((pad_selection(layer, slot % 12 + 1), {49: value})):
            packet = property_message(fields)
            result.append((first + round((slot * .12 + j * .06) * RATE), len(packet), *packet))
    result.sort()
    if any(a[0] + round(a[1] * RATE / 3125) >= b[0] for a, b in zip(result, result[1:])):
        raise ValueError("overlapping send replay messages")
    plan.update(seconds=plan["seconds"] + (6 if extra else 3),
                profile="effect-parameter-test", send_values=values)
    return result, plan


def messages(folder):
    return [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]


def compare(original, takes, folder, events, plan):
    path = folder / "extracted/manifest.json"
    replay = verified_capture(path, "effect-parameter-test")
    prior = read(original)
    if (messages(folder) != events or read(folder / "capture-plan.json") != plan
            or capture_receipt(folder) != (replay["source_frame_count"], replay["jack_period_frames"])
            or read(folder / "preamp.json") != replay["preamp"]
            or any(prior[k] != replay[k] for k in ("preamp", "jack_period_frames"))):
        raise ValueError("changed replay schedule or recording settings")
    selected = {key(t): t for t in takes}
    seen = {t["sha256"] for t in prior["samples"]}
    rows = []
    for t, target in zip(replay["samples"], plan["takes"], strict=True):
        if t["sha256"] in seen or any(t[k] != v for k, v in target.items()):
            raise ValueError("reused or mismatched strike")
        seen.add(t["sha256"])
        ref = selected.pop(key(t), None)
        if ref is None:
            continue
        count = PRE_ROLL + ref["window_frames"]
        with wave.open(str(original.parent / ref["file"]), "rb") as a, wave.open(str(path.parent / t["file"]), "rb") as b:
            score = screen_gates(a.readframes(count), b.readframes(count), ref["note_off_frame"] - ref["midi_frame"])
        rows.append(t | score | dict(original_sha256=ref["sha256"]))
    if selected or len(rows) != len(takes):
        raise ValueError("missing stock strike")
    totals = summarize(rows)["totals"]
    del totals["missing"]
    return dict(rows=rows, totals=totals, excluded=len(plan["takes"]) - len(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "compare"))
    for name in ("stock", "original", "survey", "folder"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--extend-drum", type=int)
    args = parser.parse_args()
    folder = args.original.parents[1]
    sessions = grouped(read(args.stock)["recordings"])
    matches, = [p for p in sessions if p.resolve() == args.original.resolve()]
    _, _, takes = session(matches, sessions[matches])
    events, plan = prepare(read(folder / "capture-plan.json"), messages(folder),
                           assignments(read(args.survey)), args.extend_drum)
    if args.action == "plan":
        write_plan(args.folder, events, plan, 10, 0, plan["program_change_channels"])
    else:
        print(json.dumps(compare(args.original, takes, args.folder, events, plan), allow_nan=False, indent=2))
