#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Estimate changes in reverb arrival time relative to the direct sound."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from kit_effects import reverb_sessions
from render_sport import RATE_RATIO
from stock_replay import FRAME_WIDTH, RATE, aligned, attack_samples


def clip(path, take, *, seconds=1):
    with wave.open(str(path.parent / take["file"]), "rb") as audio:
        raw = audio.readframes(audio.getnframes())
    _, onset = attack_samples(raw[:RATE // 2 * FRAME_WIDTH])
    samples = aligned(raw, 1., onset - 256)[:RATE * seconds]
    samples[-2000:] *= np.linspace(1, 0, 2000)[:, None]
    return samples


def response(dry, wet):
    """Regularize each stereo channel before isolating the direct arrival."""
    size = 1 << (RATE - 1).bit_length()
    source = np.fft.rfft(dry, size, axis=0)
    output = np.fft.rfft(wet, size, axis=0)
    power = np.abs(source) ** 2
    if np.any(power.max(axis=0) == 0):
        raise ValueError("silent dry channel")
    transfer = output * source.conj() / (power + .0001 * power.max(axis=0))
    impulse = np.fft.irfft(transfer, axis=0)
    window = np.arange(-96, 97)
    # A strong early reflection can be louder than the direct sound.
    strength = impulse.sum(axis=1)
    peaks = window[(impulse[window] >= .5).all(axis=1)
                   & (strength[window] > strength[window - 1])
                   & (strength[window] >= strength[window + 1])]
    if not len(peaks):
        raise ValueError("no common direct arrival")
    peak = int(peaks[0])
    shifted = np.roll(impulse, -peak, axis=0)[:RATE // 2]
    shifted[:48] = 0
    return shifted, peak


def lag(factory, edited):
    """Measure signed stereo correlation at one common delay for both channels."""
    size = 1 << (2 * len(factory) - 1).bit_length()
    a = np.fft.rfft(factory, size, axis=0)
    b = np.fft.rfft(edited, size, axis=0)
    cross = np.fft.irfft(a * b.conj(), axis=0)
    window = np.arange(-550, RATE // 4 + 121)
    norm = np.sqrt(np.sum(factory ** 2) * np.sum(edited ** 2))
    scores = cross[window].sum(axis=1) / max(norm, 1e-30)
    best = np.argmax(scores)
    return int(window[best]), float(scores[best])


def measure(dry, factory, edited):
    original, first = response(dry, factory)
    control, second = response(dry, edited)
    ir_frames, ir_score = lag(original, control)
    tails = []
    for signal, shift in ((factory, first), (edited, second)):
        tail = np.roll(signal, -shift, axis=0)[:RATE // 2]
        tail[:round(.15 * RATE)] = 0
        tails.append(tail)
    frames, _ = lag(*tails)
    # Compare only overlapping tail samples after finding the independent lag.
    start, end = round(.15 * RATE), RATE // 2
    a = tails[0][start + max(0, frames):end + min(0, frames)]
    b = tails[1][start + max(0, -frames):end + min(0, -frames)]
    score = float(np.sum(a * b) / max(np.sqrt(np.sum(a ** 2) * np.sum(b ** 2)), 1e-30))
    dry_energy = np.sum(dry[start:end] ** 2, axis=0)
    wet_energy = np.minimum(*(np.sum(t ** 2, axis=0) for t in tails))
    contrast = 10 * np.log10(np.maximum(wet_energy, 1e-30) / np.maximum(dry_energy, 1e-30))
    accepted = (abs(ir_frames - frames) <= 1 and ir_score >= .55 and score >= .75
                and np.min(contrast) >= 10. and -450 <= ir_frames <= RATE // 4)
    return dict(direct_frames=[first, second], response_frames=ir_frames, response_score=ir_score,
                tail_frames=frames, tail_score=score, contrast_db=contrast.tolist(),
                delay_frames=ir_frames if accepted else None)


def predelay(frames, mode):
    """Invert the 43-frame multiplier and eight-frame minimum of firmware 1.02."""
    if frames is None or mode not in ("zero-predelay", "ten-predelay"):
        return None
    reference = 8 if mode == "zero-predelay" else 430
    candidate = round((frames / RATE_RATIO + reference) / 43)
    expected = (max(8, 43 * candidate) - reference) * RATE_RATIO
    if 0 <= candidate <= 250 and abs(expected - frames) <= 2:
        return candidate
    return None


def timings(dry, factory, edited, mode):
    index = reverb_sessions([([dry], "dry"), (factory, "send"), (edited, mode)])
    base, original, probe = index
    if not probe or not probe.keys() <= base.keys() & original.keys():
        raise ValueError("missing matched reverb probe")
    rows = []
    for program in sorted(probe):
        row = measure(*(clip(*run[program]) for run in index))
        rows.append(dict(program=program, candidate_ms=predelay(row["delay_frames"], mode), **row))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dry", type=Path)
    parser.add_argument("mode", choices=("zero-predelay", "ten-predelay", "send-minus6", "send-minus12"))
    parser.add_argument("--factory", type=Path, nargs="+", required=True)
    parser.add_argument("--edited", type=Path, nargs="+", required=True)
    args = parser.parse_args()
    print(json.dumps(timings(args.dry, args.factory, args.edited, args.mode), indent=2, allow_nan=False))
