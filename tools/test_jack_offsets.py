# SPDX-License-Identifier: GPL-3.0-only
from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the JACK probe")
class JackOffsetsTest(unittest.TestCase):
    def setUp(self):
        import numpy as np
        from jack_offsets import BLOCK, PERIOD, PERIODS, WRAP, analyze

        first = WRAP - 8192
        self.audio = np.zeros(PERIODS, dtype=BLOCK)
        self.audio["start"] = (first + np.arange(PERIODS) * PERIOD) % WRAP
        self.events = [((first + frame) % WRAP, frame % PERIOD, 240)
                       for frame in (5056, 8056, 11056, 14056)]
        self.samples = np.zeros((PERIODS * PERIOD, 2), dtype=np.float32)
        self.notes = 21056 + np.arange(PERIOD) * 22017
        for start in self.notes:
            for frame, status in ((start, 153), (start + 17200, 137)):
                self.events.append(((first + int(frame)) % WRAP, int(frame) % PERIOD, status))
        self.samples[self.notes + 210, 1] = 0.5
        self.log = ("JACK live at 44100 Hz / 64 frames: sr18-emu\n"
                    f"JACK first frame: {first}; periods: 23001; XRuns: 0; missing audio periods: 0; "
                    "MIDI events: 132; dropped MIDI events: 0; over-budget renders: 0; "
                    "max render: 1180 us; preparation periods: 0\n")

        def score():
            self.audio["pcm"] = self.samples.reshape(PERIODS, PERIOD, 2)
            return analyze(self.audio, self.events, self.log)

        self.score = score

    def test_wrapped_clock_and_slow_hits(self):
        result = self.score()
        self.assertTrue(result["offset_probe_passed"])
        self.assertEqual(result["latency_frames"], [210] * 64)
        self.assertAlmostEqual(result["p99_ms"], 210 / 44.1)
        self.samples[self.notes[-2:] + 210] = 0
        self.samples[self.notes[-2:] + 221, 0] = 0.5
        self.assertFalse(self.score()["offset_probe_passed"])

    def test_missing_and_already_active_never_count_as_fast(self):
        self.samples[self.notes[5] + 210] = 0
        self.samples[self.notes[11] - 1, 0] = 0.5
        result = self.score()
        self.assertFalse(result["offset_probe_passed"])
        self.assertEqual(result["detected"], 62)
        self.assertIsNone(result["p99_ms"])

    def test_discontinuous_clocks_and_incomplete_probe(self):
        self.audio["start"][100:] += 64
        self.assertEqual(self.score()["timestamp_gaps"], 1)
        self.events.pop()
        with self.assertRaisesRegex(ValueError, "note pairs"):
            self.score()

    def test_repeated_period_rejects_only_the_ambiguous_onset(self):
        from jack_offsets import PERIOD

        block = (self.notes[5] + 210) // PERIOD
        self.audio["start"][block] = self.audio["start"][block - 1]
        result = self.score()
        self.assertFalse(result["offset_probe_passed"])
        self.assertEqual(result["detected"], 63)
        self.assertIsNone(result["latency_frames"][5])
        self.assertIsNone(result["p99_ms"])

    def test_short_capture_is_diagnostic_even_when_all_onsets_arrive(self):
        from jack_offsets import PERIODS, analyze

        self.score()
        result = analyze(self.audio[:-1], self.events, self.log)
        self.assertFalse(result["offset_probe_passed"])
        self.assertEqual(result["captured_periods"], PERIODS - 1)
        self.assertEqual(result["detected"], 64)

    def test_bad_phase_and_missing_counters(self):
        self.events[4] = (self.events[4][0], 2, 153)
        with self.assertRaisesRegex(ValueError, "offset"):
            self.score()
        self.log = ""
        with self.assertRaisesRegex(ValueError, "log"):
            self.score()

    def test_session_errors_reject_an_otherwise_fast_run(self):
        original = self.log
        for field in ("XRuns", "missing audio periods", "dropped MIDI events", "preparation periods"):
            self.log = original.replace(field + ": 0", field + ": 1")
            self.assertFalse(self.score()["offset_probe_passed"], field)
        self.log = original.rstrip() + "; frame discontinuities: 1\n"
        result = self.score()
        self.assertFalse(result["offset_probe_passed"])
        self.assertEqual(result["frame_discontinuities"], 1)

    def test_reference_origin_and_silent_onset(self):
        import numpy as np
        from jack_offsets import PERIOD, WRAP, analyze

        self.score()
        # Capture begins two periods after activation across a wrapping clock.
        first = WRAP - 8192
        log = self.log.replace(str(first), str(first - 2 * PERIOD)).replace("23001", "23003")
        reference = np.pad(self.samples, ((2 * PERIOD, 0), (0, 0)))
        exact = analyze(self.audio, self.events, log, reference)
        self.assertTrue(exact["offset_probe_passed"])
        self.assertEqual(exact["reference"]["live_minus_reference_frames"], [0] * PERIOD)
        hit = self.notes[5] + 210
        self.audio["pcm"][hit // PERIOD] = 0
        self.audio["pcm"][hit // PERIOD + 1, 0, 0] = 0.5
        comparison = analyze(self.audio, self.events, log, reference)["reference"]
        self.assertEqual(comparison["silent_onset_offsets"], [5])
        self.assertEqual(comparison["live_minus_reference_frames"][5], PERIOD - hit % PERIOD)
        self.assertEqual(comparison["differing_periods"], 2)
        self.assertEqual(comparison["silent_differences"], 1)
        self.assertAlmostEqual(comparison["p99_ms"], 210 / 44.1)

    def test_exact_reference_required_even_when_all_onsets_match(self):
        from jack_offsets import analyze

        self.score()
        reference = self.samples.copy()
        reference[0, 0] = -0.0
        result = analyze(self.audio, self.events, self.log, reference)
        self.assertFalse(result["offset_probe_passed"])
        self.assertEqual(result["reference"]["differing_periods"], 1)
        with self.assertRaisesRegex(ValueError, "reference"):
            analyze(self.audio, self.events, self.log, reference[:-1])
        reference[-1, 1] = float("nan")
        with self.assertRaisesRegex(ValueError, "reference"):
            analyze(self.audio, self.events, self.log, reference)

    def test_uart_loss_fails_even_when_jack_reports_no_drops(self):
        self.log += "JACK MIDI timing: packets; dropped UART bytes: 1\n"
        result = self.score()
        self.assertFalse(result["offset_probe_passed"])
        self.assertEqual(result["dropped_uart_bytes"], 1)
        self.assertEqual(result["midi_timing"], "packets")
        self.log = self.log.replace("bytes: 1", "bytes: 0")
        self.assertTrue(self.score()["offset_probe_passed"])
        self.log += "JACK MIDI timing: din; dropped UART bytes: 0\n"
        with self.assertRaisesRegex(ValueError, "UART"):
            self.score()
