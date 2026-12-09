"""Prediction archives, numerical baselines, scalar diagnostics, and plots."""
from __future__ import annotations

import json
from pathlib import Path
import time

import numpy as np
import torch
from torch.utils.data import DataLoader

from .data import SPLITS, PROBLEMS, TrajectoryDataset
from .experiment import PDEBENCH_SOURCE, write_json
from .metrics import metrics, summarize_rows, write_rows
from .references import burgers_reference, core_baseline, deep_baseline, reference


def _sync(device):
    if device.type == "cuda":
        torch.cuda.synchronize(device)


@torch.no_grad()
def validation_loss(model, dataset, config, device):
    model.eval()
    loader = DataLoader(dataset, batch_size=config["evaluation"]["batch_size"], shuffle=False)
    n = config["data"]["grid"]
    x = torch.arange(n, device=device).float()/n
    total, count = 0., 0
    for batch in loader:
        positive = batch["time"] > 0
        if not bool(positive.any()):
            continue
        target = batch["target"][positive].to(device)
        prediction = model(batch["initial"][positive].to(device), x,
                           velocity=batch["velocity"][positive].to(device),
                           beta=batch["beta"][positive].to(device), time=batch["time"][positive].to(device),
                           chunk_size=config["evaluation"]["decode_chunk_size"])[..., 0]
        loss = (prediction-target).square().mean(1)/target.square().mean(1).clamp_min(1e-8)
        total += float(loss.sum())
        count += len(loss)
    return total/max(count, 1)


def _plots(destination: Path, split: str, prediction, arrays, max_examples: int,
           *, field_label: str = "Cell average"):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x = np.arange(prediction.shape[-1])/prediction.shape[-1]
    for problem_index, problem in enumerate(PROBLEMS):
        indices = np.flatnonzero(arrays["problem"] == problem_index)[:max_examples]
        for example, trajectory in enumerate(indices):
            fig, axes = plt.subplots(1, 2, figsize=(11, 3.8))
            target = arrays["targets"][trajectory]
            axes[0].plot(x, arrays["initial"][trajectory], color="0.65", label="Initial")
            axes[0].plot(x, target[-1], label="Reference", linewidth=2)
            axes[0].plot(x, prediction[trajectory, -1], "--", label="Prediction")
            axes[0].set(xlabel="x", ylabel=field_label, title=f"{problem}: final time")
            axes[0].legend()
            error = np.sqrt(np.mean((prediction[trajectory]-target)**2, axis=-1))
            axes[1].plot(arrays["times"], error)
            axes[1].set(xlabel="Time", ylabel="L2 error",
                        title="Rollout error" if split == "rollout" else "Direct prediction error")
            fig.tight_layout()
            path = destination/"figures"/f"{split}_{problem}_{example}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            fig.savefig(path, dpi=160)
            plt.close(fig)


@torch.no_grad()
def evaluate_model(model, config: dict, data_root: Path, destination: Path,
                   device: torch.device, *, plot: bool = True) -> dict:
    model.eval()
    destination.mkdir(parents=True, exist_ok=True)
    n = config["data"]["grid"]
    x = torch.arange(n, device=device).float()/n
    rows, seconds, snapshots = [], 0., 0
    is_pdebench = config["data"].get("source") == PDEBENCH_SOURCE
    test_splits = ("test",) if is_pdebench else SPLITS[2:]
    for split in test_splits:
        dataset = TrajectoryDataset(data_root, split)
        arrays = {key: value.numpy() for key, value in dataset.arrays.items()}
        predictions = np.empty_like(arrays["targets"])
        loader = DataLoader(dataset, batch_size=config["evaluation"]["batch_size"], shuffle=False)
        for batch in loader:
            initial, a, beta, t = (batch[key].to(device) for key in ("initial", "velocity", "beta", "time"))
            _sync(device)
            start = time.perf_counter()
            prediction = model(initial, x, velocity=a, beta=beta, time=t,
                               chunk_size=config["evaluation"]["decode_chunk_size"])[..., 0]
            _sync(device)
            seconds += time.perf_counter()-start
            prediction = prediction.cpu().numpy()
            snapshots += len(prediction)
            for j, p in enumerate(prediction):
                trajectory, ti = int(batch["trajectory"][j]), int(batch["time_index"][j])
                predictions[trajectory, ti] = p
                problem = PROBLEMS[int(batch["problem"][j])]
                values = metrics(p, batch["target"][j].numpy(), batch["initial"][j].numpy(), core=problem == "core")
                if problem == "deep":
                    values.pop("quadratic_entropy_excess")  # Compressible flow need not decrease this entropy.
                rows.append({"split": split, "problem": problem, "trajectory": trajectory,
                             "time_index": ti, "time": float(batch["time"][j]), **values})
        np.savez_compressed(destination/f"{split}_predictions.npz", prediction=predictions, **arrays)
        if plot:
            _plots(destination, split, predictions, arrays, config["evaluation"]["save_examples"],
                   field_label="Field value" if is_pdebench else "Cell average")
    write_rows(destination/"metrics.csv", rows)
    groups = summarize_rows(rows, config["data"]["time_count"]-1)
    if config["evaluation"].get("rollout_steps", 0):
        groups.update(evaluate_rollout(model, config, data_root, destination, device, plot=plot))
    report = {"groups": groups,
              "forward_seconds": seconds, "predicted_snapshots": snapshots,
              "timing_note": "Synchronized forward calls, includes first-call overhead; excludes transfer and data generation.",
              "prediction_mode": "direct u0,a,beta,t -> u(t); not autoregressive rollout"}
    write_json(destination/"metrics.json", report)
    return report


