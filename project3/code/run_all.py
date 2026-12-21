"""Rebuild Project 3 figures and tables, or run its verification suite."""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
FIGURES = (
    "fig01_core_profiles", "fig02_core_refinement", "fig03_stability_and_separation",
    "fig04_extensions", "fig05_meno", "fig06_core_diagnostics", "fig07_pulse_history",
    "fig08_reference_checks", "fig09_meno_rollout",
)
EXTRA = ("fig10_core_mass_drift", "fig11_fitted_refinement")
TABLES = ("core_final", "meno", "paper_baselines")
RESULTS = (
    "core_errors", "core_exact_shift", "core_profiles", "core_pulse_history",
    "core_stability", "extensions_errors", "extensions_profiles", "separated_refinement",
    "paper_baseline_comparison",
)
SUPPORT = ("core_errors", "core_pulse_history", "separated_core", "matched_accuracy")


def run(*args):
    env = os.environ.copy()
    env.update(MPLBACKEND="Agg", PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=str(ROOT / "advection_meno"), OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    print("Running", *args, flush=True)
    subprocess.run([sys.executable, "-B", *args], cwd=ROOT, env=env, check=True)


def tests(tmp):
    run("-m", "unittest", "discover", "-s", "advection_meno/tests", "-v")
    run("test/validate_periodic.py", "--output", tmp / "periodic.csv")
    run("test/validate_refinement.py", "--out", tmp)
    run("test/validate_open.py", "--csv", tmp / "open.csv")
    run("test/verify_meno.py")


def check_file(path):
    if path.suffix in (".pdf", ".png"):
        magic = b"%PDF-" if path.suffix == ".pdf" else b"\x89PNG\r\n\x1a\n"
        with path.open("rb") as stream:
            valid = stream.read(len(magic)) == magic and path.stat().st_size > 1024
    elif path.suffix == ".tex":
        valid = r"\end{tabular}" in path.read_text(encoding="utf-8")
    elif path.suffix == ".json":
        valid = json.loads(path.read_text(encoding="utf-8"))["complete"] is True
    else:
        with path.open(encoding="utf-8", newline="") as stream:
            rows = sum(1 for _ in csv.DictReader(stream))
        valid = rows == 30 if path.stem == "paper_baseline_comparison" else rows > 0
    if not valid:
        raise ValueError(f"Invalid generated output: {path.name}")


def rebuild(tmp, report_only):
    # Start without any cached plots or tables. Only publish after all checks pass.
    alg = tmp / "algorithm_section"
    report = tmp / "Report"
    support = report / "support"
    for subdir in ("figures", "tables", "support"):
        (report / subdir).mkdir(parents=True)
    shutil.copyfile(ROOT / "Report/support/report_diagnostics.py", support / "report_diagnostics.py")
    outputs = []
    if report_only:
        for name in SUPPORT:
            shutil.copyfile(ROOT / "Report/support" / f"{name}.csv", support / f"{name}.csv")
    else:
        source = ROOT / "algorithm_section"
        shutil.copytree(source / "input", alg / "input")
        for script in ("run_all.py", "make_figures.py", "paper_baseline_tables.py"):
            shutil.copyfile(source / script, alg / script)
        run(alg / "run_all.py")
        run(alg / "paper_baseline_tables.py")
        run("test/validate_refinement.py", "--out", support)
        for name in ("core_errors", "core_pulse_history"):
            shutil.copyfile(alg / "results" / f"{name}.csv", support / f"{name}.csv")
        for rel in ([f"figures/{name}.pdf" for name in FIGURES] +
                    [f"tables/{name}.tex" for name in TABLES]):
            shutil.copyfile(alg / rel, report / rel)
            outputs.extend((alg / rel, report / rel))
        outputs.extend(alg / "figures" / f"{name}.png" for name in FIGURES)
        outputs.extend(alg / "results" / f"{name}.csv" for name in RESULTS)
        outputs.append(alg / "results/run_status.json")
        outputs.extend(support / f"{name}.csv" for name in SUPPORT)

    run(support / "report_diagnostics.py")
    outputs.extend(report / "figures" / f"{name}.pdf" for name in EXTRA)
    outputs.extend((report / "tables/fitted_orders.tex", support / "fitted_orders.csv",
                    support / "mass_drift.csv"))
    for path in outputs:
        check_file(path)
    for path in outputs:
        dest = ROOT / path.relative_to(tmp)
        dest.parent.mkdir(parents=True, exist_ok=True)
        path.replace(dest)
    print("Updated two diagnostics." if report_only else
          "Updated 11 report figures, 4 LaTeX files, numerical results and baseline comparisons.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--test", action="store_true", help="run tests without replacing evidence")
    mode.add_argument("--report-only", action="store_true", help="refresh diagnostics from snapshots")
    args = parser.parse_args()
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        parser.error("Disable Python optimisation so that validation assertions run.")
    with TemporaryDirectory(dir=ROOT, prefix=".reproduce-") as tmp:
        if args.test:
            tests(Path(tmp))
        else:
            rebuild(Path(tmp), args.report_only)


if __name__ == "__main__":
    main()
