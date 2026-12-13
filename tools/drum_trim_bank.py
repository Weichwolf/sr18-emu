#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Trim verified drum lead-ins without changing samples outside the selected set."""

import argparse
import json
from pathlib import Path

from drum_switch_bank import trim_attacks, verify_trim
from pad_send_bank import write_bank
from program_coverage import VELOCITIES, build_coverage, sample_records
from sound_rom import inspect
from stock_replay import read


def selected_names(voices, indices, velocity):
    if (not indices or len(set(indices)) != len(indices) or type(velocity) is not int
            or not 1 <= velocity <= 127):
        raise ValueError("expected distinct drum indices and a MIDI velocity")
    names = {}
    for i in indices:
        if type(i) is not int or not 0 <= i < len(voices) or voices[i]["kind"] != "drum":
            raise ValueError("invalid drum index")
        layer, = [r for r in voices[i]["layers"] if r["velocity"][0] <= velocity <= r["velocity"][1]]
        names[i] = layer["sample"]
    selected = set(names.values())
    for i, voice in enumerate(voices):
        for layer in voice["layers"]:
            if layer["sample"] in selected and names.get(i) != layer["sample"]:
                raise ValueError("every shared record needs a probe on each index")
    return names


def pack(baseline, output, plan, names, *, mode="crossing"):
    raw = (baseline / "pads.rom").read_bytes()
    before = inspect(raw)
    coverage = read(baseline / "coverage.json")
    if coverage["rom_sha256"] != before["sha256"]:
        raise ValueError("unrelated coverage")
    offsets = {}
    if names:
        directory = output.with_name(output.name + "-pcm")
        directory.mkdir(parents=True, exist_ok=False)
        offsets = trim_attacks(plan, baseline, directory, mode, names=names)
    image, after, updated = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    old, new = sample_records(raw, before), sample_records(image, after)
    for name, frames in offsets.items():
        verify_trim(old.pop(name), new.pop(name), frames)
    if updated["targets"] != coverage["targets"] or old != new:
        raise ValueError("changed anchor assignments or unrelated packed samples")
    write_bank(plan, baseline, output, image, updated)
    return before["sha256"], after["sha256"], offsets


def build(baseline, output, indices, velocity):
    plan = read(baseline / "rom-plan.json")
    names = selected_names(plan["multisamples"], indices, velocity)
    old, new, offsets = pack(baseline, output, plan, set(names.values()))
    probes = [dict(index=i, sample=name, rows=[]) for i, name in names.items()]
    return dict(baseline=old, rom_sha256=new, trimmed_frames=offsets, velocity=velocity,
                switches=probes, sources={})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--indices", nargs="+", type=int, required=True)
    parser.add_argument("--velocity", type=int, required=True)
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
