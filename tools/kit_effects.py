#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the same broadband drum through the factory effects of different SR-18 kits."""

import argparse
import json
import math
from pathlib import Path
import wave

import numpy as np

from capture_audio import capture_receipt
from match_preset_audio import ReferenceAudio, load_attack
from pad_effects import plan
from pad_index_probe import verified_capture
from pad_eq import BANDS, estimate, power
from sample_capture import DRY_PAD_PROPERTIES, RATE, property_message, sound_message, write_plan

MODES = {"eq": {1: 0, 20: 0}, "chain": {1: 0}, "dry": {1: 0, 20: 0, 26: 0}}
MODES.update({f"flat{band}": {1: 0, 20: 0, band: 0} for band in BANDS})
PAD = DRY_PAD_PROPERTIES | {50: 1}
REVERB_MODES = {"send": {20: 0, 26: 0}, "muted": {1: 0, 20: 0, 26: 0}}
REVERB_MODES.update({f"send-minus{db}": {2: -db, 20: 0, 26: 0} for db in (6, 12)})
REVERB_MODES["zero-predelay"] = {10: 0, 20: 0, 26: 0}
REVERB_MODES["ten-predelay"] = {10: 10, 20: 0, 26: 0}
REVERB_MODES["open-network"] = {3: 0, 5: 0, 15: 0, 20: 0, 26: 0}
REVERB_MODES["open-network-long"] = REVERB_MODES["open-network"]
REVERB_MODES["gate-off-long"] = {15: 0, 20: 0, 26: 0}
REVERB_MODES["gate-hold120"] = {18: 120, 20: 0, 26: 0}
GATE_TIMES = {11: (0, 85, 0), 39: (0, 85, 0), 13: (0, 116, 122), 95: (0, 116, 122),
              12: (84, 8, 123), 25: (84, 8, 123), 82: (84, 8, 123)}
# Compare the untouched gate to its fitted parameters at independent operating points.
GATE_CHECKS = {f"gate-{sound}-v{velocity}{suffix}": (sound, velocity, bool(suffix))
               for sound, velocity in ((191, 48), (142, 80), (1, 112))
               for suffix in ("", "-replay")}
REVERB_MODES.update({mode: {20: 0, 26: 0} for mode in GATE_CHECKS})
REVERB_MODES["gate-times"] = {20: 0, 26: 0}
REVERB_MODES["gate-attack83"] = {17: 83, 20: 0, 26: 0}
REVERB_MODES["gate-threshold40"] = {16: -40, 20: 0, 26: 0}
REVERB_MODES["gate-threshold60"] = {16: -60, 20: 0, 26: 0}
REVERB_MODES["gate-candidate"] = {20: 0, 26: 0}
REVERB_MODES["gate-replay"] = {20: 0, 26: 0}
REVERB_MODES["reverb-on"] = {1: 1, 20: 0, 26: 0}
REVERB_MODES["gate-short"] = {16: -43, 17: 0, 18: 85, 19: 0, 20: 0, 26: 0}
REVERB_MODES["early-minus12"] = {12: -12, 20: 0, 26: 0}
REVERB_MODES["early-minus90"] = {12: -90, 20: 0, 26: 0}
REVERB_MODES.update({f"ungated-minus{db}": {12: -db, 15: 0, 20: 0, 26: 0} for db in (12, 90)})
REVERB_MODES.update({f"network-minus{db}": {7: 45, 8: 60, 9: 70, 12: -db, 13: 5, 14: 2,
                                          15: 0, 20: 0, 26: 0} for db in (12, 90)})
REVERB_MODES.update({f"early-count{n}": {11: n, 12: -12, 20: 0, 26: 0} for n in range(3)})
# Measurement hypotheses for independent replay, ordered by property ID.
# Values are feedback, damping, width, comb count and all-pass count.
NETWORK_PROBES = {
    0: (45, 11, 86, 7, 4), 1: (66, 13, 100, 6, 3), 3: (73, 0, 85, 4, 2),
    5: (50, 0, 100, 2, 4), 8: (77, 18, 100, 3, 4), 10: (45, 96, 69, 8, 3),
    11: (80, 57, 95, 8, 3), 12: (95, 24, 95, 8, 3), 13: (86, 14, 76, 4, 3),
    14: (67, 36, 75, 8, 4), 17: (70, 9, 50, 7, 4), 20: (80, 77, 100, 8, 4),
    25: (95, 24, 95, 8, 3), 27: (71, 63, 50, 8, 2), 30: (48, 54, 100, 8, 0),
    32: (75, 38, 99, 8, 4), 39: (80, 57, 95, 8, 3), 40: (83, 28, 65, 8, 3),
    82: (95, 24, 95, 8, 3), 95: (86, 14, 76, 4, 3), 97: (85, 1, 67, 3, 4),
}
REVERB_MODES["network-replay"] = REVERB_MODES["send"]
REVERB_PAD = DRY_PAD_PROPERTIES | {49: 99}


