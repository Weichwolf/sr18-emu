# SPDX-License-Identifier: GPL-3.0-only

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from stock_replay import (BYTE_CYCLES, CORE_RATE, FIELDS, FIRST_WORD, FRAME_CYCLES, GAIN, PRE_ROLL,
                          RATE, VELOCITIES, attack_spectrum, grouped, native_wav_receipt, schedule, screen,
                          screen_gate_settings, schedules, summarize, targets)


def pcm(signal):
    samples = np.rint(signal * (1 << 23)).astype("<i4")
    return samples.view(np.uint8).reshape(-1, 4)[:, :3].tobytes()


class StockReplayTest(unittest.TestCase):
    def test_direct_wav_rejects_incomplete_cadence_and_clipping(self):
        native_frames = 15625
        stop = FIRST_WORD + (native_frames - 1) * FRAME_CYCLES + 6912
        ending = f"Reached cycle {stop} at 0xffa00000\n"
        valid = (f"WAV render: first SPORT0 word cycle {FIRST_WORD}; words 31250; "
                 "frames 15876; clipped samples 0\n")
        with TemporaryDirectory() as temp:
            case = Path(temp)
            (case / "audio.wav").write_bytes(b"PCM fixture")
            log = case / "emulator.log"
            log.write_text(valid + ending)
            report = native_wav_receipt(case, stop)
            self.assertEqual(report["native_frames"], native_frames)
            self.assertEqual(report["frames"], 15876)
            for bad in (valid, ending, valid + valid + ending,
                        valid.replace("31250", "31249") + ending,
                        valid.replace("15876", "15875") + ending,
                        valid.replace("samples 0", "samples 1") + ending,
                        valid.replace(str(FIRST_WORD), str(FIRST_WORD + 1)) + ending,
                        valid + ending.replace(str(stop), str(stop - 1))):
                log.write_text(bad)
                with self.assertRaises(ValueError):
                    native_wav_receipt(case, stop)

    def test_subset_uses_whole_stock_sessions(self):
        first = Path("stock/a/extracted/manifest.json")
        second = Path("stock/b/extracted/manifest.json")
        sessions = {first: [1, 2, 3], second: [4, 5]}
        self.assertEqual(schedules(sessions, ["b"]), {second: [4, 5]})
        self.assertEqual(schedules(sessions, None), sessions)
        for names in ([], ["a", "a"], ["b", "diagnostic"]):
            with self.assertRaises(ValueError):
                schedules(sessions, names)
        with self.assertRaises(ValueError):
            schedules({first: [1], Path("copy") / first: [2]}, None)

    def test_serial_order_and_stop(self):
        events = b"0 2 201 5\n0 3 153 42 80\n0 3 153 44 112\n4410 3 137 42 0\n"
        wire, starts, stop = schedule(events, 1)
        timeline = [tuple(map(int, line.split())) for line in wire.splitlines()]
        self.assertEqual([v for _, v in timeline[-11:]], [201, 5, 153, 42, 80, 153, 44, 112, 137, 42, 0])
        self.assertEqual(starts[0, 10, 42, 80], 3 * CORE_RATE + 5 * BYTE_CYCLES)
        self.assertEqual(starts[0, 10, 44, 112], 3 * CORE_RATE + 8 * BYTE_CYCLES)
        self.assertLessEqual(4 * CORE_RATE, stop)
        self.assertLess(stop, 4 * CORE_RATE + FRAME_CYCLES)
        self.assertEqual((stop - FIRST_WORD) % FRAME_CYCLES, FRAME_CYCLES * 3 // 4)
        for data in (b"0 2 153 42 80", b"0 3 153 42 80\n0 3 153 42 80", b"44100 3 137 42 0"):
            with self.assertRaises(ValueError):
                schedule(data, 1)

    def test_diagnostic_program_preserves_all_note_times(self):
        events = b"44100 2 201 2\n63945 3 153 36 112\n"
        direct, starts, end = schedule(events, 5)
        wire, primed, stop = schedule(events, 5, prior_program=10)
        self.assertEqual((starts, end), (primed, stop))
        self.assertEqual(wire.splitlines()[-5:], direct.splitlines()[-5:])
        self.assertEqual(len(wire.splitlines()), len(direct.splitlines()) + 8)
        for prior in (-1, 100, False):
            with self.assertRaises(ValueError):
                schedule(events, 5, prior_program=prior)
        with self.assertRaises(ValueError):
            schedule(b"1 2 201 2", 5, prior_program=10)

    def test_gain_polarity_stereo_and_missing_attack(self):
        rng = np.random.default_rng(7)
        signal = np.zeros((RATE // 2, 2))
        signal[PRE_ROLL + 1000:] = rng.normal(0, .05, (len(signal) - PRE_ROLL - 1000, 2))
        hw = pcm(signal)
        play = signal / GAIN
        result = screen(hw, pcm(play), RATE // 4)
        for metric in ("note_db", "tail_db", "band_db"):
            self.assertLess(result[metric], .001)
        self.assertGreater(result["attack"], .999)
        pair = {}
        detailed = screen(hw, pcm(play), RATE // 4, spectrum=True, aligned_pair=pair)
        self.assertEqual(pair["gate"], RATE // 4)
        self.assertEqual(pair["hardware"].shape, (result["frames"], 2))
        np.testing.assert_allclose(pair["hardware"], pair["firmware"], atol=1e-6)
        bands = detailed.pop("attack_spectrum")
        self.assertEqual(result, detailed)
        self.assertLess(max(map(abs, bands["firmware_minus_hardware_db"])), .001)
        play[:, 1] *= .5
        changed = screen(hw, pcm(play), RATE // 4)
        self.assertAlmostEqual(changed["note_db"], 6.0206, places=3)
        self.assertEqual(screen(hw, bytes(len(hw)), RATE // 4)["unresolved"], "firmware")
        self.assertEqual(screen(bytes(len(hw)), hw, RATE // 4)["unresolved"], "hardware")
        with self.assertRaises(ValueError):
            screen(hw, hw[:-6], RATE // 4)

    def test_attack_spectrum_sign_channels_and_duration(self):
        time = np.arange(RATE // 4) / RATE
        tones = np.sin(2 * np.pi * time[:, None] * [500, 14000])
        changed = tones * [.5, 2]
        changed[RATE * 120 // 1000:] = 0
        bands = attack_spectrum(tones, changed)
        for low, ratio in [(250, .5), (13000, 2)]:
            index = bands["edges_hz"].index(low)
            self.assertAlmostEqual(bands["firmware_minus_hardware_db"][index], 20 * np.log10(ratio))
        self.assertIsNone(attack_spectrum(tones, changed[:500]))
        self.assertEqual(attack_spectrum(tones, tones * 0)["firmware_minus_hardware_db"], [None] * 11)

    def test_strike_aligns_when_one_detector_skips_the_quiet_start(self):
        rng = np.random.default_rng(18)
        attack = rng.normal(0, .02, (RATE // 4, 2))
        attack[:700] *= .1
        start = PRE_ROLL + 44
        delay = 220
        hardware = np.zeros((RATE // 2, 2))
        firmware = np.zeros_like(hardware)
        hardware[:PRE_ROLL] = .002 * (-1.) ** np.arange(PRE_ROLL)[:, None]
        hardware[start + delay:start + delay + len(attack)] = attack
        firmware[start:start + len(attack)] = attack / GAIN

        result = screen(pcm(hardware), pcm(firmware), RATE // 4)
        self.assertAlmostEqual(result["raw_delta_ms"], -1000 * delay / RATE, places=2)
        self.assertGreater(result["attack"], .999)
        self.assertGreater(result["second"], .999)
        self.assertLess(result["tail_db"], .001)

    def test_body_alignment_recovers_after_a_separate_early_transient(self):
        attack = np.random.default_rng(29).normal(0, .04, (RATE // 5, 2))
        hardware = np.zeros((RATE // 2, 2))
        firmware = np.zeros_like(hardware)
        start = PRE_ROLL + RATE * 34 // 1000
        delay = 220
        hardware[start + delay:start + delay + len(attack)] = attack
        firmware[start:start + len(attack)] = attack
        early = PRE_ROLL + RATE // 500
        firmware[early:early + RATE // 200] = .009

        result = screen(pcm(hardware), pcm(firmware / GAIN), RATE // 4)

        self.assertGreater(result["body_alignment_correlation"], .999)
        self.assertAlmostEqual(result["raw_delta_ms"], -1000 * delay / RATE, places=2)
        self.assertLess(result["detector_delta_ms"], -25)
        self.assertLess(result["tail_db"], .002)

    def test_body_alignment_recovers_when_hardware_detects_noise_before_the_strike(self):
        attack = np.random.default_rng(84).normal(0, .04, (RATE // 5, 2))
        hardware = np.zeros((RATE // 2, 2))
        firmware = np.zeros_like(hardware)
        start = PRE_ROLL + RATE // 200
        delay = 1700
        firmware[start:start + len(attack)] = attack
        hardware[start + delay:start + delay + len(attack)] = attack
        noise = PRE_ROLL + RATE // 500
        hardware[noise:noise + RATE // 200] = .009

        result = screen(pcm(hardware), pcm(firmware / GAIN), RATE // 4)

        self.assertGreater(result["body_alignment_correlation"], .999)
        self.assertAlmostEqual(result["raw_delta_ms"], -1000 * delay / RATE, places=2)
        self.assertGreater(result["detector_delta_ms"], 0)
        self.assertLess(result["tail_db"], .02)

    def test_gate_settings_compare_at_unity_gain(self):
        signal = np.zeros((RATE // 2, 2))
        signal[PRE_ROLL + 1000:] = np.random.default_rng(8).normal(0, .05, (len(signal) - PRE_ROLL - 1000, 2))
        factory = pcm(signal)
        signal[-4000:, 0] *= .5
        comparison = screen_gate_settings(factory, pcm(signal), RATE // 4)
        self.assertLess(screen_gate_settings(factory, factory, RATE // 4)["note_db"], .001)
        self.assertAlmostEqual(comparison["tail_db"], 6.0206, places=3)
        self.assertIn("factory_dbfs", comparison["worst_block"])
        self.assertIn("replay_dbfs", comparison["worst_block"])

    def test_signed_tail_evidence_on_partial_release_block(self):
        signal = np.zeros((RATE // 2, 2))
        signal[PRE_ROLL + 1000:] = np.random.default_rng(12).normal(0, .02, (len(signal) - PRE_ROLL - 1000, 2))
        play = signal / GAIN
        for scale in (.25, 2.):
            test = play.copy()
            test[-400:, 1] *= scale
            result = screen(pcm(signal), pcm(test), RATE // 4 + 100)
            block = result["worst_block"]
            self.assertEqual(block["channel"], 1)
            self.assertTrue(block["after_note_off"])
            self.assertEqual(block["end_frame"], result["frames"])
            self.assertLess(block["end_frame"] - result["worst_frame"], RATE // 20)
            delta = block["firmware_dbfs"][1] - block["hardware_dbfs"][1]
            self.assertEqual(delta > 0, scale > 1)
            self.assertAlmostEqual(abs(delta), result["tail_db"])

    def test_silent_second_window_has_no_correlation(self):
        signal = np.zeros((RATE // 2, 2))
        signal[PRE_ROLL + 400:PRE_ROLL + 600] = .05
        result = screen(pcm(signal), pcm(signal / GAIN), RATE // 4)
        self.assertIsNone(result["second"])
        self.assertGreater(result["attack"], .999)

    def test_complete_grid_and_accounting(self):
        rows = [dict(zip(FIELDS, t, strict=True), sha256=str(i), manifest="x")
                for i, t in enumerate(targets(range(100), VELOCITIES))]
        self.assertEqual(len(grouped(rows)), 1)
        for invalid in (rows[:-1], rows + rows[:1], [rows[0] | dict(sha256="1")] + rows[1:]):
            with self.assertRaises(ValueError):
                grouped(invalid)
        good = rows[0] | dict(note_db=.5, tail_db=1., band_db=1.5)
        bad = good | rows[1] | dict(note_db=.51, tail_db=1.01)
        totals = summarize([good, bad, rows[2] | dict(unresolved="hardware")])["totals"]
        self.assertEqual(totals, dict(missing=8097, unresolved=1, measured=2, within_limits=1,
                                      note_failures=1, tail_failures=1, band_failures=0))
        for invalid in ([good, good], [good | dict(band_db=float("nan"))]):
            with self.assertRaises(ValueError):
                summarize(invalid)

    def test_planned_off_anchor_holdout_counts_missing_targets(self):
        measured = (22, "drum", 10, 49, 87)
        unresolved = (22, "drum", 10, 49, 89)
        missing = (76, "drum", 11, 51, 64)
        row = dict(zip(FIELDS, measured, strict=True), sha256="recording1",
                   note_db=.1, tail_db=.2, band_db=.3)
        other = dict(zip(FIELDS, unresolved, strict=True), sha256="recording2",
                     unresolved="hardware")
        report = summarize([row, other], expected=[measured, unresolved, missing])
        self.assertEqual(report["totals"], dict(missing=1, unresolved=1, measured=1,
                                               within_limits=1, note_failures=0,
                                               tail_failures=0, band_failures=0))
        self.assertEqual(report["programs"][76]["missing"], 1)
        with self.assertRaises(ValueError):
            summarize([row], expected=[missing])
        with self.assertRaises(ValueError):
            summarize([row], expected=[measured, measured])
