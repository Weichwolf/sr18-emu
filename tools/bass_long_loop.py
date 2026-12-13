#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Recover the late sustain of the shared 52/60 bass sample in program 40."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from bass_period import compare_transposed, repeat_peaks, stable_repeat
from bass_source import indexed_source, playback_ratio, prepare, read_held
from bass_velocity import indexed_takes
from capture_audio import RATE, file_hash
from pad_send_bank import write_bank
from preset_coverage import VELOCITIES
from program_coverage import build_coverage, sample_records, verify_windows
from sound_rom import inspect
from stock_replay import read


def measure(audio, pcm, rate):
    """Preserve the original attack level, then find a stable repeat independently."""
    ratio = float(playback_ratio(rate))
    positions = np.arange(12000) * ratio
    if len(pcm) <= positions[-1] or len(audio) < 9 * RATE:
        raise ValueError("short bass reference")
    original = np.interp(positions, np.arange(len(pcm)), pcm)
    match = compare_transposed(audio[:, 0], original, 1, 120)
    if match["correlation"] < 0.995:
        raise ValueError("different reference attack")
    mono = audio[:9 * RATE].mean(axis=1)
    peaks = repeat_peaks(mono, 5 * RATE, limit=1, max_lag=5000)
    if not peaks:
        raise ValueError("no periodic sustain")
    period = peaks[0]["refined_frames"]
    repeat = stable_repeat(mono, period)
    if repeat is None:
        raise ValueError("no stable loop")
    return match, period, repeat


def build(baseline, manifest, wav, output):
    folder = manifest.parents[1]
    (_, take), = indexed_takes([manifest], 601, [52], [80])
    verify_windows(folder, read(folder / "capture-plan.json"), read(manifest))
    _, onset = indexed_source(manifest, take["sha256"])
    audio = read_held(manifest, take, onset, 9 * RATE)
    original = (baseline / "pads.rom").read_bytes()
    inventory = inspect(original)
    coverage = read(baseline / "coverage.json")
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline coverage does not match ROM")
    sample, = [s for s in inventory["samples"] if s["name"] == "B601N052"]
    offset, = sample["channel_offsets"]
    pcm = np.frombuffer(original, "<i2", count=sample["frames_per_channel"], offset=offset) / 32768
    match, period, repeat = measure(audio, pcm, sample["sample_rate_hz"])
    lead = repeat["start_frame"] + RATE // 1000
    new, rate, loop = prepare(manifest, take["sha256"], lead, period, 18500, 19900, round(match["gain_db"], 2))
    with wav.open("xb") as stream, wave.open(stream, "wb") as clip:
        clip.setparams((1, 2, rate, len(new), "NONE", "not compressed"))
        clip.writeframes(new.tobytes())
    plan = read(baseline / "rom-plan.json")
    entry, = [s for s in plan["samples"] if s["name"] == sample["name"]]
    entry.update(wav=str(wav.resolve()), sha256=file_hash(wav), frames=[0, len(new)],
                 loop_frame=loop, match_loop_entry=True)
    image, updated, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    before = sample_records(original, inventory)
    after = sample_records(image, updated)
    if (before.keys() != after.keys() or [k for k in before if before[k] != after[k]] != [sample["name"]]
            or rebuilt["targets"] != coverage["targets"]):
        raise ValueError("unexpected sample or mapping changes")
    packed = updated["samples"][sample["index"]]
    samples = np.frombuffer(image, "<i2", count=packed["frames_per_channel"], offset=packed["channel_offsets"][0])
    if packed["loop_index"] is None or samples[[0, packed["loop_index"], -1]].any():
        raise ValueError("expected zero crossings at the sample and loop boundaries")
    write_bank(plan, baseline, output, image, rebuilt)
    return dict(source=take["sha256"], attack=match, period=period, stable=repeat,
                packed=packed, rom_sha256=rebuilt["rom_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "manifest", "wav", "output"):
        parser.add_argument(name, type=Path)
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
