#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fit the firmware's velocity pitch modulation and a single layer switch."""

import argparse
from itertools import product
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


def fit(anchors, sweep, depths, *, shared_upper=False):
    """Fit the shared pair of anchors and the distinct sample."""
    split = 1 if shared_upper else 2
    lower, upper = VELOCITIES[:split], VELOCITIES[split:]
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

    def matching(group, depth):
        return {v for v, (_, hits) in measured.items()
                if all((a, pitch(v, depth) - pitch(a, depth)) in hits for a in group)}

    results = []
    low_matches = {d: matching(lower, d) for d in depths}
    high_matches = {d: matching(upper, d) for d in depths}
    candidates = product(depths, repeat=2) if shared_upper else ((d, d) for d in depths)
    for low_depth, high_depth in candidates:
        low, high = low_matches[low_depth], high_matches[high_depth]
        if low & high or len(low | high) != len(measured):
            continue
        labels = {v: lower[0] if v in low else upper[0] for v in measured}
        try:
            ranges = boundaries(labels)
        except ValueError:
            continue
        if (len(ranges) == 2 and ranges[0][1] == lower[0] and ranges[1][1] == upper[0]
                and lower[-1] < ranges[1][0] <= upper[0]):
            results.append(((low_depth, high_depth), ranges[1][0]))
    if len(results) != 1:
        raise ValueError(f"expected one pitch depth and switch, found {results}")
    modulation, switch = results[0]
    return modulation, switch, [dict(velocity=v, sha256=d) for v, (d, _) in measured.items()]


def build(baseline, output, reference, folders, index, max_depth, shared_upper=False):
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
    depths, switch, evidence = fit(anchors, {**anchors, **sweep}, range(max_depth + 1),
                                   shared_upper=shared_upper)

    names = [layer["sample"] for layer in plan["multisamples"][index]["layers"]]
    middle, last = ((switch, sum(VELOCITIES[1:]) // 2) if shared_upper
                    else (sum(VELOCITIES[:2]) // 2, switch))
    specs = list(zip((1, middle, last), names, strict=True))
    updated = assign_ranges(plan, {index: specs})
    low, high = depths
    layer_depths = (low, high, high) if shared_upper else (low, low, high)
    for anchor, depth, layer in zip(VELOCITIES, layer_depths,
                                    updated["multisamples"][index]["layers"], strict=True):
        layer.update(velocity_to_tune=depth, tuning_cents=-pitch(anchor, depth))

    image, inventory, report = build_coverage(updated, baseline, range(100), VELOCITIES, True)
    expected = bytearray(raw)
    start = before["multisamples"][index]["offset"]
    for (first, _), end, anchor, depth in zip(specs, (middle - 1, last - 1, 127),
                                              VELOCITIES, layer_depths, strict=True):
        original = LAYER.unpack_from(raw, start)
        if original[3:5] != (anchor, anchor) or original[7] or original[9]:
            raise ValueError("expected untuned single-velocity layer")
        LAYER.pack_into(expected, start, *original[:3], first, end, *original[5:7],
                        -pitch(anchor, depth), original[8], depth)
        start += LAYER.size
    if expected != image or old["targets"] != report["targets"]:
        raise ValueError("changed unrelated ROM fields or stock anchors")
    write_bank(updated, baseline, output, image, report)
    return dict(baseline=before["sha256"], rom_sha256=inventory["sha256"], sources={},
                switches=[dict(index=index, depth=low if low == high else list(depths),
                               switch=switch, rows=evidence)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "output", "reference"):
        parser.add_argument(name, type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--index", type=int, required=True)
    parser.add_argument("--max-depth", type=int, required=True)
    parser.add_argument("--shared-upper", action="store_true",
                        help="Fit the lower anchor and shared upper pair with separate pitch depths")
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
