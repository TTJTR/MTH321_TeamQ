# Periodic MENO for one-dimensional transport

This package adapts MENO to a periodic spatial coordinate. It generates
training data, trains one joint model per seed, evaluates numerical and
learned baselines, saves checkpoints and predictions, and aggregates
test errors. See [UPSTREAM.md](UPSTREAM.md) for the paper and changes.

## Three problems, one network

We solve `u_t + d_x[a(x)u + beta*u^2/2] = 0` on the periodic interval [0, 1).

| Problem | Coefficients | Reference for training |
| --- | --- | --- |
| Core | Constant speed from 0.5 to 1.5, beta = 0 | Exact translation of cell averages |
| Deep | `a(x) = 1 + alpha sin(2 pi x + phase)`, alpha from 0.1 to 0.6, beta = 0 | Cumulative mass along characteristics |
| Open | a = 1, beta from 0.5 to 1 | Fine-grid MUSCL with minmod, Godunov flux and SSP-RK2 |

A trajectory consists of an initial field, coefficient settings and all
associated time frames. Each joint training seed sees all three problems
and produces a single set of weights. The implementation uses one spatial
dimension and one device per training process.

## Run the joint experiment

From `project3/advection_meno/` in an environment with CUDA-enabled PyTorch,
run the following commands.

```bash
python -m pip install -e .
python -m periodic_meno run --config configs/experiment.json --data data/formal --out runs/formal --device cuda
```

The runner validates the references, prepares data, evaluates classical
baselines, trains and evaluates each seed in sequence, then aggregates.
Repeating the same command reuses verified data, resumes saved epochs and
skips completed seeds. Use a fresh output directory for a different run and
a fresh data directory if the data configuration changes.

For separate stages use

```bash
python -m periodic_meno prepare --config configs/experiment.json --data data/formal
python -m periodic_meno check --config configs/experiment.json --data data/formal --out runs/check --device cuda
python -m periodic_meno baselines --config configs/experiment.json --data data/formal --out runs/formal
python -m periodic_meno train --config configs/experiment.json --data data/formal --out runs/formal --device cuda
python -m periodic_meno aggregate --config configs/experiment.json --data data/formal --out runs/formal
```

`check` runs forward and backward passes without an optimiser step.
Use `train` with `--seed 17` to run one seed. Aggregate once every seed has
finished. Each seed directory should have only one writer. The `evaluate`
command exports test predictions from `best.pt`.

## Formal configuration

[experiment.json](configs/experiment.json) specifies the joint training run.

- 512 spatial cells and 21 stored times from 0 to 1. Open uses a fourfold
  reference grid with additional refinement checks.
- Per problem, 1,000 smooth training, 100 validation and 200 test trajectories,
  plus 40 high-frequency and 40 square-pulse test trajectories.
- 500 epochs with batch size 32. For each trajectory, each epoch samples a
  positive time and 256 query locations. AdamW uses warm-up, cosine decay,
  gradient clipping and bf16. Seeds are 17, 42 and 2026.
- The loss averages `mean((prediction - target)^2) / max(mean(target^2), 1e-8)`
  over samples. Validation relative MSE selects the checkpoint. Test errors
  are reported separately as relative L2.
- A rollout feeds each prediction back as the next input. Three fixed smooth
  test trajectories per problem run for 20 steps of 0.1 up to time 2.

Use fp32 on CPU. On GPUs without bf16 support, select fp16 in a separate
configuration. Larger batches, more queries or wider networks change the
training conditions. Decoder chunking reduces inference memory, while
training retains the computation graph for all chunks.

## Model interface

The global branch projects the five channels `1, u0, a, beta, t` onto a real
Fourier basis. With 32 positive modes, the implementation orders its 65
tokens as the constant, all 32 cosines, then all 32 sines. Each token holds
five moments before embedding. The formal network has width 256, six
Transformer layers, eight attention heads and 5,678,850 parameters.

The local branch processes periodic coordinates and interpolated fields at
each query. It receives the global reconstruction and a learned correction
from spectral derivatives at each layer. The output combines both branches
as `interpolate(u0, x) + t * correction`, recovering the interpolated initial
field at zero time. The spectral derivative is a feature. Training is
supervised, with no PDE residual term or built-in transport solver. Mass,
entropy and long-time stability require separate checks.

This example illustrates the call signature with randomly initialised weights.

```python
import torch
from periodic_meno import ModelConfig, PeriodicMENO

model = PeriodicMENO(ModelConfig()).to("cuda")
x = torch.arange(512, device="cuda").float() / 512
u0 = (1 + 0.5 * torch.sin(2 * torch.pi * x))[None]
a = (1 + 0.4 * torch.sin(2 * torch.pi * x))[None]
prediction = model(u0, x, velocity=a, beta=0.0, time=0.3)  # [B, Q, 1]
```

