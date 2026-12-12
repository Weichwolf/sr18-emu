# SPDX-License-Identifier: GPL-3.0-only
"""Test bass velocity and key reuse with independent PCM24 fixtures."""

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

    def recording(self, velocity, *, factor=None, altered=1, preamp=28, note=60, index=0):
        import numpy as np

        folder = self.root / f"{index}-{note}-{velocity}"
        dest = folder / "extracted"
        dest.mkdir(parents=True, exist_ok=True)
        events = folder / "events.txt"
        timeline, plan = acquisition([index], "bass", 1, 1, note, 0, [velocity], 500, 250, profile="dry")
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

    def tone(self, note, **kwargs):
        import numpy as np

        t = np.arange(8000) * (2 ** ((note - 60) / 12)) / RATE
        self.source = np.rint(8000 * np.sin(t[:, None] * 2 * np.pi * [173, 298])).astype(np.int32)
        return self.recording(80, note=note, **kwargs).relative_to(self.root).as_posix()

    def test_shared_bass_screen_uses_both_indices_and_fixed_level_gain(self):
        from unittest.mock import patch
        from bass_velocity import screen_shared

        source = self.recording(80, index=633)
        target = self.recording(80, index=632, factor=40)
        upper = self.recording(112, index=632, factor=56)
        paths = [source, target, upper]
        levels = {99: 30000, 93: 15000}
        with patch("fit_kit_levels.level_table", return_value=levels):
            rows = screen_shared(paths, 632, 60, [80, 112], 633, 80, 99, 93, b"")
            self.assertEqual([row["velocity"] for row in rows], [80, 112])
            for row in rows:
                self.assertEqual((row["source_index"], row["index"]), (633, 632))
                self.assertLess(row["max_channel_error_db"], 0.001)
            with self.assertRaisesRegex(ValueError, "channel gain error"):
                screen_shared(paths, 632, 60, [112], 633, 80, 99, 99, b"")
            with self.assertRaisesRegex(ValueError, "missing velocity 80 for index 633"):
                screen_shared([target, upper], 632, 60, [112], 633, 80, 99, 93, b"")
            with self.assertRaisesRegex(ValueError, "settings differ"):
                screen_shared([source, self.recording(111, index=632, preamp=29)],
                              632, 60, [111], 633, 80, 99, 93, b"")
            with self.assertRaisesRegex(ValueError, "distinct"):
                screen_shared(paths, 632, 60, [112], 632, 80, 99, 93, b"")

    def test_discrete_bass_transposition(self):
        from bass_keys import candidate

        request = dict(index=0, source=60, note=48, velocity=80, manifests=[self.tone(60), self.tone(48)])
        before = deepcopy(self.plan)
        updated, evidence = candidate(self.plan, [request], self.root)
        self.assertEqual(self.plan, before)
        layers = updated["multisamples"][0]["layers"]
        self.assertEqual(layers[1], dict(layers[0], keys=[48, 48]))
        self.assertLess(evidence[0]["channel_error_db"], 0.01)
        with self.assertRaisesRegex(ValueError, "already assigned"):
            candidate(updated, [request], self.root)
        with self.assertRaisesRegex(ValueError, "playable bass root"):
            candidate(self.plan, [request, dict(request, source=48, note=43)], self.root)
        with self.assertRaisesRegex(ValueError, "missing indexed"):
            candidate(self.plan, [dict(request, manifests=request["manifests"][:1])], self.root)
        with self.assertRaisesRegex(ValueError, "invalid bass"):
            candidate(self.plan, [dict(request, velocity=True)], self.root)
        for settings, reason in [({"factor": 90}, "mismatch"), ({"altered": -1}, "mismatch"),
                                 ({"preamp": 29}, "settings")]:
            self.tone(48, **settings)
            with self.subTest(settings=settings), self.assertRaisesRegex(ValueError, reason):
                candidate(self.plan, [request], self.root)

    def test_transposition_needs_enough_source_before_note_off(self):
        from bass_keys import candidate

        request = dict(index=0, source=60, note=64, velocity=80, manifests=[self.tone(60), self.tone(64)])
        updated, evidence = candidate(self.plan, [request], self.root)
        self.assertEqual(updated["multisamples"][0]["layers"][1]["keys"], [64, 64])
        self.assertLess(evidence[0]["channel_error_db"], 0.01)
        with self.assertRaisesRegex(ValueError, "insufficient held audio"):
            candidate(self.plan, [dict(request, note=72, manifests=[self.tone(60), self.tone(72)])], self.root)

    def test_transposition_cli_rejects_a_partial_batch(self):
        source, dest, batch = (self.root / name for name in ("plan.json", "new.json", "batch.json"))
        source.write_text(json.dumps(self.plan))
        request = dict(index=0, source=60, note=48, velocity=80, manifests=[self.tone(60), self.tone(48)])
        command = [sys.executable, Path(__file__).with_name("bass_keys.py"), source, batch, dest]
        batch.write_text(json.dumps([request, request]))
        failed = subprocess.run(command, capture_output=True, text=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("already assigned", failed.stderr)
        self.assertFalse(dest.exists())
        batch.write_text(json.dumps([request]))
        result = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)[0]["note"], 48)
        self.assertEqual(json.loads(dest.read_text())["multisamples"][0]["layers"][1]["root"], 60)
        self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)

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

    def test_shared_key_reuses_only_a_verified_original_anchor(self):
        from bass_velocity import batch_candidate

        self.plan["multisamples"].extend([dict(kind="bass", layers=[]) for _ in range(2)])
        before = deepcopy(self.plan)
        paths = [str(self.recording(v, index=i)) for i, v in [(0, 80), (1, 80), (1, 112)]]
        request = dict(index=1, source_index=0, note=60, anchor=80, velocities=[80, 112], manifests=paths)
        result, rows = batch_candidate(self.plan, None, [request], self.root)
        self.assertEqual(self.plan, before)
        self.assertEqual([(r["source_index"], r["index"], r["velocity"]) for r in rows],
                         [(0, 1, 80), (0, 1, 112)])
        anchor = before["multisamples"][0]["layers"][0]
        self.assertEqual(result["multisamples"][1]["layers"],
                         [dict(anchor, keys=[60, 60], velocity=[v, v]) for v in (80, 112)])
        with self.assertRaisesRegex(ValueError, "already assigned"):
            batch_candidate(result, None, [request], self.root)
        with self.assertRaisesRegex(ValueError, "playable anchor"):
            batch_candidate(self.plan, None, [request, dict(request, index=2, source_index=1)], self.root)
        for index in (None, True, -1, 1, 3):
            with self.subTest(index=index), self.assertRaises(ValueError):
                batch_candidate(self.plan, None, [dict(request, source_index=index)], self.root)
        altered = str(self.recording(48, index=1, altered=-1))
        with self.assertRaisesRegex(ValueError, "correlation"):
            batch_candidate(self.plan, None, [dict(request, velocities=[48], manifests=paths + [altered])],
                            self.root)

    def test_mixed_anchors_cannot_chain_or_overwrite_layers(self):
        from bass_velocity import batch_candidate

        layers = self.plan["multisamples"][0]["layers"]
        layers.append(dict(layers[0], sample="LOUD", velocity=[112, 112], level=98))
        before = deepcopy(self.plan)
        paths = [str(self.recording(v).relative_to(self.root)) for v in (48, 64, 80, 112)]
        low = dict(index=0, note=60, anchor=80, velocities=[48], manifests=paths)
        high = dict(low, anchor=112, velocities=[64])
        result, rows = batch_candidate(self.plan, None, [low, high], self.root)
        self.assertEqual([(r["anchor"], r["velocity"]) for r in rows], [(80, 48), (112, 64)])
        self.assertEqual(result["multisamples"][0]["layers"][2:], [
            dict(layers[0], keys=[60, 60], velocity=[48, 48]),
            dict(layers[1], keys=[60, 60], velocity=[64, 64])])
        with self.assertRaisesRegex(ValueError, "request 2.*playable anchor"):
            batch_candidate(self.plan, None, [low, dict(high, anchor=48)], self.root)
        with self.assertRaisesRegex(ValueError, "request 2.*already assigned"):
            batch_candidate(self.plan, None, [low, dict(high, velocities=[48])], self.root)
        with self.assertRaisesRegex(ValueError, "invalid bass velocity request 2"):
            batch_candidate(self.plan, None, [low, {k: v for k, v in high.items() if k != "anchor"}], self.root)
        self.assertEqual(self.plan, before)

    def test_cli_accepts_per_request_anchors_and_requires_single_anchor(self):
        source, dest, batch = (self.root / name for name in ("plan.json", "new.json", "batch.json"))
        source.write_text(json.dumps(self.plan))
        paths = [str(self.recording(v).relative_to(self.root)) for v in (80, 48)]
        batch.write_text(json.dumps([dict(index=0, note=60, anchor=80, velocities=[48], manifests=paths)]))
        command = [sys.executable, Path(__file__).with_name("bass_velocity.py"), source, dest]
        failed = subprocess.run(command + ["--index", "0", "--note", "60", "--velocity", "48",
                                          "--manifest", paths[0]], capture_output=True, text=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("--anchor", failed.stderr)
        self.assertFalse(dest.exists())
        result = subprocess.run(command + ["--batch", batch], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout)[0]["anchor"], 80)
        self.assertEqual(json.loads(dest.read_text())["multisamples"][0]["layers"][0]["velocity"], [48, 48])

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
