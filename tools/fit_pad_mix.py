#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Recover compatible pad controls from paired SR-18 captures."""

import argparse
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import wave

import numpy as np

from capture_audio import RATE, validate_manifest
from fit_kit_levels import level_table
from sample_capture import dry_pad_properties
from match_preset_audio import (
    ALIGNMENT, CLIP_FRAMES, FLOOR, PHASES, WINDOW, MissingAttack,
    ReferenceAudio, load_attack, matching_blocker,
)
from render_sport import CORE_RATE, FRAME_CYCLES
from resample_pcm import resample

KEYS = ("program", "layer", "pad", "note", "velocity")
MINIMUM_CORRELATION = 0.995


def pan_ratios(gains, dry_level, dry_pan):
    if not 0 < dry_level < len(gains) or not 0 <= dry_pan <= 100:
        raise ValueError("invalid dry level or pan code")
    # v1.02 fills its unsigned Q15 pan table at 0x42f580 during startup.
    left = np.array([int(32768 * math.cos(index * math.pi / 200)) for index in range(101)])
    pan = np.column_stack((left, left[::-1]))
    scale = (np.asarray(gains)[:, None, None] // 2 * pan[None, :, :]) >> 14
    baseline = scale[dry_level, dry_pan]
    if not np.all(baseline):
        raise ValueError("the dry reference needs an audible setting in both channels")
    return scale / baseline


def fit_pair(dry, observed, ratios, tolerance, *, short_attack=False, exhaustive=False):
    width = RATE // 50 if short_attack else WINDOW

    def attack_rms(signal):
        return np.std(signal[ALIGNMENT:ALIGNMENT + width], axis=0, dtype=np.float64)

    dry_rms, observed_rms = attack_rms(dry), attack_rms(observed)
    active = (dry_rms >= FLOOR) & (observed_rms >= FLOOR)
    if not active.any():
        return {"reason": "no common audible attack"}

    def normalized(signal, rms):
        return signal * np.divide(active, rms, out=np.zeros_like(rms), where=rms > 0)

    reference = ReferenceAudio([normalized(dry, dry_rms)])
    shift, *_ = reference.compare(normalized(observed, observed_rms), fractional=True, exhaustive=exhaustive)
    original = ReferenceAudio([dry])
    original.prepare_subframes()
    start = np.rint((shift + ALIGNMENT) * PHASES).astype(int)
    allowed = np.ones(ratios.shape[:2], dtype=bool)
    windows = []
    for offset in (0, width):
        expected = original.fractional_window(start, offset)[0, :width]
        if short_attack:
            expected -= expected.mean(axis=0)
        comparison = observed[ALIGNMENT + offset:ALIGNMENT + offset + width].astype(np.float64)
        comparison -= comparison.mean(axis=0)
        power = np.square(expected).sum(axis=0)
        observed_power = np.square(comparison).sum(axis=0)
        audible = observed_power >= FLOOR**2 * width
        covariance = (expected * comparison).sum(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            correlations = covariance / np.sqrt(power * observed_power)
            measured = covariance / power
            gain_db = 20 * np.log10(measured[audible])
            predicted_db = 20 * np.log10(ratios[:, :, audible])
        windows.append({"correlation": [float(c) if valid and np.isfinite(c) else None
                                        for c, valid in zip(correlations, audible)],
                        "measured_gain_db": [20 * math.log10(g) if valid and g > 0 and np.isfinite(g) else None
                                             for g, valid in zip(measured, audible)]})
        allowed &= np.all(np.abs(predicted_db - gain_db) <= tolerance, axis=-1)
        quiet = (power >= FLOOR**2 * width) & ~audible
        allowed &= np.all(ratios[:, :, quiet] * np.sqrt(power[quiet] / width)
                          <= FLOOR * 10**(tolerance / 20), axis=-1)
        if not np.all(correlations[audible] >= MINIMUM_CORRELATION):
            return {"reason": "waveforms differ", "windows": windows}

    candidates = [{"level": int(level), "pan": int(pan)} for level, pan in np.argwhere(allowed)]
    return {"delay_frames": float(shift[0]), "windows": windows, "candidates": candidates}


def stretch_attack(signal, semitones, frames=CLIP_FRAMES):
    ratio = Fraction(2 ** (semitones / 12)).limit_denominator(65536)
    # Keep the detected onset at the center of the original alignment margin.
    first = round(ALIGNMENT * (ratio - 1))
    return resample(signal, ratio)[first:first + frames]


def rank_tunes(dry, observed):
    """Suggest dry retakes by attack shape. These scores never enter pad consensus."""
    attack = slice(ALIGNMENT, ALIGNMENT + WINDOW)
    dry_rms, observed_rms = (np.std(signal[attack], axis=0) for signal in (dry, observed))
    active = (dry_rms >= FLOOR) & (observed_rms >= FLOOR)
    if not active.any():
        return []
    dry = dry[:, active] / dry_rms[active]
    observed = observed[:, active] / observed_rms[active]
    frames = np.arange(CLIP_FRAMES)
    scores = []
    for tune in range(-12, 13):
        # Linear interpolation suffices for choosing which pitch to record next.
        source = dry if tune < 0 else observed
        positions = ALIGNMENT + (frames - ALIGNMENT) * 2 ** (-abs(tune) / 12)
        slower = np.column_stack([np.interp(positions, frames, channel) for channel in source.T])
        reference, strike = (slower, observed) if tune < 0 else (dry, slower)
        _, early, late, _ = ReferenceAudio([reference]).compare(strike)
        scores.append(dict(tune=tune, attack_correlation=float(early[0]),
                           second_correlation=float(late[0]) if np.isfinite(late[0]) else None))
    return sorted(scores, key=lambda row: row["attack_correlation"], reverse=True)[:2]


def fit_tuned_pair(dry, observed, ratios, tolerance):
    matches = []
    candidates = []
    for tune in range(-12, 13):
        # Stretch the faster take so both aligned windows fit in the captured audio.
        slow_dry = stretch_attack(dry, -tune) if tune < 0 else dry
        slow_observed = stretch_attack(observed, tune) if tune > 0 else observed
        result = fit_pair(slow_dry, slow_observed, ratios, tolerance)
        settings = result.pop("candidates", [])
        if settings:
            matches.append({"tune": tune, **result})
            candidates.extend({"tune": tune, **setting} for setting in settings)
    return {"tuning_matches": matches, "candidates": candidates}


# The envelope is updated once per eight stereo frames. Estimate it from
# the first 220 ms in 10 ms bins after checking the two attack windows.
DECAY_BIN = RATE // 100
DECAY_BINS = 22
DECAY_FRAMES = DECAY_BIN * DECAY_BINS + 2 * ALIGNMENT


def decay_loss(code):
    """Positive dB/s at Attack 0, before envelope rounding and the noise floor."""
    if type(code) is not int or not 1 <= code <= 98:
        raise ValueError("expected an active decay code from 1 through 98")
    divisor = max(1, code * code // 2)
    step = (65000 << 15) // divisor
    return -20 * math.log10(1 - step / (1 << 31)) * CORE_RATE / (8 * FRAME_CYCLES)


def fit_short_decay(dry, observed, ratios, tolerance, *, window_ms=60):
    """Fit the envelope before testing waveform similarity on a short, fixed-pitch strike."""
    if window_ms not in (20, 30, 40, 60):
        raise ValueError("invalid decay window length")
    width = RATE * window_ms // 1000
    if min(len(dry), len(observed)) < CLIP_FRAMES:
        raise MissingAttack("short decay fitting needs two full attack windows")

    def normalized(signal):
        rms = signal[ALIGNMENT:ALIGNMENT + WINDOW].std(axis=0, dtype=np.float64)
        return signal * np.divide(1, rms, out=np.zeros_like(rms), where=rms >= FLOOR)

    shift, *_ = ReferenceAudio([normalized(dry)]).compare(normalized(observed), fractional=True)
    start = np.rint((shift + ALIGNMENT) * PHASES).astype(int)
    reference = ReferenceAudio([dry])
    reference.prepare_subframes()
    # Apply decay to raw samples. Removing DC before shaping would modulate the offset.
    frames, phases = np.divmod(start, PHASES)
    expected = np.stack([reference.fractional_samples(np.array([0]), frames, phases, offset)[0, :width]
                         for offset in (0, width)]).astype(np.float64)
    actual = observed[ALIGNMENT:ALIGNMENT + 2 * width].reshape(2, width, 2).astype(np.float64)
    actual -= actual.mean(axis=1, keepdims=True)
    power = np.square(actual).sum(axis=1)
    candidates = []
    result = {"delay_frames": float(shift[0]), "candidates": candidates}
    if np.any(power < FLOOR**2 * width):
        return result

    time = np.arange(2 * width).reshape(2, width, 1) / RATE
    with np.errstate(divide="ignore"):
        predicted = 20 * np.log10(ratios)
    for code in range(1, 99):
        shaped = expected * 10 ** (-decay_loss(code) * time / 20)
        shaped -= shaped.mean(axis=1, keepdims=True)
        source = np.square(shaped).sum(axis=1)
        covariance = (shaped * actual).sum(axis=1)
        if np.any(source < FLOOR**2 * width):
            continue
        correlation = covariance / np.sqrt(source * power)
        if not np.all(correlation >= MINIMUM_CORRELATION):
            continue
        gain = 20 * np.log10(covariance / source)
        errors = np.max(np.abs(predicted[:, :, None, :] - gain), axis=(2, 3))
        for level, pan in np.argwhere(errors <= tolerance):
            candidates.append(dict(level=int(level), pan=int(pan), decay=code,
                                   max_error_db=float(errors[level, pan]),
                                   min_correlation=float(correlation.min())))
    return result


def fit_decay_pair(dry, observed, ratios, tolerance, *, fit_tune):
    """Estimate a falling drum envelope, keeping time in the observed pitch domain."""
    if min(len(dry), len(observed)) < DECAY_FRAMES:
        raise MissingAttack("decay fitting needs a longer attack clip")
    matches = []
    tunings = range(-12, 13) if fit_tune else (0,)
    for tune in tunings:
        reference = stretch_attack(dry, -tune, DECAY_FRAMES) if tune < 0 else dry
        strike = stretch_attack(observed, tune, DECAY_FRAMES) if tune > 0 else observed
        attack = fit_pair(reference[:CLIP_FRAMES], strike[:CLIP_FRAMES], ratios, tolerance)
        if "delay_frames" not in attack:
            continue
        frames = np.arange(DECAY_BINS * DECAY_BIN) + ALIGNMENT
        # Linear interpolation attenuates bright attacks and biases the fitted level and decay.
        offset = attack["delay_frames"]
        start = math.floor(offset)
        length = 2 * len(reference)
        phase = np.exp(2j * np.pi * np.fft.rfftfreq(length) * (offset - start))
        spectrum = np.fft.rfft(reference, length, axis=0)
        expected = np.fft.irfft(spectrum * phase[:, None], length, axis=0)[frames + start]
        actual = strike[frames]

        def rms(signal):
            return np.std(signal.reshape(DECAY_BINS, DECAY_BIN, 2), axis=1, dtype=np.float64)

        source, target = rms(expected), rms(actual)
        if np.any(source < FLOOR) or np.any(target < FLOOR):
            continue
        time = (np.arange(DECAY_BINS) + 0.5) * DECAY_BIN / RATE / 2 ** (max(tune, 0) / 12)
        gain = 20 * np.log10(target / source)
        slopes, levels = np.polyfit(time, gain, 1)
        loss = -float(slopes.mean())
        code = min(range(1, 99), key=lambda value: abs(decay_loss(value) - loss))
        predicted = decay_loss(code)
        if abs(predicted - loss) > 0.2:
            continue
        with np.errstate(divide="ignore"):
            errors = np.max(np.abs(20 * np.log10(ratios) - levels), axis=-1)
        for level, pan in np.argwhere(errors <= tolerance):
            residual = gain + predicted * time[:, None] - 20 * np.log10(ratios[level, pan])
            error = float(np.sqrt(np.mean(residual ** 2)))
            if error <= tolerance:
                matches.append(dict(level=int(level), pan=int(pan), tune=tune, decay=code,
                                    loss_db_per_second=loss, rms_residual_db=error))
    return {"candidates": matches}


def recordings(paths, profiles):
    for path in paths:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        validate_manifest(path, manifest)
        if manifest["profile"] == "preset-index-test" and "preset-bypass" in profiles:
            from pad_index_probe import verified_probe

            probe = verified_probe(path)
            # Only the first strike of each pair retains the factory sound.
            manifest = dict(probe, profile="preset-bypass", samples=probe["samples"][::2])
        if manifest["profile"] not in profiles:
            raise ValueError(f"unexpected profile in {path}")
        for take in manifest["samples"]:
            yield tuple(take[key] for key in KEYS), path, manifest, take


def compare_pads(firmware, dry_paths, observed_paths, tolerance, *, fit_tune=False, fit_decay=False, rank_tune=False,
                 layer=None, pads=None, programs=None, velocities=None, dry_targets_only=False,
                 short_attack=False, short_decay=False, decay_window_ms=None):
    if decay_window_ms is not None and not short_decay:
        raise ValueError("decay window requires short decay")
    if short_decay and (fit_tune or fit_decay or rank_tune or short_attack):
        raise ValueError("short decay requires a separate fixed-tuning comparison")
    if short_attack and (fit_tune or fit_decay or rank_tune):
        raise ValueError("short attacks require fixed tuning and constant gain")
    if rank_tune and (fit_tune or fit_decay):
        raise ValueError("rank tunings separately from fitting tune or decay")

    def selected(take):
        return ((layer is None or take["layer"] == layer)
                and (pads is None or take["pad"] in pads)
                and (programs is None or take["program"] in programs)
                and (velocities is None or take["velocity"] in velocities))

    gains = level_table(firmware)
    frames = DECAY_FRAMES if fit_decay else CLIP_FRAMES
    references = defaultdict(list)
    targets = set()
    for key, path, m, take in recordings(dry_paths, ("preset-dry", "preset-tuned")):
        if not selected(take):
            continue
        targets.add(key)
        if matching_blocker(take) is None:
            references[key].append((path, m, take))
    if dry_targets_only and not targets:
        raise ValueError("no selected dry targets")
    missing = targets.copy()
    results = []
    for key, path, manifest, take in recordings(observed_paths, ("stock", "preset-bypass")):
        if not selected(take) or (dry_targets_only and key not in targets):
            continue
        missing.discard(key)
        row = dict(zip(KEYS, key, strict=True)) | {"profile": manifest["profile"], "observed_sha256": take["sha256"],
                                                  "manifest": str(path), "comparisons": []}
        results.append(row)
        blocker = matching_blocker(take)
        if blocker is not None:
            row["reason"] = blocker
            continue
        for reference, dry_manifest, dry in references[key]:
            if manifest["preamp"] != dry_manifest["preamp"]:
                continue
            solution = {"dry_sha256": dry["sha256"], "dry_manifest": str(reference)}
            try:
                if fit_decay and any(
                    row["note_off_frame"] - row["midi_frame"] < frames - ALIGNMENT for row in (dry, take)
                ):
                    raise MissingAttack("Note Off falls inside the decay comparison window")
                dry_wave, _ = load_attack(reference, dry, clip_frames=frames)
                observed_wave, _ = load_attack(path, take, clip_frames=frames)
            except MissingAttack as error:
                solution["reason"] = str(error)
            else:
                controls = dry_manifest["pad_properties"][take["layer"]]
                if dry_manifest.get("profile") == "preset-tuned":
                    tune = dry.get("dry_tune")
                    dry_pad_properties(take["layer"], tune=tune)
                    controls = controls | {"42": tune}
                if (fit_tune or rank_tune) and controls["42"] != 0:
                    raise ValueError("tuning recovery requires an untransposed dry take")
                ratios = pan_ratios(gains, controls["40"], controls["41"])
                if rank_tune:
                    solution["retake_tunings"] = rank_tunes(dry_wave, observed_wave)
                elif fit_decay or short_decay:
                    if manifest["profile"] != "preset-bypass" or controls["43"] or controls["44"]:
                        raise ValueError("decay recovery requires bypass and zero dry attack and decay")
                    if short_decay:
                        width_ms = 60 if decay_window_ms is None else decay_window_ms
                        solution.update(fit_short_decay(dry_wave, observed_wave, ratios, tolerance,
                                                        window_ms=width_ms))
                        if decay_window_ms is not None:
                            solution["decay_window_ms"] = width_ms
                    else:
                        solution.update(fit_decay_pair(dry_wave, observed_wave, ratios, tolerance, fit_tune=fit_tune))
                elif fit_tune:
                    solution.update(fit_tuned_pair(dry_wave, observed_wave, ratios, tolerance))
                else:
                    solution.update(fit_pair(dry_wave, observed_wave, ratios, tolerance, short_attack=short_attack))
                    if short_attack:
                        solution["gain_window_ms"] = 20
                if controls["42"]:
                    solution["dry_tune"] = controls["42"]
                    for candidate in solution.get("candidates", []):
                        candidate["tune"] = controls["42"]
            row["comparisons"].append(solution)
        if not row["comparisons"]:
            row["reason"] = "no comparable dry reference"
    if dry_targets_only and missing:
        raise ValueError(f"missing observations for {len(missing)} dry targets, including {min(missing)}")
    return {"firmware_sha256": sha256(firmware).hexdigest(), "minimum_correlation": MINIMUM_CORRELATION,
            "gain_tolerance_db": tolerance, "takes": results}


def compare_fixed_windows(firmware, dry_paths, observed_paths, tolerance, *, retry_short_decay=False, **selection):
    """Keep every fixed-tuning fit. Repeated windows share the observation digest."""
    dry_paths, observed_paths = tuple(dry_paths), tuple(observed_paths)
    results = []
    for method, options in (("gain_60ms", {}), ("gain_20ms", {"short_attack": True}),
                            ("decay_120ms", {"short_decay": True}), ("decay_220ms", {"fit_decay": True})):
        report = compare_pads(firmware, dry_paths, observed_paths, tolerance, **selection, **options)
        for take in report["takes"]:
            if take["profile"] != "preset-bypass":
                raise ValueError("fixed-window decay comparisons require effects-bypassed observations")
            results.append(take | {"method": method})
    if retry_short_decay:
        def observation(take):
            return tuple(take[field] for field in (*KEYS, "observed_sha256"))

        matched = {observation(t) for t in results if any(c.get("candidates") for c in t["comparisons"])}
        missing = {observation(t) for t in results} - matched
        if missing:
            # Retain all alternative fits for the same strike, even if the first width succeeds.
            for width in (20, 30, 40):
                retry = compare_pads(firmware, dry_paths, observed_paths, tolerance, **selection,
                                     short_decay=True, decay_window_ms=width)
                results.extend(t | {"method": f"decay_{2 * width}ms"} for t in retry["takes"]
                               if observation(t) in missing)
    return report | {"takes": results}


def pad_consensus(takes):
    """Combine alternative dry matches per observation before comparing repeated strikes."""
    fields = ("profile", "program", "layer", "pad", "note")
    groups = defaultdict(dict)
    for take in takes:
        key = tuple(take[field] for field in fields)
        options = groups[key].setdefault(take["observed_sha256"], set())
        for comparison in take["comparisons"]:
            for controls in comparison.get("candidates", []):
                options.add((controls["level"], controls["pan"], controls.get("tune", 0), controls.get("decay", 0)))

    results = []
    for key, observations in sorted(groups.items()):
        matches = [options for options in observations.values() if options]
        common = set.intersection(*matches) if matches else set()
        candidates = [dict(level=level, pan=pan, tune=tune) | ({"decay": decay} if decay else {})
                      for level, pan, tune, decay in sorted(common)]
        results.append(dict(zip(fields, key, strict=True)) | {
            "matched": len(matches),
            "unmatched_sha256": sorted(h for h, options in observations.items() if not options),
            "conflict": bool(matches and not common),
            "candidates": candidates,
        })
    return results


def assignment_candidates(report, levels, *, include_shared=False):
    """Join complete control fits to unique IDs or provisional groups pending ROM verification."""
    if levels["firmware_sha256"] != report["firmware_sha256"]:
        raise ValueError("kit levels and pad controls use different firmware")

    def key(row):
        return row["program"], row["layer"], row["pad"]

    indices = {}
    for row in levels["assignments"]:
        if row["layer"] == "bass":
            continue
        target = key(row)
        if target in indices:
            raise ValueError(f"duplicate kit assignment for {target}")
        choices = row["gain_compatible_indices"]
        if not isinstance(choices, list) or any(type(i) is not int or not 0 <= i < 1500 for i in choices):
            raise ValueError(f"invalid sound indices for {target}")
        indices[target] = choices

    candidates = []
    seen = set()
    for row in report["consensus"]:
        if row["profile"] != "preset-bypass":
            continue
        target = key(row)
        if target in seen:
            raise ValueError(f"multiple bypass notes for {target}")
        seen.add(target)
        if target not in indices:
            raise ValueError(f"missing kit assignment for {target}")
        choices = indices[target]
        if not choices or (len(choices) > 1 and not include_shared):
            continue
        if (len(row["candidates"]) == 1 and row["matched"]
                and not row["unmatched_sha256"] and not row["conflict"]):
            candidate = dict(program=row["program"], layer=row["layer"], pad=row["pad"],
                             note=row["note"], index=min(choices), controls=row["candidates"][0])
            if len(choices) > 1:
                if len(set(choices)) != len(choices):
                    raise ValueError(f"duplicate candidate indices for {target}")
                candidate["candidate_indices"] = sorted(choices)
            candidates.append(candidate)
    return candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--dry", type=Path, action="append", required=True, help="Preset-dry or preset-tuned manifest")
    parser.add_argument("--dry-targets-only", action="store_true",
                        help="Require observations for every selected dry target and skip unrelated strikes")
    parser.add_argument("--observed", type=Path, action="append", required=True, help="Stock or effects-bypassed manifest")
    parser.add_argument("--program", type=int, action="append", choices=range(100), metavar="0..99",
                        help="Restrict observations to this factory program (repeatable)")
    parser.add_argument("--velocity", type=int, action="append", choices=range(1, 128), metavar="1..127",
                        help="Restrict observations to this MIDI velocity (repeatable)")
    parser.add_argument("--layer", choices=("drum", "percussion"), help="Restrict observations to one layer")
    parser.add_argument("--pad", type=int, choices=range(1, 13), action="append",
                        help="Restrict observations to this pad number (repeatable)")
    parser.add_argument("--gain-tolerance-db", type=float, default=0.12)
    parser.add_argument("--fit-tune", action="store_true", help="Fit pad tuning from -12 to +12 semitones")
    parser.add_argument("--rank-tune", action="store_true",
                        help="Suggest two dry retake pitches by attack correlation without fitting controls")
    parser.add_argument("--short-attack", action="store_true",
                        help="Fit fixed-tuning pad gain in two 20 ms windows for rapidly fading hits")
    parser.add_argument("--short-decay", action="store_true",
                        help="Fit active decay at the recorded tuning in two stereo windows (default 60 ms each)")
    parser.add_argument("--decay-window-ms", type=int, choices=(20, 30, 40, 60),
                        help="Length of each of the two --short-decay windows after full attack alignment")
    parser.add_argument("--fit-decay", action="store_true", help="Estimate active drum decay from 220 ms of audio")
    parser.add_argument("--all-windows", action="store_true",
                        help="Run both gain and both decay fits on bypassed observations at the recorded tuning")
    parser.add_argument("--retry-short-decay", action="store_true",
                        help="Retry unmatched --all-windows strikes with pairs of 20, 30 and 40 ms windows")
    parser.add_argument("--consensus", action="store_true",
                        help="Report common pad controls across matched observations and list unmatched takes")
    parser.add_argument("--kit-levels", type=Path, help="Join bypass consensus with a fit_kit_levels.py report")
    args = parser.parse_args()
    if args.retry_short_decay and not args.all_windows:
        parser.error("--retry-short-decay requires --all-windows")
    if args.decay_window_ms is not None and not args.short_decay:
        parser.error("--decay-window-ms requires --short-decay")
    if args.kit_levels and not args.consensus:
        parser.error("--kit-levels requires --consensus")
    if args.rank_tune and args.consensus:
        parser.error("retake suggestions cannot be used for control consensus")
    if args.all_windows and any((args.rank_tune, args.fit_tune, args.fit_decay, args.short_attack, args.short_decay)):
        parser.error("--all-windows cannot be combined with individual fit modes")
    if not math.isfinite(args.gain_tolerance_db) or args.gain_tolerance_db <= 0:
        parser.error("expected a finite positive gain tolerance")
    try:
        compare = compare_fixed_windows if args.all_windows else compare_pads
        if args.all_windows:
            options = dict(retry_short_decay=args.retry_short_decay)
        else:
            options = dict(fit_tune=args.fit_tune, fit_decay=args.fit_decay, rank_tune=args.rank_tune,
                           short_attack=args.short_attack, short_decay=args.short_decay,
                           decay_window_ms=args.decay_window_ms)
        result = compare(args.firmware.read_bytes(), args.dry, args.observed, args.gain_tolerance_db,
                         layer=args.layer, pads=args.pad, programs=args.program, velocities=args.velocity,
                         dry_targets_only=args.dry_targets_only, **options)
        if args.consensus:
            result["consensus"] = pad_consensus(result["takes"])
        if args.kit_levels:
            evidence = args.kit_levels.read_bytes()
            result["assignment_candidates"] = assignment_candidates(result, json.loads(evidence))
            result["kit_levels_sha256"] = sha256(evidence).hexdigest()
    except (OSError, ValueError, KeyError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
