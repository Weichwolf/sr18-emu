#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Prepare or score full hardware reverb schedules on firmware 1.02."""

import argparse
import json
from pathlib import Path

from capture_audio import file_hash
from kit_effects import GATE_CHECKS, GATE_TIMES, load
from reverb_bank import EARLY, assignments, cutoffs, gate_arguments, packet
from sound_rom import inspect
from stock_replay import read, schedule, score, summarize


def check_bank(image, filters=None, gates=None, all_kits=False):
    inventory = inspect(image)
    programs = inventory["program_tables"]["drum_percussion"]["programs"]
    presets = inventory["effect_tables"]["reverb"]["presets"]
    for program, reference in assignments(all_kits).items():
        index = programs[program]["reverb_preset"]
        expected = packet(reference, filters, gates)
        if not 1 <= index <= len(presets) or bytes.fromhex(presets[index - 1]["sysex_hex"]) != expected:
            raise ValueError(f"unexpected network record for program {program}")


def session(path, mode):
    manifest = load(path, mode)
    programs = [t["program"] for t in manifest["samples"]]
    if mode == "send":
        if programs not in [list(range(i, i + 10)) for i in range(0, 100, 10)]:
            raise ValueError("expected a complete ten-program survey group")
    elif mode in GATE_CHECKS:
        if programs != sorted(GATE_TIMES):
            raise ValueError("expected the seven gated reference programs")
    elif programs != sorted(EARLY):
        raise ValueError("expected all measured programs in order")
    folder = path.parents[1]
    wire, starts, stop = schedule((folder / "events.txt").read_bytes(), read(folder / "capture-plan.json")["seconds"])
    takes = [dict(t, cycle=starts[t["midi_frame"], t["channel"], t["note"], t["velocity"]])
             for t in manifest["samples"]]
    return wire, stop, takes


def run(action, path, mode, rom, output, filters=None, gates=None):
    if mode in GATE_CHECKS and GATE_CHECKS[mode][2]:
        raise ValueError("explicit MIDI settings overwrite the ROM gate thresholds")
    if (mode == "send" or mode in GATE_CHECKS) and (filters is None or gates is None):
        raise ValueError("reverb survey requires filters and gates")
    check_bank(rom.read_bytes(), filters, gates, all_kits=mode == "send")
    wire, stop, takes = session(path, mode)
    events = output / "events.txt"
    case = output / "cases.json"
    digest = file_hash(rom)
    if action == "prepare":
        output.mkdir(parents=True, exist_ok=False)
        events.write_text(wire)
        case.write_text(json.dumps(dict(rom=str(rom), sha256=digest, stop_cycle=stop)))
        return dict(events=str(events), stop_cycle=stop, sha256=digest)
    plan = read(case)
    if plan["sha256"] != digest or plan["stop_cycle"] != stop or events.read_text() != wire:
        raise ValueError("changed ROM or MIDI sequence")
    rows = score(path, takes, output, stop)
    totals = summarize(rows)["totals"]
    # This controlled experiment covers one drum in each measured kit.
    del totals["missing"]
    return dict(mode=mode, sha256=digest, takes=len(takes), totals=totals, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "score"))
    parser.add_argument("mode", choices=("network-replay", "open-network-long", "send", *GATE_CHECKS))
    for name in ("manifest", "rom", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--filters", type=Path, help="Measured reverb_filters.py report")
    gate_arguments(parser)
    args = parser.parse_args()
    report = run(args.action, args.manifest, args.mode, args.rom, args.output,
                 cutoffs(args.filters) if args.filters else None, args.gates)
    print(json.dumps(report, allow_nan=False, indent=2))
