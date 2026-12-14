#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay a shared one-shot on every factory pad using it at the probe velocity."""

import argparse
import json
from pathlib import Path

from drum_switch_replay import derived_bank
from pad_effect_replay import passes, render_scores
from pad_effects import plan, verified_run
from program_coverage import build_coverage
from sample_capture import write_plan
from stock_replay import file_hash, key, read


def selection(inventory, coverage, name, velocity):
    index, = [i for i, sample in enumerate(inventory["samples"]) if sample["name"] == name]
    rows = [row for row in coverage["targets"] if row["velocity"] == velocity
            and index in row.get("sample_indices", [])]
    if not rows or any(row["layer"] == "bass" for row in rows):
        raise ValueError("expected a drum or percussion record")
    return [key(row) for row in rows]


def verify_strikes(expected, takes, report):
    if [key(t) for t in takes] != expected:
        raise ValueError("missing or unexpected factory pad")
    sources = {digest for values in report["sources"].values() for digest in values}
    sources.update(t["sha256"] for group in report["switches"] for t in group["rows"])
    hashes = {t["sha256"] for t in takes}
    if len(hashes) != len(takes) or sources.intersection(hashes):
        raise ValueError("reused factory strike")


def run(action, bank, folder, output, reports, gate_ms=250, window_ms=1800):
    chain = [read(path) for path in reports]
    if len(chain) < 3 or not any("probe" in step for step in chain[1:]):
        raise ValueError("expected a switch report and derived steps including a tail")
    report = derived_bank(*chain)
    tail = next(step for step in reversed(chain) if "probe" in step)
    velocity = tail["probe"]["velocity"]
    rom = bank / "pads.rom"
    digest = file_hash(rom)
    if digest != report["rom_sha256"]:
        raise ValueError("bank differs from reconstruction")
    _, inventory, coverage = build_coverage(read(bank / "rom-plan.json"), bank, range(100), [velocity], True)
    if coverage["rom_sha256"] != digest:
        raise ValueError("bank differs from plan")
    expected = selection(inventory, coverage, tail["record"], velocity)
    events, meta = plan([target[:3] for target in expected], [], velocity, gate_ms, window_ms)
    if action == "plan":
        write_plan(folder, events, meta, 10, 0, meta["program_change_channels"])
        return
    path = folder / "extracted" / "manifest.json"
    disabled, capture = verified_run(path)
    if disabled or read(folder / "capture-plan.json") != json.loads(json.dumps(meta)):
        raise ValueError("changed factory schedule")
    verify_strikes(expected, capture["samples"], report)
    rows = render_scores(action, path, rom, digest, output, "pad-effects-test")
    if rows is not None:
        return dict(rom_sha256=digest, record=tail["record"], velocity=velocity,
                    within_limits=sum(map(passes, rows)), rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "prepare", "score"))
    for name in ("bank", "folder", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("reports", type=Path, nargs="+", help="Drum switch report and derived steps including a tail")
    parser.add_argument("--gate-ms", type=int, default=250)
    parser.add_argument("--window-ms", type=int, default=1800)
    result = run(**vars(parser.parse_args()))
    if result is not None:
        print(json.dumps(result, indent=2, allow_nan=False))
