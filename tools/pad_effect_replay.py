#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay all master effect switch combinations and a separate restored stock take."""

import argparse
import json
from pathlib import Path
import wave

from capture_audio import file_hash
from pad_effects import SWITCHES, compare
from stock_replay import FIELDS, key, read, score, screen_gate_settings, session


def passes(row):
    return ("unresolved" not in row and row["note_db"] <= .5
            and row["band_db"] <= 1.5 and row["tail_db"] <= 1)


def switch_pairs(runs):
    """Compare the same strike with only one switch changed, excluding the repeat."""
    modes = {}
    for run in runs:
        if run["restored"]:
            continue
        mode = frozenset(run["disabled"])
        rows = {key(r): r for r in run["rows"]}
        if mode in modes or len(rows) != len(run["rows"]):
            raise ValueError("repeated effect setting or target")
        modes[mode] = rows
    if len(modes) != 2 ** len(SWITCHES) or any(not m <= SWITCHES.keys() for m in modes):
        raise ValueError("incomplete switch matrix")
    results = []
    for switch in SWITCHES:
        for mode, enabled in modes.items():
            if switch in mode:
                continue
            disabled = modes[mode | {switch}]
            if enabled.keys() != disabled.keys():
                raise ValueError("different switch targets")
            for target, first in enabled.items():
                last = disabled[target]
                results.append(dict(zip(FIELDS, target, strict=True), switch=switch,
                                    other_disabled=sorted(mode), enabled_pass=passes(first),
                                    disabled_pass=passes(last), enabled_tail_db=first.get("tail_db"),
                                    disabled_tail_db=last.get("tail_db")))
    return results


def repeat(first, restored):
    """Compare hardware to hardware at unity gain, preserving the full decay window."""
    rows = []
    for a, b in zip(read(first)["samples"], read(restored)["samples"], strict=True):
        if key(a) != key(b) or a["sha256"] == b["sha256"]:
            raise ValueError("expected independent recordings of the same pad")
        if a["note_off_frame"] - a["midi_frame"] != b["note_off_frame"] - b["midi_frame"]:
            raise ValueError("different gate lengths")
        clips = []
        for path, take in ((first, a), (restored, b)):
            with wave.open(str(path.parent / take["file"]), "rb") as audio:
                clips.append(audio.readframes(audio.getnframes()))
        metrics = screen_gate_settings(*clips, a["note_off_frame"] - a["midi_frame"])
        rows.append(dict(zip(FIELDS, key(a), strict=True), first_sha256=a["sha256"],
                         restored_sha256=b["sha256"], **metrics))
    return rows


def render_scores(action, path, rom, digest, output, profile):
    wire, stop, takes = session(path, read(path)["samples"], profile=profile)
    directory = output / path.parents[1].name
    case = dict(rom=str(rom.resolve()), sha256=digest, stop_cycle=stop)
    if action == "prepare":
        directory.mkdir(parents=True, exist_ok=False)
        (directory / "events.txt").write_text(wire)
        (directory / "cases.json").write_text(json.dumps(case))
        print(directory, stop)
        return None
    if read(directory / "cases.json") != case or (directory / "events.txt").read_text() != wire:
        raise ValueError("changed effect replay")
    return score(path, takes, directory, stop)


def run(action, rom, output, folders):
    if len({f.name for f in folders}) != len(folders):
        raise ValueError("ambiguous session names")
    paths = [f / "extracted" / "manifest.json" for f in folders]
    measurements = compare(paths)
    digest = file_hash(rom)
    runs = []
    for path, measurement in zip(paths, measurements, strict=True):
        rows = render_scores(action, path, rom, digest, output, "pad-effects-test")
        if rows is None:
            continue
        runs.append(dict(disabled=measurement["disabled"], restored=measurement["restored"],
                         within_limits=sum(map(passes, rows)), rows=rows))
    if action == "score":
        return dict(rom_sha256=digest, runs=runs, pairs=switch_pairs(runs),
                    hardware_repeat=repeat(paths[0], paths[-1]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "score"))
    parser.add_argument("rom", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("folders", type=Path, nargs=9)
    result = run(**vars(parser.parse_args()))
    if result is not None:
        print(json.dumps(result, indent=2, allow_nan=False))
