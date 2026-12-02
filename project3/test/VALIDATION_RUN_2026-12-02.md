# Periodic advection validation · 2026-12-02

- **Verification lead** marek_17
- **Reference checkout** `be5ec5497cf3a5b0b98d44f286f18c0a845444ba`, confirmed as remote `main` before cloning
- **Scope** Problem Pack direction 3 and the Core, Deep, Open and MENO implementations in that checkout
- **Environment** Windows 11 x86-64, Intel Family 6 Model 154, CPython 3.13.15, NumPy 2.5.3, Matplotlib 3.11.1, PyTorch 2.15.0+cpu and editable `periodic-meno` 0.1.0. The stock driver and timing run set the OpenMP and BLAS thread limits to one. The driver used the non-interactive Agg plot backend. The virtual environment was created with `python -m venv --system-site-packages`, followed by the editable installation in the README.

The role card assigns the reference objects, norms, separated refinement, tolerances and falsification tests to the verification lead. The course brief, Problem Pack direction 3 and the Stability and Fidelity Experiment Guide informed the cases below. Commands are in the [reproduction README](README.md). The normal driver ran in a separate source copy built with `git archive`.

## Measurement conventions

All independent PDE comparisons use cell averages centred at `j/N`, with the first cell straddling the periodic seam. The test vectors and reference arrays use float64. MENO data and CPU training use float32, with summary errors independently accumulated in float64. For cell errors `e`, L¹ is the mean absolute error, L² is the root mean square error, and L∞ is the maximum absolute error. On the unit interval with `h=1/N`, mass is the mean of the cell averages. Periodic total variation includes the seam difference. Core phase displacement is the signed first Fourier mode displacement modulo a period. Range change is numerical peak-to-peak minus reference peak-to-peak. Pulse width is the total length of cells with `0.1 < U < 0.9`.

## Acceptance and falsification

| Check | Evidence required |
| --- | --- |
| Core signed shift and endpoint | At `C=±1`, the full-step answer must equal the independently integrated periodic shift to `2e-12` in L∞. At a fractional endpoint, a hand-stencil update checks the shortened step. |
| Core smooth and pulse | Fine-pair smooth L¹, L² and L∞ slopes must lie within 0.15 of one for upwind and two for Lax–Wendroff. The pulse's final L¹ slope must lie in (0.3, 0.85), with L∞ > 0.2. Upwind must maintain its range and TV, and the Lax–Wendroff probe must expose ringing. Mass tolerance is `1e-12`. |
| Core stability | At `N=64` the Nyquist mode is present. The per-step modal multipliers must match the analytic values within `1e-12`, with no growth at `C=0.99,1` and amplification above two after 60 steps at `C=1.01`. |
| Core separated errors and cost | For space, time error must stay below 10% of space error. For time, compare actual time updates at fixed `N=64` to the exact-in-time solution of the same spatial difference operator. Fine-pair orders must be within 0.15 of their expected limits. At `C=0.5`, both methods must meet absolute L² ≤ 0.008 in the declared doubling search. |
| Deep | Backtrace cell faces using independent RK4 and integrate initial mass analytically between the footpoints. The RK4 refinement change (≤ `5e-9`) and group characteristic reference difference (≤ `2e-6`) must both be below 10% of baseline L∞ error. Require nonnegative density, mass conservation and fine-pair L¹ orders within 0.2 of one. Also test the positive-speed face-flux bound and one full variable-speed travel period. |
| Open | Test six convex Godunov flux values to `1e-14` and require initial cell averages within `2e-12` of the independent entropy reference. Require mass, initial range, TV and quadratic entropy within `1e-11` of their bounds at the outputs. Require falling L¹, final Godunov L¹ < 0.01, and final pre-shock order in (0.75, 1.2). The 16× MUSCL reference must improve on 8×, whose error must be < 5% of Godunov L¹. Both shock estimates must lie within one coarse cell of the exact position. |
| MENO smoke and archive | Separate training/validation/test paths, compare synthetic Core targets to independent shifts within `1e-7`, and recalculate final errors and aggregation from the CPU run's held-out predictions. Check archived inputs and any recomputable table values separately. |

In the Core CFL experiment, a growing Nyquist wave inside the limit would contradict the discrete Fourier stability claim. Growth in the two above-limit cases is the intended result. The pulse's Lax–Wendroff overshoot tests fidelity at an interior Courant number. For Deep and Open, positivity, mass and entropy tests match their conservative flux formulations. The test code sets the thresholds. The Deep weighted flux invariant was added after a preliminary run from the solver's convex face-flux update, with the original numerical tolerances kept.

