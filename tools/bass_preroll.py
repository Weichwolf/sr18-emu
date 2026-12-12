#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Propose shared zero-crossing cuts for bass recordings with a 44-frame guard."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import wave

import numpy as np

from build_sound_rom import wave_record
from capture_audio import RATE
from sound_rom import SAMPLE

QUIET_PEAK = 16  # PCM16 counts, about -66 dBFS


def guard_frames(rate):
    return (RATE // 1000) * rate // RATE


def search_frames(rate, *, onset_bin=False):
    # A crossing at the guard limit needs the following frame, even at low rates.
    if onset_bin:
        return (2 * (RATE // 1000) * rate // RATE) + 1
    return guard_frames(rate) + max(2, round(rate / 8000))


def guard_cut(samples, rate, *, onset_bin=False):
    """Optionally follow a quiet prefix into the first detected millisecond."""
    guard = guard_frames(rate)
    margin = max(1, round(rate / 8000))
    length = search_frames(rate, onset_bin=onset_bin)
    if len(samples) < length:
        return 0
    peak = np.abs(samples[:length if onset_bin else guard + margin].astype(np.int32)).max(axis=1)
    loud = np.flatnonzero(peak > QUIET_PEAK)
    limit = int(loud[0]) - margin if len(loud) else guard
    if onset_bin and len(loud):
        # Both sides of the crossing must be quiet. Retain the second one.
        limit = int(loud[0]) - 2
    for pos in range(limit, 0, -1):
        if np.all(np.sign(samples[pos]) * np.sign(samples[pos + 1]) <= 0):
            return pos
    return 0


def checked_cut(spec, directory, *, onset_bin=False):
    """Check the final packed channels, including gain, downmix and loop alignment."""
    first, end = spec["frames"]
    loop = spec.get("loop_frame")
    if first != 0 or loop is None or not 0 < loop < end:
        raise ValueError("expected an untrimmed looped recording with a lead-in")
    before = wave_record(spec, directory, align_pcm=True)
    with wave.open(str(directory / spec["wav"]), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("expected a fitted PCM16 recording")
        rate = wav.getframerate()
        raw = wav.readframes(min(loop, search_frames(rate, onset_bin=onset_bin)))
        samples = np.frombuffer(raw, dtype="<i2").reshape(-1, wav.getnchannels())
    cut = guard_cut(samples, rate, onset_bin=onset_bin)
    if not cut:
        return 0
    after = wave_record(dict(spec, frames=[cut, end]), directory, align_pcm=True)
    frames, hz, channels, width, seam = SAMPLE.unpack_from(before)
    if SAMPLE.unpack_from(after) != (frames - cut, hz, channels, width, seam - cut) or seam <= cut:
        raise ValueError("cut would move the loop relative to the recorded waveform")
    original = np.frombuffer(before, dtype="<i2", offset=SAMPLE.size).reshape(channels, frames)
    trimmed = np.frombuffer(after, dtype="<i2", offset=SAMPLE.size).reshape(channels, frames - cut)
    if np.any(np.abs(original[:, :cut + 1].astype(np.int32)) > QUIET_PEAK):
        raise ValueError("packed pre-roll exceeds the quiet limit")
    if (np.any(trimmed[:, [0, seam - cut, -1]])
            or not np.array_equal(trimmed[:, 1:], original[:, cut + 1:])):
        raise ValueError("cut would change retained PCM or leave a nonzero endpoint")
    return cut


def candidate(plan, directory, names, *, onset_bin=False):
    if not names or len(names) != len(set(names)):
        raise ValueError("expected distinct sample names")
    selected = set(names)
    bass = set()
    for voice in plan["multisamples"]:
        for layer in voice["layers"]:
            if layer["sample"] in selected:
                if voice["kind"] != "bass":
                    raise ValueError("sample also used outside the bass bank")
                bass.add(layer["sample"])
    if selected != bass:
        raise ValueError("expected named bass samples")
    result = deepcopy(plan)
    evidence = []
    for spec in result["samples"]:
        name = spec["name"]
        if name not in selected:
            continue
        cut = checked_cut(spec, directory, onset_bin=onset_bin)
        spec["frames"][0] = cut
        evidence.append(dict(name=name, sha256=spec["sha256"], removed_frames=cut))
    if sorted(r["name"] for r in evidence) != sorted(names):
        raise ValueError("missing or duplicate sample record")
    return result, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sample", action="append", required=True,
                        help="Bass recording fitted with the 44-frame guard (repeatable)")
    parser.add_argument("--onset-bin", action="store_true",
                        help="Search for quiet crossings through the first detected millisecond")
    args = parser.parse_args()
    try:
        if args.output.parent.resolve() != args.plan.parent.resolve():
            raise ValueError("write the candidate beside the input plan")
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        result, evidence = candidate(plan, args.plan.parent, args.sample, onset_bin=args.onset_bin)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
        print(json.dumps(evidence, indent=2))
    except (OSError, KeyError, IndexError, ValueError, TypeError, EOFError, wave.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
