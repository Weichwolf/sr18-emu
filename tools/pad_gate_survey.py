#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Prioritize factory pads for short/held measurements using unedited bypass captures."""

import argparse
from collections import Counter
import json
from pathlib import Path
import wave

import numpy as np

from preset_capture import VELOCITIES
from preset_coverage import targets
from release_audio import AUDIBLE_POWER
from sound_rom import inspect
from stock_replay import PRE_ROLL, RATE, aligned, key, read
from stock_routes import bypass_pairs


def late_levels(signal, gate):
    """Two consecutive 50 ms blocks, starting 50 ms after the transmitted Note Off."""
    width = RATE // 20
    if signal.ndim != 2 or signal.shape[1] != 2 or gate < 0 or len(signal) < gate + 3 * width:
        raise ValueError("insufficient post-gate data")
    blocks = signal[gate + width:gate + 3 * width].reshape(2, width, 2)
    power = np.mean(blocks ** 2, axis=1)
    if not np.isfinite(power).all():
        raise ValueError("invalid post-gate levels")
    active = bool((power >= AUDIBLE_POWER).all(axis=0).any())
    return active, (10 * np.log10(np.maximum(power, 1e-30))).tolist()


def survey(rom, stock, captures):
    decoded = inspect(rom.read_bytes())
    kits = decoded["program_tables"]["drum_percussion"]["programs"]
    remaining = {k for k in targets(range(100), VELOCITIES) if k[1] != "bass" and k[-1] == 80}
    rows = []
    counts = Counter()
    for _, source, path, take in bypass_pairs(read(stock), captures):
        if take["layer"] == "bass":
            continue
        program, layer, number, note, velocity = key(take)
        kit = kits[program]
        pad = kit["pads"][number - 1 + 12 * (layer == "percussion")]
        if (key(take) not in remaining or kit["midi_program_number"] != program
                or (pad["layer"], pad["pad"]) != (layer, number)):
            raise ValueError("unexpected kit or pad")
        remaining.remove(key(take))
        gate = take["note_off_frame"] - take["midi_frame"]
        with wave.open(str(path.parent / take["file"]), "rb") as clip:
            raw = clip.readframes(clip.getnframes())
        active, levels = late_levels(aligned(raw, 1., PRE_ROLL), gate)
        index = pad["multisample_index"]
        candidate = active and pad["decay"] == 0
        if candidate:
            counts[index] += 1
        rows.append(dict(program=program, layer=layer, pad=number, note=note, velocity=velocity,
                         multisample_index=index, decay=pad["decay"], gate_frames=gate,
                         stock_sha256=source["sha256"], bypass_sha256=take["sha256"],
                         levels_dbfs=levels, active=active, candidate=candidate))
    if remaining:
        raise ValueError("incomplete factory pad survey")
    return dict(rom_sha256=decoded["sha256"], priorities=counts.most_common(), rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("rom", "stock", "captures"):
        parser.add_argument(field, type=Path)
    print(json.dumps(survey(**vars(parser.parse_args())), allow_nan=False, indent=2))
