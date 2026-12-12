#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Plan factory and adjacent decay measurements for one SR-18 drum or percussion layer."""

import argparse
from pathlib import Path

from preset_capture import acquisition
from sample_capture import RATE, pad_selection, property_message, write_plan

VELOCITIES = (64, 96)


def plan(program, centers, *, layer="drum", radius=1):
    if layer not in ("drum", "percussion"):
        raise ValueError("expected a drum or percussion layer")
    if type(radius) is not int or not 1 <= radius <= 97:
        raise ValueError("expected a decay search radius from 1 through 97")
    if not 0 <= program <= 99 or not centers or any(not 1 <= c <= 98 for c in centers.values()):
        raise ValueError("expected one factory kit and decay centers between 1 and 98")
    original, meta = acquisition([program], {"drum": 10, "percussion": 10}, sorted(centers), [], VELOCITIES, 1, 2450,
                                 650, 0, [layer], bypass_effects=True, pad_gate_ms=950)
    # Keep the program selection, effects bypass and restoration from the standard plan.
    events = [event for event in original if event[0] < meta["takes"][0]["midi_frame"]]
    takes = []
    offset = 0
    for pad, center in sorted(centers.items()):
        group = [take for take in meta["takes"] if take["pad"] == pad]
        start = group[0]["midi_frame"]
        end = group[-1]["midi_frame"] + group[-1]["window_frames"]
        for code in [None, *range(max(1, center - radius), min(99, center + radius + 1))]:
            if code is not None:
                offset += end - start + RATE * 4 // 10
                for lead, properties in [(300, pad_selection(layer, pad)), (200, {44: code})]:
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
    parser.add_argument("--layer", choices=("drum", "percussion"), default="drum")
    parser.add_argument("--radius", type=int, default=1, help="Codes to each side of the center, clipped to 1–98")
    args = parser.parse_args()
    if len(dict(args.pad)) != len(args.pad):
        parser.error("duplicate pad")
    try:
        events, meta = plan(args.program, dict(args.pad), layer=args.layer, radius=args.radius)
        write_plan(args.output, events, meta, 10, 0, meta["program_change_channels"])
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
