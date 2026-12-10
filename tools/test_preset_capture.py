# SPDX-License-Identifier: GPL-3.0-only
"""Validate preset capture routing and isolation without MIDI hardware."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import PRE_ROLL, RATE, write_takes
from preset_capture import acquisition


class PresetCaptureTest(unittest.TestCase):
    def test_program_selection_and_pad_order(self):
        events, plan = acquisition(
            [100, 2], {"drum": 10, "percussion": 10, "bass": 1}, range(1, 13), [43],
            [48, 112], 2, 1500, 650, 0, ["drum", "percussion", "bass"],
        )
        self.assertEqual([event[2:] for event in events[:3]], [(0xB9, 0, 0), (0xB9, 32, 0), (0xC9, 100)])
        self.assertEqual([event[2:] for event in events[-6:]],
                         [(0xB9, 0, 0), (0xB9, 32, 0), (0xC9, 10),
                          (0xB9, 0, 0), (0xB9, 32, 0), (0xC9, 0)])
        self.assertEqual(len(plan["takes"]), 200)
        first_program = plan["takes"][:100]
        self.assertEqual(
            [take["note"] for take in first_program[::4]],
            [36, 38, 37, 42, 44, 46, 48, 47, 41, 49, 51, 53,
             60, 61, 63, 64, 62, 75, 67, 68, 65, 66, 69, 80, 43],
        )
        self.assertEqual([(take["velocity"], take["repeat"]) for take in first_program[:4]],
                         [(48, 1), (48, 2), (112, 1), (112, 2)])
        self.assertEqual((first_program[-1]["layer"], first_program[-1]["channel"], first_program[-1]["pad"]),
                         ("bass", 1, None))
        self.assertEqual(plan["takes"][100]["program"], 2)
        self.assertEqual([event[2] & 0xF0 for event in events].count(0xF0), 0)
        for previous, current in zip(plan["takes"], plan["takes"][1:]):
            self.assertLessEqual(previous["midi_frame"] + previous["window_frames"],
                                 current["midi_frame"] - PRE_ROLL)
        self.assertLess(events[-1][0], plan["seconds"] * RATE)

    def test_extractor_retains_program_and_pad_labels(self):
        event = {
            "program": 2, "layer": "percussion", "pad": 3, "note": 63,
            "velocity": 80, "midi_frame": PRE_ROLL, "note_off_frame": RATE // 4,
            "window_frames": RATE,
        }
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            wav_file = directory / "raw.wav"
            raw = bytes((RATE + PRE_ROLL) * 6)
            with wave.open(str(wav_file), "wb") as wav:
                wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                wav.writeframes(raw)
            with wave.open(str(wav_file), "rb") as wav:
                take, = write_takes(wav, [event], [1000, 1000], directory / "takes")
            self.assertEqual((take["program"], take["layer"], take["pad"]), (2, "percussion", 3))
            self.assertEqual(take["file"], "takes/0001-program002-percussion-note063-vel080.wav")
            self.assertFalse(take["usable"])
            with wave.open(str(directory / take["file"]), "rb") as wav:
                self.assertEqual(wav.readframes(RATE + PRE_ROLL), raw)


if __name__ == "__main__":
    unittest.main()
