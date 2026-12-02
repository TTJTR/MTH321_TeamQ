"""Prepare a fixed trajectory split for the PDEBench beta=0.4 Parquet mirror."""
from __future__ import annotations

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from .data import load_manifest, sha256
from .experiment import PDEBENCH_SOURCE, fingerprint, load_config, write_json

MIRROR = "https://huggingface.co/datasets/erbacher/PDEBench-1D"
UPSTREAM = "https://doi.org/10.18419/DARUS-2986"
SHARD_HASHES = (
    "c1c616aa2601df950e43f45d539574792e0d7cdc9aca1c6905ddcc7f55d18226",
    "9167ed63ff68685e1c92e3b1e1584e4ced61c503b2bb8ff094b458e75e91c3e2",
    "bec710da2cf79eba903047b36fc121cd816e32227b1f6d7ac70e3028d43820e8",
    "daa895e01a0f898edf0377094f04af245275e77d418a99a8611a4f5233696af1",
    "b1b01ac8f77998dd3902493d6c655864ff9cfe6236fecd1b84d824d595f821f5",
)
GRID, SOURCE_FRAMES, SOURCE_TRAJECTORIES = 256, 101, 10_000
SOURCE_TIMES = np.linspace(0.0, 2.0, SOURCE_FRAMES)
SPEED = 0.4  # The source calls this beta; in PeriodicMENO it is the linear velocity.


def trajectory_splits(data: dict) -> dict[str, np.ndarray]:
    names = ("train", "val", "test")
    counts = [data[f"{name}_per_problem"] for name in names]
    if sum(counts) != SOURCE_TRAJECTORIES:
        raise ValueError(f"Split sizes must sum to {SOURCE_TRAJECTORIES}")
    permutation = np.random.default_rng(data["seed"]).permutation(SOURCE_TRAJECTORIES)
    return dict(zip(names, np.split(permutation, np.cumsum(counts)[:-1])))


def read_trajectories(files: list[Path], frames: np.ndarray) -> np.ndarray:
    try:
        import pyarrow.compute as pc
        import pyarrow.parquet as parquet
    except ImportError as exc:
        raise RuntimeError("Install periodic-meno[pdebench] to read Parquet") from exc

    targets = np.empty((SOURCE_TRAJECTORIES, len(frames), GRID), dtype=np.float32)
    start = 0
    for path, expected in zip(files, SHARD_HASHES, strict=True):
        if sha256(path) != expected:
            raise ValueError(f"Unexpected SHA-256 for {path}; use the original mirror shards in order")
        source = parquet.ParquetFile(path)
        for batch in source.iter_batches(batch_size=64, columns=["tensor"]):
            values = batch.column(0)
            for length in (GRID, SOURCE_FRAMES, 1):
                if not pc.all(pc.equal(pc.list_value_length(values), length)).as_py() or values.null_count:
                    raise ValueError(f"Invalid trajectory tensor in {path}")
                values = pc.list_flatten(values)
            rows = values.to_numpy().reshape(batch.num_rows, GRID, SOURCE_FRAMES)
            if not np.isfinite(rows).all():
                raise ValueError(f"Nonfinite trajectory values in {path}")
            end = start + batch.num_rows
            targets[start:end] = rows[:, :, frames].transpose(0, 2, 1)
            start = end
        print(f"Read {start}/{SOURCE_TRAJECTORIES} trajectories", flush=True)
    if start != SOURCE_TRAJECTORIES:
        raise ValueError(f"Expected {SOURCE_TRAJECTORIES} trajectories, found {start}")
    return targets


def prepare(config: dict, files: list[Path], root: Path) -> dict:
    data = config["data"]
    if data.get("source") != PDEBENCH_SOURCE or data["grid"] != GRID:
        raise ValueError(f"Use the PDEBench configuration with grid={GRID}")
    if root.exists():
        return load_manifest(config, root)

    indices = trajectory_splits(data)
    times = np.linspace(0.0, data["time_max"], data["time_count"])
    frames = np.rint(times / SOURCE_TIMES[1]).astype(int)
    if frames[-1] >= SOURCE_FRAMES or not np.allclose(SOURCE_TIMES[frames], times, rtol=0, atol=1e-10):
        raise ValueError("Selected times must coincide with source frames in [0, 2]")
    trajectories = read_trajectories(files, frames)
    manifest = {
        "format_version": 1, "data_fingerprint": fingerprint(data), "settings": data,
        "source": {"upstream": UPSTREAM, "mirror": MIRROR, "subset": "Advection_Sols_beta0.4",
                   "sha256_in_order": list(SHARD_HASHES), "frames": frames.tolist(),
                   "linear_velocity": SPEED},
        "representation": "PDEBench mirror samples on a uniform periodic grid",
        "splits": {},
    }
    root.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".pdebench-", dir=root.parent) as stage:
        staged = Path(stage) / "dataset"
        staged.mkdir()
        for split, ids in indices.items():
            targets = trajectories[ids]
            file = staged / f"{split}.npz"
            specs = staged / f"{split}_specs.json"
            np.savez(file, initial=targets[:, 0], targets=targets,
                     velocity=np.full((len(ids), GRID), SPEED, dtype=np.float32),
                     beta=np.zeros(len(ids), dtype=np.float32),
                     problem=np.zeros(len(ids), dtype=np.int64), times=times.astype(np.float32))
            write_json(specs, [{"source_row": int(i)} for i in ids])
            manifest["splits"][split] = {"trajectories": len(ids), "file": file.name,
                                         "sha256": sha256(file), "specs_sha256": sha256(specs)}
            print(f"Prepared {split}: {len(ids)} trajectories", flush=True)
        write_json(staged / "manifest.json", manifest)
        staged.rename(root)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/pdebench.json"))
    parser.add_argument("--data", type=Path, default=Path("data/pdebench_beta04"))
    parser.add_argument("parquet", type=Path, nargs=len(SHARD_HASHES), help="Mirror shards 0 through 4")
    args = parser.parse_args()
    prepare(load_config(args.config), args.parquet, args.data)


if __name__ == "__main__":
    main()
