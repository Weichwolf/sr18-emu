#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Test the low EQ band and replay decoded EQ and compressor settings on factory pads."""

import argparse
import json
from pathlib import Path

from capture_audio import file_hash
from effect_directory import decode_record, directory
from pad_effect_replay import render_scores, repeat
from pad_effects import plan, verified_run
from sample_capture import RATE, property_message, write_plan
from sound_rom import inspect
from stock_replay import read, session

MODES = ("lowflat", "onlylow", "eq", "comp", "explicit")


def edits(mode, program, inventory, groups):
    if mode not in MODES:
        raise ValueError("unknown effect control")
    props = {1: 0}
    if mode == "lowflat":
        return {**props, 28: 0}
    if mode == "onlylow":
        return {**props, 30: 0, 33: 0, 36: 0}
    kit, = [k for k in inventory["program_tables"]["drum_percussion"]["programs"]
            if k["midi_program_number"] == program]
    # Selector zero bypasses the shared EQ and compressor program table.
    selector = kit["eq_compressor_preset"]
    if selector == 0:
        raise ValueError("missing factory EQ and compressor selector")
    for group, label in (("eq", "eq"), ("compressor", "comp")):
        if mode not in (label, "explicit"):
            continue
        record = inventory["effect_tables"][group]["presets"][selector - 1]
        values = decode_record(bytes.fromhex(record["sysex_hex"]), groups[group])
        props.update({entry["id"]: values[entry["name"]] for entry in groups[group]})
    return props


def schedule(mode, pads, velocity, gate_ms, window_ms, inventory, groups):
    events, meta = plan(pads, ["reverb"], velocity, gate_ms, window_ms)
    result = []
    takes = iter(meta["takes"])
    for event in events:
        if event[2:] != tuple(property_message({1: 0})):
            result.append(event)
            continue
        take = next(takes)
        props = edits(mode, take["program"], inventory, groups)
        take["edits"] = props
        # Keep the eleven EQ properties together within the capture packet limit.
        if len(props) > 11:
            packet = property_message({k: v for k, v in props.items() if k >= 26})
            result.append((event[0] - RATE // 10, len(packet), *packet))
            props = {k: v for k, v in props.items() if k < 26}
        packet = property_message(props)
        result.append((event[0], len(packet), *packet))
    if next(takes, None) is not None:
        raise ValueError("missing effect controls")
    meta.update(profile="effect-parameter-test")
    return result, meta


def run(action, rom, firmware, reference, folders, output):
    ref = reference / "extracted" / "manifest.json"
    disabled, control = verified_run(ref)
    if disabled != ("reverb",):
        raise ValueError("expected a reverb-off hardware reference")
    session(ref, control["samples"], profile="pad-effects-test")
    if len({folder.name for folder in folders}) != len(folders):
        raise ValueError("ambiguous session names")
    first = control["samples"][0]
    pads = [(t["program"], t["layer"], t["pad"]) for t in control["samples"]]
    gate = round((first["note_off_frame"] - first["midi_frame"]) * 1000 / RATE)
    window = round(first["window_frames"] * 1000 / RATE)
    groups = directory(firmware.read_bytes())
    inventory = inspect(rom.read_bytes())
    seen = {t["sha256"] for t in control["samples"]}
    reports = {}
    for mode, folder in zip(MODES, folders, strict=True):
        events, meta = schedule(mode, pads, first["velocity"], gate, window, inventory, groups)
        if action == "plan":
            write_plan(folder, events, meta, 10, 0, meta["program_change_channels"])
            continue
        path = folder / "extracted" / "manifest.json"
        samples = read(path)
        recorded = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
        if (recorded != events or read(folder / "capture-plan.json") != json.loads(json.dumps(meta))
                or any(samples[k] != control[k] for k in ("jack_period_frames", "preamp"))):
            raise ValueError("changed hardware control schedule or settings")
        for strike in samples["samples"]:
            if strike["sha256"] in seen:
                raise ValueError("reused effect recording")
            seen.add(strike["sha256"])
        rows = render_scores(action, path, rom, inventory["sha256"], output, "effect-parameter-test")
        if rows is not None:
            reports[mode] = dict(rows=rows, hardware_vs_reference=repeat(ref, path))
    if action == "score":
        return dict(rom_sha256=inventory["sha256"], firmware_sha256=file_hash(firmware), modes=reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "prepare", "score"))
    for field in ("rom", "firmware", "reference", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("folders", type=Path, nargs=len(MODES), help="In order " + ", ".join(MODES))
    result = run(**vars(parser.parse_args()))
    if result is not None:
        print(json.dumps(result, indent=2, allow_nan=False))
