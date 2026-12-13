#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fit a mono or stereo one-shot to an indexed dry SR-18 pad capture."""

import argparse
from fractions import Fraction
import json
import math
from numbers import Real
from pathlib import Path
import wave

import numpy as np

from bass_source import Q15, apply_gain_curve, encode, fit_source, read_held
from capture_audio import FULL_SCALE, PRE_ROLL, RATE, file_hash, stereo_pcm, validate_manifest
from match_preset_audio import ALIGNMENT, FFT_FRAMES, PHASES, WINDOW, ReferenceAudio, load_attack
from pcm_edges import zero_crossings
from resample_pcm import resample
from sound_rom import PLAYER_RATE


def remove_rumble(audio, cutoff):
    """Apply a zero-phase high-pass response to the held capture on both channels."""
    if not 0 < cutoff < RATE / 2:
        raise ValueError("invalid high-pass frequency")
    # Keep the circular boundary at least a second away from the retained interval.
    size = 1 << (len(audio) + RATE - 1).bit_length()
    frequency = np.fft.rfftfreq(size, d=1 / RATE)
    power = frequency ** 4
    response = power / (power + float(cutoff) ** 4)
    spectrum = np.fft.rfft(audio, n=size, axis=0)
    return np.fft.irfft(spectrum * response[:, None], n=size, axis=0)[:len(audio)]


def compensate_envelope(audio, pcm, rate, gain_db):
    """Estimate local interpolation loss on the player grid with linked stereo gain."""
    if pcm.shape[1] == 1:
        audio = audio.mean(axis=1, keepdims=True)
    target = resample(audio, Fraction(PLAYER_RATE, RATE)).astype(float)
    step = rate * Q15 // PLAYER_RATE
    count = min(len(target), (len(pcm) - 1) * Q15 // step)
    grid = np.arange(count) * step / Q15
    frames = np.arange(len(pcm))
    played = np.column_stack([np.interp(grid, frames, channel) for channel in pcm.T])
    played /= Q15 * 10 ** (gain_db / 20)
    # Interpolate between full 25 ms windows. Leave the noise floor alone.
    width = PLAYER_RATE // 40
    starts = np.arange(0, count - width + 1, width)
    if not len(starts):
        return pcm

    def power(signal):
        blocks = signal[:len(starts) * width].reshape(len(starts), -1)
        return np.mean(blocks ** 2, axis=1)

    original = power(target)
    rendered = power(played)
    ratio = np.ones_like(original)
    np.divide(original, rendered, out=ratio, where=(original >= 1e-8) & (rendered > 0))
    gains = np.clip(np.sqrt(ratio), 1, 10 ** (2 / 20))
    correction = np.interp(frames, grid[starts + width // 2], gains)
    result = np.rint(pcm * correction[:, None])
    if np.max(np.abs(result)) > 32767:
        raise ValueError("envelope correction would clip")
    return result.astype("<i2")


def splice_tail(prefix, longer, rate, *, offset, start, stop, end, reject_below_hz=0):
    """Join two fits on a common frame grid, retaining float precision for subsequent gain."""
    if (prefix.ndim != 2 or longer.ndim != 2 or prefix.shape[1] not in (1, 2)
            or prefix.shape[1] != longer.shape[1] or not np.isfinite(prefix).all()
            or not np.isfinite(longer).all()):
        raise ValueError("expected finite PCM with matching channel counts")
    if (not all(isinstance(i, int) for i in (offset, start, stop, end))
            or not 0 <= start < stop - 1 < len(prefix) or not stop <= end
            or start + offset < 0 or end + offset > len(longer)):
        raise ValueError("crossfade or requested tail exceeds available frames")
    if not 0 <= reject_below_hz < rate / 2:
        raise ValueError("invalid tail cutoff")
    if reject_below_hz:
        spectrum = np.fft.rfft(longer, axis=0)
        spectrum[np.fft.rfftfreq(len(longer), 1 / rate) <= reject_below_hz] = 0
        longer = np.fft.irfft(spectrum, len(longer), axis=0)
    joined = np.empty((end, prefix.shape[1]), dtype=np.float64)
    joined[:start] = prefix[:start]
    joined[start:] = longer[start + offset:end + offset]
    weight = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, stop - start)))[:, None]
    joined[start:stop] = prefix[start:stop] * (1 - weight) + joined[start:stop] * weight
    return joined


