#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Read the three SR-18 v1.02 effect page lists and check authored Alesis ROM records."""

import argparse
import json
from pathlib import Path

from firmware import IGNORE, ZERO_FILL, parse_loader
from sample_capture import PROPERTY_INTEGER, SYSEX_END, SYSEX_HEADER
from sound_rom import EFFECT_RECORD_BYTES

EDITORS = 0x401D38
GROUPS = ("reverb", "compressor", "eq")


def directory(stream):
    # Properties cross from L1 data to SDRAM in the middle of the reverb pages.
    blocks = [block for block in parse_loader(stream) if not block.flags & IGNORE]

    def byte(address):
        for block in reversed(blocks):
            offset = address - block.address
            if 0 <= offset < block.size:
                if block.flags & ZERO_FILL:
                    break
                return stream[block.payload_offset + offset]
        raise ValueError(f"missing initialized effect data at {address:#x}")

    def word(address):
        if address % 4:
            raise ValueError("unaligned effect directory pointer")
        return sum(byte(address + i) << (8 * i) for i in range(4))

    def text(address):
        raw = bytearray()
        for i in range(64):
            value = byte(address + i)
            if value == 0:
                return raw.decode("ascii")
            raw.append(value)
        raise ValueError("unterminated effect name")

    result = {}
    expected = 1
    for index, group in enumerate(GROUPS):
        editor = word(EDITORS + 4 * index)
        pages, count = word(editor + 8), word(editor + 12)
        if 5 * count + len(SYSEX_HEADER) + 1 != EFFECT_RECORD_BYTES[group][0]:
            raise ValueError(f"unexpected {group} page count")
        entries = []
        for slot in range(count):
            page = word(pages + 4 * slot)
            widget = word(page + 12)
            prop = word(widget + 4)
            handler, name, number = word(prop), text(word(prop + 8)), word(prop + 12)
            if number != expected or not name.startswith(f"FX_{group.upper()}_"):
                raise ValueError(f"unexpected {group} property at page {slot + 1}")
            entries.append(dict(id=number, name=name, handler=handler, descriptor=prop))
            expected += 1
        result[group] = entries
    return result


def decode_record(data, entries):
    """Decode one canonical integer packet, preserving signed 16-bit parameters."""
    if (len(data) != len(SYSEX_HEADER) + 5 * len(entries) + 1 or
            not data.startswith(SYSEX_HEADER) or data[-1] != SYSEX_END):
        raise ValueError("invalid Alesis effect record")
    values = {}
    for i, item in enumerate(entries):
        start = len(SYSEX_HEADER) + 5 * i
        kind, number, low, mid, high = data[start:start + 5]
        if kind != PROPERTY_INTEGER or number != item["id"] or max(low, mid) > 127 or high > 3:
            raise ValueError(f"unexpected encoding for {item['name']}")
        value = low | (mid << 7) | (high << 14)
        values[item["name"]] = value - 65536 if value >= 32768 else value
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--record", nargs=2, metavar=("GROUP", "SYX"), action="append", default=[])
    args = parser.parse_args()
    try:
        groups = directory(args.firmware.read_bytes())
        records = []
        for group, path in args.record:
            if group not in groups:
                raise ValueError(f"unknown effect group {group}")
            records.append(dict(path=path, values=decode_record(Path(path).read_bytes(), groups[group])))
        print(json.dumps(dict(groups=groups, records=records), indent=2))
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
