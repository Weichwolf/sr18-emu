#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay complete indexed dry schedules and compare the selected drum attacks."""

import argparse
from collections import Counter
import json
from pathlib import Path

from capture_audio import file_hash
from drum_switches import strikes
from stock_replay import read, schedule, score


def derived_bank(report, gate, tail, *additional):
    """Keep every gate and PCM source out of tests of the derived bank."""
    sources = dict(report["sources"])
    sources["pad_gates"] = []
    sources["pad_tail"] = []
    digest = report["rom_sha256"]
    for step in (gate, tail, *additional):
        if step["baseline"] != digest:
            raise ValueError("unrelated drum bank reports")
        if "probe" in step:
            sources["pad_tail"].extend(step["probe"]["sha256"])
            for alias in step.get("aliases", []):
                sources["pad_tail"].extend(alias["sha256"])
        else:
            sources["pad_gates"].extend(r[k] for r in step["rows"] for k in ("short_sha256", "long_sha256"))
        digest = step["sha256"]
    return dict(report, sources=sources, rom_sha256=digest)


def run(action, report, rom, folder, output, *, holdout=False, pairs=None):
    rom_digest = file_hash(rom)
    pilot = "trimmed_frames" in report and "velocity" in report
    if pilot and holdout:
        raise ValueError("trim surveys lack independent source receipts")
    if rom_digest != report["rom_sha256"] and not (pilot and rom_digest == report["baseline"]):
        raise ValueError("incorrect drum switch bank")
    sources = {digest for group in report["sources"].values() for digest in group}
    if holdout:
        sources.update(t["sha256"] for group in report["switches"] for t in group["rows"])
    indices = {group["index"] for group in report["switches"]}
    checked = {digest: (i, v) for i, v, digest, _ in strikes([folder], indices)}
    if pilot and sorted(checked.values()) != sorted((i, report["velocity"]) for i in indices):
        raise ValueError("expected one strike for each selected trim index")
    if not checked or sources.intersection(checked):
        raise ValueError("missing or reused dry test strikes")
    seconds = read(folder / "capture-plan.json")["seconds"]
    wire, starts, stop = schedule((folder / "events.txt").read_bytes(), seconds)
    case = dict(rom=str(rom.resolve()), sha256=rom_digest, stop_cycle=stop)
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
    rows = score(path, takes, output, stop, pairs=pairs)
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
    parser.add_argument("--derived", nargs="+", type=Path, metavar="REPORT",
                        help="Gate and tail reports in build order")
    args = parser.parse_args()
    args.report = read(args.report)
    if args.derived:
        if len(args.derived) < 2:
            parser.error("expected at least two bank reports")
        args.report = derived_bank(args.report, *map(read, args.derived))
    del args.derived
    print(json.dumps(run(**vars(args)), indent=2, allow_nan=False))
