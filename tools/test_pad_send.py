# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from pad_send import acquisition, bass_acquisition, check_source, curve, direct_spectrum, identify, reflection
from pad_send_bank import assignments, verify_sends
from sample_capture import property_message


class PadSendTest(unittest.TestCase):
    def test_factory_bass_probe_preserves_sends_and_uses_bass_midi(self):
        events, plan = bass_acquisition([41, 46, 54])
        takes = plan["takes"]
        self.assertEqual(plan["program_change_channels"], [10, 1])
        self.assertEqual([take["program"] for take in takes], [41, 46, 54])
        for take in takes:
            self.assertIsNone(take["send_setting"])
            self.assertEqual(take["layer"], "bass")
            self.assertIn((take["midi_frame"], 3, 0x90, 52, 80), events)
        for event in events:
            if event[2] == 240:
                self.assertNotIn(49, event[9:-1:5])
        with self.assertRaises(ValueError):
            bass_acquisition([54, 54])

    def test_bass_calibration_and_pack_addresses(self):
        events, plan = bass_acquisition([46], calibration=True)
        self.assertEqual([take["send_setting"] for take in plan["takes"]], list(range(100)))
        for level in range(100):
            edit = tuple(property_message(plan["pad_properties"] | {49: level}))
            self.assertEqual(sum(event[2:] == edit for event in events), 1)
        controls = [dict(gains=[level] * 4, lag_frames=6335, sha256=str(level)) for level in range(100)]
        bass = dict(controls[48], program=46, layer="bass", pad=1, value=48, estimates=[48] * 4, sha256="bass")
        report = dict(layer="bass", calibration=controls, rows=[bass], programs=[46])
        self.assertEqual(assignments(report), {(46, 1): 48})
        with self.assertRaises(ValueError):
            assignments(report | {"rows": [bass | {"layer": "drum"}]})

    def test_decoded_sends_check_layer_and_address(self):
        report = dict(programs=[30], rows=[dict(program=30, layer="percussion", pad=1, value=14)])
        pad = dict(layer="percussion", pad=1, effect_send=14)
        kit = dict(midi_program_number=30, pads=[pad])
        verify_sends([dict(midi_program_number=29, pads=[]), kit], report)
        for changed in ([], [pad, pad], [pad | dict(layer="drum")], [pad | dict(effect_send=0)]):
            with self.assertRaises(ValueError):
                verify_sends([kit | dict(pads=changed)], report)

    def test_direct_sound_independent_of_gain_and_return(self):
        rng = np.random.default_rng(191)
        sound = np.zeros((12000, 2))
        sound[256:4800] = rng.normal(size=(4544, 2))
        reference = direct_spectrum(sound)
        take = np.roll(sound, 5, axis=0) * [.3, .7]
        take[6335:] += sound[:-6335]
        check_source(take, reference)
        take[:5200, 1] = sound[:5200, 0]
        with self.assertRaisesRegex(ValueError, "unexpected direct pad sound"):
            check_source(take, reference)

    def test_factory_sweep_preserves_send_and_reloads_kit(self):
        events, meta = acquisition(2)
        self.assertEqual(len(meta["takes"]), 24)
        self.assertEqual([t["pad"] for t in meta["takes"]], list(range(1, 13)) * 2)
        self.assertEqual([e[3] for e in events if e[2] == 201][-1], 0)
        self.assertNotIn(49, meta["pad_properties"])
        for event in events:
            if event[2] == 240:
                self.assertNotIn(49, event[9:-1:5])
        sweep, cal = acquisition(0, True)
        self.assertEqual([t["send_setting"] for t in cal["takes"]], list(range(100)))
        for k in range(100):
            data = tuple(property_message(cal["pad_properties"] | {49: k}))
            self.assertEqual(sum(e[2:] == data for e in sweep), 1)

    def test_delayed_stereo_projection(self):
        rng = np.random.default_rng(18)
        source = np.zeros((16384, 2))
        source[256:4400] = rng.normal(size=(4144, 2))
        result = reflection(source + np.roll(source, 6335, axis=0) * [.1, .2])
        self.assertAlmostEqual(result["lag_frames"], 6335)
        np.testing.assert_allclose(result["gains"], [.1, .2, .1, .2])
        with self.assertRaisesRegex(ValueError, "missing"):
            reflection(source * 0)

    def test_calibration_and_disagreement(self):
        rows = [dict(gains=[k] * 4, lag_frames=6335, sha256=str(k)) for k in range(100)]
        reference = curve(rows)
        for k, row in enumerate(rows):
            self.assertEqual(identify(row, reference)["value"], k)
        for bad in (dict(rows[1], gains=[1, 2, 1, 2]), dict(rows[1], lag_frames=6300),
                    dict(rows[1], gains=[105] * 4)):
            self.assertIsNone(identify(bad, reference)["value"])
        with self.assertRaisesRegex(ValueError, "unresolved"):
            curve(rows[::-1])
        samples = [dict(rows[32], estimates=[32] * 4, value=32, program=0, layer=layer, pad=pad,
                        sha256=f"{layer}-{pad}") for layer in ("drum", "percussion") for pad in range(1, 13)]
        report = dict(calibration=rows, rows=samples, programs=[0])
        self.assertEqual(assignments(report), {(0, k): 32 for k in range(1, 25)})
        samples[-1]["value"] = 31
        with self.assertRaisesRegex(ValueError, "changed"):
            assignments(report)
        samples.pop()
        with self.assertRaisesRegex(ValueError, "incomplete"):
            assignments(report)

    def test_only_send_is_edited_before_replaying_factory_notes(self):
        from pad_send_replay import prepare
        from sample_capture import RATE, pad_selection
        plan = dict(programs=[3], profile="stock", program_change_channels=[10, 1], seconds=7,
                    takes=[dict(layer="drum", pad=10, midi_frame=RATE, note_off_frame=2 * RATE,
                                window_frames=2 * RATE)])
        events = [(0, 2, 201, 3), (RATE, 3, 153, 49, 112), (2 * RATE, 3, 137, 49, 0),
                  (4 * RATE, 2, 201, 0)]
        result, meta = prepare(plan, events, {(3, slot): slot for slot in range(1, 25)}, 10)
        self.assertEqual(len(result), 52)
        for slot in range(24):
            selection = pad_selection("drum" if slot < 12 else "percussion", slot % 12 + 1)
            self.assertEqual(result[1 + 2 * slot][2:], tuple(property_message(selection)))
            self.assertEqual(result[2 + 2 * slot][2:], tuple(property_message({49: slot + 1})))
        self.assertEqual(result[-3], (4 * RATE, 3, 153, 49, 112))
        self.assertEqual(result[-2], (5 * RATE, 3, 137, 49, 0))
        self.assertEqual(result[-1][0], 7 * RATE + round(2.4 * RATE))
        self.assertEqual(meta["takes"][0]["window_frames"], round(4.4 * RATE))
