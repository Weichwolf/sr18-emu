#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay every factory drum and percussion pad using one multisample."""

import argparse
import json
from pathlib import Path

from preset_capture import PAD_NOTES, VELOCITIES, acquisition
from sample_capture import write_plan
from sound_rom import inspect
from stock_replay import key, read, score, session, summarize


def selection(programs, index):
    """Read pad addresses from the decoded program records, including shared sounds."""
    if sorted(p["midi_program_number"] for p in programs) != list(range(100)):
        raise ValueError("expected all 100 factory programs exactly once")
    selected = set()
    for kit in programs:
        for pad in kit["pads"]:
            if pad["multisample_index"] != index:
                continue
            layer, number = pad["layer"], pad["pad"]
            note = PAD_NOTES[layer][number - 1]
            for velocity in VELOCITIES:
                target = kit["midi_program_number"], layer, number, note, velocity
                if target in selected:
                    raise ValueError("duplicate factory pad")
                selected.add(target)
    if not selected:
        raise ValueError("no drum or percussion pads use this multisample")
    return selected


def inventory(bank, index):
    rom = bank / "pads.rom"
    decoded = inspect(rom.read_bytes())
    coverage = read(bank / "coverage.json")
    if decoded["sha256"] != coverage["rom_sha256"]:
        raise ValueError("coverage belongs to a different bank")
    selected = selection(decoded["program_tables"]["drum_percussion"]["programs"], index)
    rows = [r for r in coverage["targets"] if r["layer"] in PAD_NOTES and r.get("multisample_index") == index]
    if (len(rows) != len(selected) or {key(r) for r in rows} != selected
            or any(r["status"] not in ("mapped", "shared_pcm") or not r["sample_indices"] for r in rows)):
        raise ValueError("coverage differs from decoded assignments")
    return selected, decoded["sha256"]


def plan(selected, velocity):
    return acquisition(range(100), dict(drum=10, percussion=10, bass=1), range(1, 13), [], [velocity],
                       1, 1850, 650, 0, list(PAD_NOTES), pending=selected, pad_gate_ms=210, restore_first=True)


def verify_capture(folder, selected, velocity):
    events, expected = plan(selected, velocity)
    payload = (folder / "events.txt").read_bytes()
    if (read(folder / "capture-plan.json") != json.loads(json.dumps(expected))
            or [tuple(map(int, line.split())) for line in payload.splitlines()] != events):
        raise ValueError("changed factory multisample schedule")
    path = folder / "extracted" / "manifest.json"
    takes = read(path)["samples"]
    wire, stop, verified = session(path, takes)
    if len(verified) != len(takes) or {key(t) for t in verified} != {k for k in selected if k[-1] == velocity}:
        raise ValueError("missing multisample strike")
    return path, wire, stop, verified


def run(action, bank, index, folders, output, *, spectrum=False):
    selected, digest = inventory(bank, index)
    rows = []
    for velocity, folder in zip(VELOCITIES, folders, strict=True):
        if action == "plan":
            events, meta = plan(selected, velocity)
            write_plan(folder, events, meta, 10, 0, meta["program_change_channels"])
            continue
        path, wire, stop, takes = verify_capture(folder, selected, velocity)
        directory = output / f"test{index}v{velocity}"
        case = dict(rom=str((bank / "pads.rom").resolve()), sha256=digest, stop_cycle=stop)
        if action == "prepare":
            directory.mkdir(parents=True, exist_ok=False)
            (directory / "events.txt").write_text(wire)
            (directory / "cases.json").write_text(json.dumps(case))
            print(directory, stop)
            continue
        saved = read(directory / "cases.json")
        if (saved["sha256"] != digest or saved["stop_cycle"] != stop
                or (directory / "events.txt").read_text() != wire):
            raise ValueError("changed ROM or MIDI schedule")
        rows.extend(score(path, takes, directory, stop, spectrum=spectrum))
    if action == "score":
        if {key(r) for r in rows} != selected:
            raise ValueError("incomplete multisample replay")
        totals = summarize(rows)["totals"]
        del totals["missing"]
        return dict(index=index, sha256=digest, targets=len(selected), totals=totals, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "prepare", "score"))
    parser.add_argument("bank", type=Path)
    parser.add_argument("index", type=int)
    parser.add_argument("folders", type=Path, nargs=3, help="Capture folders in velocity order 48, 80, 112")
    parser.add_argument("--output", type=Path, help="Replay root, defaults to the bank directory")
    parser.add_argument("--spectrum", action="store_true", help="Include signed attack band differences in scores")
    args = parser.parse_args()
    report = run(args.action, args.bank, args.index, args.folders, args.output or args.bank, spectrum=args.spectrum)
    if report is not None:
        print(json.dumps(report, allow_nan=False, indent=2))
