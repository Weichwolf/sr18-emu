# SPDX-License-Identifier: GPL-3.0-only
"""Check transient factory pad substitution and MIDI evidence."""

from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import extract, file_hash
from pad_index_probe import attack_candidates, compare, plan, verify_schedule
from sample_capture import RATE, sound_message, write_plan


class PadIndexTest(unittest.TestCase):
    def test_attack_suggestions_require_every_velocity_and_repeat(self):
        def take(velocity, index=179, rival=0.8):
            return dict(program=7, layer="drum", pad=4, velocity=velocity, usable=True, attack_leaders=[
                dict(index=index, attack_correlation=0.999),
                dict(index=180, attack_correlation=rival),
            ])

        rows = [take(v) for v in (48, 80, 112)]
        self.assertEqual(attack_candidates(rows), {(7, "drum", 4): 179})
        self.assertEqual(attack_candidates(rows[:-1]), {})
        for bad in (take(80, 178), take(48, rival=0.995), take(80, rival=float("nan")),
                    take(48) | {"usable": False}, take(80) | {"attack_leaders": []}):
            self.assertEqual(attack_candidates([*rows, bad]), {})

    @unittest.skipUnless(find_spec("numpy"), "NumPy is required for audio comparisons")
    def test_identical_short_hits_and_replaced_clip(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory) / "probe"
            events, meta = plan({(7, "drum", 4): 179})
            write_plan(folder, events, meta, 10, 0, meta["program_change_channels"])
            frames = meta["seconds"] * RATE
            (folder / "capture.log").write_text(
                f"JACK period 512\nWrote {frames} frames, 0 xruns, 0 dropped MIDI events\n")
            (folder / "preamp.json").write_text(json.dumps([{"sensitivity_index": 28}] * 2))
            pcm = bytearray(6 * frames)
            burst = b"\x00\x00\x10" * 1024
            for take in meta["takes"]:
                start = 6 * (take["midi_frame"] + 800)
                pcm[start:start + len(burst)] = burst
            with wave.open(str(folder / "octa-5-6-raw.wav"), "wb") as raw:
                raw.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                raw.writeframes(pcm)
            rows = extract(folder)
            manifest = folder / "extracted/manifest.json"
            match, = compare(manifest)
            from fit_pad_mix import recordings

            _, _, source, factory = next(iter(recordings([manifest], ("preset-bypass",))))
            self.assertEqual(source["samples"], [factory])
            self.assertEqual(factory["repeat"], 1)
            self.assertGreater(match["attack"], 0.999)
            self.assertIsNone(match["second"])
            self.assertAlmostEqual(match["gain_db"], 0, places=4)
            clip = manifest.parent / rows[0]["file"]
            with clip.open("r+b") as stream:
                stream.seek(-1, 2)
                stream.write(b"X")
            with self.assertRaisesRegex(ValueError, "changed index"):
                compare(manifest)
            changed = json.loads(manifest.read_text())
            changed["samples"][0]["sha256"] = file_hash(clip)
            manifest.write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, "original capture"):
                compare(manifest)

    def test_only_second_strike_uses_selected_sound(self):
        choices = {(7, "drum", 4): 179, (7, "percussion", 5): 434, (42, "drum", 4): 180}
        events, meta = plan(choices)
        self.assertEqual(len(meta["takes"]), 6)
        verify_schedule(meta["takes"], events)
        self.assertEqual(sorted(events), events)
        for first, second in zip(meta["takes"][::2], meta["takes"][1::2], strict=True):
            self.assertNotIn("requested_multisample_index", first)
            layer, pad = first["layer"], first["pad"]
            index = choices[first["program"], layer, pad]
            self.assertEqual(second["requested_multisample_index"], index)
            message = sound_message(layer, pad, index)
            frame = second["midi_frame"] - RATE // 4
            self.assertGreater(frame, first["midi_frame"] + first["window_frames"])
            self.assertIn((frame, len(message), *message), events)
        self.assertLess(events[-1][0], meta["seconds"] * RATE)

    def test_reject_missing_restore_and_mislabeled_hits(self):
        events, meta = plan({(0, "drum", 4): 179})
        rows = meta["takes"]
        with self.assertRaisesRegex(ValueError, "schedule"):
            verify_schedule(rows, events[:-1])
        for target, field in ((0, "velocity"), (0, "requested_multisample_index"),
                              (1, "requested_multisample_index"), (1, "note_off_frame")):
            changed = deepcopy(rows)
            changed[target][field] = 64
            with self.assertRaises(ValueError):
                verify_schedule(changed, events)

    def test_bad_targets(self):
        with self.assertRaisesRegex(ValueError, "hold the note"):
            plan({(0, "drum", 1): 10}, gate_ms=100)
        for choices in ({}, {(0, "bass", 1): 10}, {(0, "percussion", 13): 100},
                        {(0, "drum", 1): 585}, {(100, "drum", 1): 1}):
            with self.assertRaises(ValueError):
                plan(choices)
