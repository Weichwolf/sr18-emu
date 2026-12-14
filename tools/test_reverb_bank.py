# SPDX-License-Identifier: GPL-3.0-only

from copy import deepcopy
from pathlib import Path
import json
from tempfile import TemporaryDirectory
import unittest

from effect_directory import decode_record
from kit_effects import NETWORK_PROBES, acquisition
from reverb_bank import EARLY, cutoffs, packet, parameters, prepare
from sample_capture import property_message


class BankTest(unittest.TestCase):
    def test_canonical_signed_packets(self):
        names = [dict(id=i, name=str(i)) for i in range(1, 20)]
        self.assertEqual(EARLY.keys(), NETWORK_PROBES.keys())
        for k in EARLY:
            values = list(decode_record(packet(k), names).values())
            self.assertEqual(len(packet(k)), 102)
            self.assertEqual(values, parameters(k))
            self.assertEqual(tuple(values[i - 1] for i in (7, 8, 9, 13, 14)), NETWORK_PROBES[k])
            self.assertEqual([values[i - 1] for i in (3, 5, 15)], [0, 0, 0])
        self.assertEqual(parameters(11)[11], -90)
        self.assertEqual(parameters(0)[11], -3)

    def test_preserve_existing_programs_and_eq(self):
        kits = [dict(header=dict(midi_program_number=p, eq_compressor_preset=2)) for p in range(100)]
        source = dict(programs=dict(drum_percussion=kits), effect_presets=dict(eq=[{"name": "eq"}]))
        original = deepcopy(source)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            plan = prepare(source, root)
            self.assertEqual(source, original)
            self.assertEqual(plan["effect_presets"]["eq"], source["effect_presets"]["eq"])
            self.assertEqual(len(plan["effect_presets"]["reverb"]), len(EARLY))
            for p, kit in enumerate(plan["programs"]["drum_percussion"]):
                self.assertEqual(kit["header"]["eq_compressor_preset"], 2)
                if p not in EARLY:
                    self.assertEqual(kit, kits[p])
                    continue
                index = kit["header"]["reverb_preset"]
                record = plan["effect_presets"]["reverb"][index - 1]
                self.assertEqual(Path(record["record"]).read_bytes(), packet(p))
            with self.assertRaisesRegex(ValueError, "baseline"):
                prepare(plan, root)
            kits[3]["header"]["midi_program_number"] = 7
            with self.assertRaisesRegex(ValueError, "order"):
                prepare(source, root)

    def test_long_probe_preserves_network_settings(self):
        programs = sorted(EARLY)
        events, plan = acquisition(programs, "open-network-long")
        packet_bytes = property_message({3: 0, 5: 0, 15: 0, 20: 0, 26: 0})
        self.assertEqual(sum(e[2:] == tuple(packet_bytes) for e in events), len(programs))
        self.assertTrue(all(row["window_frames"] == 6 * 44100 for row in plan["takes"]))

    def test_bank_check_rejects_bad_selector_or_modified_packet(self):
        from unittest.mock import patch
        from reverb_firmware import check_bank

        programs = [dict(reverb_preset=0) for _ in range(100)]
        presets = []
        for p in sorted(EARLY):
            presets.append(dict(sysex_hex=packet(p).hex()))
            programs[p]["reverb_preset"] = len(presets)
        inventory = dict(program_tables=dict(drum_percussion=dict(programs=programs)),
                         effect_tables=dict(reverb=dict(presets=presets)))
        with patch("reverb_firmware.inspect", return_value=inventory):
            check_bank(b"")
            programs[0]["reverb_preset"] = 0
            with self.assertRaisesRegex(ValueError, "record"):
                check_bank(b"")
            programs[0]["reverb_preset"] = 1
            presets[0]["sysex_hex"] = packet(1).hex()
            with self.assertRaisesRegex(ValueError, "record"):
                check_bank(b"")

    def test_measured_filter_packet(self):
        rows = [dict(program=k, resolved=True,
                     best=dict(highpass_hz=149.9, lowpass_hz=0, error=.0002))
                for k in EARLY]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "filters.json"
            path.write_text(json.dumps(rows))
            filters = cutoffs(path)
            names = [dict(id=i, name=str(i)) for i in range(1, 20)]
            for k in EARLY:
                values = list(decode_record(packet(k, filters), names).values())
                self.assertEqual(values, parameters(k, filters))
                self.assertEqual(values[2:6], [1, 150, 0, 20000])
            for invalid in [rows[:-1], rows + rows[:1],
                            [dict(rows[0], resolved=False)] + rows[1:],
                            [dict(rows[0], best=dict(rows[0]["best"], error=.001))] + rows[1:]]:
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    cutoffs(path)
