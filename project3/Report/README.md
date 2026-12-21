# Team Q · Report sources and figure index

The private submission includes the signed report, the five individual
contribution statements (ICS), signatures and the team AI Transparency Log.
The public repository contains working sources and reproducibility materials.
Use the private package for the complete signed submission. Keep signature
images and the signed PDF private.

## Figure index

The report numbers follow the order of appearance. The filenames retain the
original algorithm numbering to preserve the LaTeX references.

| Report figure | File in `figures/` | Evidence |
| --- | --- | --- |
| 1 | `fig01_core_profiles.pdf` | Smooth and square profiles against exact transport |
| 2 | `fig02_core_refinement.pdf` | Coupled refinement and error norms |
| 3 | `fig03_stability_and_separation.pdf` | Fourier stability and separated errors |
| 4 | `fig04_extensions.pdf` | Variable-speed and nonlinear transport |
| 5 | `fig05_meno.pdf` | Joint MENO and PDEBench results |
| 6 | `fig11_fitted_refinement.pdf` | Fitted error slopes |
| 7 | `fig06_core_diagnostics.pdf` | Phase, amplitude, total variation and overshoot |
| 8 | `fig07_pulse_history.pdf` | Pulse propagation and signed error |
| 9 | `fig10_core_mass_drift.pdf` | Mass drift across snapshots |
| 10 | `fig08_reference_checks.pdf` | Reference refinement and shock location |
| 11 | `fig09_meno_rollout.pdf` | Recursive prediction error and mass drift |

## Rebuild the evidence

From the parent `project3/` directory, run `python code/run_all.py` after
[setup](../README.md#quick-start). This refreshes all figure PDFs, the four
table files and the support CSVs. The numerical driver supplies
`core_errors.csv` and `core_pulse_history.csv`. The independent refinement
script supplies `separated_core.csv` and `matched_accuracy.csv`. The latter
includes new wall-clock measurements. The original timings remain in
[the historical test results](../test/results/).

For a quick redraw, `python code/run_all.py --report-only` uses those bundled
snapshots. It updates figures 6 and 9, `tables/fitted_orders.tex` and the
derived `support/fitted_orders.csv` and `support/mass_drift.csv`. The fitting
script uses log–log least squares. The numerical solvers do not run in this mode.

## Build a reading copy

The private package includes all figure PDFs and table inputs. From this
`Report/` directory, open `Method.tex` as the main file in Overleaf or run

```bash
latexmk -pdf Method.tex
```

If latexmk is unavailable, run pdflatex, BibTeX, then pdflatex twice.

```bash
pdflatex -interaction=nonstopmode -halt-on-error Method.tex
bibtex Method
pdflatex -interaction=nonstopmode -halt-on-error Method.tex
pdflatex -interaction=nonstopmode -halt-on-error Method.tex
```

The resulting `Method.pdf` is a local build. Keep the separately named
signed report as the submission copy. See the [algorithm guide](../algorithm_section/README.md)
for the standalone article and the [test guide](../test/README.md) for
the checks added after the validation record.
