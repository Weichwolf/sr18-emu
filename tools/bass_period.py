#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Measure repeat candidates for a dry indexed bass note before Note Off."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from bass_source import indexed_source, read_held
from capture_audio import RATE, WINDOW
from match_preset_audio import FLOOR


def mono_loss(audio):
    """Measure the residual per channel if the stereo mean replaces both channels."""
    samples = np.asarray(audio, dtype=np.float64)
    if (samples.ndim != 2 or samples.shape[1] != 2 or len(samples) < WINDOW
            or not np.isfinite(samples).all()):
        raise ValueError("expected at least 50 ms of finite stereo samples")
    mid = samples.mean(axis=1)
    side = (samples[:, 0] - samples[:, 1]) / 2
    # Check all window positions, including a burst straddling a block boundary.
    cumulative = np.r_[0., np.cumsum(side**2)]
    energy = (cumulative[WINDOW:] - cumulative[:-WINDOW]) / WINDOW
    worst = int(np.argmax(energy))
    return dict(mid_rms=float(np.sqrt(np.mean(mid**2))),
                side_rms=float(np.sqrt(np.mean(side**2))),
                max_side_rms=float(np.sqrt(energy[worst])), start_frame=worst)


def strongest_partial(audio, *, minimum=20, maximum=4000):
    """Estimate the strongest resolved peak in a held mono interval at 44.1 kHz.

    Compare the same harmonic across keys before using its frequency ratio.
    """
    samples = np.asarray(audio, dtype=np.float64)
    if (samples.ndim != 1 or len(samples) < RATE or not np.isfinite(samples).all()
            or not 0 < minimum < maximum < RATE / 2):
        raise ValueError("expected at least one second of mono audio and a valid frequency band")
    samples = samples - samples.mean()
    if samples.std() < FLOOR:
        raise ValueError("inaudible interval")
    size = 1 << (4 * len(samples) - 1).bit_length()
    window = np.hanning(len(samples))
    spectrum = np.abs(np.fft.rfft(samples * window, size))
    lo = max(1, int(np.ceil(minimum * size / RATE)))
    hi = min(len(spectrum) - 1, int(maximum * size / RATE) + 1)
    if hi <= lo:
        raise ValueError("no frequency bin in band")
    peak = lo + int(np.argmax(spectrum[lo:hi]))
    a, b, c = spectrum[peak - 1:peak + 2]
    if not a < b > c or b * np.sqrt(2) < FLOOR * window.sum():
        raise ValueError("no resolved audible peak in band")
    shift = .5 * (a - c) / (a - 2 * b + c)
    frequency = (peak + shift) * RATE / size
    if not minimum <= frequency <= maximum:
        raise ValueError("peak outside band")
    return float(frequency)


