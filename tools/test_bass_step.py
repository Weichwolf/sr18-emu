# SPDX-License-Identifier: GPL-3.0-only
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from build_sound_rom import wave_record
from test_build_sound_rom import wave_fixture


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the audio tools")
class BassStepTest(unittest.TestCase):
    def test_retuned_record_checks_all_voices_and_interior_keys(self):
        from bass_step import verify_retuned_source
        from sound_rom import SAMPLE

        def record(rate, loop=1):
            return SAMPLE.pack(4, rate, 1, 2, loop) + bytes(8)

        def voices(tune):
            return [dict(kind="bass", layers=[dict(sample="A", root=52, keys=[key, key],
                                                  tuning_cents=tune, level=99)])
                    for key in (52, 60)]

        old, new = voices(2), voices(-269)
        before, after = record(42476), record(49673)
        self.assertEqual(verify_retuned_source(before, after, old, new, "A"), 2)
        for bad in (after[:-1] + b"x", record(49673, 2), record(49674)):
            with self.assertRaises(ValueError):
                verify_retuned_source(before, bad, old, new, "A")
        with self.assertRaises(ValueError):
            verify_retuned_source(before, after, old, new[:1], "A")
        for change in (dict(level=98), dict(tuning_cents=-268), dict(sample="B")):
            altered = deepcopy(new)
            altered[1]["layers"][0].update(change)
            with self.assertRaises(ValueError):
                verify_retuned_source(before, after, old, altered, "A")
        for group in (old, new):
            group[0]["layers"][0]["keys"] = [52, 60]
        with self.assertRaisesRegex(ValueError, "key 53"):
            verify_retuned_source(before, after, old, new, "A")

    def test_paired_loop_tracks_both_keys_and_separations(self):
        from bass_step import fit_paired_loop, phase_step
        from bass_source import playback_ratio

        period = 40664.356133
        peaks = [164.087864, 165.59655, 260.475943, 262.91554]
        a, b, c, d = [hz * period / (44100 * 152) for hz in peaks]
        fit = fit_paired_loop(period, 33400, 33500, 8, [(0, a, b), (800, c, d)])
        self.assertEqual(fit["source_rate_hz"], 33438)
        self.assertEqual(fit["loop_frames"], round(period * playback_ratio(fit["source_rate_hz"])))
        self.assertEqual(fit["steps"], [50257, 50719, 79779, 80526])
        self.assertEqual(fit["steps"], [phase_step(fit["playback_rate_hz"], fit["tuning_cents"] + k)
                                        for k in (-8, 8, 792, 808)])
        for lower, upper in zip(fit["errors_cents"][::2], fit["errors_cents"][1::2]):
            self.assertLess(max(abs(lower), abs(upper), abs(upper - lower)), .005)

    def test_paired_loop_rejects_invalid_measurements(self):
        from bass_step import fit_paired_loop

        for pairs in ([], [(0, 1, 1)], [(0, 1, float("inf"))], [(3600, .9, 1.1)]):
            with self.assertRaises(ValueError):
                fit_paired_loop(1000, 30000, 40000, 8, pairs)
        for period, detune in ((0, 8), (1, 8), (1000, 0), (1000, 1.1)):
            with self.assertRaises(ValueError):
                fit_paired_loop(period, 30000, 40000, detune, [(0, .9, 1.1)])

    def test_q16_steps_match_firmware_repeats(self):
        from bass_step import phase_step, pitch_factor

        self.assertEqual(pitch_factor(-900), 2435)
        self.assertEqual(pitch_factor(-1200), 2048)
        self.assertEqual(pitch_factor(0), 4096)
        self.assertEqual(pitch_factor(1200), 8192)
        for rate, cents, expected in ((22251, 0, 19972), (22154, 8, 19975), (22164, 7, 19976)):
            self.assertEqual(phase_step(rate, cents), 33596)
            self.assertEqual(phase_step(rate, cents - 900), expected)
        self.assertEqual(phase_step(43403, 2400), 1 << 18)
        self.assertEqual(phase_step(43403, 3600), 1 << 18)
        for pitch in (-4801, 4800, 0.5):
            with self.assertRaises(ValueError):
                pitch_factor(pitch)

    def test_nearest_step_keeps_an_exact_root_and_avoids_unnecessary_edits(self):
        from bass_step import fit_step

        fit = fit_step(22251, -9, 46116, 153728.537662)
        self.assertAlmostEqual(fit["target_step"], 19975.52164, places=4)
        self.assertEqual((fit["playback_rate_hz"], fit["tuning_cents"]), (22164, 7))
        self.assertEqual(fit["fitted_step"], 19976)
        exact = fit_step(22251, -9, 46116, 153728.537662 * fit["target_step"] / 19972)
        self.assertEqual((exact["playback_rate_hz"], exact["tuning_cents"]), (22251, 0))
        for value in (0, -1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                fit_step(22251, -9, 46116, value)

    def test_one_loop_fits_the_root_transposition_and_two_detuned_voices(self):
        from bass_step import fit_shared_loop, phase_step

        period = 13142.042258 / 13
        ratio = period / (16184.898988 / 6)
        voices = [(-1699, ratio), (-1710, ratio * 2 ** (-11.1093 / 1200)),
                  (-1690, ratio * 2 ** (8.9865 / 1200))]
        fit = fit_shared_loop(period, 17500, 19900, voices)
        self.assertEqual((fit["source_rate_hz"], fit["loop_frames"]), (19282, 442))
        self.assertEqual((fit["playback_rate_hz"], fit["tuning_cents"]), (19184, 9))
        self.assertEqual(fit["steps"], [29114, 10911, 10841, 10968])
        self.assertEqual(fit["steps"][0], phase_step(fit["source_rate_hz"], 0))
        self.assertLess(max(map(abs, fit["errors_cents"])), .035)
        self.assertEqual(len(voices), 3)

    def test_shared_loop_reaches_lower_tuning_limit_across_three_keys(self):
        from bass_step import fit_shared_loop, phase_step

        # Program 48, measured fundamentals on keys 43, 52 and 60.
        voices = [(-1700, 48.995425 / 130.814033), (-800, 82.392606 / 130.814033)]
        fit = fit_shared_loop(20227.19385, 38900, 41600, voices)
        self.assertEqual((fit["source_rate_hz"], fit["loop_frames"]), (39851, 18278))
        self.assertEqual((fit["playback_rate_hz"], fit["tuning_cents"]), (42222, -100))
        self.assertEqual(fit["steps"], [phase_step(39851, 0), 22537, 37899])
        self.assertLess(max(map(abs, fit["errors_cents"])), .004)

    def test_shared_loop_requires_valid_ratios_and_a_playable_source(self):
        from bass_step import fit_shared_loop

        for voices in ([], [(0, 0)], [(1, float("inf"))], [(-3501, 1)], [(1.5, 1)]):
            with self.assertRaises(ValueError):
                fit_shared_loop(500, 10000, 10100, voices)
        for period, low, high in ((float("nan"), 2, 3), (1, 10, 11), (500, 1000, 999),
                                  (100, 0, 1), (100, 1000, 65536), (1e100, 2, 100)):
            with self.assertRaises(ValueError):
                fit_shared_loop(period, low, high, [(0, 1)])

    def test_detuned_pair_preserves_single_voice_and_fits_both_partials(self):
        from bass_step import fit_detuned_pair, phase_step

        for rate, lower, upper, hz, cents, pair, steps in (
                (17763, -8.0554, 7.5534, 17763, 0, [-8, 8], [26695, 26937]),
                (12775, -8.0956, 8.0167, 12790, -2, [-10, 6], [19198, 19378])):
            fit = fit_detuned_pair(rate, lower, upper)
            self.assertEqual((fit["playback_rate_hz"], fit["tuning_cents"]), (hz, cents))
            self.assertEqual(phase_step(rate, 0), phase_step(hz, cents))
            self.assertEqual(fit["root_step"], phase_step(rate, 0))
            self.assertEqual(fit["pair_cents"], pair)
            self.assertEqual(fit["pair_steps"], steps)
            self.assertLess(max(map(abs, fit["errors_cents"])), 0.05)

    def test_three_doubles_preserve_the_existing_single_voice(self):
        from bass_step import fit_shared_pairs, phase_step

        targets = [(-6.18044, 5.63633), (-8.1091, 8.0131), (-10.0397, 9.9239)]
        fit = fit_shared_pairs(35815, -54, targets)
        self.assertEqual(fit["root_step"], phase_step(35815, -54))
        self.assertEqual((fit["playback_rate_hz"], fit["tuning_cents"]), (51091, -669))
        self.assertEqual(phase_step(51091, -669), fit["root_step"])
        self.assertEqual(fit["pair_cents"], [-675, -663, -677, -661, -679, -659])
        self.assertEqual(fit["pair_steps"], [52226, 52584, 52170, 52659, 52113, 52716])
        errors = fit["errors_cents"]
        self.assertLess(max(map(abs, errors)), .07)
        for a, b in zip(errors[::2], errors[1::2]):
            self.assertLess(abs(a - b), .05)

    def test_shared_pairs_preserve_both_played_keys(self):
        from bass_step import fit_shared_pairs, phase_step

        targets = [(-7.9364, 7.9007), (-8.0982, 8.0322)]
        fit = fit_shared_pairs(42476, 2, targets, transpositions=[0, 800])
        hz, cents = fit["playback_rate_hz"], fit["tuning_cents"]
        self.assertEqual((hz, cents), (49673, -269))
        self.assertEqual(fit["pair_steps"], [63905, 64491, 101443, 102395])
        for i, shift in enumerate((0, 800)):
            self.assertEqual(phase_step(hz, cents + shift), phase_step(42476, 2 + shift))
            for j in range(2 * i, 2 * i + 2):
                self.assertEqual(phase_step(hz, fit["pair_cents"][j] + shift), fit["pair_steps"][j])
            a, b = fit["errors_cents"][2 * i:2 * i + 2]
            self.assertLess(max(abs(a), abs(b), abs(a - b)), .041)
        for shifts in ([], [0], [0, 800.5], [0, 4800]):
            with self.assertRaises(ValueError):
                fit_shared_pairs(42476, 2, targets, transpositions=shifts)

    def test_shared_pairs_reject_missing_or_invalid_targets(self):
        from bass_step import fit_shared_pairs

        for tuning, targets in ((0, []), (1201, [(-8, 8)]), (1.5, [(-8, 8)]),
                                (0, [(-8, 8), (-6, 0)]), (0, [(float("nan"), 8)])):
            with self.assertRaises(ValueError):
                fit_shared_pairs(35815, tuning, targets)

    def test_detuned_pair_requires_resolved_offsets_on_opposite_sides(self):
        from bass_step import fit_detuned_pair

        for lower, upper in ((0, 8), (-8, -2), (8, -8), (-101, 8),
                             (-8, 0.2), (float("nan"), 8), (-8, float("inf"))):
            with self.assertRaises(ValueError):
                fit_detuned_pair(12775, lower, upper)

    def test_candidate_retains_packed_waveform_and_checks_all_references(self):
        import numpy as np
        from bass_step import candidate
        from sound_rom import SAMPLE

        with TemporaryDirectory() as directory:
            root = Path(directory)
            pcm = np.tile([0, 1000, 0, -1000], 1024).astype("<i2")
            spec = dict(name="TEST", frames=[0, 4096], loop_frame=1024,
                        **wave_fixture(root, "source.wav", 22251, 1, 2, pcm.tobytes()))
            layers = [dict(sample="TEST", root=52, keys=[note, note], velocity=[v, v])
                      for note in (43, 52) for v in (48, 80, 112)]
            plan = dict(samples=[spec], multisamples=[dict(kind="bass", layers=layers)])
            original = deepcopy(plan)
            before = wave_record(spec, root, align_pcm=True)
            frames, _, _, _, loop = SAMPLE.unpack_from(before)
            period = 153728.537662 * (frames - loop) / 46116
            output, fit = candidate(plan, root, "TEST", 43, period)
            self.assertEqual(plan, original)
            self.assertEqual(fit["fitted_step"], 19976)
            self.assertEqual({item["tuning_cents"] for item in output["multisamples"][0]["layers"]}, {7})
            after = wave_record(output["samples"][0], root, align_pcm=True)
            self.assertEqual(before[:4] + before[6:], after[:4] + after[6:])
            self.assertEqual(SAMPLE.unpack_from(after)[1], 22164)
            for change in (dict(root=51), dict(keys=[42, 43]), dict(tuning_cents=1),
                           dict(velocity_to_tune=1)):
                altered = deepcopy(plan)
                altered["multisamples"][0]["layers"][-1].update(change)
                with self.assertRaises(ValueError):
                    candidate(altered, root, "TEST", 43, period)
            plan["multisamples"].append(dict(kind="drum", layers=[layers[0]]))
            with self.assertRaises(ValueError):
                candidate(plan, root, "TEST", 43, period)
