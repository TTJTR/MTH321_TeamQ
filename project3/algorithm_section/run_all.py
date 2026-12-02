"""Reproduce the periodic transport numerical experiments and evidence plots."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "advection_meno"))

from periodic_meno.metrics import metrics, write_rows
from periodic_meno.references import (
    burgers_reference, cell_averages, characteristic_reference, core_step, deep_baseline,
)

RESULTS = ROOT / "results"
METHODS = ("upwind", "lax_wendroff")
GRIDS = (100, 200, 400, 800, 1600)
SQUARE = dict(family="square", speed=1., start=0.12, width=0.31, height=1.)
SINE = dict(family="smooth", speed=1., mean=1., k=[1], cos=[0.], sin=[0.5], phase=0.)
GAUSS_X, GAUSS_W = np.polynomial.legendre.leggauss(12)


def core_exact(profile, grid, time):
    if profile == "square":
        return characteristic_reference(dict(SQUARE, alpha=0.), grid, [time])[0]
    x = np.arange(grid)[:, None] / grid - time + GAUSS_X / (2 * grid) - 0.2
    return np.exp(-10 * (1 - np.cos(2 * np.pi * x))) @ (GAUSS_W / 2)


def advance(initial, courant, steps, method):
    u = initial.copy()
    for _ in range(steps):
        u = core_step(u, courant, method)
    return u


def gain(method, courant, theta):
    if method == "upwind":
        return 1 - abs(courant) + abs(courant) * np.exp(-1j * np.sign(courant) * theta)
    return 1 - courant**2 * (1 - np.cos(theta)) - 1j * courant * np.sin(theta)


def period_difference(delta):
    return (delta + 0.5) % 1 - 0.5


def core_diagnostics(u, truth, initial, profile, time):
    report = metrics(u, truth, initial)
    z = np.fft.rfft(u)[1]
    exact_z = np.fft.rfft(truth)[1]
    report.update(
        mass=float(u.mean()), reference_mass=float(truth.mean()),
        reference_TV=float(np.abs(truth - np.roll(truth, 1)).sum()),
        phase_displacement=-float(np.angle(z / exact_z)) / (2 * np.pi),
        amplitude_change=float(np.ptp(u) - np.ptp(truth)),
    )
    if profile == "square":
        x = np.arange(len(u)) / len(u)
        transition = (u > 0.1) & (u < 0.9)
        for name, location in (("rise", SQUARE["start"]), ("fall", SQUARE["start"] + SQUARE["width"])):
            near = np.abs(period_difference(x - location - time)) < SQUARE["width"] / 2
            count = int(np.count_nonzero(near & transition))
            report[f"{name}_transition_cells"] = count
            report[f"{name}_transition_width"] = count / len(u)
    return report


def core_study():
    rows, profiles, checks = [], [], []
    t_end, cfl = 0.25, 0.5
    for profile in ("smooth", "square"):
        for method in METHODS:
            previous = None
            for grid in GRIDS:
                steps = round(t_end * grid / cfl)
                assert steps * cfl / grid == t_end
                x = np.arange(grid) / grid
                initial, truth = (core_exact(profile, grid, t) for t in (0., t_end))
                u = advance(initial, cfl, steps, method)
                if grid == GRIDS[0]:
                    profiles.extend(dict(profile=profile, method=method, x=xx, initial=v,
                                         reference=y, prediction=p)
                                    for xx, v, y, p in zip(x, initial, truth, u))
                measure = core_diagnostics(u, truth, initial, profile, t_end)
                row = dict(profile=profile, method=method, N=grid, h=1/grid, dt=cfl/grid, C=cfl,
                           steps=steps, time=t_end, **measure)
                if previous is not None:
                    row.update({f"order_{key}": np.log2(previous[key] / row[key])
                                for key in ("L1", "L2", "Linf")})
                rows.append(row)
                previous = row
    for profile in ("smooth", "square"):
        for method in METHODS:
            for sign in (-1, 1):
                n, steps = 100, 25
                u0 = core_exact(profile, n, 0.)
                actual = advance(u0, float(sign), steps, method)
                exact = np.roll(u0, sign * steps)
                error = float(np.max(np.abs(actual - exact)))
                checks.append(dict(profile=profile, method=method, C=sign, N=n,
                                   steps=steps, Linf_shift_error=error))
                assert error < 1e-12
    assert max(row["mass_abs"] for row in rows) < 1e-12
    for method, low, high in (("upwind", 0.92, 1.07), ("lax_wendroff", 1.9, 2.1)):
        fine, = (row for row in rows if row["profile"] == "smooth" and row["method"] == method and row["N"] == GRIDS[-1])
        assert low < fine["order_L2"] < high
    for method in METHODS:
        pulse, = (row for row in rows if row["profile"] == "square" and row["method"] == method and row["N"] == GRIDS[-1])
        assert 0.1 < pulse["order_L1"] < 0.8
    write_rows(RESULTS / "core_errors.csv", rows)
    write_rows(RESULTS / "core_profiles.csv", profiles)
    write_rows(RESULTS / "core_exact_shift.csv", checks)


def pulse_history():
    """Record the exact and numerical pulse after every full update."""
    n, cfl, steps = 200, 0.5, 100
    x = np.arange(n) / n
    initial = core_exact("square", n, 0.)
    solutions = {method: initial.copy() for method in METHODS}
    rows = []
    for step in range(steps + 1):
        time = step * cfl / n
        truth = core_exact("square", n, time)
        rows.extend(dict(step=step, time=time, x=position, reference=truth[j],
                         **{method: solutions[method][j] for method in METHODS})
                    for j, position in enumerate(x))
        if step < steps:
            solutions = {method: core_step(u, cfl, method) for method, u in solutions.items()}
    for method, u in solutions.items():
        np.testing.assert_allclose(u, advance(initial, cfl, steps, method), atol=1e-14)
        assert abs(float(u.mean() - initial.mean())) < 1e-12
    write_rows(RESULTS / "core_pulse_history.csv", rows)


def separated_refinement():
    """Compare space-only and time-only errors for the actual stencil symbols."""
    rows = []
    t_end, k = 0.25, 3
    for method in METHODS:
        for experiment, levels in (("space", GRIDS), ("time", (64, 128, 256, 512, 1024))):
            previous = None
            for level in levels:
                grid = level if experiment == "space" else 128
                theta = 2 * np.pi * k / grid
                lam = grid * ((np.exp(-1j * theta) - 1) if method == "upwind" else -1j * np.sin(theta))
                semi = np.exp(t_end * lam)
                if experiment == "space":
                    scale = 1 / grid
                    error = abs(semi - np.exp(-2j * np.pi * k * t_end))
                    extra = dict(dt=0., C=0., steps=0)
                else:
                    scale = t_end / level
                    courant = grid * scale
                    error = abs(gain(method, courant, theta)**level - semi)
                    extra = dict(dt=scale, C=courant, steps=level)
                order = None if previous is None else np.log2(previous / error)
                rows.append(dict(experiment=experiment, method=method, N=grid, h=1/grid,
                                 scale=scale, mode=k, error=error, order=order, **extra))
                previous = error
            expected = 2 if experiment == "space" and method == "lax_wendroff" else 1
            assert abs(order - expected) < 0.2
    write_rows(RESULTS / "separated_refinement.csv", rows)


def stability_study():
    n, k, steps = 128, 48, 100
    theta = 2 * np.pi * k / n
    mode = np.exp(1j * theta * np.arange(n))
    rows = []
    for method in METHODS:
        for cfl in (0.5, 1., 1.05):
            u = mode.copy()
            G = gain(method, cfl, theta)
            for step in range(steps + 1):
                theory = abs(G)**step
                observed = abs(np.vdot(mode, u) / n)
                rows.append(dict(method=method, C=cfl, N=n, mode=k, step=step,
                                 observed=observed, theory=theory))
                assert np.isclose(observed, theory, rtol=1e-11, atol=3e-14)
                if step < steps:
                    u = core_step(u, cfl, method)
            assert observed > 1 if cfl > 1 else observed <= 1 + 1e-12
    write_rows(RESULTS / "core_stability.csv", rows)


def shock_position(u):
    right_edge = (np.argmin(np.roll(u, -1) - u) + 0.5) / len(u)
    return float(right_edge % 1)


def extension_studies():
    deep = dict(SINE, alpha=0.5, beta=0.)
    opened = dict(SINE, alpha=0., beta=1.)
    rows, profiles = [], []
    for name, spec, times in (("deep", deep, (0., 0.25, 0.5)),
                               ("open", opened, (0., 0.25, 0.45))):
        for n in (80, 160, 320, 640):
            if name == "deep":
                first = characteristic_reference(spec, n, times, 32768)
                target = characteristic_reference(spec, n, times, 65536)
                prediction = deep_baseline(spec, n, times)
            else:
                first = burgers_reference(spec, n, times, factor=8)
                target = burgers_reference(spec, n, times, factor=16)
                prediction = burgers_reference(spec, n, times, factor=1, second_order=False)
            np.testing.assert_allclose(target[0], cell_averages(spec, n), atol=1e-12)
            for index, t in enumerate(times[1:], 1):
                u, truth = prediction[index], target[index]
                values = metrics(u, truth, target[0])
                assert values["mass_abs"] < 1e-11
                row = dict(problem=name, N=n, h=1/n, time=t, **values,
                           reference_refinement_L1=float(np.mean(np.abs(first[index]-truth))))
                assert row["reference_refinement_L1"] < 0.2*row["L1"]
                if name == "open" and t > 1 / np.pi:
                    exact_shock = (0.5 + (1 + spec["beta"] * spec["mean"]) * t) % 1
                    row.update(shock_reference=exact_shock, shock_prediction=shock_position(u),
                               shock_fine=shock_position(truth),
                               shock_abs_error=abs(period_difference(shock_position(u)-exact_shock)))
                    assert abs(period_difference(shock_position(truth)-exact_shock)) <= 1/n
                rows.append(row)
                if n == 320:
                    profiles.extend(dict(problem=name, time=t, x=j/n, initial=v,
                                         reference=y, prediction=p)
                                    for j, (v, y, p) in enumerate(zip(target[0], truth, u)))
    write_rows(RESULTS / "extensions_errors.csv", rows)
    write_rows(RESULTS / "extensions_profiles.csv", profiles)


def main():
    RESULTS.mkdir(exist_ok=True)
    status = RESULTS / "run_status.json"
    status.write_text('{"complete": false}\n', encoding="utf-8")
    core_study()
    pulse_history()
    separated_refinement()
    stability_study()
    extension_studies()
    from make_figures import make_figures
    make_figures()
    status.write_text(json.dumps({"complete": True, "numpy": np.__version__,
                                  "python": sys.version.split()[0]}, indent=2) + "\n", encoding="utf-8")
    print("Verified and regenerated numerical results and figures.")


if __name__ == "__main__":
    main()