def gate_properties(program, first_trial=False):
    attack, hold, release = GATE_TIMES[program]
    threshold = -43 if program in (11, 39) else -58
    if program == 82 and not first_trial:
        threshold = -59
    return {17: 83 if attack else 0, 18: hold, 19: release, 16: threshold}


def acquisition(programs, mode):
    """Change a volatile pad after each kit reload. Keep the original program gain."""
    reverb = mode in REVERB_MODES
    modes = REVERB_MODES if reverb else MODES
    if mode not in modes or not programs or list(programs) != sorted(set(programs)):
        raise ValueError("expected an effect mode and increasing program numbers")
    pad = REVERB_PAD if reverb else PAD
    window = 4300 if reverb else 1100
    if mode in ("open-network-long", "gate-off-long"):
        window = 6000
    sound, velocity, replay_gate = GATE_CHECKS.get(mode, (191, 112, False))
    if mode in GATE_CHECKS:
        if list(programs) != sorted(GATE_TIMES):
            raise ValueError("expected all seven gated reference programs")
        window = 1800
    events, meta = plan([(p, "drum", 1) for p in programs], ["reverb"], velocity, 250, window)
    edits = modes[mode]
    if mode == "network-replay" and not set(programs) <= NETWORK_PROBES.keys():
        raise ValueError("no measured network for requested program")
    for row in meta["takes"]:
        properties = edits
        if mode in ("gate-times", "gate-candidate", "gate-replay"):
            if row["program"] not in GATE_TIMES:
                raise ValueError("no measured gate for requested program")
            properties = dict(zip((17, 18, 19), GATE_TIMES[row["program"]], strict=True)) | edits
            if mode in ("gate-candidate", "gate-replay"):
                properties.update(gate_properties(row["program"], mode == "gate-candidate"))
        if mode == "network-replay":
            values = NETWORK_PROBES[row["program"]]
            properties = dict(zip((7, 8, 9, 13, 14), values, strict=True)) | edits
        if replay_gate:
            properties = edits | gate_properties(row["program"])
        row.update(edits=properties, sound=sound)
    strikes = iter(meta["takes"])
    result = []
    for event in events:
        if event[2:] != tuple(property_message({1: 0})):
            result.append(event)
            continue
        for ms, message in ((-240, sound_message("drum", 1, sound)), (-120, property_message(pad)),
                            (0, property_message(next(strikes)["edits"]))):
            result.append((event[0] + round(ms * RATE / 1000), len(message), *message))
    meta.update(profile="effect-parameter-test", effect_properties=edits, pad_properties=pad)
    return result, meta


def load(path, mode):
    manifest = verified_capture(path, "effect-parameter-test")
    folder = path.parents[1]
    if (capture_receipt(folder) != (manifest["source_frame_count"], manifest["jack_period_frames"])
            or json.loads((folder / "preamp.json").read_text()) != manifest["preamp"]):
        raise ValueError("changed recording settings")
    programs = [t["program"] for t in manifest["samples"]]
    events, meta = acquisition(programs, mode)
    recorded = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
    expected = json.loads(json.dumps(meta))
    if recorded != events or json.loads((folder / "capture-plan.json").read_text()) != expected:
        raise ValueError("changed kit probe schedule")
    for take, target in zip(manifest["samples"], expected["takes"], strict=True):
        if any(take[k] != v for k, v in target.items()):
            raise ValueError("changed kit probe strike")
    return manifest


