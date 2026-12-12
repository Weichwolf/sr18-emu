#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Generate synchronized MIDI acquisition events for SR-18 multisample indices."""

import argparse
from itertools import product
import json
from pathlib import Path
import struct

RATE = 44100
SYSEX_HEADER = bytes.fromhex("f0 00 00 0e 2d 07")
SYSEX_END = 0xF7
PROPERTY_INTEGER = 2
PROGRAM_BANK = 37
PROGRAM_PAD = 38
PROGRAM_SOUND = 39
LAYERS = {"drum": 0, "percussion": 1, "bass": 2}
DRY_PAD_PROPERTIES = {
    40: 72,  # Level with headroom for hard strikes.
    41: 50,  # Center pan.
    42: 0,   # No program transpose.
    43: 0,   # Minimum attack.
    44: 0,   # Sustain while the note is held.
    46: 99,  # Highest filter setting.
    48: 0,   # Main output pair.
    49: 0,   # Reverb send.
    50: 0,   # Pad EQ/compressor routing.
}
DRY_EFFECT_PROPERTIES = {1: 0, 20: 0, 26: 0}  # Reverb, compressor and EQ enables.


def property_message(fields):
    """Encode one property batch within the capture runner's MIDI packet size."""
    if not 1 <= len(fields) <= 11:
        raise ValueError("expected 1–11 integer properties per MIDI packet")
    payload = bytearray(SYSEX_HEADER)
    for key, value in fields.items():
        if not 1 <= key <= 127 or not -32768 <= value <= 32767:
            raise ValueError("expected a property ID 1–127 and a signed 16-bit value")
        payload.extend((PROPERTY_INTEGER, key, value & 0x7F, (value >> 7) & 0x7F, (value >> 14) & 3))
    payload.append(SYSEX_END)
    return bytes(payload)


def pad_selection(layer, pad):
    if layer not in LAYERS or not 1 <= pad <= 12:
        raise ValueError("expected a layer and pad 1–12")
    return {PROGRAM_BANK: LAYERS[layer], PROGRAM_PAD: pad - 1}


def sound_message(layer, pad, index):
    if not 0 <= index < 1500:
        raise ValueError("expected a firmware multisample index 0–1499")
    return property_message(pad_selection(layer, pad) | {PROGRAM_SOUND: index})


def dry_pad_properties(layer, *, tune=0):
    if type(tune) is not int or not -12 <= tune <= 12 or (tune and layer not in ("drum", "percussion")):
        raise ValueError("dry tuning requires drum or percussion pads and -12 to +12 semitones")
    properties = DRY_PAD_PROPERTIES.copy()
    properties[42] = tune
    if layer == "bass":
        properties[45] = 0  # Minimum release for the held-tone capture.
    return properties


def preset_events(channel, preset):
    if not 1 <= channel <= 16 or not 0 <= preset <= 127:
        raise ValueError("expected MIDI channel 1–16 and bank-zero program 0–127")
    controller = 0xB0 + channel - 1
    return bytes((controller, 0, 0)), bytes((controller, 32, 0)), bytes((0xC0 + channel - 1, preset))


def preset_schedule(channel, preset, other_channels=()):
    messages = [
        message
        for route in dict.fromkeys((channel, *other_channels))
        for message in preset_events(route, preset)
    ]
    return [(index * 8, message) for index, message in enumerate(messages)]


def restore_midi(channel, kit, other_channels=()):
    """Build the factory kit reload for use when the capture timeline is interrupted."""
    alternate = 0 if kit else 10
    schedule = preset_schedule(channel, alternate, other_channels)
    schedule.extend((300 + delay, message) for delay, message in preset_schedule(channel, kit, other_channels))
    # At the MIDI file's default tempo, 125 ticks per quarter note gives 4 ms per tick.
    previous = 0
    track = bytearray()
    for time_ms, message in schedule:
        track.extend(bytes([(time_ms - previous) // 4]) + message)
        previous = time_ms
    track += b"\x19\xff\x2f\x00"
    return b"MThd" + struct.pack(">IHHH", 6, 0, 1, 125) + b"MTrk" + struct.pack(">I", len(track)) + track


def acquisition(indices, layer, pad, channel, note, kit, velocities, window_ms, gate_ms,
                *, profile="stock", repeats=1):
    if not 0 <= note <= 127 or not velocities or any(not 1 <= v <= 127 for v in velocities):
        raise ValueError("expected MIDI note 0–127 and velocities 1–127")
    gates_ms = (gate_ms,) if isinstance(gate_ms, int) else tuple(gate_ms)
    if not gates_ms or any(not 0 < gate < window_ms for gate in gates_ms):
        raise ValueError("capture window must extend beyond each positive note length")
    if not indices:
        raise ValueError("expected at least one firmware multisample index")
    if not 0 <= kit <= 99:
        raise ValueError("expected factory kit 0–99")
    if profile not in ("stock", "dry") or repeats < 1:
        raise ValueError("expected a stock or dry profile and at least one repeat")
    dry = profile == "dry"
    pad_properties = dry_pad_properties(layer) if dry else {}
    effect_properties = DRY_EFFECT_PROPERTIES if dry else {}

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
        if dry:
            emit(time_ms + 90, property_message(pad_properties))
            emit(time_ms + 190, property_message(effect_properties))
        time_ms += 420 if dry else 100
        for velocity in velocities:
            for repeat, gate in product(range(1, repeats + 1), gates_ms):
                frame = emit(time_ms, bytes((0x90 + channel - 1, note, velocity)))
                off_frame = emit(time_ms + gate, bytes((0x80 + channel - 1, note, 0)))
                takes.append({
                    "requested_multisample_index": index, "layer": layer, "pad": pad, "kit": kit,
                    "channel": channel, "note": note, "velocity": velocity, "repeat": repeat,
                    "midi_frame": frame, "note_off_frame": off_frame,
                    "window_frames": (window_ms * RATE) // 1000,
                })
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
        "profile": profile,
        "pad_properties": pad_properties,
        "effect_properties": effect_properties,
        "takes": takes,
    }


def write_plan(output, events, plan, channel, kit, other_channels=()):
    output.mkdir()
    (output / "events.txt").write_text(
        "".join(" ".join(map(str, event)) + "\n" for event in events), encoding="utf-8",
    )
    (output / "capture-plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    (output / "restore.mid").write_bytes(restore_midi(channel, kit, other_channels))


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
    parser.add_argument("--profile", choices=("stock", "dry"), default="stock")
    parser.add_argument("--repeats", type=int, default=1, help="Record this many takes at each velocity")
    parser.add_argument("--gate-ms", type=int, action="append", help="Specify each note length in order")
    parser.add_argument("--window-ms", type=int, default=4400)
    args = parser.parse_args()
    try:
        events, plan = acquisition(args.indices, args.layer, args.pad, args.channel, args.note,
                                   args.kit, args.velocity or [80], args.window_ms, args.gate_ms or [500],
                                   profile=args.profile, repeats=args.repeats)
        write_plan(args.output, events, plan, args.channel, args.kit)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{len(plan['takes'])} takes at {RATE} Hz, {plan['seconds']} seconds, {len(events)} MIDI events")


if __name__ == "__main__":
    main()
