#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare dry factory pad takes with a local corpus of indexed SR-18 sounds."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import wave

import numpy as np

from capture_audio import FULL_SCALE, PCM_WIDTH, PRE_ROLL, file_hash, stereo_pcm
from sample_capture import RATE

WINDOW = RATE * 60 // 1000
ALIGNMENT = RATE * 6 // 1000
CLIP_FRAMES = 2 * (WINDOW + ALIGNMENT)
FFT_FRAMES = 1 << (CLIP_FRAMES - 1).bit_length()
FLOOR = 10 ** (-80 / 20)


class MissingAttack(ValueError):
    """The take has insufficient isolated audio for alignment."""


def validate_manifest(path, manifest):
    if (manifest["sample_rate_hz"] != RATE or manifest["octa_inputs"] != [5, 6]
            or manifest["channels"] != 2 or manifest["pcm_bits"] != 24
            or manifest["xruns"] != 0 or manifest["dropped_midi_events"] != 0):
        raise ValueError(f"expected an intact 44.1 kHz stereo OCTA-CAPTURE manifest in {path}")


def comparison_key(manifest, take):
    layer = take["layer"]
    if layer not in ("drum", "percussion", "bass"):
        raise ValueError(f"unknown SR-18 instrument layer {layer!r}")
    properties = manifest["pad_properties"]
    if manifest["profile"] == "preset-dry":
        properties = properties[layer]
    controls = json.dumps(
        [properties, manifest["effect_properties"], manifest["preamp"]], sort_keys=True,
    )
    # The drum/percussion voice engine selects the source using a fixed note.
    key = take["note"] if layer == "bass" else None
    return key, take["velocity"], controls


