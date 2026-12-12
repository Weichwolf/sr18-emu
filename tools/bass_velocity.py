#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Propose discrete bass velocity layers from dry indexed hardware recordings."""

import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import wave

import numpy as np

from capture_audio import file_hash, validate_manifest
from match_preset_audio import (
    ALIGNMENT, PHASES, WINDOW, ReferenceAudio, comparison_key, load_attack, matching_blocker,
)
from sample_capture import DRY_EFFECT_PROPERTIES, dry_pad_properties, property_message, sound_message
from sound_rom import LAYER_COUNT


def window_errors(references, audio, offsets, expected):
    """Compare each channel at the same fractional shift in both windows."""
    starts = np.rint((offsets + ALIGNMENT) * PHASES).astype(int)
    errors = []
    for start in (0, WINDOW):
        source = references.fractional_window(starts, start)
        observed = audio[ALIGNMENT + start:ALIGNMENT + start + WINDOW].astype(np.float64)
        observed -= observed.mean(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            gain = 10 * np.log10(np.sum(observed**2, axis=0) / np.sum(source**2, axis=1))
        errors.append(np.max(np.abs(gain - expected), axis=1))
    return np.maximum(*errors)


def indexed_events(path):
    """Retain the dry selection preceding each note in a sample_capture timeline."""
    controls = []
    events = {}
    previous = 0
    for line in path.read_text(encoding="ascii").splitlines():
        frame, size, *data = map(int, line.split())
        if frame < previous or not data or size != len(data):
            raise ValueError(f"invalid event in {path}")
        previous = frame
        if data[0] == 0xF0:
            controls.append(bytes(data))
        elif data[0] & 0xF0 == 0xC0:
            controls.clear()
        else:
            events[frame, bytes(data)] = controls[-3:]
    return events


def indexed_takes(paths, index, notes, velocities):
    """Verify dry controls, MIDI selection and gate for the requested bass keys."""
    return _indexed_takes(paths, {(index, note, velocity) for note in notes for velocity in velocities})


def _indexed_takes(paths, selection_keys):
    controls = None
    for path in paths:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        validate_manifest(path, manifest)
        if manifest["profile"] != "dry":
            raise ValueError(f"expected dry indexed takes in {path}")
        if file_hash(path.parents[1] / "events.txt") != manifest["events_sha256"]:
            raise ValueError(f"MIDI event hash mismatch in {path}")
        events = indexed_events(path.parents[1] / "events.txt")
        for take in manifest["samples"]:
            velocity = take["velocity"]
            index = take.get("requested_multisample_index")
            if take["layer"] != "bass" or (index, take["note"], velocity) not in selection_keys:
                continue
            if not take["usable"] or matching_blocker(take):
                raise ValueError(f"unusable velocity {velocity} in {path}")
            selection = [sound_message("bass", take["pad"], index),
                         property_message(dry_pad_properties("bass")), property_message(DRY_EFFECT_PROPERTIES)]
            note = take["note"]
            channel = take["channel"] - 1
            on = take["midi_frame"], bytes((0x90 + channel, note, velocity))
            off = take["note_off_frame"], bytes((0x80 + channel, note, 0))
            if events.get(on) != selection or events.get(off) != selection:
                raise ValueError(f"indexed MIDI selection or gate mismatch in {path}")
            settings = comparison_key(manifest, take)[2]
            if controls is not None and settings != controls:
                raise ValueError("pad, effect or preamp settings differ")
            controls = settings
            yield path, take


def _comparisons(paths, index, note, anchor, velocities, *, source_index=None, level_db=0):
    """Test a shared attack and the predicted gain over two 60 ms windows."""
    source = (index if source_index is None else source_index, note, anchor)
    targets = [(index, note, v) for v in velocities]
    recordings = {}
    for path, take in _indexed_takes(paths, {source, *targets}):
        key = (take["requested_multisample_index"], note, take["velocity"])
        recordings.setdefault(key, []).append((take["sha256"], load_attack(path, take)[0]))

    for key in (source, *targets):
        if key not in recordings:
            raise ValueError(f"missing velocity {key[2]} for index {key[0]}, note {note}")
    references = ReferenceAudio([audio for _, audio in recordings[source]])
    for key in targets:
        velocity = key[2]
        expected = 20 * math.log10(velocity / anchor) + level_db
        for digest, audio in recordings[key]:
            offsets, early, late, gain = references.compare(audio, fractional=True)
            errors = window_errors(references, audio, offsets, expected)
            for i, (reference, _) in enumerate(recordings[source]):
                error = float(gain[i]) - expected
                failures = []
                if not abs(offsets[i]) < ALIGNMENT:
                    failures.append(f"alignment {offsets[i]:.4f} frames")
                for window, correlation in enumerate((early[i], late[i]), 1):
                    if not correlation >= 0.995:
                        failures.append(f"attack window {window} correlation {correlation:.6f}")
                if not errors[i] <= 0.5:
                    failures.append(f"channel gain error {errors[i]:.4f} dB")
                yield offsets[i], failures, dict(
                    velocity=velocity, reference_sha256=reference, take_sha256=digest,
                    attack_correlation=float(early[i]), second_correlation=float(late[i]),
                    gain_db=float(gain[i]), gain_error_db=error, max_channel_error_db=float(errors[i]))


def screen(paths, index, note, anchor, velocities, *, source_index=None):
    """Require every reference/take combination to fit the anchor."""
    results = []
    for _, failures, row in _comparisons(paths, index, note, anchor, velocities,
                                         source_index=source_index):
        if failures:
            raise ValueError(f"index {index}, note {note}, velocity {row['velocity']} vs {anchor}: "
                             + ", ".join(failures))
        if source_index is not None:
            row["source_index"] = source_index
        results.append(row)
    return results


def screen_shared(paths, index, note, velocities, source_index, anchor, source_level, level, firmware):
    """Check a different indexed bass at a fixed level from the firmware table."""
    from fit_kit_levels import level_table

    if type(note) is not int or not 0 <= note <= 127:
        raise ValueError("expected a MIDI note in 0–127")
    if source_index == index or not all(type(i) is int and 0 <= i < 1500 for i in (source_index, index)):
        raise ValueError("expected two distinct multisample indices")
    if not all(type(v) is int and 1 <= v <= 99 for v in (source_level, level)):
        raise ValueError("expected audible levels in 1–99")
    velocities = tuple(velocities)
    if not velocities or not all(type(v) is int and 1 <= v <= 127 for v in (anchor, *velocities)):
        raise ValueError("expected velocities in 1–127")
    gains = level_table(firmware)
    level_db = 20 * math.log10(gains[level] / gains[source_level])
    rows = []
    for _, failures, row in _comparisons(paths, index, note, anchor, velocities,
                                         source_index=source_index, level_db=level_db):
        if failures:
            raise ValueError(f"index {index}, note {note}, velocity {row['velocity']} vs index {source_index}: "
                             + ", ".join(failures))
        rows.append(dict(row, index=index, note=note, source_index=source_index, anchor=anchor,
                         source_level=source_level, level=level))
    return rows


def screen_transition(paths, index, note, anchors, boundary):
    """Check four independent velocities on either side of a proposed layer switch."""
    paths = tuple(paths)
    low, high = anchors
    if not (all(type(v) is int for v in (low, high, boundary))
            and 1 <= low < boundary - 1 < boundary < high <= 127):
        raise ValueError("expected two adjacent probes strictly between the anchors")
    evidence = []
    for probe, expected, other in ((boundary - 1, low, high), (boundary, high, low)):
        rows = screen(paths, index, note, expected, [probe])
        for offset, _, row in _comparisons(paths, index, note, other, [probe]):
            # A level difference, a silent window or an alignment limit alone
            # cannot establish that the other waveform is distinct.
            if not (abs(offset) < ALIGNMENT and row["attack_correlation"] < 0.995
                    and row["second_correlation"] < 0.995):
                raise ValueError(f"ambiguous velocity {probe} against anchor {other}")
        evidence.extend(dict(row, anchor=expected) for row in rows)
    return evidence


def _add_layers(plan, output, index, note, anchor, velocities, paths, *, source_index=None):
    if (type(index) is not int or type(note) is not int
            or not 0 <= index < len(plan["multisamples"]) or not 0 <= note <= 127):
        raise ValueError("invalid multisample index or note")
    if source_index is not None and (type(source_index) is not int or source_index == index
                                     or not 0 <= source_index < len(plan["multisamples"])):
        raise ValueError("expected a distinct source index in the plan")
    if (not velocities or any(type(v) is not int or not 1 <= v <= 127 for v in (anchor, *velocities))
            or len(set(velocities)) != len(velocities) or (source_index is None and anchor in velocities)):
        raise ValueError("expected distinct velocities in 1–127")
    voice = plan["multisamples"][index if source_index is None else source_index]
    if voice["kind"] != "bass" or output["multisamples"][index]["kind"] != "bass":
        raise ValueError("expected a bass multisample")
    layers = output["multisamples"][index]["layers"]
    if len(layers) + len(velocities) > LAYER_COUNT:
        raise ValueError("insufficient layer slots")

    def selected(candidates, velocity):
        return [layer for layer in candidates if layer["keys"][0] <= note <= layer["keys"][1]
                and layer["velocity"][0] <= velocity <= layer["velocity"][1]]

    sources = selected(voice["layers"], anchor)
    if len(sources) != 1 or not 1 <= sources[0].get("level", 99) <= 99:
        raise ValueError("expected one playable anchor layer")
    if any(selected(layers, v) for v in velocities):
        raise ValueError("a requested note and velocity is already assigned")
    evidence = screen(paths, index, note, anchor, velocities, source_index=source_index)
    single = len(layers) == 1
    for v in velocities:
        layers.append(dict(deepcopy(sources[0]), keys=[note, note], velocity=[v, v]))
    # Preserve the order of existing overlapping layers.
    if single:
        layers.sort(key=lambda layer: layer["velocity"])
    return evidence


def candidate(plan, index, note, anchor, velocities, paths):
    output = deepcopy(plan)
    evidence = _add_layers(plan, output, index, note, anchor, velocities, paths)
    return output, evidence


def batch_candidate(plan, anchor, requests, directory):
    """Resolve anchors against the input plan and check overlaps against the growing output."""
    if not isinstance(requests, list) or not requests:
        raise ValueError("expected a nonempty list of bass velocity requests")
    output = deepcopy(plan)
    evidence = []
    fields = {"index", "note", "velocities", "manifests"}
    if anchor is None:
        fields.add("anchor")
    for number, request in enumerate(requests, 1):
        if (not isinstance(request, dict) or set(request) not in (fields, fields | {"source_index"})
                or ("source_index" in request and request["source_index"] is None)
                or not isinstance(request["velocities"], list)
                or not isinstance(request["manifests"], list) or not request["manifests"]
                or not all(isinstance(p, str) and p for p in request["manifests"])):
            raise ValueError(f"invalid bass velocity request {number}")
        index, note = request["index"], request["note"]
        source = request["anchor"] if anchor is None else anchor
        paths = [directory / p for p in request["manifests"]]
        try:
            rows = _add_layers(plan, output, index, note, source, request["velocities"], paths,
                               source_index=request.get("source_index"))
        except ValueError as error:
            raise ValueError(f"request {number}, index {index}, note {note}: {error}") from error
        evidence.extend(dict(row, index=index, note=note, anchor=source) for row in rows)
    return output, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path, help="New plan beside the input to retain relative WAV paths")
    parser.add_argument("--batch", type=Path,
                        help="JSON list of index, note, velocities, manifests and optional source_index")
    parser.add_argument("--index", type=int)
    parser.add_argument("--note", type=int)
    parser.add_argument("--anchor", type=int, help="Source velocity. Omit for per-request anchors in a batch")
    parser.add_argument("--velocity", type=int, action="append")
    parser.add_argument("--manifest", type=Path, action="append")
    args = parser.parse_args()
    try:
        if args.output.parent.resolve() != args.plan.parent.resolve():
            raise ValueError("write the candidate beside the input plan")
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        single = (args.index, args.note, args.velocity, args.manifest)
        if args.batch is not None:
            if any(value is not None for value in single):
                raise ValueError("cannot mix --batch and single-key arguments")
            requests = json.loads(args.batch.read_text(encoding="utf-8"))
            result, evidence = batch_candidate(plan, args.anchor, requests, args.batch.parent)
        else:
            if args.anchor is None or any(value is None for value in single):
                raise ValueError("provide --batch or --index, --note, --anchor, --velocity and --manifest")
            result, evidence = candidate(plan, args.index, args.note, args.anchor, args.velocity, args.manifest)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, indent=2)
            stream.write("\n")
        print(json.dumps(evidence, indent=2, allow_nan=False))
    except (OSError, KeyError, IndexError, ValueError, TypeError, EOFError, wave.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
