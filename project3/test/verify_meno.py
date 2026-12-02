"""Audit the CPU pipeline-check run and the tracked MENO archive summaries."""

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import statistics

import numpy as np


PROJECT = Path(__file__).resolve().parents[1]
PROBLEMS = ("core", "deep", "open")
SPLITS = ("train", "val", "test", "test_highfreq", "test_square")
HELD_OUT = SPLITS[2:]
METRICS = ("relative_L2", "mass_abs")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def exact_core_average(spec, n, times):
    """Integrate Fourier modes by sinc factors and square pulses by overlaps."""
    x = np.arange(n)[None, :] / n
    displacement = spec["speed"] * times[:, None]
    if spec["family"] == "square":
        left, right = x - 0.5 / n, x + 0.5 / n
        start = (spec["start"] + displacement) % 1.0
        copies = start[..., None] + np.arange(-1, 2)
        overlap = np.minimum(right[..., None], copies + spec["width"])
        overlap -= np.maximum(left[..., None], copies)
        return spec["height"] * n * np.maximum(overlap, 0).sum(axis=-1)

    k = np.asarray(spec["k"])
    angle = 2 * np.pi * (x - displacement)[..., None] * k
    modes = spec["cos"] * np.cos(angle) + spec["sin"] * np.sin(angle)
    return spec["mean"] + np.sum(np.sinc(k / n) * modes, axis=-1)


def check_data(root, config):
    settings = config["data"]
    manifest = read_json(root / "manifest.json")
    require(manifest["settings"] == settings, "Wrong data settings")
    n = settings["grid"]
    times = np.linspace(0, settings["time_max"], settings["time_count"])
    seen_seeds, seen_inputs = set(), set()
    core_error = 0.0
    counts = {}
    for split in SPLITS:
        count_key = f"{split}_per_problem" if split in SPLITS[:3] else "challenge_per_problem"
        per_problem = settings[count_key]
        counts[split] = per_problem * len(PROBLEMS)
        entry = manifest["splits"][split]
        dataset = root / f"{split}.npz"
        specs_path = root / f"{split}_specs.json"
        require(entry["file"] == dataset.name and entry["trajectories"] == counts[split], split)
        for path, key in ((dataset, "sha256"), (specs_path, "specs_sha256")):
            require(hashlib.sha256(path.read_bytes()).hexdigest() == entry[key], str(path))
        specs = read_json(specs_path)
        require(len(specs) == counts[split], f"Incorrect number of {split} specifications")
        with np.load(dataset, allow_pickle=False) as data:
            np.testing.assert_array_equal(data["problem"], np.repeat(np.arange(len(PROBLEMS)), per_problem))
            np.testing.assert_array_equal(data["times"], times.astype(np.float32))
            np.testing.assert_array_equal(data["initial"], data["targets"][:, 0])
            family = {"test_highfreq": "highfreq", "test_square": "square"}.get(split, "smooth")
            for i, spec in enumerate(specs):
                require(spec["problem"] == PROBLEMS[data["problem"][i]] and spec["family"] == family, split)
                seed = spec["sample_seed"]
                u0 = data["initial"][i].tobytes()
                require(seed not in seen_seeds and u0 not in seen_inputs, f"Duplicate trajectory in {split}")
                seen_seeds.add(seed)
                seen_inputs.add(u0)
                if spec["problem"] == "core":
                    exact = exact_core_average(spec, n, times)
                    error = float(np.max(np.abs(data["targets"][i] - exact)))
                    require(error <= 1e-7, f"{split} Core label Linf {error:g} exceeds float32 tolerance")
                    core_error = max(core_error, error)
    print(f"PASS data splits {counts}; maximum Core label Linf={core_error:.9g}")


