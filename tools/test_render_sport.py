# SPDX-License-Identifier: GPL-3.0-only
"""Check the timing, channel order and gain of an SR-18 SPORT0 export."""

from ctypes.util import find_library
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import FULL_SCALE, stereo_pcm
from sample_capture import RATE


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the SPORT0 renderer")
class RenderSportTest(unittest.TestCase):
    def test_decode_preserves_signed_slots_and_counts_a_partial_frame(self):
        from render_sport import decode_trace

        cycle, frames, unpaired = decode_trace([
            "TX0 123 4294967295 250", "TX0 4731 2147483648",
            "TX0 9339 2147483647 480", "TX0 13947 7", "TX0 18555 60",
        ])
        self.assertEqual(cycle, 123)
        self.assertEqual(frames.tolist(), [[-1, -2147483648], [2147483647, 7]])
        self.assertEqual(unpaired, 1)

    def test_decode_rejects_gaps_and_invalid_words(self):
        from render_sport import decode_trace

        with self.assertRaisesRegex(ValueError, "cadence changed at row 3"):
            decode_trace(["TX0 0 0", "TX0 4608 10", "TX0 13824 25"])
        with self.assertRaisesRegex(ValueError, "out-of-range SPORT0 value at row 2"):
            decode_trace(["TX0 0 0", "TX0 4608 10 4294967296"])
        with self.assertRaisesRegex(ValueError, "complete stereo frame"):
            decode_trace(["TX0 0 0"])

    def test_pcm24_reports_and_saturates_clipping(self):
        import numpy as np
        from render_sport import encode_pcm24

        raw, clipped = encode_pcm24(np.array([[-1.1, 1.1], [-1.0, 0.125]]))
        self.assertEqual(clipped, 2)
        self.assertEqual([list(channel) for channel in stereo_pcm(raw)], [
            [-FULL_SCALE, -FULL_SCALE], [FULL_SCALE - 256, FULL_SCALE // 8],
        ])

    @unittest.skipUnless(find_library("samplerate"), "libsamplerate is required by the SPORT0 renderer")
    def test_wave_keeps_trace_level_and_applies_only_explicit_calibration(self):
        import math
        import numpy as np
        from render_sport import WORD_CYCLES, render

        with TemporaryDirectory() as directory:
            base = Path(directory)
            trace = base / "sport.txt"
            words = [FULL_SCALE // 4, (2 * FULL_SCALE) - (FULL_SCALE // 8)] * 512
            trace.write_text("".join(
                f"TX0 {23 + i * WORD_CYCLES} {word}\n" for i, word in enumerate(words)
            ), encoding="ascii")
            raw_path = base / "raw.wav"
            calibrated_path = base / "calibrated.wav"
            live_path = base / "live.wav"
            metadata = render(trace, raw_path)
            calibration = render(trace, calibrated_path, swap_channels=True, invert=True,
                                 gain_db=20 * math.log10(2))
            live = render(trace, live_path, resampler="fastest")

            self.assertEqual(metadata["first_word_cycle"], 23)
            self.assertEqual(metadata["native_frames"], 512)
            self.assertEqual(metadata["resample_ratio"], "15876/15625")
            self.assertEqual(metadata["frames"], 521)
            self.assertEqual(metadata["resampler"], "best")
            self.assertEqual(live["resampler"], "fastest")
            self.assertEqual(live["frames"], metadata["frames"])
            self.assertNotEqual(live["wav_sha256"], metadata["wav_sha256"])
            self.assertEqual(metadata["clipped_samples"], 0)
            self.assertEqual(calibration["clipped_samples"], 0)
            for path, expected in [(raw_path, [0.25, -0.125]), (calibrated_path, [0.25, -0.5])]:
                with wave.open(str(path), "rb") as rendered:
                    self.assertEqual(rendered.getparams()[:4], (2, 3, RATE, 521))
                    rendered.setpos(250)
                    frame = np.asarray(stereo_pcm(rendered.readframes(1)))[:, 0] / FULL_SCALE
                    np.testing.assert_allclose(frame, expected, atol=4e-7)
            with self.assertRaises(FileExistsError):
                render(trace, raw_path)


if __name__ == "__main__":
    unittest.main()
