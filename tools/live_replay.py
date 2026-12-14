#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Generate the DarkKit2 and Rock14 live qualification replay."""

import argparse
from pathlib import Path

from sample_capture import RATE, preset_schedule, property_message

CORE_RATE = 400_000_000
BOOT_CYCLES = 2 * CORE_RATE
DIN_BYTE_CYCLES = CORE_RATE * 10 // 31_250
STOP_CYCLE = 5_400_000_000

# Milliseconds from bank selection, MIDI channel, note, velocity, gate length in ms.
STRIKES = (
    (640, 10, 36, 26, 70),
    (1150, 10, 38, 121, 90),
    (1680, 10, 44, 55, 130),
    (2240, 10, 63, 110, 160),
    (2820, 1, 48, 30, 220),
    (3310, 1, 54, 118, 200),
    (3860, 10, 36, 127, 120),
    (3865, 10, 38, 100, 120),
    (3870, 10, 51, 99, 120),
    (3876, 1, 52, 85, 160),
    (4310, 10, 36, 100, 120),
    (4440, 10, 38, 100, 100),
)


def schedule():
    events = [(120, property_message({60: 1}))]
    for start, program in ((550, 13), (5650, 67)):
        events.extend((start + offset, message)
                      for offset, message in preset_schedule(10, program, (1,)))
        for offset, channel, note, velocity, gate in STRIKES:
            attack = start + offset
            events.append((attack, bytes((0x90 + channel - 1, note, velocity))))
            events.append((attack + gate, bytes((0x80 + channel - 1, note, 0))))
    return sorted(events, key=lambda event: event[0])


def write_replay(output):
    events = schedule()
    jack = []
    uart = []
    for milliseconds, message in events:
        frame = (milliseconds * RATE + 500) // 1000
        jack.append(" ".join(map(str, (frame, len(message), *message))))
        cycle = BOOT_CYCLES + milliseconds * (CORE_RATE // 1000)
        uart.extend(f"{cycle + offset * DIN_BYTE_CYCLES} {byte}"
                    for offset, byte in enumerate(message, start=1))
    output.mkdir(parents=True, exist_ok=False)
    (output / "jack-events.txt").write_text("\n".join(jack) + "\n", encoding="ascii")
    (output / "uart-events.txt").write_text("\n".join(uart) + "\n", encoding="ascii")
    return len(events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New replay directory")
    args = parser.parse_args()
    try:
        count = write_replay(args.output)
    except OSError as error:
        parser.error(str(error))
    print(f"{count} MIDI events at {RATE} Hz, offline stop cycle {STOP_CYCLE}")


if __name__ == "__main__":
    main()
