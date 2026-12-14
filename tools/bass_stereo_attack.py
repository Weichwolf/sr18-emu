#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Recover the stereo attack of B600N060 from a separate bypass recording."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from capture_audio import FRAME_WIDTH, FULL_SCALE, RATE, file_hash, stereo_pcm
from match_preset_audio import attack_samples
from resample_pcm import resample
from stock_replay import read, session
from stock_routes import bypass_frames


def splice(pcm, source):
    """Fit a shared delay and gain on both channels after the attack."""
    if (pcm.dtype != np.int16 or pcm.ndim != 2 or pcm.shape[1] != 2 or len(pcm) < 1000
            or source.ndim != 2 or source.shape[1] != 2 or len(source) < 1099
            or not np.isfinite(source).all()):
        raise ValueError("expected complete stereo input")
    target = pcm[500:1000].flatten() / 32768.

    def fits():
        for offset in range(100):
            region = source[500+offset:1000+offset].flatten()
            power = region @ region
            if power > 0:
                gain = (target @ region) / power
                if gain > 0:
                    yield np.linalg.norm(target - gain * region), offset, gain

    _, offset, gain = min(fits(), default=(np.inf, None, None))
    if offset is None:
        raise ValueError("no positive stereo fit")
    reference = source[500+offset:1000+offset].astype(float)
    a = reference - reference.mean(axis=0)
    b = pcm[500:1000] - pcm[500:1000].mean(axis=0)
    if np.any((a*b).sum(axis=0) <= 0.995 * np.linalg.norm(a, axis=0) * np.linalg.norm(b, axis=0)):
        raise ValueError("no coherent stereo overlap")
    blend = np.interp(np.arange(800), [0, 8, 32, 500, 799], [0, 0, 1, 1, 0])[:, None]
    mixed = np.rint((pcm[:800] / 32768. * (1-blend) + source[offset:offset+800] * gain * blend) * 32768)
    if not np.isfinite(mixed).all() or mixed.min() < -32768 or mixed.max() > 32767:
        raise ValueError("stereo attack would clip")
    result = pcm.copy()
    result[:800] = mixed
    return result, offset, float(gain)


def bypass_attack(manifest, program):
    take, = [s for s in read(manifest)["samples"] if s["program"] == program and s["layer"] == "bass"
             and s["note"] == 60 and s["velocity"] == 80]
    session(manifest, [take], profile="preset-bypass")
    if take["midi_frame"] not in bypass_frames((manifest.parents[1] / "events.txt").read_bytes()):
        raise ValueError("effects enabled")
    with wave.open(str(manifest.parent / take["file"]), "rb") as clip:
        raw = clip.readframes(RATE)
    _, onset = attack_samples(raw[:RATE//2 * FRAME_WIDTH])
    if onset < 110:
        raise ValueError("insufficient pre-roll")
    audio = np.asarray(stereo_pcm(raw), dtype=float).T[onset-110:onset+8820] / FULL_SCALE
    return audio, take["sha256"]


def recover(dry, manifest, output):
    audio, digest = bypass_attack(manifest, 90)
    with wave.open(str(dry), "rb") as clip:
        if clip.getparams()[:4] != (2, 2, 32048, 156142):
            raise ValueError("unexpected dry sample format")
        pcm = np.frombuffer(clip.readframes(clip.getnframes()), "<i2").reshape(-1, 2)
    result, offset, gain = splice(pcm, resample(audio, 32048/RATE))
    with output.open("xb") as stream, wave.open(stream, "wb") as clip:
        clip.setparams((2, 2, 32048, len(result), "NONE", "not compressed"))
        clip.writeframes(result.tobytes())
    return dict(dry=file_hash(dry), source=digest, gain=gain, offset=offset, sha256=file_hash(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dry", "manifest", "output"):
        parser.add_argument(name, type=Path)
    print(json.dumps(recover(**vars(parser.parse_args()))))
