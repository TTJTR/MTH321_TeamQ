# Reproduction environment

Run the [quick start](README.md#quick-start) inside `project3/`. The same
commands work in a virtual environment with Python and pip. The local
editable package path in [requirements.txt](requirements.txt) is relative
to this directory.

| Component | CPU verification environment |
| --- | --- |
| Python | 3.10.18 |
| NumPy | 2.2.6 |
| Matplotlib | 3.10.3, Agg backend |
| PyTorch | 2.7.1+cpu |
| OS | Windows |

The requirements pin the three direct package versions. PyTorch build tags
depend on the installation index. To select the CPU build on Windows or Linux,
install it before the other requirements in an activated environment.

```bash
python -m pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements.txt
```

The driver launches the current interpreter, imports the adjacent source tree
and uses one OpenMP, MKL and OpenBLAS thread per child process. Use standard
Python mode so assertions are enabled. The output directory must be writable.
No Git checkout, network access, TeX installation or GPU is needed after setup
for the two main commands. Close any output PDFs locked by a viewer before a rerun.

## Interpreting a rerun

Numerical studies use double precision. The cost study remeasures elapsed time,
so the median seconds in `Report/support/matched_accuracy.csv` can change.
The archived timing record remains in `test/results/`. Use the number of cell
updates for a hardware-independent comparison. The comparison script uses an
absolute tolerance of 2e-12 and a relative tolerance of 1e-10 for numerical
CSVs. PDF timestamps, font handling and plotting-library versions can affect
file hashes. Compare the rendered figures and their numerical sources.

## Optional workflows

- Report diagnostics alone require NumPy, Matplotlib and the four bundled
  support snapshots. Run `python code/run_all.py --report-only`.
- For TeX builds use [the report guide](Report/README.md) or the
  [standalone algorithm guide](algorithm_section/README.md).
- For GPU training use a separate CUDA-enabled PyTorch environment and follow
  [the model guide](advection_meno/README.md). The optional Parquet reader is
  needed only for preparing PDEBench. The formal data seed is 3212026 and the
  training seeds are 17, 42 and 2026. GPU kernels and library versions can
  affect training results even with the same seeds. The archived aggregates
  preserve the measurements used for the report.
