#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Pack selections from local PCM WAVs into the SR-18's native sound ROM."""

import argparse
from collections import defaultdict, deque
from fractions import Fraction
from functools import partial
from hashlib import file_digest
import json
import math
from pathlib import Path
from struct import Struct, error as StructError
import wave

from sound_rom import (
    DIRECTORY_BYTES, DIRECTORY_OFFSET, EFFECT_CAPACITY, EFFECT_RECORD_BYTES, EFFECT_SECTIONS,
    ENTRY, LAYER, LAYER_COUNT,
    MULTISAMPLE_BYTES, MULTISAMPLE_SECTION, NO_LOOP, PROGRAM_BYTES,
    PATTERN_CAPACITY, PATTERN_EVENT, PATTERN_HEADER_BYTES, PATTERN_LENGTH_OFFSET,
    PATTERN_METER, PATTERN_METER_OFFSET,
    PATTERN_SECTION, PATTERN_TRACK, PATTERN_TRACK_COUNT,
    PROGRAM_HEADER_BYTES, PROGRAM_PAD_BYTES, PROGRAM_PAD_CAPACITY,
    PROGRAM_SECTIONS, ROM_BYTES, SAMPLE, SAMPLE_PLAYBACK_CAPACITY,
    SAMPLE_SECTION, U32, U32_MASK, inspect,
)

PCM16 = Struct("<h")
# Byte offset and inclusive bounds for decoded controls in the v1.02 program reader.
PROGRAM_HEADER_FIELDS = {
    "drum_bass_level": (0, 0, 99),
    "percussion_level": (1, 0, 99),
    "mono_poly": (18, 0, 1),
    "perc_synth": (19, 0, 1),
    "midi_program_number": (20, 0, 127),
    "pad_count": (21, 0, PROGRAM_PAD_CAPACITY),
    "reverb_preset": (22, 0, EFFECT_CAPACITY),
    "eq_compressor_preset": (23, 0, EFFECT_CAPACITY),
}
PROGRAM_PAD_FIELDS = {
    "level": (9, 0, 99),
    "pan": (10, 0, 100),
    "attack": (11, 0, 99),
    "decay": (12, 0, 99),
    "release": (13, 0, 99),
    "tune": (14, -128, 127),
    "filter_frequency": (15, 0, 99),
    "assignment_mode": (16, 0, 9),
    "output": (17, 0, 1),
    "mix_eq": (18, 0, 1),
    "effect_send": (19, 0, 100),
}


def name_bytes(text):
    if not isinstance(text, str) or not 1 <= len(text) <= 8 or "\0" in text:
        raise ValueError(f"expected a record name of 1–8 non-NUL bytes, got {text!r}")
    return text.encode("latin-1")


def source_gain(gain_db, source):
    if type(gain_db) not in (int, float):
        raise ValueError(f"invalid source gain for {source}")
    try:
        gain = 10.0 ** (gain_db / 20)
    except OverflowError as error:
        raise ValueError(f"invalid source gain for {source}") from error
    if not math.isfinite(gain) or gain <= 0:
        raise ValueError(f"invalid source gain for {source}")
    return gain


def scale_pcm(raw, width, channels, frames, gain, source):
    # Scale in the input precision before rounding to signed PCM16.
    scale = gain / (1 << (8 * (width - PCM16.size)))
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


