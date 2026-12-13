#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare factory bass envelopes with explicit settings on the physical unit."""

import argparse
import json
from pathlib import Path
import wave

from capture_audio import file_hash
from preset_capture import VELOCITIES, acquisition
from sample_capture import pad_selection, property_message, write_plan
from stock_replay import key, read, screen_gate_settings, session


def plan(program, mode, envelope, digest):
    if mode not in ("factory", "explicit", "stock") or not 0 <= program < 100:
        raise ValueError("expected a factory program and a bass comparison mode")
    if len(envelope) != 3 or any(type(x) is not int or not 0 <= x <= 99 for x in envelope):
        raise ValueError("expected attack, decay and release codes in 0–99")
    events, meta = acquisition([program], dict(drum=10, percussion=10, bass=1), [], [43, 52, 60],
                               VELOCITIES, 1, 1650, 800, 0, ["bass"], bypass_effects=mode != "stock",
                               restore_first=True)
    meta["rom_sha256"] = digest
    if mode == "explicit":
        fields = dict(zip((43, 44, 45), envelope, strict=True))
        msg = property_message(pad_selection("bass", 1) | fields)
        events.append((meta["takes"][0]["midi_frame"] - 3528, len(msg), *msg))
        events.sort()
        meta.update(profile="bass-envelope", envelope=list(envelope))
    return events, meta


def verified(folder, program, mode, envelope, digest):
    events, planned = plan(program, mode, envelope, digest)
    recorded = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
    if recorded != events or read(folder / "capture-plan.json") != json.loads(json.dumps(planned)):
        raise ValueError("different bass envelope schedule or ROM")
    path = folder / "extracted" / "manifest.json"
    takes = read(path)["samples"]
    wire, stop, checked = session(path, takes, profile=planned["profile"])
    if len(checked) != len(planned["takes"]):
        raise ValueError("missing bass envelope strike")
    return path, wire, stop, checked


def compare(folders, program, envelope, digest):
    captures = [verified(folder, program, mode, envelope, digest)
                for folder, mode in zip(folders, ("factory", "explicit", "stock"), strict=True)]
    seen = set()
    rows = []
    for takes in zip(*(c[3] for c in captures), strict=True):
        first = takes[0]
        for t in takes:
            if key(t) != key(first) or t["sha256"] in seen:
                raise ValueError("different bass notes or reused hardware audio")
            seen.add(t["sha256"])
        clips = []
        for (path, _, _, _), t in zip(captures[:2], takes[:2], strict=True):
            with wave.open(str(path.parent / t["file"]), "rb") as clip:
                clips.append(clip.readframes(clip.getnframes()))
        result = screen_gate_settings(*clips, first["note_off_frame"] - first["midi_frame"])
        rows.append(dict(note=first["note"], velocity=first["velocity"], factory_sha256=first["sha256"],
                         explicit_sha256=takes[1]["sha256"], stock_sha256=takes[2]["sha256"], **result))
    return dict(program=program, envelope=envelope, rom_sha256=digest, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "compare"))
    parser.add_argument("rom", type=Path)
    parser.add_argument("program", type=int)
    parser.add_argument("envelope", type=int, nargs=3, help="Attack, decay, release")
    parser.add_argument("folders", type=Path, nargs=3, help="Factory bypass, explicit bypass and stock folders")
    args = parser.parse_args()
    digest = file_hash(args.rom)
    if args.action == "plan":
        for folder, mode in zip(args.folders, ("factory", "explicit", "stock"), strict=True):
            events, meta = plan(args.program, mode, args.envelope, digest)
            write_plan(folder, events, meta, 10, 0, meta["program_change_channels"])
    else:
        report = compare(args.folders, args.program, args.envelope, digest)
        print(json.dumps(report, indent=2, allow_nan=False))
