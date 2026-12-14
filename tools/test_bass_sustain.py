# SPDX-License-Identifier: GPL-3.0-only
"""Check the fixed attack alignment and gain used for sustained bass comparisons."""

from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import PRE_ROLL, RATE, WINDOW, file_hash


@unittest.skipUnless(find_spec("numpy"), "NumPy is required for sustained bass comparisons")
class BassSustainTest(unittest.TestCase):
    def test_detuned_mix_uses_fractional_alignment_before_transposing(self):
        import numpy as np
        from bass_sustain import fit_detuned_mix

        frames = np.arange(RATE)
        source = np.sin(.07 * frames)
        offsets = [-8.09, 8.05]
        pair = sum(gain * np.interp((frames - 4.75) * 2 ** (pitch / 1200), frames, source)
                   for pitch, gain in zip(offsets, [.53, 1.0]))
        pair[:500] = 0
        fit = fit_detuned_mix(source, pair, offsets, -4.75, first=500, stop=40000)
        np.testing.assert_allclose(fit["gains"], [.53, 1.0], atol=1e-10)
        self.assertAlmostEqual(fit["correlation"], 1.0)
        for bad, bounds in ((offsets, (0, 40000)), (offsets, (500, RATE)),
                            ([8, 9], (500, 40000)), (offsets, (500, 510))):
            with self.assertRaises(ValueError):
                fit_detuned_mix(source, pair, bad, -4.75, first=bounds[0], stop=bounds[1])
        with self.assertRaises(ValueError):
            fit_detuned_mix(source * 0, pair, offsets, -4.75, first=500, stop=40000)

    def test_detuned_partials_resolve_two_voices_without_counting_sidelobes(self):
        import numpy as np
        from bass_sustain import detuned_partials

        t = np.arange(6 * RATE) / RATE

        def tone(cents):
            phase = 2 * np.pi * 131.1 * 2 ** (cents / 1200) * t
            return .2 * np.sin(phase) + .1 * np.sin(3 * phase)

        root = tone(0)
        pair = tone(-8.12) + tone(7.65)
        rows = detuned_partials(root, pair, 131)
        self.assertEqual([row["harmonic"] for row in rows], [1, 3])
        for row in rows:
            np.testing.assert_allclose(row["offsets_cents"], [-8.12, 7.65], atol=.02)
        self.assertEqual(detuned_partials(pair, pair, 131), [])
        self.assertEqual(detuned_partials(root, pair + root, 131), [])
        for other in (root, tone(7), tone(5) + tone(15), tone(-8) + .01 * tone(8),
                      np.zeros_like(root)):
            self.assertEqual(detuned_partials(root, other, 131), [])

    def test_detuned_partials_reject_invalid_windows(self):
        import numpy as np
        from bass_sustain import detuned_partials

        mono = np.zeros(RATE)
        for signal, hz in [(mono[:-1], 52), (mono, float("nan")), (mono, 0),
                           (np.full(RATE, np.nan), 52), (mono[:, None], 52)]:
            with self.assertRaises(ValueError):
                detuned_partials(signal, signal, hz)

    def test_low_bass_measurement_retains_separate_standard_partial(self):
        import numpy as np
        from bass_sustain import compare_partials

        time = np.arange(RATE) / RATE
        overtone = .2 * np.sin(2 * np.pi * 49 * time)

        def stereo(hz):
            tone = np.sin(2 * np.pi * hz * time) + overtone
            return np.column_stack((tone, tone))

        pair = stereo(24.5), stereo(24.5 * 2 ** (1 / 1200))
        for row in compare_partials(*pair, RATE):
            self.assertAlmostEqual(row["reference_hz"], 49, places=2)
            self.assertLess(abs(row["error_cents"]), .1)
        for row in compare_partials(*pair, RATE, minimum_hz=20):
            self.assertAlmostEqual(row["reference_hz"], 24.5, places=2)
            self.assertAlmostEqual(row["error_cents"], 1, delta=.03)
        for bound in (19, 36, float("nan"), None):
            with self.assertRaises(ValueError):
                compare_partials(*pair, RATE, minimum_hz=bound)

    def test_sustained_partial_includes_last_window_and_excludes_release(self):
        import numpy as np
        from bass_sustain import compare_partials

        time = np.arange(2 * RATE) / RATE
        tone = np.sin(2 * np.pi * 164.81 * time)
        reference = np.column_stack((tone * .1, tone))
        rendered = reference.copy()
        gate = 3 * RATE // 2
        rendered[gate:, :] = np.nan
        rendered[gate - 11 * WINDOW:gate, 1] = np.sin(
            2 * np.pi * 164.81 * 2 ** (.7 / 1200) * time[gate - 11 * WINDOW:gate])
        rows = compare_partials(reference, rendered, gate)
        self.assertEqual([r["start_frame"] for r in rows], [5 * WINDOW, 16 * WINDOW, 19 * WINDOW])
        self.assertEqual(rows[-1]["channel"], 1)
        self.assertAlmostEqual(rows[0]["error_cents"], 0)
        self.assertAlmostEqual(rows[-1]["error_cents"], .7, places=2)
        rendered[:gate, 1] = tone[:gate] * .2 + np.sin(4 * np.pi * 164.81 * time[:gate])
        self.assertAlmostEqual(compare_partials(reference, rendered, gate)[0]["error_cents"],
                               1200, places=2)

    def test_sustained_partial_requires_complete_audible_stereo_windows(self):
        import numpy as np
        from bass_sustain import compare_partials

        tone = np.sin(2 * np.pi * 82.4 * np.arange(RATE) / RATE)
        signal = np.column_stack((tone, tone))
        out_of_band = np.sin(2 * np.pi * 8000 * np.arange(RATE) / RATE)
        for invalid, gate in [(np.column_stack((out_of_band, out_of_band)), RATE),
                              (signal, 16 * WINDOW - 1), (signal[:-1], RATE), (tone, RATE),
                              (np.full_like(signal, np.nan), RATE), (np.ones_like(signal), RATE)]:
            with self.assertRaises(ValueError):
                compare_partials(signal, invalid, gate)

    def test_near_equal_partials_match_when_their_level_ranking_flips(self):
        import numpy as np
        from bass_sustain import compare_partials

        time = np.arange(RATE) / RATE
        # Center both tones on bins of the padded FFT so their level ranking
        # is controlled by the test amplitudes.
        frequencies = tuple(i * RATE / (1 << 17) for i in (300, 416))
        low, high = (np.sin(2 * np.pi * hz * time) for hz in frequencies)
        reference = np.repeat((low * 1.0004 + high)[:, None], 2, axis=1)
        rendered = np.repeat((low + high * 1.0004)[:, None], 2, axis=1)
        self.assertGreater(compare_partials(reference, rendered, RATE)[0]["error_cents"], 500)

        rows = compare_partials(reference, rendered, RATE, co_dominant_db=.01)
        self.assertEqual(len(rows), 4)
        for row, hz in zip(rows, frequencies * 2, strict=True):
            self.assertAlmostEqual(row["reference_hz"], hz, places=2)
            self.assertAlmostEqual(row["error_cents"], 0, places=2)

        rendered = np.repeat(low[:, None], 2, axis=1)
        rows = compare_partials(reference, rendered, RATE, co_dominant_db=.01)
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertIsNone(row["error_cents"])
            self.assertEqual(len(row["reference_hz"]), 2)
            self.assertEqual(len(row["rendered_hz"]), 1)

    def test_late_channel_change_is_not_realigned_or_renormalized(self):
        import numpy as np
        from bass_sustain import compare_windows

        first = np.random.default_rng(602).normal(0, .05, (RATE, 2))
        second = first * 2
        second[12 * WINDOW:13 * WINDOW, 1] *= -.5
        result = compare_windows(first, second, 20 * np.log10(2))
        self.assertEqual(result["windows"], 20)
        self.assertEqual(result["worst_gain_ms"], 600)
        self.assertEqual(result["worst_correlation_ms"], 600)
        self.assertAlmostEqual(result["max_gain_error_db"], 6.020599913)
        self.assertAlmostEqual(result["min_correlation"], -1)

    def test_requires_continuous_stereo_evidence(self):
        import numpy as np
        from bass_sustain import compare_windows

        first = np.full((RATE, 2), .01)
        for second in (first[:, 0], first[:4 * WINDOW - 1], np.zeros_like(first), first * np.nan):
            with self.assertRaises(ValueError):
                compare_windows(first, second, 0)

    def test_attack_offset_and_gate_bound_the_comparison(self):
        import numpy as np
        from bass_sustain import compare_takes

        signal = np.random.default_rng(619).integers(-200000, 200000, size=(RATE, 2), dtype=np.int32)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "manifest.json"

            def record(program, delay, gain):
                target = path.parent / f"{program}.wav"
                data = np.pad(signal * gain, ((PRE_ROLL + delay, 0), (0, 0)))
                data[PRE_ROLL + RATE // 2:] *= -1 if program == 6 else 1
                with wave.open(str(target), "wb") as wav:
                    wav.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
                    wav.writeframes(data.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
                return dict(file=target.name, frames=len(data), sha256=file_hash(target), program=program,
                            layer="bass", note=60, velocity=80, usable=True,
                            midi_frame=RATE, note_off_frame=RATE + RATE // 2)

            first, second = record(1, 300, 1), record(6, 401, 2)
            result = compare_takes(path, first, second)
            self.assertEqual(result["windows"], 8)
            self.assertAlmostEqual(result["gain_db"], 6.0206, places=3)
            self.assertGreater(result["min_correlation"], .99999)
            self.assertLess(result["max_gain_error_db"], .001)
            for invalid in (dict(second, velocity=48), first, dict(second, usable=False)):
                with self.assertRaisesRegex(ValueError, "separate bass"):
                    compare_takes(path, first, invalid)
