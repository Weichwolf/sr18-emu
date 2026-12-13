# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from reverb_assignment import SIZE, assign, match, spectrum
from reverb_bank import EARLY, KIT_REVERB, packet, parameters, prepare


class AssignmentTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(18)
        self.dry = rng.standard_normal((SIZE, 2))
        self.wet = rng.standard_normal((SIZE, 2))
        self.reference = spectrum(self.dry), spectrum(self.wet)

    def test_common_shift_and_gain(self):
        shifted = tuple(spectrum(np.roll(x, -35, axis=0) * .42) for x in (self.dry, self.wet))
        result = match(shifted, self.reference)
        self.assertTrue(result["accepted"])
        self.assertAlmostEqual(result["dry"]["lag"], -35)
        self.assertAlmostEqual(result["delay_frames"], 0)
        self.assertFalse(match((shifted[0], self.reference[1]), self.reference)["accepted"])

    def test_relative_gain_stereo_and_ambiguity(self):
        for changed in (self.wet * [1., .95], self.wet[:, ::-1], np.roll(self.wet, 2, axis=0)):
            self.assertFalse(match((self.reference[0], spectrum(changed)), self.reference)["accepted"])
        rows = assign({k: self.reference for k in range(3)}, [0, 1])
        self.assertIsNone(rows[0]["reference"])
        with self.assertRaisesRegex(ValueError, "silent"):
            spectrum(self.wet * [1., 0.])

    def test_rom_selectors_and_disabled_copy(self):
        kits = [dict(header=dict(midi_program_number=k)) for k in range(100)]
        source = dict(programs=dict(drum_percussion=kits))
        filters = {p: (150, 12000) for p in EARLY}
        self.assertEqual(len(KIT_REVERB), 100)
        self.assertEqual(set(KIT_REVERB), set(EARLY) | {85})
        self.assertEqual(KIT_REVERB[52], 11)
        self.assertEqual(parameters(85, filters, "hardware"), [0, *parameters(0, filters, "hardware")[1:]])
        with TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "filters and gates"):
                prepare(source, Path(directory), all_kits=True)
            plan = prepare(source, Path(directory), filters, "hardware", all_kits=True)
            records = plan["effect_presets"]["reverb"]
            self.assertEqual(len(records), 22)
            for kit, ref in zip(plan["programs"]["drum_percussion"], KIT_REVERB, strict=True):
                index = kit["header"]["reverb_preset"]
                self.assertGreater(index, 0)
                self.assertEqual(Path(records[index - 1]["record"]).read_bytes(), packet(ref, filters, "hardware"))
