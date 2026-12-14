#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Estimate SR-18 reverb input filter cutoffs from paired hardware recordings."""

import argparse
import json
from pathlib import Path

import numpy as np

from kit_effects import reverb_sessions
from render_sport import RATE_RATIO
from reverb_early import difference
from reverb_timing import clip, response

FILTER_RATE = 43403


def wet_signal(dry, active):
    origin = response(dry, active)[1]
    return np.roll(-difference(active, dry, -origin), -origin, axis=0)


def estimate(source, target, ppm=0.):
    """Fit first-order high-pass and low-pass responses with shared fractional lag."""
    size = len(source)
    ratio = float(RATE_RATIO) * (1 + ppm * 1e-6)
    bins = np.arange(1, 12500)
    freq = bins * ratio / size
    omega = 2j * np.pi * freq
    w = 1j * np.tan(np.pi * freq)
    x, y = [np.fft.rfft(signal, axis=0)[bins] for signal in (source, target)]
    power = np.sum(abs(x) ** 2, axis=1)
    total = np.sum(abs(y) ** 2)
    if min(total, power.sum()) < 1e-12:
        raise ValueError("silent filter measurement")
    observed = np.sum(y * x.conj(), axis=1) / np.maximum(power, 1e-30)
    candidates = []
    for hp, lp in ((False, False), (True, False), (False, True), (True, True)):
        a = np.tan(np.pi * 100 / FILTER_RATE) if hp else 0.
        c = 1 / np.tan(np.pi * 8000 / FILTER_RATE) if lp else 0.
        shift = 0.
        for _ in range(16):
            model = w / (w + a) / (1 + w * c) * np.exp(shift * omega)
            jac = np.stack([-model / (w + a) * hp, -model * w / (1 + w * c) * lp, omega * model])
            weighted = jac.conj() * power
            step = np.linalg.lstsq((weighted @ jac.T).real, (weighted @ (observed - model)).real,
                                   rcond=None)[0]
            if np.linalg.norm(step) < 1e-8:
                break
            a, c, shift = np.clip(np.array([a, c, shift]) + step, [0, 0, -1.5], [6, 300, 1.5])
        high = float(FILTER_RATE * np.arctan(a) / np.pi)
        low = float(FILTER_RATE * np.arctan2(1, c) / np.pi) if lp else 0.
        if (hp and not 50 <= high <= 20000) or (lp and not 50 <= low <= 20000):
            continue
        model = w / (w + a) / (1 + w * c) * np.exp(shift * omega)
        error = float(np.sum(abs(y - model[:, None] * x) ** 2) / total)
        candidates.append(dict(highpass_hz=high, lowpass_hz=low, shift=float(shift), error=error))
    best = min(candidates, key=lambda row: row["error"])
    return dict(best=best, candidates=candidates, resolved=best["error"] < .001)


def survey(dry, factory, opened, ungated, ppm):
    base, stock, direct, gate_off = reverb_sessions([([dry], "dry"), (factory, "send"),
                                                    ([opened], "open-network-long"),
                                                    ([ungated], "gate-off-long")])
    if not gate_off.keys() <= direct.keys() <= base.keys() & stock.keys():
        raise ValueError("unmatched filter recording")
    rows = []
    for p in sorted(direct):
        reference = clip(*base[p])
        opened_signal = wet_signal(reference, clip(*direct[p]))
        edited = gate_off if p in gate_off else stock
        filtered = wet_signal(reference, clip(*edited[p]))
        rows.append(dict(program=p, gate_disabled=p in gate_off, **estimate(opened_signal, filtered, ppm)))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dry", "opened", "ungated"):
        parser.add_argument(name, type=Path)
    parser.add_argument("factory", type=Path, nargs="+")
    parser.add_argument("--delay-ppm", type=float, default=0.)
    args = parser.parse_args()
    result = survey(args.dry, args.factory, args.opened, args.ungated, args.delay_ppm)
    print(json.dumps(result, indent=2, allow_nan=False))
