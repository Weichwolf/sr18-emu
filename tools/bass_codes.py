#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Test candidate decay and release codes against unedited bass programs."""

import argparse
import json
from pathlib import Path
import wave

from capture_audio import PRE_ROLL
from preset_capture import acquisition
from sample_capture import pad_selection, property_message, write_plan
from stock_replay import key, read, screen_gate_settings, session
from stock_routes import bypass_frames


def plan(candidates, gate_ms, tail_ms=800):
    programs = [row["program"] for row in candidates]
    if (not programs or len(set(programs)) != len(programs)
            or any(type(value) is not int or not 0 <= value <= 99 for row in candidates
                   for value in (row["program"], row["decay"], row["release"]))):
        raise ValueError("expected distinct factory programs and codes in 0–99")
    events, meta = acquisition(programs, dict(drum=10, percussion=10, bass=1), [], [52], [80],
                               1, gate_ms + tail_ms, gate_ms, 0, ["bass"],
                               bypass_effects=True, restore_first=True)
    for take, row in zip(meta["takes"], candidates, strict=True):
        message = property_message(pad_selection("bass", 1) | {44: row["decay"], 45: row["release"]})
        events.append((take["midi_frame"] - 3528, len(message), *message))
        take.update(decay=row["decay"], release=row["release"])
    meta["profile"] = "bass-codes"
    return sorted(events), meta


def gate(take):
    return take["note_off_frame"] - take["midi_frame"]


def factory(routes, identity):
    route, = [r for r in routes if key(r) == key(identity)]
    manifest = Path(route["bypass"])
    take, = [t for t in read(manifest)["samples"] if t["sha256"] == route["other"]]
    if key(take) != key(identity):
        raise ValueError("different bass key")
    session(manifest, [take], profile="preset-bypass")
    if take["midi_frame"] not in bypass_frames((manifest.parents[1] / "events.txt").read_bytes()):
        raise ValueError("expected bypassed factory bass")
    return manifest, take


def clip(manifest, take, count):
    with wave.open(str(manifest.parent / take["file"]), "rb") as audio:
        if audio.getnframes() < count:
            raise ValueError("short comparison clip")
        return audio.readframes(count)


def compare(folder, candidates, gate_ms, routes, tail_ms=800):
    events, meta = plan(candidates, gate_ms, tail_ms)
    wire = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
    if wire != events or read(folder / "capture-plan.json") != json.loads(json.dumps(meta)):
        raise ValueError("different candidate schedule")
    manifest = folder / "extracted" / "manifest.json"
    samples = read(manifest)["samples"]
    usable = [t for t in samples if t["usable"]]
    checked = session(manifest, usable, profile="bass-codes")[2]
    if [t["sha256"] for t in checked] != [t["sha256"] for t in usable]:
        raise ValueError("unexpected capture order")
    rows = []
    seen = set()
    for replay, candidate in zip(samples, candidates, strict=True):
        if not replay["usable"]:
            rows.append(dict(program=replay["program"], unresolved="unusable take"))
            continue
        original, reference = factory(routes, replay)
        if gate(reference) != gate(replay):
            raise ValueError("different bass note length")
        previous = len(seen)
        seen.update((reference["sha256"], replay["sha256"]))
        if len(seen) != previous + 2:
            raise ValueError("reused bass take")
        count = min(reference["window_frames"], replay["window_frames"]) + PRE_ROLL
        result = screen_gate_settings(clip(original, reference, count), clip(manifest, replay, count), gate(replay))
        rows.append(dict(program=replay["program"], decay=candidate["decay"], release=candidate["release"],
                         factory_sha256=reference["sha256"], replay_sha256=replay["sha256"], **result))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "compare"))
    parser.add_argument("candidates", type=Path)
    parser.add_argument("gate_ms", type=int)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--routes", type=Path)
    parser.add_argument("--tail-ms", type=int, default=800)
    args = parser.parse_args()
    values = read(args.candidates)
    if args.action == "plan":
        events, meta = plan(values, args.gate_ms, args.tail_ms)
        write_plan(args.folder, events, meta, 10, 0, meta["program_change_channels"])
    elif not args.routes:
        parser.error("compare requires --routes")
    else:
        rows = compare(args.folder, values, args.gate_ms, read(args.routes), args.tail_ms)
        print(json.dumps(rows, indent=2, allow_nan=False))
