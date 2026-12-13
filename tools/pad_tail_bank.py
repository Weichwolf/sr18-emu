#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Reconstruct a velocity layer from a verified twelve-strike tail probe."""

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
                        prepare, refine_shift, splice_tail, trim_anchor_preroll, verify_attack)
from pad_tail import RATE, WIDTH, analyze
from preset_capture import VELOCITIES
from program_coverage import build_coverage, mono_reductions, sample_records
from sound_rom import PLAYER_RATE, inspect
from stock_replay import read


def matching_layer(voices, index, velocity):
    if type(velocity) is not int or not 1 <= velocity <= 127:
        raise ValueError("invalid tail probe velocity")
    if type(index) is not int or not 0 <= index < len(voices):
        raise ValueError("invalid tail probe index")
    voice = voices[index]
    if voice["kind"] != "drum":
        raise ValueError("expected a drum or percussion index")
    layer, = [t for t in voice["layers"] if t["velocity"][0] <= velocity <= t["velocity"][1]]
    return layer["sample"]


def layer_name(voices, index, velocity, aliases=()):
    name = matching_layer(voices, index, velocity)
    users = {i for i, v in enumerate(voices) for t in v["layers"] if t["sample"] == name}
    if sorted(users) != sorted([index, *aliases]):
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


def ending_crossing(pcm, end, rate):
    """Find the last common crossing within 15 ms of the requested ending."""
    if not 0 < end < len(pcm):
        raise ValueError("requested endpoint lies outside the captured sample")
    for frame in range(end, max(0, end - round(rate * .015)), -1):
        before, after = pcm[frame - 1:frame + 1]
        if np.all((before == 0) | (after == 0) | (np.signbit(before) != np.signbit(after))):
            return frame
    raise ValueError("missing ending zero crossing")


def extend_decay(prefix, anchor, rate, duration_ms, *, fade_ms=None):
    """Join a dry decay to a PCM16 record with one alignment across channels."""
    if (prefix.ndim != 2 or anchor.ndim != 2 or prefix.shape[1] not in (1, 2)
            or prefix.shape[1] != anchor.shape[1]):
        raise ValueError("expected matching mono or stereo waveforms")
    prefix = prefix.astype(float)
    if fade_ms is None:
        start, stop = (len(prefix) - round(rate * t) for t in (.180, .060))
        fitting = slice(round(rate * .075), min(start, round(rate * .40)))
    else:
        start, stop = (round(ms * rate / 1000) for ms in fade_ms)
        fitting = slice(start, stop)
    end = round(rate * duration_ms / 1000)
    search = round(rate * .010)
    if not (prefix.size and not np.any(prefix[0]) and 0 <= fitting.start and fitting.start + 2 < fitting.stop
            and 0 <= start < stop - 1 < len(prefix)
            and search and fitting.stop + search < len(anchor)
            and len(prefix) + round(rate * .050) < end < len(anchor) - search):
        raise ValueError("expected a zero-start fitted prefix and enough anchor for its longer decay")
    lead = prefix[fitting]
    size = 1 << (len(anchor) + rate - 1).bit_length()
    spectrum = np.fft.rfft(anchor, size, axis=0)
    omega = 2j * np.pi * np.fft.rfftfreq(size)[:, None]

    def aligned(delay):
        return np.fft.irfft(spectrum * np.exp(delay * omega), axis=0)[:len(anchor)]

    def match(part):
        left, right = lead - lead.mean(axis=0), part - part.mean(axis=0)
        norm = np.linalg.norm(left, axis=0) * np.linalg.norm(right, axis=0)
        return min(np.sum(left * right, axis=0) / norm) if np.all(norm > 0) else -1.

    # The packed attack can retain more or less leading silence than the dry anchor.
    first_lag = -min(search, fitting.start)
    _, center = max((match(anchor[lag + fitting.start:lag + fitting.stop]), lag)
                    for lag in range(first_lag, search))
    correlation, delay = max((match(aligned(lag)[fitting]), float(lag))
                             for lag in center + np.linspace(-.65, .65, 65))
    if correlation < .995:
        raise ValueError("dry decay does not match the fitted prefix")
    tail = aligned(delay)
    overlap = tail[fitting]
    gain = (lead.ravel() @ overlap.ravel()) / (overlap.ravel() @ overlap.ravel())
    if not np.isfinite(gain) or gain <= 0:
        raise ValueError("invalid dry decay gain")
    tail *= gain
    end = ending_crossing(tail, end, rate)
    samples = splice_tail(prefix, tail, rate, offset=0, start=start, stop=stop, end=end + 1)
    samples = np.rint(samples)
    if np.any((samples < -32768) | (samples > 32767)):
        raise ValueError("extended decay would clip")
    samples[-1] = 0
    return samples.astype("<i2"), dict(unchanged_prefix_frames=start, delay_frames=delay, correlation=correlation)


