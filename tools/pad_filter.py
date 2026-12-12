#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Measure SR-18 pad filter frequency and multisample velocity depth."""

import argparse
import json
from pathlib import Path
import wave

from capture_audio import file_hash, validate_manifest
from compare_pad_decay import FRAMES, compare
from match_preset_audio import load_attack
from preset_capture import acquisition
from sample_capture import RATE, pad_selection, property_message, write_plan


def effective_filter(code, velocity, depth):
    """Firmware 1.02 at 0xffa124be, before the coefficient table lookup."""
    if any(type(x) is not int or not 0 <= x <= limit for x, limit in ((code, 99), (velocity, 127), (depth, 99))):
        raise ValueError("invalid filter code, MIDI velocity or depth")
    return min(99, code + depth * velocity * velocity // (127 * 127))


def plan(program, layer, pad, codes, velocities=(48, 80), window_ms=3350, *, bass_note=None):
    if layer == "bass":
        if pad != 1 or type(bass_note) is not int or not 0 <= bass_note <= 127:
            raise ValueError("select bass pad 1 and specify a MIDI note in 0–127")
    elif bass_note is not None or layer not in ("drum", "percussion") or not 1 <= pad <= 12:
        raise ValueError("expected a drum or percussion pad")
    if len(codes) < 2 or len(set(codes)) != len(codes):
        raise ValueError("expected at least two distinct filter codes")
    for code in codes:
        effective_filter(code, 0, 0)
    if not velocities or len(set(velocities)) != len(velocities):
        raise ValueError("expected distinct velocities")
    channels = {"drum": 10, "percussion": 10, "bass": 1}
    pads, notes = ([], [bass_note]) if layer == "bass" else ([pad], [])
    original, meta = acquisition([program], channels, pads, notes, velocities, 1, window_ms,
                                 600, 0, [layer], bypass_effects=True, pad_gate_ms=900)
    start = meta["takes"][0]["midi_frame"]
    last = meta["takes"][-1]
    end = last["midi_frame"] + last["window_frames"]
    events = [event for event in original if event[0] < start]
    takes = []
    for step, code in enumerate([None, *codes]):
        offset = step * (end - start + RATE * 4 // 10)
        edit = {} if code is None else {46: code}
        if edit:
            for lead, fields in [(300, pad_selection(layer, pad)), (200, edit)]:
                message = property_message(fields)
                events.append((start + offset - lead * RATE // 1000, len(message), *message))
        events.extend((f + offset, *tail) for f, *tail in original if start <= f < end)
        takes.extend(dict(t, midi_frame=t["midi_frame"] + offset, note_off_frame=t["note_off_frame"] + offset,
                          step=step, edit=edit) for t in meta["takes"])
    events.extend((f + offset, *tail) for f, *tail in original if f >= end)
    meta.update(profile="pad-parameter-test", takes=takes, seconds=2 + events[-1][0] // RATE)
    return events, meta


def matches(score):
    return score["attack"] >= .995 and score["rms_error_db"] is not None and score["rms_error_db"] < .03


def analyze(folder, events, meta):
    path = folder / "extracted/manifest.json"
    manifest = json.loads(path.read_bytes())
    validate_manifest(path, manifest)
    for name, field in (("events.txt", "events_sha256"), ("capture-plan.json", "plan_sha256"),
                        ("octa-5-6-raw.wav", "capture_sha256")):
        if file_hash(folder / name) != manifest[field]:
            raise ValueError(f"changed capture file {name}")
    payload = "".join(" ".join(map(str, event)) + "\n" for event in events)
    expected = json.loads(json.dumps(meta))
    if ((folder / "events.txt").read_text() != payload
            or json.loads((folder / "capture-plan.json").read_bytes()) != expected
            or any(manifest[k] != expected[k] for k in ("profile", "effect_properties", "program_change_channels"))):
        raise ValueError("capture differs from requested filter sweep")
    clips = {}
    seen = set()
    for take, row in zip(expected["takes"], manifest["samples"], strict=True):
        if not row["usable"] or row["sha256"] in seen or any(row[k] != value for k, value in take.items()):
            raise ValueError("invalid or repeated filter observation")
        seen.add(row["sha256"])
        code = take["edit"].get("46")
        clips.setdefault(take["velocity"], {})[code], _ = load_attack(path, row, clip_frames=FRAMES)
    candidates = set(range(100))
    depths = set(range(100))
    scores = []
    for velocity, group in clips.items():
        fits = set()
        for code, clip in group.items():
            if code is None:
                continue
            score = compare(group[None], clip)
            if matches(score):
                fits.add(code)
            item = dict(code=code, velocity=velocity, factory=score)
            if 99 in group and code != 99:
                item["open"] = compare(group[99], clip)
                if item["open"]["rms_error_db"] is not None:
                    depths = {d for d in depths if (effective_filter(code, velocity, d) == 99) == matches(item["open"])}
            scores.append(item)
        candidates.intersection_update(fits)
    return dict(manifest_sha256=file_hash(path), matching_codes=sorted(candidates),
                compatible_depths=sorted(depths), scores=scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "compare"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("program", type=int)
    parser.add_argument("pad", type=int)
    parser.add_argument("codes", nargs="+", type=int)
    parser.add_argument("--layer", choices=("drum", "percussion", "bass"), default="drum")
    parser.add_argument("--bass-note", type=int, help="MIDI key for a bass filter sweep on channel 1")
    parser.add_argument("--velocity", action="append", type=int)
    parser.add_argument("--window-ms", type=int, default=3350)
    args = parser.parse_args()
    try:
        events, meta = plan(args.program, args.layer, args.pad, args.codes, args.velocity or [48, 80],
                            args.window_ms, bass_note=args.bass_note)
        if args.action == "plan":
            write_plan(args.folder, events, meta, 10, 0, meta["program_change_channels"])
        else:
            print(json.dumps(analyze(args.folder, events, meta), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
