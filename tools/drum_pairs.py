#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Find same-gain drum samples to audition for shared playback."""

import argparse
from collections import defaultdict
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from capture_audio import RATE
from sound_rom import inspect


def playback(image, sample):
    """Approximate the unpitched, linear player on the capture grid."""
    frames = sample["frames_per_channel"]
    rate = sample["sample_rate_hz"]
    if rate < 2:
        raise ValueError("invalid sample rate")
    positions = np.arange(0, frames - 1, rate / RATE)
    grid = np.arange(frames)
    return np.array([np.interp(positions, grid, np.frombuffer(image, "<i2", frames, offset))
                     for offset in sample["channel_offsets"]])


def match(first, second):
    """Require one common lag within 1 ms, counting all unmatched tail energy."""
    if first.shape[0] != second.shape[0]:
        return None
    energy_a = np.sum(first * first, axis=1)
    energy_b = np.sum(second * second, axis=1)
    if np.any(energy_a == 0) or np.any(energy_b == 0):
        return None
    gains = 10 * np.log10(energy_a / energy_b)
    if np.max(np.abs(gains)) > .1:
        return None
    size = 1 << (first.shape[1] + second.shape[1] - 1).bit_length()
    spectrum = np.fft.rfft(first, size) * np.fft.rfft(second, size).conj()
    limit = RATE // 1000
    lags = np.arange(-min(limit, second.shape[1] - 1), min(limit, first.shape[1] - 1) + 1)
    dots = np.fft.irfft(spectrum, size)[:, lags]
    scores = np.min(dots / np.sqrt(energy_a * energy_b)[:, None], axis=0)
    best = int(scores.argmax())
    if scores[best] < .999:
        return None
    return dict(lag_frames=int(lags[best]), min_correlation=float(scores[best]),
                channel_gain_db=gains.tolist())


def candidates(image):
    inventory = inspect(image)
    kinds = defaultdict(set)
    for voice in inventory["multisamples"]:
        for layer in voice["layers"]:
            kinds[layer["sample_index"]].add(voice["instrument_type"])
    groups = defaultdict(list)
    for sample in inventory["samples"]:
        if kinds[sample["index"]] == {0} and sample["loop_index"] is None:
            groups[sample["sample_rate_hz"], sample["channel_count"]].append(sample)
    for group in groups.values():
        if len(group) < 2:
            continue
        waves = [(s["name"], playback(image, s)) for s in group]
        for (a, first), (b, second) in combinations(waves, 2):
            result = match(first, second)
            if result is not None:
                yield dict(first=a, second=b, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(list(candidates(args.rom.read_bytes())), indent=2, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
