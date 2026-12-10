#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Plan isolated stock-kit captures using the SR-18 factory MIDI note map."""

import argparse
from pathlib import Path

from sample_capture import RATE, preset_events, write_plan

# Alesis SR-18 reference manual, page 46, in panel-pad order.
PAD_NOTES = {
    "drum": (36, 38, 37, 42, 44, 46, 48, 47, 41, 49, 51, 53),
    "percussion": (60, 61, 63, 64, 62, 75, 67, 68, 65, 66, 69, 80),
}


def acquisition(programs, channels, pads, bass_notes, velocities, repeats, window_ms,
                bass_gate_ms, restore, layers):
    if not programs or any(not 0 <= program <= 127 for program in programs):
        raise ValueError("expected bank-zero MIDI programs from 0 through 127")
    if any(not 1 <= channel <= 16 for channel in channels.values()):
        raise ValueError("expected MIDI channels from 1 through 16")
    if any(not 1 <= pad <= 12 for pad in pads):
        raise ValueError("expected pad numbers from 1 through 12")
    if any(not 0 <= note <= 127 for note in bass_notes):
        raise ValueError("expected bass notes from 0 through 127")
    if repeats < 1 or any(not 1 <= velocity <= 127 for velocity in velocities):
        raise ValueError("expected velocities from 1 through 127 and at least one repeat")
    if not 0 <= restore <= 99:
        raise ValueError("expected a restore preset from 0 through 99")
    targets = []
    for layer in layers:
        if layer == "bass":
            targets.extend((layer, None, note, bass_gate_ms) for note in bass_notes)
        else:
            targets.extend((layer, pad, PAD_NOTES[layer][pad - 1], 250) for pad in pads)
    if not targets or not velocities or any(not 0 < gate <= window_ms - 750 for _, _, _, gate in targets):
        raise ValueError("capture window must retain 750 ms after every note-off")

    events = []
    takes = []

    def emit(ms, data):
        frame = ms * RATE // 1000
        events.append((frame, len(data), *data))
        return frame

    def select(ms, program):
        for delay, message in zip((0, 8, 16), preset_events(channels["drum"], program), strict=True):
            emit(ms + delay, message)

    time_ms = 1000
    for program in programs:
        select(time_ms, program)
        time_ms += 450
        for layer, pad, note, gate in targets:
            channel = channels[layer]
            for velocity in velocities:
                for repeat in range(1, repeats + 1):
                    on = emit(time_ms, bytes((0x90 + channel - 1, note, velocity)))
                    off = emit(time_ms + gate, bytes((0x80 + channel - 1, note, 0)))
                    takes.append({
                        "program": program, "layer": layer, "pad": pad, "channel": channel,
                        "note": note, "velocity": velocity, "repeat": repeat, "midi_frame": on,
                        "note_off_frame": off, "window_frames": window_ms * RATE // 1000,
                    })
                    time_ms += window_ms + 100
    select(time_ms, 0 if restore else 10)
    select(time_ms + 300, restore)
    return events, {
        "sample_rate_hz": RATE, "inputs": [5, 6], "seconds": (time_ms + 1999) // 1000,
        "kit": restore, "profile": "stock", "programs": programs, "takes": takes,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New local capture directory")
    parser.add_argument("programs", type=int, nargs="+", help="Bank-zero MIDI program numbers")
    parser.add_argument("--layer", choices=(*PAD_NOTES, "bass"), action="append")
    parser.add_argument("--pad", type=int, action="append", help="Limit the selected drum and percussion pads")
    parser.add_argument("--bass-note", type=int, action="append")
    parser.add_argument("--velocity", type=int, action="append")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--window-ms", type=int, default=2500)
    parser.add_argument("--bass-gate-ms", type=int, default=650)
    parser.add_argument("--drum-channel", type=int, default=10, help="Also used for kit selection")
    parser.add_argument("--percussion-channel", type=int, default=10)
    parser.add_argument("--bass-channel", type=int, default=1)
    parser.add_argument("--restore", type=int, default=0, help="Factory preset to reload after the capture")
    args = parser.parse_args()
    channels = {"drum": args.drum_channel, "percussion": args.percussion_channel, "bass": args.bass_channel}
    try:
        events, plan = acquisition(
            args.programs, channels, args.pad or range(1, 13), args.bass_note or [43, 52, 60],
            args.velocity or [48, 80, 112], args.repeats, args.window_ms, args.bass_gate_ms,
            args.restore, args.layer or list(channels),
        )
        write_plan(args.output, events, plan, args.drum_channel, args.restore)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{len(plan['takes'])} stock takes at {RATE} Hz, {plan['seconds']} seconds, {len(events)} MIDI events")


if __name__ == "__main__":
    main()
