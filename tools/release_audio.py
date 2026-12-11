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


def compare_release(hardware, firmware, hardware_gate, firmware_gate):
    """Use the caller's calibrated gates without shifting either signal to fit its tail."""
    reference = gate_region(hardware, hardware_gate)
    rendered = gate_region(firmware, firmware_gate)
    windows = []
    for first, last in zip(WINDOWS_MS, WINDOWS_MS[1:]):
        start = RATE // 4 + round(first * RATE / 1000)
        end = RATE // 4 + round(last * RATE / 1000)
        levels = np.array([np.mean(signal[start:end] ** 2, axis=0)
                           for signal in (reference, rendered)])
        db = 10 * np.log10(np.maximum(levels, 1e-30))
        errors = [float(abs(db[0, ch] - db[1, ch])) if levels[:, ch].max() >= AUDIBLE_POWER
                  else None for ch in range(2)]
        windows.append({"start_ms": first, "end_ms": last, "error_db": errors})
    return {"hardware_crossing_ms": release_crossing(reference),
            "firmware_crossing_ms": release_crossing(rendered), "windows": windows}
