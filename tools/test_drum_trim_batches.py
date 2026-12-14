# SPDX-License-Identifier: GPL-3.0-only
import json
import unittest

from drum_switch_replay import verify_probes
from drum_trim_batches import batches, schedule, verify_schedule


class TrimBatchTest(unittest.TestCase):
    rows = [dict(name="soft", indices=[1, 2], velocities=[48]),
            dict(name="loud", indices=[1], velocities=[80, 112])]

    def test_aliases_and_distinct_layers(self):
        groups = batches(self.rows, 2)
        self.assertEqual([[p["index"] for p in g] for g in groups], [[1, 2], [1]])
        self.assertEqual(groups[1][0]["velocity"], 80)
        with self.assertRaises(ValueError):
            batches(self.rows, 1)
        with self.assertRaises(ValueError):
            batches(self.rows * 2, 2)

    def test_schedule_preserves_order_and_notes(self):
        group, = batches(self.rows, 3)
        events, plan = schedule(group, 200)
        plan = json.loads(json.dumps(plan))
        self.assertEqual([(t["requested_multisample_index"], t["velocity"]) for t in plan["takes"]],
                         [(1, 48), (2, 48), (1, 80)])
        self.assertEqual([e[-1] for e in events if e[2] == 153], [48, 48, 80])
        wire = "".join(" ".join(map(str, event)) + "\n" for event in events)
        verify_schedule(group, plan, wire)
        with self.assertRaises(ValueError):
            verify_schedule(group, plan, wire + wire)
        with self.assertRaises(ValueError):
            verify_schedule(group[::-1], plan, wire)

    def test_packed_selection(self):
        group, = batches(self.rows, 3)
        layers = [dict(sample_index=i, level=99, key_low=64, key_high=64,
                       velocity_low=low, velocity_high=high)
                  for i, (low, high) in enumerate([(1, 60), (61, 127)])]
        voice = dict(instrument_type=0, layers=layers)
        inventory = dict(samples=self.rows, multisamples=[voice] * 3)
        self.assertEqual(verify_probes(group, inventory), [(1, 48), (2, 48), (1, 80)])
        for bad in (group * 2, [dict(group[0], velocity=80)], [dict(group[0], index=-1)]):
            with self.assertRaises(ValueError):
                verify_probes(bad, inventory)
        layers[1]["velocity_low"] = 48
        with self.assertRaises(ValueError):
            verify_probes(group, inventory)
