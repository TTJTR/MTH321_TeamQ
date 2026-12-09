"""Rebuild the paper-baseline comparison from the archived aggregate results."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from statistics import mean, stdev


ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "input" / "paper_baselines"


def read(name):
    return json.loads((INPUT / f"{name}.json").read_text(encoding="utf-8"))


def compare(left, right):
    if left["data_fingerprint"] != right["data_fingerprint"] or left["seeds"] != right["seeds"]:
        raise ValueError("Comparisons require the same data fingerprint and seed order")
    if left["groups"].keys() != right["groups"].keys():
        raise ValueError("The runs must share the same evaluation groups")


def relative_error(report, group):
    entry = report["groups"][group]["relative_L2"]
    values = entry["seed_values"]
    if (len(values) != len(report["seeds"]) or len(values) != entry["seeds"]
            or not math.isclose(mean(values), entry["mean"], abs_tol=1e-12)
            or not math.isclose(stdev(values), entry["std"], abs_tol=1e-12)):
        raise ValueError(f"Malformed seed statistics for {group}")
    return entry["mean"] * 100, entry["std"] * 100


def latex_table(headers, rows, caption):
    end_row = r" \\"
    return "\n".join([
        r"\begin{table}[htbp]", r"\centering", rf"\caption{{{caption}}}",
        r"\begin{tabular}{lrr}", r"\toprule", " & ".join(headers) + end_row,
        r"\midrule", *(" & ".join(row) + end_row for row in rows),
        r"\bottomrule", r"\end{tabular}", r"\end{table}", "",
    ])


def format_seed_stats(values):
    average, deviation = values
    return rf"\({average:.2f}\pm{deviation:.2f}\)"


def main():
    joint_meno, mionet = read("joint_meno"), read("joint_mfe_mionet")
    pdebench_meno, fno = read("pdebench_meno"), read("pdebench_fno")
    shift = read("pdebench_fourier_shift")
    compare(joint_meno, mionet)
    compare(pdebench_meno, fno)
    if shift["data_fingerprint"] != pdebench_meno["data_fingerprint"]:
        raise ValueError("Fourier shift must use the same PDEBench test split")

    rows, joint_table = [], []
    for split in ("test", "test_highfreq", "test_square", "rollout"):
        for case in ("core", "deep", "open"):
            group = f"{split}/{case}/final"
            meno_values, mionet_values = (relative_error(run, group) for run in (joint_meno, mionet))
            rows.extend((("joint", group, "Periodic MENO", *meno_values, len(joint_meno["seeds"])),
                         ("joint", group, "Periodic MFE-MIONet", *mionet_values, len(mionet["seeds"]))))
            if split == "test":
                joint_table.append((case.title(), format_seed_stats(meno_values), format_seed_stats(mionet_values)))

    bench_table = []
    for method, report in (("Periodic MENO", pdebench_meno), ("FNO-1D", fno), ("Fourier shift", None)):
        table_cells = [method]
        for scope in ("final", "time_average"):
            group = f"test/core/{scope}"
            if report is None:
                error = shift["methods"]["fourier_shift"][group]["relative_L2"]["mean"] * 100
                rows.append(("pdebench", group, method, error, None, None))
                table_cells.append(f"{error:.3f}")
            else:
                values = relative_error(report, group)
                rows.append(("pdebench", group, method, *values, len(report["seeds"])))
                table_cells.append(format_seed_stats(values))
        bench_table.append(table_cells)

    with (ROOT / "results" / "paper_baseline_comparison.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("experiment", "group", "method", "relative_L2_mean_pct", "seed_sd_pp", "seed_count"))
        writer.writerows(rows)

    joint = latex_table(("Problem", "Periodic MENO", "Periodic MFE-MIONet"), joint_table,
                        r"Relative \(L^2\) error (\%) at \(t=1\) on 200 smooth test trajectories per problem. Mean and sample standard deviation across three seeds.")
    benchmark = latex_table(("Method", r"Final at \(t=2\)", "Mean over 20 positive times"), bench_table,
                            r"Relative \(L^2\) error (\%) on the same 1,000 PDEBench test trajectories. Learned models give the mean and sample standard deviation across three seeds.")
    (ROOT / "tables" / "paper_baselines.tex").write_text(joint + "\n" + benchmark, encoding="utf-8")


if __name__ == "__main__":
    main()
