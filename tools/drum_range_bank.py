#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Expand drum velocity coverage only at transitions established by dry sweeps."""

import argparse
import json
from pathlib import Path

from drum_switches import measure
from drum_velocity import assign_ranges
from pad_send_bank import write_bank
from program_coverage import VELOCITIES, build_coverage
from sound_rom import LAYER, inspect
from stock_replay import read


def selectors(voice, ranges):
    """Retain all three slots so overlapping empty records keep their offsets."""
    starts = [1]
    layers = voice["layers"]
    if not ranges or ranges[0] != (1, layers[0]["sample"]):
        raise ValueError("unexpected first sample")
    if any(not VELOCITIES[0] < v <= VELOCITIES[-1] for v, _ in ranges[1:]):
        raise ValueError("additional layer required outside anchors")
    for j, anchor in enumerate(VELOCITIES[1:], 1):
        switches = [(v, name) for v, name in ranges if VELOCITIES[j - 1] < v <= anchor]
        if len(switches) > 1:
            raise ValueError("additional layer required between anchors")
        start, sample = switches[0] if switches else (anchor, layers[j - 1]["sample"])
        if sample != layers[j]["sample"]:
            raise ValueError("unexpected sample at anchor")
        starts.append(start)
    return list(zip(starts, (t["sample"] for t in layers), strict=True))


def verify(before, after, assignments):
    """Require byte-identical ROM outside the selected velocity fields."""
    inventory = inspect(before)
    edited = bytearray(before)
    for i, slots in assignments.items():
        start = inventory["multisamples"][i]["offset"]
        ends = [v - 1 for v, _ in slots[1:]] + [127]
        for (low, _), high, anchor in zip(slots, ends, VELOCITIES, strict=True):
            record = LAYER.unpack_from(before, start)
            if record[3:5] != (anchor, anchor) or not low <= anchor <= high:
                raise ValueError("invalid anchor selector")
            LAYER.pack_into(edited, start, *record[:3], low, high, *record[5:])
            start += LAYER.size
    if edited != after:
        raise ValueError("unexpected changes to packed velocity selectors or other ROM data")


def build(baseline, output, folders, indices):
    plan = read(baseline / "rom-plan.json")
    raw = (baseline / "pads.rom").read_bytes()
    old = read(baseline / "coverage.json")
    if not indices or inspect(raw)["sha256"] != old["rom_sha256"]:
        raise ValueError("expected drum indices and matching baseline")
    reports = measure(plan, indices, folders)
    if any("unresolved" in row for row in reports):
        raise ValueError("unresolved drum velocity sweep")
    assignments = {r["index"]: selectors(plan["multisamples"][r["index"]], r["ranges"])
                   for r in reports}
    plan = assign_ranges(plan, assignments)
    image, inventory, updated = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    verify(raw, image, assignments)
    if updated["targets"] != old["targets"]:
        raise ValueError("changed stock anchor assignments")
    write_bank(plan, baseline, output, image, updated)
    return dict(baseline=old["rom_sha256"], rom_sha256=inventory["sha256"],
                switches=reports, sources={})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--indices", type=int, nargs="+", required=True)
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
