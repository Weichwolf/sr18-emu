# SPDX-License-Identifier: GPL-3.0-only
"""Check temporary filter edits and SR-18 filter table selection."""

from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("numpy"), "NumPy is required for filter comparisons")
class PadFilterTest(unittest.TestCase):
    def test_coarse_sweep_suggests_neighbors_only_for_a_clear_bracket(self):
        from pad_filter import suggest_filter_codes

        self.assertEqual(suggest_filter_codes({75: .73, 65: -.86, 85: 1.83}), [69, 70, 71])
        self.assertEqual(suggest_filter_codes({65: -1.01, 75: .21}), [72, 73, 74])
        for gains in ({}, {65: .1, 75: .2}, {65: -.1, 75: None}, {65: -.1, 75: float("nan")},
                      {65: -.01, 75: .02, 85: .025}, {65: -.2, 75: .1, 85: -.1},
                      {65: -.1, 66: .1}, {65: -.04, 75: .01}):
            with self.subTest(gains=gains):
                self.assertEqual(suggest_filter_codes(gains), [])

    def test_filter_requires_distinct_adjacent_codes_at_each_velocity(self):
        from pad_filter import select_filter

        def sweep(center, velocity):
            return [dict(code=code, velocity=velocity,
                         factory=dict(attack=.999, rms_error_db=.01 if code == center else .2))
                    for code in range(max(0, center - 1), min(100, center + 2))]

        for code in (0, 64, 99):
            rows = [row for v in (48, 80, 112) for row in sweep(code, v)]
            self.assertEqual(select_filter(rows), code)
            self.assertIsNone(select_filter(rows[:-1]))
            self.assertIsNone(select_filter(rows + rows[:1]))
        rows = sweep(64, 48) + sweep(64, 80)
        self.assertIsNone(select_filter(rows))
        self.assertIsNone(select_filter(rows + sweep(65, 112)))
        self.assertIsNone(select_filter(rows + sweep(64, 112) + sweep(65, 127)))
        for error in (None, .01, .04, float("nan")):
            final = sweep(64, 112)
            final[0]["factory"]["rms_error_db"] = error
            self.assertIsNone(select_filter(rows + final))

    def test_quadratic_velocity_term_and_upper_limit(self):
        from pad_filter import effective_filter
        from build_sound_rom import multisample_record

        self.assertEqual([effective_filter(36, v, 99) for v in (0, 48, 80, 112, 127)], [36, 50, 75, 99, 99])
        self.assertEqual(effective_filter(60, 80, 98), 98)
        self.assertEqual(effective_filter(60, 80, 99), 99)
        self.assertEqual(effective_filter(0, 127, 73), 73)
        for args in ((100, 80, 0), (99, 128, 0), (0, -1, 0), (0, 80, 100)):
            with self.assertRaises(ValueError):
                effective_filter(*args)
        spec = dict(name="DRUM", kind="drum", layers=[], velocity_to_filter=99)
        self.assertEqual(multisample_record(spec, {})[-3], 99)
        with self.assertRaisesRegex(ValueError, "velocity controls"):
            multisample_record(dict(spec, velocity_to_filter=100), {})

    def test_bass_sweep_selects_a_single_key_and_restores_both_program_channels(self):
        from pad_filter import plan
        from sample_capture import pad_selection, property_message, RATE

        events, meta = plan(6, "bass", 1, [28, 29, 30], [112], 1400, bass_note=60)
        self.assertEqual(len(meta["takes"]), 4)
        data = {f: bytes(payload) for f, _, *payload in events}
        for take in meta["takes"]:
            start = take["midi_frame"]
            self.assertEqual(data[start], bytes([0x90, 60, 112]))
            self.assertEqual(data[start + 3 * RATE // 5], bytes([0x80, 60, 0]))
            if take["step"]:
                self.assertEqual(data[start - 3 * RATE // 10], property_message(pad_selection("bass", 1)))
                self.assertEqual(data[start - RATE // 5], property_message(take["edit"]))
        for channel in (0, 9):
            changes = [msg[1] for msg in data.values() if msg[0] == 0xC0 + channel]
            self.assertEqual(changes[-1], 0)
        for layer, pad, note in (("drum", 1, 60), ("bass", 2, 60), ("bass", 1, None), ("bass", 1, 128)):
            with self.assertRaises(ValueError):
                plan(6, layer, pad, [28, 29], bass_note=note)

    def test_attack_sweep_uses_attack_property_and_keeps_factory_reference(self):
        from pad_filter import plan
        from sample_capture import property_message, RATE

        events, meta = plan(44, "bass", 1, [0, 1, 2], [80], 1650, bass_note=60, parameter="attack")
        self.assertEqual([t["edit"] for t in meta["takes"]], [{}, {43: 0}, {43: 1}, {43: 2}])
        data = {f: bytes(payload) for f, _, *payload in events}
        for take in meta["takes"][1:]:
            self.assertEqual(data[take["midi_frame"] - RATE // 5], property_message(take["edit"]))
        with self.assertRaises(ValueError):
            plan(44, "bass", 1, [0, 1], bass_note=60, parameter="unknown")

    def test_filter_sweep_and_factory_reload(self):
        from pad_filter import plan
        from sample_capture import pad_selection, property_message, RATE
        from preset_capture import acquisition

        events, meta = plan(12, "drum", 11, [35, 36, 37])
        self.assertEqual([(t["edit"], t["velocity"]) for t in meta["takes"]],
                         [(edit, v) for edit in ({}, {46: 35}, {46: 36}, {46: 37}) for v in (48, 80)])
        self.assertTrue(all(a[0] < b[0] for a, b in zip(events, events[1:])))
        data = {f: bytes(payload) for f, _, *payload in events}
        for t in meta["takes"][2::2]:
            start = t["midi_frame"]
            self.assertEqual(data[start - 3 * RATE // 10], property_message(pad_selection("drum", 11)))
            self.assertEqual(data[start - RATE // 5], property_message(t["edit"]))
        base, _ = acquisition([12], {"drum": 10, "percussion": 10}, [11], [], [48, 80], 1, 3350,
                              650, 0, ["drum"], bypass_effects=True, pad_gate_ms=900)
        self.assertEqual([e[1:] for e in events[-6:]], [e[1:] for e in base[-6:]])
        for codes in ([36], [35, 35], [0, 100]):
            with self.assertRaises(ValueError):
                plan(12, "drum", 11, codes)

    def test_filter_measurement_requires_unmodified_events_and_independent_takes(self):
        self.check_measurement("filter", 46)

    def test_decay_sweep_is_independent_of_filter_depth(self):
        self.check_measurement("decay", 44)

    def check_measurement(self, parameter, field):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import numpy as np
        from capture_audio import RATE, file_hash
        from compare_pad_decay import FRAMES
        from pad_filter import analyze, plan
        from sample_capture import write_plan

        events, meta = plan(12, "drum", 11, [35, 36, 37, 59, 60, 99], [80], parameter=parameter)
        self.assertEqual(meta["takes"][1]["edit"], {field: 35})
        with TemporaryDirectory() as directory:
            root = Path(directory) / "sweep"
            write_plan(root, events, meta, 10, 0, meta["program_change_channels"])
            (root / "octa-5-6-raw.wav").write_bytes(b"audio")
            samples = [dict(t, usable=True, sha256=str(i)) for i, t in enumerate(meta["takes"])]
            manifest = dict(meta, samples=samples, sample_rate_hz=RATE, octa_inputs=[5, 6], channels=2,
                            pcm_bits=24, xruns=0, dropped_midi_events=0,
                            events_sha256=file_hash(root / "events.txt"),
                            plan_sha256=file_hash(root / "capture-plan.json"),
                            capture_sha256=file_hash(root / "octa-5-6-raw.wav"))
            path = root / "extracted/manifest.json"
            path.parent.mkdir()
            path.write_text(json.dumps(manifest))
            audio = np.random.default_rng(12).normal(0, 0.01, (FRAMES, 2))

            def load(path, row, clip_frames):
                code = row["edit"].get(str(field), 36)
                return audio * min(code + 39, 99), 0

            with patch("pad_filter.load_attack", side_effect=load):
                result = analyze(root, events, meta)
                self.assertEqual(result["matching_codes"], [36])
                if parameter == "filter":
                    self.assertEqual(result["compatible_depths"], [99])
                else:
                    self.assertEqual(result["parameter"], "decay")
                    self.assertEqual(result["selected_decay"], 36)
                    self.assertNotIn("compatible_depths", result)
                self.assertEqual(result["rms_window_ms"], 50)
                audio[RATE * 4 // 100:] = 0
                self.assertEqual(analyze(root, events, meta)["matching_codes"], [])
                short = analyze(root, events, meta, short=True)
                self.assertEqual(short["rms_window_ms"], 10)
                self.assertEqual(short["matching_codes"], [36])
                self.assertEqual(short.get("compatible_depths"), result.get("compatible_depths"))
                samples[1]["sha256"] = samples[0]["sha256"]
                path.write_text(json.dumps(manifest))
                with self.assertRaisesRegex(ValueError, "repeated"):
                    analyze(root, events, meta)
                with self.assertRaisesRegex(ValueError, "requested"):
                    analyze(root, events[:-1], meta)
