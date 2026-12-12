#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Plan isolated factory-kit captures using the SR-18 factory MIDI note map."""

import argparse
import json
from pathlib import Path
import re

from sample_capture import (
    DRY_EFFECT_PROPERTIES, RATE, dry_pad_properties, pad_selection, preset_schedule,
    property_message, sound_message, write_plan,
)

# Alesis SR-18 reference manual, page 46, in panel-pad order.
PAD_NOTES = {
    "drum": (36, 38, 37, 42, 44, 46, 48, 47, 41, 49, 51, 53),
    "percussion": (60, 61, 63, 64, 62, 75, 67, 68, 65, 66, 69, 80),
}
BASS_NOTES = (43, 52, 60)
VELOCITIES = (48, 80, 112)


def pending_targets(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    try:
        if not isinstance(report["pending"], list):
            raise TypeError("pending targets must be a list")
        return {tuple(row[field] for field in ("program", "layer", "pad", "note", "velocity"))
                for row in report["pending"]}
    except (KeyError, TypeError) as error:
        raise ValueError("expected a factory coverage report with pending capture targets") from error


def mapped_targets(path, *, shared=False):
    """Select either confirmed or provisional playable layers from a program_coverage report."""
    report = json.loads(path.read_text(encoding="utf-8"))
    try:
        digest = report["rom_sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not isinstance(report["targets"], list):
            raise ValueError("invalid program coverage report")
        selected = set()
        seen = set()
        for row in report["targets"]:
            key = tuple(row[field] for field in ("program", "layer", "pad", "note", "velocity"))
            if key in seen:
                raise ValueError("duplicate program coverage target")
            seen.add(key)
            if row["status"] == ("shared_pcm" if shared else "mapped"):
                indices = row["sample_indices"]
                if not isinstance(indices, list) or not indices or any(type(i) is not int or i < 0 for i in indices):
                    raise ValueError("mapped target needs valid sample indices")
                selected.add(key)
        return digest, selected
    except (KeyError, TypeError) as error:
        raise ValueError("expected a program coverage report with ROM hash and targets") from error


def acquisition(programs, channels, pads, bass_notes, velocities, repeats, window_ms,
                bass_gate_ms, restore, layers, *, dry=False, bypass_effects=False, pending=None,
                layer_windows_ms=None, mapped=None, reference_index=None, pad_gate_ms=250, dry_tune=0):
    if not programs or any(not 0 <= program <= 127 for program in programs):
        raise ValueError("expected bank-zero MIDI programs from 0 through 127")
    if any(not 1 <= channel <= 16 for channel in channels.values()):
        raise ValueError("expected MIDI channels from 1 through 16")
    if any(not 1 <= pad <= 12 for pad in pads):
        raise ValueError("expected pad numbers from 1 through 12")
    if any(not 0 <= note <= 127 for note in bass_notes):
        raise ValueError("expected bass notes from 0 through 127")
    if repeats < 1 or any(not 1 <= velocity <= 127 for velocity in velocities):
        raise ValueError("expected velocities from 1 through 127 and at least one repeat")
    if not 0 <= restore <= 99:
        raise ValueError("expected a restore preset from 0 through 99")
    if pending is not None and mapped is not None:
        raise ValueError("choose pending factory captures or mapped playback targets")
    selected = pending if mapped is None else mapped
    if reference_index is not None and (
            not dry or bypass_effects or selected is not None or len(layers) != 1):
        raise ValueError("an indexed reference needs one dry layer without a coverage filter")
    if pending is not None and (dry or bypass_effects):
        raise ValueError("factory coverage tracks stock captures")
    windows = dict.fromkeys(channels, window_ms)
    windows.update(layer_windows_ms or {})
    pad_gates = (pad_gate_ms,) if isinstance(pad_gate_ms, int) else tuple(pad_gate_ms)
    if not pad_gates or len(set(pad_gates)) != len(pad_gates):
        raise ValueError("expected distinct pad gates, use repeats for identical note lengths")
    targets = []
    for layer in layers:
        if layer == "bass":
            targets.extend((layer, None, note, bass_gate_ms) for note in bass_notes)
        else:
            targets.extend((layer, pad, PAD_NOTES[layer][pad - 1], gate)
                           for pad in pads for gate in pad_gates)
    if not targets or not velocities:
        raise ValueError("expected capture targets and velocities")

    events = []
    takes = []
    disable_effects = dry or bypass_effects
    pad_properties = {layer: dry_pad_properties(layer) for layer in layers} if dry else {}
    if dry_tune:
        if not dry or reference_index is not None or "bass" in layers or not -12 <= dry_tune <= 12:
            raise ValueError("dry tuning requires factory drum or percussion pads and -12 to +12 semitones")
        for controls in pad_properties.values():
            controls[42] = dry_tune
    other_channels = [channels[layer] for layer in layers if layer != "drum"]

    def emit(ms, data):
        frame = ms * RATE // 1000
        events.append((frame, len(data), *data))
        return frame

    def select(ms, program):
        for delay, message in preset_schedule(channels["drum"], program, other_channels):
            emit(ms + delay, message)

    time_ms = 1000
    scheduled_programs = []
    for program in programs:
        selected_targets = []
        for layer, pad, note, gate in targets:
            selected_velocities = [
                velocity for velocity in velocities
                if selected is None or (program, layer, pad, note, velocity) in selected
            ]
            if selected_velocities:
                selected_targets.append((layer, pad, note, gate, selected_velocities))
        if not selected_targets:
            continue
        if any(not 0 < gate <= windows[layer] - 750 for layer, _, _, gate, _ in selected_targets):
            raise ValueError("capture window must retain 750 ms after every note-off")
        scheduled_programs.append(program)
        if disable_effects:
            select(time_ms, 0 if program else 10)
            time_ms += 300
        select(time_ms, program)
        time_ms += 450
        if disable_effects:
            emit(time_ms, property_message(DRY_EFFECT_PROPERTIES))
            time_ms += 150
        for layer, pad, note, gate, selected_velocities in selected_targets:
            if dry:
                selection = (property_message(pad_selection(layer, pad or 1)) if reference_index is None
                             else sound_message(layer, pad or 1, reference_index))
                emit(time_ms, selection)
                emit(time_ms + 90, property_message(pad_properties[layer]))
                time_ms += 320
            channel = channels[layer]
            duration = windows[layer]
            for velocity in selected_velocities:
                for repeat in range(1, repeats + 1):
                    on = emit(time_ms, bytes((0x90 + channel - 1, note, velocity)))
                    off = emit(time_ms + gate, bytes((0x80 + channel - 1, note, 0)))
                    takes.append({
                        "program": program, "layer": layer, "pad": pad, "channel": channel,
                        "note": note, "velocity": velocity, "repeat": repeat, "midi_frame": on,
                        "note_off_frame": off, "window_frames": duration * RATE // 1000,
                    })
                    if reference_index is not None:
                        takes[-1].update(requested_multisample_index=reference_index, kit=program)
                    time_ms += duration + 100
    if not takes:
        if mapped is not None:
            raise ValueError("no mapped playback targets match the selection")
        raise ValueError("no pending factory capture targets match the selection")
    select(time_ms, 0 if restore else 10)
    select(time_ms + 300, restore)
    profile = "preset-bypass" if bypass_effects else "stock"
    if dry:
        profile = "preset-dry" if reference_index is None else "preset-indexed"
    return events, {
        "sample_rate_hz": RATE, "inputs": [5, 6], "seconds": (time_ms + 1999) // 1000,
        "kit": restore, "profile": profile, "programs": scheduled_programs, "takes": takes,
        "program_change_channels": list(dict.fromkeys((channels["drum"], *other_channels))),
        "pad_properties": pad_properties, "effect_properties": DRY_EFFECT_PROPERTIES if disable_effects else {},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New local capture directory")
    parser.add_argument("programs", type=int, nargs="+", help="Bank-zero MIDI program numbers")
    parser.add_argument("--layer", choices=(*PAD_NOTES, "bass"), action="append")
    parser.add_argument("--dry-tune", type=int, default=0,
                        help="Transpose dry factory drum and percussion pads by -12 to +12 semitones")
    parser.add_argument("--reference-index", type=int,
                        help="Substitute this sound in the temporary program for a dry reference")
    parser.add_argument("--pad", type=int, action="append", help="Limit the selected drum and percussion pads")
    parser.add_argument("--bass-note", type=int, action="append")
    parser.add_argument("--velocity", type=int, action="append")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--window-ms", type=int, default=2500, help="Default capture window in milliseconds")
    for layer in (*PAD_NOTES, "bass"):
        parser.add_argument(f"--{layer}-window-ms", type=int, help=f"Capture window for {layer} in milliseconds")
    parser.add_argument("--pad-gate-ms", type=int, action="append",
                        help="Drum and percussion note length in ms (default 250), repeat for a gate sweep")
    parser.add_argument("--bass-gate-ms", type=int, default=650)
    parser.add_argument("--profile", choices=("stock", "dry", "bypass"), default="stock",
                        help="Use stock controls, neutralize the pads, or bypass only the master effects")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--pending-from", type=Path, metavar="REPORT",
                           help="Capture only matching pending targets in a factory coverage report")
    selection.add_argument("--mapped-from", type=Path, metavar="REPORT",
                           help="Capture only explicitly mapped targets in a program coverage report")
    selection.add_argument("--shared-from", type=Path, metavar="REPORT",
                           help="Capture only provisional shared PCM targets in a program coverage report")
    parser.add_argument("--drum-channel", type=int, default=10, help="Drum kit selection and note channel")
    parser.add_argument("--percussion-channel", type=int, default=10)
    parser.add_argument("--bass-channel", type=int, default=1)
    parser.add_argument("--restore", type=int, default=0, help="Factory preset to reload after the capture")
    args = parser.parse_args()
    channels = {"drum": args.drum_channel, "percussion": args.percussion_channel, "bass": args.bass_channel}
    overrides = {layer: getattr(args, f"{layer}_window_ms") for layer in channels}
    layer_windows_ms = {layer: duration for layer, duration in overrides.items() if duration is not None}
    try:
        pending = pending_targets(args.pending_from) if args.pending_from else None
        report = args.mapped_from or args.shared_from
        digest, mapped = mapped_targets(report, shared=bool(args.shared_from)) if report else (None, None)
        events, plan = acquisition(
            args.programs, channels, args.pad or range(1, 13), args.bass_note or BASS_NOTES,
            args.velocity or VELOCITIES, args.repeats, args.window_ms, args.bass_gate_ms,
            args.restore, args.layer or list(channels), dry=args.profile == "dry",
            bypass_effects=args.profile == "bypass", pending=pending, layer_windows_ms=layer_windows_ms,
            mapped=mapped, reference_index=args.reference_index, pad_gate_ms=args.pad_gate_ms or 250,
            dry_tune=args.dry_tune,
        )
        if digest:
            plan["rom_sha256"] = digest
        write_plan(args.output, events, plan, args.drum_channel, args.restore, plan["program_change_channels"])
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{len(plan['takes'])} {plan['profile']} takes at {RATE} Hz, "
          f"{plan['seconds']} seconds, {len(events)} MIDI events")


if __name__ == "__main__":
    main()
