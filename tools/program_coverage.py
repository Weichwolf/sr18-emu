#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Audit explicit factory assignments and packed layers against stock MIDI targets."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
from struct import error as StructError, iter_unpack
import wave

from build_sound_rom import PROGRAM_PAD_FIELDS, build
from capture_audio import FRAME_WIDTH, PCM_WIDTH, PRE_ROLL, RATE, file_hash, validate_manifest
from preset_coverage import VELOCITIES, event_evidence, take_problems, targets
from sample_capture import DRY_EFFECT_PROPERTIES, dry_pad_properties, property_message, sound_message
from sound_rom import MULTISAMPLE_BYTES, PROGRAM_HEADER_BYTES, PROGRAM_PAD_BYTES, SAMPLE, inspect


def shared_pads(plan, assignments, inventory, image):
    """Keep a playable representative separate from an identified factory pad."""
    result = {}
    voices = inventory["multisamples"]
    specs = plan.get("shared_pcm_pads", [])
    if not isinstance(specs, list):
        raise ValueError("expected a list of shared PCM pads")
    for spec in specs:
        if not isinstance(spec, dict):
            raise ValueError("invalid shared PCM pad")
        program, layer, pad = spec["program"], spec["layer"], spec["pad"]
        if type(program) is not int:
            raise ValueError("invalid shared PCM pad")
        if layer == "bass" and pad is None:
            key = "bass", program, 1
        elif layer in ("drum", "percussion") and type(pad) is int and 1 <= pad <= 12:
            key = "drum_percussion", program, pad + (12 if layer == "percussion" else 0)
        else:
            raise ValueError("invalid shared PCM pad")
        if key in result or key not in assignments:
            raise ValueError("duplicate or unassigned shared PCM pad")
        indices = spec["candidates"]
        if (not isinstance(indices, list) or len(indices) < 2
                or any(type(i) is not int or not 0 <= i < len(voices)
                       or voices[i]["instrument_type"] != int(layer == "bass") for i in indices)
                or len(set(indices)) != len(indices)
                or assignments[key][1]["multisample_index"] not in indices):
            raise ValueError("invalid shared PCM candidates")
        # Include all velocity slots, tuning, key ranges and trailer controls.
        offsets = [voices[i]["offset"] for i in indices]
        if len({bytes(image[start:start + MULTISAMPLE_BYTES]) for start in offsets}) != 1:
            raise ValueError("shared PCM candidates have different multisample records")
        result[key] = sorted(indices)
    return result


def playback_changes(baseline, image, inventory):
    """Verify a rate-only trial and identify every affected sample index."""
    previous = inspect(baseline)
    patched = bytearray(baseline)
    changes = []
    for sample, original in zip(inventory["samples"], previous["samples"], strict=True):
        rate = sample["sample_rate_hz"]
        if rate != original["sample_rate_hz"]:
            offset = original["offset"] + 4
            patched[offset:offset + 2] = rate.to_bytes(2, "little")
            changes.append({"index": sample["index"], "name": sample["name"],
                            "before_hz": original["sample_rate_hz"], "after_hz": rate})
    if patched != image:
        raise ValueError("ROM changes outside playback rate fields")
    if not changes:
        raise ValueError("no playback rate changes")
    return {"baseline_sha256": previous["sha256"], "samples": changes}


def envelope_changes(baseline, image, inventory):
    """Verify only active pad envelopes changed, including packed bass programs."""
    previous = inspect(baseline)
    patched = bytearray(baseline)
    changes = []
    for group in ("drum_percussion", "bass"):
        for program in inventory["program_tables"][group]["programs"]:
            # Only slot zero is addressed by the bass note map.
            pads = program["pads"]
            for slot, pad in enumerate(pads[:1] if group == "bass" else pads):
                start = program["offset"] + PROGRAM_HEADER_BYTES + slot * PROGRAM_PAD_BYTES
                fields = {}
                for key in ("attack", "decay", "release"):
                    offset = start + PROGRAM_PAD_FIELDS[key][0]
                    if baseline[offset] != image[offset]:
                        fields[key] = [baseline[offset], image[offset]]
                        patched[offset] = image[offset]
                if fields:
                    changes.append(dict(program=program["index"], layer=pad["layer"],
                                        pad=None if group == "bass" else pad["pad"], fields=fields))
    if patched != image:
        raise ValueError("ROM changes outside active pad envelope fields")
    if not changes:
        raise ValueError("no envelope changes")
    return {"baseline_sha256": previous["sha256"], "pads": changes}