def split_tail_record(plan, sample, name, index, velocity):
    """If the packed record is shared, retarget the selected index to its own copy."""
    if not any(i != index and layer["sample"] == name
               for i, voice in enumerate(plan["multisamples"]) for layer in voice["layers"]):
        return sample
    suffix = str(index)
    clone = name[:8 - len(suffix)] + suffix
    if any(record["name"] == clone for record in plan["samples"]):
        raise ValueError("tail record already exists")
    sample = dict(sample, name=clone)
    plan["samples"].append(sample)
    for layer in plan["multisamples"][index]["layers"]:
        if layer["sample"] == name and layer["velocity"][0] <= velocity <= layer["velocity"][1]:
            layer["sample"] = clone
    return sample


def verify_tail_mapping(baseline, updated, old, new, index, velocity_band, source, clone):
    for a, b in zip(baseline["targets"], updated["targets"], strict=True):
        previous, current = dict(a), dict(b)
        left = [old["samples"][i]["name"] for i in previous.pop("sample_indices", [])]
        right = [new["samples"][i]["name"] for i in current.pop("sample_indices", [])]
        if previous.get("multisample_index") == index and velocity_band[0] <= previous["velocity"] <= velocity_band[1]:
            left = [clone if item == source else item for item in left]
        if previous != current or left != right:
            raise ValueError("unexpected change to factory pad mappings")


