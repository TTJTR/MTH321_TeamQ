# MTH321 Project 3 — Team Q · Periodic advection

We study how well upwind and Lax–Wendroff transport smooth and discontinuous
cell averages around a periodic domain. The extensions cover conservative
variable-speed transport (Deep), nonlinear transport (Open), and supervised
operator learning with Periodic MENO.

## Quick start

Extract the code archive and open a terminal inside `project3/`. A clone of the
[repository](https://github.com/TTJTR/MTH321_TeamQ/tree/main/project3) works too.
Use a fresh Python 3.10 environment in a writable directory. For example, with Conda

```bash
conda create -n teamq-p3 python=3.10 pip -y
conda activate teamq-p3
python -m pip install -r requirements.txt
```

**Run the tests** with one command.

```bash
python code/run_all.py --test
```

This runs 24 unit tests, independent Core, Deep and Open checks, a matched-accuracy
cost comparison, and checks of archived MENO statistics and the PDEBench split.
The independent checks write to a temporary directory.

**Rebuild the reported figures and tables** with one command.

```bash
python code/run_all.py
```

The driver starts with empty output directories, runs the CPU solvers and
refinement study, validates the paper-baseline summaries and generates all
plots. It checks the generated files before replacing the corresponding outputs.
Use a fresh copy to retain the original evidence for comparison.

| Output | Where to look |
| --- | --- |
| All 11 figure PDFs in the team report | [Report/figures](Report/figures/) |
| Four LaTeX files including both paper-baseline tables | [Report/tables](Report/tables/) |
| Refinement fits, cost measurements and mass diagnostics | [Report/support](Report/support/) |
| Eight numerical CSVs, a 30-row model comparison and run status | [algorithm_section/results](algorithm_section/results/) |
| Nine shared figures in PNG and PDF | [algorithm_section/figures](algorithm_section/figures/) |

The printed figure order differs from the file numbering. See the
[figure index](Report/README.md#figure-index). The command leaves the signed
report and presentation PDFs untouched. For just the two report diagnostics
from bundled CSVs, run `python code/run_all.py --report-only`.

## What the evidence covers

- The numerical studies rerun locally. The reference tests include signed
  exact shifts, high-frequency modes above the CFL limit, pulse transport,
  independent refinements and a post-shock check.
- The learned-model plots and tables use [archived inputs](algorithm_section/input/).
  The CPU command needs neither GPU training nor raw PDEBench downloads.
  [Training instructions](advection_meno/README.md) describe the optional GPU runs.
- The [validation record](test/VALIDATION_RUN_2026-12-02.md) and signed report
  describe an earlier 18-test version. The current code rejects out-of-order
  output times and invalid diagnostic arrays. Six [regression tests](advection_meno/tests/test_regression.py)
  cover these cases, CFL inputs and the periodic boundary interface.

## Further reading

- [Environment and reproducibility](ENVIRONMENT.md)
- [Algorithm guide](algorithm_section/README.md) and [standalone report](algorithm_section/Algorithm.pdf)
- [Independent checks and comparison procedure](test/README.md)
- [Model provenance](advection_meno/UPSTREAM.md)

AI assistance supported implementation, verification, plotting and drafting.
The team report contains the AI Transparency Log and individual contribution statements.
