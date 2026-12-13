#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack the seven measured drum maps and three new hard strikes."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from capture_audio import file_hash
from drum_switches import measure, strikes
from drum_velocity import VELOCITIES, assign_ranges
from fit_kit_levels import level_table
from pad_send_bank import write_bank
from pad_source import anchor_gain_db, average_anchor
from program_coverage import build_coverage, mono_reductions, sample_records
from sound_rom import NO_LOOP, SAMPLE, inspect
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


def attack_start(pcm, rate, *, crossing=False):
    """Keep one zero frame ahead of the first attack above −40 dB."""
    level = np.abs(pcm.astype(np.int32))
    active = np.flatnonzero(level * 100 > level.max())
    if not active.size or not active[0] or active[0] > rate * .010:
        raise ValueError("expected a short quiet lead-in before the attack")
    first = int(active[0])
    # At coarse rates one frame exceeds the packer's 0.125 ms edge window.
    # Prefer a sign change into the main impulse over a small precursor.
    if (crossing and rate < 8000 and first + 1 < len(pcm)
            and level[first] * 100 <= level.max() * 3 < level[first + 1] * 100
            and np.sign(pcm[first]) != np.sign(pcm[first + 1])):
        return first
    return first - 1


def verify_trim(original, trimmed, frames):
    """Allow only a cut into a zero crossing and a zero first frame."""
    count, rate, channels, width, loop = SAMPLE.unpack_from(original)
    if (channels not in (1, 2) or width != 2 or loop != NO_LOOP or not 0 < frames < count - 1
            or SAMPLE.unpack_from(trimmed) != (count - frames, rate, channels, width, loop)):
        raise ValueError("expected a shortened one-shot at the original rate")
    before = np.frombuffer(original, "<i2", offset=SAMPLE.size).reshape(channels, count)
    after = np.frombuffer(trimmed, "<i2", offset=SAMPLE.size).reshape(channels, count - frames)
    if (np.any(before[:, frames].astype(np.int32) * before[:, frames + 1] > 0)
            or after[:, 0].any() or after[:, -1].any()
            or not np.array_equal(after[:, 1:], before[:, frames + 1:])):
        raise ValueError("expected a zero crossing followed by the unchanged packed waveform")


def common_start(pcm, rate):
    """Find the last shared crossing before the attack, keeping stereo aligned."""
    data = pcm.astype(np.int32)
    first = attack_start(np.abs(data).max(axis=1), rate)
    for i in range(first, 0, -1):
        if i * 1000 < 4 * rate:
            break
        if i * 1000 <= 6 * rate and np.all(data[i] * data[i + 1] <= 0):
            return i
    raise ValueError("missing common zero crossing near the attack")


def trim_attacks(plan, directory, output, mode, *, names=frozenset({"OF", "OG", "OH", "OI", "D487H", "D488H"})):
    offsets = {}
    for sample in plan["samples"]:
        name = sample["name"]
        if name not in names:
            continue
        path = Path(sample["wav"])
        if not path.is_absolute():
            path = directory / path
        if file_hash(path) != sample["sha256"] or "loop_frame" in sample:
            raise ValueError("expected the original one-shot recording")
        with wave.open(str(path), "rb") as stream:
            frames = stream.getnframes()
            channels = stream.getnchannels()
            if (channels not in ((1, 2) if mode == "common" else (1,)) or stream.getsampwidth() != 2
                    or sample["frames"] != [0, frames]):
                raise ValueError("expected a complete PCM16 anchor")
            pcm = np.frombuffer(stream.readframes(frames), dtype="<i2")
            rate = stream.getframerate()
            if mode == "common":
                pcm = pcm.reshape(frames, channels)
                offsets[name] = common_start(pcm, rate)
            else:
                offsets[name] = attack_start(pcm, rate, crossing=mode == "crossing")
        # Avoid fading the first active frame when aligning the ROM edges.
        trimmed = pcm[offsets[name]:].copy()
        trimmed[0] = 0
        target = output / (name + "-attack.wav")
        with wave.open(str(target), "wb") as stream:
            stream.setparams((channels, 2, rate, len(trimmed), "NONE", "not compressed"))
            stream.writeframes(trimmed.tobytes())
        sample.update(wav=str(target.resolve()), frames=[0, len(trimmed)], sha256=file_hash(target))
    if offsets.keys() != names:
        raise ValueError("missing attack sample")
    return offsets


def build(baseline, firmware, training, output, folders, normalize=False, trim=None):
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
    offsets = trim_attacks(plan, baseline, pcm_dir, trim) if trim else {}
    changes.update(offsets.keys() - set(HARD.values()))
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
    return dict(rom_sha256=rebuilt["rom_sha256"], sources=sources, reduction=reduction,
                switches=reports, trimmed_frames=offsets)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "firmware", "training", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--normalize", action="store_true", help="Apply the level 84 to 98 correction to OF and OG")
    parser.add_argument("--trim", choices=("threshold", "crossing"),
                        help="Remove quiet lead-in on drums 487 and 488")
    parser.add_argument("folders", type=Path, nargs="+")
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
