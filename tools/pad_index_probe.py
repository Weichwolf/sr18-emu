# SPDX-License-Identifier: GPL-3.0-only
"""Compare factory pads with temporary sound substitutions in the same kit."""

import argparse
from collections import defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
import wave

from capture_audio import PRE_ROLL, file_hash, validate_manifest
from preset_capture import PAD_NOTES, VELOCITIES, acquisition
from sample_capture import RATE, sound_message


def attack_candidates(takes, minimum=0.995, *, intersect=False, unique_at=None):
    """Suggest a single substitution compatible with every standard velocity and repeat."""
    if not 0 < minimum <= 1:
        raise ValueError("invalid attack correlation threshold")
    if unique_at is not None and (not intersect or unique_at not in VELOCITIES):
        raise ValueError("a distinguishing velocity requires intersection at 48, 80 or 112")
    groups = defaultdict(list)
    for take in takes:
        if take["layer"] in PAD_NOTES and take["velocity"] in VELOCITIES:
            groups[take["program"], take["layer"], take["pad"]].append(take)

    candidates = {}
    for key, rows in groups.items():
        if {row["velocity"] for row in rows} != set(VELOCITIES):
            continue
        matches = []
        rejected = set()
        for row in rows:
            if intersect:
                scores = row.get("attack_scores", [])
                distinct = {r["index"] for r in scores}
                if (not row["usable"] or len(distinct) < 2 or len(distinct) != len(scores)
                        or len(scores) != row.get("reference_indices_compared")
                        or any(not -1 <= r["attack_correlation"] <= 1 for r in scores)):
                    break
                matches.append({r["index"] for r in scores if r["attack_correlation"] >= minimum})
                if row["velocity"] == unique_at and len(matches[-1]) != 1:
                    break
                rejected.update(distinct - matches[-1])
                continue
            leaders = row.get("attack_leaders", [])
            if not row["usable"] or len(leaders) != 2:
                break
            first, second = leaders
            if (first["index"] == second["index"]
                    or not -1 <= second["attack_correlation"] < minimum <= first["attack_correlation"] <= 1):
                break
            matches.append({first["index"]})
        else:
            indices = set.intersection(*matches)
            # An absent reference cannot rule out a rival seen at another velocity.
            if intersect and set.union(*matches) - rejected != indices:
                continue
            if len(indices) == 1:
                candidates[key] = indices.pop()
    return candidates


