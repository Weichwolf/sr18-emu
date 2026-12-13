#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check a loop converted to mono against the same long hardware notes and stereo renders."""

import argparse
import json
from pathlib import Path
import wave

import numpy as np

from bass_sustain import compare_partials
from capture_audio import file_hash
from pad_note_off import check_bypass
from preset_capture import BASS_NOTES, VELOCITIES
from sound_rom import inspect
from stock_replay import (CORE_RATE, FIRST_WORD, FRAME_WIDTH, GAIN, PRE_ROLL, RATE,
                          aligned, attack_samples, key, read, score, session)


def held_errors(hardware, stereo, mono, gate, *, co_dominant_db=None):
    """Keep physical pitch error separate from the change caused by repacking."""
    if any(len(s) < gate for s in (hardware, stereo, mono)):
        raise ValueError("incomplete held interval")
    delta = np.mean((stereo[:gate] - mono[:gate]) ** 2, axis=0)
    options = dict(minimum_hz=20, co_dominant_db=co_dominant_db)
    return dict(delta_dbfs=(10 * np.log10(np.maximum(delta, 1e-30))).tolist(),
                stereo_pitch=compare_partials(hardware, stereo, gate, **options),
                mono_pitch=compare_partials(hardware, mono, gate, **options),
                change=compare_partials(stereo, mono, gate, **options))


def verify_loop_targets(bank, digest, name, channels, takes):
    rom = bank / "pads.rom"
    image = inspect(rom.read_bytes())
    coverage = read(bank / "coverage.json")
    if digest != image["sha256"] or digest != coverage["rom_sha256"]:
        raise ValueError("unrelated loop bank")
    record, = [s for s in image["samples"] if s["name"] == name]
    if record["channel_count"] != channels or record["loop_index"] is None:
        raise ValueError("unexpected loop format")
    targets = []
    for kit in image["program_tables"]["bass"]["programs"]:
        pad = kit["pads"][0]
        voice = image["multisamples"][pad["multisample_index"]]
        for note in BASS_NOTES:
            for velocity in VELOCITIES:
                indices = [p["sample_index"] for p in voice["layers"] if p["level"] > 0
                           and p["key_low"] <= note <= p["key_high"]
                           and p["velocity_low"] <= velocity <= p["velocity_high"]]
                if record["index"] in indices:
                    if set(indices) != {record["index"]}:
                        raise ValueError("expected an isolated loop")
                    targets.append((kit["midi_program_number"], "bass", None, note, velocity))
    mapped = [key(r) for r in coverage["targets"] if r["layer"] == "bass"
              and record["index"] in r.get("sample_indices", [])]
    if not targets or sorted(targets) != sorted(mapped) or sorted(targets) != sorted(key(t) for t in takes):
        raise ValueError("expected every standard assignment of this bass loop")
    return rom


def replay(action, capture, banks, output, *, co_dominant_db=None):
    path, wire, stop, takes = capture
    results = []
    for field, rom, digest in banks:
        case = dict(rom=str(rom.resolve()), sha256=digest, stop_cycle=stop)
        directory = output / field
        if action == "prepare":
            directory.mkdir(parents=True, exist_ok=False)
            (directory / "events.txt").write_text(wire)
            (directory / "cases.json").write_text(json.dumps(case))
            print(directory, stop)
            continue
        if read(directory / "cases.json") != case or (directory / "events.txt").read_text() != wire:
            raise ValueError("changed loop replay")
        results.append((directory, score(path, takes, directory, stop)))
    if action == "prepare":
        return []
    rows = []
    for i, take in enumerate(takes):
        gate = take["note_off_frame"] - take["midi_frame"]
        start = round((take["cycle"] - FIRST_WORD) * RATE / CORE_RATE) - PRE_ROLL
        with wave.open(str(path.parent / take["file"]), "rb") as clip:
            raw = clip.readframes(clip.getnframes())
        _, onset = attack_samples(raw[:RATE // 2 * FRAME_WIDTH])
        signals = [aligned(raw, 1., onset)]
        for directory, scores in results:
            row = scores[i]
            if row["sha256"] != take["sha256"] or "unresolved" in row:
                raise ValueError("missing loop observation")
            with wave.open(str(directory / "audio.wav"), "rb") as clip:
                clip.setpos(start)
                signals.append(aligned(clip.readframes(take["frames"]), GAIN,
                                       onset + row["raw_delta_ms"] * RATE / 1000))
        pitch = held_errors(*signals, gate, co_dominant_db=co_dominant_db)
        rows.append(dict(stereo=results[0][1][i], mono=results[1][1][i], **pitch))
    return rows


def run(action, report, folder, stereo, mono, output, additional_folders=(), *, co_dominant_db=None):
    info = read(report)
    name = info["mono_loop"]["name"]
    folders = [folder, *additional_folders]
    if len({p.name for p in folders}) != len(folders):
        raise ValueError("capture folders need unique names")
    captures = []
    for p in folders:
        path = p / "extracted" / "manifest.json"
        usable = [row for row in read(path)["samples"] if row["usable"]]
        capture = session(path, usable, profile="preset-bypass")
        lines = (p / "events.txt").read_text().splitlines()
        check_bypass([list(map(int, line.split()[2:])) for line in lines])
        captures.append((path, *capture))
    takes = [take for _, _, _, rows in captures for take in rows]
    if len({t["sha256"] for t in takes}) != len(takes):
        raise ValueError("reused loop recording")
    banks = []
    for bank, channels, field in ((stereo, 2, "baseline"), (mono, 1, "sha256")):
        digest = info[field]
        banks.append((field, verify_loop_targets(bank, digest, name, channels, takes), digest))
    results = []
    for p, capture in zip(folders, captures, strict=True):
        directory = output / p.name if additional_folders else output
        results.extend(replay(action, capture, banks, directory, co_dominant_db=co_dominant_db))
    if action == "score":
        result = dict(record=name, report_sha256=file_hash(report), rows=results)
        if co_dominant_db is not None:
            result["co_dominant_db"] = co_dominant_db
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "score"))
    for field in ("report", "folder", "stereo", "mono", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--additional-folder", dest="additional_folders", type=Path,
                        action="append", default=[], help="Another capture batch for the same loop")
    parser.add_argument("--co-dominant-db", type=float,
                        help="Compare all sustained peaks within this many dB of the strongest")
    result = run(**vars(parser.parse_args()))
    if result is not None:
        print(json.dumps(result, indent=2, allow_nan=False))
