#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Resolve pitched velocity layers from an independent dry velocity sweep."""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from drum_switches import boundaries, strikes
from drum_velocity import VELOCITIES, assign_ranges
from match_preset_audio import ALIGNMENT, ReferenceAudio
from pad_send_bank import write_bank
from program_coverage import build_coverage, sample_records
from sound_rom import inspect
from stock_replay import read


def shifted(audio, cents):
    frames = np.arange(len(audio))
    pos = ALIGNMENT + (frames - ALIGNMENT) * 2 ** (cents / 1200)
    return np.column_stack([np.interp(pos, frames, channel) for channel in audio.T])


def classify_tuning(anchors, sweep, candidates):
    """Require a unique pitch and anchor in both 60 ms windows."""
    references = ReferenceAudio([shifted(anchors[v], cents) for v, cents in candidates])
    rows = []
    for velocity, (digest, audio) in sorted(sweep.items()):
        offset, early, late, gain = references.compare(audio, fractional=True)
        matches = []
        for j, (anchor, cents) in enumerate(candidates):
            error = float(gain[j]) - 20 * math.log10(velocity / anchor)
            if (abs(offset[j]) < ALIGNMENT and early[j] >= .995 and late[j] >= .995
                    and abs(error) <= .5):
                matches.append(dict(anchor=anchor, tuning_cents=cents, early=float(early[j]),
                                    late=float(late[j]), gain_error_db=error))
        if len(matches) != 1:
            raise ValueError(f"expected one tuning match at velocity {velocity}, found {len(matches)}")
        rows.append(dict(velocity=velocity, sha256=digest, **matches[0]))
    return rows


def read_sweep(index, reference, folders):
    reference_takes = read(reference / "extracted" / "manifest.json")["samples"]
    reference_ids = {t["sha256"] for t in reference_takes}
    anchors, sweep = {}, {}
    # Validate controls, gates and distinct hashes across all sessions together.
    for _, velocity, digest, audio in strikes([reference, *folders], [index]):
        group = anchors if digest in reference_ids else sweep
        if velocity in group:
            raise ValueError("duplicate sweep velocity")
        group[velocity] = digest, audio
    if not set(VELOCITIES).issubset(anchors):
        raise ValueError("incomplete tuning references")
    return anchors, sweep


def assign_tuning(plan, index, rows):
    matches = {r["velocity"]: (r["anchor"], r["tuning_cents"]) for r in rows}
    if len(matches) != len(rows) or any(matches.get(v) != (v, 0) for v in VELOCITIES):
        raise ValueError("expected distinct velocities and unchanged anchor assignments")
    ranges = boundaries(matches)
    names = dict(zip(VELOCITIES, (r["sample"] for r in plan["multisamples"][index]["layers"]), strict=True))
    mapped = assign_ranges(plan, {index: [(v, names[a]) for v, (a, _) in ranges]})
    for layer, (_, (_, cents)) in zip(mapped["multisamples"][index]["layers"], ranges, strict=True):
        if cents:
            layer["tuning_cents"] = cents
    return mapped


def build(baseline, reference, folders, output, index):
    original = read(baseline / "rom-plan.json")
    if type(index) is not int or not 0 <= index < len(original["multisamples"]):
        raise ValueError("invalid drum index")
    anchors, sweep = read_sweep(index, reference, folders)
    candidates = [(48, -10), (48, 0), (80, -10), (80, 0), (112, 0)]
    rows = classify_tuning({v: anchors[v][1] for v in VELOCITIES}, sweep, candidates)
    plan = assign_tuning(original, index, rows)
    raw = (baseline / "pads.rom").read_bytes()
    before = inspect(raw)
    coverage = read(baseline / "coverage.json")
    image, after, updated = build_coverage(plan, baseline, range(100), VELOCITIES, True)
    if (coverage["rom_sha256"] != before["sha256"] or updated["targets"] != coverage["targets"]
            or sample_records(raw, before) != sample_records(image, after)):
        raise ValueError("changed source bank, anchor assignments or packed samples")
    write_bank(plan, baseline, output, image, updated)
    return dict(baseline=before["sha256"], rom_sha256=after["sha256"], index=index,
                sources={"anchors": [anchors[v][0] for v in VELOCITIES]},
                switches=[dict(index=index, rows=rows)], layers=plan["multisamples"][index]["layers"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "reference", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--index", type=int, required=True)
    print(json.dumps(build(**vars(parser.parse_args())), indent=2, allow_nan=False))
