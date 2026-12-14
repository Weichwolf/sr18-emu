# SPDX-License-Identifier: GPL-3.0-only
"""Estimate a single SR-18 EQ band from two otherwise identical hardware schedules."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from capture_audio import FULL_SCALE, PRE_ROLL, RATE, capture_receipt, stereo_pcm
from pad_effects import plan, verified_run
from pad_index_probe import verified_capture
from sample_capture import property_message

BANDS = (28, 30, 33, 36)


def response(frequencies, band, hz, gain_db, quality):
    """Biquad magnitude in dB. Effective Q need not equal the SysEx value."""
    if band not in BANDS or not 0 < hz < RATE / 2 or quality <= 0:
        raise ValueError("invalid EQ band, center or Q")
    amplitude = 10 ** (gain_db / 40)
    ratio = np.tan(np.pi * frequencies / RATE) / np.tan(np.pi * hz / RATE)
    if band in (30, 33):
        common = (1 - ratio**2)**2
        return 10 * np.log10((common + (amplitude * ratio / quality)**2) /
                             (common + (ratio / quality / amplitude)**2))
    if band == 36:
        ratio = 1 / ratio
    common = amplitude * (ratio / quality)**2
    return gain_db / 2 + 10 * np.log10(((amplitude - ratio**2)**2 + common) /
                                       ((1 - amplitude * ratio**2)**2 + common))


def estimate(active, neutral, band):
    """Fit stereo power ratios with less weight on weakly excited frequencies."""
    if band not in BANDS:
        raise ValueError("invalid EQ band")
    width = {28: 8, 30: 6, 33: 6, 36: 80}[band]
    count = (1200 if band == 28 else 42000) // width
    frequencies = (np.arange(count) + 0.5) * width / 2

    def bins(power):
        if power.shape != (RATE + 1, 2) or not np.isfinite(power).all() or np.any(power < 0):
            raise ValueError("expected stereo power at 0.5 Hz spacing")
        return power[:count * width].reshape(count, -1).mean(axis=1)

    signal, reference = bins(active), bins(neutral)
    scale = np.quantile(reference, 0.75)
    if scale <= 0 or np.any(signal <= 0) or np.any(reference <= 0):
        raise ValueError("insufficient spectral coverage")
    measured = 10 * np.log10(signal / reference)
    weights = (frequencies > 25) * np.minimum(1, np.sqrt(reference / scale))

    # For narrow peaks average the modeled power over the same FFT bins
    # as the measurement. A response at the center alone biases the Q.
    grid = np.arange(count * width) * .5
    source = neutral[:count * width].mean(axis=1)

    def residual(parameters):
        if band in (30, 33) and parameters[2] > 10:
            transfer = 10 ** (response(grid, band, *parameters) / 10)
            modeled = (source * transfer).reshape(count, width).mean(axis=1)
            predicted = 10 * np.log10(modeled / reference)
        else:
            predicted = response(frequencies, band, *parameters)
        return (predicted - measured) * weights

    # Also seed narrow midrange filters at the largest measured change.
    best = np.inf
    centers = [70, 150] if band == 28 else [4500, 8000, 11000]
    starts = [(center, 5., 1.) for center in centers]
    if band in (30, 33):
        peak = int(np.argmax(np.abs(measured) * weights))
        starts.extend((frequencies[peak], measured[peak], q) for q in (1., 5.))
    for initial in starts:
        params = np.clip(initial, [20, -24, 0.15], [20000, 24, 150])
        for _ in range(20):
            error = residual(params)
            loss = error @ error
            if loss < best:
                best, solution = loss, params
            steps = np.diag([0.01, 0.001, 0.001])
            jacobian = np.column_stack([(residual(params + d) - error) / d.max() for d in steps])
            delta = np.linalg.lstsq(jacobian, error, rcond=None)[0]
            params = np.clip(params - delta, [20, -24, 0.15], [20000, 24, 150])
    hz, gain, quality = solution
    # A flat trace cannot identify either frequency or bandwidth.
    resolved = abs(gain) >= 0.5
    return dict(gain_db=float(gain), hz=float(hz) if resolved else None,
                effective_q=float(quality) if resolved else None,
                residual_db=float(np.sqrt(best / (weights @ weights))))


def power(path, take, *, frames=51000):
    if not RATE <= frames <= 2 * RATE:
        raise ValueError("expected one to two seconds of EQ audio")
    with wave.open(str(path.parent / take["file"]), "rb") as wav:
        audio = np.asarray(stereo_pcm(wav.readframes(frames)), dtype=float).T / FULL_SCALE
    if len(audio) != frames:
        raise ValueError("strike too short for EQ comparison")
    audio -= audio[:PRE_ROLL].mean(axis=0)
    audio[:1600] = 0
    return abs(np.fft.rfft(audio, 2 * RATE, axis=0))**2


def compare(active, neutral, band):
    disabled, original = verified_run(active)
    if set(disabled) != {"reverb", "compressor"} or band not in BANDS:
        raise ValueError("expected isolated EQ and a known band")
    edited = verified_capture(neutral, "effect-parameter-test")
    folder = neutral.parents[1]
    if (capture_receipt(folder) != (edited["source_frame_count"], edited["jack_period_frames"])
            or json.loads((folder / "preamp.json").read_text()) != edited["preamp"]):
        raise ValueError("changed recording receipt or preamp settings")
    for key in ("preamp", "jack_period_frames", "source_frame_count"):
        if original[key] != edited[key]:
            raise ValueError("capture settings differ")
    rows = original["samples"]
    pads = [(t["program"], t["layer"], t["pad"]) for t in rows]
    events, meta = plan(pads, disabled, rows[0]["velocity"],
                        round((rows[0]["note_off_frame"] - rows[0]["midi_frame"]) * 1000 / RATE),
                        round(rows[0]["window_frames"] * 1000 / RATE))
    old = tuple(property_message(meta["effect_properties"]))
    edits = {1: 0, 20: 0, band: 0}
    msg = property_message(edits)
    expected = [(x[0], len(msg), *msg) if x[2:] == old else x for x in events]
    recorded = (folder / "events.txt").read_text().splitlines()
    if expected != [tuple(map(int, line.split())) for line in recorded]:
        raise ValueError("unexpected single-band MIDI schedule")
    result = []
    for a, b, take in zip(rows, edited["samples"], meta["takes"], strict=True):
        if (any(b[k] != v for k, v in take.items()) or a["sha256"] == b["sha256"]
                or b["edits"] != {str(k): v for k, v in edits.items()}):
            raise ValueError("mismatched strikes or band edits")
        result.append(dict(program=a["program"], band=band,
                           **estimate(power(active, a), power(neutral, b), band)))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("active", type=Path)
    parser.add_argument("neutral", type=Path)
    parser.add_argument("band", type=int, choices=BANDS)
    args = parser.parse_args()
    print(json.dumps(compare(args.active, args.neutral, args.band), indent=2, allow_nan=False))
