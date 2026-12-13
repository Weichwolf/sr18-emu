# SPDX-License-Identifier: GPL-3.0-only
"""Check cumulative pad edits and capture identity."""

from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pad_controls import plan, strikes
from sample_capture import RATE, pad_selection, property_message, write_plan


class ControlTest(unittest.TestCase):
    def test_six_strikes_keep_note_lengths_and_restore_preset(self):
        for layer in ("drum", "percussion"):
            events, meta = plan(90, layer, 11, -3)
            self.assertEqual(events, sorted(events))
            edits = [{}, {40: 72, 41: 50}, {42: -3}, {43: 0}, {44: 0}, {46: 99}]
            self.assertEqual([t["edit"] for t in meta["takes"]], edits)
            for take in meta["takes"]:
                frame = take["midi_frame"]
                self.assertEqual(take["note_off_frame"] - frame, RATE * 650 // 1000)
                self.assertIn((frame, 3, 0x99, take["note"], 112), events)
                self.assertIn((take["note_off_frame"], 3, 0x89, take["note"], 0), events)
                if take["edit"]:
                    for delay, fields in [(2, pad_selection(layer, 11)), (1, take["edit"])]:
                        message = property_message(fields)
                        self.assertIn((frame - delay * RATE // 5, len(message), *message), events)
            self.assertIn((2, 0xc9, 0), [event[1:] for event in events if event[0] > frame])
            self.assertLess(events[-1][0], meta["seconds"] * RATE)

    def test_invalid_controls(self):
        for args in [(100, "drum", 1, 0), (0, "bass", 1, 0), (0, "drum", 0, 0),
                     (0, "percussion", 1, 13), (0, "drum", 1, True)]:
            with self.assertRaises(ValueError):
                plan(*args)

    def test_regenerated_schedule_and_strike_labels(self):
        events, meta = plan(99, "percussion", 12, 0, 1450, 3000)
        manifest = json.loads(json.dumps(meta))
        manifest["samples"] = [dict(t, sha256=str(i)) for i, t in enumerate(manifest["takes"])]
        with TemporaryDirectory() as root, patch("pad_controls.verified_capture") as verify:
            folder = Path(root) / "controls"
            write_plan(folder, events, meta, 10, 0, meta["program_change_channels"])
            verify.return_value = manifest
            self.assertEqual(strikes(folder, events, meta)[1], manifest["samples"])
            for change in (dict(sha256="0"), dict(edit={"42": 2}), dict(pad=10)):
                verify.return_value = deepcopy(manifest)
                verify.return_value["samples"][2].update(change)
                with self.assertRaises(ValueError):
                    strikes(folder, events, meta)
            verify.return_value = manifest
            with self.assertRaisesRegex(ValueError, "sequence"):
                strikes(folder, events[:-1], meta)
            with self.assertRaisesRegex(ValueError, "sequence"):
                strikes(folder, events, dict(meta, seconds=1))

    @unittest.skipUnless(find_spec("numpy"), "NumPy required for control fitting")
    def test_analysis_uses_centered_reference_and_adjacent_changes(self):
        import wave

        from capture_audio import extract
        from pad_controls import analyze

        with TemporaryDirectory() as root:
            folder = Path(root) / "probe"
            events, meta = plan(4, "percussion", 11, 0)
            write_plan(folder, events, meta, 10, 0, meta["program_change_channels"])
            frames = meta["seconds"] * RATE
            (folder / "capture.log").write_text(
                f"JACK period 512\nWrote {frames} frames, 0 xruns, 0 dropped MIDI events\n")
            (folder / "preamp.json").write_text(json.dumps([{"sensitivity_index": 28}] * 2))
            pcm = bytearray(frames * 6)
            for i, (take, level) in enumerate(zip(meta["takes"], [16, 16, 8, 8, 16, 16], strict=True)):
                start = 6 * (take["midi_frame"] + 800 + i)
                burst = bytes((0, 0, level)) * 1024
                pcm[start:start + len(burst)] = burst
            with wave.open(str(folder / "octa-5-6-raw.wav"), "wb") as raw:
                raw.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                raw.writeframes(pcm)
            extract(folder)
            with patch("fit_kit_levels.level_table", return_value=[i * i for i in range(100)]):
                result = analyze(folder, folder / "events.txt", events, meta)
                shared = analyze(folder, folder / "events.txt", events, meta, shared_onset=True)
            self.assertEqual(result["mix"]["candidates"], [dict(level=72, pan=50)])
            self.assertEqual(shared["mix"]["candidates"], result["mix"]["candidates"])
            for row in [shared["mix"], *shared["changes"]]:
                self.assertEqual(row["window_onset"], min(row["detected_onsets"]))
            for row, gain in zip(result["changes"], [-6.0206, 0, 6.0206, 0], strict=True):
                self.assertAlmostEqual(row["gain_db"], gain, places=3)
                self.assertIsNone(row["second"])

    @unittest.skipUnless(find_spec("numpy"), "NumPy required for control fitting")
    def test_full_alignment_preserves_stereo_pan_on_a_pitched_strike(self):
        import numpy as np
        from fit_pad_mix import fit_pair, pan_ratios
        from match_preset_audio import CLIP_FRAMES

        def tones(offset):
            t = np.arange(CLIP_FRAMES) + offset
            left = np.sin(2 * np.pi * .35 * t) * np.exp(-t / 1500)
            right = .4 * np.sin(2 * np.pi * .29 * t)
            return np.column_stack((left, right))

        ratios = pan_ratios([i * i for i in range(100)], 72, 50)
        observed = tones(.5) * ratios[80, 24]
        fit = fit_pair(tones(0), observed, ratios, .12, short_attack=True, exhaustive=True)
        self.assertEqual(fit["delay_frames"], .5)
        self.assertEqual(fit["candidates"], [dict(level=80, pan=24)])
