#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Inventory sample, multisample and program records in an SR-18 sound ROM."""

import argparse
import hashlib
import json
from pathlib import Path
from struct import Struct

ROM_BYTES = 0x2000000
DIRECTORY_OFFSET = 0x80000
DIRECTORY_BYTES = 0xB4
SAMPLE_SECTION = 0x84
SAMPLE_DIRECTORY_CAPACITY = 1000
# The v1.02 voice loader at 0x14f7c requires NSamples < 1000.
SAMPLE_PLAYBACK_CAPACITY = SAMPLE_DIRECTORY_CAPACITY - 1
MULTISAMPLE_SECTION = 0x54
PATTERN_SECTION = 0x64
PATTERN_CAPACITY = 200
PROGRAM_SECTIONS = {"drum_percussion": 0x34, "bass": 0x14, "metronome": 0x04}
EFFECT_SECTIONS = {"eq": 0x44, "compressor": 0x24, "reverb": 0x74}
EFFECT_CAPACITY = 50
EFFECT_RECORD_BYTES = {"eq": (62, 121), "compressor": (37, 66), "reverb": (102, 209)}
NO_LOOP = 0xFFFFFFFF
PLAYER_RATE = 43403

U32 = Struct("<I")
U32_MASK = (1 << 32) - 1
ENTRY = Struct("<II8s")
SAMPLE = Struct("<IHBBI")
LAYER = Struct("<8sBBBBBBhBB")
LAYER_COUNT = 16
MULTISAMPLE_BYTES = LAYER_COUNT * LAYER.size + 4
PROGRAM_HEADER_BYTES = 24
PROGRAM_PAD_BYTES = 20
PROGRAM_PAD_CAPACITY = 24
PROGRAM_BYTES = PROGRAM_HEADER_BYTES + PROGRAM_PAD_CAPACITY * PROGRAM_PAD_BYTES
PATTERN_HEADER_BYTES = 48
PATTERN_METER_OFFSET = 0x10
PATTERN_METER = Struct("<HBBI")
PATTERN_LENGTH_OFFSET = 0x18
PATTERN_TRACK_COUNT = 12
PATTERN_TRACK = Struct("<HH")
PATTERN_EVENT = Struct("<H4s")


def read_at(image, offset, size):
    if offset < 0 or offset + size > len(image):
        raise ValueError(f"read outside the ROM at 0x{offset:x} ({size} bytes)")
    return memoryview(image)[offset : offset + size]


def name_key(raw):
    return raw.partition(b"\0")[0]


def describe_name(raw):
    return {"name": name_key(raw).decode("latin-1"), "name_bytes_hex": raw.hex()}


def read_entries(image, directory, section, capacity):
    field = DIRECTORY_OFFSET + section
    count_offset = (field + U32.unpack_from(directory, section)[0]) & U32_MASK
    count = U32.unpack(read_at(image, count_offset, U32.size))[0]
    if count > capacity:
        raise ValueError(f"table at 0x{count_offset:x} has {count} entries, capacity {capacity}")
    first_entry = count_offset + U32.size
    entries = []
    raw_entries = read_at(image, first_entry, count * ENTRY.size)
    for index, (relative_offset, word, name) in enumerate(ENTRY.iter_unpack(raw_entries)):
        entry_offset = first_entry + index * ENTRY.size
        data_offset = (entry_offset + relative_offset) & U32_MASK
        if data_offset % 2:
            raise ValueError(f"unaligned record offset 0x{data_offset:x} at 0x{entry_offset:x}")
        entries.append((entry_offset, data_offset, word, name))
    return count_offset, entries


def read_sample(image, index, entry):
    entry_offset, offset, word, name = entry
    frames, rate, channels, width, loop = SAMPLE.unpack(read_at(image, offset, SAMPLE.size))
    if width != 2 or channels not in (1, 2):
        raise ValueError(f"unsupported sample format at 0x{offset:x}")
    if loop != NO_LOOP and loop > frames:
        raise ValueError(f"loop exceeds frame count at 0x{offset:x}")
    plane_size = frames * width
    payload_offset = offset + SAMPLE.size
    read_at(image, payload_offset, channels * plane_size)
    return {
        "index": index,
        "directory_entry_offset": entry_offset,
        "directory_word_04": word,
        **describe_name(name),
        "offset": offset,
        "frames_per_channel": frames,
        "sample_rate_hz": rate,
        "channel_count": channels,
        "bytes_per_sample": width,
        "loop_index": None if loop == NO_LOOP else loop,
        "channel_offsets": [payload_offset + channel * plane_size for channel in range(channels)],
        "bytes_per_channel": plane_size,
    }


