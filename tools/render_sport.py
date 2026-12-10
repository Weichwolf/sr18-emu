#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Render a contiguous SR-18 SPORT0 primary trace as 44.1 kHz stereo PCM."""

import argparse
from array import array
import ctypes as c
from ctypes.util import find_library
from fractions import Fraction
import json
import math
from pathlib import Path
import wave

import numpy as np

from capture_audio import FULL_SCALE, PCM_WIDTH, file_hash
from sample_capture import RATE

CORE_RATE = 400_000_000
WORD_CYCLES = 4608
FRAME_CYCLES = 2 * WORD_CYCLES
RATE_RATIO = Fraction(RATE * FRAME_CYCLES, CORE_RATE)
CHANNELS = 2
INT24_SCALE = 1 << (8 * PCM_WIDTH - 1)
SRC_SINC_BEST_QUALITY = 0
FloatPointer = c.POINTER(c.c_float)


class SrcData(c.Structure):
    _fields_ = [
        ("data_in", FloatPointer), ("data_out", FloatPointer),
        ("input_frames", c.c_long), ("output_frames", c.c_long),
        ("input_frames_used", c.c_long), ("output_frames_gen", c.c_long),
        ("end_of_input", c.c_int), ("src_ratio", c.c_double),
    ]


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
    unpaired = len(primary_words) % CHANNELS
    if unpaired:
        primary_words.pop()
    words = np.asarray(primary_words, dtype=np.uint32).view(np.int32).reshape(-1, CHANNELS)
    return first_cycle, words, unpaired


def resample(frames):
    library = find_library("samplerate")
    if library is None:
        raise ValueError("libsamplerate is required to render SPORT0")
    src = c.CDLL(library)
    src.src_simple.argtypes = [c.POINTER(SrcData), c.c_int, c.c_int]
    src.src_simple.restype = c.c_int
    src.src_strerror.argtypes = [c.c_int]
    src.src_strerror.restype = c.c_char_p
    samples = np.ascontiguousarray(frames, dtype=np.float32)
    capacity = math.ceil(len(samples) * RATE_RATIO)
    output = np.empty((capacity, CHANNELS), dtype=np.float32)
    data = SrcData(
        data_in=samples.ctypes.data_as(FloatPointer), data_out=output.ctypes.data_as(FloatPointer),
        input_frames=len(samples), output_frames=capacity, end_of_input=1,
        src_ratio=float(RATE_RATIO),
    )
    error = src.src_simple(c.byref(data), SRC_SINC_BEST_QUALITY, CHANNELS)
    if error:
        raise ValueError(src.src_strerror(error).decode("ascii"))
    if data.input_frames_used != len(samples) or not data.output_frames_gen:
        raise ValueError("resampler did not consume the complete stereo input")
    return output[:data.output_frames_gen]


def encode_pcm24(samples):
    quantized = np.rint(samples * INT24_SCALE)
    clipped = np.count_nonzero((quantized < -INT24_SCALE) | (quantized >= INT24_SCALE))
    integers = np.clip(quantized, -INT24_SCALE, INT24_SCALE - 1).astype("<i4")
    packed = integers.view(np.uint8).reshape(-1, 4)[:, :PCM_WIDTH].tobytes()
    return packed, int(clipped)


def render(input_path, output_path, *, swap_channels=False, invert=False, gain_db=0.0):
    if not math.isfinite(gain_db):
        raise ValueError("expected a finite gain in dB")
    gain = 10 ** (gain_db / 20)
    with input_path.open(encoding="ascii") as source:
        first_cycle, frames, unpaired = decode_trace(source)
    native = frames.astype(np.float32) / FULL_SCALE
    if swap_channels:
        native = native[:, ::-1]
    if invert:
        native = -native
    samples = resample(native)
    packed, clipped = encode_pcm24(samples.astype(np.float64) * gain)
    with output_path.open("xb") as file:
        with wave.open(file, "wb") as wav:
            wav.setparams((CHANNELS, PCM_WIDTH, RATE, 0, "NONE", "uncompressed"))
            wav.writeframes(packed)
    return {
        "trace_sha256": file_hash(input_path), "wav_sha256": file_hash(output_path),
        "core_rate_hz": CORE_RATE, "first_word_cycle": first_cycle, "native_frame_cycles": FRAME_CYCLES,
        "native_frames": len(frames), "unpaired_final_words": unpaired, "sample_rate_hz": RATE,
        "frames": len(samples), "resample_ratio": str(RATE_RATIO), "gain_db": gain_db,
        "swap_channels": swap_channels, "invert": invert, "clipped_samples": clipped,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Complete SR-18 v1.02 --sport-out file")
    parser.add_argument("output", type=Path, help="New 24-bit stereo WAV path")
    parser.add_argument("--swap-channels", action="store_true")
    parser.add_argument("--invert", action="store_true", help="Invert both channels")
    parser.add_argument("--gain-db", type=float, default=0.0, help="Apply a fixed calibration gain")
    args = parser.parse_args()
    try:
        result = render(args.input, args.output, swap_channels=args.swap_channels,
                        invert=args.invert, gain_db=args.gain_db)
    except (OSError, OverflowError, ValueError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
