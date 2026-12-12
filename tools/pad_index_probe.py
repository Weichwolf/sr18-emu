# SPDX-License-Identifier: GPL-3.0-only
"""Compare factory pads with temporary sound substitutions in the same kit."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import wave

from capture_audio import PRE_ROLL, file_hash, validate_manifest
from preset_capture import PAD_NOTES, VELOCITIES, acquisition
from sample_capture import RATE, sound_message


def attack_candidates(takes, minimum=0.995):
    """Suggest substitutions only when the same index wins at all standard velocities."""
    if not 0 < minimum <= 1:
        raise ValueError("invalid attack correlation threshold")
    groups = defaultdict(list)
    for take in takes:
        if take["layer"] in PAD_NOTES and take["velocity"] in VELOCITIES:
            groups[take["program"], take["layer"], take["pad"]].append(take)

    candidates = {}
    for key, rows in groups.items():
        if {row["velocity"] for row in rows} != set(VELOCITIES):
            continue
        indices = set()
        for row in rows:
            leaders = row.get("attack_leaders", [])
            if not row["usable"] or len(leaders) != 2:
                break
            first, second = leaders
            if (first["index"] == second["index"]
                    or not -1 <= second["attack_correlation"] < minimum <= first["attack_correlation"] <= 1):
                break
            indices.add(first["index"])
        else:
            if len(indices) == 1:
                candidates[key] = indices.pop()
    return candidates


def plan(candidates, velocity=112, gate_ms=350, window_ms=1200):
    """Play each pad twice, changing only its sound index before the second strike."""
    if not candidates or type(velocity) is not int or not 1 <= velocity <= 127:
        raise ValueError("expected pads and a MIDI velocity")
    if type(gate_ms) is not int or gate_ms < 126 or type(window_ms) is not int:
        raise ValueError("hold the note through both 60 ms windows and the 6 ms alignment margin")
    targets = set()
    for (program, layer, pad), index in candidates.items():
        if (type(program) is not int or not 0 <= program < 100 or layer not in PAD_NOTES
                or type(pad) is not int or not 1 <= pad <= 12 or type(index) is not int or not 1 <= index <= 583):
            raise ValueError("invalid factory pad or drum sound")
        targets.add((program, layer, pad, PAD_NOTES[layer][pad - 1], velocity))
    original, meta = acquisition(sorted({p for p, _, _ in candidates}), {"drum": 10, "percussion": 10},
                                 range(1, 13), [], [velocity], 2, window_ms, 650, 0, ["drum", "percussion"],
                                 bypass_effects=True, pad_gate_ms=gate_ms, mapped=targets)
    events = []
    offset = 0
    cursor = 0
    for take in meta["takes"]:
        start = take["midi_frame"]
        while original[cursor][0] < start:
            frame, *data = original[cursor]
            events.append((frame + offset, *data))
            cursor += 1
        if take["repeat"] == 2:
            layer, pad = take["layer"], take["pad"]
            index = candidates[take["program"], layer, pad]
            message = sound_message(layer, pad, index)
            events.append((start + offset, len(message), *message))
            offset += RATE // 4
            take["requested_multisample_index"] = index
        take["midi_frame"] += offset
        take["note_off_frame"] += offset
    events.extend((frame + offset, *data) for frame, *data in original[cursor:])
    meta.update(profile="preset-index-test", seconds=meta["seconds"] + (offset + RATE - 1) // RATE)
    return events, meta


def verify_schedule(samples, events):
    """Require the entire bypass, kit, strike, sound and restoration sequence."""
    if not samples:
        raise ValueError("empty pad index test")
    first = samples[0]
    gate = first["note_off_frame"] - first["midi_frame"]
    candidates = {(s["program"], s["layer"], s["pad"]): s["requested_multisample_index"]
                  for s in samples if "requested_multisample_index" in s}
    expected, meta = plan(candidates, first["velocity"], round(gate * 1000 / RATE),
                          round(first["window_frames"] * 1000 / RATE))
    if expected != events or len(samples) != len(meta["takes"]):
        raise ValueError("pad test differs from the expected MIDI schedule")
    for row, take in zip(samples, meta["takes"], strict=True):
        if (any(row.get(k) != v for k, v in take.items())
                or ("requested_multisample_index" in row) != (take["repeat"] == 2)):
            raise ValueError("pad test strike does not match its MIDI events")


def verified_probe(path):
    """Validate the capture, the paired edits and the origin of every extracted strike."""
    manifest = json.loads(path.read_text())
    validate_manifest(path, manifest)
    folder = path.parents[1]
    if manifest["profile"] != "preset-index-test":
        raise ValueError("expected a factory pad index test")
    for name, field in (("events.txt", "events"), ("capture-plan.json", "plan"), ("octa-5-6-raw.wav", "capture")):
        if file_hash(folder / name) != manifest[field + "_sha256"]:
            raise ValueError(f"changed capture evidence in {name}")
    events = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
    rows = manifest["samples"]
    verify_schedule(rows, events)
    with wave.open(str(folder / "octa-5-6-raw.wav"), "rb") as raw:
        for row in rows:
            if not row["usable"] or file_hash(path.parent / row["file"]) != row["sha256"]:
                raise ValueError("incomplete or changed index test strike")
            raw.setpos(row["midi_frame"] - PRE_ROLL)
            frames = row["window_frames"] + PRE_ROLL
            with wave.open(str(path.parent / row["file"]), "rb") as clip:
                if clip.getnframes() != frames or clip.readframes(frames) != raw.readframes(frames):
                    raise ValueError("extracted strike differs from the original capture")
    return manifest


def compare(path):
    """Measure paired attacks and report inaudible second windows explicitly."""
    from match_preset_audio import ReferenceAudio, load_attack

    rows = verified_probe(path)["samples"]
    results = []
    for original, edited in zip(rows[::2], rows[1::2], strict=True):
        source, _ = load_attack(path, original)
        other, _ = load_attack(path, edited)
        shift, early, late, gain = ReferenceAudio([source]).compare(other, fractional=True)
        results.append(dict(program=original["program"], layer=original["layer"], pad=original["pad"],
                            velocity=original["velocity"], index=edited["requested_multisample_index"],
                            original_sha256=original["sha256"], edited_sha256=edited["sha256"],
                            shift_frames=float(shift[0]), attack=float(early[0]), gain_db=float(gain[0]),
                            second=None if math.isnan(late[0]) else float(late[0])))
    return results


def main():
    from sample_capture import write_plan

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("plan")
    create.add_argument("output", type=Path)
    inputs = create.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--pad", action="append", nargs=4, metavar=("PROGRAM", "LAYER", "PAD", "INDEX"))
    inputs.add_argument("--attacks", type=Path, help="Dry factory report from match_preset_audio.py --attack-leaders")
    create.add_argument("--velocity", type=int, default=112)
    create.add_argument("--gate-ms", type=int, default=350)
    create.add_argument("--window-ms", type=int, default=1200)
    check = commands.add_parser("compare")
    check.add_argument("manifest", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "compare":
            print(json.dumps(compare(args.manifest), indent=2, allow_nan=False))
        else:
            if args.attacks:
                report = json.loads(args.attacks.read_text())
                if report["reference_profile"] != "dry":
                    parser.error("expected an indexed dry corpus comparison")
                choices = attack_candidates(report["takes"])
            else:
                choices = {(int(p), layer, int(pad)): int(index) for p, layer, pad, index in args.pad}
                if len(choices) != len(args.pad):
                    parser.error("duplicate factory pad")
            events, meta = plan(choices, args.velocity, args.gate_ms, args.window_ms)
            write_plan(args.output, events, meta, 10, 0, meta["program_change_channels"])
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