## Fresh numerical results

| Entry | Status | Observation |
| --- | --- | --- |
| `python -B -m unittest discover -s advection_meno/tests -v` | Pass | 18 tests passed, including the synthetic-tensor checkpoint/resume test. |
| `python -B algorithm_section/run_all.py` | Pass | Clean scratch run set `complete=true`. All eight numerical CSVs (22,550 rows) matched the tracked snapshot at absolute tolerance `2e-12` or relative tolerance `1e-10`. The largest absolute delta was `4.53e-12` in the Core error table. Both LaTeX tables matched as text, all three archived input CSVs matched byte for byte, and all nine figures regenerated in both formats. All nine PNGs decoded and were previewed. [Comparison CSV](results/stock_reproduction.csv) |
| `python -B test/validate_periodic.py` | Pass | 67 Core/Deep evidence rows, including both expected instability cases. [Core and Deep CSV](results/periodic_validation.csv) |
| `python -B test/validate_refinement.py --out <scratch>` | Pass | 20 isolated-refinement and nine cost-search rows. [Refinement CSV](results/separated_core.csv) and [cost CSV](results/matched_accuracy.csv) |
| `python -B test/validate_open.py` | Pass | Six hand-calculated convex flux values and eight grid/time pairs. [Open CSV](results/open_validation.csv) |

**Core.** Independent Fourier integration and periodic interval overlaps gave a maximum signed whole-step shift L∞ error of `7.11e-15`. The shifted square pulse crossed the seam. At `N=64`, a run requested nominal `|C|=1` up to `T=0.20703125` and used a final `|C|=0.25` step. The result matched the hand-stencil update exactly and had pulse L∞ error 0.125 against exact translation. At interior `C=0.5`, `T=0.15625` and `N=512`, the smooth L² errors were `1.460e-3` (upwind) and `2.308e-5` (Lax–Wendroff), with fine-pair orders 0.986 and 1.999. The peak-to-peak changes were `-4.53e-3` and `-3.09e-6`, and the first-harmonic displacements were approximately zero and `-2.94e-6` periods.

At the same interior Courant number and resolution, the pulse L¹ errors were 0.01785 and 0.01271, while L∞ remained 0.4374 and 0.5172 around the discontinuities. Upwind stayed in [0, 1] with TV 2 and a total 0.1–0.9 transition width of 0.0664. Lax–Wendroff reached approximately [−0.213, 1.213] and TV 3.544. Across the Core/Deep suite the largest absolute mass drift was `1.11e-16`. In the Core high-mode probe the 60-step amplitudes at `C=0.99, 1, 1.01` were 0.29755, 1, 3.28103 for upwind and 0.08744, 1, 10.6417 for Lax–Wendroff.

**Separated refinements.** The common input is the cell average of `1 + 0.35 cos(6πx + 0.3)` and the final time is 0.25. For space, advance through the production stencil with `C=1/64` at `N=64,128,256,512`. The time contribution measured against the analytic semidiscrete solution was at most 1.50% of the spatial contribution. Fine-pair spatial orders were 0.938 (upwind) and 1.999 (Lax–Wendroff). For time, hold `N=64` and increase steps from 128 to 4,096 by doubling. Using the exact-in-time discrete operator removes the pure spatial error from the temporal comparison. Fine-pair orders were 1.002 and 1.001. At fixed grid Lax–Wendroff's second-derivative term differs from the square of the centred first derivative. Its first-order temporal limit on that grid is consistent with second-order coupled refinement at fixed Courant number.

**Matched target.** Same mode and final time, fixed `C=0.5`, first doubled grid with absolute L² ≤ 0.008. Timing covers stencil integration after one warm-up and reports the median of seven runs. Cell updates are the number of cells times the number of steps.

| Method | First passing grid | Steps | L² | Cell updates | Median time |
| --- | ---: | ---: | ---: | ---: | ---: |
| Upwind | 1,024 | 512 | 0.005309 | 524,288 | 7.64 ms |
| Lax–Wendroff | 128 | 64 | 0.003154 | 8,192 | 1.81 ms |

The comparison applies to this smooth profile, target and search grid. Timings depend on the machine.

**Deep.** At `N=512`, baseline L¹ against independent RK4 characteristics was 0.004349 at `t=0.25` and 0.016014 at `t=0.5`. Fine-pair orders were 0.984 and 0.960. Across the tested grids and times the largest group-map discrepancy was `4.48e-8` in L∞ and the largest RK4 step-halving change was `1.40e-10`. The reference recovered the initial field after the travel period `2/sqrt(3)` with L∞ error `4.69e-12`. The weighted face-flux bound passed.

