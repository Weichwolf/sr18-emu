#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Reconstruct a mono velocity layer from a verified twelve-strike tail probe."""

import argparse
import json
from pathlib import Path
import wave

from capture_audio import file_hash
from drum_switch_bank import attack_start
from pad_send_bank import write_bank
from pad_source import average_anchor
from pad_tail import analyze
from preset_capture import VELOCITIES
from program_coverage import build_coverage, sample_records
from sound_rom import inspect
from stock_replay import read


def layer_name(voices, index):
    if type(index) is not int or not 0 <= index < len(voices):
        raise ValueError("invalid tail probe index")
    voice = voices[index]
    if voice["kind"] != "drum":
        raise ValueError("expected a drum or percussion index")
    layer, = [t for t in voice["layers"] if t["velocity"][0] <= 112 <= t["velocity"][1]]
    name = layer["sample"]
    if sum(t["sample"] == name for v in voices for t in v["layers"]) != 1:
        raise ValueError("tail record shared by multiple layers")
    return name


def build(baseline, manifest, firmware, output, rate, duration_ms):
    if not 1 <= duration_ms <= 2500 or not 1 <= rate <= 44100:
        raise ValueError("expected a positive rate and a duration within the dry gate")
    probe = analyze(manifest, firmware)
    plan = read(baseline / "rom-plan.json")
    coverage = read(baseline / "coverage.json")
    old = (baseline / "pads.rom").read_bytes()
    inventory = inspect(old)
    if coverage["rom_sha256"] != inventory["sha256"]:
        raise ValueError("unrelated coverage")
    name = layer_name(plan["multisamples"], probe["index"])
    spec, = [t for t in plan["samples"] if t["name"] == name]
    record, = [t for t in inventory["samples"] if t["name"] == name]
    if record["channel_count"] != 1 or "loop_frame" in spec:
        raise ValueError("expected a mono one-shot")
    pcm = average_anchor(manifest, probe["sha256"], rate, probe["gain_db"], duration_ms, refine=True)
    start = attack_start(pcm[:, 0], rate, crossing=True)
    trimmed = pcm[start:, 0].copy()
    trimmed[0] = 0
    directory = output.with_name(output.name + "-pcm")
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / "tail.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, rate, len(trimmed), "NONE", "not compressed"))
        stream.writeframes(trimmed.tobytes())
    spec.update(wav=str(path.resolve()), frames=[0, len(trimmed)], sha256=file_hash(path))
    image, decoded, updated = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    before, after = sample_records(old, inventory), sample_records(image, decoded)
    if (updated["targets"] != coverage["targets"] or before.keys() != after.keys()
            or {k for k in before if before[k] != after[k]} != {name}):
        raise ValueError("unexpected change to other samples or mappings")
    write_bank(plan, baseline, output, image, updated)
    return dict(baseline=inventory["sha256"], sha256=decoded["sha256"], record=name,
                trimmed_frames=start, frames=len(trimmed), rate=rate, probe=probe)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "manifest", "firmware", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--rate", type=int, required=True)
    parser.add_argument("--duration-ms", type=int, required=True)
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