def read_multisample(image, index, entry, samples_by_name):
    entry_offset, offset, word, name = entry
    record = read_at(image, offset, MULTISAMPLE_BYTES)
    layers = []
    for slot in range(LAYER_COUNT):
        raw = record[slot * LAYER.size : (slot + 1) * LAYER.size]
        (
            sample_name, byte_08, level, velocity_low, velocity_high,
            key_low, key_high, tune, root_key, velocity_to_tune,
        ) = LAYER.unpack(raw)
        sample_index = samples_by_name.get(name_key(sample_name))
        if sample_index is not None and (
            level > 100
            or velocity_low > 127
            or velocity_high > 127
            or abs(tune) > 3600
            or velocity_to_tune > 100
        ):
            raise ValueError(f"invalid controls in multisample {index}, slot {slot}")
        layers.append(
            {
                "slot": slot,
                "sample_index": sample_index,
                **describe_name(sample_name),
                "level": level,
                "velocity_low": velocity_low,
                "velocity_high": velocity_high,
                "key_low": key_low,
                "key_high": key_high,
                "tune": tune,
                "root_key": root_key,
                "velocity_to_tune": velocity_to_tune,
                "unidentified_bytes_hex": bytes((byte_08,)).hex(),
            }
        )
    velocity_to_start, velocity_to_filter, instrument_type, trailer = record[-4:]
    if velocity_to_start > 100 or velocity_to_filter > 100:
        raise ValueError(f"invalid velocity controls in multisample {index}")
    return {
        "index": index,
        "directory_entry_offset": entry_offset,
        "directory_word_04": word,
        **describe_name(name),
        "offset": offset,
        "velocity_to_start": velocity_to_start,
        "velocity_to_filter": velocity_to_filter,
        "instrument_type": instrument_type,
        "unidentified_trailer_hex": bytes((trailer,)).hex(),
        "layers": layers,
    }


def read_program(image, group, index, entry, multisamples_by_name):
    entry_offset, offset, word, name = entry
    record = read_at(image, offset, PROGRAM_BYTES)
    mono_poly, perc_synth, midi_program, pad_count = record[0x12:0x16]
    if mono_poly > 1 or perc_synth > 1 or midi_program > 127 or pad_count > PROGRAM_PAD_CAPACITY:
        raise ValueError(f"invalid program header at 0x{offset:x}")
    pads = []
    for index_in_program in range(pad_count):
        pad_offset = PROGRAM_HEADER_BYTES + index_in_program * PROGRAM_PAD_BYTES
        pad = record[pad_offset : pad_offset + PROGRAM_PAD_BYTES]
        sound = bytes(pad[:9]).split(b"\0", 1)[0]
        if group == "drum_percussion":
            layer = "drum" if index_in_program < 12 else "percussion"
            number = index_in_program % 12 + 1
        else:
            layer = group
            number = index_in_program + 1
        pads.append(
            {
                "layer": layer,
                "pad": number,
                "multisample_name": sound.decode("latin-1"),
                "multisample_index": multisamples_by_name.get(sound),
                "level": pad[9],
                "pan": pad[10],
                "attack": pad[11],
                "decay": pad[12],
                "release": pad[13],
                "tune": int.from_bytes(pad[14:15], "little", signed=True),
                "filter_frequency": pad[15],
                "assignment_mode": pad[16],
                "output": pad[17],
                "mix_eq": pad[18],
                "effect_send": pad[19],
                "raw_hex": pad.hex(),
            }
        )
    return {
        "index": index,
        "directory_entry_offset": entry_offset,
        "directory_word_04": word,
        **describe_name(name),
        "offset": offset,
        "drum_bass_level": record[0x00],
        "percussion_level": record[0x01],
        "mono_poly": mono_poly,
        "perc_synth": perc_synth,
        "midi_program_number": midi_program,
        "pad_count": pad_count,
        "reverb_preset": record[0x16],
        "eq_compressor_preset": record[0x17],
        "header_hex": record[:PROGRAM_HEADER_BYTES].hex(),
        "pads": pads,
    }


def read_effect_preset(image, index, entry):
    entry_offset, offset, size, name = entry
    data = read_at(image, offset, size)
    return {
        "preset_index": index + 1,
        "directory_entry_offset": entry_offset,
        **describe_name(name),
        "offset": offset,
        "bytes": size,
        "sysex_hex": data.hex(),
    }


