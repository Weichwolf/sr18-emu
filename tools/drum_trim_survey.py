#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Rank candidate mono drum lead-ins by the number of affected stock strikes."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import wave

import numpy as np

from capture_audio import file_hash
from drum_switch_bank import attack_start
from drum_trim_bank import selected_names
from sound_rom import inspect
from stock_replay import read


def candidate_cut(pcm, rate):
    """Look for a crossing within one millisecond of the 5 ms capture pre-roll."""
    try:
        frame = attack_start(pcm, rate, crossing=True)
    except ValueError:
        return None
    if not 4 * rate <= frame * 1000 <= 6 * rate or frame + 1 >= len(pcm):
        return None
    if int(pcm[frame]) * int(pcm[frame + 1]) > 0:
        return None
    return frame


def survey(bank):
    raw = (bank / "pads.rom").read_bytes()
    inventory = inspect(raw)
    coverage = read(bank / "coverage.json")
    if coverage["rom_sha256"] != inventory["sha256"]:
        raise ValueError("unrelated coverage")
    plan = read(bank / "rom-plan.json")
    specs = {s["name"]: s for s in plan["samples"]}
    voices = plan["multisamples"]
    uses = defaultdict(set)
    for i, voice in enumerate(voices):
        for layer in voice["layers"]:
            uses[layer["sample"]].add(i)
    counts = Counter(t["sample_indices"][0] for t in coverage["targets"]
                     if t["layer"] != "bass" and len(t["sample_indices"]) == 1)
    result = []
    for index, record in enumerate(inventory["samples"]):
        if index not in counts or record["channel_count"] != 1 or record["loop_index"] is not None:
            continue
        name = record["name"]
        spec = specs[name]
        path = bank / spec["wav"]
        if file_hash(path) != spec["sha256"]:
            raise ValueError("changed drum recording")
        rate = record["sample_rate_hz"]
        with wave.open(str(path), "rb") as stream:
            if ((stream.getnchannels(), stream.getsampwidth(), stream.getframerate()) != (1, 2, rate)
                    or spec.get("frames") != [0, stream.getnframes()]
                    or record["frames_per_channel"] != stream.getnframes()):
                continue
            pcm = np.frombuffer(stream.readframes(stream.getnframes()), "<i2")
        cut = candidate_cut(pcm, rate)
        if cut is None:
            continue
        indices = sorted(uses[name])
        probes = []
        for v in (48, 80, 112):
            try:
                assignments = selected_names(voices, indices, v)
            except ValueError:
                continue
            if set(assignments.values()) == {name}:
                probes.append(v)
        result.append(dict(name=name, indices=indices, velocities=probes, targets=counts[index],
                           rate=rate, frames=cut))
    result.sort(key=lambda r: (-r["targets"], r["name"]))
    return dict(rom_sha256=inventory["sha256"], candidates=len(result),
                targets=sum(r["targets"] for r in result), rows=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path)
    print(json.dumps(survey(parser.parse_args().bank), indent=2, allow_nan=False))
