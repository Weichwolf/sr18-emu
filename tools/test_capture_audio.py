# SPDX-License-Identifier: GPL-3.0-only
"""Verify that the take analyzer preserves signed PCM and catches bad windows."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from capture_audio import PRE_ROLL, WINDOW, assess, capture_receipt, stereo_pcm


def stereo_frames(left, right, count):
    return (left.to_bytes(3, "little", signed=True) + right.to_bytes(3, "little", signed=True)) * count


class CaptureAudioTest(unittest.TestCase):
    def test_channel_order_and_signed_pcm(self):
        left, right = stereo_pcm(stereo_frames(-8388608, 8388607, 2))
        self.assertEqual(list(left), [-2147483648, -2147483648])
        self.assertEqual(list(right), [2147483392, 2147483392])

    def test_attack_decayed_before_end_of_window(self):
        silence = stereo_frames(0, 0, WINDOW)
        onset = stereo_frames(0, 838860, WINDOW)
        raw = stereo_frames(0, 0, PRE_ROLL) + onset + silence * 4
        take = assess(raw, [1000, 1000])
        self.assertTrue(take["usable"])
        self.assertEqual(take["last_active_bin_end_ms"], 50)
        self.assertEqual(take["peak_dbfs"][1], -20.0)

        still_active = assess(raw + onset + silence, [1000, 1000])
        self.assertTrue(still_active["tail_above_threshold"])
        self.assertFalse(still_active["usable"])

        clipped = assess(raw + stereo_frames(-8388608, 0, 1) + silence * 2, [1000, 1000])
        self.assertTrue(clipped["clipped"])
        self.assertFalse(clipped["usable"])

    def test_capture_receipt_rejects_timing_errors(self):
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            log = directory / "capture.log"
            log.write_text("JACK period 512\nWrote 44100 frames, 0 xruns, 0 dropped MIDI events\n")
            self.assertEqual(capture_receipt(directory), (44100, 512))
            log.write_text("JACK period 512\nWrote 44100 frames, 0 xruns, 1 dropped MIDI events\n")
            with self.assertRaises(ValueError):
                capture_receipt(directory)


if __name__ == "__main__":
    unittest.main()
