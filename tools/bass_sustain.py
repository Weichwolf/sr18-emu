#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Measure whether dry bass presets sustain the same waveform at a fixed gain."""

import argparse
from itertools import combinations
import json
from pathlib import Path
import wave

import numpy as np

from attack_audio import audible_capture
from capture_audio import FULL_SCALE, PRE_ROLL, RATE, WINDOW, stereo_pcm
from match_preset_audio import ALIGNMENT, FLOOR, ReferenceAudio, load_attack
from program_coverage import verify_capture


def detuned_partials(single, pair, frequency):
    """Estimate two offsets relative to a dry root from shared harmonics.

    Use equal-length mono sustain intervals, excluding attacks and releases.
    Each row is a hypothesis to verify in playback. Require two comparably
    loud, resolved peaks instead of treating a Hann sidelobe as a voice.
    """
    signals = np.asarray([single, pair], dtype=float)
    if (signals.ndim != 2 or signals.shape[1] < RATE or not np.isfinite(signals).all()
            or not 35 <= frequency <= 1000):
        raise ValueError("expected at least one second of matched mono audio and a bass frequency")
    width = signals.shape[1]
    size = 1 << (4 * width - 1).bit_length()
    window = np.hanning(width)
    spectra = np.abs(np.fft.rfft((signals - signals.mean(axis=1, keepdims=True)) * window, n=size))
    spectra *= np.sqrt(2) / window.sum()

    def peaks(spectrum, center, count):
        # Allow about 34 cents either side of each predicted harmonic.
        indices = np.arange(round(center * .98 * size / RATE), round(center * 1.02 * size / RATE))
        left, middle, right = (spectrum[indices + i] for i in (-1, 0, 1))
        maxima = indices[(left < middle) & (middle > right) & (middle >= FLOOR)]
        if len(maxima) < count:
            return None
        top = maxima[spectrum[maxima] >= spectrum[maxima].max() / 2]
        if len(top) != count:
            return None
        a, b, c = (np.log(np.maximum(spectrum[top + i], 1e-30)) for i in (-1, 0, 1))
        return np.sort((top + .5 * (a - c) / (a - 2 * b + c)) * RATE / size)

    rows = []
    for harmonic in range(1, 6):
        anchor = peaks(spectra[0], frequency * harmonic, 1)
        voices = peaks(spectra[1], frequency * harmonic, 2)
        if anchor is None or voices is None or not voices[0] < anchor[0] < voices[1]:
            continue
        if voices[1] - voices[0] < 4 * RATE / width:
            continue
        rows.append(dict(harmonic=harmonic, single_hz=float(anchor[0]), pair_hz=voices.tolist(),
                         offsets_cents=(1200 * np.log2(voices / anchor[0])).tolist()))
    return rows


def fit_detuned_mix(single, pair, offsets_cents, shift, *, first, stop):
    """Fit two gains on a held interval using the measured attack alignment.

    The shift is in pair frames before transposition. Do not extrapolate
    the single voice beyond the captured interval or normalize the gains.
    """
    source, target = (np.asarray(signal, dtype=float) for signal in (single, pair))
    offsets = np.asarray(offsets_cents, dtype=float)
    if (any(s.ndim != 1 or not np.isfinite(s).all() for s in (source, target))
            or offsets.shape != (2,) or not -100 <= offsets[0] < 0 < offsets[1] <= 100
            or not np.isfinite(shift) or type(first) is not int or type(stop) is not int
            or not 0 <= first < stop <= len(target) or stop - first < WINDOW):
        raise ValueError("expected a held mono interval and two opposite pitch offsets")
    positions = (np.arange(first, stop)[:, None] + shift) * 2 ** (offsets / 1200)
    if positions.min() < 0 or positions.max() > len(source) - 1:
        raise ValueError("incomplete source for detuned pair")
    voices = np.interp(positions, np.arange(len(source)), source)
    observed = target[first:stop]
    gains, _, rank, _ = np.linalg.lstsq(voices, observed, rcond=None)
    fitted = voices @ gains
    if rank != 2 or min(observed.std(), fitted.std(), *voices.std(axis=0)) < FLOOR:
        raise ValueError("inaudible or unresolved detuned voices")
    return dict(gains=gains.tolist(), correlation=float(np.corrcoef(observed, fitted)[0, 1]))