def compare_gate_settings(mode, factory, replay):
    """Pair the same strikes after factory reload and after writing gate properties."""
    from stock_replay import FIELDS, screen_gate_settings

    if mode not in GATE_CHECKS or GATE_CHECKS[mode][2]:
        raise ValueError("expected a factory gate check")
    a = load(factory, mode)
    b = load(replay, mode + "-replay")
    if any(a[k] != b[k] for k in ("preamp", "jack_period_frames")):
        raise ValueError("different gate check capture settings")
    seen = set()
    rows = []
    for first, second in zip(a["samples"], b["samples"], strict=True):
        fields = (*FIELDS, "sound", "channel", "midi_frame", "note_off_frame", "window_frames")
        if any(first[k] != second[k] for k in fields):
            raise ValueError("different gate check targets or timing")
        clips = []
        for path, take in ((factory, first), (replay, second)):
            if take["sha256"] in seen:
                raise ValueError("reused gate check audio")
            seen.add(take["sha256"])
            with wave.open(str(path.parent / take["file"]), "rb") as audio:
                clips.append(audio.readframes(audio.getnframes()))
        row = {k: first[k] for k in fields}
        gate = first["note_off_frame"] - first["midi_frame"]
        rows.append(dict(row, factory_sha256=first["sha256"], replay_sha256=second["sha256"],
                         **screen_gate_settings(*clips, gate)))
    return rows


def match(reference, signal):
    shift, early, late, gain = reference.compare(signal, exhaustive=True)
    return dict(shift=float(shift[0]), early=float(early[0]), gain_db=float(gain[0]),
                late=None if math.isnan(late[0]) else float(late[0]))


