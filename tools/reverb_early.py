#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Separate the early reverb path using two controlled level settings."""

import argparse
import json
from pathlib import Path

import numpy as np

from kit_effects import reverb_sessions
from render_sport import RATE_RATIO
from reverb_timing import clip, measure, predelay, response

EARLY_DELAYS = (430, 989)
REFERENCE_DB = -12
QUIET_DB = -90


def difference(quiet, signal, shift):
    """Refine one common fractional shift before subtracting the quiet reference."""
    size = 32768
    omega = 2j * np.pi * np.fft.rfftfreq(size)[:, None]
    source = np.fft.rfft(signal, size, axis=0)
    for _ in range(4):
        shifted = source * np.exp(shift * omega)
        residual = np.fft.irfft(shifted, axis=0) - quiet[:size]
        derivative = np.fft.irfft(shifted * omega, axis=0)
        step = np.sum(residual * derivative) / max(np.sum(derivative ** 2), 1e-30)
        shift -= np.clip(step, -.6, .6)
    return np.fft.irfft(source * np.exp(shift * omega), axis=0) - quiet[:size]


def tap_levels(dry, isolated, origin, delay):
    """Measure energy around arrivals of the two cascaded delay stages."""
    size = 65536
    source = np.fft.rfft(dry, size, axis=0)
    output = np.fft.rfft(isolated, size, axis=0)
    power = np.abs(source) ** 2
    transfer = output * source.conj() / (power + .01 * power.max(axis=0))
    impulse = np.fft.irfft(transfer, axis=0)
    first, second = EARLY_DELAYS
    taps = np.array([0, first, 2 * first, second, first + second])
    centers = np.rint((max(8, 43 * delay) + taps) * float(RATE_RATIO)).astype(int)
    windows = impulse[origin + centers[:, None] + np.arange(-6, 7)]
    return 10 * np.log10(np.maximum(np.sum(windows ** 2, axis=1), 1e-30))


def stage_count(levels):
    """Require the predicted strongest return to win independently on both channels."""
    winners = levels.argmax(axis=0)
    order = np.sort(levels, axis=0)
    if winners[0] != winners[1] or np.min(order[-1] - order[-2]) < 3:
        return None
    return {0: 0, 1: 1, 4: 2}.get(int(winners[0]))


def level(factory, reference, quiet):
    """Fit the factory minus quiet signal to the reference minus quiet signal."""
    power = np.sum(reference ** 2, axis=0)
    strength = 10 * np.log10(np.maximum(power, 1e-30) /
                             np.maximum(np.sum(quiet[:len(reference)] ** 2, axis=0), 1e-30))
    cross = np.sum(factory * reference, axis=0)
    corr = cross / np.sqrt(np.maximum(power * np.sum(factory ** 2, axis=0), 1e-30))
    ratio = cross / np.maximum(power, 1e-30)
    floor = 10 ** (QUIET_DB / 20)
    gain = floor + ratio * (10 ** (REFERENCE_DB / 20) - floor)
    db = 20 * np.log10(np.maximum(gain, 1e-15))
    candidate = round(float(np.mean(db)))
    valid = (np.min(strength) >= -35 and np.min(corr) >= .95
             and -90 <= candidate <= 0 and np.max(abs(db - candidate)) < .5)
    estimates = [float(value) if amplitude > 0 else None for value, amplitude in zip(db, gain, strict=True)]
    return dict(level_db=estimates, correlation=corr.tolist(), reference_db=strength.tolist(),
                candidate_db=candidate if valid else None)


def characterize(dry, factory, reference, quiet, delay):
    origin = response(dry, quiet)[1]
    isolated = difference(quiet, reference, response(dry, reference)[1] - origin)
    original = difference(quiet, factory, response(dry, factory)[1] - origin)
    result = level(original, isolated, quiet)
    result.update(predelay_ms=delay, count=None)
    if delay is not None and min(result["reference_db"]) >= -35:
        levels = tap_levels(dry, isolated, origin, delay)
        result.update(taps_db=levels.tolist(), count=stage_count(levels))
    return result


def survey(dry, factory, zero, reference, quiet, mode):
    runs = reverb_sessions([([dry], "dry"), (factory, "send"), (zero, "zero-predelay"),
                            (reference, mode), (quiet, "early-minus90")])
    programs = runs[3].keys()
    if not programs or any(not programs <= run.keys() for run in runs):
        raise ValueError("missing matched early reflection probe")
    rows = []
    for program in sorted(programs):
        base, original, timing, edited, muted = (clip(*run[program]) for run in runs)
        delay = predelay(measure(base, original, timing)["delay_frames"], "zero-predelay")
        row = characterize(base, original, edited, muted, delay)
        if mode != "early-minus12":
            row["candidate_db"] = None
        rows.append(dict(program=program, **row))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dry", type=Path)
    parser.add_argument("mode", choices=("early-minus12", "early-count0", "early-count1", "early-count2"))
    for name in ("factory", "zero", "reference", "quiet"):
        parser.add_argument("--" + name, type=Path, nargs="+", required=True)
    args = parser.parse_args()
    print(json.dumps(survey(args.dry, args.factory, args.zero, args.reference, args.quiet, args.mode),
                     indent=2, allow_nan=False))
