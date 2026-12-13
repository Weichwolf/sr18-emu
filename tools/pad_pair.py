# SPDX-License-Identifier: GPL-3.0-only
"""Compare two indexed dry sounds across repeated velocities and complete stereo tails."""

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


def compare(path, indices, velocities, gate_ms, window_ms, repeats):
    if len(indices) != 2 or len(set(indices)) != 2 or repeats < 2 or len(set(velocities)) != len(velocities):
        raise ValueError("expected two distinct IDs, distinct velocities and at least two repeats")
    manifest = verified_capture(path, "dry")
    folder = path.parents[1]
    events, plan = acquisition(indices, "drum", 1, 10, 36, 0, velocities, window_ms, gate_ms,
                               profile="dry", repeats=repeats)
    if events != [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]:
        raise ValueError("unexpected dry pair schedule")
    if (capture_receipt(folder) != (manifest["source_frame_count"], manifest["jack_period_frames"])
            or json.loads((folder / "preamp.json").read_text()) != manifest["preamp"]):
        raise ValueError("changed recording settings")
    clips = {}
    seen = set()
    for take, expected in zip(manifest["samples"], plan["takes"], strict=True):
        if take["sha256"] in seen or any(take[k] != v for k, v in expected.items()):
            raise ValueError("reused or mismatched strike")
        seen.add(take["sha256"])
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
            a, x = clips[left]
            b, y = clips[right]
            score = measure(ReferenceAudio([a]), b)
            results.append(dict(velocity=velocity, left=left[1:], right=right[1:], **score,
                                **tail_metrics(x, y, score["shift_frames"])))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("indices", type=int, nargs=2)
    parser.add_argument("--velocities", type=int, nargs="+", default=[48, 80, 112])
    parser.add_argument("--gate-ms", type=int, default=4000)
    parser.add_argument("--window-ms", type=int, default=5100)
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    print(json.dumps(compare(args.manifest, args.indices, args.velocities, args.gate_ms,
                             args.window_ms, args.repeats), indent=2, allow_nan=False))
