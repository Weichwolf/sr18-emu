# SPDX-License-Identifier: GPL-3.0-only
"""Check the timing, channel order and gain of an SR-18 SPORT0 export."""

from ctypes.util import find_library
from importlib.util import find_spec
from io import StringIO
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

    def test_block_decoder_matches_scalar_across_row_boundaries(self):
        from render_sport import decode_trace, read_trace
        from unittest.mock import patch

        text = "".join(f"TX0 {9 + i * 4608} {4294967295 - i} 4294967295\n" for i in range(13))
        expected = decode_trace(StringIO(text))
        with patch("render_sport.decode_trace", side_effect=AssertionError("unexpected fallback")):
            for size in (1, text.index("\n") + 1, 110, len(text)):
                first, frames, unpaired = read_trace(StringIO(text), block_size=size)
                self.assertEqual((first, unpaired), (expected[0], expected[2]))
                self.assertEqual(frames.tolist(), expected[1].tolist())

    def test_block_decoder_preserves_scalar_validation(self):
        from render_sport import read_trace

        first = "TX0 0 1 0\nTX0 4608 2 0\n"
        for bad, error in [
            ("TX0 9217 0 0", "cadence changed"),
            ("TX0 9216 4294967296 0", "out-of-range"),
            ("TX0 9216 0 4294967296", "out-of-range"),
            ("TX0 9216 0 18446744073709551616", "out-of-range"),
            ("TX0 9216 0 -1", "out-of-range"),
            ("TX0 9216 0 x", "invalid SPORT0 integer"),
            ("TX1 9216 0 0", "invalid SPORT0 trace"),
        ]:
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, error + ".*row 3"):
                read_trace(StringIO(first + bad + "\n"), block_size=len(first))
        mixed = first + "TX0 9216 3\nTX0 13824 4 0"
        self.assertEqual(read_trace(StringIO(mixed), block_size=len(first))[1].tolist(), [[1, 2], [3, 4]])

    def test_pcm24_reports_and_saturates_clipping(self):
        import numpy as np
        from render_sport import encode_pcm24

        raw, clipped = encode_pcm24(np.array([[-1.1, 1.1], [-1.0, 0.125]]))
        self.assertEqual(clipped, 2)
        self.assertEqual([list(channel) for channel in stereo_pcm(raw)], [
            [-FULL_SCALE, -FULL_SCALE], [FULL_SCALE - 256, FULL_SCALE // 8],
        ])

    def test_live_response(self):
        import numpy as np
        from resample_pcm import live_coefficients

        table = live_coefficients()
        self.assertEqual(table.shape, (15876, 128))
        self.assertLess(abs(table.sum(axis=1, dtype=float) - 1).max(), 1e-7)
        indices = np.arange(0, len(table), 251)
        response = np.fft.rfft(table[indices].astype(float), axis=1, n=8192)
        frequency = np.fft.rfftfreq(8192, 9216 / 400_000_000)
        level = 20 * np.log10(abs(response))
        self.assertLess(abs(level[:, frequency <= 19000]).max(), 0.001)
        self.assertLess(abs(level[:, frequency <= 20000]).max(), 0.65)
        self.assertLess(level[:, frequency >= 21500].max(), -70)

        # Remove the intentional fractional time shift before comparing phases.
        omega = 2 * np.pi * frequency * 9216 / 400_000_000
        aligned = response * np.exp(-1j * indices[:, None] * omega / len(table))
        self.assertLess(abs(aligned - response[0])[:, frequency <= 19000].max(), 1e-5)
        delay = -np.diff(np.unwrap(np.angle(aligned)), axis=1) / np.diff(omega)
        self.assertLess(delay[:, frequency[1:] <= 500].max(), 3.1)

    def test_live_stereo_ramp_matches_streaming_fixture(self):
        import numpy as np
        from resample_pcm import resample_live

        ramp = (np.arange(2400) % 31 - 15) / 64
        ramp[0] = -1
        output = resample_live(ramp.reshape(-1, 2))
        self.assertEqual(output.shape, (1220, 2))
        checksum = 14695981039346656037
        for word in output.view(np.uint32).flat:
            checksum = ((checksum ^ int(word)) * 1099511628211) % (1 << 64)
        self.assertEqual(checksum, 0x3e64b23e835ad283)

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
            live = render(trace, live_path, resampler="live")

            self.assertEqual(metadata["first_word_cycle"], 23)
            self.assertEqual(metadata["native_frames"], 512)
            self.assertEqual(metadata["resample_ratio"], "15876/15625")
            self.assertEqual(metadata["frames"], 521)
            self.assertEqual(metadata["resampler"], "best")
            self.assertEqual(live["resampler"], "live")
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
