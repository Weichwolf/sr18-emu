#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Replay complete stock MIDI schedules and screen selected hardware takes against SPORT."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import wave

import numpy as np

from attack_audio import audible_capture
from capture_audio import (FRAME_WIDTH, FULL_SCALE, PRE_ROLL, RATE, capture_receipt, file_hash,
                           stereo_pcm, validate_manifest)
from match_preset_audio import ALIGNMENT, CLIP_FRAMES, MissingAttack, ReferenceAudio, attack_samples
from preset_coverage import event_evidence, take_problems, targets
from preset_capture import VELOCITIES
from release_audio import pad_strike_errors
from render_sport import CORE_RATE, FRAME_CYCLES, WORD_CYCLES
from sample_capture import property_message

FIELDS = ("program", "layer", "pad", "note", "velocity")
FIRST_WORD = 9037412
BYTE_CYCLES = CORE_RATE * 10 // 31250
GAIN = -(10 ** (12 / 20))


def read(path):
    return json.loads(path.read_text())


def key(row):
    return tuple(row[k] for k in FIELDS)


def schedule(payload, seconds, *, prior_program=None):
    """Time each MIDI byte at the end of its 10-bit frame. Keep all intervening events."""
    serial = 2 * CORE_RATE
    lead = 3 * CORE_RATE
    wire = []
    starts = {}
    # Enable program changes before sending the original bank and program messages.
    for value in property_message({60: 1}):
        serial += BYTE_CYCLES
        wire.append(f"{serial} {value}\n")
    if prior_program is not None:
        if type(prior_program) is not int or not 0 <= prior_program <= 99:
            raise ValueError("expected a factory program")
        if not payload.strip() or int(payload.split()[0]) < RATE // 10:
            raise ValueError("not enough lead for a diagnostic program change")
        payload = (f"2205 3 185 0 0\n2557 3 185 32 0\n2910 2 201 {prior_program}\n".encode() + payload)
    for line in payload.splitlines():
        frame, size, *message = map(int, line.split())
        if size != len(message) or not message or any(not 0 <= v <= 255 for v in message):
            raise ValueError("invalid MIDI message")
        serial = max(serial, lead + round(frame * CORE_RATE / RATE))
        for value in message:
            serial += BYTE_CYCLES
            wire.append(f"{serial} {value}\n")
        if message[0] >> 4 == 9 and len(message) == 3 and message[2]:
            identity = (frame, 1 + (message[0] & 15), *message[1:])
            if identity in starts:
                raise ValueError("duplicate Note On")
            starts[identity] = serial
    end = lead + seconds * CORE_RATE
    if serial >= end:
        raise ValueError("truncated schedule")
    stop = end + (FIRST_WORD - WORD_CYCLES // 2 - end) % FRAME_CYCLES
    return "".join(wire), starts, stop


def grouped(recordings):
    required = set(targets(range(100), VELOCITIES))
    seen = set()
    sessions = defaultdict(list)
    for row in recordings:
        if key(row) not in required or row["sha256"] in seen:
            raise ValueError("unexpected target or reused stock take")
        required.remove(key(row))
        seen.add(row["sha256"])
        sessions[Path(row["manifest"])].append(row)
    if required:
        raise ValueError("incomplete stock grid")
    return sessions


def session(path, receipts, *, profile="stock", prior_program=None):
    root = path.parents[1]
    manifest = read(path)
    validate_manifest(path, manifest)
    frames, period = capture_receipt(root)
    if (manifest["profile"] != profile or period != manifest["jack_period_frames"]
            or read(root / "preamp.json") != manifest["preamp"]
            or len(manifest["preamp"]) != 2 or any(
                p["sensitivity_index"] != 28 or p["phase_inverted"] or p["low_cut"] or p["compressor"]["enabled"]
                for p in manifest["preamp"])):
        raise ValueError("unexpected stock capture configuration")
    for name, filename in (("plan", "capture-plan.json"), ("events", "events.txt"),
                           ("capture", "octa-5-6-raw.wav")):
        if file_hash(root / filename) != manifest[name + "_sha256"]:
            raise ValueError(f"changed {name} in {root}")
    plan = read(root / "capture-plan.json")
    payload = (root / "events.txt").read_bytes()
    evidence = event_evidence(payload)
    wire, starts, stop = schedule(payload, plan["seconds"], prior_program=prior_program)
    selected = {r["sha256"]: r for r in receipts}
    takes = []
    with wave.open(str(root / "octa-5-6-raw.wav"), "rb") as raw:
        if (raw.getparams()[:4] != (2, 3, RATE, frames) or frames != plan["seconds"] * RATE
                or frames != manifest["source_frame_count"]):
            raise ValueError("incomplete raw capture")
        for take, original in zip(manifest["samples"], plan["takes"], strict=True):
            if any(take[k] != v for k, v in original.items()):
                raise ValueError("changed take schedule")
            receipt = selected.pop(take["sha256"], None)
            if receipt is None:
                continue
            if (key(receipt) != key(take) or receipt["file"] != take["file"]
                    or take_problems(path, take, *evidence)):
                raise ValueError("invalid hardware receipt")
            raw.setpos(take["midi_frame"] - PRE_ROLL)
            with wave.open(str(path.parent / take["file"]), "rb") as clip:
                count = clip.getnframes()
                if clip.readframes(count) != raw.readframes(count):
                    raise ValueError("clip differs from original capture")
            identity = tuple(take[k] for k in ("midi_frame", "channel", "note", "velocity"))
            takes.append(dict(take, cycle=starts[identity]))
    if selected:
        raise ValueError("missing hardware take")
    return wire, stop, takes


def aligned(raw, gain, at):
    """Filter the full clip, then shift both channels by the same fractional frame."""
    samples = np.asarray(stereo_pcm(raw), dtype=np.float64).T * (gain / FULL_SCALE)
    filtered = audible_capture(samples)
    first = int(np.floor(at))
    if first < 0 or first >= len(filtered):
        raise ValueError("attack outside clip")
    if at != first:
        size = 1 << (len(filtered) + RATE // 2 - 1).bit_length()
        phase = np.exp(2j * np.pi * np.fft.rfftfreq(size) * (at - first))
        spectrum = np.fft.rfft(filtered, size, axis=0)
        filtered = np.fft.irfft(spectrum * phase[:, None], size, axis=0)[:len(filtered)]
    return filtered[first:]


def attack_spectrum(reference, playback):
    """Signed stereo power differences over the aligned first 120 ms, for diagnosis only."""
    edges = (20, 250, 1000, 2000, 4000, 8000, 11000, 13000, 15000, 17000, 19000, 20700)
    frames = RATE * 120 // 1000
    if min(len(reference), len(playback)) < frames:
        return None
    frequency = np.fft.rfftfreq(frames, 1 / RATE)
    window = np.hanning(frames)[:, None]
    powers = [np.abs(np.fft.rfft(audio[:frames] * window, axis=0)) ** 2 for audio in (reference, playback)]
    differences = []
    for low, high in zip(edges, edges[1:]):
        mask = (frequency >= low) & (frequency < high)
        first, second = (np.sum(power[mask]) for power in powers)
        differences.append(float(10 * np.log10(second / first)) if min(first, second) > 0 else None)
    return dict(frames=frames, edges_hz=list(edges), firmware_minus_hardware_db=differences)


def screen(hw, emu, gate, *, spectrum=False, aligned_pair=None, audible_transients=False):
    """Screen levels, tail and dominant bands only. Preserve the uncorrected timing delta."""
    return _compare_audio(hw, emu, gate, GAIN, "hardware", "firmware", spectrum=spectrum,
                          aligned_pair=aligned_pair, audible_transients=audible_transients)


def screen_gates(long_take, short_take, short_gate):
    """Compare two analog captures at unity gain, splitting at the earlier Note Off."""
    return _compare_audio(long_take, short_take, short_gate, 1.0, "long", "short")


def screen_gate_settings(factory, replay, gate):
    """Compare a factory reverb gate to its explicit hardware settings at unity gain."""
    return _compare_audio(factory, replay, gate, 1.0, "factory", "replay")


def strike_alignment(reference, playback, onset):
    comparison = ReferenceAudio([reference])

    def at(center):
        begin = center - ALIGNMENT
        clip = playback[begin:begin + CLIP_FRAMES]
        shift, attack, second, _ = comparison.compare(clip, exhaustive=True)
        return center - float(shift[0]), float(attack[0]), float(second[0])

    result = at(onset)
    if np.isfinite(result[2]) and min(result[1:]) < .995:
        # A stronger part of the same attack can cross one recording's threshold later.
        centers = {max(ALIGNMENT, onset + n * ALIGNMENT) for n in (-2, -1, 1, 2)} - {onset}
        for center in sorted(centers):
            if center - ALIGNMENT + CLIP_FRAMES <= len(playback):
                candidate = at(center)
                if all(value >= .995 for value in candidate[1:]) and min(candidate[1:]) > min(result[1:]):
                    result = candidate
    return result


def body_alignment(reference, playback, onset):
    """Recover a common lag when the attack detectors pick different transients."""
    width = RATE // 100
    first = ALIGNMENT
    count = min(12, (len(reference) - first) // width)
    end = first + count * width
    radius = RATE * 60 // 1000
    lag = onset - ALIGNMENT
    shifts = np.arange(max(lag - radius, -first), min(lag + radius, len(playback) - end) + 1)
    if len(shifts) < 3 or count < 2:
        return None

    size = 1 << (len(playback) + width - 1).bit_length()
    hz = np.fft.rfftfreq(size, 1 / RATE)
    band = 1 / np.sqrt((1 + (150 / np.maximum(1, hz))**10) * (1 + (hz / 6500)**10))
    spectrum = np.fft.rfft(playback, size, axis=0) * band[:, None]
    target = np.fft.irfft(np.fft.rfft(reference, size, axis=0) * band[:, None], size, axis=0)
    filtered = np.fft.irfft(spectrum, size, axis=0)
    total_power = np.r_[0, np.cumsum(np.sum(filtered**2, axis=1))]
    regions = target[first:end].reshape(count, width, 2)
    power = np.sum(regions**2, axis=(1, 2))
    audible = power >= max(1.2e-9 * width, .014 * max(power))
    if np.count_nonzero(audible) < 2:
        return None

    correlations = []
    for index in np.flatnonzero(audible):
        at = first + index * width + shifts
        products = spectrum * np.fft.rfft(regions[index], size, axis=0).conj()
        dots = np.fft.irfft(products.sum(axis=1), size)[at]
        observed = total_power[at + width] - total_power[at]
        correlations.append(dots / np.sqrt(np.maximum(power[index] * observed, 1e-24)))
    curves = np.asarray(correlations)
    # A peak near the detected onset can disagree even when the body matches.
    shared = np.median(curves, axis=0)
    peak = int(np.argmax(shared))
    if peak in (0, len(shifts) - 1) or shared[peak] < .95 or np.count_nonzero(curves[:, peak] > .95) < 2:
        return None
    # A sustained periodic signal can offer several similarly good lags.
    separate = np.abs(shifts - shifts[peak]) >= RATE // 1000
    if np.any(separate) and shared[peak] - np.max(shared[separate]) < .001:
        return None
    left, middle, right = shared[peak - 1:peak + 2]
    curvature = left + right - 2 * middle
    fraction = .5 * (left - right) / curvature if curvature < 0 else 0
    return ALIGNMENT + float(shifts[peak] + fraction), float(shared[peak])


def _compare_audio(hw, emu, gate, playback_gain, first_label, second_label, *, spectrum=False,
                   aligned_pair=None, audible_transients=False):
    if len(hw) != len(emu):
        raise ValueError("incomplete comparison window")
    recordings = []
    for label, raw, gain in ((first_label, hw, 1.0), (second_label, emu, playback_gain)):
        try:
            recordings.append(attack_samples(raw[:RATE // 2 * FRAME_WIDTH], calibration_gain=gain))
        except MissingAttack as error:
            return dict(unresolved=label, reason=str(error))
    (hardware, hardware_onset), (firmware, firmware_onset) = recordings
    start = hardware_onset - ALIGNMENT
    attack_window = hardware[start:start + CLIP_FRAMES]
    offset, attack, second = strike_alignment(attack_window, firmware, firmware_onset)
    reference_at = hardware_onset
    body_correlation = None
    if min(attack, second) < .96:
        body = body_alignment(attack_window, firmware, firmware_onset)
        if body is not None:
            offset, body_correlation = body
        else:
            # An early hardware detection can place its match before the firmware clip.
            start = firmware_onset - ALIGNMENT
            body = body_alignment(firmware[start:start + CLIP_FRAMES], hardware, hardware_onset)
            if body is not None:
                reference_at, body_correlation = body
                offset = firmware_onset
    reference = aligned(hw, 1.0, reference_at)
    playback = aligned(emu, playback_gain, offset)
    count = min(len(reference), len(playback))
    if count <= gate:
        return dict(unresolved="window", reason="aligned recording ends before release")
    if aligned_pair is not None:
        aligned_pair.update(hardware=reference[:count], firmware=playback[:count], gate=gate)
    errors = pad_strike_errors(reference[:count], playback[:count], gate,
                               audible_transients=audible_transients)
    note = [v for v in errors["note_db"] if v is not None]
    blocks = [(v, block["start_frame"], block["end_frame"], ch) for block in errors["blocks"]
              for ch, v in enumerate(block["error_db"]) if v is not None]
    if not note or not blocks:
        return dict(unresolved="window", reason="inaudible comparison")
    tail, frame, end, channel = max(blocks)
    # Distinguish a missing tail from a voice that continues past the reference.
    levels = {}
    for label, samples in ((first_label, reference), (second_label, playback)):
        power = np.mean(samples[frame:end] ** 2, axis=0)
        levels[label + "_dbfs"] = (10 * np.log10(np.maximum(power, 1e-30))).tolist()
    worst = dict(channel=channel, end_frame=end, after_note_off=frame >= gate, **levels)
    first = errors["octaves"][0]
    gain = [a - b for a, b in zip(first["firmware_rms_dbfs"], first["hardware_rms_dbfs"], strict=True)]
    result = dict(note_db=max(note), tail_db=tail, worst_frame=frame, worst_block=worst, attack_gain_db=gain,
                  band_db=max(max(w["error_db"]) for w in errors["octaves"]),
                  attack=attack, second=None if np.isnan(second) else second,
                  raw_delta_ms=1000 * (offset - reference_at) / RATE, frames=count)
    if body_correlation is not None:
        result["body_alignment_correlation"] = body_correlation
        result["detector_delta_ms"] = 1000 * (firmware_onset - hardware_onset) / RATE
    if audible_transients:
        result["fixed_band_db"] = result.pop("band_db")
        result["spectral_windows"] = errors["spectral_windows"]
        if errors["audible_octaves"]:
            result["band_db"] = max(max(w["error_db"]) for w in errors["audible_octaves"])
        else:
            result.update(unresolved="spectrum", reason="not enough audible reference audio for two spectra")
    if spectrum:
        result["attack_spectrum"] = attack_spectrum(reference, playback)
    return result


def native_wav_receipt(directory, stop):
    """Read the emulator's SPORT0 counts for a completed direct WAV render."""
    output = (directory / "emulator.log").read_text()
    reports = re.findall(r"^WAV render: first SPORT0 word cycle (\d+); words (\d+); frames (\d+); "
                         r"clipped samples (\d+)$", output, re.MULTILINE)
    stops = re.findall(r"^Reached cycle (\d+) at 0x[\da-f]+$", output, re.MULTILINE)
    if len(reports) != 1 or len(stops) != 1 or int(stops[0]) < stop:
        raise ValueError("incomplete or ambiguous direct WAV render")
    first, words, frames, clipped = map(int, reports[0])
    native, unpaired = divmod(words, 2)
    if (first != FIRST_WORD or unpaired or clipped or native != (stop - first + FRAME_CYCLES - 1) // FRAME_CYCLES
            or frames <= 0 or abs(frames * CORE_RATE - native * FRAME_CYCLES * RATE) >= CORE_RATE):
        raise ValueError("inconsistent direct WAV render counts")
    return dict(core_rate_hz=CORE_RATE, sample_rate_hz=RATE, first_word_cycle=first,
                native_frame_cycles=FRAME_CYCLES, native_frames=native, unpaired_final_words=unpaired,
                clipped_samples=clipped, resampler="best", frames=frames, gain_db=0, swap_channels=False,
                invert=False, wav_sha256=file_hash(directory / "audio.wav"))


def score(path, takes, directory, stop, *, spectrum=False, pairs=None, audible_transients=False,
          native_wav=False):
    render = native_wav_receipt(directory, stop) if native_wav else read(directory / "render.json")
    wav = directory / "audio.wav"
    expected = dict(core_rate_hz=CORE_RATE, sample_rate_hz=RATE, first_word_cycle=FIRST_WORD,
                    native_frame_cycles=FRAME_CYCLES, unpaired_final_words=0, clipped_samples=0,
                    native_frames=(stop - FIRST_WORD + FRAME_CYCLES - 1) // FRAME_CYCLES,
                    gain_db=0, swap_channels=False, invert=False, resampler="best", wav_sha256=file_hash(wav))
    if any(render[k] != v for k, v in expected.items()):
        raise ValueError("inconsistent or incomplete SPORT render")
    results = []
    with wave.open(str(wav), "rb") as audio:
        if audio.getparams()[:4] != (2, 3, RATE, render["frames"]):
            raise ValueError("unexpected SPORT WAV format")
        for t in takes:
            first = round((t["cycle"] - FIRST_WORD) * RATE / CORE_RATE)
            count = t["window_frames"] + PRE_ROLL
            audio.setpos(first - PRE_ROLL)
            with wave.open(str(path.parent / t["file"]), "rb") as clip:
                hw = clip.readframes(count)
            row = {k: t[k] for k in (*FIELDS, "sha256")}
            pair = None
            if pairs is not None:
                pair = pairs[t["sha256"]] = {}
            row.update(screen(hw, audio.readframes(count), t["note_off_frame"] - t["midi_frame"],
                              spectrum=spectrum, aligned_pair=pair, audible_transients=audible_transients))
            results.append(row)
    return results


def summarize(rows, *, expected=None):
    """Count missing and unmeasurable strikes in the standard grid or a planned holdout."""
    planned = targets(range(100), VELOCITIES) if expected is None else list(expected)
    required = set(planned)
    if (not planned or len(required) != len(planned)
            or any(type(program) is not int or not 0 <= program < 100
                   or type(velocity) is not int or not 1 <= velocity <= 127
                   for program, _, _, _, velocity in required)):
        raise ValueError("expected unique factory-program targets with valid velocities")
    missing = Counter(target[0] for target in required)
    seen = set()
    programs = [dict(program=p, missing=missing[p], unresolved=0, measured=0, within_limits=0,
                     note_failures=0, tail_failures=0, band_failures=0) for p in range(100)]
    for row in rows:
        identity = key(row)
        if identity not in required or row["sha256"] in seen:
            raise ValueError("unexpected or duplicated result")
        required.remove(identity)
        seen.add(row["sha256"])
        counts = programs[row["program"]]
        counts["missing"] -= 1
        if "unresolved" in row:
            counts["unresolved"] += 1
            continue
        counts["measured"] += 1
        passed = True
        for metric, limit in (("note", .5), ("tail", 1.), ("band", 1.5)):
            error = row[metric + "_db"]
            if not np.isfinite(error) or error < 0:
                raise ValueError("invalid error measurement")
            if error > limit:
                counts[metric + "_failures"] += 1
                passed = False
        counts["within_limits"] += int(passed)
    totals = {k: sum(p[k] for p in programs) for k in programs[0] if k != "program"}
    return dict(totals=totals, programs=programs)


def schedules(sessions, names):
    """Restrict a verified grid to whole MIDI schedules, retaining the full denominator."""
    by_name = {path.parents[1].name: path for path in sessions}
    if len(by_name) != len(sessions):
        raise ValueError("ambiguous capture directory names")
    if names is None:
        return sessions
    if not names or len(set(names)) != len(names) or not set(names) <= by_name.keys():
        raise ValueError("expected unique capture names from the stock grid")
    return {by_name[name]: sessions[by_name[name]] for name in names}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "score"))
    parser.add_argument("stock", type=Path, help="Complete preset_coverage.py report")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--prior-program", type=int, help="Diagnostic only. Preselect a drum kit on channel 10")
    parser.add_argument("--sessions", nargs="+", help="Replay selected complete capture directories by name")
    parser.add_argument("--audible-transients", action="store_true",
                        help="Use audible spectral windows for short strikes and retain the fixed-window score")
    parser.add_argument("--native-wav", action="store_true",
                        help="Score --wav-out audio.wav using the rendering log in emulator.log")
    parser.add_argument("--rom", type=Path, help="Save or verify ROM and stop cycle in cases.json")
    args = parser.parse_args()
    if args.sessions and not args.rom:
        parser.error("selected sessions require --rom")
    sessions = schedules(grouped(read(args.stock)["recordings"]), args.sessions)
    digest = file_hash(args.rom) if args.rom else None
    rows = []
    for path, receipts in sessions.items():
        directory = args.directory / path.parents[1].name
        wire, stop, takes = session(path, receipts, prior_program=args.prior_program)
        events = directory / "events.txt"
        if args.rom:
            case = dict(rom=str(args.rom.resolve()), sha256=digest, stop_cycle=stop)
            if args.mode == "score" and read(directory / "cases.json") != case:
                raise ValueError(f"changed ROM or stop cycle in {directory}")
        if args.mode == "prepare":
            directory.mkdir(parents=True, exist_ok=True)
            with events.open("x") as stream:
                stream.write(wire)
            if args.rom:
                with (directory / "cases.json").open("x") as stream:
                    json.dump(case, stream)
            print(directory, stop)
        else:
            if events.read_text() != wire:
                raise ValueError(f"changed firmware MIDI sequence in {directory}")
            rows.extend(score(path, takes, directory, stop, audible_transients=args.audible_transients,
                              native_wav=args.native_wav))
    if args.mode == "score":
        report = dict(**summarize(rows), prior_program=args.prior_program, rows=rows)
        if args.audible_transients:
            report["audible_transients"] = True
        if args.rom:
            report.update(rom_sha256=digest, sessions=[p.parents[1].name for p in sessions])
        print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
