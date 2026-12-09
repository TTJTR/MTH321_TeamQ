"""Reference physics, split integrity, and seed/resume bookkeeping checks."""
import copy
import json
from pathlib import Path
import random
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import torch

from periodic_meno.data import TrajectoryDataset, load_manifest, make_spec, prepare_data
from periodic_meno.experiment import load_config
from periodic_meno.metrics import aggregate_seed_groups, metrics
from periodic_meno.references import (burgers_reference, cell_averages, characteristic_reference,
                                      core_baseline, godunov_flux)
from periodic_meno.train import capture_rng, restore_rng, seed_everything
from periodic_meno.train import train_seed

ROOT = Path(__file__).resolve().parents[1]


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(ROOT/"configs/pipeline_check.json")
        self.settings = self.config["data"]

    def test_constant_translation_and_mass(self):
        spec = {"problem": "core", "family": "smooth", "speed": -0.7,
                "alpha": 0., "beta": 0., "phase": 0., "mean": 1.,
                "k": [1], "cos": [0.], "sin": [0.5]}
        times, n = np.array([0., 0.1, 0.6]), 64
        values = characteristic_reference(spec, n, times)
        exact = 1+0.5*np.sinc(1/n)*np.sin(2*np.pi*(np.arange(n)[None]/n+0.7*times[:, None]))
        np.testing.assert_allclose(values, exact, atol=1e-12)
        np.testing.assert_allclose(values.mean(1), 1., atol=1e-12)
        for method in ("upwind", "lax_wendroff"):
            approximate = core_baseline(spec, n, times, method)
            np.testing.assert_allclose(approximate.mean(1), 1., atol=1e-12)

    def test_square_translation_is_cell_average(self):
        spec = {"problem": "core", "family": "square", "start": 0., "width": 0.25,
                "height": 1., "speed": 1., "alpha": 0., "phase": 0., "beta": 0.}
        result = characteristic_reference(spec, 16, [0., 1/16])
        self.assertAlmostEqual(result[0].mean(), 0.25)
        self.assertAlmostEqual(result[0, 0], 0.5)  # Centre is on the jump, not a point-value convention.
        np.testing.assert_allclose(result[1], np.roll(result[0], 1), atol=1e-12)

    def test_variable_speed_initial_and_mass(self):
        # Validate initial-condition recovery and cumulative-mass characteristics.
        spec = make_spec("deep", "smooth", 12, self.settings)
        value = characteristic_reference(spec, 64, [0., 0.4, 1.], 8192)
        np.testing.assert_allclose(value.mean(1), cell_averages(spec, 64).mean(), atol=1e-12)
        np.testing.assert_allclose(value[0], cell_averages(spec, 64), atol=1e-10)
        self.assertGreater(np.max(np.abs(value[-1]-value[0])), 1e-3)

    def test_godunov_handles_transonic_rarefaction_and_shock(self):
        # f=u+u^2/2 has sonic value u=-1, f(-1)=-1/2.
        result = godunov_flux(np.array([-2., 0.]), np.array([0., -2.]), 1.)
        np.testing.assert_allclose(result, [-0.5, 0.])

    def test_nonlinear_reference_conservative_bounded_postshock(self):
        spec = {"problem": "open", "family": "smooth", "speed": 1.,
                "alpha": 0., "beta": 1., "phase": 0., "mean": 1.,
                "k": [1], "cos": [0.], "sin": [0.5]}
        result = burgers_reference(spec, 64, [0., 0.2, 0.5], factor=4)
        np.testing.assert_allclose(result.mean(1), 1., atol=1e-12)
        self.assertGreaterEqual(result.min(), 0.5-1e-10)
        self.assertLessEqual(result.max(), 1.5+1e-10)
        entropy = (result**2).mean(1)/2
        self.assertLess(entropy[-1], entropy[0])
        np.testing.assert_allclose(result[0], cell_averages(spec, 64), atol=1e-12)

    def test_seed_aggregation_is_across_seed_means(self):
        report = lambda value: {"groups": {"test/core/final": {"L1": {"mean": value, "samples": 20}}}}
        result = aggregate_seed_groups([report(1.), report(3.)])["test/core/final"]["L1"]
        self.assertAlmostEqual(result["mean"], 2.)
        self.assertAlmostEqual(result["std"], np.sqrt(2))

    def test_rng_state_roundtrip(self):
        seed_everything(17)
        loader_rng = torch.Generator().manual_seed(42)
        state = capture_rng(loader_rng)
        first = (random.random(), np.random.rand(), torch.rand(3), torch.rand(3, generator=loader_rng))
        restore_rng(state, loader_rng)
        second = (random.random(), np.random.rand(), torch.rand(3), torch.rand(3, generator=loader_rng))
        self.assertEqual(first[:2], second[:2])
        torch.testing.assert_close(first[2], second[2])
        torch.testing.assert_close(first[3], second[3])

    def test_dataset_splits_and_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = prepare_data(self.config, root)
            self.assertEqual(manifest["reference_checks"]["status"], "PASS")
            seen = set()
            for split in manifest["splits"]:
                specs = json.loads((root/f"{split}_specs.json").read_text())
                seeds = {spec["sample_seed"] for spec in specs}
                self.assertFalse(seen.intersection(seeds))
                seen.update(seeds)
            training = TrajectoryDataset(root, "train", training=True)
            self.assertGreater(float(training[0]["time"]), 0.)
            validation = TrajectoryDataset(root, "val")
            self.assertEqual(len(validation), 3*self.settings["time_count"])
            for key in ("initial", "velocity", "target", "beta", "time"):
                self.assertIn(key, validation[0])
            load_manifest(self.config, root)
            with (root/"test_specs.json").open("a") as stream:
                stream.write(" ")
            with self.assertRaises(ValueError):
                load_manifest(self.config, root)

    def test_training_and_epoch_resume_on_synthetic_tensors(self):
        # Exercise the production trainer using a tiny linear surrogate and
        # arbitrary tensors. This is not training the PDE model locally.
        config = self.config
        class ToyDataset(torch.utils.data.Dataset):
            def __init__(self, *args, **kwargs):
                gen = torch.Generator().manual_seed(991)
                self.initial = torch.randn(4, 32, generator=gen)
                self.target = torch.randn(4, 32, generator=gen)
            def __len__(self):
                return 4
            def __getitem__(self, i):
                return {"initial": self.initial[i], "velocity": torch.ones(32),
                        "beta": torch.tensor(0.), "time": torch.rand(()) + 0.1,
                        "target": self.target[i]}
        class ToyModel(torch.nn.Module):
            def __init__(self, cfg):
                super().__init__()
                self.config = SimpleNamespace(tokens=2 * cfg["modes"] + 1)
                self.linear = torch.nn.Linear(1, 1)
            def forward(self, initial, x, **kwargs):
                # Ignore x for this trainer-only fixture; queries=full grid.
                return self.linear(initial[..., None])
            def parameter_count(self):
                return sum(p.numel() for p in self.parameters())
        config = copy.deepcopy(config)
        config["training"]["queries"] = 32
        config["training"]["epochs"] = 3
        validation_calls = []
        def interrupted_validation(model, *args):
            validation_calls.append(1)
            if len(validation_calls) == 2:
                raise RuntimeError("simulated interruption")
            return sum(float(p.detach().square().sum()) for p in model.parameters())
        def toy_validation(model, *args):
            return sum(float(p.detach().square().sum()) for p in model.parameters())
        fake_report = lambda *args, **kwargs: {"groups": {"test/core/final": {"L1": {"mean": 1., "samples": 1}}}}
        with tempfile.TemporaryDirectory() as directory, \
             patch("periodic_meno.train.TrajectoryDataset", ToyDataset), \
             patch("periodic_meno.train.build_model", ToyModel), \
             patch("periodic_meno.train.load_manifest", return_value={"data_fingerprint": "toy"}), \
             patch("periodic_meno.train.evaluate_model", side_effect=fake_report):
            root = Path(directory)
            with patch("periodic_meno.train.validation_loss", side_effect=toy_validation):
                train_seed(config, root, root/"full", 17, torch.device("cpu"), plot=False)
            with patch("periodic_meno.train.validation_loss", side_effect=interrupted_validation):
                with self.assertRaisesRegex(RuntimeError, "simulated interruption"):
                    train_seed(config, root, root/"resume", 17, torch.device("cpu"), plot=False)
            with patch("periodic_meno.train.validation_loss", side_effect=toy_validation):
                train_seed(config, root, root/"resume", 17, torch.device("cpu"), plot=False)
            full = torch.load(root/"full/seed_17/last.pt", weights_only=False)
            resumed = torch.load(root/"resume/seed_17/last.pt", weights_only=False)
            for key in full["model"]:
                torch.testing.assert_close(full["model"][key], resumed["model"][key], atol=0, rtol=0)
            self.assertEqual([r["train_relative_mse"] for r in full["history"]],
                             [r["train_relative_mse"] for r in resumed["history"]])


if __name__ == "__main__":
    unittest.main()