@torch.no_grad()
def evaluate_rollout(model, config, data_root, destination, device, *, plot=True):
    """Repeated fixed-interval predictions; references start from the true u0."""
    settings = config["evaluation"]
    dataset = TrajectoryDataset(data_root, "test")
    source = {key: value.numpy() for key, value in dataset.arrays.items()}
    specs = json.loads((data_root/"test_specs.json").read_text())
    indices = [int(i) for p in range(len(PROBLEMS))
               for i in np.flatnonzero(source["problem"] == p)[:settings["rollout_cases_per_problem"]]]
    n = config["data"]["grid"]
    times = np.arange(settings["rollout_steps"]+1)*settings["rollout_dt"]
    target = np.stack([reference(specs[i], n, times, config["data"]) for i in indices]).astype(np.float32)
    initial = source["initial"][indices]
    current = torch.from_numpy(initial).to(device)
    a = torch.from_numpy(source["velocity"][indices]).to(device)
    beta = torch.from_numpy(source["beta"][indices]).to(device)
    x = torch.arange(n, device=device).float()/n
    prediction = [initial.copy()]
    for step in range(settings["rollout_steps"]):
        current = model(current, x, velocity=a, beta=beta, time=settings["rollout_dt"],
                        chunk_size=settings["decode_chunk_size"])[..., 0]
        if not bool(torch.isfinite(current).all()):
            raise FloatingPointError(f"Nonfinite model rollout at step {step+1}")
        prediction.append(current.cpu().numpy())
    prediction = np.stack(prediction, axis=1)
    arrays = {"initial": initial, "targets": target, "times": times,
              "problem": source["problem"][indices]}
    np.savez_compressed(destination/"rollout_predictions.npz", prediction=prediction,
                        source_trajectory=np.asarray(indices), **arrays)
    rows = []
    for i, source_index in enumerate(indices):
        problem = PROBLEMS[int(arrays["problem"][i])]
        for ti, p in enumerate(prediction[i]):
            values = metrics(p, target[i, ti], initial[i], core=problem == "core")
            if problem == "deep":
                values.pop("quadratic_entropy_excess")
            rows.append({"split": "rollout", "problem": problem, "trajectory": source_index,
                         "time_index": ti, "time": float(times[ti]), **values})
    write_rows(destination/"rollout_metrics.csv", rows)
    if plot:
        _plots(destination, "rollout", prediction, arrays, settings["save_examples"])
    return summarize_rows(rows, settings["rollout_steps"])


