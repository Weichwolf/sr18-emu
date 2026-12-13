# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from pad_tail import RATE, WIDTH, blocks
from pad_tail_bank import layer_name


class PadTailTest(unittest.TestCase):
    def test_probe_selects_unshared_layer_at_112(self):
        voices = [dict(kind="drum", layers=[
            dict(sample="soft", velocity=[1, 111]), dict(sample="mid", velocity=[112, 124]),
            dict(sample="hard", velocity=[125, 127])])]
        self.assertEqual(layer_name(voices, 0), "mid")
        for index in (-1, 1):
            with self.assertRaises(ValueError):
                layer_name(voices, index)
        voices.append(dict(kind="drum", layers=[dict(sample="mid", velocity=[1, 127])]))
        with self.assertRaisesRegex(ValueError, "shared"):
            layer_name(voices, 0)
        voices[0]["layers"][0]["velocity"][1] = 112
        with self.assertRaises(ValueError):
            layer_name(voices, 0)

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
