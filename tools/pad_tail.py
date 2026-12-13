#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check quiet intervals of dry SR-18 pad samples against a second set of strikes."""

import argparse
import json
from pathlib import Path

import numpy as np

from attack_audio import audible_capture
from capture_audio import capture_receipt
from fit_kit_levels import level_table
from pad_index_probe import verified_capture
from pad_source import aligned_repeats, calibrated_anchor_gain
from sample_capture import RATE, acquisition

WIDTH = RATE // 20


def blocks(clips):
    """Compare independent means without fitting new time offsets in the tail."""
    count = len(clips)
    if count < 6 or count % 2:
        raise ValueError("expected two equal groups of at least three recordings")
    groups = []
    for half in (clips[:count // 2], clips[count // 2:]):
        audio = audible_capture(np.mean(half, axis=0))[RATE // 200:]
        n = len(audio) // WIDTH
        if not n:
            raise ValueError("missing full 50 ms window")
        groups.append(audio[:n * WIDTH].reshape(n, WIDTH, 2))
    first, second = groups
    power = np.mean(np.square(groups), axis=2)
    scale = np.sqrt(power[0] * power[1])
    cross = np.mean(first * second, axis=1)
    similarity = np.divide(cross, scale, out=np.zeros_like(cross), where=scale > 0)
    levels = 10 * np.log10(np.maximum(power, 1e-30))
    result = []
    for i in range(n):
        result.append(dict(start_ms=i * 50, first_dbfs=levels[0, i].tolist(),
                           second_dbfs=levels[1, i].tolist(), correlation=similarity[i].tolist()))
    return result


def analyze(path, firmware):
    manifest = verified_capture(path, "dry")
    root = path.parents[1]
    takes = manifest["samples"]
    first = takes[0]
    index = first["requested_multisample_index"]
    velocity = first["velocity"]
    window_ms = round(first["window_frames"] * 1000 / RATE)
    gate_ms = round((first["note_off_frame"] - first["midi_frame"]) * 1000 / RATE)
    # Leave room for the recorded MIDI-to-attack delay and the common alignment.
    analysis_ms = gate_ms - 95
    events, plan = acquisition([index], "drum", 1, 10, 36, 0, [velocity], window_ms, gate_ms,
                               profile="dry", repeats=12)
    expected = json.loads(json.dumps(plan))
    if (json.loads((root / "capture-plan.json").read_text()) != expected
            or [tuple(map(int, line.split())) for line in (root / "events.txt").read_text().splitlines()] != events):
        raise ValueError("unexpected tail probe schedule")
    if (capture_receipt(root) != (manifest["source_frame_count"], manifest["jack_period_frames"])
            or json.loads((root / "preamp.json").read_text()) != manifest["preamp"]):
        raise ValueError("changed recording settings")
    for take, target in zip(takes, plan["takes"], strict=True):
        if any(take[k] != v for k, v in target.items()):
            raise ValueError("unexpected tail probe recording")
    digests = [take["sha256"] for take in takes]
    gain = calibrated_anchor_gain(path, digests, level_table(firmware.read_bytes()))
    clips, _ = aligned_repeats(path, digests, analysis_ms, stereo=True, refine=True)
    return dict(index=index, velocity=velocity, sha256=digests, gain_db=gain,
                analysis_ms=analysis_ms, windows=blocks(clips))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.manifest, args.firmware), allow_nan=False, indent=2))
