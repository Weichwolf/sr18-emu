#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Audit stock hardware recordings against factory-kit capture targets."""

import argparse
from collections import defaultdict
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import wave

from capture_audio import PCM_WIDTH, PRE_ROLL, RATE, file_hash, validate_manifest
from preset_capture import BASS_NOTES, PAD_NOTES, VELOCITIES


def targets(programs, velocities):
    pads = [(layer, pad, note) for layer, notes in PAD_NOTES.items()
            for pad, note in enumerate(notes, 1)]
    pads.extend(("bass", None, note) for note in BASS_NOTES)
    return [(program, layer, pad, note, velocity)
            for program, (layer, pad, note), velocity in product(programs, pads, velocities)]


def event_evidence(payload):
    banks = defaultdict(dict)
    selected = {}
    note_on = {}
    note_off = set()
    previous = 0
    for line in payload.splitlines():
        frame, size, status, *data = map(int, line.split())
        if frame < previous or size != len(data) + 1 or not 128 <= status <= 255:
            raise ValueError("invalid capture event or timeline")
        previous = frame
        channel = 1 + (status & 15)
        kind = status & 0xF0
        if kind < 0xF0 and any(not 0 <= byte <= 127 for byte in data):
            raise ValueError("invalid channel MIDI event data")
        if kind == 0xB0 and len(data) == 2 and data[0] in (0, 32):
            banks[channel][data[0]] = data[1]
        elif kind == 0xC0 and len(data) == 1:
            selected[channel] = data[0] if banks[channel] == {0: 0, 32: 0} else None
        elif kind == 0x90 and len(data) == 2 and data[1]:
            note, velocity = data
            note_on[(frame, channel, note, velocity)] = selected.get(channel)
        elif kind in (0x80, 0x90) and len(data) == 2:
            note_off.add((frame, channel, data[0]))
    return note_on, note_off


def take_problems(manifest, row, note_on, note_off):
    start, stop, channel, note = (row[key] for key in ("midi_frame", "note_off_frame", "channel", "note"))
    initial = (start, channel, note, row["velocity"])
    problems = []
    if initial not in note_on or (stop, channel, note) not in note_off:
        problems.append("midi_event_mismatch")
    elif note_on[initial] != row["program"]:
        problems.append("preset_not_selected_on_note_channel")
    if stop <= start or row["window_frames"] - (stop - start) < 3 * RATE // 4:
        problems.append("insufficient_post_note_window")
    if not row["attack_detected"]:
        problems.append("missing_attack")
    if row["clipped"]:
        problems.append("clipped")
    if row["tail_above_threshold"]:
        problems.append("unfinished_tail")
    if not row["usable"] and not problems:
        problems.append("unusable_capture")
    if problems:
        return problems

    path = manifest.parent / row["file"]
    try:
        if file_hash(path) != row["sha256"]:
            return ["wav_hash_mismatch"]
        with wave.open(str(path), "rb") as audio:
            dimensions = (audio.getnchannels(), audio.getsampwidth(), audio.getframerate(), audio.getnframes())
            if dimensions != (2, PCM_WIDTH, RATE, row["window_frames"] + PRE_ROLL):
                return ["wav_format_mismatch"]
    except (OSError, EOFError, wave.Error):
        return ["missing_or_unreadable_wav"]
    return []