def repeat_peaks(audio, start, limit=8, *, max_lag=None):
    """Compare a fixed late window to earlier windows of exactly the same length."""
    samples = np.asarray(audio, dtype=np.float64)
    if (samples.ndim != 1 or not np.isfinite(samples).all() or not 3 <= start < len(samples)
            or len(samples) - start < RATE // 10 or limit < 1):
        raise ValueError("expected a finite mono signal and a reference of at least 100 ms")
    if max_lag is not None and (type(max_lag) is not int or not 2 <= max_lag < start):
        raise ValueError("maximum lag must be an integer from 2 to start - 1")
    samples = samples - samples.mean()
    late = samples[start:]
    width = len(late)
    minimum = width * FLOOR**2
    energy = np.dot(late, late)
    if energy < minimum or late.std() < FLOOR:
        raise ValueError("inaudible reference")
    # The first start correlations need no padding beyond the source because
    # the complete reference fits at every tested position.
    size = len(samples)
    product = np.fft.rfft(samples) * np.fft.rfft(late, size).conj()
    dots = np.fft.irfft(product, size)[:start]
    prefix = np.r_[0., np.cumsum(samples**2)]
    power = prefix[width:width + start] - prefix[:start]
    score = np.full(start, np.nan)
    np.divide(dots, np.sqrt(np.maximum(power, 0) * energy), where=power >= minimum, out=score)
    score = score[::-1]  # entry zero is lag one
    peaks = np.flatnonzero((score[1:-1] > score[:-2]) & (score[1:-1] > score[2:])) + 1
    # Keep both neighbours for interpolation, even at the inclusive bound.
    if max_lag is not None:
        peaks = peaks[peaks < max_lag]
    rows = []
    for i in peaks[np.argsort(-score[peaks])[:limit]]:
        left, center, right = score[i - 1:i + 2]
        shift = .5 * (left - right) / (left - 2 * center + right)
        rows.append(dict(lag_frames=int(i + 1), refined_frames=float(i + 1 + shift),
                         correlation=float(np.clip(center, -1, 1))))
    return rows


def compare_transposed(source, target, ratio, search=64):
    """Compare dry mono attacks and sustains at a measured playback ratio.

    The offset is in source frames. Use the same target interval for every
    candidate, leaving enough source data on both sides for interpolation.
    """
    source, target = (np.asarray(x, dtype=np.float64) for x in (source, target))
    if (any(x.ndim != 1 or not np.isfinite(x).all() for x in (source, target))
            or not np.isfinite(ratio) or ratio <= 0 or type(search) is not int or search < 1):
        raise ValueError("expected finite mono signals, a positive ratio and an integer search")
    positions = np.arange(len(target)) * ratio
    valid = (positions >= search) & (positions <= len(source) - 1 - search)
    positions = positions[valid]
    if len(positions) < WINDOW:
        raise ValueError("insufficient shared interval")
    observed = target[valid] - target[valid].mean()
    power = np.mean(observed**2)
    if power < FLOOR**2:
        raise ValueError("inaudible target")
    grid = np.arange(len(source), dtype=np.float64)

    def score(offset):
        predicted = np.interp(positions + offset, grid, source)
        predicted -= predicted.mean()
        energy = np.mean(predicted**2)
        if energy < FLOOR**2:
            return -np.inf, offset, energy
        correlation = np.mean(predicted * observed) / np.sqrt(energy * power)
        return correlation, offset, energy

    _, center, _ = max(score(i) for i in range(-search, search + 1))
    correlation, offset, energy = max(score(center + i / 20) for i in range(-19, 20)
                                      if abs(center + i / 20) <= search)
    if not np.isfinite(correlation):
        raise ValueError("inaudible source")
    return dict(offset_frames=offset, frames=len(positions), correlation=float(correlation),
                gain_db=float(10 * np.log10(power / energy)))


def stable_repeat(audio, lag):
    """Find a sustained suffix with at least one full repeat after the transient."""
    samples = np.asarray(audio, dtype=np.float64)
    if (samples.ndim != 1 or not np.isfinite(samples).all()
            or not np.isfinite(lag) or not 1 <= lag <= len(samples) / 2):
        raise ValueError("expected a finite mono recording spanning at least two periods")
    # Interpolate the delayed copy without wrapping Note Off back into the attack.
    count = (len(samples) - int(np.ceil(lag))) // WINDOW
    if count < 2:
        return None
    length = count * WINDOW
    earlier = samples[:length].reshape(count, WINDOW)
    later = np.interp(np.arange(length) + lag, np.arange(len(samples)), samples).reshape(count, WINDOW)
    # A slow decay can pass every adjacent-cycle check. Compare each
    # window with the latest complete window at the same repeat phase.
    starts = np.arange(count) * WINDOW
    cycles = np.floor((len(samples) - WINDOW - starts) / lag)
    positions = (starts + cycles * lag)[:, None] + np.arange(WINDOW)
    last = np.interp(positions, np.arange(len(samples)), samples)
    final_power = np.var(last, axis=1)
    a = earlier - earlier.mean(axis=1, keepdims=True)
    b = later - later.mean(axis=1, keepdims=True)
    left = np.mean(a * a, axis=1)
    right = np.mean(b * b, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        correlation = np.mean(a * b, axis=1) / np.sqrt(left * right)
        difference = np.abs(10 * np.log10(left / right))
        drift = np.abs(10 * np.log10(left / final_power))
    good = ((np.minimum(left, right) >= FLOOR**2) & (final_power >= FLOOR**2)
            & (correlation >= .995) & (difference <= .2) & (drift <= .2))
    failed = np.flatnonzero(~good)
    first = int(failed[-1]) + 1 if len(failed) else 0
    if (count - first) * WINDOW < max(lag, RATE // 10):
        return None
    return dict(start_frame=first * WINDOW, windows=count - first,
                min_correlation=float(correlation[first:].min()),
                max_level_error_db=float(difference[first:].max()),
                max_level_drift_db=float(drift[first:].max()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("digest", help="SHA-256 of the extracted WAV")
    parser.add_argument("--start", type=int, required=True, help="Reference start in frames from onset")
    parser.add_argument("--end", type=int, required=True, help="Exclusive reference end in frames from onset")
    parser.add_argument("--max-lag", type=int, help="Largest integer peak lag in frames before refinement")
    parser.add_argument("--check-sustain", action="store_true",
                        help="Check each period across consecutive 50 ms windows from onset")
    parser.add_argument("--mono-loss", action="store_true",
                        help="Report stereo residual RMS before fitting a mono source")
    args = parser.parse_args()
    try:
        take, onset = indexed_source(args.manifest, args.digest)
        audio = read_held(args.manifest, take, onset, args.end)
        mono = audio.mean(axis=1)
        peaks = repeat_peaks(mono, args.start, max_lag=args.max_lag)
        if not peaks:
            raise ValueError("no resolved correlation peak")
        if args.check_sustain:
            for peak in peaks:
                lag = peak["refined_frames"]
                peak["sustain"] = stable_repeat(mono, lag) if 2 * lag <= len(mono) else None
        report = dict(sha256=args.digest, onset=onset, start=args.start, end=args.end,
                      max_lag=args.max_lag, peaks=peaks)
        if args.mono_loss:
            report["mono_loss"] = mono_loss(audio)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, EOFError, wave.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
