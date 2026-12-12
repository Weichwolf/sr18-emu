# SPDX-License-Identifier: GPL-3.0-only
"""Score calibrated 44.1 kHz stereo signals relative to scheduled Note Off."""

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


def paired_release_ms(short, held, gate):
    """Measure −6 dB relative to an attack-aligned longer take of the same note.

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
    if power.min() < AUDIBLE_POWER or np.mean((before[0] - before[1]) ** 2) > .01 * power[1]:
        return None

    centers = np.arange(-RATE // 50, RATE // 10 + 1)
    starts = centers + gate - first - RATE // 1000
    width = 2 * (RATE // 1000) + 1
    prefix = np.pad(np.cumsum(np.mean(pair ** 2, axis=2), axis=1), ((0, 0), (1, 0)))
    released, sustained = (prefix[:, starts + width] - prefix[:, starts]) / width
    limit = 10 ** (-6 / 10)
    below = (sustained >= AUDIBLE_POWER) & (released <= sustained * limit)
    for i in np.flatnonzero(below[1:] & ~below[:-1]) + 1:
        if sustained[i - 1] < AUDIBLE_POWER:
            continue
        # Confirm attenuation over the following 10 ms, including quiet troughs.
        window = slice(starts[i] + width, starts[i] + width + RATE // 100)
        levels = np.mean(pair[:, window] ** 2, axis=(1, 2))
        if levels[1] >= AUDIBLE_POWER and levels[0] <= levels[1] * limit:
            return float(centers[i] * 1000 / RATE)
    return None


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
              "crossing_ms": None}
    if abs(offset) >= ALIGNMENT or scores[0] < .995:
        return report
    end = gate + RATE // 8
    if end + offset > min(held_gate, len(held)):
        raise ValueError("longer take must sustain throughout the release search")
    positions = np.arange(end) + offset
    frames = np.arange(len(held))
    aligned = np.column_stack([np.interp(positions, frames, channel) for channel in held.T])
    report["crossing_ms"] = paired_release_ms(short, aligned, gate)
    return report


def compare_gate_controls(first, second, first_held, second_held, gate, held_gate):
    """Compare attack-aligned short takes against their respective longer controls.

    Both paths use the same gate lengths. Only the controls may move.
    Negative crossing deltas mean the second path attenuates earlier.
    """
    crossings = [measure_paired_release(signal, held, gate, held_gate)
                 for signal, held in ((first, first_held), (second, second_held))]
    a, b = (item["crossing_ms"] for item in crossings)
    windows = window_errors(first, second, gate, ((-50, -10), (0, 50), (50, 100)))
    return {"takes": crossings, "crossing_delta_ms": None if a is None or b is None else b - a,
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
