#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fit a mono or stereo one-shot to an indexed dry SR-18 pad capture."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import wave

import numpy as np

from bass_source import Q15, encode, read_held
from capture_audio import PRE_ROLL, RATE, file_hash, validate_manifest
from match_preset_audio import load_attack
from resample_pcm import resample
from sound_rom import PLAYER_RATE


def remove_rumble(audio, cutoff):
    """Apply a zero-phase high-pass response to the held capture on both channels."""
    if not 0 < cutoff < RATE / 2:
        raise ValueError("invalid high-pass frequency")
    # Keep the circular boundary at least a second away from the retained interval.
    size = 1 << (len(audio) + RATE - 1).bit_length()
    frequency = np.fft.rfftfreq(size, d=1 / RATE)
    power = frequency ** 4
    response = power / (power + float(cutoff) ** 4)
    spectrum = np.fft.rfft(audio, n=size, axis=0)
    return np.fft.irfft(spectrum * response[:, None], n=size, axis=0)[:len(audio)]


def compensate_envelope(audio, pcm, rate, gain_db):
    """Estimate local interpolation loss on the player grid with linked stereo gain."""
    if pcm.shape[1] == 1:
        audio = audio.mean(axis=1, keepdims=True)
    target = resample(audio, Fraction(PLAYER_RATE, RATE)).astype(float)
    step = rate * Q15 // PLAYER_RATE
    count = min(len(target), (len(pcm) - 1) * Q15 // step)
    grid = np.arange(count) * step / Q15
    frames = np.arange(len(pcm))
    played = np.column_stack([np.interp(grid, frames, channel) for channel in pcm.T])
    played /= Q15 * 10 ** (gain_db / 20)
    # Interpolate between full 25 ms windows. Leave the noise floor alone.
    width = PLAYER_RATE // 40
    starts = np.arange(0, count - width + 1, width)
    if not len(starts):
        return pcm

    def power(signal):
        blocks = signal[:len(starts) * width].reshape(len(starts), -1)
        return np.mean(blocks ** 2, axis=1)

    original = power(target)
    rendered = power(played)
    ratio = np.ones_like(original)
    np.divide(original, rendered, out=ratio, where=(original >= 1e-8) & (rendered > 0))
    gains = np.clip(np.sqrt(ratio), 1, 10 ** (2 / 20))
    correction = np.interp(frames, grid[starts + width // 2], gains)
    result = np.rint(pcm * correction[:, None])
    if np.max(np.abs(result)) > 32767:
        raise ValueError("envelope correction would clip")
    return result.astype("<i2")


def prepare(manifest_path, digest, rate, frames, gain_db, *, stereo=False, highpass_hz=None, compensate=False):
    """Fit only held audio. The aligned ROM build chooses the final zero crossings."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    validate_manifest(manifest_path, manifest)
    matches = [row for row in manifest["samples"] if row["sha256"] == digest]
    if manifest["profile"] != "dry" or len(matches) != 1:
        raise ValueError("expected one dry recording")
    take = matches[0]
    if (not take["usable"] or take["layer"] not in ("drum", "percussion")
            or take.get("requested_multisample_index") is None):
        raise ValueError("expected a complete indexed pad take")
    if frames < 2:
        raise ValueError("expected at least two PCM frames")
    _, onset = load_attack(manifest_path, take)
    first = onset - RATE // 1000
    held = PRE_ROLL + take["note_off_frame"] - take["midi_frame"] - first
    audio = read_held(manifest_path, take, first, held)
    if highpass_hz is not None:
        audio = remove_rumble(audio, highpass_hz)
    # Both channels must use the same onset and playback grid to retain stereo phase.
    channels = np.split(audio, 2, axis=1) if stereo else [audio]
    pcm = np.column_stack([encode(channel, rate, frames, gain_db) for channel in channels])
    return compensate_envelope(audio, pcm, rate, gain_db) if compensate else pcm


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("digest", help="SHA-256 of the extracted WAV")
    parser.add_argument("output", type=Path)
    parser.add_argument("--rate", type=int, required=True, help="Stored PCM rate in Hz")
    parser.add_argument("--frames", type=int, required=True, help="Stored frames per channel before alignment")
    parser.add_argument("--gain-db", type=float, required=True)
    parser.add_argument("--stereo", action="store_true", help="Fit left and right separately")
    parser.add_argument("--highpass-hz", type=int, help="Optional −6 dB frequency for low-frequency noise removal")
    parser.add_argument("--compensate", action="store_true", help="Correct local interpolation loss by up to 2 dB")
    args = parser.parse_args()
    try:
        pcm = prepare(args.manifest, args.digest, args.rate, args.frames, args.gain_db,
                      stereo=args.stereo, highpass_hz=args.highpass_hz, compensate=args.compensate)
        with args.output.open("xb") as stream, wave.open(stream, "wb") as output:
            output.setparams((pcm.shape[1], 2, args.rate, 0, "NONE", "uncompressed"))
            output.writeframes(pcm.tobytes())
    except (ValueError, KeyError, OSError, EOFError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(dict(name=args.output.stem, wav=str(args.output.resolve()),
                          frames=[0, len(pcm)], sha256=file_hash(args.output)), indent=2))


if __name__ == "__main__":
    main()