def compare_partials(reference, rendered, gate, *, minimum_hz=35, co_dominant_db=None):
    """Track the strongest sustained partial in each signal up to Note Off.

    Inputs are onset-aligned stereo floats at 44.1 kHz. This measures the
    dominant partial, which may differ from the fundamental. A change of
    harmonic must remain visible even if the original peak still exists.
    Use 20 Hz for a separate comparison including low bass fundamentals.
    With a co-dominant tolerance, compare all near-equal peaks in
    frequency order and report unmatched sets explicitly.
    """
    if not isinstance(minimum_hz, (int, float)) or not 20 <= minimum_hz <= 35:
        raise ValueError("expected a lower frequency bound from 20 to 35 Hz")
    if co_dominant_db is not None and (not np.isfinite(co_dominant_db) or co_dominant_db < 0):
        raise ValueError("expected a finite, nonnegative co-dominant tolerance")
    start, width = RATE // 4, 11 * RATE // 20
    if not isinstance(gate, (int, np.integer)) or gate < start + width:
        raise ValueError("need at least 800 ms before Note Off")
    pair = []
    for samples in (reference, rendered):
        held = np.asarray(samples[:gate], dtype=float)
        if held.shape != (gate, 2) or not np.isfinite(held).all():
            raise ValueError("expected finite stereo audio through Note Off")
        pair.append(held)
    channel = int(np.argmax(np.mean(pair[0][start:] ** 2, axis=0)))
    size = 1 << (4 * width - 1).bit_length()
    window = np.hanning(width)
    frequencies = np.fft.rfftfreq(size, 1 / RATE)
    band = np.flatnonzero((frequencies >= minimum_hz) & (frequencies <= 4000))

    def peaks(samples):
        signal = samples - samples.mean()
        spectrum = np.abs(np.fft.rfft(window * signal, n=size))
        index = band[np.argmax(spectrum[band])]
        # Convert the Hann-windowed one-sided amplitude to sinusoidal RMS.
        if np.sqrt(2) * spectrum[index] / window.sum() < FLOOR:
            raise ValueError("inaudible sustained partial")
        indices = [index]
        if co_dominant_db is not None:
            if not (spectrum[index - 1] < spectrum[index] and spectrum[index + 1] < spectrum[index]):
                raise ValueError("unresolved sustained peak")
            minimum = max(FLOOR * window.sum() / np.sqrt(2),
                          spectrum[index] * 10 ** (-co_dominant_db / 20))
            maxima = (spectrum[band - 1] < spectrum[band]) & (spectrum[band + 1] < spectrum[band])
            indices = band[maxima & (spectrum[band] >= minimum)]
        found = []
        for i in indices:
            a, b, c = np.log(np.maximum(spectrum[i - 1:i + 2], 1e-30))
            if not (a < b and c < b):
                raise ValueError("unresolved sustained peak")
            found.append(float((i + .5 * (a - c) / (a - 2 * b + c)) * RATE / size))
        return found

    starts = list(range(start, gate - width + 1, width))
    if starts[-1] != gate - width:
        starts.append(gate - width)
    rows = []
    for first in starts:
        a, b = (peaks(samples[first:first + width, channel]) for samples in pair)
        if len(a) != len(b):
            rows.append(dict(start_frame=first, channel=channel, reference_hz=a, rendered_hz=b,
                             error_cents=None))
            continue
        for ref, measured in zip(a, b, strict=True):
            rows.append(dict(start_frame=first, channel=channel, reference_hz=ref, rendered_hz=measured,
                             error_cents=float(1200 * np.log2(measured / ref))))
    return rows


