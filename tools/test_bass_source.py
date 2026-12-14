# SPDX-License-Identifier: GPL-3.0-only
"""Independent checks for the SR-18 bass source fit."""

from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the sample fitter")
class BassSourceTest(unittest.TestCase):
    def test_bass_one_shot_gain_uses_stored_rate_and_preserves_zeros(self):
        import numpy as np
        from unittest.mock import patch
        from bass_source import PRE_ROLL, prepare

        args = (None, "digest", 4410, None, 10000, 10000, 0)
        source = np.array([0, 100, -100, 100, 0], dtype="<i2")
        with (patch("bass_source.indexed_source", return_value=({}, PRE_ROLL + 100)),
              patch("bass_source.read_held"), patch("bass_source.encode", return_value=source)):
            pcm, rate, loop = prepare(*args, gain_points=[(0, 0), (.2, -20)])
            self.assertEqual(rate, 10000)
            self.assertIsNone(loop)
            np.testing.assert_array_equal(pcm, [0, 32, -10, 10, 0])
            np.testing.assert_array_equal(prepare(*args)[0], source)
        with self.assertRaisesRegex(ValueError, "one-shot"):
            prepare(None, "digest", 4410, 440., 10000, 10000, 0, gain_points=[(0, 1)])

    def test_strongest_partial_can_track_the_same_harmonic_across_keys(self):
        import numpy as np
        from bass_period import RATE, strongest_partial

        phase = 2 * np.pi * np.arange(2 * RATE) / RATE
        estimates = []
        for hz in (49.01782, 130.894203):
            signal = .2 * np.cos(phase * hz) + .5 * np.sin(phase * 9 * hz)
            estimates.append(strongest_partial(signal))
            self.assertAlmostEqual(estimates[-1], 9 * hz, delta=.002)
            self.assertAlmostEqual(strongest_partial(signal, maximum=200), hz, delta=.002)
        self.assertAlmostEqual(estimates[1] / estimates[0], 130.894203 / 49.01782, delta=.00002)

    def test_strongest_partial_rejects_invalid_and_inaudible_intervals(self):
        import numpy as np
        from bass_period import RATE, strongest_partial

        tone = np.sin(2 * np.pi * 130 * np.arange(RATE) / RATE)
        for bad in (tone[:-1], tone[:, None], tone * np.nan, tone * 1e-7, np.ones(RATE)):
            with self.assertRaises(ValueError):
                strongest_partial(bad)
        for low, high in ((200, 100), (20, RATE), (180, 220)):
            with self.assertRaises(ValueError):
                strongest_partial(tone, minimum=low, maximum=high)

    def test_attack_alignment_gain_and_fade_preserve_dry_suffix(self):
        import numpy as np
        from bass_source import splice_attack

        dry = np.array([0, 1, 99, 80, 60, 40, 20, 6, -8, 10, 0], dtype=np.int16)
        preset = np.array([0, 0, 0, 0, 1, 2, 3, 4, 5, 3, -4, 5, 0], dtype=np.int16)
        output, offset, gain = splice_attack(dry, preset, fit=(7, 10), offsets=range(-1, 4),
                                             start=2, fade=4, stop=7)
        self.assertEqual((offset, gain), (2, 2.))
        np.testing.assert_array_equal(output, [0, 1, 2, 4, 6, 24, 20, 6, -8, 10, 0])
        self.assertEqual(dry[2], 99)

    def test_attack_splice_rejects_silence_clipping_and_missing_frames(self):
        import numpy as np
        from bass_source import splice_attack

        dry = np.full(10, 2, dtype=np.int16)
        for preset, offset in (([0] * 10, 0), ([1, 20000] + [1] * 8, 0),
                               ([1] * 10, 1), ([1] * 10, -2)):
            with self.assertRaises(ValueError):
                splice_attack(dry, np.array(preset, dtype=np.int16), fit=(6, 10),
                              offsets=[offset], start=1, fade=3, stop=6)

    def test_mono_loss_finds_stereo_burst_across_window_boundary(self):
        import numpy as np
        from bass_period import WINDOW, mono_loss

        stereo = np.full((2 * WINDOW, 2), .25)
        self.assertEqual(mono_loss(stereo)["max_side_rms"], 0.)
        start = WINDOW // 2
        stereo[start:start + WINDOW] += [.125, -.125]
        loss = mono_loss(stereo)
        self.assertEqual(loss["mid_rms"], .25)
        self.assertAlmostEqual(loss["side_rms"], .125 / 2**.5)
        self.assertEqual(loss["max_side_rms"], .125)
        self.assertEqual(loss["start_frame"], start)

    def test_mono_loss_keeps_opposite_polarity_and_rejects_bad_input(self):
        import numpy as np
        from bass_period import WINDOW, mono_loss

        stereo = np.tile([.5, -.5], (WINDOW, 1))
        self.assertEqual(mono_loss(stereo)["mid_rms"], 0.)
        self.assertEqual(mono_loss(stereo)["side_rms"], .5)
        for audio in (stereo[:-1], stereo[:, 0], stereo[:, :1], stereo * np.nan):
            with self.assertRaises(ValueError):
                mono_loss(audio)

    def test_transposed_source_keeps_fractional_offset_and_gain(self):
        import numpy as np
        from bass_period import compare_transposed

        grid = np.arange(10000)
        source = np.cos(grid * .051) + .25 * np.sin(grid * .273)
        positions = np.arange(7000) * 1.5
        target = .5 * np.interp(positions - 4.35, grid, source) + .01
        target[(positions < 12) | (positions > 9987)] = 100.
        fit = compare_transposed(source, target, 1.5, search=12)
        self.assertEqual(fit["frames"], 6651)
        self.assertAlmostEqual(fit["offset_frames"], -4.35)
        self.assertAlmostEqual(fit["gain_db"], -6.0206, places=4)
        self.assertAlmostEqual(fit["correlation"], 1.)

    def test_transposed_source_rejects_inaudible_or_short_overlap(self):
        import numpy as np
        from bass_period import compare_transposed

        tone = np.sin(np.arange(4000) * .1)
        silence = np.zeros_like(tone)
        for args in ((silence, tone, 1.), (tone, silence, 1.), (tone, tone, 4.),
                     (tone, tone, np.nan), (tone, tone, 0.), (tone[:, None], tone, 1.)):
            with self.assertRaises(ValueError):
                compare_transposed(*args)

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

    def test_sustained_repeat_excludes_transient_and_level_changes(self):
        import numpy as np
        from bass_period import stable_repeat
        from capture_audio import WINDOW

        rng = np.random.default_rng(306)
        audio = np.tile(rng.normal(size=WINDOW), 10)
        audio[:WINDOW] *= -1
        audio[3 * WINDOW:4 * WINDOW] *= 1.1
        result = stable_repeat(audio, WINDOW)
        self.assertEqual(result["start_frame"], 4 * WINDOW)
        self.assertEqual(result["windows"], 5)
        self.assertAlmostEqual(result["min_correlation"], 1.)
        self.assertAlmostEqual(result["max_level_error_db"], 0.)
        audio[-WINDOW:] = 0
        self.assertIsNone(stable_repeat(audio, WINDOW))
        self.assertIsNone(stable_repeat(np.ones_like(audio), WINDOW))

    def test_slow_decay_cannot_be_frozen_as_a_loop(self):
        import numpy as np
        from bass_period import stable_repeat
        from capture_audio import WINDOW

        # Every individual repeat loses only 0.08 dB. Across 100 ms
        # the level moves too far for any sustained suffix to qualify.
        lag = WINDOW // 5
        frames = np.arange(20 * WINDOW)
        tone = np.sin(2 * np.pi * frames / lag)
        decay = 10 ** (-.08 * frames / lag / 20)
        self.assertIsNone(stable_repeat(tone * decay, lag))
        decay[10 * WINDOW:] = decay[10 * WINDOW]
        result = stable_repeat(tone * decay, lag)
        self.assertEqual(result["start_frame"], 10 * WINDOW)
        self.assertAlmostEqual(result["max_level_drift_db"], 0.)

    def test_sustained_fractional_period_needs_complete_windows(self):
        import numpy as np
        from bass_period import stable_repeat
        from capture_audio import WINDOW

        lag = 337.25
        audio = np.sin(2 * np.pi * np.arange(5 * WINDOW) / lag)
        result = stable_repeat(audio, lag)
        self.assertEqual(result["start_frame"], 0)
        self.assertEqual(result["windows"], 4)
        self.assertGreater(result["min_correlation"], .99999)
        self.assertIsNone(stable_repeat(audio[:2 * WINDOW], lag))
        for invalid in (0, -1, np.nan, len(audio)):
            with self.assertRaises(ValueError):
                stable_repeat(audio, invalid)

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
                for phase in (0, 10922, 32767):
                    frames = (((size - 1) << 15) - phase) // step
                    signal = rng.normal(size=frames + 1)
                    positions = (np.arange(frames) * step + phase) / 32768
                    weights = np.maximum(0, 1 - abs(positions[:, None] - np.arange(size)))
                    design = np.vstack((weights, 0.1 * np.eye(size)))
                    rhs = np.concatenate((signal[:frames], 0.1 * prior))
                    expected = np.linalg.lstsq(design, rhs, rcond=None)[0]
                    np.testing.assert_allclose(fit_source(signal, prior, rate, phase=phase), expected, atol=1e-11)

    def test_fit_rejects_phase_outside_one_source_frame(self):
        import numpy as np
        from bass_source import fit_source

        for phase in (-1, 0.5, 32768):
            with self.assertRaisesRegex(ValueError, "source phase"):
                fit_source(np.zeros(3), np.zeros(3), 32004, phase=phase)

    def test_rejects_invalid_signal_before_conversion(self):
        import numpy as np
        from bass_source import encode

        with self.assertRaisesRegex(ValueError, "non-finite"):
            encode(np.zeros((500, 2)), 43403, 300, float("nan"))
