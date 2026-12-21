# Periodic transport experiments

The [standalone article](Algorithm.pdf) contains the derivations, the
numerical experiments and nine figures. The [supplement](Additional_Figures.pdf)
collects standalone figures 6–9. For the numbering in the **team report**,
see the [report figure index](../Report/README.md#figure-index).

## Reproduce the results

From `project3/`, follow the [environment setup](../README.md#quick-start).

```bash
python code/run_all.py --test
python code/run_all.py
```

The first command runs unit and independent checks. The second command
rebuilds the numerical results, comparison tables and all 11 team figures.
It uses the following scripts.

| Component | Purpose |
| --- | --- |
| [run_all.py](run_all.py) | Run double-precision CPU studies and write [run status](results/run_status.json) |
| [make_figures.py](make_figures.py) | Draw nine PNG/PDF pairs and write Core and MENO tables |
| [paper_baseline_tables.py](paper_baseline_tables.py) | Check data fingerprints and seed summaries, then rebuild [30 comparison rows](results/paper_baseline_comparison.csv) and the paper tables |
| [validate_refinement.py](../test/validate_refinement.py) | Check separated errors and measure matched-accuracy cost |
| [report_diagnostics.py](../Report/support/report_diagnostics.py) | Fit orders and measure mass drift from the support CSVs |

To build the standalone documents, enter `algorithm_section/` and run

```bash
pdflatex -interaction=nonstopmode -halt-on-error Algorithm.tex
pdflatex -interaction=nonstopmode -halt-on-error Algorithm.tex
pdflatex -interaction=nonstopmode -halt-on-error Additional_Figures.tex
```

The article uses [algorithm_section.tex](algorithm_section.tex) and
[additional_figures_section.tex](additional_figures_section.tex).
See [validation](../test/README.md) for a separate comparison against the supplied files.

## Numerical evidence

The [solver module](../advection_meno/periodic_meno/references.py) separates
the initial primitive and cell averages, the velocity field, and the periodic
index shift. The `shift` keyword supplies the neighbour lookup for the
stencils. `flux_difference` computes outgoing minus incoming flux. The
upwind and Lax–Wendroff steps use one time level. The nonlinear reference
uses two stages of one Runge–Kutta step. None requires a multistep start-up.

| Standalone figures | Data and interpretation |
| --- | --- |
| 1–2 | [Profiles](results/core_profiles.csv) and [errors](results/core_errors.csv) compare upwind and Lax–Wendroff with exact cell averages. Five grids use C = 0.5 and T = 0.25. Use L1, transition width and overshoot to interpret the square pulse. |
| 3 | [Measured mode growth](results/core_stability.csv) tests Fourier amplification at C = 0.5, 1 and 1.05. [Signed whole-cell shifts](results/core_exact_shift.csv) check both directions. [Separated refinement](results/separated_refinement.csv) distinguishes space, time and coupled error. |
| 4 | [Extension profiles](results/extensions_profiles.csv) and [four-grid errors](results/extensions_errors.csv) compare conservative variable-speed upwind with characteristic backtracking and first-order Godunov with a refined MUSCL–Godunov solution. |
| 5 | [Joint extract](input/meno_joint_report_extract.csv) from the midterm report and [PDEBench summary](input/meno_pdebench_summary.csv) from job 3255757. Error bars are sample standard deviations across three seeds. |
| 6 | [Core diagnostics](results/core_errors.csv) measure first-harmonic displacement and amplitude change for the peak, plus total variation and overshoot for the pulse. |
| 7 | [Pulse history](results/core_pulse_history.csv) records 101 frames including the initial state on 200 cells at C = 0.5. Both error panels use the same colour scale for numerical minus exact values. |
| 8 | [Reference checks](results/extensions_errors.csv) compare solver error with reference refinement. The shock check uses periodic distance and the symmetry of this sine initial condition. |
| 9 | [Recursive prediction errors](input/meno_joint_report_extract.csv) and [mass drift](input/meno_rollout_mass_report_extract.csv) track the archived long-horizon experiment. |

## Comparisons with paper baselines

The joint experiment uses 3,000 training, 300 validation and 600 smooth
test trajectories, 512 cells and 500 epochs per seed. Each row reports
relative L2 error at time 1 on 200 smooth test trajectories. The periodic
adaptation of MFE-MIONet from [MENO Table 3](https://arxiv.org/html/2609.27739v1#S4.SS1)
uses real Fourier features and multiplicative branches.

| Problem | [Periodic MENO](input/paper_baselines/joint_meno.json) | [Periodic MFE-MIONet](input/paper_baselines/joint_mfe_mionet.json) |
| --- | ---: | ---: |
| Core | 0.64 ± 0.06% | 11.96 ± 0.06% |
| Deep | 0.95 ± 0.01% | 9.92 ± 0.10% |
| Open | 3.21 ± 0.18% | 8.78 ± 0.17% |

Each problem also has 40 high-frequency and 40 square-pulse trajectories.
The 20-step rollout starts from three fixed smooth trajectories per problem
and reaches time 2. MFE-MIONet has lower final errors for Deep square pulses
(62.57% versus 88.42%) and Open rollouts (8.84% versus 10.65%).

PDEBench uses 256 spatial samples, speed 0.4 and an 8,000/1,000/1,000
trajectory split. Both learned models train for 100 epochs and predict
directly from the initial field and query time. The [FNO baseline](https://github.com/pdebench/PDEBench/blob/main/pdebench/models/run_forward_1D.sh#L320)
is adapted to that protocol. Fourier shift uses the known translation speed
and requires no training.

| Method | Relative L2 at time 2 | Mean over 20 positive times |
| --- | ---: | ---: |
| [Periodic MENO](input/paper_baselines/pdebench_meno.json) | 5.07 ± 0.38% | 5.44 ± 0.14% |
| [FNO-1D](input/paper_baselines/pdebench_fno.json) | 5.19 ± 0.86% | 6.16 ± 1.03% |
| [Fourier shift](input/paper_baselines/pdebench_fourier_shift.json) | 0.346% | 0.215% |

Each learned result averages trajectories within seeds 17, 42 and 2026,
then reports the mean and sample standard deviation of those three means.
Uncertainties are in percentage points. Archived HPC job IDs are 3208316
(joint MENO), 3309931 (MFE-MIONet), 3255757 (PDEBench MENO) and 3309932
(FNO-1D). The [input directory](input/paper_baselines/) contains both data
manifests and the seed summaries. The [split indices](../advection_meno/configs/pdebench_split_indices.json)
keep every source trajectory within one partition.

## Optional retraining

From `project3/advection_meno/`, use a CUDA-enabled PyTorch installation.
Prepare the five checksummed PDEBench shards using the
[benchmark instructions](../advection_meno/README.md#pdebench-1d-advection)
before running the PDEBench commands.

```bash
python -m periodic_meno prepare --config configs/experiment.json --data data/formal
python -m periodic_meno train --config configs/experiment.json --data data/formal --out runs/formal --device cuda --no-plots
python -m periodic_meno train --config configs/joint_mfe_mionet.json --data data/formal --out runs/joint_mfe_mionet --device cuda --no-plots
python -m periodic_meno train --config configs/pdebench.json --data data/pdebench_beta04 --out runs/pdebench_beta04 --device cuda --no-plots
python -m periodic_meno train --config configs/pdebench_fno.json --data data/pdebench_beta04 --out runs/pdebench_fno --device cuda --no-plots
python -m periodic_meno baselines --config configs/pdebench.json --data data/pdebench_beta04 --out runs/pdebench_classic --device cpu
```

The [Slurm array](../advection_meno/hpc/operator_baseline.sbatch) runs one
seed per task. Select an account, partition and GPU appropriate for the cluster.
For the joint baseline, run the following from the model directory.

```bash
mkdir -p logs
sbatch hpc/operator_baseline.sbatch configs/joint_mfe_mionet.json data/formal runs/joint_mfe_mionet "$(command -v python)"
# Wait for every array task to complete before aggregating.
python -m periodic_meno aggregate --config configs/joint_mfe_mionet.json --data data/formal --out runs/joint_mfe_mionet
```

To compare fresh runs, work on a copy of [the inputs](input/paper_baselines/).
Map each new summary.json to its matching method and the classical
baselines/metrics.json to the Fourier shift file. Keep matching data manifests.
Run the paper table driver again. The two MENO figures use the separate
archived CSV inputs listed above.
