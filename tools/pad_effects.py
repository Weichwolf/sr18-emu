#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Isolate the three SR-18 master effect switches on factory pads."""

import argparse
import json
from pathlib import Path

from capture_audio import capture_receipt
from preset_capture import PAD_NOTES, acquisition
from sample_capture import DRY_EFFECT_PROPERTIES, RATE, property_message, write_plan

SWITCHES = {"reverb": 1, "compressor": 20, "eq": 26}


def plan(pads, disabled, velocity=112, gate_ms=250, window_ms=3600):
    """Reload the kit before every probe, including the unedited stock control."""
    if not pads or len({p for p, _, _ in pads}) != len(pads):
        raise ValueError("expected one pad per program")
    if any(not 0 <= p <= 99 or layer not in PAD_NOTES or not 1 <= pad <= 12 for p, layer, pad in pads):
        raise ValueError("invalid factory pad")
    if len(disabled) != len(set(disabled)) or set(disabled) - SWITCHES.keys():
        raise ValueError("expected distinct master effect names")
    edits = {code: 0 for name, code in SWITCHES.items() if name in disabled}
    targets = {(p, layer, pad, PAD_NOTES[layer][pad - 1], velocity) for p, layer, pad in pads}
    events, meta = acquisition([p for p, _, _ in pads], dict(drum=10, percussion=10), range(1, 13),
                               [], [velocity], 1, window_ms, 650, 0, ["drum", "percussion"],
                               bypass_effects=True, mapped=targets, pad_gate_ms=gate_ms)
    # Retain the same reset, settling time, Note On, Note Off and restore schedule.
    full = tuple(property_message(DRY_EFFECT_PROPERTIES))
    replacement = property_message(edits) if edits else None
    result = []
    removed = 0
    for event in events:
        if event[2:] != full:
            result.append(event)
            continue
        removed += 1
        if replacement:
            result.append((event[0], len(replacement), *replacement))
    if removed != len(pads):
        raise ValueError("expected one master switch update per program")
    meta.update(profile="pad-effects-test", effect_properties=edits)
    return result, meta


def verified_run(path):
    """Verify the complete switch and note schedule against the recorded evidence."""
    from pad_index_probe import verified_capture

    manifest = verified_capture(path, "pad-effects-test")
    rows = manifest["samples"]
    settings = manifest["effect_properties"]
    disabled = tuple(name for name, code in SWITCHES.items() if str(code) in settings)
    pads = [(row["program"], row["layer"], row["pad"]) for row in rows]
    first = rows[0]
    gate = first["note_off_frame"] - first["midi_frame"]
    events, meta = plan(pads, disabled, first["velocity"], round(gate * 1000 / RATE),
                        round(first["window_frames"] * 1000 / RATE))
    if settings != {str(k): v for k, v in meta["effect_properties"].items()}:
        raise ValueError("unexpected master effect edit")
    folder = path.parents[1]
    if capture_receipt(folder) != (manifest["source_frame_count"], manifest["jack_period_frames"]):
        raise ValueError("capture receipt differs from manifest")
    recorded = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
    if recorded != events:
        raise ValueError("unexpected effect test MIDI schedule")
    if any(row.get(k) != v for row, expected in zip(rows, meta["takes"], strict=True) for k, v in expected.items()):
        raise ValueError("strike does not match effect test schedule")
    if json.loads((folder / "preamp.json").read_text()) != manifest["preamp"]:
        raise ValueError("changed preamp record")
    return disabled, manifest


def compare(paths):
    """Measure each hardware attack against stock, including the final reload."""
    from match_preset_audio import ReferenceAudio, load_attack

    if len(paths) != 9:
        raise ValueError("expected all eight switch combinations followed by restored stock")
    seen = set()
    modes = set()
    reference = []
    result = []
    for i, path in enumerate(paths):
        disabled, manifest = verified_run(path)
        if (i in (0, 8)) != (not disabled) or (i < 8 and disabled in modes):
            raise ValueError("start and end with stock and use every switch combination once")
        modes.add(disabled)
        takes = manifest["samples"]
        identity = [(r["program"], r["layer"], r["pad"], r["velocity"], r["midi_frame"],
                     r["note_off_frame"], r["window_frames"]) for r in takes]
        setup = identity, manifest["preamp"], manifest["jack_period_frames"]
        if i == 0:
            baseline = setup
        elif setup != baseline:
            raise ValueError("different targets, timing or capture settings")
        strikes = []
        for j, take in enumerate(takes):
            if take["sha256"] in seen:
                raise ValueError("reused hardware strike")
            seen.add(take["sha256"])
            clip, _ = load_attack(path, take)
            if i == 0:
                reference.append(ReferenceAudio([clip]))
            shift, attack, _, gain = reference[j].compare(clip, exhaustive=True)
            strikes.append(dict(program=take["program"], layer=take["layer"], pad=take["pad"],
                                velocity=take["velocity"], sha256=take["sha256"], shift_frames=float(shift[0]),
                                attack=float(attack[0]), gain_db=float(gain[0])))
        result.append(dict(disabled=disabled, restored=i == 8, strikes=strikes))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("plan")
    create.add_argument("folder", type=Path)
    create.add_argument("--pad", nargs=3, action="append", required=True, metavar=("PROGRAM", "LAYER", "PAD"))
    create.add_argument("--disable", action="append", choices=SWITCHES, default=[])
    create.add_argument("--velocity", type=int, default=112)
    create.add_argument("--gate-ms", type=int, default=250)
    create.add_argument("--window-ms", type=int, default=3600)
    check = commands.add_parser("compare")
    check.add_argument("manifests", type=Path, nargs=9)
    args = parser.parse_args()
    try:
        if args.command == "plan":
            pads = [(int(p), layer, int(pad)) for p, layer, pad in args.pad]
            events, meta = plan(pads, args.disable, args.velocity, args.gate_ms, args.window_ms)
            write_plan(args.folder, events, meta, 10, 0, meta["program_change_channels"])
        else:
            print(json.dumps(compare(args.manifests), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
