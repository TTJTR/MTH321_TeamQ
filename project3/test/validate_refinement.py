"""Check separated Core errors and measure the cost to reach one accuracy target."""

import argparse
import csv
import math
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from periodic_meno.references import core_step


FINAL_TIME = 0.25
MODE = 3
METHODS = ("upwind", "lax_wendroff")
ACCURACY_TARGET = 0.008
TIMING_REPEATS = 7


def mode_on_cells(n):
    """Analytically averaged exp(i (2*pi*k*x + phase)) on centered cells."""
    phase = 2 * np.pi * MODE * np.arange(n) / n + 0.3
    return np.sinc(MODE / n) * np.exp(1j * phase)


def l2(left, right):
    return float(np.sqrt(np.mean((left - right) ** 2)))


def advance(initial, n, steps, method):
    courant = FINAL_TIME * n / steps
    state = initial
    for _ in range(steps):
        state = core_step(state, courant, method)
    return state


def references(n, method):
    wave = mode_on_cells(n)
    theta = 2 * np.pi * MODE / n
    # Fourier response of the fixed-grid spatial difference operator only.
    generator = -1j * n * np.sin(theta)
    if method == "upwind":
        generator -= 2 * n * np.sin(theta / 2) ** 2
    initial = 1 + 0.35 * wave.real
    pde = 1 + 0.35 * (wave * np.exp(-2j * np.pi * MODE * FINAL_TIME)).real
    semidiscrete = 1 + 0.35 * (wave * np.exp(generator * FINAL_TIME)).real
    return initial, pde, semidiscrete


def refinement(method):
    rows = []
    for study, levels in (("space", (64, 128, 256, 512)), ("time", (128, 256, 512, 1024, 2048, 4096))):
        previous = None
        for level in levels:
            n, steps = (level, 16 * level) if study == "space" else (64, level)
            initial, pde, semidiscrete = references(n, method)
            numerical = advance(initial, n, steps, method)
            spatial = l2(semidiscrete, pde)
            temporal = l2(numerical, semidiscrete)
            error = spatial if study == "space" else temporal
            order = "" if previous is None else math.log2(previous / error)
            rows.append(
                dict(study=study, method=method, N=n, h=1 / n, steps=steps,
                     dt=FINAL_TIME / steps, C=FINAL_TIME * n / steps,
                     space_L2=spatial, time_L2=temporal, full_L2=l2(numerical, pde),
                     order=order, time_space_ratio=temporal / spatial)
            )
            if study == "space":
                assert temporal < 0.1 * spatial, rows[-1]
            previous = error
        expected = 2 if study == "space" and method == "lax_wendroff" else 1
        assert abs(order - expected) < 0.15, rows[-1]
    return rows


def cost_at_target(method):
    rows = []
    for n in (32, 64, 128, 256, 512, 1024, 2048):
        steps = n // 2
        initial, pde, _ = references(n, method)
        # Warm the normal update path. Time only the integration at each grid.
        result = advance(initial, n, steps, method)
        error = l2(result, pde)
        passed = error <= ACCURACY_TARGET
        elapsed = []
        if passed:
            for _ in range(TIMING_REPEATS):
                start = perf_counter()
                advance(initial, n, steps, method)
                elapsed.append(perf_counter() - start)
        rows.append(
            dict(method=method, N=n, steps=steps, C=0.5, L2=error,
                 target_L2=ACCURACY_TARGET, meets_target=passed, cell_updates=n * steps,
                 median_seconds=median(elapsed) if elapsed else "", timed_runs=len(elapsed))
        )
        if passed:
            break
    assert rows[-1]["meets_target"], f"{method} did not reach the target on the tested grids"
    assert len(rows) > 1, f"extend the {method} grid search below N=32"
    return rows


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="directory for the two CSV files")
    args = parser.parse_args()
    separated = [row for method in METHODS for row in refinement(method)]
    cost = [row for method in METHODS for row in cost_at_target(method)]
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "separated_core.csv", separated)
    write_csv(args.out / "matched_accuracy.csv", cost)
    for row in cost:
        if row["meets_target"]:
            print(f'{row["method"]}: N={row["N"]}, L2={row["L2"]:.6g}, '
                  f'{row["cell_updates"]:,} cell updates, median {row["median_seconds"]:.6g} s')


if __name__ == "__main__":
    main()
