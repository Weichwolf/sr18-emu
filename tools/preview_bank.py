#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fill playback gaps from existing layers while retaining the packed PCM and loops."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from preset_coverage import VELOCITIES
from program_coverage import build_coverage, sample_records, write_bank
from sound_rom import PROGRAM_BYTES, inspect

BASS_KEYS = range(36, 72)
VELOCITY_RANGE = range(1, 128)


def selections(ranges, value):
    return tuple(i for i, (lo, hi) in enumerate(ranges) if lo <= value <= hi)


def fill(ranges, domain):
    """Extend ranges at missing positions. Equal distances favor the lower anchor."""
    anchors = {point: slots for point in domain if (slots := selections(ranges, point))}
    if not anchors:
        raise ValueError("no recorded anchor in the requested range")
    result = [list(pair) for pair in ranges]
    for point in domain:
        if point in anchors:
            continue
        nearest = min(anchors, key=lambda anchor: (abs(point - anchor), anchor))
        anchors_at_point = anchors[nearest]
        for slot in anchors_at_point:
            result[slot][0] = min(result[slot][0], point)
            result[slot][1] = max(result[slot][1], point)
    for point in domain:
        near = point if point in anchors else min(anchors, key=lambda a: (abs(a - point), a))
        if selections(result, point) != anchors[near]:
            raise ValueError("extending the range changed an existing layer selection")
    return result


def extend_voice(voice):
    layers = voice["layers"]
    by_keys = defaultdict(list)
    for layer in layers:
        by_keys[tuple(layer["keys"])].append(layer)
    if voice["kind"] == "bass":
        key_ranges = fill(list(by_keys), BASS_KEYS)
    elif list(by_keys) == [(64, 64)]:
        key_ranges = [[64, 64]]
    else:
        raise ValueError(f"unexpected drum key ranges for {voice['name']}")
    for group, keys in zip(by_keys.values(), key_ranges, strict=True):
        velocities = fill([layer["velocity"] for layer in group], VELOCITY_RANGE)
        for layer, velocity in zip(group, velocities, strict=True):
            layer.update(keys=keys, velocity=velocity)


def verify(before_image, after_image, before, after):
    if sample_records(before_image, before) != sample_records(after_image, after):
        raise ValueError("sample bytes or loops changed")
    for name, table in before["program_tables"].items():
        for old, new in zip(table["programs"], after["program_tables"][name]["programs"], strict=True):
            a, b = old["offset"], new["offset"]
            if before_image[a:a + PROGRAM_BYTES] != after_image[b:b + PROGRAM_BYTES]:
                raise ValueError("preset settings changed")
    checked = {"drum": 0, "bass": 0}
    for old, new in zip(before["multisamples"], after["multisamples"], strict=True):
        layers = [item for item in new["layers"] if item["sample_index"] is not None]
        if not layers:
            if any(item["sample_index"] is not None for item in old["layers"]):
                raise ValueError("missing multisample")
            continue
        keys = BASS_KEYS if new["instrument_type"] else (64,)
        kind = "bass" if new["instrument_type"] else "drum"
        for key in keys:
            ranges = [(part["velocity_low"], part["velocity_high"]) for part in layers
                      if part["key_low"] <= key <= part["key_high"] and part["level"] > 0]
            if any(not selections(ranges, velocity) for velocity in VELOCITY_RANGE):
                raise ValueError(f"silent selection in {new['name']} at key {key}")
            checked[kind] += len(VELOCITY_RANGE)
    return checked


def build(baseline, output):
    original = (baseline / "pads.rom").read_bytes()
    plan = json.loads((baseline / "rom-plan.json").read_text())
    prior = inspect(original)
    coverage = json.loads((baseline / "coverage.json").read_text())
    if coverage["rom_sha256"] != prior["sha256"]:
        raise ValueError("baseline ROM does not match its coverage receipt")
    for voice in plan["multisamples"]:
        if voice["layers"]:
            extend_voice(voice)
    # Retain the original loop words and the authored PCM at their seams.
    image, current, report = build_coverage(
        plan, baseline, range(100), VELOCITIES, False,
        packed_samples=sample_records(original, prior),
    )
    if report["targets"] != coverage["targets"]:
        raise ValueError("existing factory anchor assignments changed")
    counts = verify(original, image, prior, current)
    write_bank(plan, baseline, output, image, report)
    return {"rom_sha256": current["sha256"], "baseline_sha256": prior["sha256"],
            "pcm_records": len(current["samples"]),
            "looped_records": sum(r["loop_index"] is not None for r in current["samples"]),
            "checked_selections": counts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    print(json.dumps(build(**vars(parser.parse_args())), indent=2))