The grid uses `j/N` without a duplicated right endpoint and requires
`N >= 2*modes + 1`. Initial data have shape `[B,N]` or `[B,N,1]`. Velocity can
be constant, per sample or a grid field. Beta and time can be scalars or
`[B]`. Each encoding corresponds to one time per sample. Query coordinates
can be shared `[Q]` or batched `[B,Q]`. Synthetic targets are periodic cell
averages. Off-grid outputs are continuous reconstructions of those quantities.
The PDEBench comparison uses its stored reference samples.

## Outputs and local checks

- `data/formal/manifest.json` records splits, settings, reference checks and hashes.
- `runs/formal/baselines/` stores numerical comparisons and CFL checks.
- Each `seed_*/` contains `best.pt`, `last.pt`, history, runtime and evaluation
  outputs. Resume files include optimiser, scheduler, scaler and RNG state.
  Load only trusted checkpoints.
- `runs/formal/summary.csv` and `summary.json` aggregate trajectories within
  each seed, then compute the mean and sample standard deviation across seeds.
  A single seed has no sample standard deviation. Direct and recursive
  predictions are reported separately.

For a small CPU check, follow the [test guide](../test/README.md#reproduce-the-fresh-meno-cpu-smoke-run).
The [algorithm guide](../algorithm_section/README.md) reports the formal
GPU results. Additional design notes are in [EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md).

## PDEBench 1D Advection

This external benchmark uses the PDEBench `beta=0.4` simulation subset.
The [Parquet mirror](https://huggingface.co/datasets/erbacher/PDEBench-1D/tree/main/Advection_Sols_beta0.4)
contains 10,000 trajectories on a 256-point periodic grid with 101 source frames
from time 0 to 2. The training configuration uses 21 of those frames at intervals
of 0.1. The archive's `beta=0.4` means linear speed `a=0.4` in this project.
The model's nonlinear coefficient is zero.

The [split index](configs/pdebench_split_indices.json) assigns 8,000 trajectories
to training, 1,000 to validation and 1,000 to testing. All frames from a source
row belong to the same split, fixed by data seed 3212026. The training seeds 17,
42 and 2026 share the split. The validation set selects the checkpoint and the
test set evaluates it.

From this directory, install the optional Parquet reader with
`python -m pip install -e ".[pdebench]"`. Download the five mirror shards and pass
the paths in order from 0 to 4. The preparation command verifies the published
SHA-256 for each file before reading it.

```bash
mkdir -p data/pdebench_raw
for shard in 0 1 2 3 4; do
  curl --fail --location --retry 3 \
    "https://huggingface.co/api/datasets/erbacher/PDEBench-1D/parquet/Advection_Sols_beta0.4/train/${shard}.parquet" \
    --output "data/pdebench_raw/beta0.4-${shard}.parquet"
done
python -m periodic_meno.pdebench data/pdebench_raw/beta0.4-0.parquet data/pdebench_raw/beta0.4-1.parquet data/pdebench_raw/beta0.4-2.parquet data/pdebench_raw/beta0.4-3.parquet data/pdebench_raw/beta0.4-4.parquet
python -m periodic_meno train --config configs/pdebench.json --data data/pdebench_beta04 --out runs/pdebench_beta04 --device cuda
```

The prepared data folder records source row IDs, frame indices and file checksums.
Training reports per-seed test metrics and aggregate mean and sample standard deviation.

## Paper baselines

| Baseline | Comparison | Adaptation to this project |
| --- | --- | --- |
| Periodic MFE-MIONet | The joint Core/Deep/Open experiment. MFE-MIONet is a baseline in [MENO, Table 3](https://arxiv.org/html/2609.27739v1#S4.SS1). | Real Fourier moments encode the two fields. The MLP branches and the periodic space-time trunk combine by elementwise product and summation. |
| Time-conditioned FNO-1D | PDEBench 1D Advection at speed 0.4. FNO is a baseline in [PDEBench, Table 6](https://arxiv.org/html/2210.07182v7#A5). | Four Fourier blocks, 16 complex spectral modes and width 32. The model uses the initial field and target time for the direct prediction protocol. |
| Fourier shift | The same PDEBench test split, with no training. | Translate the periodic Fourier interpolant of the observed initial samples by $at$ and compare to the stored reference frames. |

The learned baselines inherit the corresponding MENO data split, seeds, epochs, optimiser settings, validation selection and error aggregation. Both use the same initial-value output construction as Periodic MENO. Report them as periodic adaptations of the paper baselines.

```bash
python -m periodic_meno train --config configs/joint_mfe_mionet.json --data data/formal --out runs/joint_mfe_mionet --device cuda --no-plots
python -m periodic_meno train --config configs/pdebench_fno.json --data data/pdebench_beta04 --out runs/pdebench_fno --device cuda --no-plots
python -m periodic_meno baselines --config configs/pdebench.json --data data/pdebench_beta04 --out runs/pdebench_classic --device cpu
```

When the seeds run as separate Slurm tasks, use `aggregate` with the same configuration, data and output arguments after all three seeds finish. The runner checks their configuration and data fingerprints before combining results.
