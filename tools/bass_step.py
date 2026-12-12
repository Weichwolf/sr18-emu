#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fit transposed and detuned bass voices while preserving the original root step."""

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import wave

from build_sound_rom import wave_record
from render_sport import RATE_RATIO
from sound_rom import NO_LOOP, PLAYER_RATE, SAMPLE

PHASE = 1 << 16
BASE = 1 << 15


def pitch_factor(cents):
    """Q12 multiplier for the non-wrapping range of the v1.02 pitch table."""
    if type(cents) is not int or not -4800 <= cents < 4800:
        raise ValueError("pitch outside the supported firmware table range")
    octave, index = divmod(cents, 1200)
    entry = int(BASE * 2 ** (index / 1200))
    return entry >> (3 - octave)


def phase_step(rate, cents):
    """Q16 playback step after truncation of the base rate and pitch factor."""
    if type(rate) is not int or not 2 <= rate <= 65535:
        raise ValueError("invalid playback rate")
    step = ((rate * BASE // PLAYER_RATE) * pitch_factor(cents)) >> 11
    while step > 1 << 18:
        step >>= 1
    return step


def root_settings(root, limit=100):
    """Enumerate rate and cents pairs preserving a root step within the tuning limit."""
    for cents in range(-limit, limit + 1):
        # In this range each successive base step raises the root step by
        # at least one. Only the first base reaching the desired root can fit.
        factor = pitch_factor(cents)
        base = ((root << 11) + factor - 1) // factor
        hz = (base * PLAYER_RATE + BASE - 1) // BASE
        if not 2 <= hz <= 65535 or phase_step(hz, cents) != root:
            continue
        yield hz, cents


def fit_shared_loop(period, minimum, maximum, voices):
    """Fit one PCM loop to a root plus transposed or doubled voices.

    Period is in 44.1 kHz frames. Each additional voice gives the integer
    tuning relative to the root and the measured frequency ratio. For
    each possible loop length retain the closest source step, then search
    equivalent playback rates to minimize the worst absolute cents error.
    """
    if (not math.isfinite(period) or period <= 0 or type(minimum) is not int
            or type(maximum) is not int or not 2 <= minimum <= maximum <= 65535):
        raise ValueError("invalid repeat period or source rate bounds")
    voices = list(voices)
    if not voices or any(type(c) is not int or not -3500 <= c <= 3500
                         or not math.isfinite(r) or r <= 0 for c, r in voices):
        raise ValueError("expected relative tunings and positive frequency ratios")
    voices.insert(0, (0, 1.0))
    frames_per_step = period / float(PHASE * RATE_RATIO)
    if not 0 < frames_per_step <= 0xFFFFFFFF:
        raise ValueError("unrepresentable loop period")
    sources = {}
    for rate in range(minimum, maximum + 1):
        root = phase_step(rate, 0)
        length = round(root * frames_per_step)
        if 3 <= length < 0xFFFFFFFF:
            candidate = (abs(root * frames_per_step - length), rate, root)
            if length not in sources or candidate < sources[length]:
                sources[length] = candidate

    best = None
    for length, (_, rate, root) in sources.items():
        for hz, tuning in root_settings(root):
            steps = [phase_step(hz, tuning + c) for c, _ in voices]
            if min(steps) <= 0:
                continue
            errors = [1200 * (math.log2(step * frames_per_step / length) - math.log2(ratio))
                      for step, (_, ratio) in zip(steps, voices)]
            key = (max(map(abs, errors)), abs(tuning), rate, length, hz, tuning)
            if best is None or key < best[0]:
                best = key, steps, errors
    if best is None:
        raise ValueError("no playable loop in the source rate range")
    (_, _, rate, length, hz, tuning), steps, errors = best
    return dict(source_rate_hz=rate, loop_frames=length, playback_rate_hz=hz,
                tuning_cents=tuning, steps=steps, errors_cents=errors)


def fit_paired_loop(period, minimum, maximum, detune, pairs):
    """Fit a new loop for multiple keys with two voices per key.

    Each triple contains the key offset in cents and the measured lower
    and upper frequency ratios relative to the unshifted loop. Minimize
    the worst pitch or separation error, including Q16 truncation.
    """
    import numpy as np

    if (not math.isfinite(period) or period <= 0 or type(minimum) is not int
            or type(maximum) is not int or not 2 <= minimum <= maximum <= 65535
            or type(detune) is not int or not 1 <= detune <= 100):
        raise ValueError("invalid repeat, source rates or detuning")
    pairs = list(pairs)
    if not pairs or any(type(k) is not int or abs(k) > 3500
                        or not 0 < a < b or not math.isfinite(b) for k, a, b in pairs):
        raise ValueError("expected transpositions with increasing positive frequency ratios")
    rates = np.arange(minimum, maximum + 1, dtype=np.int64)
    scale = period / float(PHASE * RATE_RATIO)
    lengths = np.rint((rates * BASE // PLAYER_RATE * 2) * scale)
    valid = (lengths >= 3) & (lengths < 0xFFFFFFFF)
    if not valid.any():
        raise ValueError("no representable loop length")
    rates, lengths = rates[valid], lengths[valid]
    root = lengths / scale
    targets = np.array([r for _, a, b in pairs for r in (a, b)])[:, None] * root
    offsets = [k + d for k, _, _ in pairs for d in (-detune, detune)]
    best = None
    for tune in range(-1150, 1151):
        base = np.rint(root * 2048 / pitch_factor(tune)).astype(np.int64)
        hz = (base * PLAYER_RATE + BASE - 1) // BASE
        factors = np.array([pitch_factor(tune + k) for k in offsets], dtype=np.int64)
        steps = (factors[:, None] * base) >> 11
        while np.any(steps > 1 << 18):
            steps = np.where(steps > 1 << 18, steps >> 1, steps)
        with np.errstate(divide="ignore", invalid="ignore"):
            errors = 1200 * np.log2(steps / targets)
            spread = errors[1::2] - errors[::2]
        scores = np.maximum(np.abs(errors).max(axis=0), np.abs(spread).max(axis=0))
        scores[(hz < 2) | (hz > 65535) | ~np.isfinite(scores)] = np.inf
        i = int(np.argmin(scores))
        if np.isfinite(scores[i]) and (best is None or scores[i] < best[0]):
            best = scores[i], dict(source_rate_hz=int(rates[i]), loop_frames=int(lengths[i]),
                                   playback_rate_hz=int(hz[i]), tuning_cents=tune,
                                   steps=steps[:, i].tolist(), errors_cents=errors[:, i].tolist())
    if best is None:
        raise ValueError("no playable paired loop")
    return best[1]


def fit_detuned_pair(rate, lower, upper):
    """Minimize worst pitch error for a doubled voice sharing an unshifted root.

    The two measured offsets in cents are relative to the single voice.
    Use the nearest whole cent for each slot, then vary the common tuning
    and stored rate together to compensate for pitch table truncation.
    """
    return _fit_pairs(rate, 0, [(lower, upper)], 100, False)


def fit_shared_pairs(rate, tuning, pairs, *, transpositions=None):
    """Preserve a single voice while fitting multiple doubles on the same PCM.

    Each pair supplies measured lower and upper cents relative to the
    single voice. Minimize the worst individual pitch or pair separation
    error over a one-octave range of common tuning corrections. Supply
    one key transposition in cents per pair to preserve the original
    single-voice phase step on every played key. Returned pair tunings
    exclude the key transposition applied by the firmware.
    """
    if type(tuning) is not int or not -1200 <= tuning <= 1200:
        raise ValueError("expected a root tuning within one octave")
    return _fit_pairs(rate, tuning, list(pairs), 1200, True, transpositions)


def _fit_pairs(rate, tuning, pairs, limit, include_separation, transpositions=None):
    if not pairs or not all(-100 <= lower <= -0.5 and 0.5 <= upper <= 100
                            for lower, upper in pairs):
        raise ValueError("expected opposite detunings of 0.5 to 100 cents")
    root = phase_step(rate, tuning)
    keys = [0] * len(pairs) if transpositions is None else list(transpositions)
    if len(keys) != len(pairs) or any(type(k) is not int or abs(k) > 3499 for k in keys):
        raise ValueError("expected one key transposition within ±3499 cents per pair")
    anchors = {k: phase_step(rate, tuning + k) for k in keys}
    shifts = [k for k in keys for _ in range(2)]
    targets = [value for pair in pairs for value in pair]
    offsets = [math.ceil(c - .5) if c < 0 else math.floor(c + .5) for c in targets]
    best = None
    for hz, cents in [(rate, tuning), *root_settings(root, limit)]:
        if any(not step or phase_step(hz, cents + k) != step for k, step in anchors.items()):
            continue
        steps = [phase_step(hz, cents + k + off) for k, off in zip(shifts, offsets)]
        if not root or min(steps) <= 0:
            continue
        errors = [1200 * math.log2(step / anchors[k]) - target
                  for step, k, target in zip(steps, shifts, targets)]
        score = max(map(abs, errors))
        if include_separation:
            score = max(score, max(abs(b - a) for a, b in zip(errors[::2], errors[1::2])))
        key = (score, abs(cents - tuning), abs(hz - rate), hz, cents)
        if best is None or key < best[0]:
            best = key, steps, errors
    if best is None:
        raise ValueError("no audible detuned pair")
    (_, _, _, hz, cents), steps, errors = best
    return dict(playback_rate_hz=hz, tuning_cents=cents, root_step=root,
                pair_cents=[cents + shift for shift in offsets], pair_steps=steps,
                errors_cents=errors)


def fit_step(rate, interval, loop_frames, period):
    """Search ±100 cents with the target loop period in 44.1 kHz frames."""
    if type(interval) is not int or interval == 0 or not -47 <= interval <= 46:
        raise ValueError("expected a nonzero key interval with tuning headroom")
    if type(loop_frames) is not int or loop_frames < 3 or not math.isfinite(period) or period <= 0:
        raise ValueError("expected a positive repeat and at least three stored loop frames")
    root = phase_step(rate, 0)
    original = phase_step(rate, 100 * interval)
    target = float(loop_frames * PHASE * RATE_RATIO / period)
    if not math.isfinite(target) or not 1 <= target <= 1 << 18:
        raise ValueError("repeat outside the playback step range")
    best = (abs(original - target), 0, 0, rate, original, 0)
    for hz, cents in root_settings(root):
        step = phase_step(hz, cents + 100 * interval)
        best = min(best, (abs(step - target), abs(cents), abs(hz - rate), hz, step, cents))
    _, _, _, fitted_rate, fitted_step, tuning = best
    return dict(playback_rate_hz=fitted_rate, tuning_cents=tuning,
                root_step=root, original_step=original, target_step=target, fitted_step=fitted_step)


def verify_retuned_source(before, after, original_voices, updated_voices, name):
    """Verify the packed record and every pre-existing use of a shared bass sample.

    Pass the same ordered set of existing multisamples on both sides,
    excluding the program destinations being reconstructed.
    """
    frames, rate, channels, width, loop = SAMPLE.unpack_from(before)
    new_rate = SAMPLE.unpack_from(after)[1]
    expected = SAMPLE.pack(frames, new_rate, channels, width, loop)
    if after[:SAMPLE.size] != expected or before[SAMPLE.size:] != after[SAMPLE.size:]:
        raise ValueError("rate change altered packed PCM or loop metadata")
    checked = 0
    for old, new in zip(original_voices, updated_voices, strict=True):
        slots = [i for i, layer in enumerate(old["layers"]) if layer["sample"] == name]
        if slots != [i for i, layer in enumerate(new["layers"]) if layer["sample"] == name]:
            raise ValueError("shared bass layer moved or disappeared")
        if not slots:
            continue
        if old["kind"] != "bass" or new["kind"] != "bass":
            raise ValueError("expected a bass-only source")
        if {k: v for k, v in old.items() if k != "layers"} != {k: v for k, v in new.items() if k != "layers"}:
            raise ValueError("multisample settings changed")
        for i in slots:
            a, b = old["layers"][i].copy(), new["layers"][i].copy()
            old_tune, new_tune = a.pop("tuning_cents", 0), b.pop("tuning_cents", 0)
            if a != b or a.get("velocity_to_tune", 0):
                raise ValueError("expected unchanged layers without velocity tuning")
            low, high = a["keys"]
            if not 0 <= low <= high <= 127:
                raise ValueError("invalid key interval")
            for key in range(low, high + 1):
                shift = 100 * (key - a["root"])
                if phase_step(rate, shift + old_tune) != phase_step(new_rate, shift + new_tune):
                    raise ValueError(f"rate change altered playback step on key {key}")
                checked += 1
    if not checked:
        raise ValueError("no existing bass layer to verify")
    return checked


def candidate(plan, directory, name, note, period):
    """Fit only exact, untuned layers sharing one loop and one root."""
    result = deepcopy(plan)
    spec, = (sample for sample in result["samples"] if sample["name"] == name)
    layers = []
    for voice in result["multisamples"]:
        for layer in voice["layers"]:
            if layer["sample"] != name:
                continue
            if (voice["kind"] != "bass" or layer.get("tuning_cents", 0)
                    or layer.get("velocity_to_tune", 0)):
                raise ValueError("expected untuned bass layers")
            layers.append(layer)
    if not layers or type(note) is not int or not 0 <= note <= 127:
        raise ValueError("expected a mapped bass sample and MIDI note")
    root = layers[0]["root"]
    if (any(layer["root"] != root for layer in layers)
            or {tuple(layer["keys"]) for layer in layers} != {(root, root), (note, note)}):
        raise ValueError("expected exactly one root and one transposed key")
    before = wave_record(spec, directory, align_pcm=True)
    frames, rate, channels, width, loop = SAMPLE.unpack_from(before)
    if loop == NO_LOOP:
        raise ValueError("expected a looped bass sample")
    fit = fit_step(rate, note - root, frames - loop, period)
    spec["playback_rate_hz"] = fit["playback_rate_hz"]
    for layer in layers:
        layer["tuning_cents"] = fit["tuning_cents"]
    after = wave_record(spec, directory, align_pcm=True)
    expected = SAMPLE.pack(frames, fit["playback_rate_hz"], channels, width, loop)
    if after != expected + before[SAMPLE.size:]:
        raise ValueError("rate change altered packed PCM or loop metadata")
    return result, fit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--note", required=True, type=int)
    parser.add_argument("--period", required=True, type=float,
                        help="Repeat of the transposed note in 44.1 kHz frames")
    args = parser.parse_args()
    try:
        if args.output.parent.resolve() != args.plan.parent.resolve():
            raise ValueError("write the candidate beside the input plan")
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        output, fit = candidate(plan, args.plan.parent, args.sample, args.note, args.period)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(output, stream, indent=2)
            stream.write("\n")
        print(json.dumps(fit, indent=2))
    except (OSError, ValueError, KeyError, TypeError, EOFError, wave.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
