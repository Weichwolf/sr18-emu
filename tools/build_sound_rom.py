#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack selections from local PCM WAVs into the SR-18's native sound ROM."""

import argparse
from hashlib import file_digest
import json
import math
from pathlib import Path
from struct import Struct, error as StructError
import wave

from sound_rom import (
    DIRECTORY_BYTES, DIRECTORY_OFFSET, ENTRY, LAYER, LAYER_COUNT,
    MULTISAMPLE_BYTES, MULTISAMPLE_SECTION, NO_LOOP, PROGRAM_BYTES,
    PROGRAM_SECTIONS, ROM_BYTES, SAMPLE, SAMPLE_SECTION, U32, inspect,
)

PCM16 = Struct("<h")


def name_bytes(text):
    if not isinstance(text, str) or not 1 <= len(text) <= 8 or "\0" in text:
        raise ValueError(f"expected a record name of 1–8 non-NUL bytes, got {text!r}")
    return text.encode("latin-1")


def scale_pcm(raw, width, channels, frames, gain_db, source):
    try:
        scale = 10.0 ** (gain_db / 20) / (1 << (8 * (width - PCM16.size)))
    except OverflowError as error:
        raise ValueError(f"invalid source gain for {source}") from error
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError(f"invalid source gain for {source}")
    # Scale in the input precision before rounding to signed PCM16.
    stride = width * channels
    planes = bytearray(frames * channels * PCM16.size)
    for channel in range(channels):
        start = channel * frames * PCM16.size
        for frame, offset in enumerate(range(channel * width, len(raw), stride)):
            value = int.from_bytes(raw[offset:offset + width], "little", signed=True) * scale
            if not -32768.5 <= value < 32767.5:
                raise ValueError(f"source gain clips {source} at selected frame {frame}, channel {channel + 1}")
            PCM16.pack_into(planes, start + frame * PCM16.size, round(value))
    return planes


