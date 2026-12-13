#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack the seven measured drum maps and three new hard strikes."""

import argparse
import json
from pathlib import Path
import wave

from capture_audio import file_hash
from drum_switches import measure, strikes
from drum_velocity import VELOCITIES, assign_ranges
from fit_kit_levels import level_table
from pad_send_bank import write_bank
from pad_source import anchor_gain_db, average_anchor
from program_coverage import build_coverage, mono_reductions, sample_records
from sound_rom import inspect
from stock_replay import read

INDICES = (179, 198, 413, 437, 439, 487, 488)
HARD = {i: f"D{i}H" for i in (413, 487, 488)}


def resolved_targets(inventory, targets):
    """Packing sorts the directory by name. Resolve indices before comparing banks."""
    names = [sample["name"] for sample in inventory["samples"]]
    for row in targets:
        indices = row["sample_indices"]
        if any(type(i) is not int or not 0 <= i < len(names) for i in indices):
            raise ValueError("invalid sample directory index")
        yield dict(row, sample_indices=[names[i] for i in indices])


def normalize_refits(plan):
    layers = plan["multisamples"][487]["layers"]
    names = {t["sample"] for t in layers}
    if names != {"OF", "OG"}:
        raise ValueError("unexpected refit sources")
    for sample in plan["samples"]:
        if sample["name"] in names:
            if "source_gain_db" in sample:
                raise ValueError("refit already has a gain adjustment")
            sample["source_gain_db"] = -5.200579569706381
    return names


def build(baseline, firmware, training, output, folders, normalize=False):
    plan = read(baseline / "rom-plan.json")
    coverage = read(baseline / "coverage.json")
    original = (baseline / "pads.rom").read_bytes()
    inventory = inspect(original)
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline coverage does not match ROM")
    reports = measure(plan, INDICES, folders, HARD)
    if any("unresolved" in row for row in reports):
        raise ValueError("unresolved drum switches")
    assignments = {row["index"]: row["ranges"] for row in reports}
    if assignments[437] != assignments[439]:
        raise ValueError("ambiguous factory pads require separate identification")
    used = {r["sha256"] for report in reports for r in report["rows"]}
    sources = {i: [] for i in HARD}
    for i, v, digest, _ in strikes([training], HARD):
        if digest in used or v != 127:
            raise ValueError("expected separate velocity 127 sources")
        sources[i].append(digest)
    if any(len(rows) != 2 for rows in sources.values()):
        raise ValueError("expected two dry repeats per new layer")
    gains = level_table(firmware.read_bytes())
    manifest = training / "extracted" / "manifest.json"
    metadata = read(manifest)
    bass, = [s for s in plan["samples"] if s["name"] == "B601N043"]
    bass["channels"] = 1
    changes = {"B601N043"}
    if normalize:
        changes.update(normalize_refits(plan))
    pcm_dir = output.with_name(output.name + "-pcm")
    pcm_dir.mkdir(parents=True, exist_ok=False)
    for i, name in HARD.items():
        take, = [s for s in metadata["samples"] if s["sha256"] == sources[i][0]]
        gain = anchor_gain_db(metadata, take, gains)
        pcm = average_anchor(manifest, sources[i], 20000, gain, 300 if i == 413 else 470)
        wav = pcm_dir / (name + ".wav")
        with wave.open(str(wav), "wb") as clip:
            clip.setparams((1, 2, 20000, len(pcm), "NONE", "not compressed"))
            clip.writeframes(pcm.tobytes())
        plan["samples"].append(dict(name=name, wav=str(wav.resolve()), frames=[0, len(pcm)],
                                    sha256=file_hash(wav), source_gain_db=-5.200579569706381))
    plan = assign_ranges(plan, assignments)
    image, updated, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    before = sample_records(original, inventory)
    after = sample_records(image, updated)
    old_targets = list(resolved_targets(inventory, coverage["targets"]))
    new_targets = list(resolved_targets(updated, rebuilt["targets"]))
    if (after.keys() - before.keys() != set(HARD.values())
            or {s for s in before if after.get(s) != before[s]} != changes
            or old_targets != new_targets):
        raise ValueError("unexpected sample or assignment changes")
    reduction, = mono_reductions(original, inventory, image, updated)
    if reduction["name"] != "B601N043" or reduction["rms_error_pcm16"] > 2:
        raise ValueError("unexpected stereo loss")
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(rom_sha256=rebuilt["rom_sha256"], sources=sources, reduction=reduction, switches=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "firmware", "training", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--normalize", action="store_true", help="Apply the level 84 to 98 correction to OF and OG")
    parser.add_argument("folders", type=Path, nargs="+")
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
