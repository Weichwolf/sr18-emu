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
from release_audio import AUDIBLE_POWER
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


def worst_window(first, second, lag):
    """Compare aligned PCM16 levels, retaining the leading and trailing overhang."""
    width = RATE // 20
    offsets = max(0, -lag), max(0, lag)
    length = max(x.shape[1] + offset for x, offset in zip((first, second), offsets))
    starts = np.arange(0, length, width)
    sizes = np.minimum(width, length - starts)
    powers = []
    for x, offset in zip((first, second), offsets):
        padded = np.pad(x / 32768., ((0, 0), (offset, length - offset - x.shape[1])))
        powers.append(np.add.reduceat(padded**2, starts, axis=1) / sizes)
    audible = np.maximum(*powers) >= AUDIBLE_POWER
    if not audible.any():
        return None
    levels = 10 * np.log10(np.maximum(powers, 1e-30))
    errors = np.where(audible, abs(levels[0] - levels[1]), -1)
    channel, block = np.unravel_index(errors.argmax(), errors.shape)
    return dict(channel=int(channel), start_frame=int(starts[block]), frames=int(sizes[block]),
                levels_dbfs=levels[:, channel, block].tolist(), error_db=float(errors[channel, block]))


def match(first, second):
    """Require one common lag, counting all unmatched tail energy."""
    return _compare(first, second, np.sum(first * first, axis=1), np.sum(second * second, axis=1),
                    cross_rate=False)


def _compare(first, second, energy_a, energy_b, *, cross_rate):
    if first.shape[0] != second.shape[0]:
        return None
    if np.any(energy_a == 0) or np.any(energy_b == 0):
        return None
    gains = 10 * np.log10(energy_a / energy_b)
    if np.max(np.abs(gains)) > .1:
        return None
    size = 1 << (first.shape[1] + second.shape[1] - 1).bit_length()
    spectrum = np.fft.rfft(first, size) * np.fft.rfft(second, size).conj()
    limit = 300 if cross_rate else RATE // 1000
    lags = np.arange(-min(limit, second.shape[1] - 1), min(limit, first.shape[1] - 1) + 1)
    dots = np.fft.irfft(spectrum, size)[:, lags]
    scores = np.min(dots / np.sqrt(energy_a * energy_b)[:, None], axis=0)
    best = int(scores.argmax())
    if scores[best] < (.99 if cross_rate else .999):
        return None
    lag = int(lags[best])
    return dict(lag_frames=lag, min_correlation=float(scores[best]),
                worst_window=worst_window(first, second, lag),
                channel_gain_db=gains.tolist())


def candidates(image, *, cross_rate=False):
    inventory = inspect(image)
    kinds = defaultdict(set)
    for voice in inventory["multisamples"]:
        for layer in voice["layers"]:
            kinds[layer["sample_index"]].add(voice["instrument_type"])
    groups = defaultdict(list)
    for sample in inventory["samples"]:
        if kinds[sample["index"]] == {0} and sample["loop_index"] is None:
            rate = None if cross_rate else sample["sample_rate_hz"]
            groups[rate, sample["channel_count"]].append(sample)
    for group in groups.values():
        if len(group) < 2:
            continue
        # A cross-rate group spans the bank. Compute each plane's energy once.
        waves = []
        for sample in group:
            signal = playback(image, sample)
            waves.append((sample, signal, np.sum(signal * signal, axis=1)))
        for (a, first, energy_a), (b, second, energy_b) in combinations(waves, 2):
            if cross_rate and a["sample_rate_hz"] == b["sample_rate_hz"]:
                continue
            result = _compare(first, second, energy_a, energy_b, cross_rate=cross_rate)
            if result is not None:
                if cross_rate:
                    result["rates_hz"] = [a["sample_rate_hz"], b["sample_rate_hz"]]
                yield dict(first=a["name"], second=b["name"], **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--cross-rate", action="store_true",
                        help="Audition only unlike rates at correlation >= 0.99 within 300 capture frames")
    args = parser.parse_args()
    try:
        rows = list(candidates(args.rom.read_bytes(), cross_rate=args.cross_rate))
        print(json.dumps(rows, indent=2, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
