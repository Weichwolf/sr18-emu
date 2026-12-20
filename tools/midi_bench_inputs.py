#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Generate deterministic SR-18 scores for offline and CoreMIDI load tests."""

import argparse
import hashlib
import json
from pathlib import Path
import struct

from live_replay import schedule
from sample_capture import preset_schedule, property_message

PPQN = 500  # At the default 120 BPM one tick is one millisecond.


def vlq(value):
    encoded = [value & 127]
    while value > 127:
        value >>= 7
        encoded.insert(0, (value & 127) | 128)
    return bytes(encoded)


def track(end, events):
    previous = 0
    data = bytearray()
    for tick, message in sorted(events, key=lambda event: event[0]):
        data.extend(vlq(tick - previous))
        if message[0] == 0xF0:
            data.extend(bytes((0xF0,)) + vlq(len(message) - 1) + message[1:])
        else:
            data.extend(message)
        previous = tick
    data.extend(vlq(end - previous) + b"\xff\x2f\x00")
    return b"MTrk" + struct.pack(">I", len(data)) + data


def write_case(output, name, end, events):
    conductor = track(end, [(0, b"\xff\x51\x03\x07\xa1\x20")])
    score = b"MThd" + struct.pack(">IHHH", 6, 1, 2, PPQN) + conductor + track(end, events)
    path = output / f"{name}.mid"
    path.write_bytes(score)
    return {
        "file": path.name,
        "duration_ms": end,
        "messages": len(events),
        "note_on_events": sum(msg[0] & 0xF0 == 0x90 for _, msg in events),
        "sha256": hashlib.sha256(score).hexdigest(),
    }


def smoke():
    return [
        (100, property_message({60: 1})),
        (108, b"\xc9\x0d"),
        (200, b"\x99\x24\x40"),
        (202, b"\x90\x28\x40"),
        (400, b"\x89\x24\x00"),
        (402, b"\x80\x28\x00"),
    ]


def dense():
    events = [(100, property_message({60: 1}))]
    events.extend((200 + offset, message)
                  for offset, message in preset_schedule(10, 13, (1,)))
    events.extend((3100 + offset, message)
                  for offset, message in preset_schedule(10, 67, (1,)))
    drums = (36, 38, 42, 44, 49, 51, 57, 63)
    for step in range(160):
        tick = 500 + step * 31
        for offset in range(3):
            note = drums[(step + 3 * offset) % len(drums)]
            velocity = 64 + (step * 7 + offset * 17) % 64
            start = tick + offset * 4
            events.extend(((start, bytes((0x99, note, velocity))),
                           (start + 90, bytes((0x89, note, 0)))))
        if step % 4 == 0:
            note = 40 + (step // 4) % 12
            events.extend(((tick + 12, bytes((0x90, note, 88))),
                           (tick + 120, bytes((0x80, note, 0)))))
    return events


def latency():
    events = smoke()[:2]
    for strike in range(24):
        start = 650 + strike * 400
        events.extend(((start, b"\x99\x2a\x60"), (start + 80, b"\x89\x2a\x00")))
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    cases = [
        write_case(args.output, "smoke", 1100, smoke()),
        write_case(args.output, "two-kit", 11500, schedule()),
        write_case(args.output, "dense-midi-six", 6000, dense()),
        write_case(args.output, "latency-hi-hat", 10300, latency()),
    ]
    (args.output / "manifest.json").write_text(json.dumps({"cases": cases}, indent=2) + "\n",
                                              encoding="utf-8")


if __name__ == "__main__":
    main()
