#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Extend a local sound ROM plan with effects-bypassed factory pad fits."""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from fit_pad_mix import assignment_candidates, pad_consensus
from preset_capture import PAD_NOTES, VELOCITIES
from program_coverage import build_coverage, sample_records


def proposals(report, levels, *, include_shared=False):
    if sha256(levels).hexdigest() != report["kit_levels_sha256"]:
        raise ValueError("kit level evidence changed")
    if pad_consensus(report["takes"]) != report["consensus"]:
        raise ValueError("pad consensus differs from observations")
    evidence = json.loads(levels)
    candidates = assignment_candidates(report, evidence)
    if candidates != report["assignment_candidates"]:
        raise ValueError("assignment candidates differ from consensus")
    if include_shared:
        candidates = assignment_candidates(report, evidence, include_shared=True)
    if not candidates:
        raise ValueError("no eligible assignments")
    return candidates


def extend(plan, candidates):
    result = deepcopy(plan)
    kits = result["programs"]["drum_percussion"]
    voices = result["multisamples"]
    for row in candidates:
        program, layer, pad, index = (row[key] for key in ("program", "layer", "pad", "index"))
        if (type(program) is not int or not 0 <= program < min(100, len(kits))
                or layer not in PAD_NOTES or type(pad) is not int or not 1 <= pad <= 12
                or row["note"] != PAD_NOTES[layer][pad - 1]):
            raise ValueError("invalid factory pad or note")
        if type(index) is not int or not 0 <= index < len(voices) or voices[index]["kind"] != "drum":
            raise ValueError(f"missing drum multisample {index}")
        if "candidate_indices" in row:
            result.setdefault("shared_pcm_pads", []).append(
                dict(program=program, layer=layer, pad=pad, candidates=row["candidate_indices"]))
        slot = pad + (12 if layer == "percussion" else 0)
        edits = kits[program].setdefault("pads", [])
        if any(edit["slot"] == slot for edit in edits):
            raise ValueError(f"already edited program {program} slot {slot}")
        controls = row["controls"]
        if (not isinstance(controls, dict) or not {"level", "pan", "tune"} <= controls.keys()
                or controls.keys() - {"level", "pan", "tune", "decay"}
                or any(type(v) is not int for v in controls.values())
                or not 1 <= controls["level"] <= 99 or not 0 <= controls["pan"] <= 100
                or not -12 <= controls["tune"] <= 12 or not 0 <= controls.get("decay", 99) <= 99):
            raise ValueError("invalid bypass controls")
        edits.append(dict(slot=slot, multisample_name=voices[index]["name"], level=controls["level"],
                          pan=controls["pan"], tune=controls["tune"], decay=controls.get("decay", 99),
                          attack=0, filter_frequency=99, output=0, mix_eq=0, effect_send=0))
    return result


def verify(before, after, candidates):
    old_image, old_inventory, baseline = before
    image, inventory, updated = after
    if sample_records(old_image, old_inventory) != sample_records(image, inventory):
        raise ValueError("packed sample records changed")
    expected = {(row["program"], row["layer"], row["pad"], v): row
                for row in candidates for v in VELOCITIES}
    for old, new in zip(baseline["targets"], updated["targets"], strict=True):
        key = tuple(new[k] for k in ("program", "layer", "pad", "velocity"))
        if old == new:
            continue
        row = expected.pop(key, None)
        if (row is None or old["status"] != "no_explicit_assignment"
                or new["status"] != ("shared_pcm" if "candidate_indices" in row else "mapped")
                or new.get("candidate_indices") != row.get("candidate_indices")
                or new["multisample_index"] != row["index"]):
            raise ValueError(f"unexpected mapping change for {key}")
    if expected:
        raise ValueError("incomplete factory mapping")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("fits", type=Path, help="fit_pad_mix.py report with --consensus and --kit-levels")
    parser.add_argument("levels", type=Path)
    parser.add_argument("output", type=Path, help="New plan alongside the original, preserving relative paths")
    parser.add_argument("--include-shared", action="store_true",
                        help="Keep ambiguous IDs only if all packed multisample records are identical")
    args = parser.parse_args()
    try:
        if args.output.parent.resolve() != args.plan.parent.resolve():
            raise ValueError("keep both plans in the same directory")
        original = json.loads(args.plan.read_bytes())
        candidates = proposals(json.loads(args.fits.read_bytes()), args.levels.read_bytes(),
                               include_shared=args.include_shared)
        updated = extend(original, candidates)
        before, after = [build_coverage(plan, args.plan.parent, range(100), VELOCITIES, True)
                         for plan in (original, updated)]
        verify(before, after, candidates)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(updated, stream, indent=2, allow_nan=False)
        print(json.dumps(dict(assignments=len(candidates), rom_sha256=after[2]["rom_sha256"],
                              counts=after[2]["counts"])))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
