# SPDX-License-Identifier: GPL-3.0-only
"""Check stereo pad-control fitting, including a silenced output channel."""

from ctypes.util import find_library
from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the pad mix fitter")
class FitPadMixTest(unittest.TestCase):
    def test_assignment_candidates_require_unique_sound_and_complete_bypass_consensus(self):
        from fit_pad_mix import assignment_candidates

        key = dict(program=32, layer="drum", pad=7)
        controls = dict(level=74, pan=25, tune=-2, decay=68)
        row = dict(key, profile="preset-bypass", note=48, candidates=[controls], matched=2,
                   unmatched_sha256=[], conflict=False)
        levels = dict(firmware_sha256="abc", assignments=[
            dict(key, layer="bass", gain_compatible_indices=[612]),
            dict(key, layer="percussion", gain_compatible_indices=[412]),
            dict(key, gain_compatible_indices=[213])])
        report = dict(firmware_sha256="abc", consensus=[row, dict(row, profile="stock")])
        self.assertEqual(assignment_candidates(report, levels), [dict(key, note=48, index=213, controls=controls)])
        for update in (dict(candidates=[]), dict(candidates=[controls, dict(controls, decay=69)]),
                       dict(unmatched_sha256=["missing"]), dict(matched=0), dict(conflict=True), dict(profile="stock")):
            self.assertEqual(assignment_candidates(dict(report, consensus=[row | update]), levels), [])
        for indices in ([], [213, 214]):
            ambiguous = dict(levels, assignments=[dict(key, gain_compatible_indices=indices)])
            self.assertEqual(assignment_candidates(report, ambiguous), [])
        with self.assertRaisesRegex(ValueError, "different firmware"):
            assignment_candidates(report, dict(levels, firmware_sha256="other"))
        with self.assertRaisesRegex(ValueError, "multiple bypass notes"):
            assignment_candidates(dict(report, consensus=[row, dict(row, note=49)]), levels)
        for assignments, reason in ((levels["assignments"][:-1], "missing kit"),
                                    (levels["assignments"] * 2, "duplicate kit"),
                                    ([dict(key, gain_compatible_indices=[True])], "invalid sound")):
            with self.assertRaisesRegex(ValueError, reason):
                assignment_candidates(report, dict(levels, assignments=assignments))

    def test_retake_tuning_ignores_gain_and_inactive_channels(self):
        import numpy as np
        from fit_pad_mix import rank_tunes
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, RATE

        time = (np.arange(CLIP_FRAMES) - ALIGNMENT) / RATE

        def strike(t):
            return np.column_stack([np.sin(2 * np.pi * (230 * t + 1800 * t**2)),
                                    np.cos(2 * np.pi * 370 * t)]) * 0.1

        for tune in (-12, -7, 0, 3, 12):
            with self.subTest(tune=tune):
                observed = strike(time * 2 ** (tune / 12)) * [0.35, 0]
                best, other = rank_tunes(strike(time), observed)
                self.assertEqual(best["tune"], tune)
                self.assertGreater(best["attack_correlation"], 0.999)
                self.assertGreater(best["second_correlation"], 0.999)
                self.assertGreater(best["attack_correlation"], other["attack_correlation"])
        self.assertEqual(rank_tunes(strike(time), strike(time) * 0), [])

    def test_short_attack_uses_two_independent_gain_windows(self):
        import numpy as np
        from fit_pad_mix import compare_pads, fit_pair, pan_ratios
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, RATE, WINDOW

        ratios = pan_ratios([i * 300 for i in range(100)], 72, 50)
        dry = np.random.default_rng(12).normal(0, 0.05, (CLIP_FRAMES, 2))
        observed = dry * ratios[54, 39]
        observed[ALIGNMENT + WINDOW:] *= 0.4
        self.assertFalse(fit_pair(dry, observed, ratios, 0.12)["candidates"])
        short = fit_pair(dry, observed, ratios, 0.12, short_attack=True)
        self.assertEqual(short["candidates"], [dict(level=54, pan=39)])
        observed[ALIGNMENT + RATE // 50:ALIGNMENT + 2 * RATE // 50] *= 0.5
        self.assertFalse(fit_pair(dry, observed, ratios, 0.12, short_attack=True)["candidates"])
        for option in ("fit_decay", "fit_tune", "rank_tune"):
            with self.assertRaisesRegex(ValueError, "fixed tuning"):
                compare_pads(b"", [], [], 0.12, short_attack=True, **{option: True})

    def test_short_decay_checks_both_channels_and_keeps_ambiguous_codes(self):
        import numpy as np
        from fit_pad_mix import compare_pads, decay_loss, fit_short_decay, pan_ratios
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, MissingAttack, RATE, WINDOW

        ratios = pan_ratios([i * 310 for i in range(100)], 72, 50)
        dry = np.random.default_rng(23).normal(0, 0.1, (CLIP_FRAMES, 2))
        time = np.maximum(0, np.arange(CLIP_FRAMES) - ALIGNMENT)[:, None] / RATE

        def strike(code):
            return dry * ratios[71, 24] * 10 ** (-decay_loss(code) * time / 20)

        def fit(signal):
            return fit_short_decay(dry, signal, ratios, 0.12)["candidates"]

        for code in (25, 35):
            candidate, = fit(strike(code))
            self.assertEqual([candidate[k] for k in ("level", "pan", "decay")], [71, 24, code])
            self.assertGreater(candidate["min_correlation"], 0.999)
            self.assertLess(candidate["max_error_db"], 0.01)
        shifted = fit_short_decay(np.roll(dry, 11, axis=0), strike(25), ratios, 0.12)
        self.assertEqual(shifted["delay_frames"], 11)
        self.assertEqual([c["decay"] for c in shifted["candidates"]], [25])
        self.assertEqual([c["decay"] for c in fit(strike(45))], [44, 45, 46])
        self.assertFalse(fit(dry))
        self.assertFalse(fit(strike(25) * [0, 1]))
        altered = strike(25)
        altered[ALIGNMENT + WINDOW:, 1] *= -1
        self.assertFalse(fit(altered))
        with self.assertRaises(MissingAttack):
            fit(dry[:-1])
        for option in ("fit_tune", "rank_tune", "fit_decay", "short_attack"):
            with self.assertRaisesRegex(ValueError, "short decay"):
                compare_pads(b"", [], [], 0.12, short_decay=True, **{option: True})

    def test_decay_windows_use_adjacent_audible_audio_after_alignment(self):
        import numpy as np
        from fit_pad_mix import compare_pads, decay_loss, fit_short_decay, pan_ratios
        from match_preset_audio import ALIGNMENT, CLIP_FRAMES, RATE

        ratios = pan_ratios([i * 310 for i in range(100)], 72, 50)
        dry = np.random.default_rng(42).normal(0, 0.1, (CLIP_FRAMES, 2))
        time = np.maximum(0, np.arange(CLIP_FRAMES) - ALIGNMENT)[:, None] / RATE
        for ms in (20, 30, 40):
            width = RATE * ms // 1000
            observed = dry * ratios[72, 23] * 10 ** (-decay_loss(30) * time / 20)
            observed[ALIGNMENT + 2 * width:] = 0

            def candidates(window):
                return fit_short_decay(dry, observed, ratios, 0.12, window_ms=window)["candidates"]

            self.assertFalse(candidates(60))
            self.assertIn((72, 23, 30), [(c["level"], c["pan"], c["decay"]) for c in candidates(ms)])
            observed[ALIGNMENT + width:, 1] *= -1
            self.assertFalse(candidates(ms))
        with self.assertRaisesRegex(ValueError, "window length"):
            candidates(0)
        with self.assertRaisesRegex(ValueError, "requires short decay"):
            compare_pads(b"", [], [], 0.12, decay_window_ms=20)

    def test_decay_steps_and_constant_gain_rejection(self):
        import numpy as np
        from fit_pad_mix import DECAY_FRAMES, decay_loss, fit_decay_pair, pan_ratios

        self.assertAlmostEqual(decay_loss(82), 13.90404538)
        self.assertAlmostEqual(decay_loss(95), 10.35984455)
        self.assertAlmostEqual(decay_loss(98), 9.73413711)
        for code in (0, 99):
            with self.assertRaises(ValueError):
                decay_loss(code)
        ratios = pan_ratios([i * 310 for i in range(100)], 72, 50)
        audio = np.random.default_rng(99).normal(0, 0.1, (DECAY_FRAMES, 2))
        with self.assertRaisesRegex(ValueError, "longer attack"):
            fit_decay_pair(audio[:-1], audio, ratios, 0.12, fit_tune=False)
        for strike in (audio, audio * [0, 1], np.zeros_like(audio)):
            result = fit_decay_pair(audio, strike, ratios, 0.12, fit_tune=False)
            self.assertFalse(result["candidates"])

    def test_select_pads_before_pairing_and_keep_all_velocities(self):
        from unittest.mock import patch
        from fit_pad_mix import KEYS, compare_pads

        records = []
        for layer in ("drum", "percussion"):
            for pad in (7, 8, 9):
                for velocity in (48, 80, 112):
                    take = dict(program=43, layer=layer, pad=pad, note=55 - pad, velocity=velocity,
                                sha256=f"{layer}-{pad}-{velocity}", usable=True)
                    records.append((tuple(take[k] for k in KEYS), "bypass", dict(profile="preset-bypass"), take))
        with (patch("fit_pad_mix.recordings", side_effect=[[], records]),
              patch("fit_pad_mix.level_table", return_value=[])):
            result = compare_pads(b"", [], [], 0.12, layer="drum", pads=[7, 9])
        self.assertEqual([row["observed_sha256"] for row in result["takes"]],
                         [f"drum-{pad}-{v}" for pad in (7, 9) for v in (48, 80, 112)])

    def test_filter_program_and_velocity_before_checking_dry_and_bypass_takes(self):
        from itertools import product
        from unittest.mock import patch
        from fit_pad_mix import KEYS, compare_pads

        records = []
        for program, velocity in product((0, 1, 99), (1, 80, 127)):
            take = dict(program=program, layer="drum", pad=8, note=47, velocity=velocity,
                        sha256=f"{program}-{velocity}", usable=True)
            records.append((tuple(take[k] for k in KEYS), "path", dict(profile="preset-bypass"), take))
        with (patch("fit_pad_mix.recordings", side_effect=[records, records]),
              patch("fit_pad_mix.level_table", return_value=[]),
              patch("fit_pad_mix.matching_blocker", return_value="excluded") as blocker):
            result = compare_pads(b"", [], [], 0.12, programs=[0, 99], velocities=[1, 127])
        expected = ["0-1", "0-127", "99-1", "99-127"]
        self.assertEqual([row["observed_sha256"] for row in result["takes"]], expected)
        self.assertEqual([call.args[0]["sha256"] for call in blocker.call_args_list], expected * 2)

    def test_sparse_dry_targets_keep_repeats_and_report_missing_observations(self):
        from unittest.mock import patch
        from fit_pad_mix import KEYS, compare_pads

        def record(program, pad, digest):
            take = dict(program=program, layer="drum", pad=pad, note=36 + pad, velocity=80,
                        sha256=digest, usable=False)
            return tuple(take[k] for k in KEYS), "path", dict(profile="preset-bypass"), take

        dry = [record(38, 2, "a"), record(39, 7, "b")]
        observed = [record(38, 2, "first"), record(38, 7, "other"),
                    record(38, 2, "repeat"), record(39, 7, "last")]
        with (patch("fit_pad_mix.recordings", side_effect=[dry, observed, dry, observed[:-1], dry]),
              patch("fit_pad_mix.level_table", return_value=[]),
              patch("fit_pad_mix.matching_blocker", return_value="unusable")):
            rows = compare_pads(b"", [], [], 0.12, dry_targets_only=True)["takes"]
            self.assertEqual([row["observed_sha256"] for row in rows], ["first", "repeat", "last"])
            self.assertTrue(all(row["reason"] == "unusable" for row in rows))
            with self.assertRaisesRegex(ValueError, "missing observations.*39"):
                compare_pads(b"", [], [], 0.12, dry_targets_only=True)
            with self.assertRaisesRegex(ValueError, "no selected dry"):
                compare_pads(b"", [], [], 0.12, dry_targets_only=True, velocities=[112])

    def test_decay_skips_short_gates_before_loading_audio(self):
        from unittest.mock import patch
        from fit_pad_mix import KEYS, compare_pads

        take = dict(program=44, layer="drum", pad=7, note=48, velocity=80, sha256="hit",
                    usable=True, midi_frame=0, note_off_frame=8000)
        key = tuple(take[k] for k in KEYS)
        records = [[(key, "dry", dict(preamp=[]), take)],
                   [(key, "bypass", dict(preamp=[], profile="preset-bypass"), take)]]
        for option, gate in (("fit_decay", 8000), ("short_decay", 5000)):
            take["note_off_frame"] = gate
            with (patch("fit_pad_mix.recordings", side_effect=records),
                  patch("fit_pad_mix.level_table", return_value=[]),
                  patch("fit_pad_mix.load_attack") as load):
                result = compare_pads(b"", [], [], 0.12, **{option: True})
            load.assert_not_called()
            row, = result["takes"]
            if option == "short_decay":
                self.assertEqual(row["comparisons"], [])
                self.assertIn("Note Off", row["reason"])
            else:
                self.assertIn("Note Off", row["comparisons"][0]["reason"])

    @unittest.skipUnless(find_library("samplerate"), "libsamplerate is required for tuning recovery")
    def test_decay_follows_played_time_in_both_tuning_directions(self):
        import numpy as np
        from fit_pad_mix import DECAY_FRAMES, fit_decay_pair, pan_ratios
        from match_preset_audio import ALIGNMENT, RATE

        def strike(time):
            signal = np.sin(2 * np.pi * time[:, None] * [159, 477, 1012])
            return (signal @ np.array([[0.15, 0.17], [0.09, 0.08], [0.04, 0.05]])
                    * np.maximum(0, 1 - np.exp(-180 * time[:, None])))

        ratios = pan_ratios([i * 310 for i in range(100)], 72, 50)
        time = (np.arange(DECAY_FRAMES) - ALIGNMENT) / RATE
        for tune in (-3, 0, 3):
            with self.subTest(tune=tune):
                observed = strike(time * 2 ** (tune / 12)) * ratios[71, 24]
                observed *= 10 ** (-10.35984455 * time[:, None] / 20)
                result = fit_decay_pair(strike(time), observed, ratios, 0.12, fit_tune=True)
                candidate, = result["candidates"]
                self.assertEqual([candidate[k] for k in ("level", "pan", "tune", "decay")],
                                 [71, 24, tune, 95])
                self.assertLess(candidate["rms_residual_db"], 0.03)

    def test_decay_preserves_bright_attacks_between_sample_positions(self):
        import numpy as np
        from fit_pad_mix import DECAY_FRAMES, decay_loss, fit_decay_pair, pan_ratios
        from match_preset_audio import ALIGNMENT, RATE

        rng = np.random.default_rng(384)
        frequencies = rng.uniform(1000, 15500, 128)
        phase = rng.uniform(0, 2 * np.pi, 128)
        weights = rng.normal(0, 0.01, (128, 2))

        def strike(time):
            return np.sin(2 * np.pi * time[:, None] * frequencies + phase) @ weights

        ratios = pan_ratios([i * 310 for i in range(100)], 72, 50)
        time = (np.arange(DECAY_FRAMES) - ALIGNMENT) / RATE
        for shift in (-0.375, 0.5):
            with self.subTest(shift=shift):
                observed = strike(time + shift / RATE) * ratios[79, 44]
                observed *= 10 ** (-decay_loss(75) * time[:, None] / 20)
                result = fit_decay_pair(strike(time), observed, ratios, 0.05, fit_tune=False)
                candidate, = result["candidates"]
                self.assertEqual([candidate[k] for k in ("level", "pan", "decay")], [79, 44, 75])
                self.assertLess(candidate["rms_residual_db"], 0.01)

    def test_fixed_windows_count_one_observation_and_keep_short_gate_evidence(self):
        from unittest.mock import patch
        import numpy as np
        from fit_pad_mix import KEYS, compare_fixed_windows, pad_consensus
        from match_preset_audio import CLIP_FRAMES, RATE

        audio = np.random.default_rng(12).normal(0, 0.1, (CLIP_FRAMES, 2))
        take = dict(program=3, layer="drum", pad=4, note=38, velocity=80, sha256="hit", usable=True,
                    midi_frame=0, note_off_frame=RATE * 15 // 100)
        key = tuple(take[k] for k in KEYS)
        dry = dict(preamp=[], pad_properties={"drum": {"40": 72, "41": 50, "42": 0, "43": 0, "44": 0}})
        observed = dict(preamp=[], profile="preset-bypass")
        records = [[(key, "dry", dry, take)], [(key, "bypass", observed, take)]]
        with (patch("fit_pad_mix.recordings", side_effect=records * 5),
              patch("fit_pad_mix.level_table", return_value=[i * 300 for i in range(100)]),
              patch("fit_pad_mix.load_attack", return_value=(audio, 0))):
            result = compare_fixed_windows(b"", [], [], 0.08, dry_targets_only=True)
            observed["profile"] = "stock"
            with self.assertRaisesRegex(ValueError, "effects-bypassed"):
                compare_fixed_windows(b"", [], [], 0.08)

        fits = {row["method"]: row["comparisons"][0] for row in result["takes"]}
        self.assertEqual(set(fits), {"gain_60ms", "gain_20ms", "decay_120ms", "decay_220ms"})
        self.assertIn("Note Off", fits["decay_220ms"]["reason"])
        self.assertEqual(fits["gain_60ms"]["candidates"], fits["gain_20ms"]["candidates"])
        pad, = pad_consensus(result["takes"])
        self.assertEqual(pad["matched"], 1)
        self.assertEqual(pad["candidates"], [dict(level=72, pan=50, tune=0)])

    def test_short_decay_retry_retains_all_widths_only_for_unmatched_strikes(self):
        from unittest.mock import patch
        from fit_pad_mix import compare_fixed_windows, pad_consensus

        def compare(*args, decay_window_ms=None, **kwargs):
            rows = []
            for digest in ("first", "second"):
                choices = []
                if digest == "first" or decay_window_ms in (20, 40):
                    choices.append(dict(level=72, pan=50, decay=decay_window_ms or 20))
                rows.append(dict(program=3, layer="drum", pad=4, note=38, velocity=80,
                                 observed_sha256=digest, profile="preset-bypass",
                                 comparisons=[dict(candidates=choices)]))
            return dict(takes=rows)

        with patch("fit_pad_mix.compare_pads", side_effect=compare):
            result = compare_fixed_windows(b"", [], [], 0.12, retry_short_decay=True)
        self.assertEqual(len(result["takes"]), 11)
        self.assertEqual([(t["observed_sha256"], t["method"]) for t in result["takes"][8:]],
                         [("second", f"decay_{width}ms") for width in (40, 60, 80)])
        pad, = pad_consensus(result["takes"])
        self.assertEqual(pad["matched"], 2)
        self.assertEqual(pad["candidates"], [dict(level=72, pan=50, tune=0, decay=20)])

    def test_consensus_counts_observations_and_keeps_conflicts_and_misses(self):
        from fit_pad_mix import pad_consensus

        a = dict(level=86, pan=23, tune=1)
        b = dict(level=82, pan=29)

        def strike(digest, velocity, *options, profile="preset-bypass"):
            return dict(profile=profile, program=48, layer="percussion", pad=12, note=72,
                        velocity=velocity, observed_sha256=digest,
                        comparisons=[dict(candidates=[option]) for option in options])

        first = strike("first", 80, a, b)
        second = strike("second", 112, a)
        missed = strike("missed", 48)
        stock = strike("stock", 80, b, profile="stock")
        bypass, other = pad_consensus([first, first, missed, second, stock])
        self.assertEqual(bypass["matched"], 2)
        self.assertEqual(bypass["candidates"], [a])
        self.assertEqual(bypass["unmatched_sha256"], ["missed"])
        self.assertFalse(bypass["conflict"])
        self.assertEqual(other["candidates"], [dict(b, tune=0)])
        conflict, = pad_consensus([second, strike("third", 80, b)])
        self.assertTrue(conflict["conflict"])
        self.assertEqual(conflict["candidates"], [])
        changed_decay, = pad_consensus([strike("slow", 48, dict(a, decay=95)),
                                       strike("fast", 80, dict(a, decay=82))])
        self.assertTrue(changed_decay["conflict"])
        empty, = pad_consensus([missed])
        self.assertFalse(empty["conflict"])
        self.assertEqual(empty["matched"], 0)
        self.assertEqual(empty["candidates"], [])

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

    def test_fixed_dry_tuning_is_reported_and_cannot_be_fitted_again(self):
        from unittest.mock import patch
        import numpy as np
        from fit_pad_mix import KEYS, compare_pads
        from match_preset_audio import CLIP_FRAMES

        audio = np.random.default_rng(7).normal(0, 0.1, (CLIP_FRAMES, 2))
        take = dict(program=54, layer="percussion", pad=8, note=68, velocity=80, sha256="hit", usable=True)
        key = tuple(take[k] for k in KEYS)
        dry = dict(preamp=[], pad_properties={"percussion": {"40": 72, "41": 50, "42": -4}})
        observed = dict(preamp=[], profile="preset-bypass")
        records = [[(key, "dry", dry, take)], [(key, "bypass", observed, take)]]
        with (patch("fit_pad_mix.recordings", side_effect=records * 5),
              patch("fit_pad_mix.level_table", return_value=[i * 300 for i in range(100)]),
              patch("fit_pad_mix.load_attack", return_value=(audio, 0))):
            result = compare_pads(b"", [], [], 0.08)
            solution, = result["takes"][0]["comparisons"]
            self.assertEqual(solution["dry_tune"], -4)
            self.assertEqual(solution["candidates"], [{"level": 72, "pan": 50, "tune": -4}])
            with self.assertRaisesRegex(ValueError, "untransposed"):
                compare_pads(b"", [], [], 0.08, fit_tune=True)
            with self.assertRaisesRegex(ValueError, "untransposed"):
                compare_pads(b"", [], [], 0.08, rank_tune=True)
            dry["profile"] = "preset-tuned"
            take["dry_tune"] = dry["pad_properties"]["percussion"].pop("42")
            tuned = compare_pads(b"", [], [], 0.08)
            self.assertEqual(tuned, result)
            self.assertNotIn("42", dry["pad_properties"]["percussion"])
            dry["profile"] = "preset-dry"
            dry["pad_properties"]["percussion"]["42"] = 0
            result = compare_pads(b"", [], [], 0.08, rank_tune=True)
            solution, = result["takes"][0]["comparisons"]
            self.assertEqual(solution["retake_tunings"][0]["tune"], 0)
            self.assertNotIn("candidates", solution)
            with self.assertRaisesRegex(ValueError, "separately"):
                compare_pads(b"", [], [], 0.08, rank_tune=True, fit_decay=True)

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
