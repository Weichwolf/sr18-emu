#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Prepare and replay the same SR-18 score offline and on native CoreMIDI."""

import argparse
from pathlib import Path
import re
import signal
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


def live(prefix, sender, directory, score, timeout, frames):
    path = directory / "live.log"
    command = [*prefix, "--startup-watchdog", str(timeout)]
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
        replay = subprocess.run([sender, score], capture_output=True, text=True, timeout=63)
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
    if rate is None or measured is None:
        raise RuntimeError(f"CoreAudio did not report playback results. See {path}")
    device_rate, granted, requested = map(int, rate.groups())
    largest, underruns, received, late, dropped, uart, outgoing, compiled, discontinuities = map(
        int, measured.groups())
    print(f"{device_rate} Hz, {granted}/{requested} granted/requested frames, "
          f"{largest} largest callback, {received}/{sent} MIDI packets, {late} late, "
          f"{dropped}/{uart}/{outgoing} CoreMIDI/UART/output drops, {underruns} underruns, "
          f"{compiled} preparation periods, {discontinuities} clock discontinuities. Log: {path}")
    return int(emulator.returncode != 0 or received != sent or largest == 0 or underruns != 0 or
               dropped != 0 or uart != 0 or outgoing != 0 or compiled != 0 or discontinuities != 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary_dir", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("score", type=Path)
    parser.add_argument("--audio-buffer", type=int)
    parser.add_argument("--startup-watchdog", type=int, default=600)
    parser.add_argument("--live-only", action="store_true", help="Reuse a score already prepared")
    args = parser.parse_args()
    scratch = Path(__file__).resolve().parents[1] / "build/local"
    scratch.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="coreaudio-load-", dir=scratch))
    print(f"CoreAudio load test files: {directory}", flush=True)
    prefix = [args.binary_dir / "sr18-emu", "--profile", args.profile]
    if not args.live_only:
        offline(prefix, directory, args.score, args.startup_watchdog)
    return live(prefix, args.binary_dir / "sr18-coremidi-replay", directory, args.score,
                args.startup_watchdog, args.audio_buffer)


if __name__ == "__main__":
    raise SystemExit(main())
