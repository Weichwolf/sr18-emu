#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Find unchanged drum records across two reference kit calibrations."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from struct import error as StructError

from fit_kit_levels import level_table
from program_coverage import sample_records
from sound_rom import inspect


def reference(image, program):
    inventory = inspect(image)
    kits = inventory["program_tables"]["drum_percussion"]["programs"]
    if not 0 <= program < len(kits):
        raise ValueError("reference kit outside the drum program table")
    records = sample_records(image, inventory)
    if len(records) != len(inventory["samples"]):
        raise ValueError("ambiguous sample names")
    layers = {}
    for voice in inventory["multisamples"][:inventory["first_bass_multisample_index"]]:
        for layer in voice["layers"]:
            index = layer["sample_index"]
            if index is None:
                continue
            sample = inventory["samples"][index]
            key = voice["index"], layer["slot"]
            # Packing can move a sample to a different directory entry.
            controls = {k: v for k, v in layer.items() if k != "sample_index"}
            layers[key] = (sample["name"], controls, voice["velocity_to_start"],
                           voice["velocity_to_filter"], voice["instrument_type"])
    return kits[program]["drum_bass_level"], records, layers


def compare(gains, before, after):
    old_level, old_records, old_layers = before
    level, records, layers = after
    if not all(0 < value < len(gains) for value in (old_level, level)):
        raise ValueError("expected two audible reference levels")
    matches = {}
    for key, layer in layers.items():
        name = layer[0]
        if old_layers.get(key) == layer and old_records[name] == records[name]:
            matches.setdefault(name, []).append(dict(index=key[0], slot=key[1]))
    return dict(previous_level=old_level, current_level=level,
                previous_gain=gains[old_level], current_gain=gains[level],
                reference_delta_db=20 * math.log10(gains[old_level] / gains[level]),
                unchanged_layers=matches)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--program", type=int, default=0)
    args = parser.parse_args()
    try:
        firmware, previous, current = [path.read_bytes() for path in (args.firmware, args.previous, args.current)]
        report = compare(level_table(firmware), reference(previous, args.program), reference(current, args.program))
        report.update(program=args.program, firmware_sha256=hashlib.sha256(firmware).hexdigest(),
                      previous_sha256=hashlib.sha256(previous).hexdigest(),
                      current_sha256=hashlib.sha256(current).hexdigest())
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, StructError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
