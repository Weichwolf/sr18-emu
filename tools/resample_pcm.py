#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Band-limited conversion of interleaved floating-point PCM."""

import ctypes as c
from ctypes.util import find_library
from functools import cache
import math

import numpy as np

SRC_SINC_BEST_QUALITY = 0
SRC_SINC_FASTEST = 2
FloatPointer = c.POINTER(c.c_float)


class SrcData(c.Structure):
    _fields_ = [
        ("data_in", FloatPointer), ("data_out", FloatPointer),
        ("input_frames", c.c_long), ("output_frames", c.c_long),
        ("input_frames_used", c.c_long), ("output_frames_gen", c.c_long),
        ("end_of_input", c.c_int), ("src_ratio", c.c_double),
    ]


@cache
def samplerate():
    library = find_library("samplerate")
    if library is None:
        raise ValueError("libsamplerate is required for sample-rate conversion")
    src = c.CDLL(library)
    src.src_simple.argtypes = [c.POINTER(SrcData), c.c_int, c.c_int]
    src.src_simple.restype = c.c_int
    src.src_strerror.argtypes = [c.c_int]
    src.src_strerror.restype = c.c_char_p
    return src


def resample(frames, ratio, *, converter=SRC_SINC_BEST_QUALITY):
    samples = np.ascontiguousarray(frames, dtype=np.float32)
    count, channels = samples.shape
    capacity = math.ceil(count * ratio)
    output = np.empty((capacity, channels), dtype=np.float32)
    data = SrcData(
        data_in=samples.ctypes.data_as(FloatPointer), data_out=output.ctypes.data_as(FloatPointer),
        input_frames=count, output_frames=capacity, end_of_input=1, src_ratio=float(ratio),
    )
    src = samplerate()
    error = src.src_simple(c.byref(data), converter, channels)
    if error:
        raise ValueError(src.src_strerror(error).decode("ascii"))
    if data.input_frames_used != count or not data.output_frames_gen:
        raise ValueError("resampler did not consume the complete input and produce PCM")
    return output[:data.output_frames_gen]
