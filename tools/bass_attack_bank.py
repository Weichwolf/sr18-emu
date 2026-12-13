#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack the B600N060 attack and audit the unchanged loop and other samples."""

import argparse
import json
from pathlib import Path
import wave

from bass_stereo_attack import recover
from capture_audio import file_hash
from pad_send_bank import write_bank
from preset_coverage import VELOCITIES
from program_coverage import build_coverage
from sound_rom import inspect


def build(baseline, manifest, wav, output):
    plan = json.loads((baseline / "rom-plan.json").read_text())
    coverage = json.loads((baseline / "coverage.json").read_text())
    original = (baseline / "pads.rom").read_bytes()
    inventory = inspect(original)
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline coverage does not match ROM")
    sample, = [s for s in inventory["samples"] if s["name"] == "B600N060"]
    entry, = [s for s in plan["samples"] if s["name"] == sample["name"]]
    dry = baseline / entry["wav"]
    if (file_hash(dry) != entry["sha256"] or sample["channel_count"] != 2
            or sample["loop_index"] != entry["loop_frame"] or sample["loop_index"] < 800):
        raise ValueError("unexpected dry bass sample or loop")
    receipt = recover(dry, manifest, wav)
    entry.update(wav=str(wav.resolve()), sha256=receipt["sha256"])
    expected = bytearray(original)
    with wave.open(str(wav), "rb") as clip:
        attack = clip.readframes(800)
    for channel, offset in enumerate(sample["channel_offsets"]):
        start = channel * 2
        expected[offset:offset+1600:2] = attack[start::4]
        expected[offset+1:offset+1600:2] = attack[start+1::4]
    image, _, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if image != expected or rebuilt["targets"] != coverage["targets"]:
        raise ValueError("unexpected changes outside the stereo attack")
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(rom_sha256=rebuilt["rom_sha256"], attack=receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "manifest", "wav", "output"):
        parser.add_argument(name, type=Path)
    print(json.dumps(build(**vars(parser.parse_args()))))
