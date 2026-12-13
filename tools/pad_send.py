#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Measure pad send levels using an isolated early reflection on the SR-18."""

import argparse
import json
from pathlib import Path

import numpy as np

from capture_audio import capture_receipt
from pad_effects import plan
from pad_index_probe import verified_capture
from preset_capture import PAD_NOTES
from reverb_assignment import SIZE, compare, spectrum
from reverb_timing import clip
from sample_capture import (DRY_PAD_PROPERTIES, RATE, dry_pad_properties, preset_schedule, property_message,
                            sound_message, write_plan)

EARLY = {1: 1, 2: 0, 3: 0, 5: 0, 7: 0, 8: 0, 9: 100, 10: 145, 11: 0, 12: -6}
BYPASS = {13: 0, 14: 0, 15: 0, 20: 0, 26: 0}
COMMON = {k: v for k, v in DRY_PAD_PROPERTIES.items() if k != 49} | {40: 85}
BASS_PROPERTIES = {k: v for k, v in dry_pad_properties("bass").items() if k != 49}
BASS_CALIBRATION_PROGRAM = 46


def frames(ms):
    return round(ms * RATE / 1000)


def acquisition(program, calibration=False):
    """Keep property 49 untouched on every factory pad measurement."""
    base, meta = plan([(program, "drum", 1)], ["reverb"], 112, 120, 1100)
    template, = meta["takes"]
    switch, = [event for event in base if event[2:] == tuple(property_message({1: 0}))]
    events = [event for event in base if event[0] < switch[0]]
    restore = [event for event in base if event[0] > template["note_off_frame"]]
    for ms, fields in ((-60, EARLY), (30, BYPASS)):
        msg = property_message(fields)
        events.append((switch[0] + frames(ms), len(msg), *msg))
    targets = [(layer, pad, None) for layer in PAD_NOTES for pad in range(1, 13)]
    if calibration:
        targets = [("drum", 1, value) for value in range(100)]
    takes = []
    for i, (layer, pad, value) in enumerate(targets):
        at = template["midi_frame"] + frames(350 + i * 670)
        note = PAD_NOTES[layer][pad - 1]
        edits = COMMON if value is None else COMMON | {49: value}
        for ms, msg in ((-180, sound_message(layer, pad, 191)), (-90, property_message(edits)),
                        (0, (0x99, note, 112)), (120, (0x89, note, 0))):
            events.append((at + frames(ms), len(msg), *msg))
        takes.append(dict(template, layer=layer, pad=pad, sound=191, send_setting=value, note=note,
                          midi_frame=at, note_off_frame=at + frames(120), window_frames=frames(600), repeat=i + 1))
    for event in restore:
        events.append((at + frames(750) + event[0] - restore[0][0], *event[1:]))
    if any(a[0] + round(a[1] * RATE / 3125) >= b[0] for a, b in zip(events, events[1:])):
        raise ValueError("overlapping MIDI messages")
    meta.update(profile="effect-parameter-test", takes=takes, seconds=events[-1][0] // RATE + 2,
                pad_properties=COMMON.copy(), effect_properties=EARLY | BYPASS)
    return events, meta


def bass_acquisition(programs, calibration=False, *, window_ms=800):
    """Probe the factory bass send using the same dry bass sound in every kit."""
    programs = tuple(programs)
    if (not programs or len(set(programs)) != len(programs)
            or any(type(program) is not int or not 0 <= program <= 99 for program in programs)
            or (calibration and programs != (BASS_CALIBRATION_PROGRAM,))):
        raise ValueError("expected distinct factory programs or the bass calibration program")
    if type(window_ms) is not int or window_ms < 800:
        raise ValueError("expected a bass capture window of at least 800 ms")
    events, takes = [], []

    def emit(time, message):
        events.append((frames(time), len(message), *message))

    def preset(time, program):
        for delay, message in preset_schedule(10, program, (1,)):
            emit(time + delay, message)

    preset(100, 10)
    preset(400, 0)
    time = 1100
    for program in programs:
        preset(time, 0 if program else 10)
        preset(time + 300, program)
        emit(time + 700, property_message(EARLY))
        emit(time + 790, property_message(BYPASS))
        time += 1050
        for value in range(100) if calibration else (None,):
            emit(time, sound_message("bass", 1, 600))
            controls = BASS_PROPERTIES if value is None else BASS_PROPERTIES | {49: value}
            emit(time + 90, property_message(controls))
            at = time + 420
            emit(at, (0x90, 52, 80))
            emit(at + 120, (0x80, 52, 0))
            takes.append(dict(program=program, layer="bass", pad=None, channel=1, note=52, velocity=80,
                              repeat=1 + len(takes), sound=600, send_setting=value, midi_frame=frames(at),
                              note_off_frame=frames(at + 120), window_frames=frames(window_ms)))
            time = at + window_ms + 110
    preset(time, 10)
    preset(time + 300, 0)
    if any(a[0] + round(a[1] * RATE / 3125) >= b[0] for a, b in zip(events, events[1:])):
        raise ValueError("overlapping MIDI messages")
    return events, dict(sample_rate_hz=RATE, inputs=[5, 6], seconds=time // 1000 + 3, kit=0,
                        profile="effect-parameter-test", program_change_channels=[10, 1],
                        pad_properties=BASS_PROPERTIES.copy(), effect_properties=EARLY | BYPASS, takes=takes)


