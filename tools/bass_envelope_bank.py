#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build the shared bass 600 envelope trial with independent byte checks."""

import argparse
import json
from pathlib import Path

from pad_send_bank import write_bank
from preset_coverage import VELOCITIES
from program_coverage import build_coverage
from sound_rom import PROGRAM_HEADER_BYTES, inspect


def edit(programs, entries, expected):
    changed = []
    for number, (program, entry) in enumerate(zip(programs, entries, strict=True)):
        pad, = program["pads"]
        if pad["multisample_index"] != 600:
            continue
        target, = entry["pads"]
        if (program["midi_program_number"] != number or target["slot"] != 1
                or target["multisample_name"] != pad["multisample_name"]
                or any(pad[field] or target[field] for field in ("attack", "decay", "release"))):
            raise ValueError("unexpected bass 600 program or envelope")
        target.update(decay=59, release=24)
        offset = program["offset"] + PROGRAM_HEADER_BYTES + 12
        expected[offset:offset + 2] = bytes([59, 24])
        changed.append(number)
    return changed


def build(baseline, output):
    plan = json.loads((baseline / "rom-plan.json").read_text())
    coverage = json.loads((baseline / "coverage.json").read_text())
    original = (baseline / "pads.rom").read_bytes()
    inventory = inspect(original)
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline coverage does not match ROM")
    expected = bytearray(original)
    changed = edit(inventory["program_tables"]["bass"]["programs"], plan["programs"]["bass"], expected)
    if changed != [0, *range(50, 100)]:
        raise ValueError("unexpected bass 600 group")
    image, _, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if image != expected or rebuilt["targets"] != coverage["targets"]:
        raise ValueError("unexpected changes outside bass envelope bytes")
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(sha256=rebuilt["rom_sha256"], programs=changed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    print(json.dumps(build(**vars(parser.parse_args()))))
