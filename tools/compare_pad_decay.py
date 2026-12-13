#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare a factory pad with temporary decay edits on the same hardware."""

import argparse
from collections import defaultdict
import json
from pathlib import Path
import wave

import numpy as np

from capture_audio import RATE, file_hash, validate_manifest
from match_preset_audio import ALIGNMENT, CLIP_FRAMES, PHASES, WINDOW, ReferenceAudio, load_attack
from pad_decay_capture import VELOCITIES

WIDTH = RATE // 20
FRAMES = 10 * WIDTH + 2 * ALIGNMENT


def compare(factory, edited, *, short=False):
    reference_audio = ReferenceAudio([factory[:CLIP_FRAMES]])
    shift, attack, _, gain = reference_audio.compare(edited[:CLIP_FRAMES], fractional=True)
    width = RATE // 100 if short else WIDTH

    def levels(signal, start):
        blocks = signal[start:start + width * 10].reshape(10, width, 2)
        return np.std(blocks, axis=1, dtype=np.float64)

    if short:
        # Rounding the alignment to a frame biases the first 10 ms of a fast attack.
        start = np.rint((shift + ALIGNMENT) * PHASES).astype(int)
        aligned = np.concatenate([reference_audio.fractional_window(start, offset)[0]
                                  for offset in (0, WINDOW)])
        reference = levels(aligned, 0)
    else:
        reference = levels(factory, ALIGNMENT + round(float(shift[0])))
    test = levels(edited, ALIGNMENT)
    active = reference >= 10 ** (-65 / 20)
    count = int(active.sum())
    error = None
    if count >= 4 and np.all(test[active] > 0):
        delta = 20 * np.log10(test[active] / reference[active])
        error = float(np.sqrt(np.mean(delta ** 2)))
    return dict(attack=float(attack[0]), bins=count, rms_error_db=error,
                attack_gain_db=float(gain[0]) if np.isfinite(gain[0]) else None)


def select(scores, velocities=VELOCITIES):
    winners = set()
    for velocity in velocities:
        rows = [row for row in scores if row["velocity"] == velocity]
        if len(rows) < 2 or any(row["rms_error_db"] is None for row in rows):
            return None
        best, second = sorted(rows, key=lambda row: row["rms_error_db"])[:2]
        if (best["attack"] < .995 or best["rms_error_db"] >= .03
                or 4 * best["rms_error_db"] >= second["rms_error_db"]):
            return None
        winners.add(best["decay"])
    return next(iter(winners)) if len(winners) == 1 else None


def analyze(path, *, short=False):
    manifest = json.loads(path.read_bytes())
    validate_manifest(path, manifest)
    if manifest["profile"] != "preset-decay-test" or manifest["effect_properties"] != {"1": 0, "20": 0, "26": 0}:
        raise ValueError("expected effects-bypassed decay tests")
    groups = defaultdict(lambda: defaultdict(dict))
    seen = set()
    for take in manifest["samples"]:
        key = tuple(take[field] for field in ("program", "layer", "pad", "note"))
        velocity, code = take["velocity"], take["test_decay"]
        if code is not None and (type(code) is not int or not 0 <= code <= 99):
            raise ValueError("invalid decay")
        if (not take["usable"] or take["sha256"] in seen or velocity not in VELOCITIES
                or take["note_off_frame"] - take["midi_frame"] < FRAMES or code in groups[key][velocity]):
            raise ValueError(f"invalid or repeated decay take for {key}")
        seen.add(take["sha256"])
        groups[key][velocity][code], _ = load_attack(path, take, clip_frames=FRAMES)

    pads = []
    for (program, layer, pad, note), clips in sorted(groups.items()):
        codes = set(clips[VELOCITIES[0]])
        if None not in codes or len(codes) < 3 or codes != set(clips[VELOCITIES[1]]):
            raise ValueError("both velocities need a factory strike and the same two or more edits")
        scores = [dict(velocity=v, decay=c, **compare(clips[v][None], clips[v][c], short=short))
                  for v in VELOCITIES for c in sorted(codes - {None})]
        pads.append(dict(program=program, layer=layer, pad=pad, note=note, scores=scores, decay=select(scores)))
    result = dict(manifest_sha256=file_hash(path), pads=pads)
    if short:
        result["window_ms"] = 10
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--short", action="store_true",
                        help="Use ten 10 ms windows with fractional alignment for rapidly fading strikes")
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(args.manifest, short=args.short), indent=2, allow_nan=False))
    except (ValueError, KeyError, OSError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