def reverb_levels(path, take):
    """Measure the first nine stereo 50 ms blocks relative to the detected attack."""
    from stock_replay import FRAME_WIDTH, aligned, attack_samples

    with wave.open(str(path.parent / take["file"]), "rb") as audio:
        raw = audio.readframes(audio.getnframes())
    _, onset = attack_samples(raw[:RATE // 2 * FRAME_WIDTH])
    width = RATE // 20
    blocks = aligned(raw, 1., onset)[:9 * width].reshape(9, width, 2)
    return 10 * np.log10(np.maximum(np.mean(blocks ** 2, axis=1), 1e-30))


def reverb(send, muted, repeat):
    """Compare late energy against a matched muted attack and a second factory reload."""
    seen = set()
    runs = []
    for path, mode in ((send, "send"), (muted, "muted"), (repeat, "send")):
        manifest = load(path, mode)
        takes = manifest["samples"]
        settings = [t["program"] for t in takes], manifest["preamp"], manifest["jack_period_frames"]
        if not runs:
            baseline = settings
        elif settings != baseline:
            raise ValueError("different programs or recording settings")
        levels = {}
        for take in takes:
            if take["sha256"] in seen:
                raise ValueError("reused hardware strike")
            seen.add(take["sha256"])
            levels[take["program"]] = reverb_levels(path, take)
        runs.append(levels)

    rows = []
    for program in baseline[0]:
        a, b, c = (run[program] for run in runs)
        # The dry source must have finished in both channels before the first measured block.
        if np.any(b[6:] >= -80):
            raise ValueError(f"program {program} still audible with reverb muted")
        rows.append(dict(program=program, muted_attack_dbfs=b[0].tolist(),
                         muted_tail_dbfs=b[6:].tolist(), send_dbfs=a[6:].tolist(),
                         repeat_dbfs=c[6:].tolist(), relative_db=(a[6:] - b[0]).tolist(),
                         repeat_error_db=float(np.max(np.abs(c[6:] - a[6:])))))
    return rows


def group_reverb(profiles):
    """Group similar late levels without identifying a preset from inaudible blocks."""
    groups = {}
    unresolved = []
    for program, (active, relative) in sorted(profiles.items()):
        audible = active >= -80.
        if not audible.any():
            unresolved.append(program)
            continue
        distances = []
        for reference in groups:
            other, comparison = profiles[reference]
            mask = audible | (other >= -80.)
            distances.append((float(np.max(np.abs(relative - comparison)[mask])), reference))
        distance, label = min(distances, default=(math.inf, None))
        if distance > .5:
            label = program
        groups.setdefault(label, []).append(program)
    return dict(groups=groups, unresolved=unresolved)


def reverb_survey(dry, sessions):
    """Normalize each factory send to the matching dry kit on the same capture chain."""
    reference = load(dry, "dry")
    controls = {t["program"]: t for t in reference["samples"]}
    if set(controls) != set(range(100)):
        raise ValueError("expected dry reference for all 100 programs")
    seen = {t["sha256"] for t in controls.values()}
    if len(seen) != 100:
        raise ValueError("reused dry reference")
    rows = []
    profiles = {}
    for path in sessions:
        manifest = load(path, "send")
        if any(manifest[k] != reference[k] for k in ("preamp", "jack_period_frames")):
            raise ValueError("different recording settings")
        for take in manifest["samples"]:
            program = take["program"]
            if program in profiles or take["sha256"] in seen:
                raise ValueError("duplicate program or reused hardware strike")
            seen.add(take["sha256"])
            control = controls[program]
            baseline = reverb_levels(dry, control)
            if np.any(baseline[6:] >= -80):
                raise ValueError(f"dry reference still audible in program {program}")
            response = reverb_levels(path, take)
            active = response[6:]
            relative = active - baseline[0]
            profiles[program] = active, relative
            rows.append(dict(program=program, send_sha256=take["sha256"], dry_sha256=control["sha256"],
                             early_change_db=(response[:6] - baseline[:6]).tolist(),
                             send_dbfs=active.tolist(), relative_db=relative.tolist(),
                             dry_attack_dbfs=baseline[0].tolist(), dry_tail_dbfs=baseline[6:].tolist()))
    if set(profiles) != set(controls):
        raise ValueError("missing factory send")
    return dict(**group_reverb(profiles), rows=sorted(rows, key=lambda r: r["program"]))


def reverb_sessions(sessions):
    """Index independent strikes on a common recording chain by program."""
    seen = set()
    runs = []
    settings = None
    for paths, mode in sessions:
        run = {}
        for path in paths:
            manifest = load(path, mode)
            chain = manifest["preamp"], manifest["jack_period_frames"]
            if settings is None:
                settings = chain
            elif chain != settings:
                raise ValueError("different recording settings")
            for take in manifest["samples"]:
                program = take["program"]
                if program in run or take["sha256"] in seen:
                    raise ValueError("duplicate program or reused hardware strike")
                seen.add(take["sha256"])
                run[program] = path, take
        runs.append(run)
    return runs


def reverb_inputs(dry, factory, minus6, minus12):
    """Check the input-level transfer before inferring a factory setting."""
    runs = reverb_sessions([([dry], "dry"), (factory, "send"),
                            (minus6, "send-minus6"), (minus12, "send-minus12")])
    baseline, original, high, low = runs
    if not high or high.keys() != low.keys() or not high.keys() <= original.keys() & baseline.keys():
        raise ValueError("missing matched reverb probe")
    return [input_response(p, *(reverb_levels(*run[p]) for run in runs)) for p in sorted(high)]


def input_response(program, dry, factory, high, low):
    """Require the expected 6 dB step and agreement on both stereo channels."""
    quietest = np.minimum(np.minimum(factory, high), low)
    mask = ((quietest >= -80.) & (quietest >= dry + 15.)).all(axis=1)
    # Prefer the survey interval. Use 150–300 ms only for short responses.
    mask[:3] = False
    if mask[6:].any():
        mask[:6] = False
    row = dict(program=program, block_ms=(50 * np.flatnonzero(mask)).tolist(),
               candidate_db=None, dry_dbfs=dry.tolist(),
               factory_dbfs=factory.tolist(), minus6_dbfs=high.tolist(), minus12_dbfs=low.tolist())
    if not mask.any():
        return row
    offsets = np.stack([factory[mask] - high[mask] - 6., factory[mask] - low[mask] - 12.])
    candidate = round(float(np.median(offsets)))
    step_error = float(np.max(np.abs(high[mask] - low[mask] - 6.)))
    error = float(np.max(np.abs(offsets - candidate)))
    row.update(step_error_db=step_error, fit_error_db=error)
    if step_error < .5 and error < .5 and -90 <= candidate <= 0:
        row["candidate_db"] = candidate
    return row


def cluster(clips):
    """Find candidate EQ families from shape, ignoring kit master gain."""
    refs = {p: ReferenceAudio([clips[p]]) for p in (42, 45, 63) if p in clips}
    assignments = {}
    for p in sorted(clips):
        if p in refs:
            assignments[p] = p
            continue
        scores = {i: match(ref, clips[p]) for i, ref in refs.items()}
        candidates = [(min(r["early"], r["late"]), i) for i, r in scores.items() if r["late"] is not None]
        best, label = max(candidates, default=(-1, None))
        if best < .998:
            label = p
            refs[p] = ReferenceAudio([clips[p]])
        assignments[p] = label
    return assignments


def compare(eq, chain, dry):
    clips = {}
    seen = set()
    for mode, path in (("eq", eq), ("chain", chain), ("dry", dry)):
        manifest = load(path, mode)
        rows = manifest["samples"]
        targets = [t["program"] for t in rows]
        settings = targets, manifest["preamp"], manifest["jack_period_frames"]
        if mode == "eq":
            baseline = settings
        elif settings != baseline:
            raise ValueError("different programs or recording settings")
        clips[mode] = {}
        for t in rows:
            if t["sha256"] in seen:
                raise ValueError("reused hardware strike")
            seen.add(t["sha256"])
            clips[mode][t["program"]] = load_attack(path, t)[0]
    # Keep correlations and gain separate. The kit master level survives a pad edit.
    refs = {p: ReferenceAudio([clips["eq"][p]]) for p in targets}
    control = ReferenceAudio([clips["dry"][targets[0]]])
    labels = cluster(clips["eq"])
    return [dict(program=p, eq_reference=labels[p], dry=match(control, clips["dry"][p]),
                 eq=match(ReferenceAudio([clips["dry"][p]]), clips["eq"][p]),
                 compressor=match(refs[p], clips["chain"][p]),
                 references={i: match(refs[i], clips["eq"][p]) for i in (42, 45, 63) if i in refs})
            for p in targets]


def isolate(active, neutral, band):
    """Compare matched transfers before and after clearing a single EQ gain."""
    if band not in BANDS:
        raise ValueError("unknown EQ band")
    original = load(active, "eq")
    edited = load(neutral, f"flat{band}")
    for field in ("preamp", "jack_period_frames"):
        if original[field] != edited[field]:
            raise ValueError("different capture settings")
    result = []
    seen = set()
    for a, b in zip(original["samples"], edited["samples"], strict=True):
        if a["program"] != b["program"]:
            raise ValueError("inconsistent kit order")
        for take in (a, b):
            if take["sha256"] in seen:
                raise ValueError("reused hardware strike")
            seen.add(take["sha256"])
        result.append(dict(program=a["program"], band=band,
                           **estimate(power(active, a, frames=RATE), power(neutral, b, frames=RATE), band)))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("plan")
    capture.add_argument("output", type=Path)
    capture.add_argument("mode", choices=MODES | REVERB_MODES)
    capture.add_argument("--program", type=int, action="append")
    gates = commands.add_parser("compare-gate")
    gates.add_argument("mode", choices=[mode for mode, (_, _, replay) in GATE_CHECKS.items() if not replay])
    gates.add_argument("factory", type=Path)
    gates.add_argument("replay", type=Path)
    check = commands.add_parser("compare")
    for name in ("eq", "chain", "dry"):
        check.add_argument(name, type=Path)
    hall = commands.add_parser("reverb")
    for name in ("send", "muted", "repeat"):
        hall.add_argument(name, type=Path)
    survey = commands.add_parser("survey")
    survey.add_argument("dry", type=Path)
    survey.add_argument("sessions", type=Path, nargs="+")
    inputs = commands.add_parser("inputs")
    inputs.add_argument("dry", type=Path)
    for name in ("factory", "minus6", "minus12"):
        inputs.add_argument("--" + name, type=Path, nargs="+", required=True)
    probe = commands.add_parser("isolate")
    probe.add_argument("active", type=Path)
    probe.add_argument("neutral", type=Path)
    probe.add_argument("band", type=int, choices=BANDS)
    args = parser.parse_args()
    if args.command == "plan":
        default = sorted(NETWORK_PROBES) if args.mode in ("network-replay", "open-network-long") else range(100)
        if args.mode in GATE_CHECKS or args.mode in (
                "gate-times", "gate-hold120", "gate-threshold40", "gate-threshold60", "gate-candidate", "gate-replay"):
            default = sorted(GATE_TIMES)
        elif args.mode == "gate-attack83":
            default = [12, 25, 82]
        events, meta = acquisition(args.program or default, args.mode)
        write_plan(args.output, events, meta, 10, 0, meta["program_change_channels"])
    elif args.command == "compare-gate":
        print(json.dumps(compare_gate_settings(args.mode, args.factory, args.replay), indent=2, allow_nan=False))
    elif args.command == "inputs":
        print(json.dumps(reverb_inputs(args.dry, args.factory, args.minus6, args.minus12), indent=2, allow_nan=False))
    elif args.command == "survey":
        print(json.dumps(reverb_survey(args.dry, args.sessions), indent=2, allow_nan=False))
    elif args.command == "reverb":
        print(json.dumps(reverb(args.send, args.muted, args.repeat), indent=2, allow_nan=False))
    elif args.command == "isolate":
        print(json.dumps(isolate(args.active, args.neutral, args.band), indent=2, allow_nan=False))
    else:
        print(json.dumps(compare(args.eq, args.chain, args.dry), indent=2, allow_nan=False))
