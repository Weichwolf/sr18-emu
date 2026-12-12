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
    r"max render: (\d+) us; preparation periods: (\d+)"
)


def analyze(audio, events, log):
    """Measure JACK graph time. Never fill missing periods with synthetic samples."""
    matches = SUMMARY.findall(log)
    if len(matches) != 1 or log.count("JACK live at 44100 Hz / 64 frames:") != 1:
        raise ValueError("expected one complete 44.1 kHz / 64-frame emulator log")
    first, periods, xruns, missing, received, dropped, over, maximum, prepared = map(int, matches[0])
    if len(audio) != PERIODS or not np.isfinite(audio["pcm"]).all():
        raise ValueError("expected a complete finite stereo capture")
    expected = [(5056 + i * 3000, 240) for i in range(4)]
    for offset in range(PERIOD):
        note = 21056 + offset * 22017
        expected.extend(((note, 153), (note + 17200, 137)))
    if len(events) != len(expected):
        raise ValueError("expected four setup messages and 64 note pairs")
    starts = (audio["start"].astype(np.int64) - first) % WRAP
    if starts[0] >= periods * PERIOD or np.any(np.diff(starts) < PERIOD):
        raise ValueError("capture starts outside the session or has unordered timestamps")
    gaps = int(np.count_nonzero(np.diff(starts) != PERIOD))
    frames = (starts[:, None] + np.arange(PERIOD)).ravel()
    levels = np.max(np.abs(audio["pcm"]), axis=2).ravel()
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
        before, begin, end = np.searchsorted(frames, [at - RATE // 200, at, at + RATE // 10])
        delay = None
        if (end - begin == RATE // 10 and begin - before == RATE // 200
                and np.all(levels[before:begin] < THRESHOLD)):
            active = np.flatnonzero(levels[begin:end] >= THRESHOLD)
            if len(active):
                delay = int(frames[begin + active[0]] - at)
        hits.append(delay)
    detected = [v for v in hits if v is not None]
    p99 = float(np.quantile(detected, .99) * 1000 / RATE) if len(detected) == PERIOD else None
    passed = (p99 is not None and p99 <= 5 and received == len(expected)
              and not any((gaps, discontinuities, xruns, missing, dropped, prepared))
              and frames[-1] < periods * PERIOD)
    return dict(offset_probe_passed=passed, detected=len(detected), latency_frames=hits,
                p99_ms=p99, timestamp_gaps=gaps, schedule_errors=discontinuities,
                xruns=xruns, missing_periods=missing, received=received, dropped=dropped,
                over_budget=over, max_render_us=maximum, preparation_periods=prepared)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    try:
        filename = folder / "capture.bin"
        if filename.stat().st_size != BLOCK.itemsize * PERIODS:
            raise ValueError("unexpected capture size")
        events = [tuple(map(int, line.split())) for line in (folder / "events.tsv").read_text().splitlines()]
        result = analyze(np.fromfile(filename, dtype=BLOCK), events, (folder / "emulator.log").read_text())
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return int(not result["offset_probe_passed"])


if __name__ == "__main__":
    raise SystemExit(main())