def load_attack(path, take):
    wav_path = path.parent / take["file"]
    if file_hash(wav_path) != take["sha256"]:
        raise ValueError(f"recording hash changed for {wav_path}")
    with wave.open(str(wav_path), "rb") as wav:
        if (wav.getframerate(), wav.getsampwidth(), wav.getnchannels(), wav.getnframes()) != (
            RATE, PCM_WIDTH, 2, take["frames"],
        ):
            raise ValueError(f"recording format or length differs from the manifest for {wav_path}")
        frames = min(wav.getnframes(), RATE // 2)
        raw = wav.readframes(frames)
    if len(raw) != frames * 2 * PCM_WIDTH:
        raise ValueError(f"incomplete recording in {wav_path}")
    if frames < PRE_ROLL + CLIP_FRAMES:
        raise MissingAttack("recording ends inside the comparison window")
    samples = np.asarray(stereo_pcm(raw), dtype=np.float32).T / FULL_SCALE
    bin_width = RATE // 1000
    span = samples[: len(samples) // bin_width * bin_width]
    powers = np.mean(span.reshape(-1, bin_width, 2) ** 2, axis=(1, 2))
    first_bin = (PRE_ROLL + bin_width - 1) // bin_width
    response = powers[first_bin:]
    quiet = np.mean(samples[:PRE_ROLL] ** 2)
    threshold = max(FLOOR**2, 16 * quiet, 0.0004 * np.max(response))
    crossings = np.flatnonzero((response[1:] >= threshold) & (response[:-1] >= threshold))
    if not len(crossings):
        raise MissingAttack("no attack above the pre-roll level")
    onset = (first_bin + int(crossings[0])) * bin_width
    if onset + CLIP_FRAMES - ALIGNMENT > len(samples):
        raise MissingAttack("recording ends inside the comparison window")
    return samples[onset - ALIGNMENT : onset - ALIGNMENT + CLIP_FRAMES], onset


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

    def compare(self, observation):
        early = observation[ALIGNMENT : ALIGNMENT + WINDOW].astype(np.float64)
        early -= early.mean(axis=0)
        early_power = np.square(early).sum()
        spectrum = np.fft.rfft(early, FFT_FRAMES, axis=0)
        cross = (self.spectrum * spectrum.conj()).sum(axis=2)
        products = np.fft.irfft(cross, FFT_FRAMES, axis=1)[:, : 2 * ALIGNMENT + 1]
        early_reference_power = self.power[:, : 2 * ALIGNMENT + 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            scores = products / np.sqrt(early_reference_power * early_power)
        scores[~np.isfinite(scores)] = 0
        offsets = np.argmax(scores, axis=1)
        rows = np.arange(len(offsets))
        attack = np.clip(scores[rows, offsets], -1, 1)
        with np.errstate(divide="ignore", invalid="ignore"):
            gains = 10 * np.log10(early_power / early_reference_power[rows, offsets])

        late = observation[ALIGNMENT + WINDOW : ALIGNMENT + 2 * WINDOW].astype(np.float64)
        late -= late.mean(axis=0)
        shifted = self.samples[rows[:, None], offsets[:, None] + WINDOW + np.arange(WINDOW)]
        late_power = np.square(late).sum()
        late_reference_power = self.power[rows, offsets + WINDOW]
        audibility = FLOOR**2 * 2 * WINDOW
        with np.errstate(divide="ignore", invalid="ignore"):
            decay = (shifted * late).sum(axis=(1, 2)) / np.sqrt(late_reference_power * late_power)
        decay = np.clip(decay, -1, 1)
        # A silent decay contributes no shape evidence. If just one decay is audible,
        # the pair fails that window even if the attack follows the same waveform.
        comparable = (late_reference_power >= audibility) & (late_power >= audibility)
        silent = (late_reference_power < audibility) & (late_power < audibility)
        decay[~comparable] = 0
        decay[silent] = np.nan
        return offsets - ALIGNMENT, attack, decay, gains


def observations(paths):
    for path in paths:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["profile"] != "preset-dry":
            raise ValueError(f"expected a preset-dry manifest in {path}")
        validate_manifest(path, manifest)
        for take in manifest["samples"]:
            yield comparison_key(manifest, take), path, take


def references(corpus, requested):
    grouped = defaultdict(list)
    for path in sorted(corpus.rglob("extracted/manifest.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest["profile"] != "dry":
            continue
        validate_manifest(path, manifest)
        for take in manifest["samples"]:
            if take["usable"]:
                key = comparison_key(manifest, take)
                if key in requested:
                    grouped[key].append((path, take))
    return grouped


def score_recording(reference_audio, reference_takes, observation, onset, origins):
    shifts, attacks, decays, gains = reference_audio.compare(observation)
    ranked = {}
    for i, (path, take) in enumerate(reference_takes):
        index = take["requested_multisample_index"]
        decay = None if np.isnan(decays[i]) else float(decays[i])
        attack = float(attacks[i])
        score = min(attack, decay) if decay is not None else attack
        previous = ranked.get(index)
        if previous is None or score > previous["score"]:
            ranked[index] = {
                "index": index, "score": score, "attack_correlation": attack, "decay_correlation": decay,
                "reference_delay_frames": origins[i] - onset + int(shifts[i]),
                "observation_over_reference_db": float(gains[i]) if np.isfinite(gains[i]) else None,
                "manifest": str(path), "file": take["file"], "sha256": take["sha256"],
            }
    return sorted(ranked.values(), key=lambda candidate: (-candidate["score"], candidate["index"]))


def compare_presets(corpus, paths, minimum):
    groups = defaultdict(list)
    for key, path, take in observations(paths):
        groups[key].append((path, take))
    indexed = references(corpus, groups)
    results = []
    excluded = []
    by_pad = defaultdict(list)
    for key, takes in groups.items():
        available, recordings, origins = [], [], []
        if any(take["usable"] for _, take in takes):
            for path, take in indexed[key]:
                try:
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
        for path, take in takes:
            program, layer, pad = take["program"], take["layer"], take["pad"]
            result = {
                "program": program, "layer": layer, "pad": pad, "note": take["note"],
                "velocity": take["velocity"], "repeat": take["repeat"], "manifest": str(path),
                "file": take["file"], "sha256": take["sha256"], "usable": take["usable"],
                "reference_indices_compared": 0, "best_candidate": None, "candidates": [],
            }
            if reference_audio is not None and take["usable"]:
                try:
                    audio, onset = load_attack(path, take)
                except MissingAttack as error:
                    result["reason"] = str(error)
                else:
                    ranked = score_recording(reference_audio, available, audio, onset, origins)
                    result["reference_indices_compared"] = len(ranked)
                    result["best_candidate"] = ranked[0]
                    result["candidates"] = [candidate for candidate in ranked if candidate["score"] >= minimum]
            results.append(result)
            by_pad[program, layer, pad].append({candidate["index"] for candidate in result["candidates"]})
    return {
        "sample_rate_hz": RATE, "minimum_correlation": minimum, "window_frames": WINDOW,
        "maximum_alignment_frames": ALIGNMENT, "takes": results, "excluded_reference_takes": excluded,
        "pads": [
            {"program": program, "layer": layer, "pad": pad, "probe_count": len(matches),
             "consistent_indices": sorted(set.intersection(*matches))}
            for (program, layer, pad), matches in by_pad.items()
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path, help="Parent directory of dry index capture sessions")
    parser.add_argument("presets", type=Path, nargs="+", help="Preset-dry manifest files")
    parser.add_argument("--minimum-correlation", type=float, default=0.995)
    args = parser.parse_args()
    if not args.corpus.is_dir() or not 0 < args.minimum_correlation <= 1:
        parser.error("expected a corpus directory and a minimum correlation in (0, 1]")
    try:
        result = compare_presets(args.corpus, args.presets, args.minimum_correlation)
    except (OSError, ValueError, KeyError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
