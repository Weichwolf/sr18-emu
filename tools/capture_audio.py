#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Extract intact SR-18 hardware takes and flag captures that need a retake."""

import argparse
from array import array
import hashlib
import json
import math
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import wave

from sample_capture import RATE

PCM_WIDTH = 3
FRAME_WIDTH = 2 * PCM_WIDTH
FULL_SCALE = 1 << 31
PRE_ROLL = RATE // 100
WINDOW = RATE // 20


def stereo_pcm(raw):
    """Decode the 24-bit WAV samples into signed 32-bit values with the same dBFS scale."""
    expanded = bytearray(len(raw) // PCM_WIDTH * 4)
    for byte in range(PCM_WIDTH):
        expanded[byte + 1::4] = raw[byte::PCM_WIDTH]
    samples = array("i")
    samples.frombytes(expanded)
    if sys.byteorder == "big":
        samples.byteswap()
    return samples[::2], samples[1::2]


def rms(samples):
    return math.sqrt(sum(value * value for value in samples) / len(samples))


def dbfs(value):
    return round(20 * math.log10(max(value, 1) / FULL_SCALE), 2)


def assess(raw, thresholds):
    channels = stereo_pcm(raw)
    end = len(channels[0])
    peaks = [max(abs(value) for value in samples) for samples in channels]
    windows = range(PRE_ROLL, end - WINDOW + 1, WINDOW)
    active = [start for start in windows if any(
        rms(samples[start:start + WINDOW]) >= threshold
        for samples, threshold in zip(channels, thresholds, strict=True)
    )]
    attack = bool(active and active[0] < PRE_ROLL + 3 * WINDOW)
    final_rms = [rms(samples[-WINDOW:]) for samples in channels]
    tail = any(
        max(rms(samples[-2 * WINDOW:-WINDOW]), final) >= threshold
        for samples, final, threshold in zip(channels, final_rms, thresholds, strict=True)
    )
    clipped = any(peak >= FULL_SCALE - (1 << 8) for peak in peaks)
    return {
        "peak_dbfs": [dbfs(peak) for peak in peaks],
        "clipped": clipped,
        "attack_detected": attack,
        "last_active_bin_end_ms": round((active[-1] + WINDOW - PRE_ROLL) * 1000 / RATE) if active else None,
        "final_rms_dbfs": [dbfs(level) for level in final_rms],
        "tail_above_threshold": tail,
        "usable": attack and not clipped and not tail,
    }


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def validate_manifest(path, manifest):
    if (manifest["sample_rate_hz"] != RATE or manifest["octa_inputs"] != [5, 6]
            or manifest["channels"] != 2 or manifest["pcm_bits"] != 24
            or manifest["xruns"] != 0 or manifest["dropped_midi_events"] != 0):
        raise ValueError(f"expected an intact 44.1 kHz stereo OCTA-CAPTURE manifest in {path}")


def capture_receipt(folder):
    log = (folder / "capture.log").read_text(encoding="utf-8")
    period = re.search(r"JACK period (\d+)", log)
    result = re.search(r"Wrote (\d+) frames, (\d+) xruns, (\d+) dropped MIDI events", log)
    if not period or not result:
        raise ValueError("capture log is missing the JACK receipt")
    frames, xruns, dropped = map(int, result.groups())
    if xruns or dropped:
        raise ValueError(f"capture had {xruns} XRuns and {dropped} dropped MIDI events")
    return frames, int(period[1])


def write_takes(wav, events, thresholds, output_dir):
    output_dir.mkdir()
    frames = wav.getnframes()
    previous_end = 0
    rows = []
    for number, event in enumerate(events, 1):
        on = event["midi_frame"]
        off = event["note_off_frame"]
        start = on - PRE_ROLL
        end = on + event["window_frames"]
        if not previous_end <= start < on < off < end <= frames or end - on < 2 * WINDOW:
            raise ValueError(f"take {number} has an invalid or overlapping frame window")
        previous_end = end
        wav.setpos(start)
        raw = wav.readframes(end - start)
        if len(raw) != (end - start) * FRAME_WIDTH:
            raise ValueError(f"take {number} is truncated")
        if "requested_multisample_index" in event:
            label = f"index{event['requested_multisample_index']:04}"
        else:
            layer = event["layer"]
            if layer not in ("drum", "percussion", "bass"):
                raise ValueError(f"take {number} has an invalid layer")
            label = f"program{event['program']:03}-{layer}"
        name = f"{number:04}-{label}-note{event['note']:03}-vel{event['velocity']:03}.wav"
        target = output_dir / name
        with wave.open(str(target), "wb") as output:
            output.setparams((2, PCM_WIDTH, RATE, 0, "NONE", "uncompressed"))
            output.writeframes(raw)
        rows.append(event | assess(raw, thresholds) | {
            "file": f"takes/{name}", "sha256": file_hash(target), "first_frame": start, "frames": end - start,
        })
    if not rows:
        raise ValueError("capture plan contains no takes")
    return rows


def extract(folder):
    plan_path = folder / "capture-plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    source = folder / "octa-5-6-raw.wav"
    frames, period = capture_receipt(folder)
    if plan["sample_rate_hz"] != RATE or plan["inputs"] != [5, 6] or frames != plan["seconds"] * RATE:
        raise ValueError("capture receipt does not match the 44.1 kHz OCTA-CAPTURE plan")
    preamp = json.loads((folder / "preamp.json").read_text(encoding="utf-8"))
    if not isinstance(preamp, list) or len(preamp) != 2 or not all("sensitivity_index" in item for item in preamp):
        raise ValueError("expected both OCTA-CAPTURE preamp records")
    destination = folder / "extracted"
    if destination.exists():
        raise FileExistsError(f"{destination} already exists")

    with TemporaryDirectory(prefix=".sr18-extract-", dir=folder) as temporary:
        output_dir = Path(temporary) / "extracted"
        output_dir.mkdir()
        with wave.open(str(source), "rb") as wav:
            if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), wav.getnframes()) != (RATE, 2, PCM_WIDTH, frames):
                raise ValueError("expected the complete 44.1 kHz 24-bit stereo capture")
            wav.setpos(RATE // 10)
            noise = [rms(samples) for samples in stereo_pcm(wav.readframes(2 * RATE // 5))]
            thresholds = [max(level * 4, FULL_SCALE * 10 ** (-80 / 20)) for level in noise]
            rows = write_takes(wav, plan["takes"], thresholds, output_dir / "takes")
        manifest = {
            "sample_rate_hz": RATE, "octa_inputs": plan["inputs"], "channels": 2, "pcm_bits": 24,
            "source_frame_count": frames, "jack_period_frames": period, "xruns": 0, "dropped_midi_events": 0,
            "profile": plan.get("profile", "stock"), "pad_properties": plan.get("pad_properties", {}),
            "effect_properties": plan.get("effect_properties", {}), "preamp": preamp,
            "baseline_dbfs": [dbfs(level) for level in noise],
            "tail_threshold_dbfs": [dbfs(level) for level in thresholds],
            "capture_sha256": file_hash(source), "events_sha256": file_hash(folder / "events.txt"),
            "plan_sha256": file_hash(plan_path), "samples": rows,
        }
        if "program_change_channels" in plan:
            manifest["program_change_channels"] = plan["program_change_channels"]
        if "rom_sha256" in plan:
            manifest["rom_sha256"] = plan["rom_sha256"]
        with (output_dir / "manifest.json").open("w", encoding="utf-8") as output:
            json.dump(manifest, output, indent=2)
            output.write("\n")
        output_dir.rename(destination)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Local recording and capture plan directory")
    args = parser.parse_args()
    try:
        rows = extract(args.folder)
    except (OSError, ValueError, KeyError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(f"{sum(row['usable'] for row in rows)}/{len(rows)} usable takes, "
          f"{sum(not row['attack_detected'] for row in rows)} missing attacks, "
          f"{sum(row['clipped'] for row in rows)} clipped, "
          f"{sum(row['tail_above_threshold'] for row in rows)} unfinished tails")


if __name__ == "__main__":
    main()
