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

DENSE_VOICES = (
    ((10, 36), (10, 42), (10, 47), (1, 48)),
    ((10, 38), (10, 44), (10, 51), (1, 55)),
)


def dense_strikes():
    for step in range(150):
        attack = 640 + 24 * step
        for voice, (channel, note) in enumerate(DENSE_VOICES[step % len(DENSE_VOICES)]):
            velocity = 67 + (step * 11 + voice * 17) % 61
            yield attack, channel, note, velocity, 45


def schedule(dense=False):
    events = [(120, property_message({60: 1}))]
    for start, program in ((550, 13), (5650, 67)):
        events.extend((start + offset, message)
                      for offset, message in preset_schedule(10, program, (1,)))
        strikes = dense_strikes() if dense else STRIKES
        for offset, channel, note, velocity, gate in strikes:
            attack = start + offset
            events.append((attack, bytes((0x90 + channel - 1, note, velocity))))
            events.append((attack + gate, bytes((0x80 + channel - 1, note, 0))))
    return sorted(events, key=lambda event: event[0])


def write_replay(output, dense=False):
    events = schedule(dense)
    jack = []
    uart = []
    next_byte = BOOT_CYCLES
    for milliseconds, message in events:
        frame = (milliseconds * RATE + 500) // 1000
        jack.append(" ".join(map(str, (frame, len(message), *message))))
        first_byte = BOOT_CYCLES + milliseconds * (CORE_RATE // 1000) + DIN_BYTE_CYCLES
        next_byte = max(first_byte, next_byte)
        for byte in message:
            uart.append(f"{next_byte} {byte}")
            next_byte += DIN_BYTE_CYCLES
    output.mkdir(parents=True, exist_ok=False)
    (output / "jack-events.txt").write_text("\n".join(jack) + "\n", encoding="ascii")
    (output / "uart-events.txt").write_text("\n".join(uart) + "\n", encoding="ascii")
    return len(events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New replay directory")
    parser.add_argument("--dense", action="store_true",
                        help="Sustained overlapping drum and bass strikes in both kits")
    args = parser.parse_args()
    try:
        count = write_replay(args.output, args.dense)
    except OSError as error:
        parser.error(str(error))
    print(f"{count} MIDI events at {RATE} Hz, offline stop cycle {STOP_CYCLE}")


if __name__ == "__main__":
    main()
