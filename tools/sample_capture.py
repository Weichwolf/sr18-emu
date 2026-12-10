#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Generate synchronized MIDI acquisition events for SR-18 multisample indices."""

import argparse
import json
from pathlib import Path

RATE = 44100
SYSEX_HEADER = bytes.fromhex("f0 00 00 0e 2d 07")
SYSEX_END = 0xF7
PROPERTY_INTEGER = 2
PROGRAM_BANK = 37
PROGRAM_PAD = 38
PROGRAM_SOUND = 39
LAYERS = {"drum": 0, "percussion": 1, "bass": 2}


def sound_message(layer, pad, index):
    if layer not in LAYERS or not 1 <= pad <= 12 or not 0 <= index < 1500:
        raise ValueError("expected a layer, pad 1–12 and firmware multisample index 0–1499")
    fields = ((PROGRAM_BANK, LAYERS[layer]), (PROGRAM_PAD, pad - 1), (PROGRAM_SOUND, index))
    payload = bytearray(SYSEX_HEADER)
    for key, value in fields:
        payload.extend((PROPERTY_INTEGER, key, value & 0x7F, (value >> 7) & 0x7F, 0))
    payload.append(SYSEX_END)
    return bytes(payload)


def preset_events(channel, preset):
    if not 1 <= channel <= 16 or not 0 <= preset <= 99:
        raise ValueError("expected MIDI channel 1–16 and factory kit 0–99")
    controller = 0xB0 + channel - 1
    return bytes((controller, 0, 0)), bytes((controller, 32, 0)), bytes((0xC0 + channel - 1, preset))


def acquisition(indices, layer, pad, channel, note, kit, velocities, window_ms, gate_ms):
    if not 0 <= note <= 127 or not velocities or any(not 1 <= v <= 127 for v in velocities):
        raise ValueError("expected MIDI note 0–127 and velocities 1–127")
    if gate_ms < 1 or window_ms <= gate_ms:
        raise ValueError("capture window must extend beyond the note-off")
    if not indices:
        raise ValueError("expected at least one firmware multisample index")

    events = []
    takes = []

    def emit(ms, data):
        frame = (ms * RATE + 500) // 1000
        events.append((frame, len(data), *data))
        return frame

    def preset(ms, number):
        for delay, message in zip((0, 8, 16), preset_events(channel, number)):
            emit(ms + delay, message)

    preset(500, kit)
    time_ms = 1000
    for index in indices:
        emit(time_ms, sound_message(layer, pad, index))
        time_ms += 100
        for velocity in velocities:
            frame = emit(time_ms, bytes((0x90 + channel - 1, note, velocity)))
            off_frame = emit(time_ms + gate_ms, bytes((0x80 + channel - 1, note, 0)))
            takes.append(
                {
                    "requested_multisample_index": index,
                    "layer": layer,
                    "pad": pad,
                    "kit": kit,
                    "channel": channel,
                    "note": note,
                    "velocity": velocity,
                    "midi_frame": frame,
                    "note_off_frame": off_frame,
                    "window_frames": (window_ms * RATE) // 1000,
                }
            )
            time_ms += window_ms + 100

    alternate = 0 if kit else 10
    preset(time_ms, alternate)
    preset(time_ms + 300, kit)
    seconds = (time_ms + 1999) // 1000
    return events, {
        "sample_rate_hz": RATE,
        "inputs": [5, 6],
        "seconds": seconds,
        "kit": kit,
        "takes": takes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New local capture directory")
    parser.add_argument("indices", type=int, nargs="+", help="Absolute firmware multisample indices")
    parser.add_argument("--layer", choices=LAYERS, default="drum")
    parser.add_argument("--pad", type=int, default=1)
    parser.add_argument("--channel", type=int, default=10)
    parser.add_argument("--note", type=int, default=36)
    parser.add_argument("--kit", type=int, default=0)
    parser.add_argument("--velocity", type=int, action="append", help="Specify each velocity in order")
    parser.add_argument("--gate-ms", type=int, default=500)
    parser.add_argument("--window-ms", type=int, default=4400)
    args = parser.parse_args()
    try:
        events, plan = acquisition(args.indices, args.layer, args.pad, args.channel, args.note,
                                   args.kit, args.velocity or [80], args.window_ms, args.gate_ms)
        args.output.mkdir()
        (args.output / "events.txt").write_text(
            "".join(" ".join(map(str, event)) + "\n" for event in events), encoding="utf-8",
        )
        (args.output / "capture-plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{len(plan['takes'])} takes at {RATE} Hz, {plan['seconds']} seconds, {len(events)} MIDI events")


if __name__ == "__main__":
    main()
