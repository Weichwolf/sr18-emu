#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Prepare and replay the same SR-18 score offline and on native CoreMIDI."""

import argparse
from bisect import bisect_right
import math
from pathlib import Path
import re
import signal
import statistics
import struct
import subprocess
import tempfile
import time
import wave


def stop(process):
    if process.poll() is None:
        process.send_signal(signal.SIGINT)
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)


def offline(prefix, directory, score, timeout):
    with (directory / "prepare.log").open("w") as log:
        subprocess.run([*prefix, "--prepare", "--midi", score, "--tail", "0",
                        "--startup-watchdog", str(timeout)],
                       stdout=log, stderr=log, check=True, timeout=timeout + 10)
    path = directory / "offline.wav"
    with (directory / "offline.log").open("w") as log:
        subprocess.run([*prefix, "--midi", score, "--wav", path, "--tail", "0",
                        "--startup-watchdog", str(timeout)],
                       stdout=log, stderr=log, check=True, timeout=timeout + 10)
    with wave.open(str(path), "rb") as wav:
        if wav.getnchannels() != 2 or wav.getframerate() != 44100 or wav.getsampwidth() != 3:
            raise RuntimeError("Offline render is missing the 44.1 kHz stereo stream")
        if not any(wav.readframes(wav.getnframes())):
            raise RuntimeError("The offline render of the score is silent")


def latency(capture, sender_output, device_rate, requested, granted, largest):
    if (requested, granted, largest) != (48, 48, 48):
        raise RuntimeError("The latency test requires a 48-frame CoreAudio grant and callback")
    notes = [int(value) for value in re.findall(r"^Note On host ticks: (\d+)$",
                                                 sender_output, re.MULTILINE)]
    if not notes:
        raise RuntimeError("The latency score has no Note On timestamps")
    slices = []
    with capture.open("rb") as stream:
        rate, numer, denom = map(int, stream.readline().split())
        if rate != device_rate or numer <= 0 or denom <= 0:
            raise RuntimeError("Invalid CoreAudio capture clock")
        nanoseconds_per_tick = numer / denom
        nanoseconds_per_frame = 1e9 / rate
        header = struct.Struct("=QI")
        while raw := stream.read(header.size):
            ticks, frames = header.unpack(raw)
            if not 0 < frames <= largest or (slices and ticks <= slices[-1][0]):
                raise RuntimeError("Invalid CoreAudio capture slice")
            samples = tuple(struct.iter_unpack("=ff", stream.read(frames * 8)))
            if len(samples) != frames:
                raise RuntimeError("Truncated CoreAudio capture slice")
            slices.append((ticks, samples))
    timestamps = [ticks for ticks, _ in slices]
    delays = []
    for note in notes:
        onset = None
        start = note - 5e6 / nanoseconds_per_tick
        index = bisect_right(timestamps, start) - 1
        if index < 0:
            raise RuntimeError("Capture began after the first onset search window")
        # A peak at or above -60 dBFS marks the start of the digital PCM attack.
        for ticks, samples in slices[index:]:
            elapsed = (ticks - note) * nanoseconds_per_tick
            if elapsed >= 40e6:
                break
            for frame, (left, right) in enumerate(samples):
                offset = elapsed + frame * nanoseconds_per_frame
                if -5e6 <= offset < 40e6 and max(abs(left), abs(right)) >= 0.001:
                    onset = offset
                    break
            if onset is not None:
                break
        if onset is None or onset < 0:
            raise RuntimeError(f"No isolated PCM attack after Note On at tick {note}")
        delays.append(onset / 1e6)
    delays.sort()
    p99 = delays[math.ceil(0.99 * len(delays)) - 1]
    print(f"CoreMIDI Note On to CoreAudio PCM attack, {len(delays)} strikes, "
          f"median {statistics.median(delays):.3f} ms, p99 {p99:.3f} ms, "
          f"max {delays[-1]:.3f} ms, threshold -60 dBFS")


