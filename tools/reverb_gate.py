#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Estimate gate timing from stock, bypassed and fixed-hold SR-18 reverb strikes."""

import argparse
import json
from pathlib import Path

import numpy as np

from kit_effects import GATE_TIMES, reverb_sessions
from reverb_filters import wet_signal
from reverb_timing import RATE, clip

BLOCK = 44
COUNT = 620
TIME = (np.arange(COUNT) + .5) * BLOCK * 1000 / RATE


def levels(signal):
    frames = signal[256:256 + BLOCK * COUNT]
    power = np.mean(frames.reshape(COUNT, BLOCK, 2) ** 2, axis=(1, 2))
    return 10 * np.log10(np.maximum(power, 1e-15))


def estimate(active, bypass):
    """Measure the falling slope in dB/ms, or locate a sharp closure separately."""
    gain = active - bypass
    visible = bypass > -70
    falling = visible & (active > -90) & (TIME > 100) & (gain < -1) & (gain > -24)
    attack = visible & (TIME < 95) & (gain < -.5) & (gain > -18)
    rise = None
    if attack.sum() >= 20:
        rise = float(np.median(-2.2 * TIME[attack] / np.log1p(-10 ** (gain[attack] / 20))))
    if falling.sum() >= 10:
        slope, intercept = np.polyfit(TIME[falling], gain[falling], 1)
        residual = np.std(slope * TIME[falling] + intercept - gain[falling])
        if slope < 0 and residual < .3:
            return dict(method="slope", start_ms=float(-intercept / slope),
                        release_ms=float(-2.2 * 20 / np.log(10) / slope), attack_ms=rise,
                        residual_db=float(residual))
    edge = np.flatnonzero(visible & (TIME > 140) & (gain < -3))
    for i in edge:
        if i + 5 <= COUNT and np.all(gain[i:i+5] < -3) and np.min(gain[i:i+5]) < -8:
            return dict(method="edge", start_ms=float(TIME[i]), attack_ms=rise, release_ms=None)
    raise ValueError("no measurable gate closure")


def survey(dry, factory, ungated, held, replay, attack, threshold, threshold60, candidate, confirmation):
    base, stock, opened, control, test, adjusted, detector, lower, proposed, verified = reverb_sessions([
        ([dry], "dry"), (factory, "send"), ([ungated], "gate-off-long"),
        ([held], "gate-hold120"), ([replay], "gate-times"),
        ([attack], "gate-attack83"), ([threshold], "gate-threshold40"),
        ([threshold60], "gate-threshold60"), ([candidate], "gate-candidate"),
        ([confirmation], "gate-replay")])
    probes = (detector, lower, proposed, verified)
    if adjusted.keys() != {12, 25, 82} or any(run.keys() != GATE_TIMES.keys() for run in probes):
        raise ValueError("unmatched gate calibration")
    measured = base.keys() & stock.keys() & opened.keys()
    if not (control.keys() == test.keys() == GATE_TIMES.keys() <= measured):
        raise ValueError("unmatched gate recording")
    rows = []
    for p in sorted(control):
        reference = clip(*base[p])
        bypass, original, fixed, repeat = [
            levels(wet_signal(reference, clip(*source[p]))) for source in (opened, stock, control, test)]
        first, second, third = [estimate(signal, bypass) for signal in (original, fixed, repeat)]
        if first["method"] != second["method"]:
            raise ValueError("inconsistent gate closure")
        threshold40, low, trial, check = [
            estimate(levels(wet_signal(reference, clip(*source[p]))), bypass) for source in probes]
        attack83 = None
        if p in adjusted:
            attack83 = estimate(levels(wet_signal(reference, clip(*adjusted[p]))), bypass)
        rows.append(dict(program=p, stock=first, fixed=second, replay=third,
                         threshold40=threshold40, threshold60=low, attack83=attack83, candidate=trial,
                         confirmation=check, confirmation_offset_ms=check["start_ms"] - first["start_ms"],
                         candidate_offset_ms=trial["start_ms"] - first["start_ms"],
                         hold_ms=120 + first["start_ms"] - second["start_ms"],
                         replay_offset_ms=third["start_ms"] - first["start_ms"]))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dry", "ungated", "held", "replay", "attack", "threshold", "threshold60", "candidate", "confirmation"):
        parser.add_argument(name, type=Path)
    parser.add_argument("factory", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps(survey(**vars(args)), indent=2, allow_nan=False))
