# SPDX-License-Identifier: GPL-3.0-only
"""Set PCM endpoints to zero while retaining a loop's period."""

import numpy as np


def fade_to_zero(edge, span):
    if not np.any(edge[0]):
        return
    if span and np.any((np.sign(edge[0]) * np.sign(edge[1])) > 0):
        weights = (1 - np.cos(np.linspace(0, np.pi, span + 1))) / 2
        edge[:span + 1] = np.rint(edge[:span + 1] * weights[:, None])
    edge[0] = 0


def loop_shift(samples, loop, search, *, match_entry=False):
    period = len(samples) - loop
    offsets = np.arange(-min(loop, search), min(period - 2, search) + 1)
    starts = loop + offsets
    ends = np.where(offsets > 0, starts, len(samples) + offsets)
    # A forward cut uses the preceding frames of the same period, including
    # the old final frame if the new seam is one frame into the loop.
    before = samples[ends - 1].astype(np.int32)
    earlier = samples[np.where((offsets == 1), len(samples) - 1, ends - 2)].astype(np.int32)
    after = samples[starts].astype(np.int32)
    later = samples[starts + 1].astype(np.int32)
    rising = (before <= 0) & (after >= 0) & (earlier <= before) & (after <= later)
    falling = (before >= 0) & (after <= 0) & (earlier >= before) & (after >= later)
    if match_entry:
        # The loop start and final sample will both be zero. The incoming
        # samples on the first traversal and on a wrap can be different.
        incoming = samples[np.maximum(starts - 1, 0)]
        rising &= (incoming < 0) & (earlier < 0) & (later > 0)
        falling &= (incoming > 0) & (earlier > 0) & (later < 0)
        rising[starts < 2] = False
        falling[starts < 2] = False
    unmatched = np.count_nonzero(~(rising | falling), axis=1)
    # Favor a matched cut in the already recorded interval. Compare the
    # local value and slope residuals on both channels at that shared cut.
    slope = ((before - earlier) + (later - after)) / 2
    residual = np.max(np.abs(after - before - slope), axis=1)
    level = np.max(np.maximum(np.abs(before), np.abs(after)), axis=1)
    forward_match = (offsets > 0) & (unmatched == 0)
    order = np.lexsort((np.abs(offsets), residual + level, forward_match, unmatched))
    best = order[0]
    return int(offsets[best]), unmatched[best] == 0


def smooth_old_wrap(samples, split, span):
    if not span:
        return
    left, right = samples[split - 1:split + 1].astype(np.float64)
    slope = ((left - samples[split - 2]) + (samples[split + 1] - right)) / 2
    correction = (right - left - slope) / 2
    weights = ((1 + np.cos(np.linspace(0, np.pi, span + 1))) / 2)[:, None]
    before = samples[split - span - 1:split][::-1]
    after = samples[split:split + span + 1]
    before[:] = np.clip(np.rint(before + weights * correction), -32768, 32767)
    after[:] = np.clip(np.rint(after - weights * correction), -32768, 32767)


def zero_crossings(planes, frames, channels, rate, loop, *, match_entry=False):
    """Return planar PCM16 with exact zero endpoints and a phase-matched loop."""
    samples = np.frombuffer(planes, dtype="<i2").reshape(channels, frames).T.copy()
    # Keep changes at an ordinary head or tail within 0.125 ms.
    fade = max(1, round(rate / 8000))
    if loop is None and frames <= 2:
        padding = (int(np.any(samples[0])), int(np.any(samples[-1])))
        samples = np.pad(samples, (padding, (0, 0)))
    if loop is not None:
        period = frames - loop
        if period < 3 and np.any(samples[loop:]):
            raise ValueError("a non-silent zero-crossing loop needs at least three frames")
        matched = False
        if period >= 3:
            shift, matched = loop_shift(samples, loop, max(1, round(rate * 0.008)),
                                        match_entry=match_entry)
            if not matched:
                shift, matched = loop_shift(samples, loop, max(1, round(rate * 0.016)),
                                            match_entry=match_entry)
            if match_entry and not matched:
                raise ValueError("no common zero crossing for loop entry and wrap")
            if shift > 0:
                samples = np.concatenate((samples, samples[loop:loop + shift]))
                smooth_old_wrap(samples, frames, min(fade, shift - 1, period - 2))
            elif shift < 0:
                samples = samples[:frames + shift]
            loop += shift
        seam_fade = 0 if matched else min(fade, max(0, (period - 2) // 2))
        fade_to_zero(samples[loop:], seam_fade)
        fade_to_zero(samples[::-1], seam_fade)
    else:
        fade_to_zero(samples[::-1], min(fade, (len(samples) - 1) // 2))
    fade_to_zero(samples, min(fade, (len(samples) - 1) // 2))
    if match_entry:
        if loop is None or loop < 1 or len(samples) - loop < 3:
            raise ValueError("matched entry requires a loop with a lead-in")
        direction = np.sign(samples[loop + 1])
        if (np.any(direction == 0) or np.any(np.sign(samples[loop - 1]) != -direction)
                or np.any(np.sign(samples[-2]) != -direction)):
            raise ValueError("packed loop entry and wrap differ in phase")
    return len(samples), samples.T.astype("<i2", copy=False).tobytes(), loop
