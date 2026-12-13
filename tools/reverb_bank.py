#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build a diagnostic SR-18 ROM with measured reverb networks."""

import argparse
from copy import deepcopy
import json
from pathlib import Path

from capture_audio import file_hash
from effect_directory import decode_record, directory
from kit_effects import GATE_TIMES, NETWORK_PROBES, gate_properties
from preset_coverage import VELOCITIES
from program_coverage import build_coverage, sample_records
from sample_capture import SYSEX_HEADER, property_message
from sound_rom import inspect

# Predelay, early stage count and early level. Unresolved levels use
# the minimum for this experiment. Leave the unmeasured kit 85 alone.
EARLY = {
    0: (19, 0, -3), 1: (3, 1, 0), 3: (107, 0, 0), 5: (20, 0, 0),
    8: (33, 1, -21), 10: (29, 2, 0), 11: (0, 2, None), 12: (9, 2, 0),
    13: (50, 1, None), 14: (34, 2, -28), 17: (30, 2, -25), 20: (4, 0, -1),
    25: (9, 2, 0), 27: (13, 2, 0), 30: (208, 2, 0), 32: (15, 2, -15),
    39: (0, 2, None), 40: (73, 1, -16), 82: (9, 2, 0), 95: (50, 1, None),
    97: (24, 2, -23),
}


# Reference programs by MIDI program number. The disabled copy on 85
# retains the parameters that become audible when reverb is enabled.
KIT_REVERB = (
     0,  1,  1,  3,  1,  5,  3,  5,  8,  1,
    10, 11, 12, 13, 14,  1, 12, 17, 14,  3,
    20,  5, 14, 10, 17, 25, 12, 27,  1, 27,
    30, 13, 32,  1,  5,  0,  3, 17, 30, 39,
    40, 12,  1, 13,  1,  3, 40, 13, 10,  0,
    17,  0, 11, 13,  1,  1,  5, 10,  1, 17,
     3,  3,  3, 10,  0, 10,  1,  1, 10, 14,
    17,  5,  5, 14,  3, 20,  5,  0, 17, 30,
    40, 13, 82, 30, 30, 85, 13, 39, 17, 14,
    14, 40, 30, 10,  1, 95, 20, 97,  1,  3,
)


def assignments(all_kits):
    return dict(enumerate(KIT_REVERB)) if all_kits else {p: p for p in EARLY}


def cutoffs(path):
    """Require a resolved filter pair per measured kit, with zero denoting bypass."""
    rows = json.loads(path.read_text())
    result = {}
    for row in rows:
        program = row["program"]
        if program in result or not row["resolved"] or row["best"]["error"] >= .001:
            raise ValueError("duplicate or unresolved reverb filter measurement")
        pair = tuple(round(row["best"][name]) for name in ("highpass_hz", "lowpass_hz"))
        if any(value != 0 and not 50 <= value <= 20000 for value in pair):
            raise ValueError("reverb filter cutoff outside the firmware range")
        result[program] = pair
    if result.keys() != EARLY.keys():
        raise ValueError("incomplete filter measurements")
    return result


# Diagnostic thresholds estimated at the detector input on the current sample bank.
DETECTOR_DB = {11: -56, 12: -71, 13: -70, 25: -73, 39: -55, 82: -72, 95: -71}


def gate_arguments(parser):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--gates", choices=("hardware", "detector"))
    group.add_argument("--gate-offset-db", type=int, dest="gates", metavar="DB",
                       help="Add this signed dB offset to every measured gate threshold")


def parameters(program, filters=None, gates=None):
    if program == 85:
        return [0, *parameters(0, filters, gates)[1:]]
    feedback, damping, width, combs, stages = NETWORK_PROBES[program]
    delay, count, level = EARLY[program]
    hp, lp = filters[program] if filters is not None else (0, 0)
    gate = [0, -90, 0, 0, 0]
    if gates is not None:
        offset = type(gates) is int
        if filters is None or (not offset and gates not in ("hardware", "detector")):
            raise ValueError("expected measured filters and a known gate profile")
        if program in GATE_TIMES:
            fields = gate_properties(program)
            if gates == "detector":
                fields[16] = DETECTOR_DB[program]
            elif offset:
                fields[16] += gates
                if not -90 <= fields[16] <= 0:
                    raise ValueError("gate threshold outside -90 to 0 dB")
            gate = [1, *(fields[i] for i in range(16, 20))]
    return [1, 0, int(hp > 0), hp or 50, int(lp > 0), lp or 20000,
            feedback, damping, width, delay, count,
            -90 if level is None else level, combs, stages, *gate]


