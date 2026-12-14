# SPDX-License-Identifier: GPL-3.0-only

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pad_tail_batch import held_capture
from sample_capture import RATE, acquisition, write_plan


class HeldCaptureTest(unittest.TestCase):
    def test_checks_the_indexed_schedule_and_each_strike(self):
        events, plan = acquisition([270, 277], "drum", 1, 10, 36, 0, [48, 112], 5400, 4600,
                                   profile="dry", repeats=2)
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "capture"
            write_plan(folder, events, plan, 10, 0)
            path = folder / "extracted" / "manifest.json"
            original = json.loads((folder / "capture-plan.json").read_text())
            samples = [dict(row) for row in original["takes"]]
            preamp = [{"sensitivity_index": 51}, {"sensitivity_index": 51}]
            (folder / "preamp.json").write_text(json.dumps(preamp))
            capture = dict(original, samples=samples, preamp=preamp, jack_period_frames=512,
                           source_frame_count=plan["seconds"] * RATE)
            with (patch("pad_tail_batch.verified_capture", return_value=capture),
                  patch("pad_tail_batch.capture_receipt", return_value=(plan["seconds"] * RATE, 512))):
                self.assertEqual(held_capture(path), samples)
                samples[0]["requested_multisample_index"] = 277
                with self.assertRaisesRegex(ValueError, "indexed MIDI schedule"):
                    held_capture(path)
                samples[0]["requested_multisample_index"] = 270
                event_path = folder / "events.txt"
                event_path.write_text(event_path.read_text().split("\n", 1)[1])
                with self.assertRaisesRegex(ValueError, "indexed MIDI schedule"):
                    held_capture(path)


if __name__ == "__main__":
    unittest.main()