def build(baseline, manifest, firmware, output, rate, duration_ms, alias=(), extend_anchor=None,
          mono_loop=None, blend_ms=None, preserve_prefix=False, fade_ms=None):
    if preserve_prefix and (extend_anchor or alias or mono_loop):
        raise ValueError("preserving the prefix requires a repeated probe of one index")
    if fade_ms is not None and not preserve_prefix:
        raise ValueError("a decay fade requires a preserved prefix")
    if blend_ms is not None and (not extend_anchor or rate != PLAYER_RATE):
        raise ValueError("blend requires a dry anchor at the player rate")
    if duration_ms < 1 or not 1 <= rate <= 44100:
        raise ValueError("expected a positive duration and rate from 1 to 44,100 Hz")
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
    index, velocity = probe["index"], probe["velocity"]
    name = (matching_layer(plan["multisamples"], index, velocity) if preserve_prefix else
            layer_name(plan["multisamples"], index, velocity, [a["index"] for a in aliases]))
    spec, = [t for t in plan["samples"] if t["name"] == name]
    record, = [t for t in inventory["samples"] if t["name"] == name]
    channels = record["channel_count"]
    if record["loop_index"] is not None or "loop_frame" in spec or (channels != 1 and extend_anchor):
        raise ValueError("expected a one-shot with the supported channel count")
    details = {}
    if preserve_prefix:
        if rate != record["sample_rate_hz"] or "wav" not in spec:
            raise ValueError("expected a stored WAV at the packed sample rate")
        with wave.open(str(baseline / spec["wav"]), "rb") as source:
            if source.getframerate() != rate or source.getnchannels() != channels or source.getsampwidth() != 2:
                raise ValueError("expected the stored PCM16 waveform at the packed rate and channel count")
            first, last = spec.get("frames", [0, source.getnframes()])
            source.setpos(first)
            prefix = np.frombuffer(source.readframes(last - first), "<i2").reshape(-1, channels)
        if len(prefix) != record["frames_per_channel"]:
            raise ValueError("stored WAV length differs from the packed record")
        anchor = average_anchor(manifest, probe["sha256"], rate, probe["gain_db"], probe["analysis_ms"],
                                stereo=channels == 2, refine=True)
        pcm, details = extend_decay(prefix, anchor, rate, duration_ms, fade_ms=fade_ms)
        if fade_ms is not None:
            details["fade_ms"] = fade_ms
        start = 0
        band, = [t["velocity"] for t in plan["multisamples"][index]["layers"]
                 if t["velocity"][0] <= velocity <= t["velocity"][1]]
        spec = split_tail_record(plan, spec, name, index, velocity)
    elif extend_anchor:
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
    elif channels == 2:
        # Leave room for the trimmed lead-in and search for a common ending crossing.
        pcm = average_anchor(manifest, probe["sha256"], rate, probe["gain_db"], duration_ms + 200,
                             stereo=True, refine=True)
        after_preroll = trim_anchor_preroll(pcm)
        end = ending_crossing(after_preroll, round(duration_ms * rate / 1000), rate)
        start = len(pcm) - len(after_preroll)
        pcm = pcm[:start + end + 1]
    else:
        pcm = average_anchor(manifest, probe["sha256"], rate, probe["gain_db"], duration_ms, refine=True)
        start = attack_start(pcm[:, 0], rate, crossing=True)
    trimmed = pcm[start:].copy()
    trimmed[0] = 0
    if channels == 2:
        trimmed[-1] = 0
    directory = output.with_name(output.name + "-pcm")
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / "tail.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((channels, 2, rate, len(trimmed), "NONE", "not compressed"))
        stream.writeframes(trimmed.tobytes())
    spec.update(wav=str(path.resolve()), frames=[0, len(trimmed)], sha256=file_hash(path))
    changes = {spec["name"]}
    if mono_loop:
        bass, = [s for s in plan["samples"] if s["name"] == mono_loop]
        bass["channels"] = 1
        changes.add(mono_loop)
    image, decoded, updated = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    before, after = sample_records(old, inventory), sample_records(image, decoded)
    modified = {k for k in before.keys() & after.keys() if before[k] != after[k]}
    if preserve_prefix:
        clone = spec["name"]
        verify_tail_mapping(coverage, updated, inventory, decoded, index, band, name, clone)
        packed, = [s for s in decoded["samples"] if s["name"] == clone]
        size = 2 * details["unchanged_prefix_frames"]
        offsets = zip(record["channel_offsets"], packed["channel_offsets"], strict=True)
        if (not before.keys() <= after.keys() or (modified | (after.keys() - before.keys())) != changes
                or any(old[a:a + size] != image[b:b + size] for a, b in offsets)):
            raise ValueError("unexpected sample record or prefix change")
    elif updated["targets"] != coverage["targets"] or before.keys() != after.keys() or modified != changes:
        raise ValueError("unexpected change to other samples or mappings")
    if extend_anchor:
        packed, = [s for s in decoded["samples"] if s["name"] == name]
        size = 2 * round(rate * .120)
        a, b = record["channel_offsets"][0], packed["channel_offsets"][0]
        expected = old[a:a + size]
        if blend_ms is not None:
            expected = packed_mono(trimmed[:size // 2, 0], spec)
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
    return dict(baseline=inventory["sha256"], sha256=decoded["sha256"], record=spec["name"],
                trimmed_frames=start, frames=len(trimmed), rate=rate, probe=probe, aliases=aliases, **details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "manifest", "firmware", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--rate", type=int, required=True)
    parser.add_argument("--duration-ms", type=int, required=True)
    parser.add_argument("--extend-anchor", metavar="SHA256", help="Extend a single verified dry take at its fitted rate")
    parser.add_argument("--preserve-prefix", action="store_true",
                        help="Extend a stored one-shot using the aligned decay of a repeated dry probe")
    parser.add_argument("--fade-ms", type=int, nargs=2, metavar=("START", "END"),
                        help="Use this interval to align and crossfade the new decay with --preserve-prefix")
    parser.add_argument("--mono-loop", metavar="NAME", help="Pack a near-identical stereo loop as mono")
    parser.add_argument("--blend-ms", type=int, nargs=2, metavar=("START", "END"),
                        help="With --extend-anchor, blend a player-rate attack into the same take at its original rate")
    parser.add_argument("--alias", action="append", type=Path, default=[],
                        help="Verified dry probe manifest for another index sharing this record")
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
