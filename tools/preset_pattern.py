#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Convert a copied SR-18 User pattern to a sound ROM preset descriptor."""

import argparse
import json
from pathlib import Path

from build_sound_rom import name_bytes
from inspect_backup import inspect_backup, read_uart
from sound_rom import PATTERN_HEADER_BYTES, PATTERN_METER, PATTERN_METER_OFFSET

# The native importer pairs each track with a part and variation at 0xff8078a4.
PRESET_TRACK_ORDER = (0, 1, 2, 3, 4, 8, 5, 6, 7, 9, 10, 11)


def preset_pattern(pattern, drum_program, bass_program):
    source = bytes.fromhex(pattern["header_hex"])
    if source[22]:
        raise ValueError("the Preset importer has no verified field for User transpose")

    name_bytes(pattern["name"])
    tempo = int.from_bytes(source[4:6], "little")
    if tempo * 10 > 0xffff:
        raise ValueError("User tempo does not fit the Preset header")
    beats, beat_unit, bars = source[1:4]
    header = bytearray(PATTERN_HEADER_BYTES)
    PATTERN_METER.pack_into(header, PATTERN_METER_OFFSET, tempo * 10, beats, beat_unit, bars)
    header[0x1c:0x25] = name_bytes(drum_program).ljust(9, b"\0")
    header[0x25:0x2e] = name_bytes(bass_program).ljust(9, b"\0")

    tracks = []
    for index in PRESET_TRACK_ORDER:
        events = pattern["tracks"][index]["events"]
        if any(event["tag"] != 1 for event in events):
            raise ValueError(f"User track {index} has events with an unverified Preset encoding")
        notes = [{"tick": event["tick"], "payload_hex": event["payload_hex"]} for event in events]
        tracks.append({"header_word": 0, "events": notes})
    return {"name": pattern["name"], "header_hex": header.hex(), "tracks": tracks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path)
    parser.add_argument("slot", type=int, help="User pattern slot in the backup")
    parser.add_argument("drum_program", help="Drum/percussion program name in the ROM plan")
    parser.add_argument("bass_program", help="Bass program name in the ROM plan")
    parser.add_argument("--from-uart", action="store_true", help="Read an emulator --midi-out log")
    args = parser.parse_args()
    try:
        if args.from_uart:
            with args.backup.open(encoding="ascii") as lines:
                data = read_uart(lines)
        else:
            data = args.backup.read_bytes()
        patterns = inspect_backup(data)["user_patterns"]
        source = next((pattern for pattern in patterns if pattern["slot"] == args.slot), None)
        if source is None:
            raise ValueError(f"no version-1 User pattern in slot {args.slot}")
        descriptor = preset_pattern(source, args.drum_program, args.bass_program)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{args.backup}: {error}\n")
    print(json.dumps(descriptor, indent=2))


if __name__ == "__main__":
    main()
