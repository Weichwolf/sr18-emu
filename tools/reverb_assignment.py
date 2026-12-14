#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare normalized stereo reverb returns against all measured kit references."""

import argparse
import json
from pathlib import Path

import numpy as np

from kit_effects import reverb_sessions
from reverb_bank import EARLY, KIT_REVERB
from reverb_filters import wet_signal
from reverb_timing import clip

SIZE = 32768
OMEGA = 2j * np.pi * np.fft.rfftfreq(SIZE)


def spectrum(signal):
    samples = signal[:SIZE]
    power = np.linalg.norm(samples, axis=0)
    if samples.shape != (SIZE, 2) or not np.all(power > 1e-12):
        raise ValueError("missing or silent channel")
    return np.fft.rfft(samples, axis=0) / power, power


def compare(left, right, center=0., radius=96):
    """Fit one fractional shift for both channels, preserving the stereo image."""
    a, x = left
    b, y = right
    cross = a * b.conj()
    combined = cross.sum(axis=1)
    lags = np.arange(round(center) - radius, round(center) + radius + 1)
    lag = float(lags[np.argmax(np.fft.irfft(combined)[lags])])
    for _ in range(5):
        shifted = combined * np.exp(lag * OMEGA)
        slope = np.real(np.sum(shifted * OMEGA))
        curvature = np.real(np.sum(shifted * OMEGA ** 2))
        if curvature >= 0:
            break
        update = np.clip(slope / curvature, -.5, .5)
        lag = float(np.clip(lag - update, center - radius, center + radius))
        if abs(update) < 1e-6:
            break
    values = np.fft.irfft(cross * np.exp(lag * OMEGA[:, None]), axis=0)[0]
    return dict(correlation=values.tolist(), lag=lag, gain_db=(20 * np.log10(x / y)).tolist())


def match(query, reference):
    dry = compare(query[0], reference[0])
    wet = compare(query[1], reference[1], dry["lag"], 2)
    delta = wet["lag"] - dry["lag"]
    gains = np.subtract(wet["gain_db"], dry["gain_db"])
    accepted = (min(dry["correlation"]) >= .999 and min(wet["correlation"]) >= .999
                and abs(delta) <= 1 and np.max(abs(gains)) <= .1)
    return dict(dry=dry, wet=wet, delay_frames=delta, relative_db=gains.tolist(), accepted=bool(accepted))


def assign(spectra, references):
    rows = []
    for program, query in sorted(spectra.items()):
        if program in references:
            continue
        fits = [dict(reference=p, **match(query, spectra[p])) for p in sorted(references)]
        fits.sort(key=lambda row: min(row["wet"]["correlation"]), reverse=True)
        best = fits[0]
        valid = [row for row in fits if row["accepted"]]
        rows.append(dict(program=program, reference=best["reference"] if valid == [best] else None,
                         best=best, runner_up=fits[1]))
    return rows


def survey(dry, sends, opened, gated, enabled):
    controls, strikes, bypass, short, active = reverb_sessions([
        ([dry], "dry"), (sends, "send"), ([opened], "gate-off-long"),
        ([gated], "gate-short"), ([enabled], "reverb-on")])
    if controls.keys() != strikes.keys() or controls.keys() != set(range(100)):
        raise ValueError("expected dry and send recordings for all 100 kits")
    if bypass.keys() != {11, 52} or short.keys() != {11, 52} or active.keys() != {85}:
        raise ValueError("missing short or disabled reverb probes")

    def pair(p, source):
        base = clip(*controls[p])
        return spectrum(base), spectrum(wet_signal(base, clip(*source[p])))

    spectra = {p: pair(p, strikes) for p in controls}
    rows = assign(spectra, EARLY)
    mapping = {k: k for k in EARLY}
    mapping.update({row["program"]: row["reference"] for row in rows})
    if {k for k, v in mapping.items() if v is None} != {52, 85}:
        raise ValueError("unexpected unmatched kits")
    ungated = match(pair(52, bypass), pair(11, bypass))
    repeated = [match(pair(p, short), spectra[p]) for p in (11, 52)]
    if not all(row["accepted"] for row in [ungated, *repeated]):
        raise ValueError("short reverb mismatch")
    mapping[52] = 11
    on = pair(85, active)
    enabled85 = assign({p: spectra[p] for p in EARLY} | {85: on}, EARLY)[0]
    change = 20 * np.log10(on[1][1] / spectra[85][1][1])
    if enabled85["reference"] != 0 or min(change) < 30:
        raise ValueError("unresolved reverb switch")
    mapping[85] = 85
    if tuple(mapping[p] for p in range(100)) != KIT_REVERB:
        raise ValueError("reverb assignments changed")
    return dict(rows=rows, ungated=ungated, repeated=repeated, enabled85=enabled85,
                enable_change_db=change.tolist(), assignments=KIT_REVERB)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dry", "opened", "gated", "enabled"):
        parser.add_argument(name, type=Path)
    parser.add_argument("sends", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(survey(**vars(args)), indent=2, allow_nan=False))
