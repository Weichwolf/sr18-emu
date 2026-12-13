#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack confirmed bass decay and release edits from paired hardware tests."""

import argparse
import json
from pathlib import Path

from bass_codes import compare, gate
from capture_audio import RATE
from pad_send_bank import write_bank
from preset_coverage import VELOCITIES
from program_coverage import build_coverage
from sound_rom import PROGRAM_HEADER_BYTES, inspect
from stock_replay import read


def measured(folder, routes):
    takes = read(folder / "capture-plan.json")["takes"]
    candidates = [{name: t[name] for name in ("program", "decay", "release")} for t in takes]
    duration = gate(takes[0])
    return compare(folder, candidates, round(duration * 1000 / RATE), routes,
                   round((takes[0]["window_frames"] - duration) * 1000 / RATE))


def select(rows):
    """Rank complete matches by held level, then tail and dominant band."""
    best = {}
    seen = set()
    for row in rows:
        if "unresolved" in row:
            continue
        if row["replay_sha256"] in seen or row["replay_sha256"] == row["factory_sha256"]:
            raise ValueError("reused explicit edit")
        seen.add(row["replay_sha256"])
        program = row["program"]
        errors = row["note_db"], row["tail_db"], row["band_db"]
        if not all(0 <= error <= limit for error, limit in zip(errors, (0.5, 1, 1.5), strict=True)):
            continue
        if program not in best or errors < best[program][0]:
            best[program] = errors, row
    return {k: row for k, (_, row) in best.items()}


def edit(programs, entries, expected, values):
    changed = set()
    for number, (program, entry) in enumerate(zip(programs, entries, strict=True)):
        pad, = program["pads"]
        if pad["decay"] or pad["release"]:
            continue
        target, = entry["pads"]
        if (program["midi_program_number"] != number or target["slot"] != 1
                or target["multisample_name"] != pad["multisample_name"]
                or target["decay"] or target["release"] or number not in values):
            raise ValueError("unverified or inconsistent bass program")
        row = values[number]
        target.update(decay=row["decay"], release=row["release"])
        offset = program["offset"] + PROGRAM_HEADER_BYTES + 12
        expected[offset:offset+2] = bytes([row["decay"], row["release"]])
        changed.add(number)
    if not changed or changed != values.keys():
        raise ValueError("unexpected measured program group")


def build(baseline, routes, output, folders):
    references = read(routes)
    values = select(row for folder in folders for row in measured(folder, references))
    plan = read(baseline / "rom-plan.json")
    coverage = read(baseline / "coverage.json")
    original = (baseline / "pads.rom").read_bytes()
    inventory = inspect(original)
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline coverage does not match ROM")
    expected = bytearray(original)
    edit(inventory["program_tables"]["bass"]["programs"], plan["programs"]["bass"], expected, values)
    image, _, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if image != expected or rebuilt["targets"] != coverage["targets"]:
        raise ValueError("unexpected changes outside bass envelopes")
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(rom_sha256=rebuilt["rom_sha256"], programs=values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "routes", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
