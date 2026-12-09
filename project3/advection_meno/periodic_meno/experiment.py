"""Configuration shared by generation, training, evaluation, and aggregation."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .model import ModelConfig
from .operator_baselines import read_model_config

PROBLEMS = ("core", "deep", "open")
PDEBENCH_SOURCE = "pdebench_beta0.4"


def fingerprint(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def load_config(path: str | Path) -> dict:
    path = Path(path).resolve()
    config = json.loads(path.read_text(encoding="utf-8"))
    if set(config) != {"name", "model", "data", "training", "evaluation"}:
        raise ValueError("configuration must have name/model/data/training/evaluation")
    model = read_model_config(config["model"])
    data, train, evaluation = (config[k] for k in ("data", "training", "evaluation"))
    if not data["problems"] or any(p not in PROBLEMS for p in data["problems"]):
        raise ValueError("data.problems must be a nonempty subset of core/deep/open")
    if len(set(data["problems"])) != len(data["problems"]):
        raise ValueError("duplicate problems")
    for key in ("grid", "time_count", "train_per_problem", "val_per_problem", "test_per_problem"):
        if type(data[key]) is not int or data[key] < 1:
            raise ValueError(f"data.{key} must be a positive integer")
    min_grid = model.tokens if isinstance(model, ModelConfig) else model.min_grid
    if data["grid"] < min_grid or data["time_count"] < 2:
        raise ValueError("grid must resolve model modes and time_count must be >=2")
    if not 0 < data["time_max"]:
        raise ValueError("time_max must be positive")
    if data.get("source") == PDEBENCH_SOURCE:
        if data["problems"] != ["core"] or evaluation.get("rollout_steps", 0):
            raise ValueError("This PDEBench experiment supports Core with direct predictions")
    else:
        validate_synthetic_data(data)
    for key in ("epochs", "batch_size", "queries", "validate_every", "checkpoint_every"):
        if type(train[key]) is not int or train[key] < 1:
            raise ValueError(f"training.{key} must be positive")
    if train["queries"] > data["grid"]:
        raise ValueError("training.queries must not exceed data.grid")
    if not train["seeds"] or len(set(train["seeds"])) != len(train["seeds"]):
        raise ValueError("training.seeds must be distinct and nonempty")
    if train["precision"] not in ("fp32", "fp16", "bf16"):
        raise ValueError("precision must be fp32/fp16/bf16")
    if train["learning_rate"] <= 0 or train["weight_decay"] < 0 or train["grad_clip"] <= 0:
        raise ValueError("invalid optimizer settings")
    if not 0 <= train["warmup_epochs"] < train["epochs"]:
        raise ValueError("warmup_epochs must be smaller than epochs")
    for key in ("batch_size", "decode_chunk_size", "save_examples"):
        if type(evaluation[key]) is not int or evaluation[key] < 1:
            raise ValueError(f"evaluation.{key} must be positive")
    if evaluation.get("rollout_steps", 0):
        if type(evaluation["rollout_steps"]) is not int or evaluation["rollout_steps"] < 1:
            raise ValueError("rollout_steps must be positive")
        if not 0 < evaluation["rollout_dt"] <= data["time_max"] or evaluation["rollout_cases_per_problem"] < 1:
            raise ValueError("invalid rollout interval/case count")
    if train.get("mass_weight", 0) < 0:
        raise ValueError("mass_weight cannot be negative")
    if train.get("mass_weight", 0) and train["queries"] != data["grid"]:
        raise ValueError("mass_weight requires training.queries=data.grid")
    return config


def validate_synthetic_data(data: dict) -> None:
    for key in ("reference_factor", "reference_map_grid", "workers", "challenge_per_problem"):
        if type(data[key]) is not int or data[key] < 1:
            raise ValueError(f"data.{key} must be a positive integer")
    if not 0 < data["reference_cfl"] <= 0.45:
        raise ValueError("reference_cfl must lie in (0,0.45]")
    for key in ("smooth_modes", "highfreq_modes"):
        low, high = data[key]
        if not 1 <= low <= high < data["grid"] // 2:
            raise ValueError(f"invalid {key}")
    if not 0 <= data["alpha_range"][0] <= data["alpha_range"][1] < 1:
        raise ValueError("alpha_range must lie in [0,1)")
    if not 0 < data["beta_range"][0] <= data["beta_range"][1]:
        raise ValueError("beta_range must be strictly positive")
    if not data["speed_range"][0] <= data["speed_range"][1]:
        raise ValueError("invalid speed_range")


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)
