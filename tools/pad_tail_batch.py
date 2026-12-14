#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Extend selected ROM one-shots from a held, indexed hardware capture."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

import numpy as np

from capture_audio import RATE, capture_receipt, file_hash
from pad_index_probe import verified_capture
from pad_send_bank import write_bank
from pad_source import aligned_repeats, encode_anchor
from pad_tail_bank import extend_decay, layer_name
from preset_coverage import VELOCITIES
from program_coverage import build_coverage, sample_records
from sample_capture import acquisition
from sound_rom import inspect
from stock_replay import read


def fit_record(image, record, manifest, takes, duration):
    """Keep the packed attack and join the measured decay at its storage rate."""
    if record["loop_index"] is not None:
        raise ValueError("expected an unlooped record")
    count, rate = record["frames_per_channel"], record["sample_rate_hz"]
    prefix = np.stack([np.frombuffer(image, "<i2", count, offset)
                       for offset in record["channel_offsets"]], axis=1)
    digests = [take["sha256"] for take in takes]
    # Leave room for device latency and fractional alignment before Note Off.
    held = min(take["note_off_frame"] - take["midi_frame"] for take in takes)
    window_ms = held * 1000 // RATE - 150
    stereo = record["channel_count"] == 2
    _, mean = aligned_repeats(manifest, digests, window_ms, stereo=True, highpass_hz=14, refine=True)
    gain = min(12.0, float(20 * np.log10(.70 / max(np.max(np.abs(mean)), 1e-3))))
    anchor = encode_anchor(mean, rate, gain, stereo=stereo)
    pcm, fit = extend_decay(prefix, anchor, rate, duration)
    unchanged = fit["unchanged_prefix_frames"]
    if pcm[[0, -1]].any() or not np.array_equal(pcm[:unchanged], prefix[:unchanged]):
        raise ValueError("changed PCM prefix or nonzero endpoint")
    return pcm, dict(record=record["name"], rate=rate, old_frames=count, frames=len(pcm),
                     sha256=digests, **fit)


def held_capture(manifest):
    capture = verified_capture(manifest, "dry")
    folder = manifest.parents[1]
    if (capture_receipt(folder) != (capture["source_frame_count"], capture["jack_period_frames"])
            or read(folder / "preamp.json") != capture["preamp"]):
        raise ValueError("capture receipt differs from the extracted manifest")
    samples = capture["samples"]
    if not samples:
        raise ValueError("expected a held indexed capture")
    first = samples[0]
    indices = list(dict.fromkeys(take["requested_multisample_index"] for take in samples))
    velocities = list(dict.fromkeys(take["velocity"] for take in samples))
    gates = tuple(dict.fromkeys(round((take["note_off_frame"] - take["midi_frame"]) * 1000 / RATE)
                                for take in samples))
    events, plan = acquisition(indices, first["layer"], first["pad"], first["channel"], first["note"],
                               first["kit"], velocities, round(first["window_frames"] * 1000 / RATE),
                               gates, profile="dry", repeats=max(take["repeat"] for take in samples))
    recorded = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
    expected = json.loads(json.dumps(plan))
    if (events != recorded or expected != read(folder / "capture-plan.json")
            or any(capture[key] != expected[key] for key in ("pad_properties", "effect_properties"))
            or len(samples) != len(plan["takes"])
            or any(any(take[k] != v for k, v in planned.items())
                   for take, planned in zip(samples, plan["takes"], strict=True))):
        raise ValueError("capture does not match the indexed MIDI schedule")
    return samples


def build(baseline, manifest, output, targets):
    samples = held_capture(manifest)
    plan = read(baseline / "rom-plan.json")
    old = (baseline / "pads.rom").read_bytes()
    inventory = inspect(old)
    coverage = read(baseline / "coverage.json")
    if inventory["sha256"] != coverage["rom_sha256"]:
        raise ValueError("baseline ROM differs from its coverage")
    pcm_dir = output.with_name(output.name + "-pcm")
    if output.exists() or pcm_dir.exists():
        raise FileExistsError("output ROM or PCM directory already exists")

    specs = {row["name"]: row for row in plan["samples"]}
    records = {row["name"]: row for row in inventory["samples"]}
    if not targets:
        raise ValueError("expected at least one tail target")
    results = {}
    with TemporaryDirectory(prefix=".tail-", dir=output.parent) as staging:
        scratch = Path(staging)
        for index, velocity, duration in targets:
            name = layer_name(plan["multisamples"], index, velocity)
            if name in results:
                raise ValueError(f"duplicate target for {name}")
            takes = [row for row in samples if row["requested_multisample_index"] == index
                     and row["velocity"] == velocity]
            if len(takes) < 2:
                raise ValueError(f"expected repeated held takes for {name}")
            pcm, results[name] = fit_record(old, records[name], manifest, takes, duration)
            rate = records[name]["sample_rate_hz"]
            path = scratch / f"{name}.wav"
            with wave.open(str(path), "wb") as stream:
                stream.setparams((pcm.shape[1], 2, rate, len(pcm), "NONE", "not compressed"))
                stream.writeframes(pcm.tobytes())
            spec = specs[name]
            spec.clear()
            spec.update(name=name, wav=str(path.resolve()), frames=[0, len(pcm)], sha256=file_hash(path))

        image, decoded, rebuilt = build_coverage(plan, baseline, range(100), VELOCITIES, True)
        before, after = sample_records(old, inventory), sample_records(image, decoded)
        if (before.keys() != after.keys()
                or {name for name in before if before[name] != after[name]} != results.keys()
                or rebuilt["targets"] != coverage["targets"]):
            raise ValueError("unexpected packed record or routing change")
        scratch.rename(pcm_dir)
        for name in results:
            specs[name]["wav"] = str((pcm_dir / f"{name}.wav").resolve())
        write_bank(plan, baseline, output, image, rebuilt)

    return dict(baseline=inventory["sha256"], sha256=decoded["sha256"], records=list(results.values()))


def target(value):
    try:
        index, velocity, duration = map(int, value.split(":"))
    except ValueError as error:
        raise argparse.ArgumentTypeError("expected INDEX:VELOCITY:END_MS") from error
    if not (index >= 0 and 1 <= velocity <= 127 and duration > 0):
        raise argparse.ArgumentTypeError("invalid index, velocity, or duration")
    return index, velocity, duration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Baseline directory containing the ROM and its plan")
    parser.add_argument("manifest", type=Path, help="Extracted manifest from a held dry capture")
    parser.add_argument("output", type=Path, help="New ROM output directory")
    parser.add_argument("targets", nargs="+", type=target, metavar="INDEX:VELOCITY:END_MS")
    try:
        print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
