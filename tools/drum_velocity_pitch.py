#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fit the firmware's velocity pitch modulation and a single layer switch."""

import argparse
import json
import math
from pathlib import Path

from drum_switches import boundaries
from drum_tuning_bank import read_sweep, shifted
from drum_velocity import assign_ranges
from match_preset_audio import ALIGNMENT, ReferenceAudio
from pad_send_bank import write_bank
from program_coverage import VELOCITIES, build_coverage
from sound_rom import LAYER, inspect
from stock_replay import read


def pitch(velocity, depth):
    return 10 * (velocity * depth // 127)


def fit(anchors, sweep, depths):
    """Require both lower anchors to describe the same sound at every low strike."""
    candidates = sorted({(a, pitch(v, d) - pitch(a, d))
                         for a in VELOCITIES for v in sweep for d in depths})
    model = ReferenceAudio([shifted(anchors[a][1], cents) for a, cents in candidates])
    measured = {}
    for v, (digest, audio) in sorted(sweep.items()):
        offset, early, late, gain = model.compare(audio, fractional=True)
        hits = set()
        for (a, cents), o, e, tail, g in zip(candidates, offset, early, late, gain, strict=True):
            if (abs(o) < ALIGNMENT and min(e, tail) >= .995
                    and abs(g - 20 * math.log10(v / a)) <= .5):
                hits.add((a, cents))
        measured[v] = digest, hits

    results = []
    for depth in depths:
        labels = {}
        for v, (_, hits) in measured.items():
            winners = {a for a in VELOCITIES if (a, pitch(v, depth) - pitch(a, depth)) in hits}
            if winners == set(VELOCITIES[:2]):
                labels[v] = VELOCITIES[0]
            elif winners == {VELOCITIES[-1]}:
                labels[v] = VELOCITIES[-1]
        if len(labels) != len(measured):
            continue
        try:
            ranges = boundaries(labels)
        except ValueError:
            continue
        if len(ranges) == 2 and VELOCITIES[1] < ranges[1][0] <= VELOCITIES[-1]:
            results.append((depth, ranges[1][0]))
    if len(results) != 1:
        raise ValueError(f"expected one pitch depth and switch, found {results}")
    depth, switch = results[0]
    return depth, switch, [dict(velocity=v, sha256=d) for v, (d, _) in measured.items()]


def build(baseline, output, reference, folders, index, max_depth):
    if not 1 <= max_depth <= 100:
        raise ValueError("maximum pitch depth must be 1–100")
    plan = read(baseline / "rom-plan.json")
    if not 0 <= index < len(plan["multisamples"]):
        raise ValueError("invalid drum multisample")
    raw = (baseline / "pads.rom").read_bytes()
    before = inspect(raw)
    old = read(baseline / "coverage.json")
    if before["sha256"] != old["rom_sha256"]:
        raise ValueError("unrelated baseline")
    anchors, sweep = read_sweep(index, reference, folders)
    if set(anchors) & set(sweep):
        raise ValueError("expected distinct reference and survey velocities")
    depth, switch, evidence = fit(anchors, {**anchors, **sweep}, range(max_depth + 1))

    names = [layer["sample"] for layer in plan["multisamples"][index]["layers"]]
    middle = sum(VELOCITIES[:2]) // 2
    specs = list(zip((1, middle, switch), names, strict=True))
    updated = assign_ranges(plan, {index: specs})
    for anchor, layer in zip(VELOCITIES, updated["multisamples"][index]["layers"], strict=True):
        layer.update(velocity_to_tune=depth, tuning_cents=-pitch(anchor, depth))

    image, inventory, report = build_coverage(updated, baseline, range(100), VELOCITIES, True)
    expected = bytearray(raw)
    start = before["multisamples"][index]["offset"]
    for (low, _), high, anchor in zip(specs, (middle - 1, switch - 1, 127), VELOCITIES, strict=True):
        original = LAYER.unpack_from(raw, start)
        if original[3:5] != (anchor, anchor) or original[7] or original[9]:
            raise ValueError("expected untuned single-velocity layer")
        LAYER.pack_into(expected, start, *original[:3], low, high, *original[5:7],
                        -pitch(anchor, depth), original[8], depth)
        start += LAYER.size
    if expected != image or old["targets"] != report["targets"]:
        raise ValueError("changed unrelated ROM fields or stock anchors")
    write_bank(updated, baseline, output, image, report)
    return dict(baseline=before["sha256"], rom_sha256=inventory["sha256"], sources={},
                switches=[dict(index=index, depth=depth, switch=switch, rows=evidence)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "output", "reference"):
        parser.add_argument(name, type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--max-depth", type=int, required=True)
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
