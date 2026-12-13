#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay complete indexed dry schedules and compare the selected drum attacks."""

import argparse
from collections import Counter
import json
from pathlib import Path

from capture_audio import file_hash
from drum_switch_bank import INDICES
from drum_switches import strikes
from stock_replay import read, schedule, score


def derived_bank(report, gate, tail):
    """Keep every gate and PCM source out of tests of the derived bank."""
    if report["rom_sha256"] != gate["baseline"] or gate["sha256"] != tail["baseline"]:
        raise ValueError("unrelated drum bank reports")
    sources = dict(report["sources"])
    sources["pad_gates"] = [r[k] for r in gate["rows"] for k in ("short_sha256", "long_sha256")]
    sources["pad_tail"] = tail["probe"]["sha256"]
    return dict(report, sources=sources, rom_sha256=tail["sha256"])


def run(action, report, rom, folder, output, *, holdout=False):
    if report["rom_sha256"] != file_hash(rom):
        raise ValueError("incorrect drum switch bank")
    sources = {digest for group in report["sources"].values() for digest in group}
    if holdout:
        sources.update(t["sha256"] for group in report["switches"] for t in group["rows"])
    checked = {digest: (i, v) for i, v, digest, _ in strikes([folder], INDICES)}
    if not checked or sources.intersection(checked):
        raise ValueError("missing or reused dry test strikes")
    seconds = read(folder / "capture-plan.json")["seconds"]
    wire, starts, stop = schedule((folder / "events.txt").read_bytes(), seconds)
    case = dict(rom=str(rom.resolve()), sha256=report["rom_sha256"], stop_cycle=stop)
    if action == "prepare":
        output.mkdir(parents=True, exist_ok=False)
        (output / "events.txt").write_text(wire)
        (output / "cases.json").write_text(json.dumps(case))
        return case
    if wire != (output / "events.txt").read_text() or case != read(output / "cases.json"):
        raise ValueError("changed replay schedule")
    path = folder / "extracted" / "manifest.json"
    takes = []
    for t in read(path)["samples"]:
        if t["sha256"] in checked:
            identity = t["midi_frame"], t["channel"], t["note"], t["velocity"]
            takes.append(dict(t, program=t["kit"], cycle=starts[identity]))
    rows = score(path, takes, output, stop)
    passed = Counter()
    for row in rows:
        index, velocity = checked.pop(row["sha256"])
        row.update(index=index)
        if velocity != row["velocity"]:
            raise ValueError("different velocity")
        passed[index] += int("unresolved" not in row and row["note_db"] <= .5
                             and row["tail_db"] <= 1 and row["band_db"] <= 1.5)
    if checked:
        raise ValueError("missing test strike")
    return dict(measured=len(rows), within_limits=passed, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "score"))
    for name in ("report", "rom", "folder", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--holdout", action="store_true")
    parser.add_argument("--derived", nargs=2, type=Path, metavar=("GATE_REPORT", "TAIL_REPORT"))
    args = parser.parse_args()
    args.report = read(args.report)
    if args.derived:
        args.report = derived_bank(args.report, *map(read, args.derived))
    del args.derived
    print(json.dumps(run(**vars(args)), indent=2, allow_nan=False))
