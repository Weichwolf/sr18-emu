# SPDX-License-Identifier: GPL-3.0-only
"""Score calibrated 44.1 kHz stereo signals relative to scheduled Note Off."""

from functools import cache

import numpy as np

from sample_capture import RATE

WINDOWS_MS = (0, 100, 250, 450, 750)
AUDIBLE_POWER = 1e-8  # −80 dBFS


def gate_region(samples, gate):
    """Keep 250 ms of sustain and 750 ms of release at the supplied frame."""
    start = gate - RATE // 4
    end = gate + 3 * RATE // 4
    if start < 0 or end > len(samples):
        raise ValueError("release comparison requires 250 ms before and 750 ms after Note Off")
    region = np.asarray(samples[start:end], dtype=np.float64)
    if region.shape != (RATE, 2) or not np.isfinite(region).all():
        raise ValueError("expected finite stereo samples")
    return region


def release_crossing(region):
    """First sustained −6 dB crossing of a centered 10 ms stereo RMS envelope."""
    gate = RATE // 4
    baseline = np.mean(region[:gate - RATE // 20] ** 2)
    if baseline < AUDIBLE_POWER:
        return None

    centers = np.arange(-40, 101)
    width = RATE // 100
    starts = gate + np.rint(centers * RATE / 1000).astype(int) - width // 2
    power = np.mean(region ** 2, axis=1)
    cumulative = np.concatenate(([0.0], np.cumsum(power)))
    mean_power = (cumulative[starts + width] - cumulative[starts]) / width
    levels = 10 * np.log10(np.maximum(mean_power, 1e-30) / baseline)
    # Reject isolated troughs in low bass notes.
    for i in range(1, len(levels) - 29):
        if levels[i - 1] > -6 and np.all(levels[i:i + 30] <= -6):
            fraction = (levels[i - 1] + 6) / (levels[i - 1] - levels[i])
            return float(centers[i - 1] + fraction)
    return None


def _stereo_errors(reference, rendered, start, end):
    """Report per-channel dB differences where either signal is audible."""
    levels = np.array([np.mean(np.square(signal[start:end], dtype=np.float64), axis=0)
                       for signal in (reference, rendered)])
    if not np.isfinite(levels).all():
        raise ValueError("expected finite release levels")
    db = 10 * np.log10(np.maximum(levels, 1e-30))
    errors = [float(abs(db[0, ch] - db[1, ch])) if levels[:, ch].max() >= AUDIBLE_POWER
              else None for ch in range(2)]
    return errors


def pad_window_errors(reference, rendered, gate):
    """Measure aligned pad audio in 50 ms blocks split at Note Off, including the last partial block."""
    if reference.shape != rendered.shape or reference.ndim != 2 or reference.shape[1] != 2:
        raise ValueError("expected equal lengths of stereo pad audio")
    if not isinstance(gate, (int, np.integer)) or not 0 < gate < len(reference):
        raise ValueError("expected Note Off inside the pad recording")
    width = RATE // 20
    windows = []
    for first, last in ((0, gate), (gate, len(reference))):
        for start in range(first, last, width):
            end = min(start + width, last)
            windows.append({"start_frame": start, "end_frame": end,
                            "error_db": _stereo_errors(reference, rendered, start, end)})
    return windows


@cache
def _octave_geometry(width):
    centers = np.array([63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000])[:, None]
    frequencies = np.fft.rfftfreq(width, 1 / RATE)
    bands = (frequencies >= centers / np.sqrt(2)) & (frequencies < centers * np.sqrt(2))
    taper = np.hanning(width)[:, None]
    # Parseval for the one-sided FFT, corrected for the Hann window's power.
    # DC is outside every band. The top band includes the unpaired Nyquist bin.
    scale = 2 / (width * np.sum(taper ** 2))
    return centers, bands, taper, scale


def _octave_errors(reference, rendered, ranges):
    windows = []
    for start, stop in ranges:
        centers, bands, taper, scale = _octave_geometry(stop - start)
        powers = []
        nyquist_power = []
        for signal in (reference, rendered):
            spectrum = np.fft.rfft(signal[start:stop] * taper, axis=0)
            bins = np.abs(spectrum) ** 2
            powers.append(bands @ bins)
            nyquist_power.append(bins[-1] if (stop - start) % 2 == 0 else 0)
        # Measure the same band in both signals, separately for left and right.
        strongest = powers[0].argmax(axis=0), np.arange(2)
        hardware, firmware = (np.maximum(power[strongest], 1e-30) for power in powers)
        window = {"start_frame": start, "dominant_hz": centers[:, 0][strongest[0]].tolist(),
                  "error_db": np.abs(10 * np.log10(firmware / hardware)).tolist()}
        for label, signal, power, nyquist in zip(
                ("hardware", "firmware"), (reference, rendered), powers, nyquist_power, strict=True):
            samples = signal[start:stop]
            band_power = power[strongest] - 0.5 * bands[strongest[0], -1] * nyquist
            window[label + "_band_dbfs"] = (10 * np.log10(np.maximum(band_power * scale, 1e-30))).tolist()
            rms_power = np.mean(np.square(samples, dtype=np.float64), axis=0)
            window[label + "_rms_dbfs"] = (10 * np.log10(np.maximum(rms_power, 1e-30))).tolist()
        windows.append(window)
    return windows


def _audible_ranges(reference, fixed):
    def audible(first, last):
        return np.any(np.mean(reference[first:last] ** 2, axis=0) >= AUDIBLE_POWER)

    if all(audible(*r) for r in fixed):
        return fixed
    hop = RATE // 200
    stop = fixed[-1][1] // hop * hop
    powers = np.mean(reference[:stop].reshape(-1, hop, 2) ** 2, axis=1)
    heard = np.flatnonzero(np.any(powers >= AUDIBLE_POWER, axis=1))
    if len(heard) < 4:
        return ()
    first, last = int(heard[0]) * hop, (int(heard[-1]) + 1) * hop
    middle = (first + last) // 2
    ranges = ((first, middle), (middle, last))
    return ranges if all(audible(*r) for r in ranges) else ()


def pad_strike_errors(reference, rendered, gate, *, audible_transients=False):
    """Score one aligned stereo strike and optionally compare its audible transient."""
    blocks = pad_window_errors(reference, rendered, gate)
    width = round(0.060 * RATE)
    if len(reference) < 2 * width:
        raise ValueError("expected at least 120 ms of aligned pad audio")
    fixed = ((0, width), (width, 2 * width))
    octaves = _octave_errors(reference, rendered, fixed)
    result = {"note_db": _stereo_errors(reference, rendered, 0, len(reference)),
              "blocks": blocks, "octaves": octaves}
    if audible_transients:
        ranges = _audible_ranges(reference, fixed)
        result["spectral_windows"] = ranges
        result["audible_octaves"] = octaves if ranges == fixed else _octave_errors(reference, rendered, ranges)
    return result


def window_errors(reference, rendered, gate, ranges):
    """Absolute stereo power errors at the original gate, with inaudible channels omitted."""
    if any(signal.ndim != 2 or signal.shape[1] != 2 for signal in (reference, rendered)):
        raise ValueError("expected stereo samples")
    windows = []
    for first, last in ranges:
        start = gate + round(first * RATE / 1000)
        end = gate + round(last * RATE / 1000)
        if start < 0 or end <= start or end > min(len(reference), len(rendered)):
            raise ValueError("incomplete release window")
        errors = _stereo_errors(reference, rendered, start, end)
        windows.append({"start_ms": first, "end_ms": last, "error_db": errors})
    return windows


def compare_release(hardware, firmware, hardware_gate, firmware_gate):
    """Use the caller's calibrated gates without shifting either signal to fit its tail."""
    reference = gate_region(hardware, hardware_gate)
    rendered = gate_region(firmware, firmware_gate)
    windows = window_errors(reference, rendered, RATE // 4, zip(WINDOWS_MS, WINDOWS_MS[1:]))
    return {"hardware_crossing_ms": release_crossing(reference),
            "firmware_crossing_ms": release_crossing(rendered), "windows": windows}


def paired_envelope(short, held, gate):
    """Measure attenuation relative to an attack-aligned longer take of the same note.

    Both inputs must share the same frame origin and gain. The held take
    must sustain through the end of the 100 ms search and confirmation.
    """
    first = gate - RATE // 20
    last = gate + RATE // 8
    if first < 0 or last > min(len(short), len(held)):
        raise ValueError("paired release requires 50 ms before and 125 ms after Note Off")
    pair = np.asarray([short[first:last], held[first:last]], dtype=np.float64)
    if pair.shape != (2, last - first, 2) or not np.isfinite(pair).all():
        raise ValueError("expected finite stereo samples")
    # Reject unrelated takes before looking for divergence near the gate.
    before = pair[:, :RATE // 40]
    power = np.mean(before ** 2, axis=(1, 2))
    result = {"minus_3_ms": None, "crossing_ms": None, "minus_12_ms": None,
              "fall_3_to_12_ms": None}
    if power.min() < AUDIBLE_POWER or np.mean((before[0] - before[1]) ** 2) > .01 * power[1]:
        return result

    centers = np.arange(-RATE // 50, RATE // 10 + 1)
    starts = centers + gate - first - RATE // 1000
    width = 2 * (RATE // 1000) + 1
    prefix = np.pad(np.cumsum(np.mean(pair ** 2, axis=2), axis=1), ((0, 0), (1, 0)))
    released, sustained = (prefix[:, starts + width] - prefix[:, starts]) / width
    for db, field in ((3, "minus_3_ms"), (6, "crossing_ms"), (12, "minus_12_ms")):
        limit = 10 ** (-db / 10)
        # Preserve the existing −6 dB score. Require audible target levels
        # for both additional thresholds used to estimate the fall time.
        floor = AUDIBLE_POWER if db == 6 else AUDIBLE_POWER / limit
        result[field] = _confirmed_crossing(pair, starts + width, centers, released,
                                            sustained, limit, floor)
    early, middle, late = result["minus_3_ms"], result["crossing_ms"], result["minus_12_ms"]
    if None not in (early, middle, late) and early <= middle <= late:
        result["fall_3_to_12_ms"] = late - early
    return result


def _confirmed_crossing(pair, ends, centers, released, sustained, limit, floor):
    below = (sustained >= floor) & (released <= sustained * limit)
    for i in np.flatnonzero(below[1:] & ~below[:-1]) + 1:
        if sustained[i - 1] < floor:
            continue
        # Confirm attenuation over the following 10 ms, including quiet troughs.
        window = slice(ends[i], ends[i] + RATE // 100)
        levels = np.mean(pair[:, window] ** 2, axis=(1, 2))
        if levels[1] >= floor and levels[0] <= levels[1] * limit:
            return float(centers[i] * 1000 / RATE)
    return None


def paired_release_ms(short, held, gate):
    """Return the confirmed −6 dB crossing relative to Note Off."""
    return paired_envelope(short, held, gate)["crossing_ms"]


def measure_paired_release(short, held, gate, held_gate):
    """Align the longer note by attack only and keep the short note's original gate."""
    from match_preset_audio import ALIGNMENT, CLIP_FRAMES, ReferenceAudio

    if min(gate, held_gate) < CLIP_FRAMES + RATE // 20:
        raise ValueError("gate too early for an independent attack alignment")
    for signal in (short, held):
        if signal.ndim != 2 or signal.shape[1] != 2 or len(signal) < CLIP_FRAMES:
            raise ValueError("expected stereo samples with a complete attack")
        if not np.isfinite(signal[:CLIP_FRAMES]).all():
            raise ValueError("expected finite attack samples")
    reference = ReferenceAudio([held[:CLIP_FRAMES]])
    offsets, scores, _, _ = reference.compare(short[:CLIP_FRAMES], fractional=True)
    offset = float(offsets[0])
    report = {"held_offset_frames": offset, "attack_correlation": float(scores[0]),
              "crossing_ms": None, "minus_3_ms": None, "minus_12_ms": None,
              "fall_3_to_12_ms": None}
    if abs(offset) >= ALIGNMENT or scores[0] < .995:
        return report
    end = gate + RATE // 8
    if end + offset > min(held_gate, len(held)):
        raise ValueError("longer take must sustain throughout the release search")
    positions = np.arange(end) + offset
    frames = np.arange(len(held))
    aligned = np.column_stack([np.interp(positions, frames, channel) for channel in held.T])
    report.update(paired_envelope(short, aligned, gate))
    return report


def sustain_lag(first, second, gate):
    """Estimate local stereo lag without changing the alignment used for scoring.

    Use 100 ms ending 25 ms before Note Off. Positive lag means that the
    second path trails the first. Reject maxima at the search boundary.
    """
    width = RATE // 10
    radius = 4 * RATE // 1000
    end = gate - RATE // 40
    start = end - width
    if start < radius or min(len(first), len(second)) < gate:
        raise ValueError("incomplete sustain comparison")
    a = np.asarray(first[start:end], dtype=np.float64)
    b = np.asarray(second[start - radius:end + radius], dtype=np.float64)
    if (a.shape != (width, 2) or b.shape != (width + 2 * radius, 2)
            or not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise ValueError("expected finite stereo samples")
    a = a - a.mean(axis=0)
    energy = np.sum(a ** 2, axis=0)

    def sums(data):
        prefix = np.pad(data.cumsum(axis=0), ((1, 0), (0, 0)))
        return prefix[width:] - prefix[:-width]

    energies = sums(b ** 2) - sums(b) ** 2 / width
    if min(energy.min(), energies.min()) < width * AUDIBLE_POWER:
        return None
    products = np.column_stack([np.correlate(y, x, "valid") for x, y in zip(a.T, b.T)])
    scores = (products / np.sqrt(energy * energies)).min(axis=1)
    best = int(np.argmax(scores))
    if best in (0, len(scores) - 1):
        return None
    return {"lag_frames": best - radius, "aligned_correlation": float(scores[radius]),
            "peak_correlation": float(scores[best])}


def compare_gate_controls(first, second, first_held, second_held, gate, held_gate):
    """Compare attack-aligned short takes against their respective longer controls.

    Both paths use the same gate lengths. Only the controls may move.
    Negative crossing deltas mean the second path attenuates earlier.
    """
    crossings = [measure_paired_release(signal, held, gate, held_gate)
                 for signal, held in ((first, first_held), (second, second_held))]
    a, b = (item["crossing_ms"] for item in crossings)
    first_fall, second_fall = (item["fall_3_to_12_ms"] for item in crossings)
    windows = window_errors(first, second, gate, ((-50, -10), (0, 50), (50, 100)))
    return {"takes": crossings, "crossing_delta_ms": None if a is None or b is None else b - a,
            "sustain_lag": sustain_lag(first, second, gate),
            "fall_delta_ms": (None if None in (first_fall, second_fall)
                              else second_fall - first_fall),
            "windows": windows}


def compare_gate_repeats(first, second, held, gate, held_gate):
    """Compare two attack-aligned short takes against a shared longer control."""
    return compare_gate_controls(first, second, held, held, gate, held_gate)


def first_sport_difference(short_trace, held_trace, gate_cycle):
    """Locate the first changed SPORT0 word near the final MIDI Note Off byte.

    Supply two decode_trace results. Require 5 ms of identical output before
    the gate and search the next 10 ms, before resampling or attack alignment.
    """
    from render_sport import CORE_RATE, WORD_CYCLES

    start, short, _ = short_trace
    other_start, held, _ = held_trace
    if start != other_start:
        raise ValueError("SPORT0 traces have different origins")
    # Bound the interval using the first word at or after each cycle.
    def word(cycle):
        return -((start - cycle) // WORD_CYCLES)

    first = word(gate_cycle - CORE_RATE // 200)
    gate = word(gate_cycle)
    end = word(gate_cycle + CORE_RATE // 100)
    if first < 0 or end > min(short.size, held.size):
        raise ValueError("incomplete SPORT0 gate interval")
    changes = np.flatnonzero(short.reshape(-1)[first:end] != held.reshape(-1)[first:end])
    if not len(changes):
        return None
    index = first + int(changes[0])
    if index < gate:
        raise ValueError("SPORT0 traces differ before Note Off")
    return {"frame": index // 2, "slot": index % 2,
            "delay_cycles": start + index * WORD_CYCLES - gate_cycle}
