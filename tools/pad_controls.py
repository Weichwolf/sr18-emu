#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Measure level and pan and check cumulative edits on one factory pad."""

import argparse
import json
import math
from pathlib import Path

from pad_index_probe import verified_capture
from preset_capture import PAD_NOTES, acquisition
from sample_capture import RATE, pad_selection, property_message, write_plan


def plan(program, layer, pad, tune, gate_ms=650, window_ms=1600):
    """Keep the factory sound selected and restore the preset after six strikes."""
    if (type(program) is not int or not 0 <= program <= 99 or layer not in PAD_NOTES
            or type(pad) is not int or not 1 <= pad <= 12
            or type(tune) is not int or not -12 <= tune <= 12):
        raise ValueError("invalid factory pad or tune")
    edits = [{}, {40: 72, 41: 50}, {42: tune}, {43: 0}, {44: 0}, {46: 99}]
    original, meta = acquisition([program], dict(drum=10, percussion=10), [pad], [], [112],
                                 len(edits), window_ms, 650, 0, [layer], bypass_effects=True,
                                 pad_gate_ms=gate_ms)
    events = []
    offset = cursor = 0
    for take, edit in zip(meta["takes"], edits, strict=True):
        on = take["midi_frame"]
        while original[cursor][0] < on:
            frame, *data = original[cursor]
            events.append((frame + offset, *data))
            cursor += 1
        if edit:
            for fields in (pad_selection(layer, pad), edit):
                message = property_message(fields)
                events.append((on + offset, len(message), *message))
                offset += RATE // 5
        take.update(midi_frame=on + offset, note_off_frame=take["note_off_frame"] + offset, edit=edit)
    events.extend((frame + offset, *data) for frame, *data in original[cursor:])
    meta.update(profile="pad-parameter-test", seconds=meta["seconds"] + offset // RATE)
    return events, meta


def strikes(folder, events, meta):
    path = folder / "extracted/manifest.json"
    manifest = verified_capture(path, "pad-parameter-test")
    expected = json.loads(json.dumps(meta))
    payload = "".join(" ".join(map(str, event)) + "\n" for event in events)
    if ((folder / "events.txt").read_text() != payload
            or json.loads((folder / "capture-plan.json").read_text()) != expected
            or any(manifest[k] != expected[k] for k in ("effect_properties", "program_change_channels"))):
        raise ValueError("capture differs from requested control sequence")
    rows = manifest["samples"]
    if len({row["sha256"] for row in rows}) != len(rows):
        raise ValueError("repeated control strike")
    for row, take in zip(rows, expected["takes"], strict=True):
        if any(row[k] != value for k, value in take.items()):
            raise ValueError("mislabeled control strike")
    return path, rows


def analyze(folder, firmware, events, meta, *, shared_onset=False):
    from fit_kit_levels import level_table
    from fit_pad_mix import fit_pair, pan_ratios
    from match_preset_audio import ReferenceAudio, load_attack, paired_attacks

    path, rows = strikes(folder, events, meta)
    clips = [] if shared_onset else [load_attack(path, row)[0] for row in rows]

    def adjacent(index):
        if shared_onset:
            x, y, onsets = paired_attacks(path, rows[index - 1], rows[index])
            return x, y, dict(detected_onsets=onsets, window_onset=min(onsets))
        return clips[index - 1], clips[index], {}

    factory, centered, timing = adjacent(1)
    ratios = pan_ratios(level_table(firmware.read_bytes()), 72, 50)
    mix = fit_pair(centered, factory, ratios, .12, short_attack=True, exhaustive=True)
    mix.update(timing)
    changes = []
    for index in range(2, len(rows)):
        previous, current, timing = adjacent(index)
        shift, attack, second, gain = ReferenceAudio([previous]).compare(current, exhaustive=True)
        changes.append(dict(timing, edit=rows[index]["edit"], shift_frames=float(shift[0]),
                            attack=float(attack[0]), gain_db=float(gain[0]),
                            second=float(second[0]) if math.isfinite(second[0]) else None))
    return dict(mix=mix, changes=changes, strikes=[row["sha256"] for row in rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("program", type=int)
    parser.add_argument("layer", choices=PAD_NOTES)
    parser.add_argument("pad", type=int)
    parser.add_argument("tune", type=int)
    parser.add_argument("--gate-ms", type=int, default=650)
    parser.add_argument("--window-ms", type=int, default=1600)
    parser.add_argument("--shared-onset", action="store_true",
                        help="Compare each adjacent pair from the earlier MIDI-relative crossing.")
    parser.add_argument("--analyze", type=Path, metavar="FIRMWARE",
                        help="Check a completed capture and fit level and pan using the local loader.")
    args = parser.parse_args()
    if args.shared_onset and not args.analyze:
        parser.error("--shared-onset requires --analyze")
    try:
        events, meta = plan(args.program, args.layer, args.pad, args.tune, args.gate_ms, args.window_ms)
        if args.analyze:
            result = analyze(args.folder, args.analyze, events, meta, shared_onset=args.shared_onset)
            print(json.dumps(result, indent=2, allow_nan=False))
        else:
            write_plan(args.folder, events, meta, 10, 0, meta["program_change_channels"])
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
