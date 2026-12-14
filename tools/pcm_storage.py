#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fit a shorter PCM record to the existing SR-18 one-shot playback."""

import argparse
from fractions import Fraction
import json
from pathlib import Path
import wave

import numpy as np

from bass_source import fit_source
from bass_step import PHASE, phase_step
from capture_audio import file_hash
from pcm_edges import zero_crossings
from resample_pcm import resample
from sound_rom import inspect


def render(samples, step):
    """Recreate the adjacent-sample interpolation at the native player clock."""
    count = ((len(samples) - 1) * PHASE + step - 1) // step
    frames, fraction = np.divmod(np.arange(count, dtype=np.int64) * step, PHASE)
    first = samples[frames].astype(np.int64)
    difference = samples[frames + 1] - first
    return first + ((difference * fraction[:, None]) >> 16)


def refit(samples, old_rate, rate):
    """Solve against native playback while using band-limited PCM as a prior."""
    samples = np.asarray(samples)
    if (samples.ndim != 2 or samples.shape[1] not in (1, 2) or len(samples) < 2
            or samples.dtype != np.dtype("<i2")):
        raise ValueError("expected at least two mono or stereo PCM16 frames")
    if type(old_rate) is not int or type(rate) is not int or not 2 <= rate < old_rate <= 65535:
        raise ValueError("expected a lower storage rate from 2 to 65535 Hz")

    old_step = phase_step(old_rate, 0)
    step = phase_step(rate, 0)
    target = render(samples, old_step)
    count = (len(target) - 1) * step // PHASE + 2
    if count >= len(samples):
        raise ValueError("lower rate does not shorten this record")

    prior = resample(samples, Fraction(step, old_step))[:count]
    prior = np.pad(prior, ((0, count - len(prior)), (0, 0)))
    fitted = np.rint(np.column_stack([fit_source(channel, seed, rate)
                                      for channel, seed in zip(target.T, prior.T, strict=True)]))
    if np.any((fitted < -32768) | (fitted > 32767)):
        raise ValueError("refitted PCM would clip")
    channels = samples.shape[1]
    frames, planes, _ = zero_crossings(fitted.T.astype("<i2").tobytes(), count, channels, rate, None)
    return np.frombuffer(planes, dtype="<i2").reshape(channels, frames).T.copy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("name", help="Sample directory name")
    parser.add_argument("output", type=Path, help="New PCM16 WAV")
    parser.add_argument("--rate", type=int, required=True, help="Target sample rate in Hz")
    args = parser.parse_args()
    try:
        image = args.rom.read_bytes()
        inventory = inspect(image)
        record = next((sample for sample in inventory["samples"] if sample["name"] == args.name), None)
        if record is None or record["loop_index"] is not None:
            raise ValueError("expected a named one-shot sample")
        count = record["frames_per_channel"]
        samples = np.stack([np.frombuffer(image, dtype="<i2", count=count, offset=offset)
                            for offset in record["channel_offsets"]], axis=1)
        fitted = refit(samples, record["sample_rate_hz"], args.rate)
        with args.output.open("xb") as stream, wave.open(stream, "wb") as wav:
            wav.setparams((fitted.shape[1], 2, args.rate, 0, "NONE", ""))
            wav.writeframes(fitted.tobytes())
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(dict(rom_sha256=inventory["sha256"], name=args.name, frames=len(fitted),
                          sample_rate_hz=args.rate, sha256=file_hash(args.output))))


if __name__ == "__main__":
    main()
