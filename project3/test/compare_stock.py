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


def compare(rerun):
    with (rerun / "results" / "run_status.json").open(encoding="utf-8") as stream:
        status = json.load(stream)
    assert status["complete"] is True, status
    expected_csv = {path.name for path in (BASELINE / "results").glob("*.csv")}
    assert len(expected_csv) == 8, expected_csv
    assert expected_csv == {path.name for path in (rerun / "results").glob("*.csv")}
    evidence = []
    for name in sorted(expected_csv):
        relative = Path("results", name)
        count, largest = compare_csv(BASELINE / relative, rerun / relative)
        evidence.append((relative.as_posix(), count, largest, "CSV tolerance"))
    for name in ("core_final.tex", "meno.tex"):
        relative = Path("tables", name)
        assert (BASELINE / relative).read_text(encoding="utf-8") == (rerun / relative).read_text(encoding="utf-8")
        evidence.append((relative.as_posix(), 1, "", "text match"))
    for expected in sorted((BASELINE / "input").glob("*.csv")):
        relative = Path("input", expected.name)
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
    return status, evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rerun", type=Path, help="algorithm_section directory from a separate driver rerun")
    parser.add_argument("--csv", required=True, type=Path)
    args = parser.parse_args()
    status, evidence = compare(args.rerun)
    args.csv.parent.mkdir(parents=True, exist_ok=True)
    with args.csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("artifact", "rows_or_files", "max_abs_numeric_delta", "check"))
        writer.writerows(evidence)
    print(f"Stock results reproduced with Python {status['python']} and NumPy {status['numpy']}.")


if __name__ == "__main__":
    main()
