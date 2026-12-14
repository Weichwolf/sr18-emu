#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Validate a 64-offset JACK probe against the emulator's own session counters."""
import argparse
import json
from pathlib import Path
import re

import numpy as np

RATE = 44100
PERIOD = 64
PERIODS = 23000
WRAP = 1 << 32
BLOCK = np.dtype([("start", "<u4"), ("pcm", "<f4", (PERIOD, 2))])
THRESHOLD = 1e-4  # -80 dBFS
SUMMARY = re.compile(
    r"JACK first frame: (\d+); periods: (\d+); XRuns: (\d+); missing audio periods: (\d+); "
    r"MIDI events: (\d+); dropped MIDI events: (\d+); over-budget renders: (\d+); "
    r"max render: (\d+) us; preparation periods: (\d+)(?:; frame discontinuities: (\d+))?$",
    re.M,
)


def onset(frames, levels, at):
    before, begin, end = np.searchsorted(frames, [at - RATE // 200, at, at + RATE // 10])
    if (end - begin == RATE // 10 and begin - before == RATE // 200
            and np.all(levels[before:begin] < THRESHOLD)):
        active = np.flatnonzero(levels[begin:end] >= THRESHOLD)
        if len(active):
            return int(frames[begin + active[0]] - at)
    return None


def percentile(hits):
    if len(hits) != PERIOD or None in hits:
        return None
    return float(np.quantile(hits, .99) * 1000 / RATE)


def captured_onset(starts, levels, at):
    """Measure only windows backed by contiguous, unrepeated capture periods."""
    before = at - RATE // 200
    end = at + RATE // 10
    first_block = np.searchsorted(starts, before - PERIOD + 1)
    last_block = np.searchsorted(starts, end)
    window = starts[first_block:last_block]
    if np.any(np.diff(window) != PERIOD):
        return None
    frames = (window[:, None] + np.arange(PERIOD)).ravel()
    return onset(frames, levels[first_block:last_block].ravel(), at)


def compare_reference(audio, starts, reference, notes, hits):
    """Keep the reference on the emulator clock, including its initial silent block."""
    if (reference.shape != (int(starts[-1]) + PERIOD, 2) or reference.dtype != np.dtype("<f4")
            or not np.isfinite(reference).all() or np.any(starts % PERIOD)):
        raise ValueError("expected aligned finite stereo reference through the last captured period")
    expected = reference.reshape(-1, PERIOD, 2)[starts // PERIOD]
    unequal = np.any(expected.view("<u4") != audio["pcm"].view("<u4"), axis=(1, 2))
    silent = unequal & np.all(audio["pcm"] == 0, axis=(1, 2))
    frames = np.arange(len(reference))
    levels = np.max(np.abs(reference), axis=1)
    delays = [onset(frames, levels, note) for note in notes]
    delta = [None if a is None or b is None else a - b
             for a, b in zip(hits, delays, strict=True)]
    lost = []
    for offset, (note, delay) in enumerate(zip(notes, delays, strict=True)):
        if delay is None:
            continue
        start = (note + delay) // PERIOD * PERIOD
        index = np.searchsorted(starts, start)
        if index < len(starts) and starts[index] == start and silent[index]:
            lost.append(offset)
    return dict(latency_frames=delays, p99_ms=percentile(delays),
                live_minus_reference_frames=delta, silent_onset_offsets=lost,
                differing_periods=int(unequal.sum()), silent_differences=int(silent.sum()))


def analyze(audio, events, log, reference=None):
    """Measure JACK graph time. Never fill missing periods with synthetic samples."""
    matches = SUMMARY.findall(log)
    if len(matches) != 1 or log.count("JACK live at 44100 Hz / 64 frames:") != 1:
        raise ValueError("expected one complete 44.1 kHz / 64-frame emulator log")
    first, periods, xruns, missing, received, dropped, over, maximum, prepared, jumps = (
        int(value or 0) for value in matches[0]
    )
    uart = re.findall(r"^JACK MIDI timing: (din|packets); dropped UART bytes: (\d+)$", log, re.M)
    if log.count("JACK MIDI timing:") != len(uart) or len(uart) > 1:
        raise ValueError("invalid UART counters")
    if not 0 < len(audio) <= PERIODS or not np.isfinite(audio["pcm"]).all():
        raise ValueError("invalid stereo capture")
    expected = [(5056 + i * 3000, 240) for i in range(4)]
    for offset in range(PERIOD):
        note = 21056 + offset * 22017
        expected.extend(((note, 153), (note + 17200, 137)))
    if len(events) != len(expected):
        raise ValueError("expected four setup messages and 64 note pairs")
    starts = (audio["start"].astype(np.int64) - first) % WRAP
    if starts[0] >= periods * PERIOD or np.any(np.diff(starts) < 0):
        raise ValueError("capture starts outside the session or has unordered timestamps")
    gaps = int(np.count_nonzero(np.diff(starts) != PERIOD))
    levels = np.max(np.abs(audio["pcm"]), axis=2)
    notes = []
    hits = []
    discontinuities = 0
    origin = (events[0][0] - first - expected[0][0]) % WRAP
    for (stamp, offset, status), (relative, code) in zip(events, expected, strict=True):
        at = (stamp - first) % WRAP
        if not 0 <= stamp < WRAP or (offset, status) != (relative % PERIOD, code):
            raise ValueError("incorrect message or frame offset")
        if at != origin + relative or at % PERIOD != offset:
            discontinuities += 1
        if status != 153:
            continue
        notes.append(at)
        hits.append(captured_onset(starts, levels, at))
    detected = [v for v in hits if v is not None]
    p99 = percentile(hits)
    extra = {}
    if uart:
        extra.update(midi_timing=uart[0][0], dropped_uart_bytes=int(uart[0][1]))
    if reference is not None:
        extra["reference"] = compare_reference(audio, starts, reference, notes, hits)
    passed = (len(audio) == PERIODS and p99 is not None and p99 <= 5 and received == len(expected)
              and not any((gaps, discontinuities, xruns, missing, dropped, prepared, jumps))
              and not extra.get("dropped_uart_bytes") and starts[-1] + PERIOD <= periods * PERIOD
              and (reference is None or extra["reference"]["differing_periods"] == 0))
    return dict(offset_probe_passed=passed, detected=len(detected), latency_frames=hits,
                captured_periods=len(audio),
                p99_ms=p99, timestamp_gaps=gaps, schedule_errors=discontinuities,
                xruns=xruns, frame_discontinuities=jumps, missing_periods=missing,
                received=received, dropped=dropped,
                over_budget=over, max_render_us=maximum, preparation_periods=prepared, **extra)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--reference", type=Path, help="reference.f32 from sr18-jack-reference --profile")
    args = parser.parse_args()
    folder = args.directory
    try:
        filename = folder / "capture.bin"
        size = filename.stat().st_size
        if size == 0 or size % BLOCK.itemsize or size > BLOCK.itemsize * PERIODS:
            raise ValueError("unexpected capture size")
        events = [tuple(map(int, line.split())) for line in (folder / "events.tsv").read_text().splitlines()]
        reference = None
        if args.reference is not None:
            if args.reference.stat().st_size % 8:
                raise ValueError("incomplete stereo frame")
            reference = np.fromfile(args.reference, dtype="<f4").reshape(-1, 2)
        result = analyze(np.fromfile(filename, dtype=BLOCK), events,
                         (folder / "emulator.log").read_text(), reference)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return int(not result["offset_probe_passed"])


if __name__ == "__main__":
    raise SystemExit(main())
