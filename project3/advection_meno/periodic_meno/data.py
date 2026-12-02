"""Fixed trajectory splits, deterministic reference generation, no training RNG."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import Dataset

from .experiment import PDEBENCH_SOURCE, PROBLEMS, fingerprint, write_json
from .references import cell_averages, characteristic_reference, reference, velocity

SPLITS = ("train", "val", "test", "test_highfreq", "test_square")


def make_spec(problem: str, family: str, seed: int, settings: dict) -> dict:
    rng = np.random.default_rng(seed)
    spec = {"problem": problem, "family": family, "sample_seed": seed,
            "speed": float(rng.uniform(*settings["speed_range"])) if problem == "core" else 1.,
            "alpha": float(rng.uniform(*settings["alpha_range"])) if problem == "deep" else 0.,
            "phase": float(rng.uniform(0, 2*np.pi)) if problem == "deep" else 0.,
            "beta": float(rng.uniform(*settings["beta_range"])) if problem == "open" else 0.}
    if family == "square":
        spec.update(start=float(rng.uniform(0, 1)), width=float(rng.uniform(0.2, 0.45)), height=1.)
    else:
        low, high = settings["highfreq_modes" if family == "highfreq" else "smooth_modes"]
        k = np.arange(low, high + 1)
        cosine, sine = rng.normal(size=(2, len(k))) / k
        scale = 0.5 / (np.abs(cosine).sum() + np.abs(sine).sum())
        spec.update(mean=1., k=k.tolist(), cos=(scale*cosine).tolist(), sin=(scale*sine).tolist())
    return spec


def _generate_case(arguments):
    spec, settings, times = arguments
    n = settings["grid"]
    initial = cell_averages(spec, n)
    target = reference(spec, n, times, settings)
    if not np.isfinite(target).all():
        raise RuntimeError("reference produced nonfinite targets")
    if np.max(np.abs(target.mean(axis=-1) - initial.mean())) > 1e-8:
        raise RuntimeError("reference failed mass conservation")
    return initial.astype(np.float32), velocity(np.arange(n)/n, spec).astype(np.float32), target.astype(np.float32)


def sha256(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024**2), b""):
            result.update(block)
    return result.hexdigest()


def check_references(settings: dict) -> dict:
    """Independent grid refinement and exact limits before building labels."""
    canonical = {"problem": "open", "family": "smooth", "sample_seed": -1,
                 "speed": 1., "alpha": 0., "phase": 0., "beta": 1.,
                 "mean": 1., "k": [1], "cos": [0.], "sin": [0.5]}
    n = settings["grid"]
    times = np.asarray([0., 0.2, 0.5])  # Includes post-shock time 1/pi < 0.5.
    low = reference(canonical, n, times, settings)
    refined = dict(settings, reference_factor=2*settings["reference_factor"])
    high = reference(canonical, n, times, refined)
    discrepancy = float(np.mean(np.abs(low[-1] - high[-1])))
    # A coarse pipeline-check configuration is deliberately not a scientific run.
    tolerance = float(settings.get("reference_tolerance", 0.005))
    deep = dict(canonical, problem="deep", beta=0., alpha=0.6)
    coarse_deep = reference(deep, n, times, settings)
    fine_deep = reference(deep, n, times, dict(settings, reference_map_grid=2*settings["reference_map_grid"]))
    deep_discrepancy = float(np.max(np.abs(coarse_deep - fine_deep)))
    zero = dict(canonical, problem="core", beta=0.)
    translated = characteristic_reference(zero, n, times)
    centers = np.arange(n)/n
    analytic = 1 + 0.5*np.sinc(1/n)*np.sin(2*np.pi*(centers[None, :] - times[:, None]))
    exact_error = float(np.max(np.abs(translated - analytic)))
    challenge_checks = {}
    for family in ("highfreq", "square"):
        challenge = make_spec("open", family, 773 if family == "highfreq" else 774, settings)
        first = reference(challenge, n, times, settings)
        second = reference(challenge, n, times, refined)
        challenge_checks[family] = float(np.mean(np.abs(first[-1]-second[-1])))
    passed = (discrepancy <= tolerance and deep_discrepancy <= tolerance and exact_error < 1e-9
              and all(error <= tolerance for error in challenge_checks.values()))
    return {"status": "PASS" if passed else "FAIL",
            "canonical_burgers_shock_time": 1/np.pi,
            "open_postshock_refinement_L1": discrepancy,
            "deep_map_refinement_Linf": deep_discrepancy,
            "core_analytic_cell_average_Linf": exact_error,
            "open_challenge_refinement_L1": challenge_checks,
            "tolerance": tolerance, "note": "Representative reference check, not a bound for every trajectory."}


def prepare_data(config: dict, root: str | Path) -> dict:
    if config["data"].get("source") == PDEBENCH_SOURCE:
        raise ValueError("Use python -m periodic_meno.pdebench to prepare the benchmark, then run train")
    root = Path(root)
    settings = config["data"]
    signature = fingerprint(settings)
    manifest_path = root / "manifest.json"
    if manifest_path.exists():
        return load_manifest(config, root)
    root.mkdir(parents=True, exist_ok=True)
    if any((root / f"{split}.npz").exists() for split in SPLITS):
        raise FileExistsError("Incomplete dataset exists; use a new output directory to avoid overwriting")
    check = check_references(settings)
    write_json(root / "reference_checks.json", check)
    if check["status"] != "PASS":
        raise RuntimeError("Reference refinement check failed; inspect reference_checks.json and increase resolution")
    times = np.linspace(0, settings["time_max"], settings["time_count"], dtype=np.float64)
    manifest = {"format_version": 1, "data_fingerprint": signature, "settings": settings,
                "representation": "cell averages centred at j/N on periodic [0,1)",
                "reference_checks": check, "splits": {}}
    for split_index, split in enumerate(SPLITS):
        family = "highfreq" if split == "test_highfreq" else "square" if split == "test_square" else "smooth"
        count = settings[{"train": "train_per_problem", "val": "val_per_problem", "test": "test_per_problem"}.get(split, "challenge_per_problem")]
        specs = []
        for problem in settings["problems"]:
            problem_index = PROBLEMS.index(problem)
            for index in range(count):
                seed = int(np.random.SeedSequence([settings["seed"], split_index, problem_index, index]).generate_state(1)[0])
                specs.append(make_spec(problem, family, seed, settings))
        jobs = [(spec, settings, times) for spec in specs]
        values = []
        if settings["workers"] == 1:
            iterator = map(_generate_case, jobs)
            for index, value in enumerate(iterator):
                values.append(value)
                if (index + 1) % 100 == 0:
                    print(f"{split}: {index+1}/{len(jobs)}", flush=True)
        else:
            with ProcessPoolExecutor(max_workers=settings["workers"]) as pool:
                for index, value in enumerate(pool.map(_generate_case, jobs, chunksize=1)):
                    values.append(value)
                    if (index + 1) % 100 == 0:
                        print(f"{split}: {index+1}/{len(jobs)}", flush=True)
        initials, speeds, targets = map(np.stack, zip(*values))
        path = root / f"{split}.npz"
        with path.open("wb") as stream:
            np.savez(stream, initial=initials, velocity=speeds, targets=targets,
                     beta=np.asarray([s["beta"] for s in specs], np.float32), times=times.astype(np.float32),
                     problem=np.asarray([PROBLEMS.index(s["problem"]) for s in specs], np.int64))
        write_json(root / f"{split}_specs.json", specs)
        manifest["splits"][split] = {"trajectories": len(specs), "file": path.name,
                                     "sha256": sha256(path), "specs_sha256": sha256(root/f"{split}_specs.json")}
        print(f"Prepared {split}: {len(specs)} trajectories", flush=True)
    write_json(manifest_path, manifest)
    return manifest


def load_manifest(config: dict, root: str | Path, *, verify_hashes: bool = True) -> dict:
    root = Path(root)
    manifest = json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    if manifest["data_fingerprint"] != fingerprint(config["data"]):
        raise ValueError("Dataset configuration differs from manifest; use a different data directory")
    if verify_hashes:
        for split, info in manifest["splits"].items():
            if sha256(root/info["file"]) != info["sha256"] or sha256(root/f"{split}_specs.json") != info["specs_sha256"]:
                raise ValueError(f"Dataset integrity check failed for {split}")
    return manifest


class TrajectoryDataset(Dataset):
    """Training samples one positive time per trajectory; evaluation uses all times."""
    def __init__(self, root: str | Path, split: str, *, training: bool = False):
        self.training = training
        with np.load(Path(root)/f"{split}.npz", allow_pickle=False) as saved:
            self.arrays = {key: torch.from_numpy(saved[key].copy()) for key in saved.files}
        self.trajectories = self.arrays["initial"].shape[0]
        self.time_count = self.arrays["times"].numel()

    def __len__(self):
        return self.trajectories if self.training else self.trajectories*self.time_count

    def __getitem__(self, index):
        if self.training:
            trajectory, time_index = index, int(torch.randint(1, self.time_count, ()).item())
        else:
            trajectory, time_index = divmod(index, self.time_count)
        return {"initial": self.arrays["initial"][trajectory],
                "velocity": self.arrays["velocity"][trajectory],
                "beta": self.arrays["beta"][trajectory],
                "time": self.arrays["times"][time_index],
                "target": self.arrays["targets"][trajectory, time_index],
                "problem": self.arrays["problem"][trajectory],
                "trajectory": trajectory, "time_index": time_index}
