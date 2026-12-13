#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Measure the attack change between factory and bypass recordings at velocity 80."""

import argparse
from collections import defaultdict
import json
from pathlib import Path

from kit_effects import match
from match_preset_audio import ReferenceAudio, load_attack
from sample_capture import DRY_EFFECT_PROPERTIES, RATE, property_message
from stock_replay import grouped, key, read, session


def bypass_frames(payload):
    """A kit reload cancels the previous effect edit."""
    frames = set()
    disabled = False
    for line in payload.splitlines():
        frame, _, status, *data = map(int, line.split())
        if status >> 4 == 12:
            disabled = False
        if status == 240:
            if bytes([status, *data]) != property_message(DRY_EFFECT_PROPERTIES):
                raise ValueError("unexpected temporary edit")
            disabled = True
        if disabled and status >> 4 == 9 and data[1]:
            frames.add(frame)
    return frames


def choose(root, original):
    """Prefer explicit bypass sessions and the closest gate, independent of audio results."""
    choices = defaultdict(list)
    for path in sorted(root.glob("*/extracted/manifest.json")):
        m = read(path)
        if m.get("profile") != "preset-bypass" or [p["sensitivity_index"] for p in m["preamp"]] != [28, 28]:
            continue
        for t in m["samples"]:
            gate = t["note_off_frame"] - t["midi_frame"]
            if t["velocity"] != 80 or not t["usable"] or gate < RATE // 5 or key(t) not in original:
                continue
            _, stock = original[key(t)]
            difference = abs(gate - (stock["note_off_frame"] - stock["midi_frame"]))
            choices[key(t)].append((("bypass" not in path.parents[1].name, difference, str(path)), path, t))
    selected = defaultdict(list)
    for identity in original:
        if identity not in choices:
            raise ValueError(f"missing bypass strike for {identity}")
        _, path, t = min(choices[identity], key=lambda item: item[0])
        selected[path].append(t)
    return selected


def bypass_pairs(stock, root):
    original = {}
    for path, receipts in grouped(stock["recordings"]).items():
        mid = [r for r in receipts if r["velocity"] == 80]
        if mid:
            for take in session(path, mid)[2]:
                if key(take) in original:
                    raise ValueError("repeated factory strike")
                original[key(take)] = path, take
    used = {r["sha256"] for r in stock["recordings"]}
    for path, receipts in choose(root, original).items():
        frames = bypass_frames((path.parents[1] / "events.txt").read_bytes())
        for take in session(path, receipts, profile="preset-bypass")[2]:
            if take["midi_frame"] not in frames or take["sha256"] in used:
                raise ValueError("missing effect bypass or reused recording")
            used.add(take["sha256"])
            source, row = original[key(take)]
            yield source, row, path, take


def compare(stock, root):
    results = []
    for source, row, path, take in bypass_pairs(stock, root):
        reference = ReferenceAudio([load_attack(path, take)[0]])
        result = match(reference, load_attack(source, row)[0])
        results.append(dict(program=row["program"], layer=row["layer"], pad=row["pad"],
                            note=row["note"], stock=row["sha256"], bypass=take["sha256"], **result))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock", type=Path)
    parser.add_argument("captures", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(read(args.stock), args.captures), indent=2, allow_nan=False))
