# SPDX-License-Identifier: GPL-3.0-only
"""Independent checks for the SR-18 bass source fit."""

from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the sample fitter")
class BassSourceTest(unittest.TestCase):
    def test_repeat_matches_scaled_earlier_window_without_wraparound(self):
        import numpy as np
        from bass_period import repeat_peaks

        rng = np.random.default_rng(274)
        for width in (5000, 5001):
            wave = rng.normal(size=width)
            wave -= wave.mean()
            audio = np.zeros(7000 + width)
            audio[1500:1500 + width] = wave * .25
            audio[7000:] = wave
            peak, = repeat_peaks(audio, 7000, limit=1)
            self.assertEqual(peak["lag_frames"], 5500)
            self.assertAlmostEqual(peak["correlation"], 1., places=10)

    def test_fractional_repeat_and_unusable_references(self):
        import numpy as np
        from bass_period import repeat_peaks

        audio = np.cos(2 * np.pi * np.arange(6400) / 210.25)
        peak = repeat_peaks(audio, 400)[0]
        self.assertAlmostEqual(peak["refined_frames"], 210.25, places=3)
        for start in (0, 2, 3000):
            with self.assertRaises(ValueError):
                repeat_peaks(audio, start)
        audio[400:] = 0
        with self.assertRaisesRegex(ValueError, "inaudible"):
            repeat_peaks(audio, 400)
        audio[400] = np.nan
        with self.assertRaises(ValueError):
            repeat_peaks(audio, 400)

    def test_short_repeat_before_stronger_multiple(self):
        import numpy as np
        from bass_period import repeat_peaks

        audio = np.cos(2 * np.pi * np.arange(6400) / 210.25)
        self.assertEqual(repeat_peaks(audio, 1000, limit=1)[0]["lag_frames"], 841)
        peak, = repeat_peaks(audio, 1000, limit=1, max_lag=210)
        self.assertAlmostEqual(peak["refined_frames"], 210.25, places=3)
        self.assertEqual(repeat_peaks(audio, 1000, max_lag=209), [])
        for bound in (1, 1000, 210.5, True):
            with self.assertRaisesRegex(ValueError, "maximum lag"):
                repeat_peaks(audio, 1000, max_lag=bound)

    def test_held_interval_rejects_release_before_opening_file(self):
        from bass_source import PRE_ROLL, read_held

        take = dict(midi_frame=200, note_off_frame=800)
        with self.assertRaisesRegex(ValueError, "Note Off"):
            read_held(None, take, PRE_ROLL + 100, 501)

    def test_period_uses_truncated_step_and_sport_clock(self):
        from bass_source import loop_rate, playback_ratio

        period = 29161.87
        rate, frames = loop_rate(period, 43000, 43403)
        self.assertEqual((rate, frames), (43295, 28629))
        step = (rate << 15) // 43403
        expected = 400000000 * step / (9216 * 32768 * 44100)
        self.assertAlmostEqual(float(playback_ratio(rate)), expected)
        self.assertLess(abs(frames / expected - period), 0.003)
        for value in (0, 0.5, float("nan")):
            with self.assertRaises(ValueError):
                loop_rate(value, 43000, 43403)
        with self.assertRaises(ValueError):
            loop_rate(period, 43403, 43000)

    def test_fit_matches_dense_least_squares_for_even_and_odd_lengths(self):
        import numpy as np
        from bass_source import fit_source

        rng = np.random.default_rng(264)
        for rate in (32004, 43025, 43403):
            for size in (2, 3, 10, 31, 64):
                prior = rng.normal(size=size)
                step = (rate << 15) // 43403
                frames = ((size - 1) << 15) // step
                signal = rng.normal(size=frames)
                positions = np.arange(frames) * step / 32768
                weights = np.maximum(0, 1 - abs(positions[:, None] - np.arange(size)))
                design = np.vstack((weights, 0.1 * np.eye(size)))
                rhs = np.concatenate((signal, 0.1 * prior))
                expected = np.linalg.lstsq(design, rhs, rcond=None)[0]
                np.testing.assert_allclose(fit_source(signal, prior, rate), expected, atol=1e-11)

    def test_rejects_invalid_signal_before_conversion(self):
        import numpy as np
        from bass_source import encode

        with self.assertRaisesRegex(ValueError, "non-finite"):
            encode(np.zeros((500, 2)), 43403, 300, float("nan"))
