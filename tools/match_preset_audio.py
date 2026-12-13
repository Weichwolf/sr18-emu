#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare dry factory pad takes with a local corpus of indexed SR-18 sounds."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import wave

import numpy as np

from capture_audio import FULL_SCALE, PCM_WIDTH, PRE_ROLL, file_hash, stereo_pcm, validate_manifest
from sample_capture import RATE

WINDOW = RATE * 60 // 1000
ALIGNMENT = RATE * 6 // 1000
CLIP_FRAMES = 2 * (WINDOW + ALIGNMENT)
FFT_FRAMES = 1 << (CLIP_FRAMES - 1).bit_length()
FLOOR = 10 ** (-80 / 20)
PHASES = 16


class MissingAttack(ValueError):
    """The take has insufficient isolated audio for alignment."""


def matching_blocker(take):
    full_attack = (take.get("attack_detected") is True and take.get("clipped") is False
                   and take.get("tail_above_threshold") is True)
    if not take["usable"] and not full_attack:
        return "capture has no usable unclipped attack"
    if "note_off_frame" in take and "midi_frame" in take:
        if take["note_off_frame"] - take["midi_frame"] < CLIP_FRAMES - ALIGNMENT:
            return "Note Off falls inside the comparison window"
    return None


def comparison_key(manifest, take):
    layer = take["layer"]
    if layer not in ("drum", "percussion", "bass"):
        raise ValueError(f"unknown SR-18 instrument layer {layer!r}")
    properties = manifest["pad_properties"]
    if manifest["profile"] in ("preset-dry", "preset-indexed"):
        properties = properties[layer]
    controls = json.dumps(
        [properties, manifest["effect_properties"], manifest["preamp"]], sort_keys=True,
    )
    # The drum/percussion voice engine selects the source using a fixed note.
    key = take["note"] if layer == "bass" else None
    return key, take["velocity"], controls


