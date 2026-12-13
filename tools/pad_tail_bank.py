#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Reconstruct a mono velocity layer from a verified twelve-strike tail probe."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from build_sound_rom import scale_pcm, source_gain
from capture_audio import file_hash
from drum_switch_bank import attack_start
from fit_kit_levels import level_table
from match_preset_audio import ReferenceAudio, load_attack
from pad_send_bank import write_bank
from pad_source import (aligned_repeats, average_anchor, calibrated_anchor_gain, dry_take, native_attack,
                        prepare, refine_shift, verify_attack)
from pad_tail import RATE, WIDTH, analyze
from preset_capture import VELOCITIES
from program_coverage import build_coverage, mono_reductions, sample_records
from sound_rom import PLAYER_RATE, inspect
from stock_replay import read


def layer_name(voices, index, velocity, aliases=()):
    if type(velocity) is not int or not 1 <= velocity <= 127:
        raise ValueError("invalid tail probe velocity")
    if type(index) is not int or not 0 <= index < len(voices):
        raise ValueError("invalid tail probe index")
    voice = voices[index]
    if voice["kind"] != "drum":
        raise ValueError("expected a drum or percussion index")
    layer, = [t for t in voice["layers"] if t["velocity"][0] <= velocity <= t["velocity"][1]]
    name = layer["sample"]
    users = [i for i, v in enumerate(voices) for t in v["layers"] if t["sample"] == name]
    if sorted(users) != sorted([index, *aliases]) or len(users) != len(set(users)):
        raise ValueError("shared tail record needs a probe for each index")
    for i in aliases:
        matches = [t["sample"] for t in voices[i]["layers"] if t["velocity"][0] <= velocity <= t["velocity"][1]]
        if voices[i]["kind"] != "drum" or matches != [name]:
            raise ValueError("shared layer does not cover the measured velocity")
    return name


def edge_windows(first, second, duration_ms):
    """Measure both aligned probes around a proposed cut on the pre-roll timeline."""
    result = []
    for start in range(max(0, duration_ms - 40), duration_ms + 40, 5):
        lo, hi = (round(ms * RATE / 1000) for ms in (start, start + 5))
        if hi > len(first) or hi > len(second):
            break
        a, b = first[lo:hi], second[lo:hi]
        x, y = (v - v.mean(axis=0) for v in (a, b))
        scale = np.linalg.norm(x, axis=0) * np.linalg.norm(y, axis=0)
        corr = np.divide(np.sum(x * y, axis=0), scale, out=np.zeros_like(scale), where=scale > 0)
        levels = 10 * np.log10(np.maximum(np.mean(np.square([a, b]), axis=1), 1e-30))
        result.append(dict(start_ms=start, frames=hi - lo, correlation=corr.tolist(),
                           first_dbfs=levels[0].tolist(), second_dbfs=levels[1].tolist()))
    return result