def plan(candidates, velocity=112, gate_ms=350, window_ms=1200):
    """Play each pad twice, changing only its sound index before the second strike."""
    if not candidates or type(velocity) is not int or not 1 <= velocity <= 127:
        raise ValueError("expected pads and a MIDI velocity")
    if type(gate_ms) is not int or gate_ms < 126 or type(window_ms) is not int:
        raise ValueError("hold the note through both 60 ms windows and the 6 ms alignment margin")
    targets = set()
    for (program, layer, pad), index in candidates.items():
        if (type(program) is not int or not 0 <= program < 100 or layer not in PAD_NOTES
                or type(pad) is not int or not 1 <= pad <= 12 or type(index) is not int or not 1 <= index <= 583):
            raise ValueError("invalid factory pad or drum sound")
        targets.add((program, layer, pad, PAD_NOTES[layer][pad - 1], velocity))
    original, meta = acquisition(sorted({p for p, _, _ in candidates}), {"drum": 10, "percussion": 10},
                                 range(1, 13), [], [velocity], 2, window_ms, 650, 0, ["drum", "percussion"],
                                 bypass_effects=True, pad_gate_ms=gate_ms, mapped=targets)
    events = []
    offset = 0
    cursor = 0
    for take in meta["takes"]:
        start = take["midi_frame"]
        while original[cursor][0] < start:
            frame, *data = original[cursor]
            events.append((frame + offset, *data))
            cursor += 1
        if take["repeat"] == 2:
            layer, pad = take["layer"], take["pad"]
            index = candidates[take["program"], layer, pad]
            message = sound_message(layer, pad, index)
            events.append((start + offset, len(message), *message))
            offset += RATE // 4
            take["requested_multisample_index"] = index
        take["midi_frame"] += offset
        take["note_off_frame"] += offset
    events.extend((frame + offset, *data) for frame, *data in original[cursor:])
    meta.update(profile="preset-index-test", seconds=meta["seconds"] + (offset + RATE - 1) // RATE)
    return events, meta


def verify_schedule(samples, events):
    """Require the entire bypass, kit, strike, sound and restoration sequence."""
    if not samples:
        raise ValueError("empty pad index test")
    first = samples[0]
    gate = first["note_off_frame"] - first["midi_frame"]
    candidates = {(s["program"], s["layer"], s["pad"]): s["requested_multisample_index"]
                  for s in samples if "requested_multisample_index" in s}
    expected, meta = plan(candidates, first["velocity"], round(gate * 1000 / RATE),
                          round(first["window_frames"] * 1000 / RATE))
    if expected != events or len(samples) != len(meta["takes"]):
        raise ValueError("pad test differs from the expected MIDI schedule")
    for row, take in zip(samples, meta["takes"], strict=True):
        if (any(row.get(k) != v for k, v in take.items())
                or ("requested_multisample_index" in row) != (take["repeat"] == 2)):
            raise ValueError("pad test strike does not match its MIDI events")


def verified_capture(path, profile, *, require_usable=True):
    """Validate the capture and the origin of every extracted strike."""
    manifest = json.loads(path.read_text())
    validate_manifest(path, manifest)
    folder = path.parents[1]
    if manifest["profile"] != profile:
        raise ValueError(f"expected a {profile} capture")
    for name, field in (("events.txt", "events"), ("capture-plan.json", "plan"), ("octa-5-6-raw.wav", "capture")):
        if file_hash(folder / name) != manifest[field + "_sha256"]:
            raise ValueError(f"changed capture evidence in {name}")
    rows = manifest["samples"]
    with wave.open(str(folder / "octa-5-6-raw.wav"), "rb") as raw:
        for row in rows:
            if (require_usable and not row["usable"]) or file_hash(path.parent / row["file"]) != row["sha256"]:
                raise ValueError("incomplete or changed index test strike")
            raw.setpos(row["midi_frame"] - PRE_ROLL)
            frames = row["window_frames"] + PRE_ROLL
            with wave.open(str(path.parent / row["file"]), "rb") as clip:
                if clip.getnframes() != frames or clip.readframes(frames) != raw.readframes(frames):
                    raise ValueError("extracted strike differs from the original capture")
    return manifest


def verified_probe(path):
    manifest = verified_capture(path, "preset-index-test")
    schedule = path.parents[1] / "events.txt"
    verify_schedule(manifest["samples"], [tuple(map(int, line.split())) for line in schedule.read_text().splitlines()])
    return manifest


def indexed_attacks(path, velocity, preamp):
    """Collect repeated dry strikes at the exact velocity of a substitution test."""
    from bass_velocity import indexed_events
    from match_preset_audio import ReferenceAudio, load_attack, matching_blocker
    from sample_capture import DRY_EFFECT_PROPERTIES, dry_pad_properties, property_message

    manifest = verified_capture(path, "dry")
    if manifest["preamp"] != preamp:
        raise ValueError("expected dry references with the same preamps")
    schedule = path.parents[1] / "events.txt"
    events = indexed_events(schedule)
    rows, audio = [], []
    for take in manifest["samples"]:
        if take["velocity"] != velocity:
            continue
        if take["layer"] != "drum" or matching_blocker(take) or not take["usable"]:
            raise ValueError("expected usable dry drum strikes")
        index = take["requested_multisample_index"]
        controls = [sound_message("drum", take["pad"], index), property_message(dry_pad_properties("drum")),
                    property_message(DRY_EFFECT_PROPERTIES)]
        channel, note = take["channel"] - 1, take["note"]
        on = take["midi_frame"], bytes((0x90 + channel, note, velocity))
        off = take["note_off_frame"], bytes((0x80 + channel, note, 0))
        if events.get(on) != controls or events.get(off) != controls:
            raise ValueError("wrong index or controls in dry schedule")
        rows.append((index, take["sha256"]))
        audio.append(load_attack(path, take)[0])
    if len({index for index, _ in rows}) < 2 or len({digest for _, digest in rows}) != len(rows):
        raise ValueError("expected distinct dry recordings of at least two indices")
    return rows, ReferenceAudio(audio)


def identify_attack(rows, correlations, minimum=0.995):
    """Require every repeat of one index to pass and every rival to fall below threshold."""
    if not 0 < minimum <= 1:
        raise ValueError("invalid attack correlation threshold")
    groups = defaultdict(list)
    for (index, digest), score in zip(rows, correlations, strict=True):
        if not -1 <= score <= 1:
            raise ValueError("invalid attack correlation")
        groups[index].append(dict(sha256=digest, correlation=float(score)))
    leaders = [i for i, hits in groups.items() if any(h["correlation"] >= minimum for h in hits)]
    winner = None
    if len(leaders) == 1 and len(groups) >= 2 and all(len(hits) >= 2 for hits in groups.values()):
        if all(hit["correlation"] >= minimum for hit in groups[leaders[0]]):
            winner = leaders[0]
    return dict(index=winner, references=dict(groups))


def compare(path, dry=None, *, shared_onset=False):
    """Measure paired attacks and report inaudible second windows explicitly."""
    return paired_scores(path, verified_probe(path), dry, shared_onset=shared_onset)


def paired_scores(path, manifest, dry=None, *, shared_onset=False):
    from match_preset_audio import ReferenceAudio, load_attack, paired_attacks

    rows = manifest["samples"]
    pools = {}
    results = []
    for original, edited in zip(rows[::2], rows[1::2], strict=True):
        if shared_onset:
            source, other, onsets = paired_attacks(path, original, edited)
        else:
            source, _ = load_attack(path, original)
            other, _ = load_attack(path, edited)
        # A pitched attack can peak on a different cycle at whole-frame resolution.
        shift, early, late, gain = ReferenceAudio([source]).compare(other, exhaustive=True)
        results.append(dict(program=original["program"], layer=original["layer"], pad=original["pad"],
                            velocity=original["velocity"], index=edited["requested_multisample_index"],
                            original_sha256=original["sha256"], edited_sha256=edited["sha256"],
                            shift_frames=float(shift[0]), attack=float(early[0]), gain_db=float(gain[0]),
                            second=None if math.isnan(late[0]) else float(late[0])))
        if shared_onset:
            results[-1]["detected_onsets"] = onsets
            results[-1]["window_onset"] = min(onsets)
        if dry is not None:
            velocity = original["velocity"]
            if velocity not in pools:
                pools[velocity] = indexed_attacks(dry, velocity, manifest["preamp"])
            references, pool = pools[velocity]
            if shared_onset:
                # The indexed references were recorded in separate sessions.
                source, _ = load_attack(path, original)
                other, _ = load_attack(path, edited)
            for label, clip in (("factory", source), ("replacement", other)):
                scores = pool.compare(clip, fractional=True)[1]
                results[-1][label] = identify_attack(references, scores)
            result = results[-1]
            result["identified_index"] = (result["factory"]["index"]
                                          if result["replacement"]["index"] == result["index"] else None)
    return results


def corroborate_index(candidates, probes):
    """Check a unique gain candidate against paired strikes at all three velocities."""
    if len(candidates) != 1 or not probes:
        return None
    index, = candidates
    pads = {(p["program"], p["layer"], p["pad"]) for p in probes}
    if len(pads) != 1 or {p["velocity"] for p in probes} != set(VELOCITIES):
        return None
    hashes = {p[field] for p in probes for field in ("original_sha256", "edited_sha256")}
    if len(hashes) != 2 * len(probes):
        return None
    if all(p["index"] == index and 0.995 <= p["attack"] <= 1
           and abs(p["gain_db"]) <= 0.05 for p in probes):
        return index
    return None


def corroborate_runs(paths, *, shared_onset=False):
    """Check repeatability of one proposed index per pad. Does not exclude rivals."""
    groups = defaultdict(list)
    seen = set()
    for path in paths:
        manifest = verified_probe(path)
        if not groups:
            preamp = manifest["preamp"]
        elif manifest["preamp"] != preamp:
            raise ValueError("different substitution preamps")
        for probe in paired_scores(path, manifest, shared_onset=shared_onset):
            for field in ("original_sha256", "edited_sha256"):
                digest = probe[field]
                if digest in seen:
                    raise ValueError("reused strike across comparisons")
                seen.add(digest)
            groups[probe["program"], probe["layer"], probe["pad"]].append(probe)
    if not groups:
        raise ValueError("empty substitution set")
    results = []
    for (program, layer, pad), probes in sorted(groups.items()):
        candidates = {p["index"] for p in probes}
        if len(candidates) != 1:
            raise ValueError("multiple substitutions for a pad, use resolve-grid for rivals")
        if {p["velocity"] for p in probes} != set(VELOCITIES):
            raise ValueError(f"expected velocities 48, 80 and 112 for {program} {layer} {pad}")
        results.append(dict(program=program, layer=layer, pad=pad,
                            index=corroborate_index(candidates, probes), probes=probes))
    return results


def gain_winner(probes, repeat_attack, repeat_gain_db):
    """Separate two correlated attacks when only one preserves the factory gain."""
    if len(probes) != 2 or len({p["index"] for p in probes}) != 2:
        raise ValueError("expected two different substitutions")
    if len({p[field] for p in probes for field in ("original_sha256", "edited_sha256")}) != 4:
        raise ValueError("expected four independent recordings")
    if not 0.995 <= repeat_attack <= 1 or not abs(repeat_gain_db) <= 0.05:
        return None
    if any(not 0.995 <= p["attack"] <= 1 or not math.isfinite(p["gain_db"]) for p in probes):
        return None
    best, rival = sorted(probes, key=lambda p: abs(p["gain_db"]))
    if abs(best["gain_db"]) <= 0.05 and abs(rival["gain_db"]) >= 0.5:
        return best["index"]
    return None


def substitution_evidence(paths):
    """Load each run once and check all pairs of unedited factory strikes."""
    from match_preset_audio import ReferenceAudio, load_attack

    if len(paths) < 2:
        raise ValueError("expected at least two substitution runs")
    runs = []
    for path in paths:
        manifest = verified_probe(path)
        if not runs:
            preamp = manifest["preamp"]
        elif manifest["preamp"] != preamp:
            raise ValueError("different substitution preamps")
        rows = {}
        for original, result in zip(manifest["samples"][::2], paired_scores(path, manifest), strict=True):
            key = tuple(result[field] for field in ("program", "layer", "pad", "velocity"))
            if key in rows:
                raise ValueError("duplicate factory strike")
            rows[key] = original, result, load_attack(path, original)[0]
        if runs and rows.keys() != runs[0].keys():
            raise ValueError("different pads or velocities in substitution runs")
        runs.append(rows)

    for key in runs[0]:
        strikes = [run[key] for run in runs]
        probes = [result for _, result, _ in strikes]
        if len({p["index"] for p in probes}) != len(paths):
            raise ValueError("expected different substitutions")
        if len({p[k] for p in probes for k in ("original_sha256", "edited_sha256")}) != 2 * len(paths):
            raise ValueError("expected independent recordings")
        repeats = []
        for (original, x, a), (repeat, y, b) in combinations(strikes, 2):
            if any(original[k] != repeat[k] for k in ("channel", "note", "window_frames")):
                raise ValueError("inconsistent pad recording setup")
            if original["note_off_frame"] - original["midi_frame"] != repeat["note_off_frame"] - repeat["midi_frame"]:
                raise ValueError("different substitution gates")
            _, attack, _, gain = ReferenceAudio([a]).compare(b, exhaustive=True)
            repeats.append(dict(indices=[x["index"], y["index"]], attack=float(attack[0]), gain_db=float(gain[0])))
        yield key, probes, repeats


def resolve_gain(first, second):
    """Compare two substitution runs, checking repeatability of the unedited strikes."""
    results = []
    for (program, layer, pad, velocity), probes, (repeat,) in substitution_evidence([first, second]):
        corr, db = repeat["attack"], repeat["gain_db"]
        results.append(dict(program=program, layer=layer, pad=pad, velocity=velocity,
                            repeat_attack=corr, repeat_gain_db=db, probes=probes,
                            index=gain_winner(probes, corr, db)))
    return results


def resolve_attacks(paths):
    """Require a unique waveform match among all same-kit substitutions."""
    results = []
    for (program, layer, pad, velocity), probes, repeats in substitution_evidence(paths):
        consistent = all(0.995 <= r["attack"] <= 1 and abs(r["gain_db"]) <= 0.05 for r in repeats)
        matches = [p for p in probes if 0.995 <= p["attack"] <= 1 and abs(p["gain_db"]) <= 0.05]
        winner = None
        if consistent and len(matches) == 1 and all(
                p == matches[0] or -1 <= p["attack"] <= 0.98 for p in probes):
            winner = matches[0]["index"]
        results.append(dict(program=program, layer=layer, pad=pad, velocity=velocity,
                            probes=probes, repeats=repeats, index=winner))
    return results


def grid_winner(rows):
    """Require repeatable originals and a single match across a complete candidate grid."""
    velocities = {row["velocity"] for row in rows}
    if len(velocities) != len(rows) or not set(VELOCITIES) <= velocities:
        raise ValueError("expected one comparison at each standard velocity")
    candidates = {p["index"] for p in rows[0]["probes"]}
    if len(candidates) < 2:
        raise ValueError("expected at least two candidate indices")

    def matches(hit):
        return .995 <= hit["attack"] <= 1 and abs(hit["gain_db"]) <= .05

    def separated(hit):
        return (-1 <= hit["attack"] <= .98 or
                (.995 <= hit["attack"] <= 1 and .5 <= abs(hit["gain_db"]) < math.inf))

    expected_pairs = {frozenset(pair) for pair in combinations(candidates, 2)}
    possible = candidates.copy()
    excluded = set()
    for row in rows:
        probes = row["probes"]
        if len(probes) != len(candidates) or {p["index"] for p in probes} != candidates:
            raise ValueError("different sound candidates across velocities")
        repeats = row["repeats"]
        if len(repeats) != len(expected_pairs) or {frozenset(r["indices"]) for r in repeats} != expected_pairs:
            raise ValueError("incomplete original repeat comparisons")
        if not all(matches(r) for r in repeats):
            possible.clear()
        possible &= {p["index"] for p in probes if matches(p)}
        excluded.update(p["index"] for p in probes if separated(p))
    if len(possible) == 1 and candidates - possible == excluded:
        return next(iter(possible))
    return None


def resolve_grid(groups):
    """Check one set of substitution manifests per velocity, without reusing strikes."""
    by_pad = defaultdict(list)
    seen = set()
    for paths in groups:
        rows = resolve_attacks(paths)
        keys = {(r["program"], r["layer"], r["pad"]) for r in rows}
        if by_pad and keys != by_pad.keys():
            raise ValueError("different pads across velocities")
        for row in rows:
            for probe in row["probes"]:
                for field in ("original_sha256", "edited_sha256"):
                    digest = probe[field]
                    if digest in seen:
                        raise ValueError("reused strike across comparisons")
                    seen.add(digest)
            key = row["program"], row["layer"], row["pad"]
            by_pad[key].append(row)
    if not by_pad:
        raise ValueError("empty comparison grid")
    return [dict(program=p, layer=layer, pad=pad, index=grid_winner(rows), comparisons=rows)
            for (p, layer, pad), rows in sorted(by_pad.items())]


def main():
    from sample_capture import write_plan

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("plan")
    create.add_argument("output", type=Path)
    inputs = create.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--pad", action="append", nargs=4, metavar=("PROGRAM", "LAYER", "PAD", "INDEX"))
    inputs.add_argument("--attacks", type=Path, help="Dry factory report from match_preset_audio.py --attack-leaders")
    create.add_argument("--intersect", action="store_true",
                        help="Require a unique index across all velocities in an --all-attacks report")
    create.add_argument("--unique-at-probe", action="store_true",
                        help="With --intersect, require a single match on every repeat at --velocity")
    create.add_argument("--velocity", type=int, default=112)
    create.add_argument("--gate-ms", type=int, default=350)
    create.add_argument("--window-ms", type=int, default=1200)
    check = commands.add_parser("compare")
    check.add_argument("manifest", type=Path)
    check.add_argument("--shared-onset", action="store_true",
                       help="Place both attack windows at the earlier MIDI-relative crossing in each pair")
    check.add_argument("--dry", type=Path, help="Compare both strikes against repeated indexed dry recordings")
    single = commands.add_parser("corroborate", help="Check one proposed sound per pad at all standard velocities")
    single.add_argument("manifests", type=Path, nargs="+")
    single.add_argument("--shared-onset", action="store_true", help="Use the earlier onset for each pair")
    resolve = commands.add_parser("resolve-gain", help="Compare two candidate indices on the same factory pads")
    resolve.add_argument("first", type=Path)
    resolve.add_argument("second", type=Path)
    attacks = commands.add_parser("resolve-attacks", help="Distinguish two or more waveform candidates")
    attacks.add_argument("manifests", type=Path, nargs="+")
    grid = commands.add_parser("resolve-grid", help="Distinguish candidates by waveform or gain across velocities")
    grid.add_argument("--runs", action="append", required=True, type=Path, nargs="+", metavar="MANIFEST",
                      help="All rival substitutions for one velocity. Repeat for 48, 80, 112 and any extra velocities.")
    args = parser.parse_args()
    try:
        if args.command == "corroborate":
            print(json.dumps(corroborate_runs(args.manifests, shared_onset=args.shared_onset),
                             indent=2, allow_nan=False))
        elif args.command == "resolve-grid":
            print(json.dumps(resolve_grid(args.runs), indent=2, allow_nan=False))
        elif args.command == "resolve-attacks":
            print(json.dumps(resolve_attacks(args.manifests), indent=2, allow_nan=False))
        elif args.command == "resolve-gain":
            print(json.dumps(resolve_gain(args.first, args.second), indent=2, allow_nan=False))
        elif args.command == "compare":
            scores = compare(args.manifest, args.dry, shared_onset=args.shared_onset)
            print(json.dumps(scores, indent=2, allow_nan=False))
        else:
            if args.attacks:
                report = json.loads(args.attacks.read_text())
                if report["reference_profile"] != "dry":
                    parser.error("expected an indexed dry corpus comparison")
                choices = attack_candidates(report["takes"], intersect=args.intersect,
                                            unique_at=args.velocity if args.unique_at_probe else None)
            else:
                if args.intersect or args.unique_at_probe:
                    parser.error("attack screening requires --attacks")
                choices = {(int(p), layer, int(pad)): int(index) for p, layer, pad, index in args.pad}
                if len(choices) != len(args.pad):
                    parser.error("duplicate factory pad")
            events, meta = plan(choices, args.velocity, args.gate_ms, args.window_ms)
            write_plan(args.output, events, meta, 10, 0, meta["program_change_channels"])
    except (OSError, KeyError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
