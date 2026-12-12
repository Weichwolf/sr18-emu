#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fit SR-18 kit layer levels to the dry hardware comparisons."""

import argparse
from collections import defaultdict
from functools import cache
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
from struct import Struct

from firmware import IGNORE, ZERO_FILL, parse_loader

LEVEL_TABLE_ADDRESS = 0x42D450
LEVEL_WORDS = Struct("<201h")
MINIMUM_CORRELATION = 0.998


def level_table(stream):
    end = LEVEL_TABLE_ADDRESS + LEVEL_WORDS.size
    for block in reversed(parse_loader(stream)):
        if block.address <= LEVEL_TABLE_ADDRESS and end <= block.address + block.size:
            if block.flags & (IGNORE | ZERO_FILL):
                raise ValueError("expected an initialized v1.02 level table")
            offset = block.payload_offset + LEVEL_TABLE_ADDRESS - block.address
            words = LEVEL_WORDS.unpack_from(stream, offset)
            gains = [2 * words[0], *(2 * words[2 * (level + 1)] for level in range(1, 100))]
            if gains[0] != 0 or gains[-1] != 32766 or any(a >= b for a, b in zip(gains, gains[1:])):
                raise ValueError("unexpected v1.02 level table")
            return gains
    raise ValueError("v1.02 level table is absent from the loader")


@cache
def indexed_recordings(manifest_path):
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if manifest["profile"] != "dry":
        raise ValueError(f"expected a dry reference manifest in {manifest_path}")
    return {row["sha256"]: row for row in manifest["samples"]}


def layer_measurements(matches, tolerance):
    assigned = {(row["program"], row["layer"], row["pad"]): set(row["consistent_indices"]) for row in matches["pads"]}
    observations = defaultdict(lambda: defaultdict(list))
    for row in matches["takes"]:
        target = row["program"], row["layer"]
        indices = assigned.get((*target, row["pad"]), set())
        candidates = [c for c in row["candidates"] if c["index"] in indices
                      and c["score"] >= MINIMUM_CORRELATION and c["observation_over_reference_db"] is not None]
        if not candidates:
            continue
        origins = set()
        gains = []
        for candidate in candidates:
            archived = indexed_recordings(candidate["manifest"])[candidate["sha256"]]
            origins.add((archived["kit"], archived["layer"]))
            gains.append(candidate["observation_over_reference_db"])
        # Similar waveforms can have different gains or come from different mixers.
        if len(origins) != 1 or max(gains) - min(gains) > tolerance:
            continue
        origin, = origins
        observations[origin][target].append({"note": row["note"], "velocity": row["velocity"],
                                              "take_sha256": row["sha256"], "gain_db": median(gains)})
    return observations


def fit_levels(gains, measurements, tolerance):
    db = {i: 20 * math.log10(value) for i, value in enumerate(gains) if value > 0}
    tables = []
    for reference, reference_db in db.items():
        levels = []
        for target, offset in measurements.items():
            allowed = [level for level, value in db.items() if abs(value - reference_db - offset) <= tolerance]
            if not allowed:
                break
            levels.append({"program": target[0], "layer": target[1], "levels": allowed})
        else:
            tables.append({"reference_level": reference, "program_levels": levels})
    return tables


def gain_compatible_assignments(gains, matches, sources, tolerance):
    expected = defaultdict(set)
    for source in sources:
        origin = source["reference_program"], source["reference_layer"]
        for table in source["tables"]:
            for row in table["program_levels"]:
                offsets = expected[*origin, row["program"], row["layer"]]
                offsets.update(20 * math.log10(gains[level] / gains[table["reference_level"]])
                               for level in row["levels"])

    remaining = {(p["program"], p["layer"], p["pad"]): set(p["consistent_indices"]) for p in matches["pads"]}
    for take in matches["takes"]:
        target = take["program"], take["layer"], take["pad"]
        indices = remaining[target]
        for candidate in take["candidates"]:
            index = candidate["index"]
            measured = candidate["observation_over_reference_db"]
            if index not in indices or measured is None:
                continue
            archive = indexed_recordings(candidate["manifest"])[candidate["sha256"]]
            offsets = expected.get((archive["kit"], archive["layer"], *target[:2]))
            if offsets and all(abs(offset - measured) > tolerance for offset in offsets):
                indices.remove(index)
    return [{"program": target[0], "layer": target[1], "pad": target[2], "gain_compatible_indices": sorted(indices)}
            for target, indices in remaining.items()]


