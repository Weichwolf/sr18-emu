#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Inspect user data in an Alesis SR-18 MIDI SysEx backup."""

import argparse
import hashlib
import json
from pathlib import Path

from sound_rom import PATTERN_EVENT, PATTERN_TRACK_COUNT, describe_name, name_key

PREFIX = b"\xf0\x00\x00\x0e\x2d"
PAGE_BYTES = 64
PAGE_DATA_BYTES = 60
KIT_HEADER_BYTES = 16
PADS_PER_LAYER = 12
PADS_PER_KIT = {4: 2 * PADS_PER_LAYER, 5: 1}
USER_PATTERN_TYPE = 2
USER_PATTERN_VERSION = b"\x01"
USER_PATTERN_HEADER_BYTES = 34
USER_TRACK_COUNT_BYTES = 2


def unpack_seven_bit(payload):
    decoded = bytearray()
    for start in range(0, len(payload), 8):
        mask = payload[start]
        low_bytes = payload[start + 1 : start + 8]
        if not low_bytes or mask & ((1 << (7 - len(low_bytes))) - 1):
            raise ValueError("invalid SysEx packing group")
        for index, low in enumerate(low_bytes):
            decoded.append(low | (((mask >> (6 - index)) & 1) << 7))
    return bytes(decoded)


def read_messages(data):
    start = 0
    while start < len(data):
        end = data.find(b"\xf7", start)
        if end < start + len(PREFIX) + 1 or not data.startswith(PREFIX, start):
            raise ValueError(f"invalid SR-18 SysEx frame at byte {start}")
        command = data[start + len(PREFIX)]
        payload = data[start + len(PREFIX) + 1 : end]
        if command >= 128 or any(byte >= 128 for byte in payload):
            raise ValueError(f"invalid MIDI data byte at frame offset {start}")
        yield command, payload
        start = end + 1


def read_versions(payload):
    versions = payload.split(b"\0")
    if len(versions) != 3 or not versions[0] or versions[2]:
        raise ValueError("invalid application and sound ROM versions in backup")
    return versions[0].decode("ascii"), versions[1].decode("ascii").rstrip("\n") or None


def read_uart(lines):
    data = bytearray()
    previous_cycle = 0
    for number, line in enumerate(lines, 1):
        fields = line.split()
        if len(fields) != 2 or not all(field.isdecimal() for field in fields):
            raise ValueError(f"expected a decimal cycle and MIDI byte on line {number}")
        cycle, byte = map(int, fields)
        if not previous_cycle <= cycle < (1 << 64) or not 0 <= byte <= 255:
            raise ValueError(f"invalid cycle or MIDI byte on line {number}")
        previous_cycle = cycle
        if byte < 0xF8:
            data.append(byte)
    return bytes(data)


def read_page(payload, packet_index):
    decoded = unpack_seven_bit(payload)
    if len(decoded) != 6 + PAGE_BYTES:
        raise ValueError(f"invalid size for packet {packet_index}")
    if int.from_bytes(decoded[:2], "little") != packet_index:
        raise ValueError(f"unexpected sequence number for packet {packet_index}")
    if (sum(decoded) & 0xFF) != 0xFF:
        raise ValueError(f"invalid checksum for packet {packet_index}")
    sector = int.from_bytes(decoded[4:6], "little")
    header = int.from_bytes(decoded[6:10], "little")
    file_type = header & 0xF
    slot = (header >> 4) & 0x7F
    page_index = (header >> 11) & 0xFFF
    size = (header >> 23) & 0x3F
    if size == 0 or size > PAGE_DATA_BYTES:
        raise ValueError(f"invalid filesystem page length in packet {packet_index}")
    return (file_type, slot), (page_index, sector, decoded[10 : 10 + size])


def read_pad(data, layer, number, version):
    controls = int.from_bytes(data[10:12], "little", signed=True)
    tune = min(max(controls >> 11, -12), 12)
    assignment_mode = min((controls >> 7) & 0xF, 9)
    if version == 1:
        tune >>= 1
        assignment_mode >>= 1
    filter_frequency, decay, attack, release = data[12:].ljust(4, b"\0")
    return {
        "layer": layer,
        "pad": number,
        "multisample_name": name_key(data[:8]).decode("latin-1"),
        "level": min(data[8] & 0x7F, 99),
        "pan": min(data[9] & 0x7F, 100),
        "attack": min(attack & 0x7F, 99),
        "decay": min(decay & 0x7F, 99),
        "release": min(release & 0x7F, 99),
        "tune": tune,
        "filter_frequency": min(filter_frequency & 0x7F, 99),
        "assignment_mode": assignment_mode,
        "output": data[8] >> 7,
        "mix_eq": data[9] >> 7,
        "effect_send": min(controls & 0x7F, 99),
        "raw_hex": data.hex(),
    }


