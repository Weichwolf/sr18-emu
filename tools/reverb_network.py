#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Infer the SR-18 reverb delay network from matched early-level probes."""

import argparse
import json
from pathlib import Path

import numpy as np

from kit_effects import reverb_sessions
from render_sport import RATE_RATIO
from reverb_early import difference
from reverb_timing import clip, measure, predelay, response

COMBS = (1116, 1188, 1277, 1356, 1422, 1491, 1557, 1617)
ALLPASS = (556, 441, 341, 225)


def delay_bins(size, lengths, ratio=float(RATE_RATIO)):
    """Stereo delays in firmware frames evaluated at the capture rate."""
    phase = -2j * np.pi * ratio * np.fft.rfftfreq(size)[:, None]
    return np.stack([np.exp(phase * [length, length + 23]) for length in lengths])


def allpass_transfer(phase):
    return -.5 + phase / (1 - .5 * phase)


def stereo_fit(signal, target):
    """Fit independent mid and side gains, with one common width across channels."""
    mid = (signal + signal[:, ::-1]) * .5
    side = signal - mid
    main = np.sum(mid * target) / max(np.sum(mid ** 2), 1e-30)
    spread = np.sum(side * target) / max(np.sum(side ** 2), 1e-30)
    fitted = main * mid + spread * side
    norm = np.sqrt(np.sum(fitted ** 2) * np.sum(target ** 2))
    score = np.sum(fitted * target) / max(norm, 1e-30) if main > 0 else 0.
    return float(score), float(main), float(spread), fitted


def rank_networks(early, late, ratio=float(RATE_RATIO)):
    """The first comb return precedes any feedback at twice the shortest delay."""
    size = 8192
    source = np.fft.rfft(early[:1328], size, axis=0)
    network = np.cumsum(delay_bins(size, COMBS, ratio), axis=0)
    stages = delay_bins(size, ALLPASS, ratio)
    window = slice(128 + 1100, 128 + 2250)
    choices = []
    for count in range(len(ALLPASS) + 1):
        signals = np.fft.irfft(network * source, axis=1)
        for combs, signal in enumerate(signals, start=1):
            score, main, spread, _ = stereo_fit(signal[window], late[window])
            if main > 0 and -.1 <= spread / main <= 1.1:
                choices.append((score, combs, count))
        if count < len(ALLPASS):
            network *= allpass_transfer(stages[count])
    return sorted(choices, reverse=True)


def isolate(dry, reference, quiet, delay):
    """The two recordings share the comb path and differ in early gain."""
    origin = response(dry, quiet)[1]
    start = round(max(8, 43 * delay) * RATE_RATIO) + 256 + origin
    early = difference(quiet, reference, response(dry, reference)[1] - origin)
    late = -difference(quiet, dry, -origin)
    scale = np.linalg.norm(early, axis=0)
    if np.any(scale < .01 * np.linalg.norm(quiet[:len(early)], axis=0)):
        raise ValueError("insufficient early signal")
    return early[start - 128:] / scale, late[start - 128:] / scale


def comb_response(delays, unit, feedback, damping):
    """Comb sum and its derivatives with respect to both loop coefficients."""
    denominator = 1 - damping * unit
    lowpass = (1 - damping) / denominator
    # Twelve returns cover the fit interval. Truncation keeps later echoes
    # from wrapping into the attack during the inverse FFT.
    loop = feedback * lowpass * delays
    first = delays / (1 - loop)
    last = loop ** 11
    remainder = 1 - last * loop
    banks = first * remainder
    slope = np.sum(first * (first * remainder - 12 * delays * last), axis=0)
    return np.stack([banks.sum(axis=0), slope * lowpass,
                     slope * feedback * (unit - 1) / denominator ** 2])