def convert_pcm(raw, width, channels, output_channels, ratio, gain, source):
    import numpy as np

    if width == 2:
        floats = np.frombuffer(raw, dtype="<i2").astype(np.float64)
    else:
        # Extend PCM24 to signed PCM32, then express it in PCM16 units.
        expanded = np.zeros((len(raw) // width, 4), dtype=np.uint8)
        expanded[:, 1:] = np.frombuffer(raw, dtype=np.uint8).reshape(-1, width)
        floats = expanded.view("<i4").ravel().astype(np.float64) / 65536
    samples = floats.reshape(-1, channels)
    if output_channels != channels:
        samples = samples.mean(axis=1, keepdims=True)
    if ratio != 1:
        from resample_pcm import resample

        samples = resample(samples, ratio)
    with np.errstate(over="ignore"):
        quantized = np.rint(samples.astype(np.float64) * gain)
    overloaded = (quantized < -32768) | (quantized > 32767)
    if overloaded.any():
        frame, channel = divmod(int(np.argmax(overloaded)), output_channels)
        raise ValueError(f"source gain or conversion clips {source} at selected frame {frame}, channel {channel + 1}")
    return len(quantized), quantized.T.astype("<i2").tobytes()


def taper_tail(planes, frames, channels, length):
    """Apply the same raised cosine to the end of every PCM16 plane."""
    if type(length) is not int or not 2 <= length <= frames:
        raise ValueError("tail_fade_frames must select at least two output frames within the sample")
    data = bytearray(planes)
    for index in range(length):
        weight = (1 + math.cos(math.pi * index / (length - 1))) / 2
        for channel in range(channels):
            offset = ((channel + 1) * frames - length + index) * PCM16.size
            value, = PCM16.unpack_from(data, offset)
            PCM16.pack_into(data, offset, round(value * weight))
    return data


def wave_record(spec, directory, *, align_pcm=False):
    source = directory / spec["wav"]
    with source.open("rb") as file:
        if file_digest(file, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError(f"source WAV hash changed for {source}")
        file.seek(0)
        with wave.open(file, "rb") as audio:
            rate, width, channels = audio.getframerate(), audio.getsampwidth(), audio.getnchannels()
            if not 1 <= rate <= 65535 or width not in (2, 3) or channels not in (1, 2):
                raise ValueError(f"expected mono or stereo 16/24-bit PCM at a ROM source rate in {source}")
            output_rate = spec.get("sample_rate_hz", rate)
            output_channels = spec.get("channels", channels)
            if type(output_rate) is not int or not 1 <= output_rate <= 65535:
                raise ValueError(f"invalid ROM sample rate for {source}")
            playback_rate = spec.get("playback_rate_hz", output_rate)
            if type(playback_rate) is not int or not 1 <= playback_rate <= 65535:
                raise ValueError(f"invalid ROM playback rate for {source}")
            if type(output_channels) is not int or not 1 <= output_channels <= channels:
                raise ValueError(f"invalid ROM channel count for {source}")
            first, end = spec["frames"]
            if not 0 <= first < end <= audio.getnframes():
                raise ValueError(f"empty or out-of-range WAV selection in {source}")
            ratio = Fraction(output_rate, rate)
            if math.ceil((end - first) * ratio) * output_channels * 2 + SAMPLE.size > ROM_BYTES:
                raise ValueError(f"selected PCM in {source} exceeds the sound ROM capacity")
            audio.setpos(first)
            raw = audio.readframes(end - first)

    loop = spec.get("loop_frame")
    if loop is not None and not first <= loop < end:
        raise ValueError(f"loop must be within the WAV selection in {source}")
    if loop is not None and ratio != 1:
        raise ValueError(f"use a loop prepared at the target rate for {source}")
    stride = width * channels
    frames = end - first
    if len(raw) != frames * stride:
        raise ValueError(f"truncated PCM in {source}")
    gain = source_gain(spec.get("source_gain_db", 0), source)
    if ratio != 1 or output_channels != channels:
        frames, planes = convert_pcm(raw, width, channels, output_channels, ratio, gain, source)
    elif gain != 1:
        planes = scale_pcm(raw, width, channels, frames, gain, source)
    else:
        planes = bytearray(frames * channels * 2)
        for channel in range(channels):
            source_low = (channel + 1) * width - 2
            start = channel * frames * 2
            stop = start + frames * 2
            planes[start:stop:2] = raw[source_low::stride]
            planes[start + 1:stop:2] = raw[source_low + 1::stride]
    loop_index = None if loop is None else loop - first
    match_entry = spec.get("match_loop_entry", False)
    if type(match_entry) is not bool:
        raise ValueError("match_loop_entry must be boolean")
    if "tail_fade_frames" in spec:
        if loop_index is not None:
            raise ValueError("tail_fade_frames requires a one-shot sample")
        planes = taper_tail(planes, frames, output_channels, spec["tail_fade_frames"])
    if align_pcm or match_entry:
        from pcm_edges import zero_crossings

        frames, planes, loop_index = zero_crossings(
            planes, frames, output_channels, output_rate, loop_index, match_entry=match_entry)
    loop_word = NO_LOOP if loop_index is None else loop_index
    # Playback calibration changes the header only, after all PCM and loop edits.
    return SAMPLE.pack(frames, playback_rate, output_channels, 2, loop_word) + planes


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
    if not 0 <= start <= 100 or not 0 <= filter_depth <= 99:
        raise ValueError(f"invalid velocity controls in {spec['name']}")
    data[-4], data[-3] = start, filter_depth
    data[-2] = spec["kind"] == "bass"
    return bytes(data)


def apply_program_fields(destination, changes, fields, context):
    if not isinstance(changes, dict):
        raise ValueError(f"expected an object with controls in {context}")
    for name, value in changes.items():
        if name not in fields:
            raise ValueError(f"unknown field {name} in {context}")
        offset, low, high = fields[name]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"expected {name} in {context} to be an integer from {low} through {high}")
        destination[offset] = value & 0xff


def program_record(spec, directory, *, require_active_pad=False):
    data = bytearray((directory / spec["record"]).read_bytes())
    context = f"program {spec['name']}"
    if len(data) != PROGRAM_BYTES:
        raise ValueError(f"{context} needs {PROGRAM_BYTES} bytes")
    apply_program_fields(data, spec.get("header", {}), PROGRAM_HEADER_FIELDS, context)
    active_pads = min(data[PROGRAM_HEADER_FIELDS["pad_count"][0]], PROGRAM_PAD_CAPACITY)
    if require_active_pad and active_pads == 0:
        raise ValueError(f"bass {context} needs an active pad. Set the pad level to zero for silence.")
    edits = spec.get("pads", [])
    if not isinstance(edits, list):
        raise ValueError(f"expected a list of pad edits in {context}")
    seen = set()
    for change in edits:
        if not isinstance(change, dict) or "slot" not in change:
            raise ValueError(f"expected a pad edit with a slot in {context}")
        fields = change.copy()
        slot = fields.pop("slot")
        if type(slot) is not int or not 1 <= slot <= active_pads:
            raise ValueError(f"expected an active pad slot in {context}, got {slot!r}")
        if slot in seen:
            raise ValueError(f"duplicate pad slot {slot} in {context}")
        seen.add(slot)
        offset = PROGRAM_HEADER_BYTES + (slot - 1) * PROGRAM_PAD_BYTES
        pad = memoryview(data)[offset:offset + PROGRAM_PAD_BYTES]
        if "multisample_name" in fields:
            pad[:9] = name_bytes(fields.pop("multisample_name")).ljust(9, b"\0")
        apply_program_fields(pad, fields, PROGRAM_PAD_FIELDS, f"{context} pad slot {slot}")
    return data


def with_benchmark_pattern(plan):
    """Add the external-clock diagnostic to a separate benchmark image."""
    if plan.get("patterns"):
        raise ValueError("benchmark pattern would replace existing patterns")
    header = bytearray(PATTERN_HEADER_BYTES)
    PATTERN_METER.pack_into(header, PATTERN_METER_OFFSET, 1200, 4, 4, 1)
    header[28:45] = b"TESTDRUM\0TESTBASS"
    tracks = [{"header_word": 0, "events": []} for _ in range(PATTERN_TRACK_COUNT)]
    tracks[0]["events"] = [
        {"tick": 0, "payload_hex": "00500c00"},
        {"tick": 96, "payload_hex": "00500c00"},
        {"tick": 192, "payload_hex": "01500c00"},
    ]
    pattern = {"name": "TIMING", "header_hex": header.hex(), "tracks": tracks}
    return {**plan, "patterns": [pattern]}


def pattern_record(spec):
    data = bytearray.fromhex(spec["header_hex"])
    if len(data) != PATTERN_HEADER_BYTES:
        raise ValueError(f"pattern {spec['name']} needs a {PATTERN_HEADER_BYTES}-byte header")
    tracks = spec["tracks"]
    if len(tracks) != PATTERN_TRACK_COUNT:
        raise ValueError(f"pattern {spec['name']} needs {PATTERN_TRACK_COUNT} tracks")
    for track in tracks:
        events = track["events"]
        data.extend(PATTERN_TRACK.pack(track["header_word"], len(events)))
        previous = 0
        for event in events:
            tick = event["tick"]
            payload = bytes.fromhex(event["payload_hex"])
            if len(payload) != 4:
                raise ValueError(f"expected four event payload bytes in pattern {spec['name']}")
            if tick < previous:
                raise ValueError(f"out-of-order events in pattern {spec['name']}")
            data.extend(PATTERN_EVENT.pack(tick, payload))
            previous = tick
    U32.pack_into(data, PATTERN_LENGTH_OFFSET, len(data))
    return data


def table_specs(specs, capacity, *, unique=False):
    named = [(name_bytes(spec["name"]), spec) for spec in specs]
    if len(named) > capacity:
        raise ValueError(f"sound ROM table exceeds its {capacity}-entry capacity")
    if unique and len({name for name, _ in named}) != len(named):
        raise ValueError("duplicate sample or multisample name")
    return named


def effect_record(spec, directory, group):
    data = (directory / spec["record"]).read_bytes()
    alesis, legacy = EFFECT_RECORD_BYTES[group]
    if (len(data) == alesis and data.startswith(b"\xf0\x00\x00\x0e\x2d\x07") and
            data[-1] == 0xF7 and all(value < 0x80 for value in data[1:-1])):
        return data
    if len(data) == legacy and data.startswith(b"\xf0\x47\x6e") and data[-1] == 0xF7:
        return data
    raise ValueError(f"invalid {group} SysEx record {spec['name']}")


def aligned_size(data):
    return (len(data) + 1) & ~1


def place_samples_before_directory(samples, overflow, *, maximize=False):
    if overflow <= 0:
        return {}
    needed = (overflow + 1) // 2
    capacity = DIRECTORY_OFFSET // 2
    candidates = sorted(((name, len(data) // 2) for name, data in samples
                         if len(data) <= DIRECTORY_OFFSET), key=lambda entry: -entry[1])
    if needed > capacity:
        raise ValueError(f"sound ROM cannot pack its records in {ROM_BYTES} bytes")

    # Bit N marks a placement of N halfwords. Keep the prefix states so the
    # selected total can be traced back to whole sample records.
    mask = (1 << (capacity + 1)) - 1
    reachable = [1]
    for _, length in candidates:
        previous = reachable[-1]
        reachable.append(previous | ((previous << length) & mask))
        if maximize:
            if reachable[-1].bit_length() == capacity + 1:
                remaining = capacity
                break
        elif fits := reachable[-1] >> needed:
            remaining = needed + (fits & -fits).bit_length() - 1
            break
    else:
        remaining = reachable[-1].bit_length() - 1
        if remaining < needed:
            raise ValueError(f"sound ROM cannot pack its records in {ROM_BYTES} bytes")

    offsets = {}
    for index in reversed(range(len(reachable) - 1)):
        name, length = candidates[index]
        previous = reachable[index]
        if (previous >> remaining) & 1 == 0:
            remaining -= length
            offsets[name] = 2 * remaining
    return offsets


def pack_multisamples(entries, *, overlap):
    """Return offsets by directory name and the packed read-only bodies."""
    regular = multisample_layout(entries, overlap=overlap, dense=False)
    if not overlap:
        return regular
    # Separating a few short records can cost more than it saves.
    short = multisample_layout(entries, overlap=True, dense=True)
    interleaved = multisample_layout(entries, overlap=True, dense=True, interleave=True)
    return min((regular, short, interleaved), key=lambda layout: len(layout[1]))


def pack_sparse_multisamples(entries):
    """Place live layers, empty-name terminators and trailers without conflicts."""
    trailer = LAYER_COUNT * LAYER.size
    groups = defaultdict(deque)
    for data in dict.fromkeys(data for _, data in entries):
        live = sum(bool(data[pos]) for pos in range(0, trailer, LAYER.size)) * LAYER.size
        fixed = (*range(live), *range(live, trailer, LAYER.size), *range(trailer, len(data)))
        nonzero = tuple(pos for pos in fixed if data[pos])
        zero_mask = sum(1 << pos for pos in fixed if not data[pos])
        nonzero_mask = sum(1 << pos for pos in nonzero)
        groups[live, nonzero, zero_mask, nonzero_mask].append(data)
    if not groups:
        return {}, bytearray()

    # Place the most constrained bodies first when several fit at one offset.
    order = sorted(groups, key=lambda key: (-len(key[1]), -len(groups[key]), key))
    bodies, offsets = bytearray(), {}
    offset = previous_size = 0
    zeros = occupied = 0
    while order:
        for advance in range(previous_size, MULTISAMPLE_BYTES + 1, 2):
            earlier_zeros, earlier_nonzero = zeros >> advance, occupied >> advance
            for shape in order:
                _, _, fixed_zeros, fixed_nonzero = shape
                # Reject any shared nonzero byte. Empty layer names only require
                # their first byte to stay zero in the firmware's string lookup.
                if (fixed_nonzero & (earlier_zeros | earlier_nonzero)
                        or fixed_zeros & earlier_nonzero):
                    continue
                break
            else:
                continue
            break

        size = shape[0]
        data = groups[shape].popleft()
        if not groups[shape]:
            order.remove(shape)
        offset += advance
        bodies.extend(bytes(offset + MULTISAMPLE_BYTES - len(bodies)))
        bodies[offset:offset + size] = data[:size]
        bodies[offset + trailer:offset + MULTISAMPLE_BYTES] = data[trailer:]
        offsets[data] = offset
        zeros = earlier_zeros | fixed_zeros
        occupied = earlier_nonzero | fixed_nonzero
        previous_size = max(LAYER.size, size)
    return {name: offsets[data] for name, data in entries}, bodies


def pack_two_character_layers(entries, offsets, bodies):
    """Interleave three short and two longer voices in each 296-byte cycle."""
    short, long = [], []
    for data in dict.fromkeys(data for _, data in entries):
        if any(data[3 * LAYER.size:]):
            continue
        if any(any(data[start + 2:start + 9]) for start in range(0, 3 * LAYER.size, LAYER.size)):
            continue
        if any(data[2 * LAYER.size:]):
            long.append(data)
        else:
            short.append(data)
    cycles = min(len(short) // 3, (len(short) + len(long)) // 5)
    if not cycles:
        return
    longer = long + short[3 * cycles:]
    # All advances are -2 mod 18. The four preceding empty slot
    # names therefore see bytes 2, 4, 6 and 8, all zero. The oldest
    # trailer starts at 288 - (296 - stride), beyond the live layers
    # for either stride (44 >= 36 and 62 >= 54).
    for i in range(cycles):
        group = short[3 * i:3 * i + 3] + longer[2 * i:2 * i + 2]
        for data, stride in zip(group, (52, 52, 52, 70, 70), strict=True):
            offsets[data] = len(bodies)
            bodies.extend(data[:stride])
    bodies.extend(bytes(MULTISAMPLE_BYTES - 70))


def multisample_layout(entries, *, overlap, dense, interleave=False):
    bodies = bytearray()
    offsets = {}
    if interleave:
        pack_two_character_layers(entries, offsets, bodies)
    # Four short layers leave room for two following bodies. The
    # distances below put each earlier empty name on byte 14 or 8
    # of the next layer and byte 4 of the layer two bodies ahead.
    # Even the closest trailer starts at 288 - 212 = 76, beyond the
    # 72 live bytes. Every three strides span at least 294 bytes.
    if dense:
        strides = (94, 100, 112, 100)
        count = 0
        for _, data in entries:
            if (data in offsets or any(data[4 * LAYER.size:]) or
                    any(any(data[pos::LAYER.size]) for pos in (4, 8, 14))):
                continue
            if count:
                del bodies[-MULTISAMPLE_BYTES + strides[(count - 1) % len(strides)]:]
            offsets[data] = len(bodies)
            bodies.extend(data)
            count += 1
    # Slot indices are zero-based. Start the next body inside unused
    # slot 8 so slots 9..15 see byte 8 of its first seven layers as
    # their name terminator. Leave the four-byte trailer untouched.
    dense_end = len(bodies)
    stride = 9 * LAYER.size - 8
    shared = MULTISAMPLE_BYTES - stride
    for _, data in entries:
        if data in offsets:
            continue
        if (overlap and len(bodies) > dense_end and not any(bodies[-MULTISAMPLE_BYTES + 8 * LAYER.size:])
                and not any(data[8:shared:LAYER.size]) and not any(data[7 * LAYER.size:])):
            del bodies[-shared:]
        offsets[data] = len(bodies)
        bodies.extend(data)
    return {name: offsets[data] for name, data in entries}, bodies


def build(plan, directory, *, align_pcm=False, packed_samples=None):
    compact = plan.get("compact", False)
    if not isinstance(compact, bool):
        raise ValueError("compact must be a boolean")
    overlap = plan.get("overlap_empty_slots", False)
    if not isinstance(overlap, bool) or (overlap and not compact):
        raise ValueError("overlap_empty_slots must be a boolean and requires compact mode when enabled")
    sparse = plan.get("pack_sparse_multisamples", False)
    if not isinstance(sparse, bool) or (sparse and not overlap):
        raise ValueError("pack_sparse_multisamples must be a boolean and requires overlap_empty_slots")
    overlap_bass = plan.get("overlap_bass_pads", False)
    if not isinstance(overlap_bass, bool) or (overlap_bass and not compact):
        raise ValueError("overlap_bass_pads must be a boolean and requires compact mode when enabled")
    samples = sorted(table_specs(plan["samples"], SAMPLE_PLAYBACK_CAPACITY, unique=True),
                     key=lambda item: item[0])
    sample_names = {name for name, _ in samples}
    multisamples = table_specs(plan["multisamples"], 1500, unique=True)
    kinds = [spec["kind"] for _, spec in multisamples]
    if kinds != ["drum"] * kinds.count("drum") + ["bass"] * kinds.count("bass"):
        raise ValueError("list the drum multisample indices in order before the bass indices")
    programs = plan["programs"]
    if programs.keys() - PROGRAM_SECTIONS.keys():
        raise ValueError("unknown program table")
    effects = plan.get("effect_presets", {})
    if effects.keys() - EFFECT_SECTIONS.keys():
        raise ValueError("unknown effect preset table")
    eq_names = [preset["name"] for preset in effects.get("eq", [])]
    compressor_names = [preset["name"] for preset in effects.get("compressor", [])]
    if eq_names != compressor_names:
        raise ValueError("EQ and compressor tables need the same names in the same order")
    limits = {"eq_compressor_preset": len(eq_names),
              "reverb_preset": len(effects.get("reverb", []))}
    for program in (spec for group in programs.values() for spec in group):
        header = program.get("header", {})
        for field, limit in limits.items():
            if field in header and type(header[field]) is int and header[field] > limit:
                raise ValueError(f"program {program['name']} uses missing {field} {header[field]}")
    def encode_sample(spec):
        if packed_samples is not None:
            return bytes(packed_samples[spec["name"]])
        return wave_record(spec, directory, align_pcm=align_pcm)

    tables = [
        (SAMPLE_SECTION, samples, encode_sample, 0),
        (MULTISAMPLE_SECTION, multisamples, lambda spec: multisample_record(spec, sample_names), 0),
    ]
    for group, section in PROGRAM_SECTIONS.items():
        encode = partial(program_record, directory=directory, require_active_pad=(group == "bass"))
        tables.append((section, table_specs(programs.get(group, []), 200), encode, PROGRAM_BYTES))
    if "patterns" in plan:
        tables.append((PATTERN_SECTION, table_specs(plan["patterns"], PATTERN_CAPACITY),
                       pattern_record, None))
    for group, section in EFFECT_SECTIONS.items():
        if group in effects:
            tables.append((section, table_specs(effects[group], EFFECT_CAPACITY),
                           lambda spec, effect=group: effect_record(spec, directory, effect), None))

    records = [(section, [(name, encode(spec)) for name, spec in entries], word)
               for section, entries, encode, word in tables]
    if overlap_bass:
        # Firmware reads 504 bytes, but only decodes pad_count pads. Keep
        # the directory length and the last record intact so even the final
        # read stays in range. Preserve any authored nonzero inactive data.
        prefix = PROGRAM_HEADER_BYTES + PROGRAM_PAD_BYTES
        for section, entries, _ in records:
            if section != PROGRAM_SECTIONS["bass"]:
                continue
            for i, (name, data) in enumerate(entries[:-1]):
                if data[PROGRAM_HEADER_FIELDS["pad_count"][0]] == 1 and not any(data[prefix:]):
                    entries[i] = name, data[:prefix]
    table_at = DIRECTORY_OFFSET + DIRECTORY_BYTES
    data_at = table_at + sum(U32.size + len(entries) * ENTRY.size for _, entries, _ in records)
    data_bytes = 0
    for section, entries, _ in records:
        if compact and section == MULTISAMPLE_SECTION:
            voice_offsets, voice_data = pack_multisamples(entries, overlap=overlap)
            if sparse:
                offsets, bodies = pack_sparse_multisamples(entries)
                if len(bodies) < len(voice_data):
                    voice_offsets, voice_data = offsets, bodies
            data_bytes += len(voice_data)
        else:
            data_bytes += sum(aligned_size(data) for _, data in entries)
    before_directory = place_samples_before_directory(
        records[0][1], data_at + data_bytes - ROM_BYTES, maximize=compact)
    image = bytearray(ROM_BYTES)
    for section, entries, word in records:
        field = DIRECTORY_OFFSET + section
        U32.pack_into(image, field, table_at - field)
        U32.pack_into(image, table_at, len(entries))
        table_at += U32.size
        packed = compact and section == MULTISAMPLE_SECTION
        if packed:
            voice_base = data_at
            image[data_at:data_at + len(voice_data)] = voice_data
            data_at += len(voice_data)
        for name, data in entries:
            if packed:
                offset = voice_base + voice_offsets[name]
            else:
                offset = before_directory.get(name) if section == SAMPLE_SECTION else None
                if offset is None:
                    offset = data_at
                    data_at += aligned_size(data)
                image[offset:offset + len(data)] = data
            relative = (offset - table_at) & U32_MASK
            ENTRY.pack_into(image, table_at, relative, len(data) if word is None else word, name)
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
    parser.add_argument("--zero-crossings", action="store_true", help="Align PCM endpoints and loop seams")
    parser.add_argument("--benchmark-pattern", action="store_true",
                        help="Add three notes for sr18-pattern-bench to a plan without patterns")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        if args.benchmark_pattern:
            plan = with_benchmark_pattern(plan)
        image, used = build(plan, args.plan.parent, align_pcm=args.zero_crossings)
        with args.output.open("xb") as file:
            file.write(image)
    except (OSError, ValueError, TypeError, KeyError, ImportError, EOFError, wave.Error, StructError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Wrote {args.output} with {len(plan['samples'])} samples and {len(plan['multisamples'])} multisamples. "
          f"{len(image) - used} bytes free after the last record.")


if __name__ == "__main__":
    main()
