#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare dry Note Off attenuation using matched short and sustained strikes."""

import argparse
import json
from pathlib import Path

from drum_switch_replay import run
from match_preset_audio import comparison_key
from release_audio import compare_gate_controls
from stock_replay import file_hash, read


def session(report, bank, folder, output, *, holdout):
    pairs = {}
    result = run("score", report, bank / "pads.rom", folder, output, holdout=holdout, pairs=pairs)
    manifest = read(folder / "extracted" / "manifest.json")
    samples = {t["sha256"]: t for t in manifest["samples"]}
    keys = []
    for row in result["rows"]:
        t = samples[row["sha256"]]
        keys.append((row["index"], t["kit"], t["layer"], t["pad"], t["channel"], t["note"],
                     t["midi_frame"], t["window_frames"], comparison_key(manifest, t)))
    return keys, result["rows"], pairs


def compare(short, held):
    keys, strikes, clips = short
    long_keys, sustained, references = held
    if not keys or keys != long_keys or clips.keys() & references.keys():
        raise ValueError("expected distinct strikes at the same velocities, times and settings")
    rows = []
    for a, b in zip(strikes, sustained, strict=True):
        hit, reference = clips[a["sha256"]], references[b["sha256"]]
        row = dict(index=a["index"], velocity=a["velocity"], short=a["sha256"], held=b["sha256"])
        rows.append(row)
        if not hit or not reference:
            row["unresolved"] = "missing attack or incomplete window"
            continue
        gate, long_gate = hit["gate"], reference["gate"]
        row.update(gate_frames=gate, held_frames=long_gate)
        if long_gate <= gate:
            raise ValueError("expected a longer sustained control")
        evidence = compare_gate_controls(hit["hardware"], hit["firmware"], reference["hardware"],
                                         reference["firmware"], gate, long_gate)
        row["hardware"], row["firmware"] = evidence.pop("takes")
        row.update(evidence)
        if row["crossing_delta_ms"] is None:
            row["unresolved"] = "missing confirmed crossing"
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("report", "bank", "short", "held", "short_output", "held_output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--development", action="store_true",
                        help="Allow training sessions and trim trials without source receipts")
    args = parser.parse_args()
    report = read(args.report)
    short = session(report, args.bank, args.short, args.short_output, holdout=not args.development)
    held = session(report, args.bank, args.held, args.held_output, holdout=not args.development)
    result = dict(rom_sha256=file_hash(args.bank / "pads.rom"), development=args.development,
                  rows=compare(short, held))
    print(json.dumps(result, indent=2, allow_nan=False))
