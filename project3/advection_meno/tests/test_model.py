"""Numerical invariants of the adaptation; no training experiment is run."""

import math
import unittest

import torch

from periodic_meno import ModelConfig, PeriodicMENO
from periodic_meno.model import fourier_basis, periodic_interpolate


class PeriodicMENOTests(unittest.TestCase):
    def setUp(self):
        torch.manual_seed(17)
        torch.set_num_threads(2)
        self.model = PeriodicMENO(ModelConfig(modes=3, global_width=16, local_width=24,
                                            layers=2, heads=4, feedforward=32,
                                            local_frequencies=3)).eval()
        self.x = torch.arange(32).float() / 32
        self.initial = (0.5 + torch.sin(2 * torch.pi * self.x))[None].repeat(2, 1)

    def enable_nontrivial_readouts(self):
        # Default zero readouts give a persistence initialization. Randomizing
        # here ensures periodicity/chunk tests actually exercise the decoder.
        with torch.no_grad():
            for head in (self.model.global_output, self.model.local_output):
                head.weight.normal_(0, 0.02)
            self.model.gradient_mixer.weight.normal_(0, 0.005)

    def test_fourier_quadrature_and_derivative(self):
        basis = fourier_basis(self.x, 3)
        torch.testing.assert_close(basis.T @ basis / len(self.x), torch.eye(7), atol=1e-6, rtol=1e-6)
        x = torch.tensor([0.13, 0.47], requires_grad=True)
        b = fourier_basis(x, 3)
        analytic = fourier_basis(x, 3, derivative=True)
        for index in range(7):
            gradient = torch.autograd.grad(b[:, index].sum(), x, retain_graph=True)[0]
            torch.testing.assert_close(gradient, analytic[:, index], atol=2e-6, rtol=1e-5)

    def test_periodic_interpolation_across_seam(self):
        values = torch.tensor([[[0.], [1.], [2.], [3.]]])
        result = periodic_interpolate(values, torch.tensor([[0., 1., -0.125, 0.875]]))
        torch.testing.assert_close(result[..., 0], torch.tensor([[0., 0., 1.5, 1.5]]))

    def test_initial_condition_even_with_nonzero_network(self):
        self.enable_nontrivial_readouts()
        result = self.model(self.initial, self.x, beta=torch.tensor([0., 1.]), time=0.)
        torch.testing.assert_close(result[..., 0], self.initial, atol=1e-6, rtol=1e-6)

    def test_periodic_predictions_and_chunked_decoder(self):
        self.enable_nontrivial_readouts()
        query = torch.tensor([0., 0.125, 0.25, 0.875, 1.])
        options = dict(velocity=1.2, beta=torch.tensor([0., 1.]), time=torch.tensor([0.1, 0.5]))
        result = self.model(self.initial, query, **options)
        shifted = self.model(self.initial, query + 1, **options)
        torch.testing.assert_close(result, shifted, atol=1e-6, rtol=1e-5)
        torch.testing.assert_close(result[:, 0], result[:, -1], atol=1e-6, rtol=1e-6)
        chunked = self.model(self.initial, query, chunk_size=2, **options)
        torch.testing.assert_close(result, chunked, atol=2e-6, rtol=1e-5)

    def test_both_branches_receive_gradients(self):
        self.enable_nontrivial_readouts()
        result = self.model(self.initial, self.x, velocity=1.1, beta=0.4, time=0.3)
        loss = (result - 0.2).square().mean()
        loss.backward()
        for name, parameter in (("global", self.model.global_input.weight),
                                ("local", self.model.local_input.weight),
                                ("gradient", self.model.gradient_mixer.weight)):
            self.assertIsNotNone(parameter.grad, name)
            self.assertTrue(torch.isfinite(parameter.grad).all(), name)
            self.assertGreater(parameter.grad.abs().sum().item(), 0, name)

    def test_initial_and_coefficients_condition_predictions(self):
        self.enable_nontrivial_readouts()
        base = self.model(self.initial, self.x, time=0.2)
        velocity = 1 + 0.3 * torch.sin(2 * torch.pi * self.x)[None].repeat(2, 1)
        for options in (dict(velocity=velocity), dict(beta=0.7)):
            changed = self.model(self.initial, self.x, time=0.2, **options)
            self.assertGreater((changed - base).abs().max().item(), 1e-7)

    def test_chunked_gradient_matches_full(self):
        self.enable_nontrivial_readouts()
        full = self.model(self.initial, self.x, time=0.2)
        full.square().mean().backward()
        expected = self.model.global_input.weight.grad.clone()
        self.model.zero_grad(set_to_none=True)
        chunked = self.model(self.initial, self.x, time=0.2, chunk_size=7)
        chunked.square().mean().backward()
        torch.testing.assert_close(self.model.global_input.weight.grad, expected, atol=2e-6, rtol=1e-4)

    def test_bad_inputs_are_rejected(self):
        cases = [dict(time=-1.), dict(time=math.nan), dict(beta=torch.zeros(3)),
                 dict(chunk_size=0), dict(velocity=torch.zeros(2, 31))]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.model(self.initial, self.x, **kwargs)
        with self.assertRaises(ValueError):
            self.model(self.initial[:, :4], self.x)
        with self.assertRaises(ValueError):
            self.model(self.initial, torch.empty(0))
        bad = self.initial.clone()
        bad[0, 0] = math.nan
        with self.assertRaises(ValueError):
            self.model(bad, self.x)

    def test_config_validation(self):
        for kwargs in (dict(modes=0), dict(heads=3), dict(dropout=1.), dict(layers=True)):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ModelConfig(**kwargs)


if __name__ == "__main__":
    unittest.main()
