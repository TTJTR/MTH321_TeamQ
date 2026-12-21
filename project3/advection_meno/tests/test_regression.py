"""Checks for the validation record's edge cases and stencil interface."""
from functools import partial
import unittest

import numpy as np

from periodic_meno.metrics import metrics
from periodic_meno.references import (
    burgers_reference, core_baseline, core_step, deep_baseline, periodic_shift,
)

SPEC = dict(family="square", start=0.8, width=0.3, height=1.0,
            speed=1.0, phase=0.0, alpha=0.2, beta=0.5)
SOLVERS = (partial(core_baseline, method="upwind"), deep_baseline, burgers_reference)


class TestRegression(unittest.TestCase):
    def test_bad_output_times(self):
        for solve in SOLVERS:
            for times in ([], [-0.01], [0.1, 0.05], [np.nan], [np.inf], [[0.1]]):
                with self.subTest(solver=solve, times=times), self.assertRaises(ValueError):
                    solve(SPEC, 8, times)

    def test_duplicate_times_and_generator(self):
        for solve in SOLVERS:
            values = solve(SPEC, 8, iter([0.0, 0.1, 0.1]))
            np.testing.assert_array_equal(values[1], values[2])

    def test_bad_cfl(self):
        for solve in SOLVERS:
            for cfl in (0, -0.1, np.inf, np.nan):
                with self.subTest(solver=solve, cfl=cfl), self.assertRaises(ValueError):
                    solve(SPEC, 8, [0.1], cfl=cfl)

    def test_metric_inputs(self):
        for index in range(3):
            for bad in ([1, np.nan], [np.inf, 0], [1], [[1, 2]]):
                arrays = [[1, 2]] * 3
                arrays[index] = bad
                with self.subTest(index=index, bad=bad), self.assertRaises(ValueError):
                    metrics(*arrays)
        with self.assertRaises(ValueError):
            metrics([], [], [])

    def test_periodic_seam(self):
        u = np.array([2., 3., 5., 7.])
        for sign, expected in ((1, [7, 2, 3, 5]), (-1, [3, 5, 7, 2])):
            np.testing.assert_array_equal(periodic_shift(u, sign), expected)
            for method in ("upwind", "lax_wendroff"):
                np.testing.assert_array_equal(core_step(u, sign, method), expected)

    def test_boundary_callback(self):
        def via_indices(values, offset):
            calls.append(offset)
            return values[(np.arange(len(values)) - offset) % len(values)]

        for solve in SOLVERS:
            calls = []
            got = solve(SPEC, 8, [0.1], shift=via_indices)
            self.assertTrue(calls)
            np.testing.assert_array_equal(got, solve(SPEC, 8, [0.1]))
