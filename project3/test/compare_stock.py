"""Compare the normal algorithm driver rerun with the tracked algorithm evidence."""

import argparse
import csv
import json
import math
from pathlib import Path


ABS_TOL = 2e-12
REL_TOL = 1e-10
BASELINE = Path(__file__).resolve().parents[1] / "algorithm_section"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def numeric_difference(expected, actual):
    if expected == actual:
        return 0.0
    try:
        old, new = float(expected), float(actual)
    except ValueError:
        raise AssertionError(f"{expected!r} != {actual!r}") from None
    assert math.isfinite(old) and math.isfinite(new)
    assert math.isclose(old, new, abs_tol=ABS_TOL, rel_tol=REL_TOL), (old, new)
    return abs(old - new)


def compare_csv(expected, actual):
    with expected.open(newline="", encoding="utf-8") as left, actual.open(newline="", encoding="utf-8") as right:
        old, new = csv.reader(left), csv.reader(right)
        assert next(old) == next(new), f"header mismatch in {expected.name}"
        rows, largest = 0, 0.0
        for rows, (old_row, new_row) in enumerate(zip(old, new, strict=True), 1):
            try:
                differences = [numeric_difference(x, y) for x, y in zip(old_row, new_row, strict=True)]
            except (ValueError, AssertionError) as exc:
                raise AssertionError(f"{expected.name} CSV data row {rows}: {exc}") from exc
            largest = max(largest, *differences)
    return rows, largest


def compare(rerun, full=False):
    if rerun.resolve() == BASELINE.resolve():
        raise ValueError("Use a separate copy for the rerun")
    with (rerun / "results" / "run_status.json").open(encoding="utf-8") as stream:
        status = json.load(stream)
    assert status["complete"] is True, status
    expected_csv = {path.name for path in (BASELINE / "results").glob("*.csv")}
    fresh_csv = {path.name for path in (rerun / "results").glob("*.csv")}
    tables = ["core_final.tex", "meno.tex"]
    if full:
        tables.append("paper_baselines.tex")
    else:
        for names in (expected_csv, fresh_csv):
            names.discard("paper_baseline_comparison.csv")
    assert len(expected_csv) == (9 if full else 8), expected_csv
    assert expected_csv == fresh_csv, (expected_csv, fresh_csv)
    evidence = []
    for name in sorted(expected_csv):
        relative = Path("results", name)
        count, largest = compare_csv(BASELINE / relative, rerun / relative)
        evidence.append((relative.as_posix(), count, largest, "CSV tolerance"))
    for name in tables:
        relative = Path("tables", name)
        assert (BASELINE / relative).read_text(encoding="utf-8") == (rerun / relative).read_text(encoding="utf-8")
        evidence.append((relative.as_posix(), 1, "", "text match"))
    for expected in sorted((BASELINE / "input").rglob("*" if full else "*.csv")):
        if not expected.is_file():
            continue
        relative = expected.relative_to(BASELINE)
        assert expected.read_bytes() == (rerun / relative).read_bytes()
        evidence.append((relative.as_posix(), 1, "", "archived input byte match"))
    for suffix, signature in ((".png", PNG_SIGNATURE), (".pdf", b"%PDF-")):
        expected = {path.name for path in (BASELINE / "figures").glob(f"fig*{suffix}")}
        fresh = {path.name for path in (rerun / "figures").glob(f"fig*{suffix}")}
        assert len(expected) == 9 and expected == fresh, (expected, fresh)
        for name in fresh:
            file = rerun / "figures" / name
            with file.open("rb") as stream:
                assert stream.read(len(signature)) == signature and file.stat().st_size > 1024, file
        evidence.append((f"figures/*{suffix}", len(fresh), "", "generated format and filename"))
    if full:
        report = rerun.parent / "Report"
        original = BASELINE.parent / "Report"
        for name in tables + ["fitted_orders.tex"]:
            relative = Path("tables", name)
            assert (report / relative).read_text(encoding="utf-8") == (
                original / relative).read_text(encoding="utf-8"), relative
            evidence.append((f"Report/{relative.as_posix()}", 1, "", "text match"))
        names = {p.name for p in (original / "figures").glob("fig*.pdf")}
        assert len(names) == 11 and names == {p.name for p in (report / "figures").glob("fig*.pdf")}
        for name in names:
            path = report / "figures" / name
            assert path.read_bytes().startswith(b"%PDF-") and path.stat().st_size > 1024, path
            source = rerun / "figures" / name
            if source.exists():
                assert source.read_bytes() == path.read_bytes(), name
        evidence.append(("Report/figures/*.pdf", len(names), "", "PDF format and shared copies"))
        for name in ("core_errors", "core_pulse_history", "separated_core", "mass_drift", "fitted_orders"):
            relative = Path("support", f"{name}.csv")
            count, largest = compare_csv(original / relative, report / relative)
            evidence.append((f"Report/{relative.as_posix()}", count, largest, "CSV tolerance"))
    return status, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rerun", type=Path, help="algorithm_section directory from a separate driver rerun")
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--full", action="store_true", help="also verify paper baselines and report outputs")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to enable comparisons.")
    status, evidence = compare(args.rerun, args.full)
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("artifact", "rows_or_files", "max_abs_numeric_delta", "check"))
        writer.writerows(evidence)
    print(f"Stock results reproduced with Python {status['python']} and NumPy {status['numpy']}.")


if __name__ == "__main__":
    main()
