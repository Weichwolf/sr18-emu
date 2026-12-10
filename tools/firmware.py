#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Inspect the Alesis SR-18 v1.02 update and optionally extract its Blackfin loader stream."""

import argparse
from dataclasses import dataclass
from functools import reduce
import hashlib
import json
from operator import xor
from struct import Struct

from references import DOWNLOADS, ROOT

SYSEX_HEADER = bytes.fromhex("f0 00 00 0e 2d 03")
SYSEX_END = b"\xf7"
FRAME_DATA_SIZE = 192
FRAME_TRAILER_SIZE = 11
BLOCK_HEADER = Struct("<IIH")
ZERO_FILL = 0x0001
BF533_RESET_VECTOR = 0x0002
IGNORE = 0x0010
FINAL = 0x8000


@dataclass(frozen=True)
class Block:
    address: int
    size: int
    flags: int
    payload_offset: int


def unpack_seven_bit(data):
    if len(data) % 8 or any(byte >= 0x80 for byte in data):
        raise ValueError("invalid seven-bit payload")
    unpacked = bytearray()
    for index in range(0, len(data), 8):
        word = 0
        for byte in data[index : index + 8]:
            word = (word << 7) | byte
        unpacked.extend(word.to_bytes(7, "big"))
    return bytes(unpacked)


def decode_update(sysex):
    frames = sysex.split(SYSEX_END)
    if len(frames) < 2 or frames.pop():
        raise ValueError("expected complete SysEx frames")

    stream = bytearray()
    start = None
    for index, frame in enumerate(frames, start=1):
        if not frame.startswith(SYSEX_HEADER):
            raise ValueError(f"frame {index}: unexpected SysEx header")
        data = unpack_seven_bit(frame[len(SYSEX_HEADER) :])
        payload, trailer = data[:-FRAME_TRAILER_SIZE], data[-FRAME_TRAILER_SIZE:]
        expected_size = FRAME_DATA_SIZE if index < len(frames) else 80
        if len(payload) != expected_size or trailer[4:10] != b"\0\0\0\0\0\x05":
            raise ValueError(f"frame {index}: unexpected frame size or trailer")
        if reduce(xor, data) != 0:
            raise ValueError(f"frame {index}: bad XOR checksum")
        offset = int.from_bytes(trailer[:4], "little")
        if start is None:
            start = offset
        if offset != start + len(stream):
            raise ValueError(f"frame {index}: noncontiguous update offset 0x{offset:x}")
        stream.extend(payload)
    return start, bytes(stream), len(frames)


def parse_loader(stream):
    blocks = []
    offset = 0
    while offset + BLOCK_HEADER.size <= len(stream):
        address, size, flags = BLOCK_HEADER.unpack_from(stream, offset)
        payload_offset = offset + BLOCK_HEADER.size
        offset = payload_offset + (0 if flags & ZERO_FILL else size)
        if offset > len(stream) or address + size > 1 << 32:
            raise ValueError(f"invalid loader block at offset 0x{payload_offset - BLOCK_HEADER.size:x}")
        blocks.append(Block(address, size, flags, payload_offset))
        if flags & FINAL:
            if offset != len(stream):
                raise ValueError("unexpected bytes after the final loader block")
            return blocks
    raise ValueError("missing final loader block")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract", action="store_true", help="Write the LDR file to build/local/firmware/")
    args = parser.parse_args()

    try:
        name = "ld32-app-1.02.syx"
        manifest = json.loads((ROOT / "doc/downloads.json").read_text(encoding="utf-8"))
        reference = next(entry for entry in manifest["files"] if entry["file"] == name)
        sysex = (DOWNLOADS / name).read_bytes()
        if len(sysex) != reference["bytes"] or hashlib.sha256(sysex).hexdigest() != reference["sha256"]:
            raise ValueError(f"{name}: size or SHA-256 mismatch")
        start, stream, frames = decode_update(sysex)
        blocks = parse_loader(stream)
        entry = 0xFFA00000 if blocks[-1].flags & BF533_RESET_VECTOR else 0xFFA08000
        if not any(
            block.address <= entry < block.address + block.size
            and not block.flags & (IGNORE | ZERO_FILL)
            for block in blocks
        ):
            raise ValueError(f"no loader payload at reset vector 0x{entry:08x}")
        print(f"{name}: {frames} SysEx frames, offsets [0x{start:06x}, 0x{start + len(stream):06x})")
        print(f"LDR: {len(stream)} bytes, {len(blocks)} blocks, reset vector 0x{entry:08x}")
        print(f"SHA-256: {hashlib.sha256(stream).hexdigest()}")
        if args.extract:
            path = ROOT / "build/local/firmware/sr18-v1.02.ldr"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(stream)
            print(path.relative_to(ROOT))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
