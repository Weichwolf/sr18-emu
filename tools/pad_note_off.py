#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare hardware pad tails at different note durations with effects bypassed."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import wave

import numpy as np

from sample_capture import DRY_EFFECT_PROPERTIES, property_message
from stock_replay import (FIELDS, FRAME_WIDTH, PRE_ROLL, RATE, aligned, attack_samples,
                          key, read, screen_gates, session)

WIDTH = RATE // 20


def candidates(root):
    groups = defaultdict(list)
    for path in sorted(root.glob("*/extracted/manifest.json")):
        plan = read(path.parents[1] / "capture-plan.json")
        if plan["profile"] != "preset-bypass":
            continue
        manifest = read(path)
        if [p["sensitivity_index"] for p in manifest["preamp"]] != [28, 28]:
            continue
        for row in manifest["samples"]:
            gate = row["note_off_frame"] - row["midi_frame"]
            if (row["layer"] in ("drum", "percussion") and row["usable"]
                    and row["window_frames"] - gate >= 3 * RATE // 4):
                groups[key(row) + (manifest["jack_period_frames"],)].append((gate, path, row))
    return groups


def pair(values):
    """Prefer the widest gate separation, then the longest available windows."""
    first = min(values, key=lambda v: (v[0], -v[2]["window_frames"]))
    last = max(values, key=lambda v: (v[0], v[2]["window_frames"]))
    if last[0] - first[0] >= 2 * WIDTH:
        return first, last
    return None


def check_bypass(messages):
    bypassed = False
    for message in messages:
        status = message[0]
        if status >> 4 == 12:
            bypassed = False
        elif status == 240:
            if bytes(message) != property_message(DRY_EFFECT_PROPERTIES):
                raise ValueError("unexpected MIDI edit in bypass session")
            bypassed = True
        elif status >> 4 == 9 and message[-1] and not bypassed:
            raise ValueError("strike before effect bypass")


def verify(pairs):
    selections = defaultdict(list)
    seen = set()
    for selected in pairs:
        for _, path, row in selected:
            if row["sha256"] in seen:
                raise ValueError("reused hardware strike")
            seen.add(row["sha256"])
            selections[path].append(row)
    for path, rows in selections.items():
        session(path, rows, profile="preset-bypass")
        lines = (path.parents[1] / "events.txt").read_text().splitlines()
        check_bypass([list(map(int, line.split()[2:])) for line in lines])


def levels(samples):
    return 10 * np.log10(np.maximum(np.mean(samples ** 2, axis=0), 1e-30))


def gate_windows(short, long, gate):
    """Compare the last held block and the second block after the earlier Note Off."""
    if gate < WIDTH or min(len(short), len(long)) < gate + 2 * WIDTH:
        raise ValueError("insufficient gate comparison window")
    before = slice(gate - WIDTH, gate)
    after = slice(gate + WIDTH, gate + 2 * WIDTH)
    return {name: levels(x[part]).tolist()
            for name, x, part in (("short_pre", short, before), ("long_pre", long, before),
                                  ("short_post", short, after), ("long_post", long, after))}


def compare(first, last):
    gate, short_path, short = first
    longer, long_path, long = last
    if key(short) != key(long) or short["channel"] != long["channel"] or longer - gate < 2 * WIDTH:
        raise ValueError("inconsistent pad gate comparison")
    count = PRE_ROLL + min(short["window_frames"], long["window_frames"])
    raw = []
    for path, row in ((long_path, long), (short_path, short)):
        with wave.open(str(path.parent / row["file"]), "rb") as audio:
            raw.append(audio.readframes(count))
    score = screen_gates(*raw, gate)
    result = dict(zip(FIELDS, key(short), strict=True))
    result.update(short_gate=gate, long_gate=longer, short_sha256=short["sha256"],
                  long_sha256=long["sha256"], score=score)
    if "unresolved" not in score:
        _, onset = attack_samples(raw[0][:RATE // 2 * FRAME_WIDTH])
        offset = onset + score["raw_delta_ms"] * RATE / 1000
        result["levels_dbfs"] = gate_windows(aligned(raw[1], 1., offset), aligned(raw[0], 1., onset), gate)
    return result


def survey(root):
    pairs = {k: selected for k, values in candidates(root).items() if (selected := pair(values))}
    if not pairs:
        raise ValueError("no comparable bypassed pad recordings")
    verify(pairs.values())
    return [dict(compare(*selected), jack_period_frames=k[-1]) for k, selected in pairs.items()]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path)
    args = parser.parse_args()
    print(json.dumps(survey(args.captures), allow_nan=False, indent=2))