def read_kit(data, file_type, slot):
    description = f"user kit {slot}, file type {file_type}"
    if len(data) < KIT_HEADER_BYTES:
        raise ValueError(f"incomplete header for {description}")
    version = data[0]
    pad_count, pad_stride = data[2] & 0x3F, data[3]
    if version not in (1, 2, 3) or pad_count != PADS_PER_KIT[file_type]:
        raise ValueError(f"unsupported version or pad count for {description}")
    if not 14 <= pad_stride <= 16 or len(data) != KIT_HEADER_BYTES + pad_count * pad_stride:
        raise ValueError(f"invalid pad record size for {description}")
    pads = []
    for index in range(pad_count):
        layer = "bass" if file_type == 5 else ("drum", "percussion")[index // PADS_PER_LAYER]
        start = KIT_HEADER_BYTES + index * pad_stride
        pads.append(read_pad(data[start : start + pad_stride], layer, index % PADS_PER_LAYER + 1, version))
    return {
        "slot": slot,
        "group": "bass" if file_type == 5 else "drum_percussion",
        **describe_name(data[8:16]),
        "version": version,
        "effects_indices": list(data[4:6]),
        "drum_bass_level": min(data[6], 99) if version == 3 else 99,
        "percussion_level": min(data[7], 99) if version == 3 else 99,
        "header_hex": data[:KIT_HEADER_BYTES].hex(),
        "pads": pads,
    }


def read_user_pattern(data, slot):
    description = f"user pattern {slot}"
    if len(data) < USER_PATTERN_HEADER_BYTES:
        raise ValueError(f"incomplete header for {description}")
    cursor = USER_PATTERN_HEADER_BYTES
    tracks = []
    for number in range(PATTERN_TRACK_COUNT):
        count_end = cursor + USER_TRACK_COUNT_BYTES
        if count_end > len(data):
            raise ValueError(f"incomplete track count for {description}, track {number}")
        count = int.from_bytes(data[cursor:count_end], "little")
        end = count_end + count * PATTERN_EVENT.size
        if end > len(data):
            raise ValueError(f"truncated events for {description}, track {number}")
        events = [
            {"tick": timing >> 2, "tag": timing & 3, "payload_hex": payload.hex()}
            for timing, payload in PATTERN_EVENT.iter_unpack(data[count_end:end])
        ]
        tracks.append({"track": number, "events": events})
        cursor = end
    if cursor != len(data):
        raise ValueError(f"trailing data for {description}")
    return {
        "slot": slot,
        **describe_name(data[10:18]),
        "header_hex": data[:USER_PATTERN_HEADER_BYTES].hex(),
        "tracks": tracks,
    }


def assemble_file(file_type, slot, pages):
    pages.sort()
    description = f"file type {file_type}, slot {slot}"
    if any(index != expected for expected, (index, _, _) in enumerate(pages)):
        raise ValueError(f"missing or duplicate logical page in {description}")
    if any(len(payload) != PAGE_DATA_BYTES for _, _, payload in pages[:-1]):
        raise ValueError(f"short nonfinal page in {description}")
    data = b"".join(payload for _, _, payload in pages)
    if (sum(data) & 0xFF) != 0xFF:
        raise ValueError(f"invalid file checksum for {description}")
    return data[:-1]


def inspect_backup(data):
    messages = list(read_messages(data))
    if len(messages) < 2 or messages[0][0] != 4 or messages[-1][0] != 6:
        raise ValueError("expected backup version header and packet-count trailer")
    application, sound_rom = read_versions(messages[0][1])
    trailer = unpack_seven_bit(messages[-1][1])
    packet_count = len(messages) - 2
    if len(trailer) != 2 or int.from_bytes(trailer, "little") != packet_count:
        raise ValueError("backup packet count does not match the trailer")
    files = {}
    for index, (command, payload) in enumerate(messages[1:-1]):
        if command != 5:
            raise ValueError(f"unexpected command {command} in packet {index}")
        key, page = read_page(payload, index)
        files.setdefault(key, []).append(page)
    inventory = []
    user_kits = []
    user_patterns = []
    for (file_type, slot), pages in sorted(files.items()):
        contents = assemble_file(file_type, slot, pages)
        inventory.append({
            "type": file_type,
            "slot": slot,
            "bytes": len(contents),
            "sectors": [sector for _, sector, _ in pages],
            "sha256": hashlib.sha256(contents).hexdigest(),
        })
        if file_type in PADS_PER_KIT:
            user_kits.append(read_kit(contents, file_type, slot))
        elif file_type == USER_PATTERN_TYPE and contents.startswith(USER_PATTERN_VERSION):
            user_patterns.append(read_user_pattern(contents, slot))
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "application_version": application,
        "sound_rom_version": sound_rom,
        "packet_count": packet_count,
        "files": inventory,
        "user_kits": user_kits,
        "user_patterns": user_patterns,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", type=Path, help="Raw .syx file or timestamped UART log")
    parser.add_argument("--from-uart", action="store_true", help="Read an emulator --midi-out log")
    args = parser.parse_args()
    try:
        if args.from_uart:
            with args.backup.open(encoding="ascii") as lines:
                data = read_uart(lines)
        else:
            data = args.backup.read_bytes()
        result = inspect_backup(data)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{args.backup}: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
