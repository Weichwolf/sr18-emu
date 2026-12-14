#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay three bass keys per program with bypassed effects and no envelope edits."""

import argparse
import json
from math import ceil
from pathlib import Path

from bass_codes import factory, gate
from capture_audio import RATE, file_hash
from sample_capture import DRY_EFFECT_PROPERTIES, preset_schedule, property_message
from stock_replay import read, schedule, score, summarize

# Preserve the frame spacing of the original firmware control sweep.
STRIDE = 61739
WINDOW = 57330


def prepare(report, routes):
    events = []
    cases = []
    frame = RATE

    def emit(at, message):
        events.append(" ".join(map(str, (at, len(message), *message))))

    for program in sorted(map(int, report["programs"])):
        row = report["programs"][str(program)]
        for ms, message in preset_schedule(10, program, (1,)):
            emit(frame + ms * RATE // 1000, message)
        emit(frame + 19845, property_message(DRY_EFFECT_PROPERTIES))
        frame += 30870
        for note in (43, 52, 60):
            identity = dict(program=program, layer="bass", pad=None, note=note, velocity=80)
            path, sample = factory(routes, identity)
            if note == 52 and sample["sha256"] != row["factory_sha256"]:
                raise ValueError("changed bass reference")
            if sample["window_frames"] < WINDOW or gate(sample) not in (28665, 30870):
                raise ValueError("unexpected bass gate or window")
            emit(frame, [144, note, 80])
            emit(frame + gate(sample), [128, note, 0])
            cases.append((path, sample, frame))
            frame += STRIDE
    wire, starts, stop = schedule(("\n".join(events) + "\n").encode(), ceil(frame / RATE))
    takes = [(path, dict(t, cycle=starts[at, 1, t["note"], 80], window_frames=WINDOW))
             for path, t, at in cases]
    return wire, stop, takes


def run(action, report, routes, rom, folder):
    if file_hash(rom) != report["rom_sha256"] or not report["programs"]:
        raise ValueError("missing programs or mismatched ROM")
    wire, stop, takes = prepare(report, routes)
    case = dict(rom=str(rom.resolve()), sha256=report["rom_sha256"], stop_cycle=stop)
    if action == "prepare":
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "events.txt").write_text(wire)
        (folder / "cases.json").write_text(json.dumps(case))
        return case
    if (folder / "events.txt").read_text() != wire or read(folder / "cases.json") != case:
        raise ValueError("different bass replay schedule or ROM")
    rows = [score(path, [take], folder, stop)[0] for path, take in takes]
    return dict(rows=rows, totals=summarize(rows)["totals"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "score"))
    for name in ("report", "routes", "rom", "folder"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = run(args.action, read(args.report), read(args.routes), args.rom, args.folder)
    print(json.dumps(result, indent=2, allow_nan=False))
