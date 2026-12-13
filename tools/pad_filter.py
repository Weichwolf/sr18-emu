#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Measure SR-18 attack, decay, pad filter frequency and multisample velocity depth."""

import argparse
import json
import math
from pathlib import Path
import wave

from capture_audio import file_hash, validate_manifest
from compare_pad_decay import FRAMES, compare, select as select_decay
from match_preset_audio import load_attack
from preset_capture import VELOCITIES, acquisition
from sample_capture import RATE, pad_selection, property_message, write_plan

PARAMETERS = {"attack": 43, "decay": 44, "filter": 46}


def effective_filter(code, velocity, depth):
    """Firmware 1.02 at 0xffa124be, before the coefficient table lookup."""
    if any(type(x) is not int or not 0 <= x <= limit for x, limit in ((code, 99), (velocity, 127), (depth, 99))):
        raise ValueError("invalid filter code, MIDI velocity or depth")
    return min(99, code + depth * velocity * velocity // (127 * 127))


def plan(program, layer, pad, codes, velocities=(48, 80), window_ms=3350, *, bass_note=None,
         parameter="filter"):
    if parameter not in PARAMETERS:
        raise ValueError("expected filter, attack or decay")
    field = PARAMETERS[parameter]
    if layer == "bass":
        if pad != 1 or type(bass_note) is not int or not 0 <= bass_note <= 127:
            raise ValueError("select bass pad 1 and specify a MIDI note in 0–127")
    elif bass_note is not None or layer not in ("drum", "percussion") or not 1 <= pad <= 12:
        raise ValueError("expected a drum or percussion pad")
    if len(codes) < 2 or len(set(codes)) != len(codes):
        raise ValueError("expected at least two distinct parameter codes")
    for code in codes:
        if type(code) is not int or not 0 <= code <= 99:
            raise ValueError("invalid pad parameter code")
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
        edit = {} if code is None else {field: code}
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


def suggest_filter_codes(gains):
    """Bracket the factory attack gain in a single coarse sweep for a follow-up recording."""
    points = sorted(gains.items())
    if any(gain is None or not math.isfinite(gain) for _, gain in points):
        return []
    # Leave room for measurement noise on either side of zero. A plateau
    # at the open filter cannot distinguish the underlying factory codes.
    if sum(abs(gain) < .03 for _, gain in points) > 1:
        return []
    if any(lo >= hi for (_, lo), (_, hi) in zip(points, points[1:])):
        return []
    bracket = next(((a, b, lo, hi) for (a, lo), (b, hi) in zip(points, points[1:])
                    if lo <= 0 < hi), None)
    if bracket is None:
        return []
    a, b, lo, hi = bracket
    if hi - lo < .06 or b - a <= 1:
        return []
    estimate = round(a - lo * (b - a) / (hi - lo))
    return list(range(max(0, estimate - 1), min(100, estimate + 2)))


def select_filter(scores):
    """Require the same isolated filter match at all standard pad velocities."""
    winners = set()
    velocities = {row["velocity"] for row in scores}
    if not velocities.issuperset(VELOCITIES):
        return None
    for velocity in velocities:
        measured = {}
        for row in scores:
            if row["velocity"] != velocity:
                continue
            code = row["code"]
            if code in measured:
                return None
            measured[code] = row["factory"]
        eligible = [code for code, score in measured.items() if matches(score)]
        if len(eligible) != 1:
            return None
        code = eligible[0]
        # A coarse sweep or a saturated filter can hide an adjacent match.
        for neighbor in (code - 1, code + 1):
            if 0 <= neighbor <= 99:
                error = measured.get(neighbor, {}).get("rms_error_db")
                if error is None or not error > 4 * measured[code]["rms_error_db"]:
                    return None
        winners.add(code)
    return next(iter(winners)) if len(winners) == 1 else None


def analyze(folder, events, meta, *, short=False):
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
        raise ValueError("capture differs from requested pad sweep")
    fields = {key for take in expected["takes"] for key in take["edit"]}
    if len(fields) != 1 or not fields.issubset(map(str, PARAMETERS.values())):
        raise ValueError("expected a single attack, decay or filter sweep")
    field, = fields
    clips = {}
    seen = set()
    for take, row in zip(expected["takes"], manifest["samples"], strict=True):
        if not row["usable"] or row["sha256"] in seen or any(row[k] != value for k, value in take.items()):
            raise ValueError("invalid or repeated pad observation")
        seen.add(row["sha256"])
        code = take["edit"].get(field)
        clips.setdefault(take["velocity"], {})[code], _ = load_attack(path, row, clip_frames=FRAMES)
    candidates = set(range(100))
    depths = set(range(100))
    scores = []
    for velocity, group in clips.items():
        fits = set()
        for code, clip in group.items():
            if code is None:
                continue
            score = compare(group[None], clip, short=short)
            if matches(score):
                fits.add(code)
            item = dict(code=code, velocity=velocity, factory=score)
            if field == "46" and 99 in group and code != 99:
                item["open"] = compare(group[99], clip, short=short)
                if item["open"]["rms_error_db"] is not None:
                    depths = {d for d in depths if (effective_filter(code, velocity, d) == 99) == matches(item["open"])}
            scores.append(item)
        candidates.intersection_update(fits)
    result = dict(manifest_sha256=file_hash(path), matching_codes=sorted(candidates), scores=scores,
                  rms_window_ms=10 if short else 50)
    if field == "46":
        result["compatible_depths"] = sorted(depths)
        result["selected_filter"] = select_filter(scores)
        if len(clips) == 1:
            result["suggested_filter_codes"] = suggest_filter_codes(
                {row["code"]: row["factory"]["attack_gain_db"] for row in scores})
    else:
        result["parameter"] = "attack" if field == "43" else "decay"
        if field == "44":
            rows = [dict(velocity=t["velocity"], decay=t["code"], **t["factory"]) for t in scores]
            result["selected_decay"] = select_decay(rows, velocities=clips)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "compare"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("program", type=int)
    parser.add_argument("pad", type=int)
    parser.add_argument("codes", nargs="+", type=int)
    parser.add_argument("--parameter", choices=tuple(PARAMETERS), default="filter")
    parser.add_argument("--layer", choices=("drum", "percussion", "bass"), default="drum")
    parser.add_argument("--bass-note", type=int, help="MIDI key for a bass pad sweep on channel 1")
    parser.add_argument("--velocity", action="append", type=int)
    parser.add_argument("--window-ms", type=int, default=3350)
    parser.add_argument("--short", action="store_true", help="Analyze fast decays in ten 10 ms windows")
    args = parser.parse_args()
    try:
        events, meta = plan(args.program, args.layer, args.pad, args.codes, args.velocity or [48, 80],
                            args.window_ms, bass_note=args.bass_note, parameter=args.parameter)
        if args.action == "plan":
            write_plan(args.folder, events, meta, 10, 0, meta["program_change_channels"])
        else:
            print(json.dumps(analyze(args.folder, events, meta, short=args.short), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
