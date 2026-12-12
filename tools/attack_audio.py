# SPDX-License-Identifier: GPL-3.0-only
"""Measure onset and 10–90% rise on complete stereo captures at 44.1 kHz.

Adapted from MyWS test/qualification/compare_pcm.py (230d610).
"""

import math

import numpy as np

from sample_capture import RATE


def audible_capture(samples):
    """Apply the causal second-order 20 Hz Butterworth high-pass before slicing."""
    samples = np.asarray(samples, dtype=np.float64)
    if samples.ndim != 2 or samples.shape[1] != 2 or not len(samples) or not np.isfinite(samples).all():
        raise ValueError("expected a finite stereo capture")
    # Evaluate the biquad response on a padded FFT grid. Half a second of
    # zeros puts circular wraparound below double precision at this cutoff.
    size = 1 << (len(samples) + RATE // 2 - 1).bit_length()
    z = np.exp(-2j * np.pi * np.fft.rfftfreq(size))
    k = math.tan(math.pi * 20 / RATE)
    scale = 1 / (1 + math.sqrt(2) * k + k * k)
    response = scale * (1 - z)**2 / (
        1 + 2 * (k * k - 1) * scale * z + (1 - math.sqrt(2) * k + k * k) * scale * z**2)
    result = np.empty_like(samples)
    for target, source in zip(result.T, samples.T, strict=True):
        target[:] = np.fft.irfft(np.fft.rfft(source, size) * response, size)[:len(samples)]
    return result


def moving_rms(samples, width):
    power = np.mean(np.square(samples, dtype=np.float64), axis=1)
    cumulative = np.concatenate(([0.0], np.cumsum(power)))
    return np.sqrt(np.maximum(0.0, (cumulative[width:] - cumulative[:-width]) / width))


def rise_ms(envelope):
    peak = np.max(envelope)
    if peak < 2e-6:
        raise ValueError("no measurable rise")

    def crossing(level):
        index = int(np.argmax(envelope >= level))
        if not index:
            return 0.0
        left, right = envelope[index - 1:index + 1]
        return index - 1 + (level - left) / (right - left)

    return float((crossing(peak * .90) - crossing(peak * .10)) * 1000 / RATE)


def measure_attack(samples, audible, expected):
    """Use the scheduled Note On frame, without onset realignment or delay compensation."""
    if samples.shape != audible.shape or samples.ndim != 2 or samples.shape[1] != 2:
        raise ValueError("expected matching raw and filtered stereo captures")
    if expected < RATE // 50 or expected + RATE // 3 > len(samples):
        raise ValueError("incomplete onset window")
    region = slice(expected - RATE // 500, expected + RATE // 3)
    background = samples[expected - RATE // 50:region.start]
    if not all(np.isfinite(block).all() for block in (background, samples[region], audible[region])):
        raise ValueError("non-finite onset window")
    floor = np.sqrt(np.mean(np.square(background, dtype=np.float64)))
    short = moving_rms(samples[region], RATE // 1000)
    long = moving_rms(samples[region], RATE // 100)
    threshold = max(1e-7, 4 * floor, .01 * np.max(long))
    settling = RATE // 2000
    counts = np.convolve((short >= threshold).astype(np.int32), np.ones(settling, dtype=np.int32), "valid")
    hits = np.flatnonzero(counts == settling)
    if not len(hits):
        raise ValueError("no sustained onset above the pre-note floor")
    onset = int(hits[0]) - RATE // 500 + (RATE // 1000) // 2
    result = dict(onset_ms=onset * 1000 / RATE, rise_ms=rise_ms(moving_rms(audible[region], RATE // 100)),
                  unfiltered_rise_ms=rise_ms(long))
    # The first 10 ms window in the MyWS search starts only 2 ms before
    # the event. A fast response can already exceed 10% in that window.
    # Retain the original readings and measure an equal span around each
    # detected attack as a separate diagnostic, with a full window of lead.
    start = expected + onset - RATE // 100
    stop = expected + onset + RATE // 3
    if stop > len(samples):
        raise ValueError("incomplete onset-relative rise window")
    for key, signal in (("relative_rise_ms", audible), ("relative_unfiltered_rise_ms", samples)):
        envelope = moving_rms(signal[start:stop], RATE // 100)
        if not np.isfinite(envelope).all() or envelope[0] >= 0.10 * np.max(envelope):
            raise ValueError("unresolved start of onset-relative rise")
        result[key] = rise_ms(envelope)
    return result
