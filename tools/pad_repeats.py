#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare repeated SR-18 index substitutions on a fixed MIDI-relative grid."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import wave

import numpy as np

from capture_audio import FULL_SCALE, PCM_WIDTH, PRE_ROLL, capture_receipt, stereo_pcm
from match_preset_audio import ALIGNMENT, CLIP_FRAMES, FFT_FRAMES, FLOOR, ReferenceAudio, WINDOW
from pad_index_probe import verified_probe
from pad_source import remove_rumble
from preset_capture import VELOCITIES
from sample_capture import RATE


def fixed_attack(path, take, offset):
    """Include weak attacks even when the threshold detector misses the first crossing."""
    start = PRE_ROLL + offset - ALIGNMENT
    if offset < ALIGNMENT or start + CLIP_FRAMES > RATE // 2:
        raise ValueError("comparison window outside the strike")
    if PRE_ROLL + take["note_off_frame"] - take["midi_frame"] < RATE // 2:
        raise ValueError("comparison window extends past note off")
    with wave.open(str(path.parent / take["file"]), "rb") as source:
        if (source.getnchannels(), source.getsampwidth(), source.getframerate()) != (2, PCM_WIDTH, RATE):
            raise ValueError("unexpected stereo capture format")
        raw = source.readframes(RATE // 2)
    samples = np.asarray(stereo_pcm(raw), dtype=float).T / FULL_SCALE
    if len(samples) != RATE // 2:
        raise ValueError("short attack window")
    # The analog baseline can carry DC through the start of the quietest strikes.
    # Subtract the pre-roll mean before zero padding to avoid a step at frame zero.
    samples -= samples[:PRE_ROLL].mean(axis=0)
    region = slice(start, start + CLIP_FRAMES)
    filtered = remove_rumble(samples, 20)[region]
    power = np.var(filtered[ALIGNMENT:ALIGNMENT + WINDOW], axis=0).mean()
    if power < max(FLOOR**2, 16 * np.var(samples[:PRE_ROLL], axis=0).mean()):
        raise ValueError("insufficient attack above pre-roll noise")
    return samples[region], filtered


def measure(reference, strike):
    shift, early, late, gain = reference.compare(strike, exhaustive=True)
    if not all(math.isfinite(x[0]) for x in (shift, early, gain)):
        raise ValueError("unmeasurable attack")
    return dict(shift_frames=float(shift[0]), attack=float(early[0]), gain_db=float(gain[0]),
                second=float(late[0]) if math.isfinite(late[0]) else None)


def aligned_mean(clips):
    """Align both stereo channels together without rescaling any strike."""
    reference = ReferenceAudio([clips[0]])
    scores = []
    total = np.zeros_like(clips[0], dtype=float)
    for clip in clips:
        score = measure(reference, clip)
        scores.append(score)
        phase = np.exp(-2j * np.pi * np.fft.rfftfreq(FFT_FRAMES) * score["shift_frames"])
        spectrum = np.fft.rfft(clip, FFT_FRAMES, axis=0)
        total += np.fft.irfft(spectrum * phase[:, None], FFT_FRAMES, axis=0)[:CLIP_FRAMES]
    return total / len(clips), scores


def compare_repeats(pairs):
    """Check each population for drift before comparing independent means."""
    if len(pairs) < 6 or len(pairs) % 2:
        raise ValueError("expected an even number of at least six independent pairs")
    half = len(pairs) // 2
    checks = {}
    means = []
    original, edited = zip(*pairs, strict=True)
    unfiltered = [aligned_mean([clip[0] for clip in side])[0] for side in (original, edited)]
    checks["unfiltered"] = measure(ReferenceAudio([unfiltered[0]]), unfiltered[1])
    individual = {"paired": [measure(ReferenceAudio([x[1]]), y[1]) for x, y in pairs]}
    for label, side in (("factory", original), ("edited", edited)):
        clips = [clip[1] for clip in side]
        mean, individual[label] = aligned_mean(clips)
        means.append(mean)
        first, _ = aligned_mean(clips[:half])
        last, _ = aligned_mean(clips[half:])
        checks[label] = measure(ReferenceAudio([first]), last)
    checks["substitution"] = measure(ReferenceAudio([means[0]]), means[1])
    scores = [*checks.values(), *(r for group in individual.values() for r in group)]
    passed = all(r["attack"] >= .995 and abs(r["gain_db"]) <= .05 for r in scores)
    return dict(passed=passed, checks=checks, individual=individual)


def checked_run(path):
    manifest = verified_probe(path)
    folder = path.parents[1]
    if capture_receipt(folder) != (manifest["source_frame_count"], manifest["jack_period_frames"]):
        raise ValueError("capture receipt differs from manifest")
    if json.loads((folder / "preamp.json").read_text()) != manifest["preamp"]:
        raise ValueError("preamp record differs from manifest")
    return manifest


def analyze(paths, offset):
    groups = defaultdict(lambda: defaultdict(list))
    seen = set()
    setup = None
    for path in paths:
        manifest = checked_run(path)
        rows = manifest["samples"]
        gate = rows[0]["note_off_frame"] - rows[0]["midi_frame"]
        current = manifest["preamp"], manifest["jack_period_frames"], gate, rows[0]["window_frames"]
        if setup is None:
            setup = current
        elif setup != current:
            raise ValueError("different capture settings across repeats")
        for original, edited in zip(rows[::2], rows[1::2], strict=True):
            for take in (original, edited):
                if take["sha256"] in seen:
                    raise ValueError("reused strike across repeats")
                seen.add(take["sha256"])
            key = original["program"], original["layer"], original["pad"]
            groups[key][original["velocity"]].append((path, original, edited))
    if not groups:
        raise ValueError("missing substitution runs")
    results = []
    for (program, layer, pad), runs in sorted(groups.items()):
        if set(runs) != set(VELOCITIES) or len({len(group) for group in runs.values()}) != 1:
            raise ValueError("expected balanced runs at velocities 48, 80 and 112")
        indices = {e["requested_multisample_index"] for group in runs.values() for _, _, e in group}
        if len(indices) != 1:
            raise ValueError("expected a single proposed index per pad")
        candidate, = indices
        comparisons = []
        for velocity, group in sorted(runs.items()):
            pairs = [(fixed_attack(path, a, offset), fixed_attack(path, b, offset)) for path, a, b in group]
            hashes = [[a["sha256"], b["sha256"]] for _, a, b in group]
            comparisons.append(dict(velocity=velocity, hashes=hashes, **compare_repeats(pairs)))
        results.append(dict(program=program, layer=layer, pad=pad, candidate=candidate, offset_frames=offset,
                            index=candidate if all(c["passed"] for c in comparisons) else None,
                            comparisons=comparisons))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifests", type=Path, nargs="+", help="Paired runs in acquisition order")
    parser.add_argument("--offset-frames", required=True, type=int, help="Start of first window after MIDI Note On")
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.manifests, args.offset_frames), indent=2, allow_nan=False))
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