def verified_schedule(path, events, plan_data, *, require_usable=True):
    manifest = verified_capture(path, "effect-parameter-test", require_usable=require_usable)
    folder = path.parents[1]
    expected = json.loads(json.dumps(plan_data))
    recorded = [tuple(map(int, line.split())) for line in (folder / "events.txt").read_text().splitlines()]
    if events != recorded or json.loads((folder / "capture-plan.json").read_text()) != expected:
        raise ValueError("changed pad send schedule")
    if (capture_receipt(folder) != (manifest["source_frame_count"], manifest["jack_period_frames"])
            or json.loads((folder / "preamp.json").read_text()) != manifest["preamp"]):
        raise ValueError("changed recording settings")
    for row, target in zip(manifest["samples"], expected["takes"], strict=True):
        if any(row[key] != value for key, value in target.items()):
            raise ValueError("unusable or mismatched pad send strike")
    return manifest


def load(path, program, calibration=False):
    return verified_schedule(path, *acquisition(program, calibration))


def reflection(samples, arrival=None):
    """Project the return on the direct strike in two independent stereo windows."""
    direct = samples[:5200]
    delayed = samples[6200:11800]
    if direct.shape != (5200, 2) or delayed.shape != (5600, 2):
        raise ValueError("incomplete pad send window")
    size = 16384
    a, b = [np.fft.rfft(x, size, axis=0) for x in (direct, delayed)]
    omega = 2j * np.pi * np.fft.rfftfreq(size)
    if arrival is None:
        cross = (b * a.conj()).sum(axis=1)
        lag = float(np.argmax(np.fft.irfft(cross)[:400]))
        for _ in range(5):
            value = cross * np.exp(lag * omega)
            curvature = (value * omega ** 2).sum().real
            if curvature >= 0:
                break
            lag -= np.clip((value * omega).sum().real / curvature, -.5, .5)
    else:
        if not 6200 <= arrival < 6600:
            raise ValueError("arrival outside the pad send window")
        lag = arrival - 6200
    shifted = np.fft.irfft(b * np.exp(lag * omega[:, None]), axis=0)
    gains = []
    for window in (slice(256, 1600), slice(1600, 4400)):
        source = direct[window]
        power = np.sum(source ** 2, axis=0)
        if np.any(power < 1e-10):
            raise ValueError("missing pad send source")
        gains.extend(np.sum(shifted[window] * source, axis=0) / power)
    return dict(lag_frames=float(6200 + lag), gains=[float(g) for g in gains])


def curve(rows):
    values = np.asarray([r["gains"] for r in rows])
    if values.shape != (100, 4) or not np.isfinite(values).all():
        raise ValueError("expected 100 stereo calibration measurements")
    if any(not abs(r["lag_frames"] - 6335) <= .5 for r in rows[1:]):
        raise ValueError("unexpected send calibration delay")
    if np.any(np.diff(values, axis=0) <= 0) or np.any(abs(values[0]) >= values[1] / 2):
        raise ValueError("unresolved send calibration")
    return values


def identify(row, reference):
    gains = np.asarray(row["gains"])
    if gains.shape != (4,) or not np.isfinite(gains).all():
        raise ValueError("expected four finite pad send projections")
    if np.all(abs(gains) < reference[1] / 2):
        return dict(value=0, estimates=[0] * 4)
    distances = abs(reference - gains)
    estimates = distances.argmin(axis=0).tolist()
    value = estimates[0]
    resolved = (value > 0 and all(v == value for v in estimates)
                and np.all(gains <= reference[-1] + (reference[-1] - reference[-2]) / 2)
                and abs(row["lag_frames"] - 6335) <= .5)
    return dict(value=value if resolved else None, estimates=estimates)


def direct_spectrum(samples, *, taper=False):
    """Isolate the direct sound before the first return at frame 6335."""
    direct = samples[:5200]
    if taper:
        direct = direct * np.hanning(len(direct))[:, None]
    return spectrum(np.pad(direct, ((0, SIZE - 5200), (0, 0))))


def check_source(samples, reference, *, taper=False):
    fit = compare(direct_spectrum(samples, taper=taper), reference)
    if min(fit["correlation"]) < .999:
        raise ValueError(f"unexpected direct pad sound: {fit['correlation']}")


def measure(path, program, manifest, reference):
    rows = []
    for t in manifest["samples"]:
        samples = clip(path, t)
        try:
            check_source(samples, reference)
        except ValueError as error:
            raise ValueError(f"kit {program} {t['layer']} pad {t['pad']}: {error}") from error
        rows.append(dict(program=program, layer=t["layer"], pad=t["pad"], sha256=t["sha256"],
                         **reflection(samples)))
    return (manifest["preamp"], manifest["jack_period_frames"]), rows