def check_waveforms(first, second, delay, duration_ms=None):
    """Use one attack-derived delay for both channels and every tail block."""
    if first.shape != second.shape or first.ndim != 2 or first.shape[1] != 2:
        raise ValueError("expected two equally long stereo probes")
    phase = np.exp(-2j * np.pi * np.fft.rfftfreq(len(second)) * delay)
    shifted = np.fft.irfft(np.fft.rfft(second, axis=0) * phase[:, None], len(second), axis=0)
    correlation = float(np.corrcoef(first.ravel(), shifted.ravel())[0, 1])
    if not correlation >= .999:
        raise ValueError("inconsistent shared waveform")
    errors = []
    for start in range(RATE // 200, len(first) - WIDTH + 1, WIDTH):
        part = slice(start, start + WIDTH)
        levels = [10 * np.log10(np.maximum(np.mean(x[part] ** 2, axis=0), 1e-30))
                  for x in (first, shifted)]
        errors.extend(abs(a - b) for a, b in zip(*levels, strict=True) if max(a, b) > -80)
    if not errors or max(errors) > 1:
        raise ValueError("inconsistent shared tail levels")
    result = dict(correlation=correlation, max_block_db=float(max(errors)))
    if duration_ms is not None:
        result["edge_windows"] = edge_windows(first, shifted, duration_ms)
    return result


def verify_alias(manifest, probe, other, firmware, duration_ms):
    alias = analyze(other, firmware)
    if alias["velocity"] != probe["velocity"] or set(alias["sha256"]).intersection(probe["sha256"]):
        raise ValueError("expected independent probes at the same velocity")
    attacks, means = [], []
    for path, report in ((manifest, probe), (other, alias)):
        attacks.append(load_attack(path, read(path)["samples"][0])[0])
        means.append(aligned_repeats(path, report["sha256"], max(duration_ms, 1205),
                                     stereo=True, refine=True)[1])
    shift = ReferenceAudio(attacks[:1]).compare(attacks[1], fractional=True)[0][0]
    delay, similarity, gain = refine_shift(*attacks, shift)
    if not similarity >= .999 or not abs(gain) <= .02:
        raise ValueError("inconsistent shared attack")
    return dict(index=alias["index"], sha256=alias["sha256"], delay=float(delay),
                attack=float(similarity), gain_db=float(gain), **check_waveforms(*means, delay, duration_ms))


def verify_loop(samples, loop):
    """Require exact zeros and the same crossing on entry and subsequent wraps."""
    if (loop is None or not 0 < loop < len(samples) - 2
            or samples[0] or samples[-1] or samples[loop]):
        raise ValueError("invalid zero endpoints")
    entry, wrap, after = (int(samples[i]) for i in (loop - 1, -2, loop + 1))
    if entry * after >= 0 or wrap * after >= 0:
        raise ValueError("loop entry and wrap must cross in the same direction")


def packed_mono(pcm, spec):
    gain = source_gain(spec.get("source_gain_db", 0), spec["name"])
    return scale_pcm(pcm.astype("<i2", copy=False).tobytes(), 2, 1, len(pcm), gain, spec["name"])


def build(baseline, manifest, firmware, output, rate, duration_ms, alias=(), extend_anchor=None,
          mono_loop=None, blend_ms=None):
    if blend_ms is not None and (not extend_anchor or rate != PLAYER_RATE):
        raise ValueError("blend requires a dry anchor at the player rate")
    if not 1 <= duration_ms <= 2500 or not 1 <= rate <= 44100:
        raise ValueError("expected a positive rate and a duration within the dry gate")
    if extend_anchor:
        _, take = dry_take(manifest, extend_anchor)
        gain = calibrated_anchor_gain(manifest, [extend_anchor], level_table(firmware.read_bytes()))
        probe = dict(index=take["requested_multisample_index"], velocity=take["velocity"],
                     sha256=[extend_anchor], gain_db=gain)
        if alias:
            raise ValueError("alias checks require repeated strikes")
    else:
        probe = analyze(manifest, firmware)
    plan = read(baseline / "rom-plan.json")
    coverage = read(baseline / "coverage.json")
    old = (baseline / "pads.rom").read_bytes()
    inventory = inspect(old)
    if coverage["rom_sha256"] != inventory["sha256"]:
        raise ValueError("unrelated coverage")
    aliases = [verify_alias(manifest, probe, path, firmware, duration_ms) for path in alias]
    name = layer_name(plan["multisamples"], probe["index"], probe["velocity"], [a["index"] for a in aliases])
    spec, = [t for t in plan["samples"] if t["name"] == name]
    record, = [t for t in inventory["samples"] if t["name"] == name]
    if record["channel_count"] != 1 or "loop_frame" in spec:
        raise ValueError("expected a mono one-shot")
    if extend_anchor:
        pcm = prepare(manifest, extend_anchor, rate, None, probe["gain_db"], anchor_ms=duration_ms)
        original_rate = record["sample_rate_hz"]
        if blend_ms is None:
            if rate != original_rate or len(pcm) <= record["frames_per_channel"]:
                raise ValueError("expected a longer record at the original rate")
            verify_attack(pcm, rate, baseline / spec["wav"])
        else:
            low = prepare(manifest, extend_anchor, original_rate, None, probe["gain_db"], anchor_ms=duration_ms)
            offset = record["channel_offsets"][0]
            if packed_mono(low[:, 0], spec) != old[offset:offset + record["bytes_per_channel"]]:
                raise ValueError("dry anchor does not reproduce the original packed record")
            pcm = native_attack(pcm[:, 0], low[:, 0], original_rate, *blend_ms)[:, None]
        start = 0
    else:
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
    changes = {name}
    if mono_loop:
        bass, = [s for s in plan["samples"] if s["name"] == mono_loop]
        bass["channels"] = 1
        changes.add(mono_loop)
    image, decoded, updated = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    before, after = sample_records(old, inventory), sample_records(image, decoded)
    if (updated["targets"] != coverage["targets"] or before.keys() != after.keys()
            or {k for k in before if before[k] != after[k]} != changes):
        raise ValueError("unexpected change to other samples or mappings")
    details = {}
    if extend_anchor:
        packed, = [s for s in decoded["samples"] if s["name"] == name]
        size = 2 * round(rate * .120)
        a, b = record["channel_offsets"][0], packed["channel_offsets"][0]
        expected = old[a:a + size]
        if blend_ms is not None:
            expected = packed_mono(trimmed[:size // 2], spec)
            details.update(blend_ms=blend_ms, tail_rate=original_rate)
        if expected != image[b:b + size]:
            raise ValueError("changed packed attack")
    if mono_loop:
        reduction, = mono_reductions(old, inventory, image, decoded)
        if (reduction["name"] != mono_loop or reduction["rms_error_pcm16"] > 2
                or reduction["peak_mean_error_pcm16"] > .5):
            raise ValueError("unexpected channel reduction error")
        current, = [s for s in decoded["samples"] if s["name"] == mono_loop]
        samples = np.frombuffer(image, "<i2", current["frames_per_channel"], current["channel_offsets"][0])
        verify_loop(samples, current["loop_index"])
        details["mono_loop"] = reduction
    write_bank(plan, baseline, output, image, updated)
    return dict(baseline=inventory["sha256"], sha256=decoded["sha256"], record=name,
                trimmed_frames=start, frames=len(trimmed), rate=rate, probe=probe, aliases=aliases, **details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "manifest", "firmware", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--rate", type=int, required=True)
    parser.add_argument("--duration-ms", type=int, required=True)
    parser.add_argument("--extend-anchor", metavar="SHA256", help="Extend a single verified dry take at its fitted rate")
    parser.add_argument("--mono-loop", metavar="NAME", help="Pack a near-identical stereo loop as mono")
    parser.add_argument("--blend-ms", type=int, nargs=2, metavar=("START", "END"),
                        help="With --extend-anchor, blend a player-rate attack into the same take at its original rate")
    parser.add_argument("--alias", action="append", type=Path, default=[],
                        help="Verified dry probe manifest for another index sharing this record")
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
