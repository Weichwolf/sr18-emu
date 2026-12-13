# SPDX-License-Identifier: GPL-3.0-only
"""Compare indexed dry sounds across repeated velocities and complete stereo tails."""

import argparse
from itertools import combinations
import json
from pathlib import Path
import wave

import numpy as np

from capture_audio import FULL_SCALE, PRE_ROLL, RATE, capture_receipt, stereo_pcm
from match_preset_audio import FLOOR, ReferenceAudio, load_attack
from pad_index_probe import verified_capture
from pad_repeats import measure
from pad_source import remove_rumble
from sample_capture import acquisition


def tail_metrics(first, second, shift):
    """Apply the attack shift to the entire take with no gain or local timing adjustment."""
    start = max(0, int(np.ceil(shift)))
    stop = min(len(first), len(second) + int(np.floor(shift)))
    count = stop - start
    block = RATE // 20
    if count < block or first.shape[1:] != (2,) or second.shape[1:] != (2,):
        raise ValueError("expected overlapping stereo recordings")
    size = 1 << (len(second) + RATE - 1).bit_length()
    phase = np.exp(-2j * np.pi * np.fft.rfftfreq(size) * shift)
    aligned = np.fft.irfft(np.fft.rfft(second, size, axis=0) * phase[:, None], size, axis=0)
    x, y = first[start:stop], aligned[start:stop]
    if np.any(x.std(axis=0) == 0) or np.any(y.std(axis=0) == 0):
        raise ValueError("silent channel")
    correlations = [float(np.corrcoef(a, b)[0, 1]) for a, b in zip(x.T, y.T, strict=True)]

    def power(signal):
        return np.add.reduceat(signal**2, np.arange(0, count, block), axis=0) / np.minimum(
            block, count - np.arange(0, count, block))[:, None]

    a, b = power(x), power(y)
    audible = np.maximum(a, b) >= FLOOR**2
    if not audible.any():
        raise ValueError("no audible blocks")
    errors = 10 * np.log10(np.maximum(b[audible], 1e-30) / np.maximum(a[audible], 1e-30))
    return dict(correlation=correlations, max_block_db=float(np.max(abs(errors))))


def relative_gains(indices, levels, gains):
    """Return predicted linear gains for the proposed firmware layer levels."""
    if levels is None and gains is None:
        return dict.fromkeys(indices, 1)
    if (levels is None or gains is None or len(levels) != len(indices)
            or any(type(level) is not int or not 1 <= level <= 99 for level in levels)):
        raise ValueError("expected one nonzero layer level per sound and a firmware table")
    if (len(gains) != 100 or gains[0] != 0 or any(type(g) is not int for g in gains)
            or any(a >= b for a, b in zip(gains, gains[1:]))):
        raise ValueError("invalid layer gain table")
    return {index: gains[level] for index, level in zip(indices, levels, strict=True)}


def compare_strikes(first, second, predicted_ratio=None):
    """Compare at a fixed gain ratio without fitting either recording to the other."""
    a, x = first
    b, y = second
    score = measure(ReferenceAudio([a]), b)
    if predicted_ratio is not None:
        if not np.isfinite(predicted_ratio) or predicted_ratio <= 0:
            raise ValueError("expected a positive gain ratio")
        score["expected_db"] = float(20 * np.log10(predicted_ratio))
        score["residual_db"] = score["gain_db"] - score["expected_db"]
        # Attenuate only the louder prediction to avoid boosting the noise floor.
        if predicted_ratio > 1:
            y = y / predicted_ratio
        else:
            x = x * predicted_ratio
    return score | tail_metrics(x, y, score["shift_frames"])


def verified_schedule(path, indices, velocities, gate_ms, window_ms, repeats):
    """Bind indexed strikes to the complete dry MIDI sequence and recording settings."""
    manifest = verified_capture(path, "dry")
    folder = path.parents[1]
    events, plan = acquisition(indices, "drum", 1, 10, 36, 0, velocities, window_ms, gate_ms,
                               profile="dry", repeats=repeats)
    if events != [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]:
        raise ValueError("unexpected dry pair schedule")
    if (capture_receipt(folder) != (manifest["source_frame_count"], manifest["jack_period_frames"])
            or json.loads((folder / "preamp.json").read_text()) != manifest["preamp"]):
        raise ValueError("changed recording settings")
    seen = set()
    for take, expected in zip(manifest["samples"], plan["takes"], strict=True):
        if take["sha256"] in seen or any(take[k] != v for k, v in expected.items()):
            raise ValueError("reused or mismatched strike")
        seen.add(take["sha256"])
    return manifest


def compare(path, indices, velocities, gate_ms, window_ms, repeats, *, levels=None, gains=None):
    if (len(indices) < 2 or len(set(indices)) != len(indices) or repeats < 2
            or not velocities or len(set(velocities)) != len(velocities)):
        raise ValueError("expected distinct IDs, distinct velocities and at least two repeats")
    factors = relative_gains(indices, levels, gains)
    manifest = verified_schedule(path, indices, velocities, gate_ms, window_ms, repeats)
    clips = {}
    for take in manifest["samples"]:
        attack, onset = load_attack(path, take)
        with wave.open(str(path.parent / take["file"]), "rb") as wav:
            audio = np.asarray(stereo_pcm(wav.readframes(wav.getnframes())), dtype=float).T / FULL_SCALE
        audio -= audio[:PRE_ROLL].mean(axis=0)
        key = take["velocity"], take["requested_multisample_index"], take["repeat"]
        clips[key] = attack, remove_rumble(audio, 20)[onset:]

    results = []
    for velocity in velocities:
        keys = [key for key in clips if key[0] == velocity]
        for left, right in combinations(keys, 2):
            ratio = factors[right[1]] / factors[left[1]] if levels is not None else None
            score = compare_strikes(clips[left], clips[right], ratio)
            results.append(dict(velocity=velocity, left=left[1:], right=right[1:], **score))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("indices", type=int, nargs="+")
    parser.add_argument("--levels", type=int, nargs="+", help="Proposed layer level per ID in capture order")
    parser.add_argument("--firmware", type=Path, help="Read the layer gain table from this local v1.02 loader")
    parser.add_argument("--velocities", type=int, nargs="+", default=[48, 80, 112])
    parser.add_argument("--gate-ms", type=int, default=4000)
    parser.add_argument("--window-ms", type=int, default=5100)
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    if bool(args.levels) != bool(args.firmware):
        parser.error("--levels and --firmware must be provided together")
    gains = None
    if args.firmware:
        from fit_kit_levels import level_table

        gains = level_table(args.firmware.read_bytes())
    print(json.dumps(compare(args.manifest, args.indices, args.velocities, args.gate_ms,
                             args.window_ms, args.repeats, levels=args.levels, gains=gains),
                     indent=2, allow_nan=False))
