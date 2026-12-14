#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fit a mono bass source to the SR-18 linear interpolator at the played root key."""

import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import wave

import numpy as np

from capture_audio import FULL_SCALE, PCM_WIDTH, PRE_ROLL, RATE, file_hash, stereo_pcm, validate_manifest
from match_preset_audio import load_attack
from render_sport import RATE_RATIO
from resample_pcm import resample
from sound_rom import PLAYER_RATE

Q15 = 1 << 15


def playback_ratio(rate):
    """Stored frames per capture frame after firmware step truncation."""
    if not 2 <= rate <= 65535:
        raise ValueError("invalid PCM rate")
    return Fraction(rate * Q15 // PLAYER_RATE, Q15) / RATE_RATIO


def loop_rate(period, minimum, maximum):
    """Minimize the repeat period error in 44.1 kHz frames."""
    if not math.isfinite(period) or period <= 0 or minimum > maximum:
        raise ValueError("invalid period or rate interval")

    def candidates():
        for rate in range(minimum, maximum + 1):
            ratio = playback_ratio(rate)
            length = round(period * ratio)
            if length >= 3:
                yield abs(float(length / ratio) - period), -rate, length

    best = min(candidates(), default=None)
    if best is None:
        raise ValueError("loop too short at these rates")
    _, negative_rate, length = best
    return -negative_rate, length


def solve_chain(diagonal, upper, rhs):
    """Solve a symmetric positive tridiagonal system by eliminating odd rows."""
    if len(diagonal) == 1:
        return rhs / diagonal
    odd = diagonal[1::2]
    left, right = upper[::2], upper[1::2]
    end = len(right)
    reduced = diagonal[::2].copy()
    values = rhs[::2].copy()
    reduced[:len(left)] -= left * left / odd
    reduced[1:] -= right * right / odd[:end]
    values[:len(left)] -= left * rhs[1::2] / odd
    values[1:] -= right * rhs[1::2][:end] / odd[:end]
    result = np.empty_like(rhs)
    result[::2] = solve_chain(reduced, -left[:end] * right / odd[:end], values)
    residual = rhs[1::2] - left * result[::2][:len(left)]
    residual[:end] -= right * result[2::2]
    result[1::2] = residual / odd
    return result


def fit_source(observed, prior, rate, *, phase=0):
    """Invert the two-tap playback model from a Q15 fractional source position."""
    count = len(prior)
    step = rate * Q15 // PLAYER_RATE
    if count < 2 or step <= 0:
        raise ValueError("invalid source length or rate")
    if type(phase) is not int or not 0 <= phase < Q15:
        raise ValueError("expected a Q15 fractional source phase")
    frames = min(len(observed), ((count - 1) * Q15 - phase) // step)
    index, part = np.divmod(np.arange(frames, dtype=np.int64) * step + phase, Q15)
    high = part / Q15
    low = 1 - high

    def scatter(left, right):
        return (np.bincount(index, left, minlength=count)
                + np.bincount(index + 1, right, minlength=count))

    weight = 0.01
    diagonal = scatter(low**2, high**2) + weight
    upper = np.bincount(index, low * high, minlength=count - 1)
    rhs = scatter(low * observed[:frames], high * observed[:frames]) + weight * prior
    return solve_chain(diagonal, upper, rhs)


def encode(audio, rate, count, gain_db):
    if not math.isfinite(gain_db) or not np.isfinite(audio).all():
        raise ValueError("non-finite audio or gain")
    mono = audio.mean(axis=1, keepdims=True)
    prior = resample(mono, playback_ratio(rate))[:count, 0].astype(float)
    if len(prior) != count:
        raise ValueError("capture too short")
    # Fit on the integer player grid used by the existing bass bank. The
    # repeat calculation above uses the physical SPORT frame clock.
    observed = resample(mono, Fraction(PLAYER_RATE, RATE))[:, 0].astype(float)
    fitted = fit_source(observed, prior, rate)
    pcm = np.rint(fitted * Q15 * 10 ** (gain_db / 20))
    if np.max(np.abs(pcm)) > 32767:
        raise ValueError("fitted PCM would clip")
    return pcm.astype("<i2")


def apply_gain_curve(pcm, rate, points):
    """Interpolate linked or independent stereo gains in dB before rounding."""
    data = np.asarray(points, dtype=float)
    if data.ndim != 2 or not len(data) or data.shape[1] not in (2, 3):
        raise ValueError("expected time and one or two gains per point")
    if data.shape[1] == 3 and pcm.shape[1] != 2:
        raise ValueError("independent gains require stereo PCM")
    times, gains = data[:, 0], data[:, 1:]
    if (not np.isfinite(times).all() or not np.isfinite(gains).all()
            or times[0] != 0 or np.any(np.diff(times) <= 0) or times[-1] * rate >= len(pcm) * 1000):
        raise ValueError("expected increasing gain points within the sample starting at 0 ms")
    frames_ms = np.arange(len(pcm)) * 1000 / rate
    curve = np.column_stack([np.interp(frames_ms, times, channel) for channel in gains.T])
    with np.errstate(over="ignore", invalid="ignore"):
        adjusted = np.rint(pcm * 10 ** (curve / 20))
    if not np.isfinite(adjusted).all() or np.any((adjusted < -32768) | (adjusted > 32767)):
        raise ValueError("gain curve would clip")
    return adjusted.astype("<i2")


def splice_attack(dry, preset, *, fit, offsets, start, fade, stop):
    """Align two PCM16 sources after the transient and replace [start, stop).

    A positive offset reads later frames from the preset. The interval
    [fade, stop) blends linearly back to the dry signal, including endpoints.
    """
    dry, preset = np.asarray(dry), np.asarray(preset)
    if any(a.ndim != 1 or a.dtype != np.int16 for a in (dry, preset)):
        raise ValueError("expected mono PCM16 sources")
    first, last = fit
    if not 0 < start < fade <= first < last <= len(dry) or not fade + 2 <= stop <= last:
        raise ValueError("invalid attack or fit interval")
    target = dry[first:last].astype(float)
    source = preset.astype(float)

    def candidates():
        for offset in offsets:
            if start + offset < 0 or last + offset > len(source):
                raise ValueError("incomplete preset interval")
            x = source[first + offset:last + offset]
            power = x @ x
            if power:
                gain = (target @ x) / power
                if gain > 0:
                    yield np.linalg.norm(target - gain * x), offset, gain

    best = min(candidates(), default=None)
    if best is None:
        raise ValueError("no positive gain fit")
    _, offset, gain = best
    attack = np.rint(source[start + offset:stop + offset] * gain)
    weight = np.linspace(1, 0, stop - fade)
    attack[fade - start:] = np.rint(weight * attack[fade - start:] + (1 - weight) * dry[fade:stop])
    if np.min(attack) < -32768 or np.max(attack) > 32767:
        raise ValueError("attack would clip")
    result = dry.copy()
    result[start:stop] = attack
    return result, offset, float(gain)


def indexed_source(manifest_path, digest):
    """Select a complete dry bass take and its detected onset by WAV hash."""
    manifest = json.loads(manifest_path.read_text())
    validate_manifest(manifest_path, manifest)
    matches = [take for take in manifest["samples"] if take["sha256"] == digest]
    if len(matches) != 1 or manifest["profile"] != "dry":
        raise ValueError("expected one dry recording")
    take = matches[0]
    if not take["usable"] or take["layer"] != "bass" or take["requested_multisample_index"] is None:
        raise ValueError("expected a complete indexed bass take")
    _, onset = load_attack(manifest_path, take)
    return take, onset


def read_held(manifest_path, take, first, frames):
    if first < PRE_ROLL or frames <= 0:
        raise ValueError("invalid source interval")
    if first + frames > PRE_ROLL + take["note_off_frame"] - take["midi_frame"]:
        raise ValueError("source interval would include Note Off")
    with wave.open(str(manifest_path.parent / take["file"]), "rb") as source:
        if source.getparams()[:3] != (2, PCM_WIDTH, RATE) or first + frames > source.getnframes():
            raise ValueError("incomplete stereo source")
        source.setpos(first)
        raw = source.readframes(frames)
        if len(raw) != 2 * PCM_WIDTH * frames:
            raise ValueError("truncated stereo source")
        return np.array(stereo_pcm(raw), dtype=float).T / FULL_SCALE


def prepare(manifest_path, digest, lead, period, minimum, maximum, gain_db, *, gain_points=None):
    """Fit one source. The ROM builder applies the final zero crossings."""
    if gain_points is not None and period is not None:
        raise ValueError("gain points require a one-shot bass sample")
    take, onset = indexed_source(manifest_path, digest)
    first = onset - RATE // 1000
    if lead <= 0 or first < PRE_ROLL:
        raise ValueError("invalid source interval")
    if period is None:
        rate, length = maximum, 0
    else:
        rate, length = loop_rate(period, minimum, maximum)
    prefix = round(lead * playback_ratio(rate))
    if prefix < 1:
        raise ValueError("source prefix rounds to zero")
    count = prefix + length
    frames = lead + round(period or 0) + 80
    audio = read_held(manifest_path, take, first, frames)
    pcm = encode(audio, rate, count, gain_db)
    if gain_points is not None:
        pcm = apply_gain_curve(pcm[:, None], rate, gain_points)[:, 0]
    return pcm, rate, prefix if length else None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("digest", help="SHA-256 of the extracted take")
    parser.add_argument("output", type=Path)
    parser.add_argument("--lead", type=int, required=True, help="pre-loop or one-shot length in capture frames")
    parser.add_argument("--period", type=float, help="measured loop period in capture frames")
    parser.add_argument("--minimum", type=int, default=43000)
    parser.add_argument("--maximum", type=int, default=PLAYER_RATE)
    parser.add_argument("--gain-db", type=float, required=True)
    parser.add_argument("--gain-point", type=float, nargs=2, action="append", metavar=("MS", "DB"),
                        help="Repeat for a one-shot gain curve in stored time beginning at 0 ms")
    args = parser.parse_args()
    pcm, rate, loop = prepare(args.manifest, args.digest, args.lead, args.period,
                              args.minimum, args.maximum, args.gain_db, gain_points=args.gain_point)
    with args.output.open("xb") as stream, wave.open(stream, "wb") as output:
        output.setparams((1, 2, rate, 0, "NONE", "uncompressed"))
        output.writeframes(pcm.tobytes())
    spec = dict(name=args.output.stem, wav=str(args.output.resolve()), frames=[0, len(pcm)],
                sha256=file_hash(args.output))
    if loop is not None:
        spec["loop_frame"] = loop
    print(json.dumps(spec, indent=2))


if __name__ == "__main__":
    main()