def capture_coverage(root, programs, velocities):
    programs = tuple(programs)
    required = dict.fromkeys(targets(programs, velocities))
    pending = defaultdict(list)
    rejected = []
    for manifest_path in sorted(root.rglob("extracted/manifest.json")):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest["profile"] != "stock" or not any("program" in row for row in manifest["samples"]):
                continue
            validate_manifest(manifest_path, manifest)
            payload = (manifest_path.parents[1] / "events.txt").read_bytes()
            if sha256(payload).hexdigest() != manifest["events_sha256"]:
                raise ValueError("MIDI event hash mismatch")
            note_on, note_off = event_evidence(payload)
        except (OSError, ValueError, KeyError) as error:
            rejected.append({"manifest": str(manifest_path), "reason": str(error)})
            continue

        for number, row in enumerate(manifest["samples"], 1):
            if "program" not in row:
                continue
            try:
                key = tuple(row[field] for field in ("program", "layer", "pad", "note", "velocity"))
                if key not in required or required[key] is not None:
                    continue
                receipt = {"manifest": str(manifest_path), "file": row["file"], "sha256": row["sha256"]}
                problems = take_problems(manifest_path, row, note_on, note_off)
            except (KeyError, TypeError) as error:
                rejected.append({"manifest": str(manifest_path), "reason": f"invalid take {number}: {error}"})
                continue
            if problems:
                pending[key].append(receipt | {"problems": problems})
            else:
                required[key] = receipt

    programs_status = {program: {"program": program, "required": 0, "recorded": 0} for program in programs}
    recordings, missing = [], []
    for key, receipt in required.items():
        target = dict(zip(("program", "layer", "pad", "note", "velocity"), key, strict=True))
        status = programs_status[key[0]]
        status["required"] += 1
        if receipt is not None:
            recordings.append(target | receipt)
            status["recorded"] += 1
        else:
            missing.append(target | {"attempts": pending[key]})
    return {"required_targets": len(required), "recorded_targets": len(recordings),
            "programs": list(programs_status.values()), "recordings": recordings, "pending": missing,
            "rejected_sessions": rejected}


def unassigned_attacks(coverage, stock):
    """Recheck stock audio on unassigned routes in a full standard program report."""
    from match_preset_audio import MissingAttack, load_attack

    def key(row):
        return tuple(row[field] for field in ("program", "layer", "pad", "note", "velocity"))

    routes = {key(row): row for row in coverage["targets"]}
    if len(routes) != len(coverage["targets"]) or set(routes) != set(targets(range(100), VELOCITIES)):
        raise ValueError("expected exactly one route per standard program target")
    recordings = {key(row): row for row in stock["recordings"]}
    if len(recordings) != len(stock["recordings"]):
        raise ValueError("duplicate stock recording target")
    observations = []
    for target, route in routes.items():
        if route["status"] != "no_explicit_assignment":
            continue
        receipt = recordings.get(target)
        if receipt is None:
            observations.append(dict(route, observation="missing_recording"))
            continue
        manifest = Path(receipt["manifest"])
        with wave.open(str(manifest.parent / receipt["file"]), "rb") as audio:
            frames = audio.getnframes()
        try:
            _, onset = load_attack(manifest, dict(receipt, frames=frames))
        except MissingAttack:
            observations.append(dict(receipt, observation="unresolved_attack"))
        else:
            observations.append(dict(receipt, observation="attack", delay_frames=onset - PRE_ROLL))
    return dict(rom_sha256=coverage["rom_sha256"], observations=observations)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", type=Path, help="Root containing extracted capture manifests")
    parser.add_argument("--check-unassigned", type=Path, help="Recheck missing assignments in a full program coverage JSON")
    parser.add_argument("--program", type=int, action="append", help="Limit the report to specific factory programs")
    parser.add_argument("--velocity", type=int, action="append", help="Limit the report to specific velocities")
    args = parser.parse_args()
    programs = list(dict.fromkeys(args.program or range(100)))
    velocities = list(dict.fromkeys(args.velocity or VELOCITIES))
    if not args.captures.is_dir():
        parser.error("expected an existing capture directory")
    if any(not 0 <= program < 100 for program in programs) or any(not 1 <= v <= 127 for v in velocities):
        parser.error("expected factory programs 00–99 and MIDI velocities 1–127")
    if args.check_unassigned and (args.program or args.velocity):
        parser.error("the assignment audit requires all factory programs and standard velocities")
    report = capture_coverage(args.captures, programs, velocities)
    if args.check_unassigned:
        report = unassigned_attacks(json.loads(args.check_unassigned.read_text()), report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
