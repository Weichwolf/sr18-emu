# SPDX-License-Identifier: GPL-3.0-only
from importlib.util import find_spec
import unittest

from sample_capture import RATE


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the audio comparison")
class ReleaseAudioTest(unittest.TestCase):
    def test_pad_windows_keep_both_sides_of_note_off_and_partial_tail(self):
        import numpy as np
        from release_audio import pad_window_errors

        width = RATE // 20
        gate = width + 137
        end = gate + width + 17
        hardware = np.zeros((end, 2))
        hardware[:gate, 0] = 0.1
        firmware = hardware.copy()
        firmware[width:gate, 0] *= 0.5
        firmware[gate:gate + width, 1] = 1e-6
        hardware[-17:, 1] = 0.01
        windows = pad_window_errors(hardware, firmware, gate)
        self.assertEqual([(w["start_frame"], w["end_frame"]) for w in windows],
                         [(0, width), (width, gate), (gate, gate + width), (gate + width, end)])
        self.assertEqual(windows[0]["error_db"], [0.0, None])
        self.assertAlmostEqual(windows[1]["error_db"][0], 6.0206, places=4)
        self.assertEqual(windows[2]["error_db"], [None, None])
        self.assertGreater(windows[3]["error_db"][1], 1)
        self.assertEqual(pad_window_errors(firmware, hardware, gate), windows)
        for bad_gate in (0, end, 137.5):
            with self.assertRaisesRegex(ValueError, "Note Off"):
                pad_window_errors(hardware, firmware, bad_gate)
        with self.assertRaisesRegex(ValueError, "equal lengths"):
            pad_window_errors(hardware, firmware[:-1], gate)
        firmware[-1, 1] = np.nan
        with self.assertRaisesRegex(ValueError, "finite"):
            pad_window_errors(hardware, firmware, gate)

    def test_preserves_gate_error_after_transport_calibration(self):
        import numpy as np
        from release_audio import compare_release

        gate = RATE // 2
        signal = np.zeros((2 * RATE, 2))
        signal[:gate + RATE // 50] = 0.1
        shifted = np.pad(signal, ((500, 0), (0, 0)))
        report = compare_release(signal, shifted, gate, gate + 59)
        self.assertAlmostEqual(report["firmware_crossing_ms"] - report["hardware_crossing_ms"],
                               10, places=2)
        self.assertAlmostEqual(report["windows"][0]["error_db"][0], 1.7609, places=3)
        self.assertEqual(report["windows"][1]["error_db"], [None, None])

    def test_one_sided_tail_and_missing_sustain(self):
        import numpy as np
        from release_audio import compare_release

        silent = np.zeros((RATE, 2))
        tail = silent.copy()
        tail[-1, 1] = 0.4
        report = compare_release(silent, tail, RATE // 4, RATE // 4)
        self.assertIsNone(report["hardware_crossing_ms"])
        left, right = report["windows"][-1]["error_db"]
        self.assertIsNone(left)
        self.assertGreater(right, 1)
        with self.assertRaises(ValueError):
            compare_release(silent, tail[:-1], RATE // 4, RATE // 4)

    def test_paired_gate_ignores_natural_dip_and_tracks_delayed_release(self):
        import numpy as np
        from release_audio import paired_release_ms, release_crossing

        gate = RATE // 4
        held = np.full((RATE, 2), 0.1)
        held[gate - RATE // 30:] *= .25
        short = held.copy()
        short[gate + 441:] = 0
        self.assertLess(release_crossing(short), -25)
        # A centered 89-frame power window reaches −6 dB 22 frames
        # after the start of an instantaneous cutoff.
        self.assertAlmostEqual(paired_release_ms(short, held, gate), 463000 / RATE)
        self.assertIsNone(paired_release_ms(held, held, gate))

    def test_paired_gate_rejects_bad_reference_and_transient(self):
        import numpy as np
        from release_audio import paired_release_ms

        gate = RATE // 4
        held = np.full((RATE, 2), .05)
        short = held.copy()
        short[gate:gate + RATE // 250] = 0
        self.assertIsNone(paired_release_ms(short, held, gate))
        short[gate:] = 0
        self.assertIsNone(paired_release_ms(short, -held, gate))
        self.assertIsNone(paired_release_ms(short, held * 0, gate))
        with self.assertRaises(ValueError):
            paired_release_ms(short, held[:gate], gate)
        with self.assertRaises(ValueError):
            paired_release_ms(short[:, 0], held[:, 0], gate)

    def test_long_note_alignment_never_moves_short_gate(self):
        import numpy as np
        from release_audio import measure_paired_release

        gate = RATE // 4
        short = np.full((RATE, 2), .1)
        short[:5000] = np.random.default_rng(4).normal(0, .1, (5000, 2))
        held = np.pad(short, ((37, 0), (0, 0)))
        short[gate - 441:] = 0
        report = measure_paired_release(short, held, gate, 2 * gate)
        self.assertEqual(report["held_offset_frames"], 37)
        self.assertAlmostEqual(report["crossing_ms"], -419000 / RATE)
        with self.assertRaises(ValueError):
            measure_paired_release(short, held, gate, gate + 100)
        self.assertIsNone(measure_paired_release(short, -held, gate, 2 * gate)["crossing_ms"])

    def test_gate_controls_preserve_early_release_and_reject_swapped_controls(self):
        import numpy as np
        from release_audio import compare_gate_controls

        gate = RATE // 2
        first = np.full((RATE, 2), .05)
        second = first.copy()
        for signal in (first, second):
            signal[:5000] = np.random.default_rng(7).normal(0, .1, (5000, 2))
        second[gate // 2:] *= .5
        hardware, firmware = first.copy(), second.copy()
        hardware[gate + 44:] = 0
        firmware[gate:] = 0
        result = compare_gate_controls(hardware, firmware, first, second, gate, RATE)
        self.assertAlmostEqual(result["crossing_delta_ms"], -44000 / RATE)
        self.assertAlmostEqual(result["windows"][0]["error_db"][0], 6.0206, places=4)
        swapped = compare_gate_controls(hardware, firmware, second, first, gate, RATE)
        self.assertIsNone(swapped["crossing_delta_ms"])

    def test_repeat_control_keeps_short_gates_and_one_sided_decay(self):
        import numpy as np
        from release_audio import compare_gate_repeats

        gate = RATE // 2
        held = np.full((RATE, 2), .05)
        held[:5000] = np.random.default_rng(7).normal(0, .1, (5000, 2))
        first, second = held.copy(), held.copy()
        first[gate:] = 0
        second[gate + 88:] = 0
        result = compare_gate_repeats(first, second, held, gate, gate + RATE // 4)
        self.assertAlmostEqual(result["crossing_delta_ms"], 88000 / RATE)
        before, release, after = result["windows"]
        self.assertEqual(before["error_db"], [0, 0])
        self.assertGreater(release["error_db"][1], 1)
        self.assertEqual(after["error_db"], [None, None])
        unresolved = compare_gate_repeats(first, held, held, gate, gate + RATE // 4)
        self.assertIsNone(unresolved["crossing_delta_ms"])
        with self.assertRaises(ValueError):
            compare_gate_repeats(first, second[:gate], held, gate, gate + RATE // 4)

    def test_invalid_release_windows_are_not_silent(self):
        import numpy as np
        from release_audio import window_errors

        samples = np.zeros((RATE, 2))
        for ranges in ([(10, 10)], [(-10, 0)], [(0, 1001)]):
            with self.assertRaises(ValueError):
                window_errors(samples, samples, 0, ranges)
        with self.assertRaises(ValueError):
            window_errors(samples[:, 0], samples, 0, [(0, 50)])
        samples[100, 1] = np.nan
        with self.assertRaises(ValueError):
            window_errors(samples, samples, 0, [(0, 50)])

    def test_sport_gate_uses_exact_word_timing(self):
        import numpy as np
        from release_audio import first_sport_difference
        from render_sport import WORD_CYCLES

        short = np.zeros((1024, 2), dtype=np.int32)
        held = short.copy()
        a, b = (17, short, 0), (17, held, 0)
        gate = 17 + 1001 * WORD_CYCLES
        self.assertIsNone(first_sport_difference(a, b, gate))
        held[500, 1] = 1
        self.assertEqual(first_sport_difference(a, b, gate - 3),
                         {"frame": 500, "slot": 1, "delay_cycles": 3})
        self.assertEqual(first_sport_difference(a, b, gate)["delay_cycles"], 0)
        with self.assertRaisesRegex(ValueError, "before Note Off"):
            first_sport_difference(a, b, gate + 1)
        with self.assertRaisesRegex(ValueError, "origins"):
            first_sport_difference(a, (18, held, 0), gate)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            first_sport_difference(a, b, 0)