def _attack_samples(path, take, clip_frames, calibration_gain):
    if not np.isfinite(calibration_gain) or calibration_gain == 0:
        raise ValueError("expected a finite nonzero calibration gain")
    wav_path = path.parent / take["file"]
    if file_hash(wav_path) != take["sha256"]:
        raise ValueError(f"recording hash changed for {wav_path}")
    with wave.open(str(wav_path), "rb") as wav:
        if (wav.getframerate(), wav.getsampwidth(), wav.getnchannels(), wav.getnframes()) != (
            RATE, PCM_WIDTH, 2, take["frames"],
        ):
            raise ValueError(f"recording format or length differs from the manifest for {wav_path}")
        frames = min(wav.getnframes(), RATE // 2 + max(0, clip_frames - CLIP_FRAMES))
        raw = wav.readframes(frames)
    if len(raw) != frames * 2 * PCM_WIDTH:
        raise ValueError(f"incomplete recording in {wav_path}")
    return attack_samples(raw, clip_frames, calibration_gain)


def attack_samples(raw, clip_frames=CLIP_FRAMES, calibration_gain=1.0):
    """Locate the onset in stereo PCM24 with the same pre-roll as an extracted take."""
    if len(raw) % (2 * PCM_WIDTH) or not np.isfinite(calibration_gain) or calibration_gain == 0:
        raise ValueError("expected complete PCM24 frames and finite nonzero calibration gain")
    frames = len(raw) // (2 * PCM_WIDTH)
    if frames < PRE_ROLL + clip_frames:
        raise MissingAttack("recording ends inside the comparison window")
    samples = np.asarray(stereo_pcm(raw), dtype=np.float32).T / FULL_SCALE
    if calibration_gain != 1.0:
        samples = samples.astype(np.float64) * calibration_gain
    bin_width = RATE // 1000
    span = samples[: min(len(samples), RATE // 2) // bin_width * bin_width]
    # A constant channel offset should not raise the threshold for a transient.
    span = span - samples[:PRE_ROLL].mean(axis=0)
    powers = np.mean(span.reshape(-1, bin_width, 2) ** 2, axis=(1, 2))
    first_bin = (PRE_ROLL + bin_width - 1) // bin_width
    response = powers[first_bin:]
    quiet = np.mean(span[:PRE_ROLL] ** 2)
    threshold = max(FLOOR**2, 16 * quiet, 0.0004 * np.max(response))
    crossings = np.flatnonzero((response[1:] >= threshold) & (response[:-1] >= threshold))
    if not len(crossings):
        raise MissingAttack("no attack above the pre-roll level")
    onset = (first_bin + int(crossings[0])) * bin_width
    if onset + clip_frames - ALIGNMENT > len(samples):
        raise MissingAttack("recording ends inside the comparison window")
    return samples, onset


def load_attack(path, take, *, clip_frames=CLIP_FRAMES, calibration_gain=1.0):
    """Apply a signed linear calibration before the absolute onset floor and return the scaled clip."""
    samples, onset = _attack_samples(path, take, clip_frames, calibration_gain)
    return samples[onset - ALIGNMENT : onset - ALIGNMENT + clip_frames], onset


def paired_attacks(path, first, second):
    """Use the earlier detected onset relative to MIDI for both takes from one session."""
    x, a = _attack_samples(path, first, CLIP_FRAMES, 1.0)
    y, b = _attack_samples(path, second, CLIP_FRAMES, 1.0)
    if abs(a - b) + ALIGNMENT >= WINDOW:
        raise MissingAttack("both detected attacks must fit in the first comparison window")
    start = min(a, b) - ALIGNMENT
    return x[start:start + CLIP_FRAMES], y[start:start + CLIP_FRAMES], (a, b)


class ReferenceAudio:
    def __init__(self, recordings):
        self.samples = np.asarray(recordings, dtype=np.float32)
        self.spectrum = np.fft.rfft(self.samples, FFT_FRAMES, axis=1)
        sums = np.pad(np.cumsum(self.samples, axis=1, dtype=np.float64), ((0, 0), (1, 0), (0, 0)))
        raw_power = np.square(self.samples).sum(axis=2)
        totals = np.pad(np.cumsum(raw_power, axis=1, dtype=np.float64), ((0, 0), (1, 0)))
        means = (sums[:, WINDOW:] - sums[:, :-WINDOW]) / WINDOW
        self.power = np.maximum(
            0, totals[:, WINDOW:] - totals[:, :-WINDOW] - WINDOW * np.square(means).sum(axis=2),
        )
        self.subframes = None
        self.fractional_power = None
        self.fractional_mean = None

    def prepare_subframes(self):
        if self.subframes is not None:
            return
        width = CLIP_FRAMES * PHASES
        self.subframes = np.empty((len(self.samples), PHASES, CLIP_FRAMES, 2), dtype=np.float32)
        # Record centering and energy for both windows at every candidate offset.
        # Their values depend on the indexed source, so reuse them across pads.
        starts = 2 * ALIGNMENT + 1
        self.fractional_power = np.empty((len(self.samples), PHASES, 2, starts), dtype=np.float64)
        self.fractional_mean = np.empty((len(self.samples), PHASES, 2, starts, 2), dtype=np.float64)
        for first in range(0, len(self.samples), 16):
            block = self.spectrum[first:first + 16].copy()
            # Zero padding turns the original Nyquist bin into a conjugate pair.
            block[:, -1] *= 0.5
            interpolated = np.fft.irfft(block, FFT_FRAMES * PHASES, axis=1)
            phase_grid = interpolated[:, :width].reshape(-1, CLIP_FRAMES, PHASES, 2)
            batch = slice(first, first + len(block))
            self.subframes[batch] = phase_grid.swapaxes(1, 2) * PHASES
            samples = self.subframes[batch]
            sums = np.pad(
                np.cumsum(samples, axis=2, dtype=np.float64), ((0, 0), (0, 0), (1, 0), (0, 0)),
            )
            squares = np.square(samples, dtype=np.float64).sum(axis=3)
            totals = np.pad(np.cumsum(squares, axis=2), ((0, 0), (0, 0), (1, 0)))
            for window in (0, 1):
                start = window * WINDOW
                stop = start + WINDOW
                means = (sums[:, :, stop:stop + starts] - sums[:, :, start:start + starts]) / WINDOW
                raw_power = totals[:, :, stop:stop + starts] - totals[:, :, start:start + starts]
                self.fractional_mean[batch, :, window] = means
                self.fractional_power[batch, :, window] = np.maximum(
                    0, raw_power - WINDOW * np.square(means).sum(axis=3),
                )

    def fractional_samples(self, rows, frames, phases, additional_frames):
        # Select a contiguous stereo window per source instead of gathering each frame.
        windows = np.lib.stride_tricks.sliding_window_view(self.subframes, WINDOW, axis=2)
        return windows[rows, phases, frames + additional_frames].swapaxes(-1, -2)

    def fractional_window(self, starts, additional_frames=0):
        frames, phases = np.divmod(starts, PHASES)
        rows = np.arange(len(starts))
        window = self.fractional_samples(rows, frames, phases, additional_frames).astype(np.float64)
        window -= window.mean(axis=1, keepdims=True)
        return window

    def fractional_metrics(self, starts, observation, window):
        frames, phases = np.divmod(starts, PHASES)
        rows = np.arange(len(starts))
        shifted = self.fractional_samples(rows, frames, phases, window * WINDOW)
        dots = np.einsum("nfc,fc->n", shifted, observation, dtype=np.float64)
        # Subtract the reference means from the dot product without making
        # a centered copy of each candidate window.
        means = self.fractional_mean[rows, phases, window, frames]
        dots -= np.einsum("nc,c->n", means, observation.sum(axis=0))
        return dots, self.fractional_power[rows, phases, window, frames]

    def refine_alignment(self, offsets, early):
        self.prepare_subframes()
        integer = offsets * PHASES
        best_start = integer.copy()
        best_score = np.full(len(offsets), -np.inf)
        best_power = np.zeros(len(offsets))
        early_power = np.square(early).sum()
        for phase in range(-PHASES // 2, PHASES // 2 + 1):
            start = np.clip(integer + phase, 0, 2 * ALIGNMENT * PHASES)
            products, power = self.fractional_metrics(start, early, 0)
            with np.errstate(divide="ignore", invalid="ignore"):
                score = products / np.sqrt(power * early_power)
            better = score > best_score
            best_start[better] = start[better]
            best_score[better] = score[better]
            best_power[better] = power[better]
        best_score[~np.isfinite(best_score)] = 0
        return best_start, np.clip(best_score, -1, 1), best_power

    def full_alignment(self, cross, early):
        """Find a fractional peak even when a different cycle wins on the integer grid."""
        self.prepare_subframes()
        limit = 2 * ALIGNMENT * PHASES + 1
        offsets = np.empty(len(cross), dtype=np.int64)
        early_power = np.square(early).sum()
        for first in range(0, len(cross), 16):
            batch = slice(first, first + 16)
            # As in prepare_subframes, split the original Nyquist bin.
            spectrum = cross[batch].copy()
            spectrum[:, -1] *= 0.5
            products = np.fft.irfft(spectrum, FFT_FRAMES * PHASES, axis=1)[:, :limit] * PHASES
            power = self.fractional_power[batch, :, 0].swapaxes(1, 2)
            power = power.reshape(len(spectrum), -1)[:, :limit]
            with np.errstate(divide="ignore", invalid="ignore"):
                scores = products / np.sqrt(power * early_power)
            scores[~np.isfinite(scores)] = -np.inf
            offsets[batch] = np.argmax(scores, axis=1)
        # Recompute the selected score directly from the interpolated samples.
        products, power = self.fractional_metrics(offsets, early, 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            scores = products / np.sqrt(power * early_power)
        scores[~np.isfinite(scores)] = 0
        return offsets, np.clip(scores, -1, 1), power

    def compare(self, observation, *, fractional=False, exhaustive=False):
        early = observation[ALIGNMENT : ALIGNMENT + WINDOW].astype(np.float64)
        early -= early.mean(axis=0)
        early_power = np.square(early).sum()
        spectrum = np.fft.rfft(early, FFT_FRAMES, axis=0)
        cross = (self.spectrum * spectrum.conj()).sum(axis=2)
        if exhaustive:
            starts, attack, aligned_power = self.full_alignment(cross, early)
        else:
            products = np.fft.irfft(cross, FFT_FRAMES, axis=1)[:, : 2 * ALIGNMENT + 1]
            early_reference_power = self.power[:, : 2 * ALIGNMENT + 1]
            with np.errstate(divide="ignore", invalid="ignore"):
                scores = products / np.sqrt(early_reference_power * early_power)
            scores[~np.isfinite(scores)] = 0
            offsets = np.argmax(scores, axis=1)
            rows = np.arange(len(offsets))
            attack = np.clip(scores[rows, offsets], -1, 1)
            aligned_power = early_reference_power[rows, offsets]

        late = observation[ALIGNMENT + WINDOW : ALIGNMENT + 2 * WINDOW].astype(np.float64)
        late -= late.mean(axis=0)
        late_power = np.square(late).sum()
        if fractional or exhaustive:
            if not exhaustive:
                starts, attack, aligned_power = self.refine_alignment(offsets, early)
            late_products, late_reference_power = self.fractional_metrics(starts, late, 1)
            offsets = starts / PHASES
        else:
            shifted = self.samples[rows[:, None], offsets[:, None] + WINDOW + np.arange(WINDOW)]
            late_reference_power = self.power[rows, offsets + WINDOW]
            late_products = (shifted * late).sum(axis=(1, 2))
        audibility = FLOOR**2 * 2 * WINDOW
        with np.errstate(divide="ignore", invalid="ignore"):
            gains = 10 * np.log10(early_power / aligned_power)
            decay = late_products / np.sqrt(late_reference_power * late_power)
        decay = np.clip(decay, -1, 1)
        # A silent decay contributes no shape evidence. If just one decay is audible,
        # the pair fails that window even if the attack follows the same waveform.
        comparable = (late_reference_power >= audibility) & (late_power >= audibility)
        silent = (late_reference_power < audibility) & (late_power < audibility)
        decay[~comparable] = 0
        decay[silent] = np.nan
        return offsets - ALIGNMENT, attack, decay, gains


def program_key(take):
    return take["program"], take["layer"], take["pad"], take["channel"], take["note"]


def observations(paths, *, same_program=False):
    for path in paths:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["profile"] != "preset-dry":
            raise ValueError(f"expected a preset-dry manifest in {path}")
        validate_manifest(path, manifest)
        for take in manifest["samples"]:
            key = comparison_key(manifest, take)
            if same_program:
                key += program_key(take)
            yield key, path, take


def references(corpus, requested, *, same_program=False):
    grouped = defaultdict(list)
    profile = "preset-indexed" if same_program else "dry"
    for path in sorted(corpus.rglob("extracted/manifest.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["profile"] != profile:
            continue
        validate_manifest(path, manifest)
        for take in manifest["samples"]:
            key = comparison_key(manifest, take)
            if same_program:
                if take["kit"] != take["program"]:
                    raise ValueError(f"inconsistent reference program in {path}")
                key += program_key(take)
            if key in requested:
                grouped[key].append((path, take))
    return grouped


def recording_scores(reference_audio, reference_takes, observation, onset, origins):
    shifts, attacks, decays, gains = reference_audio.compare(observation, fractional=True)
    scores = []
    for i, (path, take) in enumerate(reference_takes):
        index = take["requested_multisample_index"]
        decay = None if np.isnan(decays[i]) else float(decays[i])
        attack = float(attacks[i])
        score = min(attack, decay) if decay is not None else attack
        scores.append({
            "index": index, "score": score, "attack_correlation": attack, "decay_correlation": decay,
            "reference_delay_frames": origins[i] - onset + float(shifts[i]),
            "observation_over_reference_db": float(gains[i]) if np.isfinite(gains[i]) else None,
            "manifest": str(path), "file": take["file"], "sha256": take["sha256"],
        })
    return scores


def rank_indices(scores, field="score"):
    """Preserve the best take for each distinct index under the selected metric."""
    best = {}
    for row in scores:
        index = row["index"]
        if index not in best or row[field] > best[index][field]:
            best[index] = row
    return sorted(best.values(), key=lambda row: (-row[field], row["index"]))


def score_recording(reference_audio, reference_takes, observation, onset, origins):
    return rank_indices(recording_scores(reference_audio, reference_takes, observation, onset, origins))


def summarize_pads(by_pad):
    pads = []
    for (program, layer, pad), takes in by_pad.items():
        compared = dict.fromkeys(((result["note"], result["velocity"]) for result in takes), False)
        matches = []
        for result in takes:
            if result["reference_indices_compared"]:
                compared[result["note"], result["velocity"]] = True
                matches.append({candidate["index"] for candidate in result["candidates"]})
        missing = [{"note": note, "velocity": velocity} for (note, velocity), ready in compared.items() if not ready]
        consistent = sorted(set.intersection(*matches)) if not missing else []
        pads.append({"program": program, "layer": layer, "pad": pad, "probe_count": len(takes),
                     "uncompared_probes": missing, "consistent_indices": consistent})
    return pads


def repeat_correlations(factory, indexed, minimum):
    """Align repeated attacks once and compare independent halves and full averages."""
    if min(len(factory), len(indexed)) < 4:
        raise ValueError("need at least four repeats on both paths")
    signals = ReferenceAudio([*factory, *indexed])
    offsets, attacks, _, _ = signals.compare(factory[0], fractional=True)
    if min(attacks) < minimum:
        return None
    frames, phases = np.divmod(np.rint((ALIGNMENT + offsets) * PHASES).astype(int), PHASES)

    def correlation(a, b):
        a = a.mean(axis=0)
        b = b.mean(axis=0)
        a -= a.mean(axis=0)
        b -= b.mean(axis=0)
        scale = np.linalg.norm(a) * np.linalg.norm(b)
        return float(np.vdot(a, b) / scale) if scale else None

    windows = []
    for start in (0, WINDOW):
        aligned = signals.fractional_samples(np.arange(len(frames)), frames, phases, start)
        a, b = np.split(aligned.astype(np.float64), [len(factory)])
        windows.append({"start_frame": start, "combined": correlation(a, b),
                        "factory_halves": correlation(a[::2], a[1::2]),
                        "indexed_halves": correlation(b[::2], b[1::2]),
                        "cross_halves": [correlation(a[i::2], b[i::2]) for i in (0, 1)]})
    return windows


def compare_presets(corpus, paths, minimum, *, layer=None, same_program=False, require_indices=(),
                    attack_leaders=False, all_attacks=False):
    required = set(require_indices)
    if required and not same_program:
        raise ValueError("required indices need same-program references")
    groups = defaultdict(list)
    for key, path, take in observations(paths, same_program=same_program):
        if layer is None or take["layer"] == layer:
            groups[key].append((path, take))
    if (required or layer is not None) and not groups:
        raise ValueError(f"no preset probes for layer {layer}")
    indexed = references(corpus, groups, same_program=same_program)
    results = []
    excluded = []
    repeats = []
    by_pad = defaultdict(list)
    for key, takes in groups.items():
        available, recordings, origins = [], [], []
        if any(matching_blocker(take) is None for _, take in takes):
            for path, take in indexed[key]:
                try:
                    reason = matching_blocker(take)
                    if reason is not None:
                        raise MissingAttack(reason)
                    recording, onset = load_attack(path, take)
                except MissingAttack as error:
                    excluded.append({
                        "index": take["requested_multisample_index"], "velocity": take["velocity"],
                        "note": take["note"], "manifest": str(path), "file": take["file"],
                        "sha256": take["sha256"], "reason": str(error),
                    })
                    continue
                available.append((path, take))
                recordings.append(recording)
                origins.append(onset)
        reference_audio = ReferenceAudio(recordings) if recordings else None
        factory = {}
        for path, take in takes:
            program, layer, pad = take["program"], take["layer"], take["pad"]
            result = {
                "program": program, "layer": layer, "pad": pad, "note": take["note"],
                "velocity": take["velocity"], "repeat": take["repeat"], "manifest": str(path),
                "file": take["file"], "sha256": take["sha256"], "usable": take["usable"],
                "reference_indices_compared": 0, "best_candidate": None, "candidates": [],
            }
            reason = matching_blocker(take)
            if reason is not None:
                result["reason"] = reason
            elif reference_audio is None:
                result["reason"] = "no comparable indexed take"
            else:
                try:
                    audio, onset = load_attack(path, take)
                except MissingAttack as error:
                    result["reason"] = str(error)
                else:
                    if same_program and take["usable"]:
                        factory[take["sha256"]] = audio
                    scores = recording_scores(reference_audio, available, audio, onset, origins)
                    ranked = rank_indices(scores)
                    if all_attacks:
                        result["attack_scores"] = [
                            {"index": row["index"], "attack_correlation": row["attack_correlation"]}
                            for row in rank_indices(scores, "attack_correlation")
                        ]
                    if attack_leaders:
                        result["attack_leaders"] = rank_indices(scores, "attack_correlation")[:2]
                    result["reference_indices_compared"] = len(ranked)
                    result["best_candidate"] = ranked[0]
                    result["candidates"] = [candidate for candidate in ranked if candidate["score"] >= minimum]
                    if required:
                        result["required_comparisons"] = [row for row in ranked if row["index"] in required]
            if required:
                missing = required - {row["index"] for row in result.get("required_comparisons", [])}
                if missing:
                    raise ValueError(f"missing comparison for indices {sorted(missing)} on {path}: {take['file']}")
            results.append(result)
            by_pad[program, layer, pad].append(result)
        if len(factory) >= 4:
            candidates = defaultdict(dict)
            for (_, ref), recording in zip(available, recordings, strict=True):
                if ref["usable"] and ref["sha256"] not in factory:
                    candidates[ref["requested_multisample_index"]][ref["sha256"]] = recording
            for index, signals in candidates.items():
                if len(signals) < 4:
                    continue
                windows = repeat_correlations(list(factory.values()), list(signals.values()), minimum)
                repeats.append({"index": index, "program": program, "layer": layer, "pad": pad,
                                "note": take["note"], "velocity": take["velocity"], "windows": windows,
                                "factory_sha256": list(factory), "indexed_sha256": list(signals)})
    return {
        "sample_rate_hz": RATE, "minimum_correlation": minimum, "window_frames": WINDOW,
        "reference_profile": "preset-indexed" if same_program else "dry",
        "repeat_correlations": repeats,
        "maximum_alignment_frames": ALIGNMENT, "takes": results, "excluded_reference_takes": excluded,
        "pads": summarize_pads(by_pad),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path, help="Parent directory of dry index capture sessions")
    parser.add_argument("presets", type=Path, nargs="+", help="Preset-dry manifest files")
    parser.add_argument("--minimum-correlation", type=float, default=0.995)
    parser.add_argument("--all-attacks", action="store_true",
                        help="Keep every distinct attack score for cross-velocity substitution tests")
    parser.add_argument("--attack-leaders", action="store_true",
                        help="Also report the two best distinct attack matches for follow-up hardware tests")
    parser.add_argument("--layer", choices=("drum", "percussion", "bass"),
                        help="Compare only this layer across mixed preset sessions")
    parser.add_argument("--same-program", action="store_true",
                        help="Use only indexed references captured in the same temporary program and slot")
    parser.add_argument("--require-index", action="append", type=int, default=[],
                        help="Require this same-program comparison on every strike and report even a rejected score")
    args = parser.parse_args()
    if not args.corpus.is_dir() or not 0 < args.minimum_correlation <= 1:
        parser.error("expected a corpus directory and a minimum correlation in (0, 1]")
    try:
        result = compare_presets(args.corpus, args.presets, args.minimum_correlation,
                                 layer=args.layer, same_program=args.same_program, require_indices=args.require_index,
                                 attack_leaders=args.attack_leaders, all_attacks=args.all_attacks)
    except (OSError, ValueError, KeyError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