def wave_record(spec, directory):
    source = directory / spec["wav"]
    with source.open("rb") as file:
        if file_digest(file, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError(f"source WAV hash changed for {source}")
        file.seek(0)
        with wave.open(file, "rb") as audio:
            rate, width, channels = audio.getframerate(), audio.getsampwidth(), audio.getnchannels()
            if not 1 <= rate <= 65535 or width not in (2, 3) or channels not in (1, 2):
                raise ValueError(f"expected mono or stereo 16/24-bit PCM at a ROM source rate in {source}")
            first, end = spec["frames"]
            if not 0 <= first < end <= audio.getnframes():
                raise ValueError(f"empty or out-of-range WAV selection in {source}")
            if (end - first) * channels * 2 + SAMPLE.size > ROM_BYTES:
                raise ValueError(f"selected PCM in {source} exceeds the sound ROM capacity")
            audio.setpos(first)
            raw = audio.readframes(end - first)

    loop = spec.get("loop_frame")
    if loop is not None and not first <= loop < end:
        raise ValueError(f"loop must be within the WAV selection in {source}")
    stride = width * channels
    frames = end - first
    if len(raw) != frames * stride:
        raise ValueError(f"truncated PCM in {source}")
    gain_db = spec.get("source_gain_db", 0)
    if type(gain_db) not in (int, float):
        raise ValueError(f"invalid source gain for {source}")
    if gain_db:
        planes = scale_pcm(raw, width, channels, frames, gain_db, source)
    else:
        planes = bytearray(frames * channels * 2)
        for channel in range(channels):
            source_low = (channel + 1) * width - 2
            start = channel * frames * 2
            stop = start + frames * 2
            planes[start:stop:2] = raw[source_low::stride]
            planes[start + 1:stop:2] = raw[source_low + 1::stride]
    return SAMPLE.pack(frames, rate, channels, 2, NO_LOOP if loop is None else loop - first) + planes


def multisample_record(spec, sample_names):
    data = bytearray(MULTISAMPLE_BYTES)
    layers = spec["layers"]
    if len(layers) > LAYER_COUNT:
        raise ValueError(f"{spec['name']} exceeds {LAYER_COUNT} multisample layers")
    for index, layer in enumerate(layers):
        sample = name_bytes(layer["sample"])
        if sample not in sample_names:
            raise ValueError(f"{spec['name']} references missing sample {layer['sample']}")
        low_velocity, high_velocity = layer["velocity"]
        low_key, high_key = layer["keys"]
        level, root, tuning = layer.get("level", 99), layer["root"], layer.get("tuning_cents", 0)
        velocity_to_tune = layer.get("velocity_to_tune", 0)
        if (not 0 <= low_velocity <= high_velocity <= 127 or not 0 <= low_key <= high_key <= 127
                or not 0 <= level <= 99 or not 0 <= root <= 127 or abs(tuning) > 3600
                or not 0 <= velocity_to_tune <= 100):
            raise ValueError(f"invalid controls in {spec['name']} layer {index}")
        LAYER.pack_into(data, index * LAYER.size, sample, 0, level,
                        low_velocity, high_velocity, low_key, high_key, tuning, root, velocity_to_tune)
    start, filter_depth = spec.get("velocity_to_start", 0), spec.get("velocity_to_filter", 0)
    if not 0 <= start <= 100 or not 0 <= filter_depth <= 100:
        raise ValueError(f"invalid velocity controls in {spec['name']}")
    data[-4], data[-3] = start, filter_depth
    data[-2] = spec["kind"] == "bass"
    return data


def program_record(spec, directory):
    data = (directory / spec["record"]).read_bytes()
    if len(data) != PROGRAM_BYTES:
        raise ValueError(f"program {spec['name']} needs {PROGRAM_BYTES} bytes")
    return data


def table_specs(specs, capacity, *, unique=False):
    named = [(name_bytes(spec["name"]), spec) for spec in specs]
    if len(named) > capacity:
        raise ValueError(f"sound ROM table exceeds its {capacity}-entry capacity")
    if unique and len({name for name, _ in named}) != len(named):
        raise ValueError("duplicate sample or multisample name")
    return named


def build(plan, directory):
    samples = sorted(table_specs(plan["samples"], 1000, unique=True), key=lambda item: item[0])
    sample_names = {name for name, _ in samples}
    multisamples = table_specs(plan["multisamples"], 1500, unique=True)
    kinds = [spec["kind"] for _, spec in multisamples]
    if kinds != ["drum"] * kinds.count("drum") + ["bass"] * kinds.count("bass"):
        raise ValueError("list the drum multisample indices in order before the bass indices")
    programs = plan["programs"]
    if programs.keys() - PROGRAM_SECTIONS.keys():
        raise ValueError("unknown program table")
    tables = [
        (SAMPLE_SECTION, samples, lambda spec: wave_record(spec, directory), 0),
        (MULTISAMPLE_SECTION, multisamples, lambda spec: multisample_record(spec, sample_names), 0),
    ]
    for group, section in PROGRAM_SECTIONS.items():
        tables.append((section, table_specs(programs.get(group, []), 200),
                       lambda spec: program_record(spec, directory), PROGRAM_BYTES))

    image = bytearray(ROM_BYTES)
    table_at = DIRECTORY_OFFSET + DIRECTORY_BYTES
    data_at = table_at + sum(U32.size + len(entries) * ENTRY.size for _, entries, _, _ in tables)
    for section, entries, encode, word in tables:
        field = DIRECTORY_OFFSET + section
        U32.pack_into(image, field, table_at - field)
        U32.pack_into(image, table_at, len(entries))
        table_at += U32.size
        for name, spec in entries:
            data = encode(spec)
            end = data_at + len(data)
            if end > ROM_BYTES:
                raise ValueError(f"sound ROM exceeds {ROM_BYTES} bytes at {spec['name']} (needs {end})")
            ENTRY.pack_into(image, table_at, data_at - table_at, word, name)
            image[data_at:end] = data
            data_at = end
            table_at += ENTRY.size

    inventory = inspect(image)
    for group in inventory["program_tables"].values():
        for program in group["programs"]:
            if any(pad["multisample_index"] is None for pad in program["pads"]):
                raise ValueError(f"program {program['name']} contains an unresolved pad assignment")
    return image, data_at


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="JSON plan with source paths relative to the plan")
    parser.add_argument("output", type=Path, help="New 32 MiB ROM image")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        image, used = build(plan, args.plan.parent)
        with args.output.open("xb") as file:
            file.write(image)
    except (OSError, ValueError, TypeError, KeyError, EOFError, wave.Error, StructError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Wrote {args.output} with {len(plan['samples'])} samples and {len(plan['multisamples'])} multisamples. "
          f"{len(image) - used} bytes free after the last record.")


if __name__ == "__main__":
    main()
