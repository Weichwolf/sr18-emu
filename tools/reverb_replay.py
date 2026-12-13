#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare factory reverb with independent hardware replay of five inferred controls."""

import argparse
import json
from pathlib import Path

import numpy as np

from kit_effects import NETWORK_PROBES, reverb_sessions
from reverb_early import difference
from reverb_timing import RATE, clip, response


def compare(dry, factory, replay):
    """Check stereo waveform agreement and all audible 50 ms tail levels."""
    def attack(signal):
        first = signal[:RATE].copy()
        first[-2000:] *= np.linspace(1, 0, 2000)[:, None]
        return response(dry, first)[1]

    first = attack(factory)
    second = attack(replay)
    delta = difference(factory, replay, second - first)
    tail = slice(256 + first + round(.15 * RATE), 256 + first + round(.7 * RATE))
    a = factory[tail]
    b = a + delta[tail]
    power = np.sum(a ** 2, axis=0) * np.sum(b ** 2, axis=0)
    corr = np.sum(a * b, axis=0) / np.sqrt(np.maximum(power, 1e-30))

    width = RATE // 20

    def levels(signal, origin):
        start = 256 + origin + 3 * width
        blocks = signal[start:start + 75 * width].reshape(75, width, 2)
        return 10 * np.log10(np.maximum(np.mean(blocks ** 2, axis=1), 1e-30))

    original = levels(factory, first)
    changed = levels(replay, second)
    active = np.maximum(original, changed) >= -80.
    count = active.sum(axis=0)
    error = np.max(np.where(active, abs(original - changed), 0.), axis=0)
    return dict(correlation=corr.tolist(), blocks=count.tolist(), max_error_db=error.tolist(),
                consistent=bool(np.all(count > 0) and np.min(corr) >= .995 and np.max(error) <= 1.))


def verify(dry, factory, replay):
    base, original, edited = reverb_sessions([([dry], "dry"), (factory, "send"),
                                             ([replay], "network-replay")])
    if not edited or not edited.keys() <= base.keys() & original.keys():
        raise ValueError("missing factory recording")
    rows = []
    for program in sorted(edited):
        result = compare(clip(*base[program]), clip(*original[program], seconds=4),
                         clip(*edited[program], seconds=4))
        rows.append(dict(program=program, controls=NETWORK_PROBES[program], **result))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dry", type=Path)
    parser.add_argument("replay", type=Path)
    parser.add_argument("factory", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(verify(args.dry, args.factory, args.replay), indent=2, allow_nan=False))