def read_pattern(image, index, entry):
    entry_offset, offset, word, name = entry
    header = read_at(image, offset, PATTERN_HEADER_BYTES)
    tempo, beats, beat_unit, bars = PATTERN_METER.unpack_from(header, PATTERN_METER_OFFSET)
    length = U32.unpack_from(header, PATTERN_LENGTH_OFFSET)[0]
    record = read_at(image, offset, length)
    tracks = []
    cursor = PATTERN_HEADER_BYTES
    for _ in range(PATTERN_TRACK_COUNT):
        header_word, count = PATTERN_TRACK.unpack(read_at(record, cursor, PATTERN_TRACK.size))
        cursor += PATTERN_TRACK.size
        events = read_at(record, cursor, count * PATTERN_EVENT.size)
        cursor += len(events)
        tracks.append({
            "header_word": header_word,
            "events": [{"tick": tick, "payload_hex": payload.hex()}
                       for tick, payload in PATTERN_EVENT.iter_unpack(events)],
        })
    if cursor != length:
        raise ValueError(f"pattern length mismatch at 0x{offset:x}")
    return {
        "index": index,
        "directory_entry_offset": entry_offset,
        "directory_word_04": word,
        **describe_name(name),
        "offset": offset,
        "length": length,
        "tempo_tenths_bpm": tempo,
        "beats_per_bar": beats,
        "beat_unit": beat_unit,
        "bars": bars,
        "header_hex": header.hex(),
        "tracks": tracks,
    }


def inspect(image):
    if len(image) != ROM_BYTES:
        raise ValueError(f"expected a flat {ROM_BYTES}-byte sound ROM, got {len(image)} bytes")
    directory = read_at(image, DIRECTORY_OFFSET, DIRECTORY_BYTES)
    sample_table, entries = read_entries(image, directory, SAMPLE_SECTION, capacity=SAMPLE_DIRECTORY_CAPACITY)
    samples = []
    samples_by_name = {}
    previous_name = None
    for index, entry in enumerate(entries):
        name = name_key(entry[3])
        if previous_name is not None and name <= previous_name:
            raise ValueError(f"sample names out of order at index {index}")
        samples.append(read_sample(image, index, entry))
        samples_by_name[name] = index
        previous_name = name
    multisample_table, entries = read_entries(image, directory, MULTISAMPLE_SECTION, capacity=1500)
    multisamples = [
        read_multisample(image, index, entry, samples_by_name)
        for index, entry in enumerate(entries)
    ]
    multisamples_by_name = {name_key(entry[3]): index for index, entry in enumerate(entries)}
    programs = {}
    for group, section in PROGRAM_SECTIONS.items():
        table, entries = read_entries(image, directory, section, capacity=200)
        programs[group] = {
            "table_offset": table,
            "programs": [
                read_program(image, group, index, entry, multisamples_by_name)
                for index, entry in enumerate(entries)
            ],
        }
    effects = {}
    for group, section in EFFECT_SECTIONS.items():
        table, entries = read_entries(image, directory, section, EFFECT_CAPACITY)
        effects[group] = {
            "table_offset": table,
            "presets": [read_effect_preset(image, index, entry)
                        for index, entry in enumerate(entries)],
        }
    pattern_table, entries = read_entries(image, directory, PATTERN_SECTION, PATTERN_CAPACITY)
    return {
        "bytes": len(image),
        "sha256": hashlib.sha256(image).hexdigest(),
        "player_reference_rate_hz": PLAYER_RATE,
        "directory_offset": DIRECTORY_OFFSET,
        "directory_hex": directory.hex(),
        "sample_table_offset": sample_table,
        "samples": samples,
        "multisample_table_offset": multisample_table,
        "multisamples": multisamples,
        "first_bass_multisample_index": sum(entry["instrument_type"] == 0 for entry in multisamples),
        "program_tables": programs,
        "effect_tables": effects,
        "pattern_table_offset": pattern_table,
        "patterns": [read_pattern(image, index, entry) for index, entry in enumerate(entries)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Flat 32 MiB sound ROM in firmware address order")
    args = parser.parse_args()
    try:
        with args.image.open("rb") as stream:
            inventory = inspect(stream.read(ROM_BYTES + 1))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(inventory, indent=2))


if __name__ == "__main__":
    main()
