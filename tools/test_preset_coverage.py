# SPDX-License-Identifier: GPL-3.0-only
"""Check coverage accounting and attribution to the capture MIDI timeline."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import PRE_ROLL, RATE, file_hash
from preset_capture import VELOCITIES, acquisition
from preset_coverage import capture_coverage, targets
from sample_capture import write_plan


def fixture(root, name, *, without_bass_selection=False, unfinished=False):
    events, plan = acquisition([0], {"drum": 10, "percussion": 10, "bass": 1}, [1], [43], [80], 1,
                               1500, 650, 0, ["drum", "bass"])
    if without_bass_selection:
        events = [event for event in events if event[2] != 0xC0]
    capture = root / name
    write_plan(capture, events, plan, 10, 0, [1])
    extracted = capture / "extracted"
    extracted.mkdir()
    rows = []
    for take in plan["takes"]:
        path = extracted / f"{take['layer']}.wav"
        frames = take["window_frames"] + PRE_ROLL
        with wave.open(str(path), "wb") as audio:
            audio.setparams((2, 3, RATE, frames, "NONE", "uncompressed"))
            audio.writeframes(bytes(6 * frames))
        dirty = unfinished and take["layer"] == "drum"
        rows.append(take | {"file": path.name, "sha256": file_hash(path), "attack_detected": True,
                           "clipped": False, "tail_above_threshold": dirty, "usable": not dirty})
    manifest = extracted / "manifest.json"
    manifest.write_text(json.dumps({"sample_rate_hz": RATE, "octa_inputs": [5, 6], "channels": 2, "pcm_bits": 24,
                                    "xruns": 0, "dropped_midi_events": 0, "profile": "stock", "samples": rows,
                                    "events_sha256": file_hash(capture / "events.txt")}))
    return capture


class PresetCoverageTest(unittest.TestCase):
    def test_factory_matrix_includes_all_pads_and_bass_probes(self):
        matrix = targets(range(100), VELOCITIES)
        self.assertEqual(len(set(matrix)), 8100)
        self.assertIn((99, "percussion", 12, 80, 112), matrix)
        self.assertIn((0, "bass", None, 43, 48), matrix)

    def test_requires_program_selection_on_the_bass_channel(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            fixture(root, "before", without_bass_selection=True)
            report = capture_coverage(root, [0], [80])
            self.assertEqual(report["recorded_targets"], 1)
            bass = next(row for row in report["pending"] if row["layer"] == "bass" and row["note"] == 43)
            self.assertEqual(bass["attempts"][0]["problems"], ["preset_not_selected_on_note_channel"])

            fixture(root, "repeat")
            report = capture_coverage(root, [0], [80])
            self.assertEqual(report["programs"], [{"program": 0, "required": 27, "recorded": 2}])
            bass, = [row for row in report["recordings"] if row["layer"] == "bass"]
            self.assertEqual(Path(bass["manifest"]).parents[1].name, "repeat")

    def test_leaves_incomplete_or_changed_recordings_pending(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            capture = fixture(root, "unfinished", unfinished=True)
            audio = capture / "extracted/bass.wav"
            audio.write_bytes(audio.read_bytes() + b"\0")
            report = capture_coverage(root, [0], [80])
            self.assertEqual(report["recorded_targets"], 0)
            problems = {row["layer"]: row["attempts"][0]["problems"] for row in report["pending"] if row["attempts"]}
            self.assertEqual(problems, {"bass": ["wav_hash_mismatch"], "drum": ["unfinished_tail"]})

            events = capture / "events.txt"
            events.write_text(events.read_text() + "\n")
            rejected, = capture_coverage(root, [0], [80])["rejected_sessions"]
            self.assertEqual(rejected["reason"], "MIDI event hash mismatch")


if __name__ == "__main__":
    unittest.main()