def compare_windows(first, second, gain_db):
    """Use one attack gain for both channels and all complete 50 ms windows."""
    count = min(len(first), len(second)) // WINDOW
    if count < 4 or not np.isfinite(gain_db):
        raise ValueError("need a measurable attack and at least 200 ms of held audio")
    channels = []
    for signal in (first, second):
        if signal.ndim != 2 or signal.shape[1] != 2:
            raise ValueError("expected stereo audio")
        channels.append(signal[:count * WINDOW].reshape(count, WINDOW, 2))
    a, b = channels
    power_a = np.mean(a * a, axis=1)
    power_b = np.mean(b * b, axis=1)
    if not np.all(np.isfinite([power_a, power_b])) or min(power_a.min(), power_b.min()) < FLOOR**2:
        raise ValueError("cannot verify sustain through a silent or invalid window")
    correlation = np.mean(a * b, axis=1) / np.sqrt(power_a * power_b)
    error = np.abs(10 * np.log10(power_b / power_a) - gain_db)
    return dict(windows=count, min_correlation=float(correlation.min()),
                worst_correlation_ms=50 * int(correlation.argmin() // 2),
                max_gain_error_db=float(error.max()), worst_gain_ms=50 * int(error.argmax() // 2))


def compare_takes(path, first, second):
    if (first["program"] == second["program"] or first["sha256"] == second["sha256"]
            or any(t["layer"] != "bass" or not t["usable"] for t in (first, second))
            or any(first[k] != second[k] for k in ("note", "velocity"))):
        raise ValueError("expected separate bass programs at the same note and velocity")
    (a, start_a), (b, start_b) = [load_attack(path, take) for take in (first, second)]
    offsets, early, late, gain = ReferenceAudio([a]).compare(b, fractional=True)
    offset = float(offsets[0])
    if not (abs(offset) < ALIGNMENT and early[0] >= .995 and late[0] >= .995):
        raise ValueError("unresolved attack alignment")

    def held(take, start):
        # Exclude the last 50 ms before scheduled Note Off on both paths.
        stop = PRE_ROLL + take["note_off_frame"] - take["midi_frame"] - WINDOW
        with wave.open(str(path.parent / take["file"]), "rb") as wav:
            signal = np.asarray(stereo_pcm(wav.readframes(take["frames"])), dtype=float).T / FULL_SCALE
        if not 0 <= start < stop <= len(signal):
            raise ValueError("insufficient held audio")
        samples = audible_capture(signal)
        positions = np.arange(int(stop - start)) + start
        return np.column_stack([np.interp(positions, np.arange(len(samples)), ch) for ch in samples.T])

    metrics = compare_windows(held(first, start_a + offset), held(second, start_b), float(gain[0]))
    return dict(metrics, programs=[first["program"], second["program"]], note=first["note"],
                velocity=first["velocity"], offset_frames=offset, gain_db=float(gain[0]),
                sha256=[first["sha256"], second["sha256"]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("coverage", type=Path, help="program_coverage.py report for the capture ROM")
    parser.add_argument("capture", type=Path)
    parser.add_argument("--program", type=int, action="append", required=True)
    args = parser.parse_args()
    try:
        programs = set(args.program)
        if len(programs) < 2:
            raise ValueError("select at least two programs")
        report = json.loads(args.coverage.read_text())
        receipt = verify_capture(args.capture, report)
        if receipt["profile"] != "preset-dry":
            raise ValueError("expected dry preset capture")
        path = Path(receipt["manifest"])
        takes = [t for t in json.loads(path.read_text())["samples"]
                 if t["layer"] == "bass" and t["program"] in programs]
        rows = [compare_takes(path, a, b) for a, b in combinations(takes, 2)
                if a["program"] != b["program"] and (a["note"], a["velocity"]) == (b["note"], b["velocity"])]
        if {p for row in rows for p in row["programs"]} != programs:
            raise ValueError("each selected program needs a matching bass take")
        print(json.dumps(rows, indent=2, allow_nan=False))
    except (ValueError, KeyError, OSError, TypeError, EOFError, wave.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
