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
