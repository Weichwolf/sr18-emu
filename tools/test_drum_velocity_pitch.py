# SPDX-License-Identifier: GPL-3.0-only
import unittest

import numpy as np

from drum_tuning_bank import shifted
from drum_velocity_pitch import fit, pitch
from match_preset_audio import CLIP_FRAMES


class DrumVelocityPitchTest(unittest.TestCase):
    def test_pitch_depth_and_bracketed_switch(self):
        seconds = np.arange(CLIP_FRAMES) / 44100
        signal = np.sin(2 * np.pi * 380 * seconds) + np.sin(2 * np.pi * 733 * seconds)
        hard = np.sin(2 * np.pi * 483 * seconds) + np.sin(2 * np.pi * 895 * seconds)
        takes = {}
        for velocity in (20, 46, 48, 49, 51, 76, 78, 80, 81, 99, 100, 112, 113, 115, 116, 127):
            source = signal if velocity < 100 else hard
            audio = shifted(np.column_stack((source, source)), pitch(velocity, 10))
            takes[velocity] = str(velocity), (audio * velocity / 127).astype(np.float32)
        anchors = {v: takes[v] for v in (48, 80, 112)}
        self.assertEqual(fit(anchors, takes, range(8, 15))[:2], (10, 100))
        del takes[99]
        with self.assertRaisesRegex(ValueError, "pitch depth and switch"):
            fit(anchors, takes, range(8, 15))
