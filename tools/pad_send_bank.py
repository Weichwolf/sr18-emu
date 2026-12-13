#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack measured pad sends, checking every other ROM byte."""

import argparse
import json
from pathlib import Path

from capture_audio import file_hash
from pad_send import curve, identify
from preset_coverage import VELOCITIES
from program_coverage import build_coverage
from sound_rom import PROGRAM_HEADER_BYTES, PROGRAM_PAD_BYTES, inspect


def assignments(report):
    bass = report.get("layer") == "bass"
    layers = {"bass": 1} if bass else {"drum": 12, "percussion": 12}
    controls = report["calibration"]
    reference = curve(controls)
    seen = {row["sha256"] for row in controls}
    if len(seen) != 100:
        raise ValueError("reused calibration audio")
    values = {}
    for row in report["rows"]:
        if row["sha256"] in seen:
            raise ValueError("reused pad measurement")
        seen.add(row["sha256"])
        if row["value"] is None:
            raise ValueError("unresolved pad send")
        program, layer, pad = row["program"], row["layer"], row["pad"]
        if not (0 <= program < 100 and layer in layers and 1 <= pad <= layers[layer]):
            raise ValueError("invalid pad address")
        key = program, pad + (12 if layer == "percussion" else 0)
        fit = identify(row, reference)
        if key in values or fit["value"] is None or any(row[k] != v for k, v in fit.items()):
            raise ValueError("duplicate, unresolved or changed pad send")
        values[key] = fit["value"]
    programs = sorted({p for p, _ in values})
    if not programs or report["programs"] != programs or len(values) != sum(layers.values()) * len(programs):
        raise ValueError("incomplete pad send survey")
    return values


def verify_sends(programs, report):
    """Read back logical pad addresses independently of physical slot ordering."""
    expected = {(r["program"], r["layer"], r["pad"]): r["value"] for r in report["rows"]}
    decoded = {}
    for kit in programs:
        number = kit["midi_program_number"]
        if number not in report["programs"]:
            continue
        for pad in kit["pads"]:
            key = number, pad["layer"], pad["pad"]
            if key in decoded:
                raise ValueError("duplicate decoded pad address")
            decoded[key] = pad["effect_send"]
    if expected != decoded:
        raise ValueError("decoded pad sends differ from measurements")


def build(baseline, measurements, output):
    report = json.loads(measurements.read_text())
    values = assignments(report)
    table = "bass" if report.get("layer") == "bass" else "drum_percussion"
    plan = json.loads((baseline / "rom-plan.json").read_text())
    original = bytearray((baseline / "pads.rom").read_bytes())
    coverage = json.loads((baseline / "coverage.json").read_text())
    inventory = inspect(bytes(original))
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline coverage does not match ROM")
    programs = inventory["program_tables"][table]["programs"]
    edits = plan["programs"][table]
    changed = 0
    for (program, slot), value in values.items():
        kit = programs[program]
        if kit["midi_program_number"] != program or (table == "drum_percussion" and not kit["reverb_preset"]):
            raise ValueError("unexpected program order or missing reverb selector")
        pad, = [p for p in edits[program]["pads"] if p["slot"] == slot]
        pad["effect_send"] = value
        offset = kit["offset"] + PROGRAM_HEADER_BYTES + slot * PROGRAM_PAD_BYTES - 1
        changed += original[offset] != value
        original[offset] = value
    image, inventory, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if image != original or rebuilt["targets"] != coverage["targets"]:
        raise ValueError("unexpected changes outside pad send bytes")
    verify_sends(inventory["program_tables"][table]["programs"], report)
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(sha256=file_hash(output / "pads.rom"), changed_bytes=changed, measured=len(values))


def write_bank(plan, baseline, output, image, rebuilt):
    for table in (plan["samples"], *plan["programs"].values(), *plan["effect_presets"].values()):
        for item in table:
            for key in ("record", "wav"):
                if key in item:
                    item[key] = str((baseline / item[key]).resolve())
    output.mkdir(parents=True, exist_ok=False)
    (output / "pads.rom").write_bytes(image)
    (output / "rom-plan.json").write_text(json.dumps(plan, indent=2))
    (output / "coverage.json").write_text(json.dumps(rebuilt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "measurements", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(build(**vars(args))))
