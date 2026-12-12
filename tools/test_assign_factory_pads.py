# SPDX-License-Identifier: GPL-3.0-only
"""Check factory pad evidence, slot preservation and packed coverage."""

from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


@unittest.skipUnless(find_spec("numpy"), "NumPy is required by the pad fitter")
class AssignFactoryPadsTest(unittest.TestCase):
    def test_rebuild_evidence(self):
        from assign_factory_pads import proposals
        from fit_pad_mix import assignment_candidates, pad_consensus

        key = dict(program=3, layer="drum", pad=4)
        levels = dict(firmware_sha256="fw", assignments=[dict(key, gain_compatible_indices=[9])])
        raw = json.dumps(levels).encode()
        controls = dict(level=90, pan=50, tune=-2)
        takes = [dict(key, profile="preset-bypass", note=42, observed_sha256="one",
                      comparisons=[dict(candidates=[controls])])]
        report = dict(firmware_sha256="fw", takes=takes, consensus=pad_consensus(takes),
                      kit_levels_sha256=sha256(raw).hexdigest())
        report["assignment_candidates"] = assignment_candidates(report, levels)
        self.assertEqual(proposals(report, raw), [dict(key, note=42, index=9, controls=controls)])
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            proposals(report, raw + b" ")
        with self.assertRaisesRegex(ValueError, "consensus differs"):
            proposals(dict(report, takes=[]), raw)
        with self.assertRaisesRegex(ValueError, "candidates differ"):
            proposals(dict(report, assignment_candidates=[]), raw)

    def test_provisional_indices_require_opt_in_and_full_evidence(self):
        from assign_factory_pads import proposals
        from fit_pad_mix import pad_consensus

        key = dict(program=0, layer="drum", pad=1)
        controls = dict(level=72, pan=50, tune=0)
        take = dict(key, profile="preset-bypass", note=36, observed_sha256="one",
                    comparisons=[dict(candidates=[controls])])

        def propose(indices, takes, shared=True):
            levels = dict(firmware_sha256="fw", assignments=[dict(key, gain_compatible_indices=indices)])
            raw = json.dumps(levels).encode()
            report = dict(firmware_sha256="fw", takes=takes, consensus=pad_consensus(takes),
                          kit_levels_sha256=sha256(raw).hexdigest(), assignment_candidates=[])
            return proposals(report, raw, include_shared=shared)

        self.assertEqual(propose([1, 0], [take]),
                         [dict(key, note=36, index=0, candidate_indices=[0, 1], controls=controls)])
        with self.assertRaisesRegex(ValueError, "no eligible"):
            propose([1, 0], [take], False)
        with self.assertRaisesRegex(ValueError, "duplicate candidate"):
            propose([1, 1], [take])
        with self.assertRaisesRegex(ValueError, "no eligible"):
            propose([1, 0], [take, dict(take, observed_sha256="two", comparisons=[])])

    def test_packed_percussion_and_drum_assignments(self):
        from assign_factory_pads import extend, verify
        from program_coverage import build_coverage, VELOCITIES
        from test_program_coverage import kit_fixture

        with TemporaryDirectory() as directory:
            root = Path(directory)
            original = kit_fixture(root)
            from test_build_sound_rom import wave_fixture
            for i, sample in enumerate(original["samples"]):
                sample.pop("loop_frame", None)
                sample.update(wave_fixture(root, f"{i}.wav", 22050, 1, 2, bytes(16)), frames=[0, 8])
            drum = dict(program=0, layer="drum", pad=1, note=36, index=1,
                        controls=dict(level=72, pan=50, tune=0))
            percussion = dict(drum, layer="percussion", note=60, controls=dict(drum["controls"], decay=81))
            rows = [drum, percussion]
            result = extend(original, rows)
            edits = result["programs"]["drum_percussion"][0]["pads"]
            self.assertEqual([(e["slot"], e["decay"]) for e in edits], [(1, 99), (13, 81)])
            self.assertNotIn("pads", original["programs"]["drum_percussion"][0])
            before, after = [build_coverage(p, root, [0], VELOCITIES, True) for p in (original, result)]
            verify(before, after, rows)
            with self.assertRaisesRegex(ValueError, "unexpected mapping"):
                verify(before, after, [drum])
            with self.assertRaisesRegex(ValueError, "incomplete"):
                verify(before, before, rows)
            with self.assertRaisesRegex(ValueError, "already edited"):
                extend(result, [drum])
            for update in (dict(program=-1), dict(pad=0), dict(note=60), dict(layer="bass"), dict(index=2),
                           dict(controls=dict(level=72, pan=50)), dict(controls=dict(drum["controls"], pan=True)),
                           dict(controls=dict(drum["controls"], attack=1))):
                with self.assertRaises(ValueError):
                    extend(original, [drum | update])

            original["multisamples"][0] = original["multisamples"][1] | {"name": "OTHER"}
            shared = dict(drum, index=0, candidate_indices=[0, 1])
            updated = extend(original, [shared, percussion])
            before, after = [build_coverage(p, root, [0], VELOCITIES, True) for p in (original, updated)]
            verify(before, after, [shared, percussion])
            with self.assertRaisesRegex(ValueError, "unexpected mapping"):
                verify(before, after, [dict(drum, index=0), percussion])
            with self.assertRaisesRegex(ValueError, "unexpected mapping"):
                verify(before, after, [dict(shared, candidate_indices=[0, 2]), percussion])
            updated["multisamples"][1]["velocity_to_start"] = 6
            with self.assertRaisesRegex(ValueError, "different multisample"):
                build_coverage(updated, root, [0], VELOCITIES, True)
