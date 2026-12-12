#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Screen discrete bass transpositions against indexed dry hardware attacks."""

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import wave

import numpy as np

from bass_velocity import indexed_takes, window_errors
from capture_audio import FULL_SCALE, PRE_ROLL, stereo_pcm
from match_preset_audio import ALIGNMENT, CLIP_FRAMES, ReferenceAudio, load_attack
from resample_pcm import resample
from sound_rom import LAYER_COUNT


def held_attack(path, take):
    audio, onset = load_attack(path, take)
    gate_end = PRE_ROLL + take["note_off_frame"] - take["midi_frame"]
    if onset - ALIGNMENT + CLIP_FRAMES > gate_end:
        raise ValueError("Note Off inside bass attack")
    return audio, onset, gate_end


def transposed_attack(path, take, note):
    _, onset, gate_end = held_attack(path, take)
    ratio = 2 ** ((take["note"] - note) / 12)
    if not 1 / 256 <= ratio <= 256:
        raise ValueError("unsupported resampling ratio")
    start = round(onset * ratio) - ALIGNMENT
    stop = math.ceil((start + CLIP_FRAMES) / ratio)
    if start < 0 or stop > gate_end:
        raise ValueError("insufficient held audio for transposition")
    with wave.open(str(path.parent / take["file"]), "rb") as wav:
        # Keep a guard for the sinc filter without feeding it the release.
        frames = wav.readframes(min(stop + 512, gate_end))
        samples = np.asarray(stereo_pcm(frames), dtype=float).T / FULL_SCALE
    audio = resample(samples, ratio)[start:start + CLIP_FRAMES]
    if len(audio) != CLIP_FRAMES:
        raise ValueError("short transposed attack")
    return audio


def screen(paths, index, source, note, velocity):
    recordings = list(indexed_takes(paths, index, (source, note), [velocity]))
    anchors = [(t["sha256"], transposed_attack(p, t, note)) for p, t in recordings if t["note"] == source]
    targets = [(t["sha256"], held_attack(p, t)[0]) for p, t in recordings if t["note"] == note]
    if not anchors or not targets:
        raise ValueError("missing indexed bass key")
    references = ReferenceAudio([audio for _, audio in anchors])
    evidence = []
    for digest, audio in targets:
        offsets, early, late, _ = references.compare(audio, fractional=True)
        errors = window_errors(references, audio, offsets, 0)
        for i, (reference, _) in enumerate(anchors):
            if not (abs(offsets[i]) < ALIGNMENT and early[i] >= 0.995
                    and late[i] >= 0.995 and errors[i] <= 0.5):
                raise ValueError(f"transposition mismatch at {index}/{note}/{velocity}")
            evidence.append(dict(index=index, source=source, note=note, velocity=velocity,
                                 reference_sha256=reference, take_sha256=digest,
                                 attack_correlation=float(early[i]), second_correlation=float(late[i]),
                                 channel_error_db=float(errors[i]), offset_frames=float(offsets[i])))
    return evidence


def candidate(plan, requests, directory):
    """Copy exact anchor layers from the original plan only, without widening any ranges."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("expected a nonempty list of bass key requests")
    result = deepcopy(plan)
    evidence = []
    for request in requests:
        if not isinstance(request, dict) or set(request) != {"index", "source", "note", "velocity", "manifests"}:
            raise ValueError("invalid bass key request")
        index, source, note, velocity, paths = (
            request[key] for key in ("index", "source", "note", "velocity", "manifests"))
        if (type(index) is not int or not 0 <= index < len(plan["multisamples"])
                or any(type(n) is not int or not 0 <= n <= 127 for n in (source, note))
                or source == note or type(velocity) is not int or not 1 <= velocity <= 127
                or not isinstance(paths, list) or not paths or not all(isinstance(p, str) and p for p in paths)):
            raise ValueError("invalid bass key request")
        voice = plan["multisamples"][index]
        layers = result["multisamples"][index]["layers"]

        def matches(layer, key):
            return (layer["keys"][0] <= key <= layer["keys"][1]
                    and layer["velocity"][0] <= velocity <= layer["velocity"][1])

        anchors = [layer for layer in voice["layers"] if matches(layer, source)]
        if (voice["kind"] != "bass" or len(anchors) != 1 or anchors[0]["root"] != source
                or not 1 <= anchors[0].get("level", 99) <= 99):
            raise ValueError("expected one playable bass root")
        if len(layers) >= LAYER_COUNT or any(matches(layer, note) for layer in layers):
            raise ValueError("full voice or already assigned key")
        evidence.extend(screen([directory / p for p in paths], index, source, note, velocity))
        layers.append(dict(deepcopy(anchors[0]), keys=[note, note], velocity=[velocity, velocity]))
    return result, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("requests", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.plan.parent.resolve() != args.output.parent.resolve():
            raise ValueError("write the candidate beside the input plan")
        result, evidence = candidate(json.loads(args.plan.read_text()), json.loads(args.requests.read_text()),
                                     args.requests.parent)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
        print(json.dumps(evidence, indent=2, allow_nan=False))
    except (OSError, KeyError, IndexError, ValueError, TypeError, EOFError, wave.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