def survey(calibration, sessions):
    manifest = load(calibration, 0, True)
    direct = direct_spectrum(clip(calibration, manifest["samples"][0]))
    settings, controls = measure(calibration, 0, manifest, direct)
    reference = curve(controls)
    seen = {row["sha256"] for row in controls}
    if len(seen) != 100:
        raise ValueError("reused calibration audio")
    rows = []
    programs = set()
    for path in sessions:
        program, = json.loads((path.parents[1] / "capture-plan.json").read_text())["programs"]
        chain, strikes = measure(path, program, load(path, program), direct)
        if settings != chain or program in programs:
            raise ValueError("changed recording settings or duplicate kit")
        programs.add(program)
        for strike in strikes:
            if strike["sha256"] in seen:
                raise ValueError("reused pad send strike")
            seen.add(strike["sha256"])
            rows.append(strike | identify(strike, reference))
    return dict(calibration=controls, rows=rows, programs=sorted(programs),
                unresolved=sum(row["value"] is None for row in rows))


def bass_survey(calibration, sessions):
    manifest = verified_schedule(calibration, *bass_acquisition([BASS_CALIBRATION_PROGRAM], calibration=True))
    settings = manifest["preamp"], manifest["jack_period_frames"]
    calibration_audio = [clip(calibration, take) for take in manifest["samples"]]
    source = direct_spectrum(calibration_audio[0], taper=True)
    # Estimate the delay from strong returns, then measure weak returns at that delay.
    arrivals = [reflection(samples)["lag_frames"] for samples in calibration_audio[20:]]
    if any(abs(value - 6335) > .5 for value in arrivals):
        raise ValueError("inconsistent bass calibration delay")
    arrival = float(np.median(arrivals))
    controls = []
    for take, samples in zip(manifest["samples"], calibration_audio, strict=True):
        check_source(samples, source, taper=True)
        controls.append(dict(sha256=take["sha256"], **reflection(samples, arrival)))
    reference = curve(controls)
    seen = {row["sha256"] for row in controls}
    if len(seen) != 100:
        raise ValueError("reused bass calibration audio")

    rows = {}
    attempts = []
    for path in sessions:
        plan_data = json.loads((path.parents[1] / "capture-plan.json").read_text())
        batch = [take["program"] for take in plan_data["takes"]]
        window, = {take["window_frames"] for take in plan_data["takes"]}
        events, meta = bass_acquisition(batch, window_ms=round(window * 1000 / RATE))
        manifest = verified_schedule(path, events, meta, require_usable=False)
        if settings != (manifest["preamp"], manifest["jack_period_frames"]):
            raise ValueError("changed bass recording settings")
        for take in manifest["samples"]:
            program = take["program"]
            if program in rows:
                if rows[program]["value"] is not None:
                    raise ValueError("duplicate resolved bass send")
                attempts.append(rows[program])
            if take["sha256"] in seen:
                raise ValueError("reused bass pad take")
            seen.add(take["sha256"])
            row = dict(program=program, layer="bass", pad=1, sha256=take["sha256"])
            if not take["usable"]:
                rows[program] = dict(row, value=None, reason="unusable capture")
                continue
            samples = clip(path, take)
            check_source(samples, source, taper=True)
            projection = reflection(samples, arrival)
            rows[program] = dict(row, **projection, **identify(projection, reference))
    return dict(layer="bass", calibration=controls, rows=list(rows.values()), programs=sorted(rows),
                unresolved=sum(row["value"] is None for row in rows.values()), attempts=attempts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    capture = commands.add_parser("plan")
    capture.add_argument("output", type=Path)
    capture.add_argument("--bass", action="store_true")
    capture.add_argument("--window-ms", type=int)
    group = capture.add_mutually_exclusive_group(required=True)
    group.add_argument("--calibration", action="store_true")
    group.add_argument("--program", type=int, choices=range(100))
    group.add_argument("--programs", type=int, nargs="+")
    check = commands.add_parser("survey")
    check.add_argument("--bass", action="store_true")
    check.add_argument("calibration", type=Path)
    check.add_argument("sessions", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "plan":
        if args.bass:
            programs = args.programs or ([BASS_CALIBRATION_PROGRAM] if args.calibration else [args.program])
            if args.calibration and args.window_ms is not None:
                parser.error("--window-ms requires a factory bass probe")
            events, meta = bass_acquisition(programs, args.calibration,
                                           window_ms=800 if args.window_ms is None else args.window_ms)
        else:
            if args.programs or args.window_ms is not None:
                parser.error("--programs and --window-ms require --bass")
            events, meta = acquisition(0 if args.calibration else args.program, args.calibration)
        write_plan(args.output, events, meta, 10, 0, meta["program_change_channels"])
    else:
        analyze = bass_survey if args.bass else survey
        print(json.dumps(analyze(args.calibration, args.sessions), allow_nan=False, indent=2))
