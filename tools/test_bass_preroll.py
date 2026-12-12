# SPDX-License-Identifier: GPL-3.0-only
"""Exercise guarded bass cuts in both the source and packed PCM."""
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from build_sound_rom import wave_record
from sound_rom import SAMPLE
from test_build_sound_rom import wave_fixture


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the PCM edge fitter")
class BassPrerollTest(unittest.TestCase):
    def test_shared_crossing_keeps_early_attack_in_either_channel(self):
        import numpy as np
        from bass_preroll import guard_cut

        pcm = np.full((128, 2), -5, dtype=np.int16)
        pcm[22:25] = 5
        pcm[31:, 0] = 7
        pcm[35, 1] = -32768
        pcm[42:] = 3
        self.assertEqual(guard_cut(pcm, 44100), 24)
        pcm[:35, 1] = -4
        self.assertEqual(guard_cut(pcm, 44100), 0)
        pcm[:5] = 0
        pcm[5] = 17
        self.assertEqual(guard_cut(pcm, 44100), 0)

    def test_guard_uses_capture_time_and_stops_before_loop(self):
        import numpy as np
        from bass_preroll import guard_cut

        pcm = np.zeros((128, 1), dtype=np.int16)
        self.assertEqual(guard_cut(pcm, 44100), 44)
        self.assertEqual(guard_cut(pcm, 32048), 31)
        self.assertEqual(guard_cut(pcm, 11025), 11)
        self.assertEqual(guard_cut(pcm[:12], 11025), 0)
        self.assertEqual(guard_cut(pcm[:13], 11025), 11)

    def test_onset_bin_requires_two_quiet_frames_across_both_channels(self):
        import numpy as np
        from bass_preroll import guard_cut

        pcm = np.full((128, 2), -1, dtype=np.int16)
        pcm[13] = 0
        pcm[30:32] = [[-13, -12], [9, 8]]
        pcm[32:] = 121
        self.assertEqual(guard_cut(pcm, 22251), 13)
        self.assertEqual(guard_cut(pcm, 22251, onset_bin=True), 30)
        pcm[31, 1] = 17
        self.assertEqual(guard_cut(pcm, 22251, onset_bin=True), 13)
        pcm[31, 1] = -2
        self.assertEqual(guard_cut(pcm, 22251, onset_bin=True), 13)
        pcm[30:] = -1
        pcm[46:] = 100
        self.assertEqual(guard_cut(pcm, 22251, onset_bin=True), 13)
        self.assertEqual(guard_cut(pcm[:40], 22251, onset_bin=True), 0)

    def test_rejects_an_amplified_prefix(self):
        import numpy as np
        from bass_preroll import checked_cut

        with TemporaryDirectory() as directory:
            root = Path(directory)
            audio = np.zeros((2048, 1), dtype="<i2")
            audio[20] = 10
            spec = dict(frames=[0, len(audio)], loop_frame=1024, source_gain_db=6,
                        **wave_fixture(root, "gain.wav", 44100, 1, 2, audio.tobytes()))
            with self.assertRaisesRegex(ValueError, "quiet limit"):
                checked_cut(spec, root)

    def test_keeps_loop_waveform_and_excludes_non_bass_users(self):
        import numpy as np
        from bass_preroll import candidate

        with TemporaryDirectory() as directory:
            root = Path(directory)
            audio = np.zeros((2048, 2), dtype="<i2")
            audio[51:1024] = [100, -200]
            audio[1024:] = np.tile([0, 200, 0, -200], 512).reshape(1024, 2)
            spec = dict(name="LOW", frames=[0, len(audio)], loop_frame=1024,
                        **wave_fixture(root, "low.wav", 44100, 2, 2, audio.tobytes()))
            plan = dict(samples=[spec], multisamples=[dict(kind="bass", layers=[dict(sample="LOW")])])
            original = deepcopy(plan)
            output, rows = candidate(plan, root, ["LOW"])
            self.assertEqual(plan, original)
            self.assertEqual(rows[0]["removed_frames"], 44)
            updated, = output["samples"]
            self.assertEqual(updated["frames"], [44, 2048])
            self.assertEqual(updated["loop_frame"], 1024)
            before, after = (wave_record(s, root, align_pcm=True) for s in [spec, updated])
            old_frames, _, _, _, old_loop = SAMPLE.unpack_from(before)
            new_frames, _, _, _, new_loop = SAMPLE.unpack_from(after)
            self.assertEqual(old_loop - new_loop, 44)
            self.assertEqual(old_frames - old_loop, new_frames - new_loop)
            pcm = np.frombuffer(after, "<i2", offset=SAMPLE.size).reshape(2, new_frames)
            self.assertFalse(pcm[:, [0, new_loop, -1]].any())
            with self.assertRaisesRegex(ValueError, "untrimmed"):
                candidate(output, root, ["LOW"])
            with self.assertRaisesRegex(ValueError, "named bass"):
                candidate(plan, root, ["UNKNOWN"])
            spec["sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "hash"):
                candidate(plan, root, ["LOW"])
            plan["multisamples"].append(dict(kind="drum", layers=[dict(sample="LOW")]))
            with self.assertRaisesRegex(ValueError, "outside"):
                candidate(plan, root, ["LOW"])
