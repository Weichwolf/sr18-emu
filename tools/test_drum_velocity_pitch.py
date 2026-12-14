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
        velocities = (20, 46, 48, 49, 51, 76, 78, 79, 80, 81, 92, 99, 100,
                      112, 113, 115, 116, 123, 127)
        for upper, switch in ((False, 100), (True, 80)):
            with self.subTest(shared_upper=upper):
                takes = {}
                for velocity in velocities:
                    source = signal if velocity < switch else hard
                    depth = 0 if upper and velocity >= switch else 10
                    audio = shifted(np.column_stack((source, source)), pitch(velocity, depth))
                    takes[velocity] = str(velocity), (audio * velocity / 127).astype(np.float32)
                anchors = {v: takes[v] for v in (48, 80, 112)}
                depths = range(15) if upper else range(8, 15)
                expected = (10, 0) if upper else (10, 10)
                self.assertEqual(fit(anchors, takes, depths, shared_upper=upper)[:2],
                                 (expected, switch))
                del takes[switch - 1]
                with self.assertRaisesRegex(ValueError, "pitch depth and switch"):
                    fit(anchors, takes, depths, shared_upper=upper)