def evaluate_baselines(config: dict, data_root: Path, destination: Path) -> dict:
    """Deterministic numerical baselines, evaluated on the identical test split."""
    destination.mkdir(parents=True, exist_ok=True)
    report_path = destination/"metrics.json"
    data_fingerprint = json.loads((data_root/"manifest.json").read_text())["data_fingerprint"]
    if report_path.exists():
        saved = json.loads(report_path.read_text(encoding="utf-8"))
        if saved.get("data_fingerprint") != data_fingerprint:
            raise ValueError("Baseline data fingerprint mismatch")
        return saved
    if config["data"].get("source") == PDEBENCH_SOURCE:
        arrays = {key: value.numpy() for key, value in TrajectoryDataset(data_root, "test").arrays.items()}
        initial, speed, times = arrays["initial"], arrays["velocity"], arrays["times"]
        if not np.all(speed == speed[:, :1]) or np.any(arrays["beta"] != 0):
            raise ValueError("Fourier shift requires constant-speed linear advection")
        n = initial.shape[-1]
        modes = np.fft.rfftfreq(n, d=1/n)
        rows = []
        for index, field in enumerate(initial):
            phase = np.exp(-2j * np.pi * float(speed[index, 0]) * times[:, None] * modes)
            prediction = np.fft.irfft(np.fft.rfft(field) * phase, n=n, axis=-1)
            for ti, p in enumerate(prediction):
                values = metrics(p, arrays["targets"][index, ti], field, core=True)
                rows.append({"split": "test", "problem": "core", "trajectory": index,
                             "time_index": ti, "time": float(times[ti]), **values})
        write_rows(destination/"fourier_shift.csv", rows)
        result = {"data_fingerprint": data_fingerprint,
                  "methods": {"fourier_shift": summarize_rows(rows, len(times)-1)},
                  "definition": "Periodic Fourier interpolant of the sampled initial field, translated by a*t."}
        write_json(report_path, result)
        return result
    all_rows = {}
    for split in ("test", "test_highfreq", "test_square"):
        dataset = TrajectoryDataset(data_root, split)
        arrays = {key: value.numpy() for key, value in dataset.arrays.items()}
        specs = json.loads((data_root/f"{split}_specs.json").read_text())
        for index, spec in enumerate(specs):
            problem = spec["problem"]
            methods = ("upwind", "lax_wendroff") if problem == "core" else ("upwind",) if problem == "deep" else ("godunov",)
            for method in methods:
                if problem == "core":
                    prediction = core_baseline(spec, config["data"]["grid"], arrays["times"], method)
                elif problem == "deep":
                    prediction = deep_baseline(spec, config["data"]["grid"], arrays["times"])
                else:
                    prediction = burgers_reference(spec, config["data"]["grid"], arrays["times"], factor=1, second_order=False)
                rows = all_rows.setdefault(method, [])
                for ti, p in enumerate(prediction):
                    values = metrics(p, arrays["targets"][index, ti], arrays["initial"][index], core=problem == "core")
                    if problem == "deep":
                        values.pop("quadratic_entropy_excess")
                    rows.append({"split": split, "problem": problem, "trajectory": index,
                                 "time_index": ti, "time": float(arrays["times"][ti]), **values})
    result = {"data_fingerprint": data_fingerprint, "methods": {},
              "core_stability": core_stability_diagnostics()}
    for method, rows in all_rows.items():
        write_rows(destination/f"{method}.csv", rows)
        result["methods"][method] = summarize_rows(rows, config["data"]["time_count"]-1)
    write_json(report_path, result)
    return result


def core_stability_diagnostics(grid=128, steps=100):
    """High-mode amplification and the C=1 shift identity, not neural CFL claims."""
    initial = (-1.)**np.arange(grid)
    result = []
    for method in ("upwind", "lax_wendroff"):
        for c in (0.5, 1., 1.05):
            u = initial.copy()
            for _ in range(steps):
                before, after = np.roll(u, 1), np.roll(u, -1)
                u = (u-c*(u-before) if method == "upwind"
                     else u-0.5*c*(after-before)+0.5*c*c*(after-2*u+before))
            measured = float(np.linalg.norm(u)/np.linalg.norm(initial))
            multiplier = 1-2*c if method == "upwind" else 1-2*c*c
            expected = abs(multiplier)**steps
            if not np.isclose(measured, expected, rtol=1e-10, atol=1e-12):
                raise RuntimeError("High-mode stability diagnostic disagrees with amplification factor")
            result.append({"method": method, "C": c, "steps": steps,
                           "measured_norm_ratio": measured, "expected_norm_ratio": expected})
    return {"high_mode": result, "note": "Uniform full steps, periodic closure; CFL result applies to these classical schemes only."}
