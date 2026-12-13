#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack a recovered bass attack and audit the unchanged loop and other samples."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from bass_source import splice_attack
from bass_stereo_attack import bypass_attack, recover
from build_sound_rom import scale_pcm, source_gain
from resample_pcm import resample
from capture_audio import RATE, file_hash
from pad_send_bank import write_bank
from preset_coverage import VELOCITIES
from program_coverage import build_coverage
from sound_rom import inspect


def recover_mono(dry, manifest, output):
    audio, digest = bypass_attack(manifest, 17)
    source = np.rint(resample(audio, 39568 / RATE).mean(axis=1) * 32768)
    if not np.isfinite(source).all() or source.min() < -32768 or source.max() > 32767:
        raise ValueError("invalid mono attack")
    with wave.open(str(dry), "rb") as clip:
        if clip.getparams()[:4] != (1, 2, 39568, 26300):
            raise ValueError("unexpected mono sample format")
        pcm = np.frombuffer(clip.readframes(clip.getnframes()), "<i2")
    result, offset, gain = splice_attack(pcm, source.astype("<i2"), fit=(400, 900), offsets=range(150),
                                         start=8, fade=400, stop=900)
    correlation = np.corrcoef(pcm[400:900], source[400+offset:900+offset])[0, 1]
    if not correlation > 0.995:
        raise ValueError("no coherent mono overlap")
    with output.open("xb") as stream, wave.open(stream, "wb") as clip:
        clip.setparams((1, 2, 39568, len(result), "NONE", "not compressed"))
        clip.writeframes(result.tobytes())
    return dict(dry=file_hash(dry), source=digest, gain=gain, offset=offset, sha256=file_hash(output))


def build(baseline, manifest, wav, output, name="B600N060"):
    channels, frames, reconstruct = {"B600N060": (2, 800, recover), "B587N060": (1, 900, recover_mono)}[name]
    plan = json.loads((baseline / "rom-plan.json").read_text())
    coverage = json.loads((baseline / "coverage.json").read_text())
    original = (baseline / "pads.rom").read_bytes()
    inventory = inspect(original)
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline coverage does not match ROM")
    sample, = [s for s in inventory["samples"] if s["name"] == name]
    entry, = [s for s in plan["samples"] if s["name"] == sample["name"]]
    dry = baseline / entry["wav"]
    if (file_hash(dry) != entry["sha256"] or sample["channel_count"] != channels
            or sample["loop_index"] is None or sample["loop_index"] < frames):
        raise ValueError("unexpected dry bass sample or loop")
    receipt = reconstruct(dry, manifest, wav)
    entry.update(wav=str(wav.resolve()), sha256=receipt["sha256"])
    expected = bytearray(original)
    with wave.open(str(wav), "rb") as clip:
        raw = clip.readframes(frames)
    attack = scale_pcm(raw, 2, channels, frames, source_gain(entry.get("source_gain_db", 0), wav), wav)
    # Keep the packed zero crossing and its short guard untouched.
    for channel, offset in enumerate(sample["channel_offsets"]):
        start = channel * frames * 2
        expected[offset+16:offset+2*frames] = attack[start+16:start+2*frames]
    image, _, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if image != expected or rebuilt["targets"] != coverage["targets"]:
        raise ValueError("unexpected changes outside the bass attack")
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(rom_sha256=rebuilt["rom_sha256"], attack=receipt)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", choices=("B600N060", "B587N060"), default="B600N060")
    for name in ("baseline", "manifest", "wav", "output"):
        parser.add_argument(name, type=Path)
    print(json.dumps(build(**vars(parser.parse_args()))))