def live(prefix, sender, directory, score, timeout, frames, capture_latency):
    path = directory / "live.log"
    command = [*prefix, "--startup-watchdog", str(timeout)]
    replay_command = [sender, score]
    capture = directory / "coreaudio.pcm"
    if capture_latency:
        command.extend(("--coreaudio-capture", capture))
        replay_command.append("--note-timestamps")
    if frames is not None:
        command.extend(("--audio-buffer", str(frames)))
    with path.open("w") as log:
        emulator = subprocess.Popen(command, stdout=log, stderr=log)
    try:
        until = time.monotonic() + timeout + 2
        while "Live MIDI input active:" not in path.read_text(errors="replace"):
            if emulator.poll() is not None or time.monotonic() >= until:
                raise RuntimeError(f"CoreAudio did not become ready. See {path}")
            time.sleep(0.01)
        replay = subprocess.run(replay_command, capture_output=True, text=True, timeout=63)
        (directory / "sender.log").write_text(replay.stdout + replay.stderr, encoding="utf-8")
        if replay.returncode != 0:
            raise RuntimeError(f"CoreMIDI replay failed: {replay.stderr.strip()}")
        sent = int(replay.stdout.rsplit(":", 1)[-1])
    finally:
        stop(emulator)

    output = path.read_text(errors="replace")
    rate = re.search(r"CoreAudio live at (\d+) Hz / (\d+) device frames \(requested (\d+)\)", output)
    measured = re.search(r"CoreAudio largest callback: (\d+) frames, underruns: (\d+), "
                         r"MIDI packets: (\d+), late: (\d+), dropped: (\d+), "
                         r"dropped UART bytes: (\d+), dropped MIDI output: (\d+), "
                         r"preparation periods: (\d+), clock discontinuities: (\d+)", output)
    timing = re.search(r"p99 render: (>=)?(\d+) us", output)
    if rate is None or measured is None or timing is None:
        raise RuntimeError(f"CoreAudio did not report playback results. See {path}")
    device_rate, granted, requested = map(int, rate.groups())
    largest, underruns, received, late, dropped, uart, outgoing, compiled, discontinuities = map(
        int, measured.groups())
    print(f"{device_rate} Hz, {granted}/{requested} granted/requested frames, "
          f"{largest} largest callback, {received}/{sent} MIDI packets, {late} late, "
          f"{dropped}/{uart}/{outgoing} CoreMIDI/UART/output drops, {underruns} underruns, "
          f"{compiled} preparation periods, {discontinuities} clock discontinuities, "
          f"render p99 {timing[1] or ''}{timing[2]} µs. Log: {path}")
    failed = (emulator.returncode != 0 or received != sent or largest == 0 or underruns != 0 or
              dropped != 0 or uart != 0 or outgoing != 0 or compiled != 0 or discontinuities != 0)
    if capture_latency and not failed:
        latency(capture, replay.stdout, device_rate, requested, granted, largest)
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary_dir", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("score", type=Path)
    parser.add_argument("--audio-buffer", type=int)
    parser.add_argument("--startup-watchdog", type=int, default=600)
    parser.add_argument("--live-only", action="store_true", help="Reuse a score already prepared")
    parser.add_argument("--latency", action="store_true",
                        help="Measure the isolated hi-hat score at 48 device frames")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / "build/local"
    scratch.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="coreaudio-load-", dir=scratch))
    print(f"CoreAudio load test files: {directory}", flush=True)
    prefix = [args.binary_dir / "sr18-emu", "--profile", args.profile]
    if not args.live_only:
        offline(prefix, directory, args.score, args.startup_watchdog)
    return live(prefix, args.binary_dir / "sr18-coremidi-replay", directory, args.score,
                args.startup_watchdog, args.audio_buffer, args.latency)


if __name__ == "__main__":
    raise SystemExit(main())
