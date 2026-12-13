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


def target_key(row):
    return row["program"], row["layer"], row["pad"], row["note"], row["velocity"]


def pending_targets(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    try:
        if not isinstance(report["pending"], list):
            raise TypeError("pending targets must be a list")
        return {target_key(row) for row in report["pending"]}
    except (KeyError, TypeError) as error:
        raise ValueError("expected a factory coverage report with pending capture targets") from error


def changed_targets(report, current):
    """Validate the comparison against the current grid, including removed layers."""
    changes = report["sample_changes"]
    if (not re.fullmatch(r"[0-9a-f]{64}", changes["baseline_sha256"])
            or not isinstance(changes["targets"], list)):
        raise ValueError("invalid sample comparison")
    if not isinstance(changes["modified"], list) or not all(
            isinstance(name, str) for name in changes["modified"]):
        raise ValueError("expected modified sample names")
    modified = set(changes["modified"])
    keys = set()
    for row in changes["targets"]:
        key = target_key(row)
        if key in keys or key not in current or any(row[k] != value for k, value in current[key].items()):
            raise ValueError("sample change must match a unique current target")
        before, after = row["before_samples"], row["after_samples"]
        if (not isinstance(before, list) or not isinstance(after, list)
                or not all(isinstance(name, str) for name in before + after)
                or len(after) != len(row.get("sample_indices", []))):
            raise ValueError("sample change needs matching sample lists")
        if before == after and not modified.intersection(after):
            raise ValueError("unchanged sample selection and content")
        keys.add(key)
    return keys


def envelope_pads(report):
    """Select the program and pad independently of the played bass key."""
    changes = report["envelope_changes"]
    if (not re.fullmatch(r"[0-9a-f]{64}", changes["baseline_sha256"])
            or changes["baseline_sha256"] == report["rom_sha256"]
            or not isinstance(changes["pads"], list) or not changes["pads"]):
        raise ValueError("invalid envelope comparison")
    pads = set()
    for row in changes["pads"]:
        program, layer, pad = row["program"], row["layer"], row["pad"]
        key = program, layer, pad
        if (type(program) is not int or not 0 <= program < 200 or key in pads
                or not ((layer == "bass" and pad is None)
                        or (layer in PAD_NOTES and type(pad) is int and 1 <= pad <= 12))):
            raise ValueError("invalid envelope pad")
        fields = row["fields"]
        if (not isinstance(fields, dict) or not fields or fields.keys() - {"attack", "decay", "release"}
                or any(not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]
                       or any(type(v) is not int or not 0 <= v <= 99 for v in pair)
                       for pair in fields.values())):
            raise ValueError("invalid envelope field change")
        pads.add(key)
    return pads


