# SPDX-License-Identifier: GPL-3.0-only

import unittest

from pad_tail_replay import selection, verify_strikes


class TailReplayTest(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(program=k, layer="percussion", pad=9, note=65, velocity=v,
                          sample_indices=indices, sha256=str(k))
                     for k, v, indices in [(3, 48, [0]), (59, 48, [1, 0]), (80, 80, [0]), (9, 48, [1])]]
        self.expected = selection(dict(samples=[dict(name="OH"), dict(name="OI")]),
                                  dict(targets=self.rows), "OH", 48)
        self.report = dict(sources={"tail": ["old"]}, switches=[dict(rows=[dict(sha256="survey")])])

    def test_all_pads_including_layered_aliases(self):
        self.assertEqual(self.expected, [(3, "percussion", 9, 65, 48), (59, "percussion", 9, 65, 48)])
        verify_strikes(self.expected, self.rows[:2], self.report)
        for bad in (self.rows[:1], self.rows, self.rows[1::-1]):
            with self.assertRaisesRegex(ValueError, "factory pad"):
                verify_strikes(self.expected, bad, self.report)

    def test_source_survey_and_repeat_are_excluded(self):
        for digest in ("old", "survey", "3"):
            with self.assertRaisesRegex(ValueError, "reused"):
                verify_strikes(self.expected, [self.rows[0], dict(self.rows[1], sha256=digest)], self.report)
