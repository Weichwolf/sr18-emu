# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from pad_tail import RATE, WIDTH, blocks
from pad_tail_bank import check_waveforms, edge_windows, layer_name, verify_loop


class PadTailTest(unittest.TestCase):
    def test_reduced_loop_crosses_on_first_entry_and_on_wrap(self):
        signal = np.array([0, -300, 0, 300, 0, -300, 0], dtype="<i2")
        for sign in (-1, 1):
            verify_loop(signal * sign, 2)
        for index in (0, 1, 2, 3, 5, 6):
            changed = signal.copy()
            changed[index] = -changed[index] if changed[index] else 1
            with self.assertRaises(ValueError):
                verify_loop(changed, 2)
        for loop in (None, 0, len(signal) - 1):
            with self.assertRaises(ValueError):
                verify_loop(signal, loop)

    def test_edge_windows_follow_capture_grid_and_keep_stereo_phase(self):
        signal = np.random.default_rng(489).normal(size=(RATE // 5, 2)) * .01
        other = signal.copy()
        other[:, 1] *= -.5
        other[RATE // 10:] = 0
        windows = edge_windows(signal, other, 100)
        self.assertEqual([w["start_ms"] for w in windows], list(range(60, 140, 5)))
        self.assertEqual(sum(w["frames"] for w in windows), 3528)
        for row in windows[:8]:
            np.testing.assert_allclose(row["correlation"], [1, -1])
            self.assertAlmostEqual(row["first_dbfs"][1] - row["second_dbfs"][1], 20 * np.log10(2))
        for row in windows[8:]:
            self.assertEqual(row["correlation"], [0, 0])
            self.assertEqual(row["second_dbfs"], [-300, -300])

    def test_probe_selects_unshared_layer_at_112(self):
        voices = [dict(kind="drum", layers=[
            dict(sample="soft", velocity=[1, 111]), dict(sample="mid", velocity=[112, 124]),
            dict(sample="hard", velocity=[125, 127])])]
        for velocity, name in ((1, "soft"), (48, "soft"), (111, "soft"), (112, "mid"),
                               (124, "mid"), (125, "hard"), (127, "hard")):
            self.assertEqual(layer_name(voices, 0, velocity), name)
        for velocity in (0, True, 128):
            with self.assertRaises(ValueError):
                layer_name(voices, 0, velocity)
        for index in (-1, 1):
            with self.assertRaises(ValueError):
                layer_name(voices, index, 112)
        voices.append(dict(kind="drum", layers=[dict(sample="mid", velocity=[1, 127])]))
        with self.assertRaisesRegex(ValueError, "shared"):
            layer_name(voices, 0, 112)
        self.assertEqual(layer_name(voices, 0, 112, [1]), "mid")
        with self.assertRaises(ValueError):
            layer_name(voices, 0, 112, [1, 1])
        voices[1]["layers"][0]["velocity"] = [48, 48]
        with self.assertRaisesRegex(ValueError, "measured velocity"):
            layer_name(voices, 0, 112, [1])
        voices[0]["layers"][0]["velocity"][1] = 112
        with self.assertRaises(ValueError):
            layer_name(voices, 0, 112)

    def test_shared_waveform_uses_the_same_delay_throughout(self):
        reference = np.random.default_rng(488).normal(size=(RATE, 2)) * .001
        reference[:WIDTH] *= 100
        shifted = np.roll(reference, -7, axis=0)
        report = check_waveforms(reference, shifted, 7, 675)
        self.assertAlmostEqual(report["correlation"], 1)
        for row in report["edge_windows"]:
            np.testing.assert_allclose(row["correlation"], [1, 1])
        with self.assertRaisesRegex(ValueError, "waveform"):
            check_waveforms(reference, shifted, 0)
        shifted[3 * WIDTH:6 * WIDTH, 1] *= .5
        with self.assertRaisesRegex(ValueError, "tail levels"):
            check_waveforms(reference, shifted, 7)

    def test_fractional_alignment_recovers_shared_stereo_delay(self):
        from match_preset_audio import CLIP_FRAMES, FFT_FRAMES, PHASES
        from pad_source import refine_shift

        source = np.zeros((CLIP_FRAMES, 2))
        source[400:2300] = np.random.default_rng(205).normal(size=(1900, 2))
        spectrum = np.fft.rfft(source, FFT_FRAMES, axis=0)
        phase = np.exp(2j * np.pi * np.fft.rfftfreq(FFT_FRAMES) * 3.4739)
        shifted = np.fft.irfft(spectrum * phase[:, None], axis=0)[:CLIP_FRAMES]
        delay, correlation, gain = refine_shift(source, shifted, 3.5)
        self.assertAlmostEqual(delay, 3.4739, places=5)
        self.assertGreater(correlation, .99999)
        self.assertAlmostEqual(gain, 0., places=5)
        self.assertLessEqual(abs(refine_shift(source, shifted, 3.)[0] - 3.), 1 / PHASES)
        with self.assertRaises(ValueError):
            refine_shift(np.zeros_like(source), shifted, 3.5)

    def test_split_halves_keep_both_channels_and_phase(self):
        frames = RATE // 200 + 26 * WIDTH
        rng = np.random.default_rng(205)
        clips = rng.normal(0, 1e-6, (12, frames, 2))
        # A late pulse after a quiet interval, with a deliberate phase reversal on the right.
        pulse = np.sin(2 * np.pi * 120 * np.arange(WIDTH) / RATE) * .001
        clips[:, -2 * WIDTH:-WIDTH, 0] += pulse
        clips[:6, -2 * WIDTH:-WIDTH, 1] += pulse
        clips[6:, -2 * WIDTH:-WIDTH, 1] -= pulse
        windows = blocks(clips)
        self.assertEqual(len(windows), 26)
        block = windows[24]
        self.assertEqual(block["start_ms"], 1200)
        self.assertGreater(block["correlation"][0], .999)
        self.assertLess(block["correlation"][1], -.999)
        self.assertLess(max(map(abs, windows[20]["correlation"])), .1)
        self.assertAlmostEqual(block["first_dbfs"][0], -63., delta=.2)

    def test_require_equal_groups_and_complete_window(self):
        for count, frames in ((4, RATE), (7, RATE), (6, WIDTH)):
            with self.assertRaises(ValueError):
                blocks(np.zeros((count, frames, 2)))