def mapped_targets(path, *, shared=False, changed=False, envelopes=False):
    """Select playable layers from a program_coverage report."""
    if sum((shared, changed, envelopes)) > 1:
        raise ValueError("choose shared, changed or envelope targets")
    report = json.loads(path.read_text(encoding="utf-8"))
    try:
        digest = report["rom_sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or not isinstance(report["targets"], list):
            raise ValueError("invalid program coverage report")
        selected = set()
        current = {}
        statuses = {"shared_pcm"} if shared else {"mapped"}
        if changed or envelopes:
            statuses.add("shared_pcm")
        for row in report["targets"]:
            key = target_key(row)
            if key in current:
                raise ValueError("duplicate program coverage target")
            current[key] = row
            if row["status"] in statuses:
                indices = row["sample_indices"]
                if not isinstance(indices, list) or not indices or any(type(i) is not int or i < 0 for i in indices):
                    raise ValueError("mapped target needs valid sample indices")
                selected.add(key)
        if changed:
            selected.intersection_update(changed_targets(report, current))
        if envelopes:
            pads = envelope_pads(report)
            selected = {key for key in selected if key[:3] in pads}
        return digest, selected
    except (KeyError, TypeError) as error:
        raise ValueError("expected a program coverage report with ROM hash and targets") from error


def acquisition(programs, channels, pads, bass_notes, velocities, repeats, window_ms,
                bass_gate_ms, restore, layers, *, dry=False, bypass_effects=False, pending=None,
                layer_windows_ms=None, mapped=None, reference_index=None, pad_gate_ms=250, dry_tune=0,
                dry_tunes=None, restore_first=False):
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
    if dry_tune and not dry:
        raise ValueError("dry tuning requires a dry capture")
    pad_properties = {layer: dry_pad_properties(layer, tune=dry_tune) for layer in layers} if dry else {}
    tunings = {}
    if dry_tunes is not None:
        if not dry or bypass_effects or dry_tune or reference_index is not None or selected is not None:
            raise ValueError("per-pad tunings require dry capture without other tuning, index or coverage filters")
        if not isinstance(dry_tunes, list) or not dry_tunes:
            raise ValueError("expected a nonempty array of dry tunings")
        for row in dry_tunes:
            if not isinstance(row, dict) or set(row) != {"program", "layer", "pad", "tune"}:
                raise ValueError("each tuning needs program, layer, pad and tune")
            program, layer, pad = row["program"], row["layer"], row["pad"]
            if (type(program) is not int or program not in programs or type(pad) is not int or pad not in pads
                    or layer not in layers or layer not in PAD_NOTES):
                raise ValueError("dry tuning outside selected drum or percussion pads")
            key = program, layer, pad
            if key in tunings:
                raise ValueError("duplicate dry tuning")
            tunings[key] = dry_pad_properties(layer, tune=row["tune"])
        for properties in pad_properties.values():
            del properties[42]
    other_channels = [channels[layer] for layer in layers if layer != "drum"]

    def emit(ms, data):
        frame = ms * RATE // 1000
        events.append((frame, len(data), *data))
        return frame

    def select(ms, program):
        for delay, message in preset_schedule(channels["drum"], program, other_channels):
            emit(ms + delay, message)

    def restore_kit(ms):
        select(ms, 0 if restore else 10)
        select(ms + 300, restore)

    # Use the same reload on hardware and firmware before the first measured kit.
    if restore_first:
        restore_kit(100)
    time_ms = 1000
    scheduled_programs = []
    for program in programs:
        selected_targets = []
        for layer, pad, note, gate in targets:
            if tunings and (program, layer, pad) not in tunings:
                continue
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
                controls = tunings.get((program, layer, pad), pad_properties[layer])
                emit(time_ms + 90, property_message(controls))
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
                    if tunings:
                        takes[-1]["dry_tune"] = controls[42]
                    if reference_index is not None:
                        takes[-1].update(requested_multisample_index=reference_index, kit=program)
                    time_ms += duration + 100
    if not takes:
        if mapped is not None:
            raise ValueError("no mapped playback targets match the selection")
        raise ValueError("no pending factory capture targets match the selection")
    restore_kit(time_ms)
    profile = "preset-bypass" if bypass_effects else "stock"
    if dry:
        profile = "preset-dry" if reference_index is None else "preset-indexed"
    if tunings:
        profile = "preset-tuned"
    return events, {
        **({"restore_first": True} if restore_first else {}),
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
                        help="Transpose dry factory or indexed drum and percussion pads by -12 to +12 semitones")
    parser.add_argument("--dry-tunes", type=Path, metavar="JSON",
                        help="Capture only the listed dry pads with individual program, layer, pad and tune values")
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
    selection.add_argument("--changed-from", type=Path, metavar="REPORT",
                           help="Capture playable targets affected by a sample comparison, including shared PCM")
    selection.add_argument("--envelopes-from", type=Path, metavar="REPORT",
                           help="Capture playable pads with envelope changes using stock or bypass settings")
    parser.add_argument("--drum-channel", type=int, default=10, help="Drum kit selection and note channel")
    parser.add_argument("--percussion-channel", type=int, default=10)
    parser.add_argument("--bass-channel", type=int, default=1)
    parser.add_argument("--restore", type=int, default=0, help="Factory preset to reload after the capture")
    parser.add_argument("--restore-first", action="store_true",
                        help="Also send the final kit reload sequence in the one-second lead-in")
    args = parser.parse_args()
    channels = {"drum": args.drum_channel, "percussion": args.percussion_channel, "bass": args.bass_channel}
    overrides = {layer: getattr(args, f"{layer}_window_ms") for layer in channels}
    layer_windows_ms = {layer: duration for layer, duration in overrides.items() if duration is not None}
    try:
        pending = pending_targets(args.pending_from) if args.pending_from else None
        if args.envelopes_from and args.profile == "dry":
            raise ValueError("dry capture overwrites the selected envelope controls")
        report = args.mapped_from or args.shared_from or args.changed_from or args.envelopes_from
        digest, mapped = (mapped_targets(report, shared=bool(args.shared_from), changed=bool(args.changed_from),
                                         envelopes=bool(args.envelopes_from))
                          if report else (None, None))
        events, plan = acquisition(
            args.programs, channels, args.pad or range(1, 13), args.bass_note or BASS_NOTES,
            args.velocity or VELOCITIES, args.repeats, args.window_ms, args.bass_gate_ms,
            args.restore, args.layer or list(channels), dry=args.profile == "dry",
            bypass_effects=args.profile == "bypass", pending=pending, layer_windows_ms=layer_windows_ms,
            mapped=mapped, reference_index=args.reference_index, pad_gate_ms=args.pad_gate_ms or 250,
            restore_first=args.restore_first,
            dry_tune=args.dry_tune, dry_tunes=json.loads(args.dry_tunes.read_text()) if args.dry_tunes else None,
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
