# SPDX-License-Identifier: GPL-3.0-only
"""Test bass velocity reuse with independent PCM24 fixtures."""

from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import wave

from capture_audio import RATE, file_hash
from sample_capture import acquisition


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the preset matcher")
class BassVelocityTest(unittest.TestCase):
    def setUp(self):
        import numpy as np

        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = np.random.default_rng(600).integers(-20000, 20000, (8000, 2), dtype=np.int32)
        layer = {"sample": "NOTE60", "keys": [52, 60], "velocity": [80, 80],
                 "root": 60, "tuning_cents": 7, "level": 91}
        self.plan = {"multisamples": [{"kind": "bass", "layers": [layer]}]}

    def recording(self, velocity, *, factor=None, altered=1, preamp=28):
        import numpy as np

        folder = self.root / str(velocity)
        dest = folder / "extracted"
        dest.mkdir(parents=True, exist_ok=True)
        events = folder / "events.txt"
        timeline, plan = acquisition([0], "bass", 1, 1, 60, 0, [velocity], 500, 250, profile="dry")
        events.write_text("".join(" ".join(map(str, event)) + "\n" for event in timeline))
        data = self.source * (velocity if factor is None else factor)
        data[3100:, 1] *= altered
        clip = dest / "note.wav"
        with wave.open(str(clip), "wb") as audio:
            audio.setparams((2, 3, RATE, 0, "NONE", "uncompressed"))
            audio.writeframes(bytes(600 * 6))
            audio.writeframes(data.astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
        row = dict(plan["takes"][0], usable=True, file=clip.name,
                   frames=len(data) + 600, sha256=file_hash(clip))
        info = dict(sample_rate_hz=RATE, octa_inputs=[5, 6], channels=2, pcm_bits=24,
                    xruns=0, dropped_midi_events=0, events_sha256=file_hash(events), profile="dry",
                    samples=[row], preamp=[preamp, preamp], pad_properties={}, effect_properties={})
        path = dest / "manifest.json"
        path.write_text(json.dumps(info))
        return path

    def test_adds_only_the_measured_note_and_velocities(self):
        from bass_velocity import candidate

        before = deepcopy(self.plan)
        paths = [self.recording(v) for v in (48, 80, 112)]
        updated, evidence = candidate(self.plan, 0, 60, 80, [48, 112], paths)
        self.assertEqual(self.plan, before)
        layers = updated["multisamples"][0]["layers"]
        self.assertEqual([layer["velocity"] for layer in layers], [[48, 48], [80, 80], [112, 112]])
        self.assertEqual([layer["keys"] for layer in layers], [[60, 60], [52, 60], [60, 60]])
        self.assertEqual(layers[0], dict(layers[1], keys=[60, 60], velocity=[48, 48]))
        self.assertEqual(len(evidence), 2)
        self.assertLess(max(abs(r["gain_error_db"]) for r in evidence), 0.001)
        with self.assertRaisesRegex(ValueError, "already assigned"):
            candidate(updated, 0, 60, 80, [48], paths)

    def test_rejects_unequal_controls_gain_and_changed_second_window(self):
        from bass_velocity import candidate

        anchor = self.recording(80)
        for settings, reason in [
            ({"preamp": 52}, "settings"),
            ({"factor": 80}, "velocity 112 vs 80.*channel gain error"),
            ({"altered": -1}, "attack window 2 correlation"),
            ({"altered": 2}, "channel gain error"),
        ]:
            with self.subTest(settings=settings), self.assertRaisesRegex(ValueError, reason):
                candidate(self.plan, 0, 60, 80, [112], [anchor, self.recording(112, **settings)])
        with self.assertRaisesRegex(ValueError, "missing velocity"):
            candidate(self.plan, 0, 60, 80, [48], [anchor])
        info = json.loads(anchor.read_text())
        info["samples"][0]["midi_frame"] += 1
        anchor.write_text(json.dumps(info))
        with self.assertRaisesRegex(ValueError, "gate mismatch"):
            candidate(self.plan, 0, 60, 80, [48], [anchor])
        (anchor.parents[1] / "events.txt").write_text("")
        with self.assertRaisesRegex(ValueError, "event hash"):
            candidate(self.plan, 0, 60, 80, [48], [anchor])

    def test_transition_requires_distinct_waveforms_and_adjacent_probes(self):
        from bass_velocity import screen_transition

        paths = [self.recording(v) for v in (80, 110, 111, 112)]
        with self.assertRaisesRegex(ValueError, "ambiguous velocity"):
            screen_transition(paths, 0, 60, (80, 112), 111)
        with self.assertRaisesRegex(ValueError, "strictly between"):
            screen_transition(paths, 0, 60, (80, 112), 112)
        with self.assertRaisesRegex(ValueError, "missing velocity 109"):
            screen_transition(paths, 0, 60, (80, 112), 110)

        self.source = self.source[::-1].copy()
        paths[2:] = [self.recording(v) for v in (111, 112)]
        rows = screen_transition(paths, 0, 60, (80, 112), 111)
        self.assertEqual([(r["anchor"], r["velocity"]) for r in rows], [(80, 110), (112, 111)])
        paths[-1] = self.recording(112, preamp=29)
        with self.assertRaisesRegex(ValueError, "settings differ"):
            screen_transition(paths, 0, 60, (80, 112), 111)

    def test_rejects_ambiguous_or_overfull_layers(self):
        from bass_velocity import candidate

        layers = self.plan["multisamples"][0]["layers"]
        layers.append(deepcopy(layers[0]))
        with self.assertRaisesRegex(ValueError, "one playable"):
            candidate(self.plan, 0, 60, 80, [48], [])
        layers *= 8
        with self.assertRaisesRegex(ValueError, "insufficient"):
            candidate(self.plan, 0, 60, 80, [48], [])

    def test_batch_keeps_original_anchor_and_attributes_each_pair(self):
        from bass_velocity import batch_candidate

        paths = [str(self.recording(v).relative_to(self.root)) for v in (80, 48, 112)]
        requests = [dict(index=0, note=60, velocities=[v], manifests=[paths[0], p])
                    for v, p in zip((48, 112), paths[1:])]
        before = deepcopy(self.plan)
        updated, rows = batch_candidate(self.plan, 80, requests, self.root)
        self.assertEqual([(r["index"], r["note"], r["anchor"], r["velocity"]) for r in rows],
                         [(0, 60, 80, 48), (0, 60, 80, 112)])
        self.assertEqual(len(updated["multisamples"][0]["layers"]), 3)
        self.assertEqual(rows[0]["reference_sha256"], rows[1]["reference_sha256"])
        with self.assertRaisesRegex(ValueError, "request 3.*already assigned"):
            batch_candidate(self.plan, 80, requests + requests[:1], self.root)
        self.assertEqual(self.plan, before)

    def test_batch_rejects_malformed_requests(self):
        from bass_velocity import batch_candidate

        request = dict(index=0, note=60, velocities=[48], manifests=["manifest.json"])
        for batch in ([], {}, [dict(request, anchor=48)], [dict(request, velocities=[True])],
                      [dict(request, index=False)], [dict(request, manifests="manifest.json")]):
            with self.subTest(batch=batch), self.assertRaises(ValueError):
                batch_candidate(self.plan, 80, batch, self.root)

    def test_cli_writes_only_after_all_requests_pass(self):
        source, dest, batch = (self.root / name for name in ("plan.json", "new.json", "batch.json"))
        source.write_text(json.dumps(self.plan))
        manifests = [str(self.recording(v).relative_to(self.root)) for v in (80, 48)]
        request = dict(index=0, note=60, velocities=[48], manifests=manifests)
        command = [sys.executable, Path(__file__).with_name("bass_velocity.py"), source, dest,
                   "--anchor", "80", "--batch", batch]
        batch.write_text(json.dumps([request, dict(request, velocities=[112])]))
        failed = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("request 2", failed.stderr)
        self.assertFalse(dest.exists())
        batch.write_text(json.dumps([request]))
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)[0]["velocity"], 48)
        layers = json.loads(dest.read_text())["multisamples"][0]["layers"]
        self.assertEqual([row["velocity"] for row in layers], [[48, 48], [80, 80]])
        self.assertEqual(json.loads(source.read_text()), self.plan)