def check_seed(data_root, run_root, config, seed):
    folder = run_root / f"seed_{seed}"
    runtime = read_json(folder / "runtime.json")
    history = read_json(folder / "history.json")
    evaluation = folder / "evaluation"
    report = read_json(evaluation / "metrics.json")
    require(runtime["status"] == "complete" and runtime["device"] == "cpu", str(folder))
    require(runtime["resume_from_epoch"] == 0, f"Seed {seed} did not start at epoch zero")
    epochs = config["training"]["epochs"]
    require([row["epoch"] for row in history] == list(range(1, epochs + 1)), str(folder))
    require(all(math.isfinite(row["train_relative_mse"]) for row in history), f"Seed {seed} train loss")
    validated = [row for row in history if row["validation_relative_mse"] is not None]
    require(validated and all(math.isfinite(row["validation_relative_mse"]) for row in validated),
            f"Seed {seed} validation loss")
    best_epoch = min(validated, key=lambda row: row["validation_relative_mse"])["epoch"]
    require(report["seed"] == seed and report["selected_epoch"] == best_epoch, f"Seed {seed} checkpoint choice")
    require(all((folder / name).is_file() for name in ("best.pt", "last.pt")), f"Seed {seed} checkpoints")

    seed_groups = {}
    snapshots = 0
    initial_error = 0.0
    for split in HELD_OUT:
        with (
            np.load(data_root / f"{split}.npz", allow_pickle=False) as source,
            np.load(evaluation / f"{split}_predictions.npz", allow_pickle=False) as saved,
        ):
            for field in source.files:
                np.testing.assert_array_equal(saved[field], source[field], err_msg=f"Seed {seed} {split}")
            pred = saved["prediction"].astype(np.float64)
            truth = source["targets"].astype(np.float64)
            initial = source["initial"].astype(np.float64)
            require(pred.shape == truth.shape and np.isfinite(pred).all(), f"Seed {seed} {split} predictions")
            initial_error = max(initial_error, float(np.max(np.abs(pred[:, 0] - initial))))
            snapshots += np.prod(pred.shape[:2])

            for number, problem in enumerate(PROBLEMS):
                keep = source["problem"] == number
                p, y = pred[keep, 1:], truth[keep, 1:]
                errors = {
                    "relative_L2": np.sqrt(np.sum((p - y) ** 2, axis=-1))
                    / np.sqrt(np.sum(y**2, axis=-1)),
                    "mass_abs": np.abs(p.mean(axis=-1) - initial[keep].mean(axis=-1, keepdims=True)),
                }
                for scope in ("final", "time_average"):
                    group = f"{split}/{problem}/{scope}"
                    seed_groups[group] = {}
                    for metric, values in errors.items():
                        measured = values[:, -1] if scope == "final" else values
                        mean = float(measured.mean())
                        expected = report["groups"][group][metric]
                        require(expected["samples"] == measured.size, f"{group} {metric} count")
                        np.testing.assert_allclose(mean, expected["mean"], atol=1e-12, rtol=0)
                        seed_groups[group][metric] = mean

    require(initial_error <= 1e-6, f"Seed {seed} t=0 Linf {initial_error:g}")
    require(report["predicted_snapshots"] == snapshots, f"Seed {seed} snapshot count")
    print(f"PASS seed {seed}: epochs={epochs}, selected={best_epoch}, snapshots={snapshots}, t=0 Linf={initial_error:.9g}")
    return seed_groups


def read_summary(path):
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        require(reader.fieldnames == ["group", "metric", "mean", "std", "seed_count"], str(path))
        result = {}
        for row in reader:
            key = row["group"], row["metric"]
            require(key not in result, f"Duplicate {key} in {path}")
            mean, std, count = float(row["mean"]), float(row["std"]), int(row["seed_count"])
            require(math.isfinite(mean) and math.isfinite(std) and std >= 0 and count == 3, f"{path} {key}")
            result[key] = mean, std, count
    require(bool(result), f"Empty summary {path}")
    return result


