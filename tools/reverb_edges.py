#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check the last audible reverb windows against two independent SR-18 captures."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from kit_effects import GATE_CHECKS, compare_gate_settings, load
from reverb_bank import cutoffs, gate_arguments
from reverb_firmware import run, session
from stock_replay import CORE_RATE, FIRST_WORD, FRAME_WIDTH, GAIN, PRE_ROLL, RATE, aligned, attack_samples

LEVELS = (-55, -60, -65, -70)
WIDTH = 44
FRAMES = RATE * 650 // 1000


def last_windows(samples):
    """Return window centres in ms. An open or absent crossing has no measured end."""
    if len(samples) < FRAMES:
        raise ValueError("short reverb comparison")
    power = np.mean(samples[:FRAMES] ** 2, axis=1)
    integral = np.r_[0., np.cumsum(power, dtype=np.float64)]
    means = (integral[WIDTH:] - integral[:-WIDTH]) / WIDTH
    result = []
    for level in LEVELS:
        indices = np.flatnonzero(means > 10 ** (level / 10))
        if not len(indices) or indices[-1] == len(means) - 1:
            result.append(None)
        else:
            result.append(float((indices[-1] + WIDTH / 2) * 1000 / RATE))
    return result


def read_clip(manifest, take):
    with wave.open(str(manifest.parent / take["file"]), "rb") as audio:
        return audio.readframes(RATE)


def compare(mode, factory, replay, rom, output, filters, gates):
    repeat = compare_gate_settings(mode, factory, replay)
    checks = run("score", factory, mode, rom, output, filters, gates)
    _, _, takes = session(factory, mode)
    others = load(replay, mode + "-replay")["samples"]
    rows = []
    with wave.open(str(output / "audio.wav"), "rb") as audio:
        for take, other, control, score in zip(takes, others, repeat, checks["rows"], strict=True):
            if control["factory_sha256"] != score["sha256"] or control["replay_sha256"] != other["sha256"]:
                raise ValueError("different reverb strikes")
            if "unresolved" in control or "unresolved" in score:
                raise ValueError("unresolved reverb alignment")
            first = round((take["cycle"] - FIRST_WORD) * RATE / CORE_RATE)
            audio.setpos(first - PRE_ROLL)
            raw = read_clip(factory, take)
            _, onset = attack_samples(raw[:RATE // 2 * FRAME_WIDTH])
            physical = aligned(read_clip(replay, other), 1., onset + control["raw_delta_ms"] * RATE / 1000)
            firmware = aligned(audio.readframes(RATE), GAIN, onset + score["raw_delta_ms"] * RATE / 1000)
            rows.append(dict(program=take["program"], factory_ms=last_windows(aligned(raw, 1., onset)),
                             replay_ms=last_windows(physical), firmware_ms=last_windows(firmware)))
    return dict(rom_sha256=checks["sha256"], mode=mode, levels_dbfs=LEVELS, width_frames=WIDTH,
                interval_frames=FRAMES, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=[m for m, (_, _, edited) in GATE_CHECKS.items() if not edited])
    for name in ("factory", "replay", "rom", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--filters", required=True, type=Path)
    gate_arguments(parser)
    args = parser.parse_args()
    report = compare(args.mode, args.factory, args.replay, args.rom, args.output, cutoffs(args.filters), args.gates)
    print(json.dumps(report, allow_nan=False, indent=2))
