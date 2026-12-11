#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Audit explicit factory assignments and packed layers against stock MIDI targets."""

import argparse
from collections import Counter
import json
from pathlib import Path
from struct import error as StructError
import wave

from build_sound_rom import build
from preset_coverage import VELOCITIES, targets
from sound_rom import inspect


def program_coverage(plan, directory, programs, velocities, *, align_pcm=False):
    image, _ = build(plan, directory, align_pcm=align_pcm)
    inventory = inspect(image)
    assignments = {}
    for group, table in inventory["program_tables"].items():
        specs = plan["programs"].get(group, [])
        for spec, program in zip(specs, table["programs"], strict=True):
            # The template can contain valid placeholder links for every pad.
            for edit in spec.get("pads", []):
                if "multisample_name" not in edit:
                    continue
                pad = program["pads"][edit["slot"] - 1]
                key = group, program["index"], edit["slot"]
                assignments[key] = program, pad

    rows = []
    for program, layer, pad, note, velocity in targets(programs, velocities):
        if layer == "bass":
            group, slot, key = "bass", 1, note
        else:
            group = "drum_percussion"
            slot = pad + 12 if layer == "percussion" else pad
            key = 64
        row = dict(program=program, layer=layer, pad=pad, note=note, velocity=velocity)
        rows.append(row)
        assignment = assignments.get((group, program, slot))
        if assignment is None:
            row["status"] = "no_explicit_assignment"
            continue
        header, controls = assignment
        index = controls["multisample_index"]
        voice = inventory["multisamples"][index]
        row["multisample_index"] = index
        volume = header["percussion_level" if layer == "percussion" else "drum_bass_level"]
        if header["midi_program_number"] != program:
            row["status"] = "program_number_mismatch"
        elif not volume or not controls["level"]:
            row["status"] = "muted"
        else:
            row["sample_indices"] = [
                part["sample_index"] for part in voice["layers"]
                if part["sample_index"] is not None and 0 < part["level"] <= 99
                and part["velocity_low"] <= velocity <= part["velocity_high"]
                and part["key_low"] <= key <= part["key_high"]
            ]
            row["status"] = "mapped" if row["sample_indices"] else "missing_layer"
    return {"rom_sha256": inventory["sha256"], "targets": rows,
            "counts": Counter(row["status"] for row in rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Sound ROM build plan")
    parser.add_argument("--zero-crossings", action="store_true", help="Use the aligned ROM build")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        report = program_coverage(plan, args.plan.parent, range(100), VELOCITIES,
                                  align_pcm=args.zero_crossings)
    except (OSError, ValueError, TypeError, KeyError, ImportError, EOFError, wave.Error, StructError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