def check_archive():
    root = PROJECT / "algorithm_section" / "input"
    joint = read_summary(root / "meno_joint_report_extract.csv")
    rollout_mass = read_summary(root / "meno_rollout_mass_report_extract.csv")
    pde = read_summary(root / "meno_pdebench_summary.csv")
    require(set(joint) == {(f"{split}/{p}/final", "relative_L2") for split in (*HELD_OUT, "rollout") for p in PROBLEMS},
            "Unexpected archived joint groups")
    require(set(rollout_mass) == {(f"rollout/{p}/final", "mass_abs") for p in PROBLEMS}, "Unexpected rollout mass groups")
    require({group for group, _ in pde} == {"test/core/final", "test/core/time_average"}, "Unexpected PDEBench groups")
    require(all((group, metric) in pde for group in ("test/core/final", "test/core/time_average") for metric in METRICS),
            "Missing PDEBench error or mass statistic")
    published = [joint[f"test/{p}/final", "relative_L2"] for p in PROBLEMS]
    published.extend(pde[f"test/core/{scope}", "relative_L2"] for scope in ("final", "time_average"))
    percentages = [(f"{100 * mean:.2f}", f"{100 * std:.2f}") for mean, std, _ in published]
    table = (root.parent / "tables" / "meno.tex").read_text(encoding="utf-8")
    require(re.findall(r"\$([0-9.]+)\\pm ([0-9.]+)\$", table) == percentages,
            "Published MENO percentages disagree with the archived CSVs")
    split_index = read_json(PROJECT / "advection_meno" / "configs" / "pdebench_split_indices.json")
    splits = split_index["splits"]
    require({name: len(ids) for name, ids in splits.items()} == {"train": 8000, "val": 1000, "test": 1000},
            "Unexpected PDEBench split sizes")
    require(sorted(i for ids in splits.values() for i in ids) == list(range(10000)), "Duplicated or missing PDEBench row IDs")
    print(f"PASS archive schema and groups ({len(joint)} joint, {len(rollout_mass)} rollout mass, {len(pde)} PDEBench rows)")
    print("PASS archive percentages (5 table rows) and PDEBench split IDs (0 through 9999)")


def check_run(data_root, run_root, output):
    config = read_json(PROJECT / "advection_meno" / "configs" / "pipeline_check.json")
    check_data(data_root, config)
    seeds = config["training"]["seeds"]
    measured = [check_seed(data_root, run_root, config, seed) for seed in seeds]
    summary = read_json(run_root / "summary.json")
    summary_csv = read_summary(run_root / "summary.csv")
    require(summary["seeds"] == seeds, "Wrong aggregate seeds")

    rows = []
    for group in measured[0]:
        row = [group, len(seeds)]
        for metric in METRICS:
            values = [seed_data[group][metric] for seed_data in measured]
            mean, std = statistics.mean(values), statistics.stdev(values)
            result = summary["groups"][group][metric]
            require(result["seeds"] == len(seeds), f"{group} {metric} seed count")
            np.testing.assert_allclose(values, result["seed_values"], rtol=0, atol=1e-12)
            np.testing.assert_allclose((mean, std), (result["mean"], result["std"]), rtol=0, atol=1e-12)
            np.testing.assert_allclose((mean, std, len(seeds)), summary_csv[group, metric], rtol=0, atol=1e-12)
            row.extend((f"{mean:.9g}", f"{std:.9g}"))
        if group.endswith("/final"):
            rows.append(row)
    if output:
        with output.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("group", "seed_count", "relative_L2_mean", "relative_L2_sample_std",
                             "mass_abs_mean", "mass_abs_sample_std"))
            writer.writerows(rows)
    print(f"PASS independent error/mass summaries for {len(measured[0])} direct groups and three seeds")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, help="dataset from the stock pipeline_check.json")
    parser.add_argument("--run", type=Path, help="output of the stock CPU pipeline_check.json run")
    parser.add_argument("--csv", type=Path, help="write independently recomputed final metrics")
    args = parser.parse_args()
    if bool(args.data) != bool(args.run) or (args.csv and not args.data):
        parser.error("--data and --run are required together, and --csv requires both")
    check_archive()
    if args.data:
        check_run(args.data, args.run, args.csv)


if __name__ == "__main__":
    main()
