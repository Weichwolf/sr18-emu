# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from pad_loop_replay import RATE, held_errors, verify_loop_targets


class LoopReplayTests(unittest.TestCase):
    def test_pitch_change_excludes_release_and_keeps_the_physical_reference(self):
        time = np.arange(2 * RATE) / RATE

        def tone(hz):
            return np.column_stack((np.sin(2 * np.pi * hz * time), np.zeros_like(time)))

        hardware = tone(49)
        stereo = tone(49.1)
        mono = stereo.copy()
        mono[RATE:] = 0
        result = held_errors(hardware, stereo, mono, RATE)
        self.assertEqual(result["delta_dbfs"], [-300., -300.])
        self.assertEqual(result["stereo_pitch"], result["mono_pitch"])
        self.assertGreater(abs(result["mono_pitch"][0]["error_cents"]), 3)
        self.assertEqual(result["change"][0]["error_cents"], 0)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            held_errors(hardware, stereo, mono[:100], RATE)

    def test_require_all_affected_velocities_and_a_loop(self):
        rows = [dict(program=35, layer="bass", pad=None, note=43, velocity=v, sample_indices=[55])
                for v in (48, 80, 112)]
        record = dict(name="test", index=55, channel_count=1, loop_index=24)
        bank = Path("example")
        layer = dict(sample_index=55, level=99, key_low=40, key_high=46, velocity_low=1, velocity_high=127)
        program = dict(midi_program_number=35, pads=[dict(multisample_index=0)])
        image = dict(samples=[record], sha256="x", multisamples=[dict(layers=[layer])],
                     program_tables=dict(bass=dict(programs=[program])))
        with (patch.object(Path, "read_bytes", return_value=b""),
              patch("pad_loop_replay.inspect", return_value=image),
              patch("pad_loop_replay.read", return_value=dict(rom_sha256="x", targets=rows))):
            args = bank, "x", "test", 1
            self.assertEqual(verify_loop_targets(*args, rows[::-1]), bank / "pads.rom")
            for invalid in (rows[:-1], rows + rows[:1]):
                with self.assertRaisesRegex(ValueError, "every standard"):
                    verify_loop_targets(*args, invalid)
            image["multisamples"][0]["layers"].append(dict(layer))
            for row in rows:
                row["sample_indices"].append(55)
            self.assertEqual(verify_loop_targets(*args, rows), bank / "pads.rom")
            image["multisamples"][0]["layers"].append(dict(layer, sample_index=56))
            with self.assertRaisesRegex(ValueError, "isolated loop"):
                verify_loop_targets(*args, rows)
            record["loop_index"] = None
            with self.assertRaisesRegex(ValueError, "loop format"):
                verify_loop_targets(*args, rows)
