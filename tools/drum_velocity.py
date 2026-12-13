#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build a continuous-velocity trial for drums from measured anchors."""

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
from struct import error as StructError
import wave

from program_coverage import VELOCITIES, build_coverage, sample_changes
from sound_rom import LAYER, LAYER_COUNT


def fixed_anchors(voice):
    if voice["kind"] != "drum" or voice.get("velocity_to_filter", 0) or voice.get("velocity_to_start", 0):
        return False
    layers = voice["layers"]
    if [layer["velocity"] for layer in layers] != [[v, v] for v in VELOCITIES]:
        return False
    first = layers[0]
    return (first["keys"] == [64, 64] and not first.get("velocity_to_tune", 0)
            and 1 <= first.get("level", 99) <= 99
            and all(layer == dict(first, sample=layer["sample"], velocity=layer["velocity"])
                    for layer in layers))


def share_anchors(plan, gains, index, original, replacement, gain_db, *, tolerance_db=0.02):
    """Reuse a measured waveform at the firmware level matching its relative gain."""
    voices = plan["multisamples"]
    if type(index) is not int or not 0 <= index < len(voices) or voices[index]["kind"] != "drum":
        raise ValueError("expected a drum index")
    names = {s["name"] for s in plan["samples"]}
    layers = [r for r in voices[index]["layers"] if r["sample"] == original]
    if not layers or original == replacement or not {original, replacement} <= names:
        raise ValueError("expected distinct samples and an active source")
    if len(gains) != 100 or gains[0] != 0 or any(a >= b for a, b in zip(gains, gains[1:])):
        raise ValueError("expected the firmware level table")
    # Only replace the source and level. Keep velocity-to-start and all
    # other playback controls, including the existing velocity boundaries.
    source_level = layers[0].get("level", 99)
    if (type(source_level) is not int or not 1 <= source_level <= 99
            or any(r.get("level", 99) != source_level for r in layers)):
        raise ValueError("expected one common source level")
    reference = gains[source_level]
    levels = [i for i in range(1, 100)
              if abs(20 * math.log10(gains[i] / reference) - gain_db) <= tolerance_db]
    if len(levels) != 1:
        raise ValueError("relative gain does not identify one firmware level")

    result = deepcopy(plan)
    for layer in result["multisamples"][index]["layers"]:
        if layer["sample"] == original:
            layer.update(sample=replacement, level=levels[0])
    if not any(r["sample"] == original for m in result["multisamples"] for r in m["layers"]):
        result["samples"] = [s for s in result["samples"] if s["name"] != original]
    return result


def assign_ranges(plan, assignments):
    """Replace fixed drum anchors with measured (first velocity, sample name) pairs."""
    result = deepcopy(plan)
    voices = result["multisamples"]
    available = {s["name"] for s in result["samples"]}
    for index, ranges in assignments.items():
        if type(index) is not int or not 0 <= index < len(voices) or not fixed_anchors(voices[index]):
            raise ValueError("expected a fixed drum with matching controls")
        starts = [v for v, _ in ranges]
        if (not 1 <= len(starts) <= LAYER_COUNT or starts[0] != 1
                or any(type(v) is not int or not 1 <= v <= 127 for v in starts)
                or starts != sorted(set(starts))):
            raise ValueError("expected increasing velocity starts from 1 through at most 127")
        if any(sample not in available for _, sample in ranges):
            raise ValueError("unknown drum sample")
        template = voices[index]["layers"][0]
        voices[index]["layers"] = [
            dict(template, sample=sample, velocity=[first, end - 1])
            for (first, sample), end in zip(ranges, starts[1:] + [128], strict=True)
        ]
    return result


def audition(plan, index, velocity):
    """Try one explicitly chosen source without deleting records used by other voices."""
    trial = deepcopy(plan)
    voices = trial["multisamples"]
    if not 0 <= index < len(voices) or velocity not in VELOCITIES or not fixed_anchors(voices[index]):
        raise ValueError("expected a fixed drum with matching controls and an anchor velocity")
    layers = voices[index]["layers"]
    selected = layers[VELOCITIES.index(velocity)]
    voices[index]["layers"] = [dict(selected, velocity=[1, 127])]
    referenced = {layer["sample"] for voice in voices for layer in voice["layers"]}
    removed = {layer["sample"] for layer in layers} - referenced
    trial["samples"] = [row for row in trial["samples"] if row["name"] not in removed]
    return trial, sorted(removed)


def verify_audition(before, after, index, selected, removed):
    changes = sample_changes(before, after)
    if changes["added"] or changes["modified"] or changes["removed"] != removed:
        raise ValueError("unexpected sample changes during audition")
    if any(t.get("multisample_index") != index or t["after_samples"] != [selected]
           for t in changes["targets"]):
        raise ValueError("unexpected factory sample selection during audition")
    return dict(rom_sha256=after[2]["rom_sha256"], index=index, selected=selected, changes=changes)


def expand(plan):
    """Keep every distinct layer, key split, velocity control and bass record untouched."""
    result = deepcopy(plan)
    changed = []
    for index, voice in enumerate(result["multisamples"]):
        if not fixed_anchors(voice) or len({layer["sample"] for layer in voice["layers"]}) != 1:
            continue
        first = voice["layers"][0]
        voice["layers"] = [dict(first, velocity=[1, 127])]
        changed.append(index)
    return result, changed


def active_voice(voice):
    # Compact banks reuse bytes of unlinked slots in the preceding voice.
    return dict(voice, layers=[layer for layer in voice["layers"] if layer["sample_index"] is not None])