def fit_loop(early, late, combs, stages, ratio=float(RATE_RATIO)):
    """Fit the two continuous coefficients before considering integer controls."""
    size = 32768
    unit = np.exp(-2j * np.pi * ratio * np.fft.rfftfreq(size)[:, None])
    delays = delay_bins(size, COMBS[:combs], ratio)
    source = np.fft.rfft(early[:10128], size, axis=0) * (10 ** .6 / combs)
    for phase in delay_bins(size, ALLPASS, ratio)[:stages]:
        source *= allpass_transfer(phase)
    window = slice(128 + 1100, 128 + 12000)
    target = late[window]
    feedback, damping = .6, .7
    for iteration in range(10):
        transfer = comb_response(delays, unit, feedback, damping)
        signal, df, dd = np.fft.irfft(source * transfer, axis=1)[:, window]
        score, main, spread, fitted = stereo_fit(signal, target)
        if iteration == 9:
            break
        mid = (signal + signal[:, ::-1]) * .5
        side = signal - mid

        def mix(x):
            return .5 * ((main + spread) * x + (main - spread) * x[:, ::-1])

        jacobian = np.stack([mix(df), mix(dd), mid, side]).reshape(4, -1).T
        step = np.linalg.lstsq(jacobian, (target - fitted).ravel(), rcond=None)[0][:2]
        if np.max(abs(step)) < .0001:
            break
        feedback, damping = np.clip(np.array([feedback, damping]) + np.clip(step, -.15, .15),
                                    [.4, .005], [.9999, .998])
    return dict(correlation=score, gain=main, feedback=float((feedback - .4) / .005999),
                damping=float((damping - .005) / .00993), width=100 * spread / main if main > 0 else None)


def peak_ppm(scores):
    """Interpolate correlation at −30, 0 and +30 ppm around the nominal delay."""
    low, center, high = scores
    curvature = low - 2 * center + high
    if curvature >= -1e-6:
        return None
    estimate = 15 * (low - high) / curvature
    return estimate if abs(estimate) < 30 else None


def analyze(dry, reference, quiet, delay, ppm=0., calibrate=False):
    if delay is None:
        return dict(candidate=None)
    early, late = isolate(dry, reference, quiet, delay)
    ratio = float(RATE_RATIO) * (1 + ppm * 1e-6)
    ranking = rank_networks(early, late, ratio)
    if len(ranking) < 2:
        return dict(candidate=None)
    score, combs, stages = ranking[0]
    margin = score - ranking[1][0]
    fit = fit_loop(early, late, combs, stages, ratio)
    candidate = None
    if score >= .95 and margin >= .003 and fit["correlation"] >= .99 and abs(fit["gain"] - 1) <= .05:
        candidate = dict(combs=combs, allpass=stages)
    result = dict(candidate=candidate, first_return=score, margin=margin,
                  best=dict(combs=combs, allpass=stages), fit=fit)
    if candidate is None:
        result["alternatives"] = [dict(combs=c, allpass=a, first_return=s,
                                       fit=fit_loop(early, late, c, a, ratio)) for s, c, a in ranking[1:6]]
    if calibrate and candidate == dict(combs=5, allpass=2):
        scores = [fit_loop(early, late, combs, stages,
                           float(RATE_RATIO) * (1 + delta * 1e-6))["correlation"] if delta else fit["correlation"]
                  for delta in (-30, 0, 30)]
        result.update(calibration_scores=scores, estimated_ppm=peak_ppm(scores))
    return result


def survey(dry, factory, zero, reference, quiet, prefix, ppm=0.):
    runs = reverb_sessions([([dry], "dry"), (factory, "send"), (zero, "zero-predelay"),
                            (reference, prefix + "-minus12"), (quiet, prefix + "-minus90")])
    programs = runs[3].keys()
    if not programs or programs != runs[4].keys() or any(not programs <= run.keys() for run in runs):
        raise ValueError("missing matched delay network probe")
    rows = []
    for program in sorted(programs):
        base, original, timing, edited, muted = (clip(*run[program]) for run in runs)
        delay = predelay(measure(base, original, timing)["delay_frames"], "zero-predelay")
        rows.append(dict(program=program, predelay_ms=delay, profile=prefix, delay_ppm=ppm,
                         **analyze(base, edited, muted, delay, ppm, prefix == "network" and ppm == 0)))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dry", type=Path)
    parser.add_argument("--profile", choices=("early", "ungated", "network"), default="early")
    for name in ("factory", "zero", "reference", "quiet"):
        parser.add_argument("--" + name, type=Path, nargs="+", required=True)
    parser.add_argument("--delay-ppm", type=float, default=0.,
                        help="Relative delay correction for the measured hardware pair only")
    args = parser.parse_args()
    if not -30 <= args.delay_ppm <= 30:
        parser.error("delay correction must be within the calibration interval")
    print(json.dumps(survey(args.dry, args.factory, args.zero, args.reference, args.quiet, args.profile, args.delay_ppm),
                     indent=2, allow_nan=False))
