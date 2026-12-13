#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Join identical isolated bass velocity anchors without touching other voices."""

import argparse
from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path

from pad_send_bank import write_bank
from preset_coverage import VELOCITIES
from program_coverage import build_coverage
from sound_rom import LAYER, inspect
from stock_replay import read


def groups(layers):
    by_keys = defaultdict(list)
    for index, layer in enumerate(layers):
        by_keys[tuple(layer["keys"])].append(index)
    for (low, high), indices in by_keys.items():
        anchors = [layers[i] for i in indices]
        if sorted(t["velocity"] for t in anchors) != [[v, v] for v in VELOCITIES]:
            continue
        if any(dict(t, velocity=None) != dict(anchors[0], velocity=None) for t in anchors):
            continue
        if any(i not in indices and t["keys"][0] <= high and t["keys"][1] >= low
               for i, t in enumerate(layers)):
            continue
        yield indices


def expand(layers, raw):
    """Verify each proposed merge a second time against packed layer bytes."""
    records = list(LAYER.iter_unpack(raw))
    if len(records) != len(layers):
        raise ValueError("inconsistent layer count")
    result = deepcopy(layers)
    for indices in groups(layers):
        slots = [records[i] for i in indices]
        first = slots[0]
        if any(slot[3:5] != tuple(layers[i]["velocity"]) or slot[5:7] != tuple(layers[i]["keys"])
               or slot[:3] + slot[5:] != first[:3] + first[5:] for i, slot in zip(indices, slots, strict=True)):
            raise ValueError("different packed anchor controls")
        result[indices[0]]["velocity"] = [1, 127]
        records[indices[0]] = (*first[:3], 1, 127, *first[5:])
        for index in indices[1:]:
            result[index] = records[index] = None
    packed = b"".join(LAYER.pack(*r) for r in records if r is not None)
    return [r for r in result if r is not None], packed.ljust(len(raw), b"\0")


def build(baseline, output):
    plan = read(baseline / "rom-plan.json")
    original = (baseline / "pads.rom").read_bytes()
    inventory = inspect(original)
    coverage = read(baseline / "coverage.json")
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline coverage does not match ROM")
    expected = bytearray(original)
    edits = {}
    first = inventory["first_bass_multisample_index"]
    for index, voice in enumerate(plan["multisamples"][first:], first):
        layers = voice["layers"]
        start = inventory["multisamples"][index]["offset"]
        end = start + len(layers) * LAYER.size
        updated, packed = expand(layers, original[start:end])
        if updated != layers:
            edits[index] = [layers[g[0]]["keys"] for g in groups(layers)]
            expected[start:end] = packed
            voice["layers"] = updated
    if not edits:
        raise ValueError("no isolated bass anchors")
    image, _, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if image != expected or rebuilt["targets"] != coverage["targets"]:
        raise ValueError("unexpected changes outside equivalent bass layers")
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(rom_sha256=rebuilt["rom_sha256"], expanded=edits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    print(json.dumps(build(**vars(parser.parse_args()))))
