# SPDX-License-Identifier: GPL-3.0-only
"""Locate drum layer transitions with an independent velocity sweep."""

import argparse
import json
import math
from pathlib import Path

from match_preset_audio import ReferenceAudio, load_attack
from pad_pair import verified_schedule
from sample_capture import RATE


def verified_series(path):
    """Recover the requested grid, then check it against the recorded MIDI and raw audio."""
    rows = json.loads(path.read_text())["samples"]
    indices = list(dict.fromkeys(t["requested_multisample_index"] for t in rows))
    velocities = list(dict.fromkeys(t["velocity"] for t in rows))
    if not rows or velocities != sorted(velocities):
        raise ValueError("expected an increasing velocity series")
    first = rows[0]
    gate = round((first["note_off_frame"] - first["midi_frame"]) * 1000 / RATE)
    window = round(first["window_frames"] * 1000 / RATE)
    return verified_schedule(path, indices, velocities, gate, window, max(t["repeat"] for t in rows))


def boundaries(series):
    """Report only observed switches bracketed by adjacent MIDI velocities."""
    ordered = sorted(series)
    if not ordered or len({v for v, _ in ordered}) != len(ordered):
        raise ValueError("expected distinct measured velocities")
    transitions = []
    for (low, a), (high, b) in zip(ordered, ordered[1:]):
        if a != b:
            if high != low + 1:
                raise ValueError(f"unmeasured transition between velocities {low} and {high}")
            transitions.append(dict(velocity=high, previous=a, current=b))
    return transitions


def identify(paths, velocity):
    """Require agreement with every repeat of exactly one candidate layer."""
    candidates = []
    for source, scores in paths.items():
        if len(scores) < 2:
            raise ValueError("expected independent reference repeats")
        if all(s["attack"] >= .99 and s["second"] >= .98 and abs(s["gain_error_db"]) <= .1
               for s in scores):
            candidates.append(source)
    if len(candidates) != 1:
        raise ValueError(f"velocity {velocity} matches {len(candidates)} sources")
    return candidates[0]


def compare(reference, sweep, reference_velocity):
    model, observed = map(verified_series, (reference, sweep))
    if any(model[k] != observed[k] for k in ("preamp", "jack_period_frames")):
        raise ValueError("capture settings differ")
    if {t["sha256"] for t in model["samples"]} & {t["sha256"] for t in observed["samples"]}:
        raise ValueError("reused reference recording")
    rows = [t for t in model["samples"] if t["velocity"] == reference_velocity]
    if len({t["requested_multisample_index"] for t in rows}) < 2:
        raise ValueError("expected at least two reference sources")
    bank = ReferenceAudio([load_attack(reference, t)[0] for t in rows])
    results = {}
    for take in observed["samples"]:
        index = take["requested_multisample_index"]
        velocity = take["velocity"]
        clip, _ = load_attack(sweep, take)
        _, attacks, seconds, gains = bank.compare(clip, exhaustive=True)
        scores = {}
        for row, attack, second, gain in zip(rows, attacks, seconds, gains, strict=True):
            residual = float(gain) - 20 * math.log10(velocity / reference_velocity)
            scores.setdefault(row["requested_multisample_index"], []).append(
                dict(attack=float(attack), second=float(second), gain_error_db=residual))
        winner = identify(scores, velocity)
        results.setdefault(index, []).append(dict(velocity=velocity, source=winner, scores=scores))
    return {index: dict(transitions=boundaries([(t["velocity"], t["source"]) for t in strikes]),
                        strikes=strikes) for index, strikes in results.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("sweep", type=Path)
    parser.add_argument("--reference-velocity", type=int, default=112)
    args = parser.parse_args()
    print(json.dumps(compare(args.reference, args.sweep, args.reference_velocity), indent=2, allow_nan=False))
