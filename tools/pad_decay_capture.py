#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Plan factory and adjacent decay measurements for one SR-18 drum kit."""

import argparse
from pathlib import Path

from preset_capture import acquisition
from sample_capture import RATE, pad_selection, property_message, write_plan

VELOCITIES = (64, 96)


def plan(program, centers):
    if not 0 <= program <= 99 or not centers or any(not 1 <= c <= 98 for c in centers.values()):
        raise ValueError("expected one factory kit and decay centers between 1 and 98")
    original, meta = acquisition([program], {"drum": 10}, sorted(centers), [], VELOCITIES, 1, 2450,
                                 650, 0, ["drum"], bypass_effects=True, pad_gate_ms=950)
    # Keep the program selection, effects bypass and restoration from the standard plan.
    events = [event for event in original if event[0] < meta["takes"][0]["midi_frame"]]
    takes = []
    offset = 0
    for pad, center in sorted(centers.items()):
        group = [take for take in meta["takes"] if take["pad"] == pad]
        start = group[0]["midi_frame"]
        end = group[-1]["midi_frame"] + group[-1]["window_frames"]
        for code in [None, *range(max(1, center - 1), min(99, center + 2))]:
            if code is not None:
                offset += end - start + RATE * 4 // 10
                for lead, properties in [(300, pad_selection("drum", pad)), (200, {44: code})]:
                    message = property_message(properties)
                    events.append((start + offset - lead * RATE // 1000, len(message), *message))
            for take in group:
                takes.append(dict(take, test_decay=code, midi_frame=take["midi_frame"] + offset,
                                  note_off_frame=take["note_off_frame"] + offset))
            events.extend((f + offset, *data) for f, *data in original if start <= f < end)
    events.extend((f + offset, *data) for f, *data in original if f >= end)
    meta.update(takes=takes, seconds=(events[-1][0] + 2 * RATE - 1) // RATE, profile="preset-decay-test")
    return events, meta


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("program", type=int)
    parser.add_argument("--pad", metavar=("NUMBER", "CENTER"), type=int, nargs=2, action="append", required=True)
    args = parser.parse_args()
    if len(dict(args.pad)) != len(args.pad):
        parser.error("duplicate drum pad")
    try:
        events, meta = plan(args.program, dict(args.pad))
        write_plan(args.output, events, meta, 10, 0, meta["program_change_channels"])
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
