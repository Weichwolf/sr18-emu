# SPDX-License-Identifier: GPL-3.0-only

import unittest

from pad_split import boundaries, identify


class PadSplitTest(unittest.TestCase):
    def test_exact_transition_and_constant_source(self):
        self.assertEqual(boundaries([(96, 1), (48, 1), (97, 2), (112, 2)]),
                         [dict(velocity=97, previous=1, current=2)])
        self.assertEqual(boundaries([(32, 1), (127, 1)]), [])
        for series in ([], [(90, 1), (92, 2)], [(96, 1), (96, 1)]):
            with self.assertRaises(ValueError):
                boundaries(series)

    def test_require_independent_agreement(self):
        good = dict(attack=.999, second=.998, gain_error_db=-.02)
        other = dict(attack=.31, second=.24, gain_error_db=12.)
        self.assertEqual(identify({380: [other, other], 390: [good, good]}, 80), 390)
        for invalid in (dict(attack=.98), dict(second=.97), dict(gain_error_db=.11),
                        dict(gain_error_db=-.11), dict(second=float("nan"))):
            with self.assertRaises(ValueError):
                identify({380: [other, other], 390: [good, good | invalid]}, 80)
        with self.assertRaises(ValueError):
            identify({380: [good, good], 390: [good, good]}, 80)
        with self.assertRaises(ValueError):
            identify({380: [good]}, 80)