def verify(before, after, indices):
    """Require exact in-place selector changes, including any shared packed records."""
    original, inventory, baseline = before
    image, updated, current = after
    if baseline["targets"] != current["targets"]:
        raise ValueError("anchor mappings changed")
    expected = bytearray(original)
    changed = set(indices)
    if not changed or not changed.issubset(range(inventory["first_bass_multisample_index"])):
        raise ValueError("expected modified drum indices")
    for old, new in zip(inventory["multisamples"], updated["multisamples"], strict=True):
        start = old["offset"]
        end = start + len(VELOCITIES) * LAYER.size
        if old["index"] not in changed:
            if active_voice(old) != active_voice(new):
                raise ValueError("unselected multisample changed")
            continue
        # Decode the original slots independently of plan comparison. Comparing
        # complete layer bytes also checks the unknown byte after the name.
        slots = list(LAYER.iter_unpack(original[start:end]))
        if (any(slot[3:5] != (v, v) or slot[:3] + slot[5:] != slots[0][:3] + slots[0][5:]
                for slot, v in zip(slots, VELOCITIES, strict=True))
                or old["layers"][0]["sample_index"] is None
                or any(s["sample_index"] is not None for s in old["layers"][len(slots):])):
            raise ValueError("expected three identical packed anchor layers")
        first = slots[0]
        expected[start:end] = LAYER.pack(*first[:3], 1, 127, *first[5:]) + bytes(end - start - LAYER.size)
        if any(s["sample_index"] is not None for s in new["layers"][1:]):
            raise ValueError("multiple active layers after expansion")
    if expected != image:
        raise ValueError("unexpected ROM changes outside drum velocity layers")
    pads = sorted({(t["program"], t["layer"], t["pad"]) for t in current["targets"]
                   if t.get("multisample_index") in changed and t["status"] in ("mapped", "shared_pcm")})
    return dict(baseline_sha256=baseline["rom_sha256"], rom_sha256=current["rom_sha256"],
                expanded_indices=sorted(changed), affected_pads=pads,
                extra_pad_velocities=len(pads) * (127 - len(VELOCITIES)))


def verify_recordings(root, indices):
    """Find intact, comparably recorded dry strikes at each of the three anchors."""
    from bass_velocity import indexed_events
    from capture_audio import file_hash, validate_manifest
    from match_preset_audio import comparison_key, matching_blocker
    from sample_capture import DRY_EFFECT_PROPERTIES, dry_pad_properties, property_message, sound_message

    groups = {i: {} for i in indices}
    for path in sorted(root.glob("*/extracted/manifest.json")):
        manifest = json.loads(path.read_bytes())
        if manifest["profile"] != "dry":
            continue
        events = None
        for take in manifest["samples"]:
            i, v = take.get("requested_multisample_index"), take["velocity"]
            if (take["layer"] != "drum" or i not in groups or v not in VELOCITIES
                    or not take["usable"] or matching_blocker(take)):
                continue
            if events is None:
                validate_manifest(path, manifest)
                schedule = path.parents[1] / "events.txt"
                if file_hash(schedule) != manifest["events_sha256"]:
                    raise ValueError(f"changed MIDI schedule in {path}")
                events = indexed_events(schedule)
            controls = [sound_message("drum", take["pad"], i), property_message(dry_pad_properties("drum")),
                        property_message(DRY_EFFECT_PROPERTIES)]
            channel, note = take["channel"] - 1, take["note"]
            on = take["midi_frame"], bytes((0x90 + channel, note, v))
            off = take["note_off_frame"], bytes((0x80 + channel, note, 0))
            if events.get(on) != controls or events.get(off) != controls:
                raise ValueError(f"incorrect MIDI controls for drum {i} at velocity {v}")
            if file_hash(path.parent / take["file"]) != take["sha256"]:
                raise ValueError(f"changed recording for drum {i} at velocity {v}")
            settings = comparison_key(manifest, take)[2]
            groups[i].setdefault(settings, {}).setdefault(v, take["sha256"])
    evidence = {}
    for i, settings in groups.items():
        complete = next((group for group in settings.values() if len(set(group.values())) == len(VELOCITIES)), None)
        if complete is None:
            raise ValueError(f"missing comparable dry strikes for drum {i}")
        evidence[i] = complete
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path, help="New local trial plan beside the original")
    parser.add_argument("--dry-root", type=Path, help="Verify MIDI, WAV hashes and settings of indexed dry captures")
    parser.add_argument("--audition", type=int, nargs=2, metavar=("INDEX", "VELOCITY"),
                        help="Test one measured drum layer across all velocities, even with distinct sources")
    args = parser.parse_args()
    try:
        if args.plan.parent.resolve() != args.output.parent.resolve():
            raise ValueError("keep both plans in the same directory")
        original = json.loads(args.plan.read_bytes())
        if args.audition:
            index, velocity = args.audition
            trial, removed = audition(original, index, velocity)
            indices = [index]
        else:
            trial, indices = expand(original)
        before, after = [build_coverage(spec, args.plan.parent, range(100), VELOCITIES, True)
                         for spec in (original, trial)]
        if args.audition:
            selected = trial["multisamples"][index]["layers"][0]["sample"]
            report = verify_audition(before, after, index, selected, removed)
        else:
            report = verify(before, after, indices)
        if args.dry_root:
            report["dry_sha256"] = verify_recordings(args.dry_root, indices)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(trial, stream, indent=2, allow_nan=False)
        print(json.dumps(report, indent=2))
    except (OSError, KeyError, ValueError, StructError, wave.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