def extend_wav(path, longer, rate, splice_frames):
    """Scale a longer anchor to a stored fit with one linked gain across channels."""
    offset, start, stop, end = splice_frames
    with wave.open(str(path), "rb") as source:
        channels = source.getnchannels()
        frames = source.getnframes()
        if source.getframerate() != rate or source.getsampwidth() != 2 or channels != longer.shape[1]:
            raise ValueError("stored fit must match the anchor rate and channels and use PCM16")
        raw = source.readframes(frames)
    if frames < 4 or len(raw) != frames * channels * 2 or offset < 0 or not frames < end <= len(longer) - offset:
        raise ValueError("expected a complete prefix and a longer aligned anchor")
    prefix = np.frombuffer(raw, dtype="<i2").reshape(frames, channels).astype(float)
    aligned = longer[offset:].astype(float)
    # Use the attack to catch a wrong source or offset before fitting the full overlap.
    for left, right in zip(prefix[:frames // 2].T, aligned[:frames // 2].T, strict=True):
        x, y = left - left.mean(), right - right.mean()
        norm = np.linalg.norm(x) * np.linalg.norm(y)
        if not np.isfinite(norm) or norm == 0 or (x @ y) / norm < .995:
            raise ValueError("stored attack does not match the longer anchor")
    overlap = aligned[:frames].ravel()
    scale = (prefix.ravel() @ overlap) / (overlap @ overlap)
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("expected positive anchor gain")
    return splice_tail(prefix, aligned * scale, rate, offset=0, start=start, stop=stop, end=end)


def remove_tail_offset(pcm, rate, start_ms):
    """Fade in subtraction of a centered local mean on the stored frame grid."""
    half = max(1, round(rate * .005))
    ramp = 4 * half
    first = round(start_ms * rate / 1000)
    if start_ms < 0 or first + ramp >= len(pcm):
        raise ValueError("tail correction needs room for the 20 ms fade")
    kernel = np.ones(2 * half + 1) / (2 * half + 1)
    padded = np.pad(pcm.astype(float), ((half, half), (0, 0)), mode="reflect")
    mean = np.column_stack([np.convolve(channel, kernel, "valid") for channel in padded.T])
    mix = np.clip((np.arange(len(pcm)) - first) / ramp, 0, 1)
    adjusted = np.rint(pcm - mean * mix[:, None])
    if np.any((adjusted < -32768) | (adjusted > 32767)):
        raise ValueError("tail correction would clip")
    return adjusted.astype("<i2")


def encode_anchor(audio, rate, gain_db, *, stereo=False):
    """Reproduce the original anchor fit over a longer capture interval."""
    if not 2 <= rate <= PLAYER_RATE or not math.isfinite(gain_db):
        raise ValueError("invalid anchor rate or gain")
    channels = audio if stereo else audio.mean(axis=1, keepdims=True)
    native = resample(channels, Fraction(PLAYER_RATE, RATE)).astype(float)
    step = rate * Q15 // PLAYER_RATE
    if len(native) < 2 or not step:
        raise ValueError("anchor interval too short")
    if rate == PLAYER_RATE:
        fitted = native
    else:
        # Include the right interpolation neighbour of the last player frame.
        count = (len(native) - 1) * step // Q15 + 2
        prior = resample(channels, Fraction(rate, RATE))[:count].astype(float)
        prior = np.pad(prior, ((0, count - len(prior)), (0, 0)))
        fitted = np.column_stack([fit_source(signal, seed, rate)
                                  for signal, seed in zip(native.T, prior.T, strict=True)])
    pcm = np.rint(fitted * Q15 * 10 ** (gain_db / 20))
    if np.any((pcm < -32768) | (pcm > 32767)):
        raise ValueError("anchor PCM would clip")
    frames, count = pcm.shape
    _, planes, _ = zero_crossings(pcm.T.astype("<i2").tobytes(), frames, count, rate, None)
    return np.frombuffer(planes, dtype="<i2").reshape(count, -1).T


def dry_take(manifest_path, digest):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    validate_manifest(manifest_path, manifest)
    matches = [row for row in manifest["samples"] if row["sha256"] == digest]
    if manifest["profile"] != "dry" or len(matches) != 1:
        raise ValueError("expected one dry recording")
    take = matches[0]
    if (not take["usable"] or take["layer"] not in ("drum", "percussion")
            or take.get("requested_multisample_index") is None):
        raise ValueError("expected a complete indexed pad take")
    return manifest, take


def anchor_gain_db(manifest, take, gains):
    """Translate the dry level 72, velocity 80 calibration to this indexed drum strike."""
    from sample_capture import DRY_EFFECT_PROPERTIES, dry_pad_properties

    layer, velocity = take["layer"], take["velocity"]
    level = manifest["pad_properties"].get("40")
    if (manifest["profile"] != "dry" or layer not in ("drum", "percussion")
            or type(level) is not int or not 1 <= level <= 99
            or type(velocity) is not int or not 1 <= velocity <= 127):
        raise ValueError("expected a dry drum strike with audible level and velocity")
    controls = {str(k): v for k, v in dry_pad_properties(layer).items()}
    controls["40"] = level
    if (manifest["pad_properties"] != controls
            or manifest["effect_properties"] != {str(k): v for k, v in DRY_EFFECT_PROPERTIES.items()}):
        raise ValueError("expected centered dry controls without transposition")
    inputs = manifest.get("preamp", [])
    if (len(inputs) != 2 or any(channel["sensitivity_index"] != 28 or channel["phase_inverted"]
                                or channel["low_cut"] or channel["compressor"]["enabled"]
                                for channel in inputs)):
        raise ValueError("expected calibrated OCTA-CAPTURE inputs at 28 without processing")
    return (13.464995931538521 + 20 * math.log10(80 / velocity)
            - 20 * math.log10(gains[level] / gains[72]))


def calibrated_anchor_gain(path, digests, gains):
    """Verify the level and velocity of each selected strike against the MIDI schedule."""
    from bass_velocity import indexed_events
    from sample_capture import DRY_EFFECT_PROPERTIES, dry_pad_properties, property_message, sound_message

    manifest, first = dry_take(path, digests[0])
    gain = anchor_gain_db(manifest, first, gains)
    schedule = path.parents[1] / "events.txt"
    if file_hash(schedule) != manifest["events_sha256"]:
        raise ValueError("changed dry capture schedule")
    events = indexed_events(schedule)
    settings = dry_pad_properties(first["layer"])
    settings[40] = manifest["pad_properties"]["40"]
    controls = [sound_message(first["layer"], first["pad"], first["requested_multisample_index"]),
                property_message(settings), property_message(DRY_EFFECT_PROPERTIES)]
    for digest in digests:
        _, take = dry_take(path, digest)
        if take["velocity"] != first["velocity"]:
            raise ValueError("inconsistent dry strike velocity")
        channel = take["channel"] - 1
        on = take["midi_frame"], bytes((0x90 + channel, take["note"], take["velocity"]))
        off = take["note_off_frame"], bytes((0x80 + channel, take["note"], 0))
        if events.get(on) != controls or events.get(off) != controls:
            raise ValueError("dry strike does not match the calibrated MIDI schedule")
    return gain


def trim_anchor_preroll(pcm):
    """Start at the last shared zero before either channel exceeds −60 dB relative to peak."""
    amplitude = np.max(np.abs(pcm.astype(np.float64)), axis=1)
    active = np.flatnonzero(amplitude > amplitude.max() * .001)
    if not active.size:
        raise ValueError("silent anchor")
    zeros = np.flatnonzero(amplitude[:active[0]] == 0)
    if not zeros.size:
        raise ValueError("no common zero before the attack")
    return pcm[zeros[-1]:]


def shape_anchor(audio, *, response=None, tail_response=None, blend_ms=None, tail_gain_db=0):
    """Apply linked zero-phase spectral corrections to the aligned mean before PCM fitting."""
    if (not isinstance(tail_gain_db, Real) or isinstance(tail_gain_db, bool)
            or not math.isfinite(tail_gain_db) or abs(tail_gain_db) > 60
            or (blend_ms is not None) != (tail_response is not None or tail_gain_db != 0)):
        raise ValueError("expected blend interval for a tail response or gain change")
    if blend_ms is not None:
        if (not isinstance(blend_ms, (list, tuple)) or len(blend_ms) != 2
                or any(type(t) not in (int, float) for t in blend_ms)):
            raise ValueError("expected two blend times in ms")
        start, stop = blend_ms
        if not 0 <= start < stop <= len(audio) * 1000 / RATE:
            raise ValueError("expected increasing blend times inside the anchor")
        mix = np.clip((np.arange(len(audio)) / RATE - start / 1000) / ((stop - start) / 1000), 0, 1)
        mix = mix[:, None]

    if response is not None or tail_response is not None:
        size = 1 << (len(audio) + RATE - 1).bit_length()
        frequencies = np.fft.rfftfreq(size, 1 / RATE)
        spectrum = np.fft.rfft(audio, size, axis=0)

        def filtered(points):
            curve = np.asarray(points)
            if (curve.ndim != 2 or curve.shape[1] != 2 or len(curve) < 2
                    or curve.dtype.kind not in "iuf" or not np.isfinite(curve).all()
                    or np.any(np.abs(curve[:, 1].astype(float)) > 60)
                    or curve[0, 0] != 0 or curve[-1, 0] != RATE / 2 or np.any(np.diff(curve[:, 0]) <= 0)):
                raise ValueError("expected increasing Hz/dB points from DC through Nyquist")
            db = np.interp(frequencies, curve[:, 0], curve[:, 1])
            return np.fft.irfft(spectrum * 10**(db[:, None] / 20), size, axis=0)[:len(audio)]

        if response is not None:
            audio = filtered(response)
        if tail_response is not None:
            audio = (1 - mix) * audio + mix * filtered(tail_response)
    if tail_gain_db:
        audio = audio * 10**(tail_gain_db * mix / 20)
    return audio


def refine_shift(reference, observation, offset):
    """Fit a shared stereo delay within one phase step using the 60 ms attack."""
    part = slice(ALIGNMENT, ALIGNMENT + WINDOW)
    base = np.fft.rfft(reference.astype(float), FFT_FRAMES, axis=0)
    omega = 2j * np.pi * np.fft.rfftfreq(FFT_FRAMES)[:, None]
    target = observation[part].astype(float)
    target -= target.mean(axis=0)
    delay = offset
    for _ in range(4):
        shifted = base * np.exp(delay * omega)
        x = np.fft.irfft(shifted, axis=0)[part]
        x -= x.mean(axis=0)
        slope = np.fft.irfft(shifted * omega, axis=0)[part]
        slope -= slope.mean(axis=0)
        norm = np.sum(slope ** 2)
        if not norm > 0:
            raise ValueError("missing reference attack")
        step = np.sum((target - x) * slope) / norm
        delay = np.clip(delay + step, offset - 1 / PHASES, offset + 1 / PHASES)
    x = np.fft.irfft(base * np.exp(delay * omega), axis=0)[part]
    x -= x.mean(axis=0)
    power, reference_power = np.sum(target ** 2), np.sum(x ** 2)
    if not min(power, reference_power) > 0:
        raise ValueError("missing attack power")
    correlation = np.sum(x * target) / np.sqrt(reference_power * power)
    return delay, correlation, 10 * np.log10(power / reference_power)


def aligned_repeats(path, digests, duration_ms, *, stereo=False, highpass_hz=None, refine=False):
    """Align dry repeats on the capture grid, preserving five ms before the attack."""
    if len(set(digests)) != len(digests) or len(digests) < 2 or duration_ms <= 0:
        raise ValueError("expected distinct repeats and a positive anchor duration")
    frames = round(duration_ms * RATE / 1000)
    clips = []
    fields = ("layer", "requested_multisample_index", "velocity", "note", "channel", "kit", "pad")
    for digest in digests:
        _, take = dry_take(path, digest)
        identity = tuple(take[field] for field in fields)
        attack, onset = load_attack(path, take)
        if not clips:
            expected = identity
            first_attack = attack
            reference = ReferenceAudio([attack])
        if identity != expected:
            raise ValueError("dry repeats must use the same sound, pad and velocity")
        shift, early, _, gain = reference.compare(attack, fractional=True)
        delay, similarity, gain_db = shift[0], early[0], gain[0]
        if refine:
            delay, similarity, gain_db = refine_shift(first_attack, attack, delay)
        if not similarity >= 0.999 or not abs(gain_db) <= 0.02:
            raise ValueError("inconsistent attack or gain across dry repeats")
        start = onset - RATE // 200
        gate = PRE_ROLL + take["note_off_frame"] - take["midi_frame"]
        if (start < 0 or start + frames > take["frames"] or start - delay < PRE_ROLL
                or start + frames - delay > gate):
            raise ValueError("aligned anchor outside the held note")
        with wave.open(str(path.parent / take["file"]), "rb") as wav:
            raw = wav.readframes(wav.getnframes())
        audio = np.asarray(stereo_pcm(raw), dtype=float).T / FULL_SCALE
        if not stereo:
            audio = audio.mean(axis=1, keepdims=True)
        if highpass_hz is not None:
            # Remove the baseline before zero padding so the recording edge
            # cannot turn a DC offset into an artificial low-frequency attack.
            audio -= audio[:PRE_ROLL].mean(axis=0)
            audio = remove_rumble(audio, highpass_hz)
        phase = np.exp(-2j * np.pi * np.fft.rfftfreq(len(audio)) * delay)
        shifted = np.fft.irfft(np.fft.rfft(audio, axis=0) * phase[:, None], len(audio), axis=0)
        clips.append(shifted[start:start + frames])
    mean = np.mean(clips, axis=0)
    if any(not np.corrcoef(mean.ravel(), clip.ravel())[0, 1] >= 0.999 for clip in clips):
        raise ValueError("inconsistent waveforms across aligned repeats")
    return clips, mean


def average_anchor(path, digests, rate, gain_db, duration_ms, *, stereo=False, highpass_hz=None,
                   shaping=None, refine=False, compensate=False):
    """Average phase-aligned dry repeats before fitting a single one-shot."""
    _, mean = aligned_repeats(path, digests, duration_ms, stereo=stereo, highpass_hz=highpass_hz, refine=refine)

    if shaping is not None:
        if not isinstance(shaping, dict) or not shaping or shaping.keys() - {
                "response", "tail_response", "blend_ms", "tail_gain_db"}:
            raise ValueError("invalid anchor shaping settings")
        mean = shape_anchor(mean, **shaping)
    pcm = encode_anchor(mean, rate, gain_db, stereo=stereo)
    return compensate_envelope(mean, pcm, rate, gain_db) if compensate else pcm


def fit_anchor(path, take, rate, gain_db, stereo, duration_ms):
    if duration_ms <= 0:
        raise ValueError("anchor fit requires a positive duration")
    _, onset = load_attack(path, take)
    first = max(PRE_ROLL, onset - RATE // 200)
    audio = read_held(path, take, first, round(duration_ms * RATE / 1000))
    return encode_anchor(audio, rate, gain_db, stereo=stereo)


def joined_anchors(path, digest, tail_path, tail_digest, *, rate, gain_db, stereo,
                   anchor_ms, tail_ms, splice_frames, cutoff_hz=0):
    """Keep both takes on the same PCM grid until the final gain and quantization."""
    first_manifest, attack = dry_take(path, digest)
    second_manifest, tail = dry_take(tail_path, tail_digest)
    for field in ("preamp", "pad_properties", "effect_properties"):
        if first_manifest.get(field) != second_manifest.get(field):
            raise ValueError(f"anchor recordings differ in {field}")
    for field in ("requested_multisample_index", "layer", "note", "velocity"):
        if field not in attack or attack[field] != tail.get(field):
            raise ValueError(f"anchor takes must agree on {field}")
    prefix = fit_anchor(path, attack, rate, gain_db, stereo, anchor_ms)
    longer = fit_anchor(tail_path, tail, rate, gain_db, stereo, tail_ms)
    offset, start, stop, end = splice_frames
    return splice_tail(prefix, longer, rate, offset=offset, start=start, stop=stop, end=end,
                       reject_below_hz=cutoff_hz)


def prepare(manifest_path, digest, rate, frames, gain_db, *, stereo=False, highpass_hz=None, compensate=False,
            anchor_ms=None):
    """Fit only held audio. The aligned ROM build chooses the final zero crossings."""
    _, take = dry_take(manifest_path, digest)
    if anchor_ms is not None:
        if frames is not None or highpass_hz is not None or compensate:
            raise ValueError("anchor fit requires a positive duration and unfiltered input")
        return fit_anchor(manifest_path, take, rate, gain_db, stereo, anchor_ms)
    if frames < 2:
        raise ValueError("expected at least two PCM frames")
    _, onset = load_attack(manifest_path, take)
    first = onset - RATE // 1000
    held = PRE_ROLL + take["note_off_frame"] - take["midi_frame"] - first
    audio = read_held(manifest_path, take, first, held)
    if highpass_hz is not None:
        audio = remove_rumble(audio, highpass_hz)
    # Both channels must use the same onset and playback grid to retain stereo phase.
    channels = np.split(audio, 2, axis=1) if stereo else [audio]
    pcm = np.column_stack([encode(channel, rate, frames, gain_db) for channel in channels])
    return compensate_envelope(audio, pcm, rate, gain_db) if compensate else pcm


def native_attack(attack, tail, rate, start_ms, end_ms):
    """Join two fits of one mono take before applying the ROM source gain."""
    if not 0 < rate < PLAYER_RATE or not 120 <= start_ms < end_ms < len(attack) * 1000 / PLAYER_RATE:
        raise ValueError("expected a lower-rate tail and a blend after the first 120 ms")
    if abs(len(attack) * rate / PLAYER_RATE - len(tail)) > 1:
        raise ValueError("expected fits of the same duration")
    if any(x.ndim != 1 or x.dtype != np.dtype("<i2") or x[0] or x[-1] for x in (attack, tail)):
        raise ValueError("expected mono PCM16 with zero endpoints")
    frames = np.arange(len(attack))
    step = rate * Q15 // PLAYER_RATE
    low = np.interp(frames * step / Q15, np.arange(len(tail)), tail)
    phase = np.clip((frames * 1000 / PLAYER_RATE - start_ms) / (end_ms - start_ms), 0, 1)
    weight = (1 - np.cos(np.pi * phase)) / 2
    result = np.rint((1 - weight) * attack + weight * low).astype("<i2")
    result[-1] = 0
    return result


def verify_attack(pcm, rate, reference):
    """Require both 60 ms attack windows to survive a tail refit byte for byte."""
    frames = round(rate * .120)
    with wave.open(str(reference), "rb") as source:
        channels = source.getnchannels()
        if (source.getframerate() != rate or source.getsampwidth() != 2
                or channels != pcm.shape[1]):
            raise ValueError("attack reference format differs from fitted PCM")
        original = source.readframes(frames)
    if frames < 1 or len(original) != frames * channels * 2 or len(pcm) < frames:
        raise ValueError("need 120 ms of PCM to verify the attack")
    if pcm[:frames].astype("<i2", copy=False).tobytes() != original:
        raise ValueError("tail refit changed the first 120 ms of PCM")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("digest", help="SHA-256 of the extracted WAV")
    parser.add_argument("output", type=Path)
    parser.add_argument("--rate", type=int, required=True, help="Stored PCM rate in Hz")
    length = parser.add_mutually_exclusive_group(required=True)
    length.add_argument("--frames", type=int, help="Stored frames per channel before alignment")
    length.add_argument("--anchor-ms", type=int, help="Refit an anchor using this many ms including lead-in")
    calibration = parser.add_mutually_exclusive_group(required=True)
    calibration.add_argument("--gain-db", type=float)
    calibration.add_argument("--anchor-firmware", type=Path,
                             help="Derive gain from dry drum level and velocity using the v1.02 loader")
    gain = parser.add_mutually_exclusive_group()
    gain.add_argument("--gain-point", type=float, nargs=2, action="append", metavar=("MS", "DB"),
                      help="Repeat for linked gain after fitting. Start at 0 ms and hold the last gain.")
    gain.add_argument("--stereo-gain-point", type=float, nargs=3, action="append",
                      metavar=("MS", "LEFT_DB", "RIGHT_DB"),
                      help="Repeat for separate channel gains starting at 0 ms. Requires --stereo.")
    parser.add_argument("--stereo", action="store_true", help="Fit left and right separately")
    parser.add_argument("--refine-delay", action="store_true",
                        help="Refine stereo alignment within a phase step when averaging repeats")
    parser.add_argument("--highpass-hz", type=int, help="Optional −6 dB frequency for low-frequency noise removal")
    parser.add_argument("--anchor-shaping", type=Path, metavar="JSON",
                        help="Apply linked Hz/dB curves and tail gain to averaged audio before fitting")
    parser.add_argument("--compensate", action="store_true", help="Correct local interpolation loss by up to 2 dB")
    parser.add_argument("--tail-dc-ms", type=int, help="Start removing local DC drift at this position in ms")
    parser.add_argument("--preserve-attack", type=Path, metavar="WAV",
                        help="Require the first 120 ms to match this earlier PCM fit exactly")
    parser.add_argument("--trim-preroll", action="store_true",
                        help="Trim an averaged anchor at a shared zero before the −60 dB attack threshold")
    join = parser.add_mutually_exclusive_group()
    join.add_argument("--average-with", action="append", metavar="SHA256",
                      help="Align and average another dry repeat in this manifest (repeatable)")
    join.add_argument("--tail-source", nargs=2, metavar=("MANIFEST", "SHA256"),
                      help="Join another dry take of the same layer, index, note and velocity")
    join.add_argument("--extend-wav", type=Path, metavar="WAV",
                      help="Extend an existing PCM16 fit with the longer anchor from this capture")
    parser.add_argument("--tail-anchor-ms", type=int, help="Held interval of the second take")
    parser.add_argument("--splice-frames", type=int, nargs=4, metavar=("OFFSET", "START", "STOP", "END"),
                        help="Signed tail offset, crossfade bounds and exclusive end on the stored grid")
    parser.add_argument("--tail-cutoff-hz", type=float, help="Remove frequencies through this bin on the tail")
    args = parser.parse_args()
    if args.anchor_shaping and not args.average_with:
        parser.error("--anchor-shaping requires --average-with")
    if args.trim_preroll and not args.average_with:
        parser.error("--trim-preroll requires --average-with")
    if args.stereo_gain_point and not args.stereo:
        parser.error("--stereo-gain-point requires --stereo")
    points = args.stereo_gain_point or args.gain_point
    if args.refine_delay and not args.average_with:
        parser.error("--refine-delay requires --average-with")
    try:
        if args.anchor_firmware:
            from fit_kit_levels import level_table

            if not args.average_with:
                parser.error("--anchor-firmware requires --average-with")
            args.gain_db = calibrated_anchor_gain(args.manifest, [args.digest, *args.average_with],
                                                  level_table(args.anchor_firmware.read_bytes()))
        if args.average_with:
            if not args.anchor_ms or any(v is not None for v in (
                    args.tail_anchor_ms, args.splice_frames, args.tail_cutoff_hz)):
                parser.error("--average-with requires --anchor-ms without splicing")
            shaping = json.loads(args.anchor_shaping.read_text()) if args.anchor_shaping else None
            if args.anchor_shaping and not isinstance(shaping, dict):
                parser.error("--anchor-shaping requires a JSON object")
            pcm = average_anchor(args.manifest, [args.digest, *args.average_with], args.rate,
                                 args.gain_db, args.anchor_ms, stereo=args.stereo, highpass_hz=args.highpass_hz,
                                 shaping=shaping, refine=args.refine_delay, compensate=args.compensate)
            if args.trim_preroll:
                pcm = trim_anchor_preroll(pcm)
        elif args.tail_source:
            if not (args.anchor_ms and args.tail_anchor_ms and args.splice_frames):
                parser.error("--tail-source requires --anchor-ms, --tail-anchor-ms and --splice-frames")
            if args.highpass_hz is not None or args.compensate:
                parser.error("joined anchors cannot use --highpass-hz or --compensate")
            path, digest = args.tail_source
            pcm = joined_anchors(args.manifest, args.digest, Path(path), digest, rate=args.rate,
                                 gain_db=args.gain_db, stereo=args.stereo, anchor_ms=args.anchor_ms,
                                 tail_ms=args.tail_anchor_ms, splice_frames=args.splice_frames,
                                 cutoff_hz=args.tail_cutoff_hz or 0)
        elif args.extend_wav:
            if not args.anchor_ms or not args.splice_frames:
                parser.error("--extend-wav requires --anchor-ms and --splice-frames")
            if args.tail_anchor_ms is not None or args.tail_cutoff_hz is not None:
                parser.error("second take settings require --tail-source")
            longer = prepare(args.manifest, args.digest, args.rate, None, args.gain_db,
                             stereo=args.stereo, highpass_hz=args.highpass_hz, compensate=args.compensate,
                             anchor_ms=args.anchor_ms)
            pcm = extend_wav(args.extend_wav, longer, args.rate, args.splice_frames)
        else:
            if any(v is not None for v in (args.tail_anchor_ms, args.splice_frames, args.tail_cutoff_hz)):
                parser.error("tail splice settings require --tail-source or --extend-wav")
            pcm = prepare(args.manifest, args.digest, args.rate, args.frames, args.gain_db,
                          stereo=args.stereo, highpass_hz=args.highpass_hz, compensate=args.compensate,
                          anchor_ms=args.anchor_ms)
        if points or args.tail_source or args.extend_wav:
            pcm = apply_gain_curve(pcm, args.rate, points or [(0, 0)])
        if args.tail_dc_ms is not None:
            pcm = remove_tail_offset(pcm, args.rate, args.tail_dc_ms)
        if args.preserve_attack:
            verify_attack(pcm, args.rate, args.preserve_attack)
        with args.output.open("xb") as stream, wave.open(stream, "wb") as output:
            output.setparams((pcm.shape[1], 2, args.rate, 0, "NONE", "uncompressed"))
            output.writeframes(pcm.tobytes())
    except (ValueError, KeyError, OSError, EOFError, wave.Error) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(dict(name=args.output.stem, wav=str(args.output.resolve()),
                          frames=[0, len(pcm)], sha256=file_hash(args.output)), indent=2))


if __name__ == "__main__":
    main()