def bass_estimates(gains, sources, assignments, reference_level):
    """Estimate header levels from kit 00, retaining the signed gain still required."""
    if not 1 <= reference_level < len(gains):
        raise ValueError("expected a nonzero bass reference level in the firmware table")
    offsets = {level: 20 * math.log10(value / gains[reference_level])
               for level, value in enumerate(gains) if value > 0}
    indices = {row["program"]: row["gain_compatible_indices"][0] for row in assignments
               if row["layer"] == "bass" and len(row["gain_compatible_indices"]) == 1}
    estimates = []
    for source in sources:
        if (source["reference_program"], source["reference_layer"]) != (0, "bass"):
            continue
        for row in source["measured"]:
            program = row["program"]
            if row["layer"] != "bass" or program not in indices:
                continue
            gain = row["median_gain_db"]
            level = min(offsets, key=lambda value: abs(offsets[value] - gain))
            estimates.append({"program": program, "index": indices[program], "drum_bass_level": level,
                              "residual_db": gain - offsets[level]})
    return {"reference_level": reference_level, "programs": estimates}


def analyze(stream, matches, tolerance):
    gains = level_table(stream)
    sources = []
    for origin, groups in sorted(layer_measurements(matches, tolerance).items()):
        medians = {target: median(row["gain_db"] for row in rows) for target, rows in sorted(groups.items())}
        sources.append({"reference_program": origin[0], "reference_layer": origin[1],
                        "measured": [{"program": target[0], "layer": target[1], "median_gain_db": value,
                                      "takes": groups[target]} for target, value in medians.items()],
                        "tables": fit_levels(gains, medians, tolerance)})
    assignment_tolerance = 2 * tolerance
    return {"firmware_sha256": sha256(stream).hexdigest(), "minimum_correlation": MINIMUM_CORRELATION,
            "gain_tolerance_db": tolerance, "sources": sources, "assignment_tolerance_db": assignment_tolerance,
            "assignments": gain_compatible_assignments(gains, matches, sources, assignment_tolerance)}


def analyze_reports(stream, reports, tolerance):
    """Fit disjoint kit batches independently, retaining the source of every assignment."""
    combined = None
    seen = set()
    batches = []
    for evidence in reports:
        matches = json.loads(evidence)
        programs = sorted({pad["program"] for pad in matches["pads"]})
        if not programs:
            raise ValueError("empty match report")
        if seen.intersection(programs):
            raise ValueError("overlapping programs in match reports")
        seen.update(programs)
        result = analyze(stream, matches, tolerance)
        batches.append({"matches_sha256": sha256(evidence).hexdigest(), "programs": programs})
        if combined is None:
            combined = result
        else:
            combined["sources"].extend(result["sources"])
            combined["assignments"].extend(result["assignments"])
    if combined is None:
        raise ValueError("expected at least one match report")
    if len(batches) == 1:
        combined["matches_sha256"] = batches[0]["matches_sha256"]
    else:
        combined["batches"] = batches
    return combined


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path, help="Original v1.02 Blackfin loader")
    parser.add_argument("matches", type=Path, nargs="+",
                        help="Match reports for disjoint program sets, each fitted independently")
    parser.add_argument("--gain-tolerance-db", type=float, default=0.05)
    parser.add_argument("--bass-reference-level", type=int, metavar="LEVEL",
                        help="Estimate bass header levels relative to a calibrated kit 00 level")
    args = parser.parse_args()
    if not math.isfinite(args.gain_tolerance_db) or args.gain_tolerance_db <= 0:
        parser.error("expected a finite positive gain tolerance")
    try:
        stream = args.firmware.read_bytes()
        result = analyze_reports(stream, (path.read_bytes() for path in args.matches), args.gain_tolerance_db)
        if args.bass_reference_level is not None:
            result["bass_estimates"] = bass_estimates(
                level_table(stream), result["sources"], result["assignments"], args.bass_reference_level)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
