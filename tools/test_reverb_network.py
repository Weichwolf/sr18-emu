# SPDX-License-Identifier: GPL-3.0-only

import unittest

import numpy as np

from kit_effects import acquisition
from render_sport import RATE_RATIO
from reverb_network import (ALLPASS, COMBS, comb_response, delay_bins, fit_loop, rank_networks,
                            stereo_fit)
from sample_capture import property_message


class NetworkTest(unittest.TestCase):
    def test_gate_probes_only_add_master_gate_disable(self):
        for db in (12, 90):
            before, first = acquisition([0, 12], f"early-minus{db}")
            after, second = acquisition([0, 12], f"ungated-minus{db}")
            old = tuple(property_message({12: -db, 20: 0, 26: 0}))
            new = property_message({12: -db, 15: 0, 20: 0, 26: 0})
            self.assertEqual(first["pad_properties"], second["pad_properties"])
            self.assertEqual(after, [(e[0], len(new), *new) if e[2:] == old else e for e in before])

    def test_independent_mid_and_side_levels(self):
        signal = np.array([[1., -1.], [2., 2.]])
        score, gain, spread, predicted = stereo_fit(signal, signal * [[.3], [.5]])
        self.assertAlmostEqual(score, 1.)
        self.assertAlmostEqual(gain, .5)
        self.assertAlmostEqual(spread, .3)
        np.testing.assert_allclose(predicted, [[.3, -.3], [1., 1.]])

    def test_feedback_and_damping_derivatives(self):
        delays = delay_bins(2048, COMBS[:3])
        unit = np.exp(-2j * np.pi * np.fft.rfftfreq(2048)[:, None] * float(RATE_RATIO))
        values = [.6, .35]
        result = comb_response(delays, unit, *values)
        for i in range(2):
            step = np.eye(2)[i] * 1e-6
            low = comb_response(delays, unit, *(values - step))[0]
            high = comb_response(delays, unit, *(values + step))[0]
            np.testing.assert_allclose(result[i + 1], (high - low) / 2e-6, atol=1e-7)

    def test_rank_from_discrete_delay_paths(self):
        early = np.zeros((3000, 2))
        early[128] = 1.
        for combs, stages in ((1, 0), (3, 1), (4, 2), (6, 3), (8, 4)):
            late = np.zeros_like(early)
            for ch in range(2):
                x = np.zeros(2600)
                for length in COMBS[:combs]:
                    x[length + 23 * ch] = 1.
                for length in ALLPASS[:stages]:
                    shift = length + 23 * ch
                    delayed = np.zeros_like(x)
                    for i in range(shift, len(x)):
                        delayed[i] = x[i - shift] + .5 * delayed[i - shift]
                    x = delayed - .5 * x
                late[128 + np.rint(np.arange(len(x)) * float(RATE_RATIO)).astype(int), ch] = x
            self.assertEqual(rank_networks(early, late)[0][1:], (combs, stages))

    def test_fit_with_known_geometric_comb_echoes(self):
        early = np.zeros((16000, 2))
        early[128] = 1.
        late = np.zeros_like(early)
        # Each lap traverses the same delay and one additional low-pass.
        size = 32768
        phase = -2j * np.pi * np.fft.rfftfreq(size) * float(RATE_RATIO)
        feedback = .4 + .005999 * 38
        damping = .005 + .00993 * 60
        for ch in range(2):
            ph = np.exp(phase * (1116 + 23 * ch))
            loop = feedback * (1 - damping) * ph / (1 - damping * np.exp(phase))
            spectrum = ph * sum(loop ** k for k in range(16))
            late[128:, ch] = np.fft.irfft(spectrum)[:len(late) - 128] * 10 ** .6
        late = .875 * late + .125 * late[:, ::-1]
        fit = fit_loop(early, late, 1, 0)
        self.assertGreater(fit["correlation"], .9999)
        for name, value in (("width", 75), ("damping", 60), ("feedback", 38)):
            self.assertAlmostEqual(fit[name], value, delta=.05)

    def test_control_pair_fixes_all_network_parameters(self):
        for db in (12, 90):
            events, meta = acquisition([10, 20], f"network-minus{db}")
            edits = {7: 45, 8: 60, 9: 70, 12: -db, 13: 5, 14: 2, 15: 0, 20: 0, 26: 0}
            self.assertEqual(meta["effect_properties"], edits)
            self.assertEqual(sum(e[2:] == tuple(property_message(edits)) for e in events), 2)

    def test_finite_train_excludes_wraparound_at_high_feedback(self):
        delays = delay_bins(4096, [1116])
        unit = np.ones((len(delays[0]), 1), dtype=complex)
        signal = comb_response(delays, unit, .99, .5)[0]
        np.testing.assert_allclose(signal[0], sum(.99 ** k for k in range(12)))

    def test_relative_clock_peak_requires_concave_interior_solution(self):
        from reverb_network import peak_ppm

        for offset in (-16., 0., 10.):
            scores = [1 - .00001 * (x - offset) ** 2 for x in (-30., 0., 30.)]
            self.assertAlmostEqual(peak_ppm(scores), offset)
        self.assertIsNone(peak_ppm([1., 1., 1.]))
        self.assertIsNone(peak_ppm([1., .99, .975]))
        self.assertIsNone(peak_ppm([1., .99, 1.]))

    def test_ambiguous_first_return_keeps_alternatives_separate(self):
        from unittest.mock import patch
        from reverb_network import analyze

        ranking = [(.99, 7, 4), (.989, 8, 4)]
        with (patch("reverb_network.isolate", return_value=(None, None)),
              patch("reverb_network.rank_networks", return_value=ranking),
              patch("reverb_network.fit_loop", return_value=dict(correlation=.999, gain=1.))):
            result = analyze(None, None, None, 19)
            self.assertIsNone(result["candidate"])
            self.assertEqual(result["best"]["combs"], 7)
            self.assertEqual(result["alternatives"][0]["combs"], 8)
