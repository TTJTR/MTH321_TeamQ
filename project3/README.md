# MTH321 Project 3 — Periodic Advection

This directory contains Team Q's algorithm section for Problem 3. It covers
constant-speed periodic advection (Core), variable-speed conservative transport
(Deep), nonlinear scalar transport (Open), and a one-dimensional adaptation of
the MENO neural operator.

## Method and individual contribution

- [Method, appendices and individual contribution](report/MTH321_Project3_Method.pdf)
  is the current 24-page method packet. Appendix C is Meichen Ding's individual
  contribution statement.
- [Method LaTeX source](report/MTH321_Project3_Method.tex) and the
  [requirements audit](report/METHOD_REQUIREMENTS_AUDIT.md).
- [Standalone individual contribution statement](ics/MeichendingICS.pdf)
  ([LaTeX source](ics/MeichendingICS.tex)).

This method packet is not the assembled team report: Results, Interpretation,
the team AI claim log, Conclusion and the other four ICSs still belong to the
surrounding report.

## Report and evidence

- [Algorithm report](algorithm_section/Algorithm.pdf) includes the derivations,
  numerical checks, and nine figures.
- [Algorithm guide](algorithm_section/README.md) maps the figures and tables to
  their source data and gives the LaTeX build commands.
- [Paper-baseline comparison CSV](algorithm_section/results/paper_baseline_comparison.csv)
  covers Periodic MFE-MIONet, FNO-1D, MENO and the classical Fourier shift.
  The [archived aggregates and data manifests](algorithm_section/input/paper_baselines/)
  include individual seed means and dataset fingerprints.
- [Algorithm LaTeX](algorithm_section/algorithm_section.tex) and
  [appendix figures](algorithm_section/additional_figures_section.tex) can be
  included in the team report.
- [Model and experiments](advection_meno/README.md) documents the synthetic
  three-problem experiment and the public PDEBench benchmark.
- [Model provenance](advection_meno/UPSTREAM.md) identifies the MENO paper and
  the authors’ reference implementation.

## Reproduce the numerical results

From this directory in the course environment:

```bash
conda activate dl
python -m pip install -e ./advection_meno
python -B algorithm_section/run_all.py
python -B algorithm_section/paper_baseline_tables.py
python -B -m unittest discover -s advection_meno/tests -v
```

The numerical experiments run on CPU. The driver regenerates CSV tables and all
nine figures. The MENO figures read archived aggregates for the synthetic
joint experiment and PDEBench. To download the public benchmark mirror and
rerun the four learned models on a GPU, use the commands in the algorithm guide.

AI assistance was used for code, verification, plotting and drafting the
algorithm section. The experiment sources and definitions are in the linked
documentation.
