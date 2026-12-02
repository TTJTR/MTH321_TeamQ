"""Configuration-driven entry point. Use --help for commands."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from .data import TrajectoryDataset, load_manifest, prepare_data
from .evaluate import evaluate_baselines, evaluate_model
from .experiment import fingerprint, load_config, write_json
from .metrics import aggregate_seed_groups
from .model import ModelConfig, PeriodicMENO
from .train import seed_everything, train_seed


def aggregate(config, data_root, run_root):
    manifest = load_manifest(config, data_root, verify_hashes=False)
    reports = []
    for seed in config["training"]["seeds"]:
        path = run_root/f"seed_{seed}"/"evaluation"/"metrics.json"
        report = json.loads(path.read_text())
        if report["config_fingerprint"] != fingerprint(config) or report["data_fingerprint"] != manifest["data_fingerprint"] or report["seed"] != seed:
            raise ValueError("Cannot aggregate incompatible seed reports")
        reports.append(report)
    result = {"seeds": config["training"]["seeds"], "groups": aggregate_seed_groups(reports),
              "definition": "For each seed, mean over test trajectories; then mean and sample std (ddof=1) across seeds.",
              "config_fingerprint": fingerprint(config), "data_fingerprint": manifest["data_fingerprint"]}
    write_json(run_root/"summary.json", result)
    import csv
    with (run_root/"summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["group", "metric", "mean", "std", "seed_count"])
        for group, values in result["groups"].items():
            for metric, value in values.items():
                writer.writerow([group, metric, value["mean"], value["std"], value["seeds"]])
    print(f"Summary written to {run_root/'summary.json'}", flush=True)


def structural_check(config, data_root, output, device):
    """Forward/backward on prepared data, deliberately no optimizer update."""
    seed_everything(17)
    model = PeriodicMENO(ModelConfig(**config["model"])).to(device)
    dataset = TrajectoryDataset(data_root, "train")
    initial = dataset.arrays["initial"]
    problem = dataset.arrays["problem"]
    indices = torch.tensor([int(torch.nonzero(problem == p)[0]) for p in torch.unique(problem)])
    x = torch.arange(config["data"]["grid"], device=device).float()/config["data"]["grid"]
    prediction = model(initial[indices].to(device), x,
                       velocity=dataset.arrays["velocity"][indices].to(device),
                       beta=dataset.arrays["beta"][indices].to(device),
                       time=float(dataset.arrays["times"][-1]))
    target = dataset.arrays["targets"][indices, -1].to(device)
    loss = (prediction[..., 0]-target).square().mean()
    loss.backward()
    assert torch.isfinite(loss)
    assert all(p.grad is None or bool(torch.isfinite(p.grad).all()) for p in model.parameters())
    result = {"status": "PASS", "optimizer_steps": 0, "trained": False,
              "parameters": model.parameter_count(), "input_trajectories": len(indices),
              "device": str(device), "note": "Forward/backward wiring check without a training update."}
    write_json(output/"pipeline_check.json", result)
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "check", "baselines", "train", "evaluate", "aggregate", "run"))
    parser.add_argument("--config", type=Path, default=Path("configs/experiment.json"))
    parser.add_argument("--data", type=Path, default=Path("data/joint"))
    parser.add_argument("--out", type=Path, default=Path("runs/joint"))
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cuda")
    parser.add_argument("--seed", type=int, help="Run one configured seed; omitted runs all seeds sequentially")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    config = load_config(args.config)
    if args.command in ("run", "train", "evaluate", "check") and args.device == "cuda" and not torch.cuda.is_available():
        parser.error("CUDA unavailable; use a CUDA-enabled environment on the rental server")
    if args.command in ("prepare", "run"):
        prepare_data(config, args.data)
        if args.command == "prepare":
            return
    load_manifest(config, args.data)
    if args.command == "aggregate":
        aggregate(config, args.data, args.out)
        return
    if args.command in ("baselines", "run"):
        evaluate_baselines(config, args.data, args.out/"baselines")
        if args.command == "baselines":
            return
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("CUDA unavailable; use a CUDA-enabled environment on the rental server")
    device = torch.device(args.device)
    if device.type == "cpu":
        torch.set_num_threads(min(4, torch.get_num_threads()))
    if args.command == "check":
        structural_check(config, args.data, args.out, device)
        return
    seeds = [args.seed] if args.seed is not None else config["training"]["seeds"]
    if any(seed not in config["training"]["seeds"] for seed in seeds):
        parser.error("--seed must be present in training.seeds")
    for seed in seeds:
        if args.command in ("train", "run"):
            train_seed(config, args.data, args.out, seed, device, plot=not args.no_plots)
        elif args.command == "evaluate":
            path = args.out/f"seed_{seed}"/"best.pt"
            saved = torch.load(path, map_location="cpu", weights_only=False)
            manifest = load_manifest(config, args.data, verify_hashes=False)
            if saved["config_fingerprint"] != fingerprint(config) or saved["data_fingerprint"] != manifest["data_fingerprint"] or saved["seed"] != seed:
                raise ValueError("Checkpoint configuration/data/seed mismatch")
            model = PeriodicMENO(ModelConfig(**config["model"])).to(device)
            model.load_state_dict(saved["model"], strict=True)
            report = evaluate_model(model, config, args.data, args.out/f"seed_{seed}"/"evaluation", device, plot=not args.no_plots)
            report.update(seed=seed, config_fingerprint=fingerprint(config),
                          data_fingerprint=manifest["data_fingerprint"], selected_epoch=saved["epoch"])
            write_json(args.out/f"seed_{seed}"/"evaluation"/"metrics.json", report)
    if args.seed is None and args.command in ("train", "evaluate", "run"):
        aggregate(config, args.data, args.out)


if __name__ == "__main__":
    main()