def packet(program, filters=None, gates=None):
    values = parameters(program, filters, gates)
    # The ROM holds a single SysEx packet. The capture encoder handles
    # up to 11 properties per invocation.
    first = property_message(dict(enumerate(values[:11], 1)))
    second = property_message(dict(enumerate(values[11:], 12)))
    return first[:-1] + second[len(SYSEX_HEADER):]


def prepare(source, output, filters=None, gates=None, all_kits=False):
    plan = deepcopy(source)
    kits = plan["programs"]["drum_percussion"]
    tables = plan.setdefault("effect_presets", {})
    if tables.get("reverb") or any(k.get("header", {}).get("reverb_preset") for k in kits):
        raise ValueError("expected a baseline without reverb assignments")
    mapping = assignments(all_kits)
    if all_kits and (filters is None or gates is None):
        raise ValueError("full assignments require measured filters and gates")
    if len(kits) != 100 or any(kits[p]["header"]["midi_program_number"] != p for p in mapping):
        raise ValueError("unexpected MIDI program order")
    records = []
    selectors = {}
    for program in sorted(set(mapping.values())):
        path = output / f"rev{program:02}.syx"
        path.write_bytes(packet(program, filters, gates))
        records.append(dict(name=f"R{program:02}", record=str(path.resolve())))
        selectors[program] = len(records)
    for kit, program in mapping.items():
        kits[kit]["header"]["reverb_preset"] = selectors[program]
    tables["reverb"] = records
    return plan


def build_bank(firmware, baseline, output, filters=None, gates=None, all_kits=False):
    entries = directory(firmware.read_bytes())["reverb"]
    source = json.loads((baseline / "rom-plan.json").read_text())
    previous = (baseline / "pads.rom").read_bytes()
    coverage = json.loads((baseline / "coverage.json").read_text())
    output.mkdir(parents=True, exist_ok=False)
    plan = prepare(source, output, filters, gates, all_kits)
    image, inventory, report = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if sample_records(image, inventory) != sample_records(previous, inspect(previous)):
        raise ValueError("changed sample headers or PCM")
    if report["targets"] != coverage["targets"]:
        raise ValueError("changed pad assignments")
    programs = inventory["program_tables"]["drum_percussion"]["programs"]
    presets = inventory["effect_tables"]["reverb"]["presets"]
    mapping = assignments(all_kits)
    for program, preset in zip(sorted(set(mapping.values())), presets, strict=True):
        data = bytes.fromhex(preset["sysex_hex"])
        if any(programs[k]["reverb_preset"] != preset["preset_index"]
               for k, reference in mapping.items() if reference == program):
            raise ValueError("wrong reverb selector")
        if list(decode_record(data, entries).values()) != parameters(program, filters, gates):
            raise ValueError("wrong reverb parameters")
    for table in (plan["samples"], *plan["programs"].values(), *plan["effect_presets"].values()):
        for spec in table:
            for field in ("record", "wav"):
                if field in spec:
                    spec[field] = str((baseline / spec[field]).resolve())
    (output / "pads.rom").write_bytes(image)
    (output / "rom-plan.json").write_text(json.dumps(plan, indent=2))
    (output / "coverage.json").write_text(json.dumps(report, indent=2))
    return file_hash(output / "pads.rom")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("firmware", "baseline", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--filters", type=Path, help="Measured reverb_filters.py report")
    gate_arguments(parser)
    parser.add_argument("--all-kits", action="store_true")
    args = parser.parse_args()
    print(build_bank(args.firmware, args.baseline, args.output,
                     cutoffs(args.filters) if args.filters else None, args.gates, args.all_kits))
