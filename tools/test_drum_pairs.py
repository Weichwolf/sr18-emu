# SPDX-License-Identifier: GPL-3.0-only
"""Check full-record drum sharing on synthetic PCM."""

from importlib.util import find_spec
from struct import pack, pack_into
import unittest


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the sample fitter")
class DrumPairTest(unittest.TestCase):
    def test_only_unlooped_drum_records_with_matching_rates(self):
        from drum_pairs import candidates
        from test_sound_rom import fixture

        image = fixture()
        image[0x120122] = 0
        for address in (0xFFFF4, 0x110000):
            pack_into("<IHBBI4h", image, address, 4, 44100, 1, 2, 0xFFFFFFFF, 0, 100, -100, 0)
        pair, = candidates(image)
        self.assertEqual((pair["first"], pair["second"]), ("first", "second"))
        pack_into("<I", image, 0x110008, 1)
        self.assertEqual(list(candidates(image)), [])
        pack_into("<I", image, 0x110008, 0xFFFFFFFF)
        pack_into("<H", image, 0x110004, 22050)
        self.assertEqual(list(candidates(image)), [])
        pack_into("<H", image, 0x110004, 44100)
        image[0x120122] = 1
        self.assertEqual(list(candidates(image)), [])

    def test_cross_rate_audition_accounts_for_delay_and_rejects_truncated_tails(self):
        from drum_pairs import candidates
        from test_sound_rom import fixture

        image = fixture()
        image[0x120122] = 0
        # Linear interpolation of the second source gives the same triangle.
        pack_into("<IHBBI3h", image, 0x110000, 3, 22050, 1, 2, 0xFFFFFFFF, 0, 100, 0)

        def screen(delay, tail=0):
            data = [0] * delay + [0, 50, 100, 50, tail, 0]
            pack_into(f"<IHBBI{len(data)}h", image, 0xFFFF4, len(data), 44100, 1, 2, 0xFFFFFFFF, *data)
            return list(candidates(image, cross_rate=True))

        pair, = screen(300)
        self.assertEqual(pair["rates_hz"], [44100, 22050])
        self.assertEqual(pair["lag_frames"], 300)
        self.assertEqual(list(candidates(image)), [])
        self.assertEqual(screen(301), [])
        self.assertEqual(screen(0, 100), [])
        pack_into("<H", image, 0x110004, 44100)
        pack_into("<I5h", image, 0x110008, 0xFFFFFFFF, 0, 50, 100, 50, 0)
        pack_into("<I", image, 0x110000, 5)
        self.assertEqual(screen(0), [])
        self.assertEqual(len(list(candidates(image))), 1)

    def test_planar_playback(self):
        import numpy as np
        from drum_pairs import playback

        image = pack("<6h", 0, 20, 0, -10, 10, -10)
        sample = dict(channel_offsets=[0, 6], frames_per_channel=3, sample_rate_hz=22050)
        np.testing.assert_array_equal(playback(image, sample),
                                      [[0, 10, 20, 10], [-10, 0, 10, 0]])
        with self.assertRaises(ValueError):
            playback(image, dict(sample, sample_rate_hz=0))

    def test_delay_must_fit_both_channels(self):
        import numpy as np
        from drum_pairs import match

        original = np.random.default_rng(308).normal(size=(2, 1000))
        delayed = np.pad(original, ((0, 0), (44, 0)))
        result = match(delayed, original)
        self.assertEqual(result["lag_frames"], 44)
        self.assertAlmostEqual(result["min_correlation"], 1.)
        self.assertEqual(match(original, delayed)["lag_frames"], -44)
        self.assertIsNone(match(original, np.pad(delayed, ((0, 0), (1, 0)))))
        delayed[1] = np.roll(delayed[1], -1)
        self.assertIsNone(match(original, delayed))
        self.assertIsNone(match(original, original[:1]))

    def test_gain_silence_and_unmatched_tails(self):
        import numpy as np
        from drum_pairs import match

        source = np.ones((1, 1000))
        self.assertIsNone(match(source, source * 1.02))
        self.assertIsNone(match(source, -source))
        self.assertIsNone(match(source, source * 0))
        # The extra tail differs by less than 0.1 dB in energy.
        self.assertIsNone(match(source, np.ones((1, 1010))))

    def test_delayed_pair_keeps_a_short_quiet_tail_on_one_channel(self):
        import numpy as np
        from drum_pairs import match

        first = np.full((2, 2200), 16000.)
        second = np.pad(first, ((0, 0), (5, 3)))
        second[1, -3:] = 5
        for a, b, lag in ((first, second, -5), (second, first, 5)):
            result = match(a, b)
            self.assertEqual(result["lag_frames"], lag)
            window = result["worst_window"]
            self.assertEqual((window["channel"], window["start_frame"], window["frames"]), (1, 2205, 3))
            self.assertAlmostEqual(window["levels_dbfs"][int(lag < 0)], 20 * np.log10(5 / 32768))
            self.assertGreater(window["error_db"], 200)

    def test_leading_overhang_and_silent_floor(self):
        import numpy as np
        from drum_pairs import worst_window

        quiet = np.ones((1, 2205))
        self.assertIsNone(worst_window(quiet, quiet * 3, 0))
        louder = np.pad(quiet, ((0, 0), (1, 0)), constant_values=1000)
        window = worst_window(louder, quiet, 1)
        self.assertEqual(window["start_frame"], 0)
        self.assertGreater(window["error_db"], 20)