def sample_records(image, inventory):
    """Compare the header and channel planes independently of their packed offsets."""
    records = {}
    for sample in inventory["samples"]:
        first = sample["offset"]
        size = SAMPLE.size + sample["bytes_per_channel"] * sample["channel_count"]
        records[sample["name"]] = memoryview(image)[first:first + size]
    return records


def comparable_one_shots(old_inventory, inventory):
    """Match comparable records even when the packed offsets change."""
    previous = {s["name"]: s for s in old_inventory["samples"]}
    for current in inventory["samples"]:
        name = current["name"]
        old = previous.get(name)
        if old is None or old["loop_index"] is not None or current["loop_index"] is not None:
            continue
        if (old["sample_rate_hz"] != current["sample_rate_hz"]
                or old["channel_count"] != current["channel_count"]):
            continue
        yield old, current


def sample_prefixes(old_image, old_inventory, image, inventory, modified):
    """Measure the exact shared PCM prefix of extended and refitted one-shots in the packed images."""
    extensions, refits = [], []
    for old, current in comparable_one_shots(old_inventory, inventory):
        frames = old["frames_per_channel"]
        if current["name"] not in modified or frames > current["frames_per_channel"]:
            continue
        prefix = frames
        for left, right in zip(old["channel_offsets"], current["channel_offsets"], strict=True):
            # Compare bytes so a difference in either PCM16 byte counts against that frame.
            a = memoryview(old_image)[left:left + 2 * prefix]
            b = memoryview(image)[right:right + 2 * prefix]
            if a != b:
                prefix = next(i // 2 for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y)
        if frames == current["frames_per_channel"]:
            if prefix < frames:
                refits.append(dict(name=current["name"], frames=frames, unchanged_prefix_frames=prefix,
                                   sample_rate_hz=current["sample_rate_hz"]))
        else:
            extensions.append(dict(name=current["name"], before_frames=frames, after_frames=current["frames_per_channel"],
                                   unchanged_prefix_frames=prefix))
    return extensions, refits


def sample_shortenings(old_image, old_inventory, image, inventory):
    """Measure exact end-aligned PCM and the original peak before that common suffix."""
    changes = []
    for old, current in comparable_one_shots(old_inventory, inventory):
        before, after = old["frames_per_channel"], current["frames_per_channel"]
        if before <= after:
            continue
        suffix = after
        for left, right in zip(old["channel_offsets"], current["channel_offsets"], strict=True):
            # Compare whole planes backwards, including both bytes of the last changed frame.
            end_a, end_b = left + 2 * before, right + 2 * after
            a = memoryview(old_image)[end_a - 2 * suffix:end_a]
            b = memoryview(image)[end_b - 2 * suffix:end_b]
            if a != b:
                suffix = next(i // 2 for i, (x, y) in enumerate(zip(reversed(a), reversed(b), strict=True)) if x != y)
        peak = max(abs(value) for offset in old["channel_offsets"]
                   for value, in iter_unpack("<h", memoryview(old_image)[offset:offset + 2 * (before - suffix)]))
        changes.append(dict(name=current["name"], before_frames=before, after_frames=after,
                            unchanged_suffix_frames=suffix, old_prefix_peak_pcm16=peak))
    return changes


def mono_reductions(old_image, old_inventory, image, inventory):
    """Measure a packed mono replacement against both original PCM16 channels."""
    previous = {s["name"]: s for s in old_inventory["samples"]}
    changes = []
    for current in inventory["samples"]:
        old = previous.get(current["name"])
        if old is None or old["channel_count"] != 2 or current["channel_count"] != 1:
            continue
        if any(old[key] != current[key] for key in ("frames_per_channel", "sample_rate_hz", "loop_index")):
            continue

        def plane(data, offset):
            return iter_unpack("<h", memoryview(data)[offset:offset + current["bytes_per_channel"]])

        left, right = (plane(old_image, offset) for offset in old["channel_offsets"])
        mono = plane(image, current["channel_offsets"][0])
        squared_error = peak = mean_error = 0
        for (a,), (b,), (m,) in zip(left, right, mono, strict=True):
            squared_error += (m - a) ** 2 + (m - b) ** 2
            peak = max(peak, abs(m - a), abs(m - b))
            mean_error = max(mean_error, abs(2 * m - a - b))
        frames = current["frames_per_channel"]
        changes.append(dict(name=current["name"], frames=frames, saved_pcm_bytes=current["bytes_per_channel"],
                            peak_error_pcm16=peak, rms_error_pcm16=math.sqrt(squared_error / (2 * frames)),
                            peak_mean_error_pcm16=mean_error / 2))
    return changes


def one_shot_rate_changes(old_inventory, inventory):
    """Compare packed duration and PCM cost when the playback rate changes."""
    previous = {s["name"]: s for s in old_inventory["samples"]}
    changes = []
    for current in inventory["samples"]:
        old = previous.get(current["name"])
        if old is None or old["loop_index"] is not None or current["loop_index"] is not None:
            continue
        before, after = old["sample_rate_hz"], current["sample_rate_hz"]
        if before == after:
            continue
        first, last = old["frames_per_channel"], current["frames_per_channel"]
        changes.append(dict(name=current["name"], before_rate_hz=before, after_rate_hz=after,
                            before_frames=first, after_frames=last,
                            duration_delta_ms=1000 * (last * before - first * after) / (before * after),
                            saved_pcm_bytes=2 * (first * old["channel_count"] - last * current["channel_count"])))
    return changes


def sample_changes(before, after):
    """Track sample content and selection, ignoring directory renumbering."""
    old_image, old_inventory, old_report = before
    image, inventory, report = after
    old = sample_records(old_image, old_inventory)
    new = sample_records(image, inventory)
    modified = {name for name in old.keys() & new.keys() if old[name] != new[name]}
    extensions, refits = sample_prefixes(old_image, old_inventory, image, inventory, modified)
    affected = []
    for previous, current in zip(old_report["targets"], report["targets"], strict=True):
        left = [old_inventory["samples"][i]["name"] for i in previous.get("sample_indices", [])]
        right = [inventory["samples"][i]["name"] for i in current.get("sample_indices", [])]
        if left != right or modified.intersection(right):
            affected.append(current | {"before_samples": left, "after_samples": right})
    return {"baseline_sha256": old_report["rom_sha256"], "added": sorted(new.keys() - old.keys()),
            "removed": sorted(old.keys() - new.keys()), "modified": sorted(modified), "targets": affected,
            "extensions": extensions, "one_shot_refits": refits,
            "shortenings": sample_shortenings(old_image, old_inventory, image, inventory),
            "one_shot_rate_changes": one_shot_rate_changes(old_inventory, inventory),
            "mono_reductions": mono_reductions(old_image, old_inventory, image, inventory)}


def write_bank(plan, baseline, output, image, rebuilt):
    effects = plan.get("effect_presets", {})
    for table in (plan["samples"], *plan["programs"].values(), *effects.values()):
        for item in table:
            for key in ("record", "wav"):
                if key in item:
                    item[key] = str((baseline / item[key]).resolve())
    output.mkdir(parents=True, exist_ok=False)
    (output / "pads.rom").write_bytes(image)
    (output / "rom-plan.json").write_text(json.dumps(plan, indent=2))
    (output / "coverage.json").write_text(json.dumps(rebuilt, indent=2))


def build_coverage(plan, directory, programs, velocities, align_pcm, *, packed_samples=None):
    image, _ = build(plan, directory, align_pcm=align_pcm, packed_samples=packed_samples)
    inventory = inspect(image)
    assignments = {}
    for group, table in inventory["program_tables"].items():
        specs = plan["programs"].get(group, [])
        for spec, program in zip(specs, table["programs"], strict=True):
            # The template can contain valid placeholder links for every pad.
            for edit in spec.get("pads", []):
                if "multisample_name" not in edit:
                    continue
                pad = program["pads"][edit["slot"] - 1]
                key = group, program["index"], edit["slot"]
                assignments[key] = program, pad

    shared = shared_pads(plan, assignments, inventory, image)
    rows = []
    for program, layer, pad, note, velocity in targets(programs, velocities):
        if layer == "bass":
            group, slot, key = "bass", 1, note
        else:
            group = "drum_percussion"
            slot = pad + 12 if layer == "percussion" else pad
            key = 64
        row = dict(program=program, layer=layer, pad=pad, note=note, velocity=velocity)
        rows.append(row)
        assignment = assignments.get((group, program, slot))
        if assignment is None:
            row["status"] = "no_explicit_assignment"
            continue
        header, controls = assignment
        index = controls["multisample_index"]
        voice = inventory["multisamples"][index]
        row["multisample_index"] = index
        candidates = shared.get((group, program, slot))
        if candidates:
            row["candidate_indices"] = candidates
        volume = header["percussion_level" if layer == "percussion" else "drum_bass_level"]
        if header["midi_program_number"] != program:
            row["status"] = "program_number_mismatch"
        elif not volume or not controls["level"]:
            row["status"] = "muted"
        else:
            row["sample_indices"] = [
                part["sample_index"] for part in voice["layers"]
                if part["sample_index"] is not None and 0 < part["level"] <= 99
                and part["velocity_low"] <= velocity <= part["velocity_high"]
                and part["key_low"] <= key <= part["key_high"]
            ]
            row["status"] = "mapped" if row["sample_indices"] else "missing_layer"
            if candidates and row["sample_indices"]:
                row["status"] = "shared_pcm"
    report = {"rom_sha256": inventory["sha256"], "targets": rows,
              "counts": Counter(row["status"] for row in rows)}
    return image, inventory, report


def program_coverage(plan, directory, programs, velocities, *, align_pcm=False, rate_baseline=None,
                     sample_baseline=None, envelope_baseline=None):
    programs, velocities = tuple(programs), tuple(velocities)
    current = build_coverage(plan, directory, programs, velocities, align_pcm)
    image, inventory, report = current
    if envelope_baseline is not None:
        report["envelope_changes"] = envelope_changes(envelope_baseline, image, inventory)
    if rate_baseline is not None:
        changes = playback_changes(rate_baseline, image, inventory)
        affected = {sample["index"] for sample in changes["samples"]}
        changes["targets"] = [row for row in report["targets"] if affected.intersection(row.get("sample_indices", []))]
        report["playback_changes"] = changes
    if sample_baseline is not None:
        original = json.loads(sample_baseline.read_text(encoding="utf-8"))
        previous = build_coverage(original, sample_baseline.parent, programs, velocities, align_pcm)
        report["sample_changes"] = sample_changes(previous, current)
    return report


def verify_windows(folder, plan, manifest):
    """Check that each extracted WAV contains the original frames around its MIDI event."""
    with wave.open(str(folder / "octa-5-6-raw.wav"), "rb") as raw:
        if raw.getparams()[:4] != (2, PCM_WIDTH, RATE, RATE * plan["seconds"]):
            raise ValueError(f"invalid raw recording in {folder}")
        for row in manifest["samples"]:
            start = row["midi_frame"] - PRE_ROLL
            count = PRE_ROLL + row["window_frames"]
            if start < 0 or start + count > raw.getnframes() or row["first_frame"] != start:
                raise ValueError(f"invalid sample position in {folder}")
            raw.setpos(start)
            source = raw.readframes(count)
            with wave.open(str(folder / "extracted" / row["file"]), "rb") as clip:
                if len(source) != count * FRAME_WIDTH or source != clip.readframes(count):
                    raise ValueError(f"sample differs from raw recording in {folder}")


def verify_indexed_events(payload, takes, *, pad_properties=None):
    """Bind each indexed attack to the temporary sound and dry controls since program selection."""
    effects = property_message(DRY_EFFECT_PROPERTIES)
    selected = None
    packets = []
    notes = iter(takes)
    for line in payload.splitlines():
        frame, _, status, *data = map(int, line.split())
        if status & 0xF0 == 0xC0:
            selected = None
            packets.clear()
        elif status == 0xF0:
            packets.append(bytes([status, *data]))
        elif status & 0xF0 == 0x90 and len(data) == 2 and data[1]:
            take = next(notes, None)
            if take is None or take["midi_frame"] != frame:
                raise ValueError("unexpected indexed attack")
            layer = take["layer"]
            selection = sound_message(layer, take["pad"] or 1, take["requested_multisample_index"])
            if pad_properties is None:
                settings = dry_pad_properties(layer)
            else:
                if not isinstance(pad_properties, dict) or not isinstance(pad_properties.get(layer), dict):
                    raise ValueError("invalid indexed dry controls")
                planned = {str(k): v for k, v in pad_properties[layer].items()}
                if len(planned) != len(pad_properties[layer]) or any(type(v) is not int for v in planned.values()):
                    raise ValueError("invalid indexed dry controls")
                settings = dry_pad_properties(layer, tune=planned.get("42"))
                if planned != {str(k): v for k, v in settings.items()}:
                    raise ValueError("invalid indexed dry controls")
            controls = property_message(settings)
            # Each program starts with an effects bypass. Repeats reuse the selected pad.
            expected = [effects] if selected is None else []
            if selection != selected or packets:
                expected.extend((selection, controls))
            if packets != expected:
                raise ValueError("indexed sound or dry controls differ from plan")
            selected = selection
            packets.clear()
    if next(notes, None) is not None:
        raise ValueError("missing indexed attack")


def verify_capture(folder, report):
    """Verify a mapped hardware session against a rebuilt image and its planned MIDI."""
    path = folder / "extracted/manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    validate_manifest(path, manifest)
    for filename, field in (("events.txt", "events_sha256"), ("capture-plan.json", "plan_sha256"),
                            ("octa-5-6-raw.wav", "capture_sha256")):
        if file_hash(folder / filename) != manifest[field]:
            raise ValueError(f"hash mismatch for {folder / filename}")
    plan = json.loads((folder / "capture-plan.json").read_text(encoding="utf-8"))
    if any(item.get("rom_sha256") != report["rom_sha256"] for item in (plan, manifest)):
        raise ValueError(f"ROM mismatch for {folder}")
    if not plan["takes"] or any(plan[key] != manifest[key] for key in
                                ("profile", "program_change_channels", "pad_properties", "effect_properties")):
        raise ValueError(f"missing takes or inconsistent profile in {folder}")
    fields = ("program", "layer", "pad", "note", "velocity")
    playable = {tuple(row[k] for k in fields) for row in report["targets"]
                if row["status"] in ("mapped", "shared_pcm")}
    payload = (folder / "events.txt").read_bytes()
    on, off = event_evidence(payload)
    if plan["profile"] == "preset-indexed":
        verify_indexed_events(payload, plan["takes"], pad_properties=plan["pad_properties"])
    for expected, row in zip(plan["takes"], manifest["samples"], strict=True):
        if any(row[k] != value for k, value in expected.items()):
            raise ValueError(f"take differs from capture plan in {folder}")
        key = tuple(row[k] for k in fields)
        if key not in playable:
            raise ValueError(f"unmapped target {key} in {folder}")
        problems = take_problems(path, row, on, off)
        if problems:
            raise ValueError(f"invalid take {key} in {folder}: {', '.join(problems)}")
    verify_windows(folder, plan, manifest)
    return {"manifest": str(path), "profile": plan["profile"], "takes": len(plan["takes"]),
            "manifest_sha256": file_hash(path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path, help="Sound ROM build plan")
    parser.add_argument("--zero-crossings", action="store_true", help="Use the aligned ROM build")
    parser.add_argument("--all-velocities", action="store_true",
                        help="Audit all MIDI velocities 1–127 instead of the three stock anchors")
    parser.add_argument("--rate-baseline", type=Path,
                        help="Verify that only playback rates differ from this ROM and list affected mappings")
    parser.add_argument("--envelope-baseline", type=Path, metavar="ROM",
                        help="Verify that only active pad attack, decay or release bytes changed")
    parser.add_argument("--sample-baseline", type=Path, metavar="PLAN",
                        help="Compare sample records and selections with an earlier build plan by name")
    parser.add_argument("--capture", type=Path, action="append", help="Verify a mapped hardware capture directory")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        velocities = range(1, 128) if args.all_velocities else VELOCITIES
        report = program_coverage(plan, args.plan.parent, range(100), velocities,
                                  align_pcm=args.zero_crossings,
                                  rate_baseline=args.rate_baseline.read_bytes() if args.rate_baseline else None,
                                  sample_baseline=args.sample_baseline,
                                  envelope_baseline=args.envelope_baseline.read_bytes()
                                  if args.envelope_baseline else None)
        if args.capture:
            report["captures"] = [verify_capture(folder, report) for folder in args.capture]
    except (OSError, ValueError, TypeError, KeyError, ImportError, EOFError, wave.Error, StructError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
