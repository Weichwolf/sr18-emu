#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Render a contiguous SR-18 SPORT0 primary trace as 44.1 kHz stereo PCM."""

import argparse
from array import array
from fractions import Fraction
import json
import math
import re
from pathlib import Path
import wave

import numpy as np

from capture_audio import FULL_SCALE, PCM_WIDTH, file_hash
from resample_pcm import SRC_SINC_BEST_QUALITY, SRC_SINC_FASTEST, resample, resample_live
from sample_capture import RATE

CORE_RATE = 400_000_000
WORD_CYCLES = 4608
FRAME_CYCLES = 2 * WORD_CYCLES
RATE_RATIO = Fraction(RATE * FRAME_CYCLES, CORE_RATE)
CHANNELS = 2
INT24_SCALE = 1 << (8 * PCM_WIDTH - 1)
RESAMPLERS = {"best": SRC_SINC_BEST_QUALITY, "fastest": SRC_SINC_FASTEST}


def decode_trace(lines):
    first_cycle = None
    previous = 0
    primary_words = array("I")
    for number, line in enumerate(lines, 1):
        fields = line.split()
        if len(fields) not in (3, 4) or fields[0] != "TX0":
            raise ValueError(f"invalid SPORT0 trace row {number}")
        try:
            cycle, primary, *secondary = map(int, fields[1:])
        except ValueError as error:
            raise ValueError(f"invalid SPORT0 integer at row {number}") from error
        if cycle < 0 or any(not 0 <= word < 2 * FULL_SCALE for word in (primary, *secondary)):
            raise ValueError(f"out-of-range SPORT0 value at row {number}")
        if first_cycle is None:
            first_cycle = cycle
        elif cycle - previous != WORD_CYCLES:
            raise ValueError(f"SPORT0 cadence changed at row {number} ({cycle - previous} cycles)")
        previous = cycle
        primary_words.append(primary)
    if len(primary_words) < CHANNELS:
        raise ValueError("expected at least one complete stereo frame")
    return stereo_frames(first_cycle, primary_words)


# Canonical two-slot exports fit signed int64, including cycle differences.
# Bound the matching buffer and keep the scalar decoder for all other forms.
TRACE_BLOCK = re.compile(r"(?:TX0 [0-9]{1,18} [0-9]{1,10} [0-9]{1,10}\n)+")


def read_trace(source, *, block_size=512 * 1024):
    """Decode regular exports in blocks, preserving scalar errors and mixed slots."""
    words = array("I")
    first = None
    while block := source.read(block_size):
        if not block.endswith("\n"):
            block += source.readline()
        if not TRACE_BLOCK.fullmatch(block):
            break
        rows = np.fromstring(block.replace("TX0 ", ""), dtype=np.int64, sep=" ").reshape(-1, 3)
        if first is None:
            first = int(rows[0, 0])
        if (int(rows[0, 0]) != first + len(words) * WORD_CYCLES
                or np.any(np.diff(rows[:, 0]) != WORD_CYCLES)
                or np.any(rows[:, 1:] >= 2 * FULL_SCALE)):
            break
        words.frombytes(rows[:, 1].astype(np.uint32).tobytes())
    else:
        if len(words) >= CHANNELS:
            return stereo_frames(first, words)
    del words
    source.seek(0)
    return decode_trace(source)


def stereo_frames(first_cycle, primary_words):
    unpaired = len(primary_words) % CHANNELS
    if unpaired:
        primary_words.pop()
    words = np.asarray(primary_words, dtype=np.uint32).view(np.int32).reshape(-1, CHANNELS)
    return first_cycle, words, unpaired


def encode_pcm24(samples):
    quantized = np.rint(samples * INT24_SCALE)
    clipped = np.count_nonzero((quantized < -INT24_SCALE) | (quantized >= INT24_SCALE))
    integers = np.clip(quantized, -INT24_SCALE, INT24_SCALE - 1).astype("<i4")
    packed = integers.view(np.uint8).reshape(-1, 4)[:, :PCM_WIDTH].tobytes()
    return packed, int(clipped)


def render(input_path, output_path, *, swap_channels=False, invert=False, gain_db=0.0,
           resampler="best"):
    if not math.isfinite(gain_db):
        raise ValueError("expected a finite gain in dB")
    gain = 10 ** (gain_db / 20)
    with input_path.open(encoding="ascii") as source:
        first_cycle, frames, unpaired = read_trace(source)
    native = frames.astype(np.float32) / FULL_SCALE
    if swap_channels:
        native = native[:, ::-1]
    if invert:
        native = -native
    if resampler == "live":
        samples = resample_live(native)
    else:
        samples = resample(native, RATE_RATIO, converter=RESAMPLERS[resampler])
    packed, clipped = encode_pcm24(samples.astype(np.float64) * gain)
    with output_path.open("xb") as file:
        with wave.open(file, "wb") as wav:
            wav.setparams((CHANNELS, PCM_WIDTH, RATE, 0, "NONE", "uncompressed"))
            wav.writeframes(packed)
    return {
        "trace_sha256": file_hash(input_path), "wav_sha256": file_hash(output_path),
        "core_rate_hz": CORE_RATE, "first_word_cycle": first_cycle, "native_frame_cycles": FRAME_CYCLES,
        "native_frames": len(frames), "unpaired_final_words": unpaired, "sample_rate_hz": RATE,
        "frames": len(samples), "resample_ratio": str(RATE_RATIO), "resampler": resampler,
        "gain_db": gain_db,
        "swap_channels": swap_channels, "invert": invert, "clipped_samples": clipped,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Complete SR-18 v1.02 --sport-out file")
    parser.add_argument("output", type=Path, help="New 24-bit stereo WAV path")
    parser.add_argument("--swap-channels", action="store_true")
    parser.add_argument("--invert", action="store_true", help="Invert both channels")
    parser.add_argument("--gain-db", type=float, default=0.0, help="Apply a fixed calibration gain")
    parser.add_argument("--resampler", choices=[*RESAMPLERS, "live"], default="best",
                        help="Use live for the same converter as JACK live mode")
    args = parser.parse_args()
    try:
        result = render(args.input, args.output, swap_channels=args.swap_channels,
                        invert=args.invert, gain_db=args.gain_db, resampler=args.resampler)
    except (OSError, OverflowError, ValueError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
