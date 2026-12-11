# SPDX-License-Identifier: GPL-3.0-only
"""Check stereo pad-control fitting, including a silenced output channel."""

from ctypes.util import find_library
from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the pad mix fitter")
class FitPadMixTest(unittest.TestCase):
    def test_recovers_level_and_pan_with_or_without_a_muted_channel(self):
        import numpy as np
        from fit_pad_mix import fit_pair, pan_ratios
        from match_preset_audio import CLIP_FRAMES

        dry = np.random.default_rng(123).normal(0, 0.10, (CLIP_FRAMES, 2)).astype(np.float32)
        gains = [i * 300 for i in range(100)]
        ratios = pan_ratios(gains, 72, 50)
        np.testing.assert_equal(ratios[72, 50], [1, 1])
        for level, pan in ((65, 67), (52, 0), (73, 100)):
            with self.subTest(level=level, pan=pan):
                result = fit_pair(dry, dry * ratios[level, pan], ratios, 0.08)
                self.assertEqual(result["candidates"], [{"level": level, "pan": pan}])

    def test_rejects_a_different_decay_at_the_same_alignment(self):
        import numpy as np
        from fit_pad_mix import fit_pair, pan_ratios
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, WINDOW

        dry = np.random.default_rng(321).normal(0, 0.05, (CLIP_FRAMES, 2)).astype(np.float32)
        ratios = pan_ratios([i * 310 for i in range(100)], 72, 50)
        observed = dry * ratios[66, 45]
        observed[ALIGNMENT + WINDOW:] *= -1
        result = fit_pair(dry, observed, ratios, 0.12)
        self.assertEqual(result["reason"], "waveforms differ")

    @unittest.skipUnless(find_library("samplerate"), "libsamplerate is required for tuning recovery")
    def test_recovers_both_directions_of_tuning_with_level_and_pan(self):
        import numpy as np
        from fit_pad_mix import fit_tuned_pair, pan_ratios
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, RATE

        def strike(time):
            envelope = np.where(time >= 0, (1 - np.exp(-90 * time)) * np.exp(-12 * time), 0)
            frequencies = np.array((177, 593, 1181, 1997))
            partials = np.sin(2 * np.pi * time[:, None] * frequencies)
            return (partials @ np.array(((0.07, 0.09), (0.03, 0.02), (0.04, 0.06), (0.03, 0.01)))
                    * envelope[:, None])

        ratios = pan_ratios([i * 310 for i in range(100)], 72, 50)
        time = (np.arange(CLIP_FRAMES) - ALIGNMENT) / RATE
        dry = strike(time)
        level, pan = 64, 43
        for tune in (-12, -5, 7, 12):
            with self.subTest(tune=tune):
                observed = strike((time - 3.25 / RATE) * 2 ** (tune / 12)) * ratios[level, pan]
                result = fit_tuned_pair(dry, observed, ratios, 0.06)
                self.assertEqual(result["candidates"], [{"tune": tune, "level": level, "pan": pan}])


if __name__ == "__main__":
    unittest.main()