**Open.** The entropy reference translates into the frame moving at speed 2, inverts the incoming characteristic branch on the symmetry half-period, and differences a continuous Hamilton–Jacobi primitive at the cell edges. At `N=640`, Godunov L¹ against that reference was 0.004356 at `t=0.25` and 0.004933 at `t=0.45`. The pre-shock fine-pair order was 0.958. The post-shock L∞ was 0.3483. Godunov and restricted 16× MUSCL estimated the shock within `7.813e-4` of `x=0.4` at `t=0.45`, which is half a cell. The 16× reference L¹ errors at these two times were `4.83e-7` and `5.55e-7`. The largest Godunov mass discrepancy was `2.22e-16`, and TV and quadratic entropy decreased at the recorded snapshots.

## MENO run and archive

- **Fresh CPU smoke run passed.** Ran the stock `prepare` and `check` subcommands with `pipeline_check.json`, then the stock `run` subcommand with `--device cpu --no-plots`. The check ran forward and backward with zero optimizer steps. The run trained from epoch zero for two epochs each at seeds 17, 42 and 2026 on a 32-cell grid and tested at 0, 0.05 and 0.1. Each seed selected epoch 2 using validation loss and exported 27 held-out snapshots across the smooth, high-frequency and square splits.
- **Fresh independent check passed.** Data checks covered 18 trajectories across the five splits, disjoint trajectory keys and initial arrays, and file hashes. Exact Core label L∞ discrepancy was `5.95e-8`. On-grid prediction error at the initial time was zero. The independent relative L² and absolute mass drift calculations matched per-seed and aggregate reports for all 18 group/scope combinations at tolerance `1e-12`. Fresh smooth final mean relative L² was 0.1138, 0.2457 and 0.2504 for Core, Deep and Open. The largest final group mean absolute mass drift was `4.94e-4`. This configuration tests the pipeline on one held-out trajectory per problem and family. [Fresh CPU smoke CSV](results/meno_smoke_2026-12-02.csv)
- **Archive audit passed.** Checked 12 joint-experiment, three rollout mass and 30 PDEBench aggregate rows, five published percentage rows and 10,000 unique documented PDEBench split IDs (8,000/1,000/1,000). The archive reports PDEBench final relative L² of 5.07% ± 0.38% and positive-time mean of 5.44% ± 0.14%. Archived joint square final relative L² means were 0.9910, 0.8842 and 1.0826 for Core, Deep and Open. The archived Deep rollout reports relative L² of 0.7605 ± 0.1136 and absolute mass drift of 0.35845 ± 0.05063.
- **Uncovered in fresh execution.** Full GPU joint training, the long-horizon learned rollout, PDEBench shard ingestion and PDEBench GPU training/testing. The tracked aggregate tables permit checks of schema, reported arithmetic and split indices. They omit formal-run predictions and checkpoints needed for independent recomputation of all archive statistics.

## Reproduced defects

Run the following in Python from `project3/` after the editable installation.

```python
from periodic_meno.metrics import metrics
from periodic_meno.references import core_baseline, deep_baseline

spec = dict(family="smooth", speed=1.0, alpha=0.5, mean=1.0,
            k=[1], cos=[0.0], sin=[0.5], phase=0.0)
for solver in (lambda times: core_baseline(spec, 64, times, "upwind"),
               lambda times: deep_baseline(spec, 64, times)):
    states = solver([0.25, 0.125])
    correct = solver([0.125])[0]
    print(max(abs(states[1] - states[0])), max(abs(states[1] - correct)))

for target, initial in (([1.0, float("nan")], [1.0, 1.0]),
                        ([1.0, 1.0], [1.0, float("nan")])):
    result = metrics([1.0, 1.0], target, initial)
    print(result["L1"], result["mass_abs"])
```

1. **Fail, descending output times.** Core and Deep both return the 0.25 state in the second row labelled 0.125. The duplicate-row L∞ difference is zero. Against a standalone 0.125 run the wrong row differs by 0.371640 (Core) or 1.262040 (Deep) in L∞. The published driver uses ordered times. Reject decreasing output times as the Open solver does.
2. **Fail, nonfinite diagnostic inputs.** The first metrics call yields `nan 0.0` and the second `0.0 nan`, although the helper's error message promises finite inputs. A corrupt target or initial vector can contaminate reported quantities without raising an exception. All recorded validation comparisons used finite data. Apply matching-shape and finiteness checks to the prediction, reference and initial vectors before evaluating diagnostics.
