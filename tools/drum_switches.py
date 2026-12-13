#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Find drum velocity boundaries from verified dry sweeps and three anchor strikes."""

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

from bass_velocity import indexed_events
from capture_audio import capture_receipt, file_hash, validate_manifest
from drum_velocity import VELOCITIES, fixed_anchors
from match_preset_audio import ALIGNMENT, ReferenceAudio, comparison_key, load_attack, matching_blocker
from program_coverage import verify_windows
from sample_capture import DRY_EFFECT_PROPERTIES, dry_pad_properties, property_message, sound_message
from stock_replay import read


def strikes(folders, indices):
    seen = set()
    settings = set()
    for folder in folders:
        capture_receipt(folder)
        path = folder / "extracted" / "manifest.json"
        manifest = read(path)
        validate_manifest(path, manifest)
        for key, filename in (("events", "events.txt"), ("plan", "capture-plan.json"),
                              ("capture", "octa-5-6-raw.wav")):
            if manifest[key + "_sha256"] != file_hash(folder / filename):
                raise ValueError("changed dry session")
        if manifest["profile"] != "dry" or read(folder / "preamp.json") != manifest["preamp"]:
            raise ValueError("unexpected capture controls")
        verify_windows(folder, read(folder / "capture-plan.json"), manifest)
        events = indexed_events(folder / "events.txt")
        for t in manifest["samples"]:
            i = t.get("requested_multisample_index")
            if i not in indices or t["layer"] != "drum":
                continue
            if not t["usable"] or matching_blocker(t) or t["sha256"] in seen:
                raise ValueError(f"invalid or reused strike for drum {i}")
            seen.add(t["sha256"])
            controls = [sound_message("drum", t["pad"], i), property_message(dry_pad_properties("drum")),
                        property_message(DRY_EFFECT_PROPERTIES)]
            on = t["midi_frame"], bytes([143 + t["channel"], t["note"], t["velocity"]])
            off = t["note_off_frame"], bytes([127 + t["channel"], t["note"], 0])
            settings.add((comparison_key(manifest, t)[2], t["note_off_frame"] - t["midi_frame"]))
            if events.get(on) != controls or events.get(off) != controls or len(settings) != 1:
                raise ValueError("different dry controls or gates")
            yield i, t["velocity"], t["sha256"], load_attack(path, t)[0]


def boundaries(matches):
    """Only accept transitions directly bracketed by consecutive velocities."""
    if any(type(v) is not int or not 1 <= v <= 127 for v in matches):
        raise ValueError("invalid strike velocity")
    if not matches or min(matches) > 20 or max(matches) != 127:
        raise ValueError("missing low or high velocity coverage")
    ranges = []
    previous = None
    for v, sample in sorted(matches.items()):
        if sample is None:
            raise ValueError(f"unresolved velocity {v}")
        if not ranges:
            ranges.append((1, sample))
        elif sample != ranges[-1][1]:
            if previous != v - 1:
                raise ValueError(f"unmeasured transition between {previous} and {v}")
            ranges.append((v, sample))
        previous = v
    return ranges


def classify(voice, samples, hard_sample=None):
    if not fixed_anchors(voice):
        raise ValueError("expected three fixed drum anchors")
    anchors = [layer["sample"] for layer in voice["layers"]]
    velocities = list(VELOCITIES)
    if hard_sample is not None:
        if hard_sample in anchors or 127 not in samples:
            raise ValueError("expected a distinct hard strike")
        velocities.append(127)
        anchors.append(hard_sample)
    references = ReferenceAudio([samples[v][1] for v in velocities])
    rows = []
    for velocity, (digest, audio) in sorted(samples.items()):
        offset, early, late, gain = references.compare(audio, fractional=True)
        evidence = []
        winners = set()
        for j, (anchor, name) in enumerate(zip(velocities, anchors, strict=True)):
            error = float(gain[j]) - 20 * math.log10(velocity / anchor)
            if abs(offset[j]) < ALIGNMENT and early[j] >= .995 and abs(error) <= .5:
                winners.add(name)
            second = float(late[j]) if math.isfinite(late[j]) else None
            evidence.append(dict(anchor=anchor, sample=name, early=float(early[j]), late=second,
                                 offset=float(offset[j]), gain_error_db=error))
        rows.append(dict(velocity=velocity, sha256=digest, evidence=evidence,
                         sample=next(iter(winners)) if len(winners) == 1 else None))
    return rows


def measure(plan, indices, folders, hard_samples=None):
    hard_samples = hard_samples or {}
    if len(indices) != len(set(indices)) or any(
            type(i) is not int or not 0 <= i < len(plan["multisamples"]) for i in indices):
        raise ValueError("expected unique drum indices")
    samples = defaultdict(dict)
    for i, v, digest, audio in strikes(folders, indices):
        if v in samples[i]:
            raise ValueError("duplicate velocity in drum sweep")
        samples[i][v] = digest, audio
    results = []
    for i in indices:
        if not set(VELOCITIES).issubset(samples[i]):
            raise ValueError(f"missing anchors for drum {i}")
        rows = classify(plan["multisamples"][i], samples[i], hard_samples.get(i))
        try:
            ranges = boundaries({r["velocity"]: r["sample"] for r in rows})
        except ValueError as exc:
            results.append(dict(index=i, unresolved=str(exc), rows=rows))
        else:
            if i in hard_samples and sum(r["sample"] == hard_samples[i] for r in rows) < 2:
                raise ValueError("hard layer has no independent match")
            results.append(dict(index=i, ranges=ranges, rows=rows))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    parser.add_argument("--indices", type=int, nargs="+", required=True)
    args = parser.parse_args()
    print(json.dumps(measure(read(args.plan), args.indices, args.folders), indent=2, allow_nan=False))
