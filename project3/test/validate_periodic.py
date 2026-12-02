"""Independent cell-average checks through Team Q's Core and Deep solvers."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from periodic_meno.references import (
    characteristic_reference,
    core_baseline,
    core_step,
    deep_baseline,
)


METHODS = ("upwind", "lax_wendroff")
GRIDS = (64, 128, 256, 512)
PULSE = dict(family="square", start=27 / 32, width=9 / 32, height=1.0)
SMOOTH = dict(
    family="smooth", mean=0.7, k=[1, 2, 3], cos=[0.25, 0.08, 0.0],
    sin=[0.15, 0.0, -0.06], phase=0.0,
)
DEEP = dict(
    family="smooth", speed=1.0, alpha=0.5, mean=1.0, k=[1],
    cos=[0.0], sin=[0.5], phase=0.0,
)
MASS_TOL = 1e-12
SHIFT_TOL = 2e-12


def cell_edges(n):
    return (np.arange(n + 1) - 0.5) / n


def translated_cell_averages(spec, n, time):
    """Integrate the shifted profile on cells centred at j/N."""
    displacement = spec["speed"] * time
    if spec["family"] == "square":
        start = (spec["start"] + displacement) % 1
        edges = cell_edges(n)
        lengths = np.zeros(n)
        for period in (-2, -1, 0, 1):
            left = start + period
            right = left + spec["width"]
            lengths += np.maximum(0.0, np.minimum(edges[1:], right) - np.maximum(edges[:-1], left))
        return spec["height"] * n * lengths

    k = np.array(spec["k"])
    angles = 2 * np.pi * (np.arange(n)[:, None] / n - displacement) * k
    modes = np.cos(angles) * spec["cos"] + np.sin(angles) * spec["sin"]
    return spec["mean"] + modes @ np.sinc(k / n)


def linf(prediction, reference):
    return float(np.max(np.abs(prediction - reference)))


def diagnostics(u, exact, initial):
    error = u - exact
    first_mode = np.exp(-2j * np.pi * np.arange(u.size) / u.size)
    mass_drift = float(np.mean(u) - np.mean(initial))
    assert abs(mass_drift) <= MASS_TOL, mass_drift
    return dict(
        L1=float(np.mean(np.abs(error))),
        L2=float(np.sqrt(np.mean(error**2))),
        Linf=linf(u, exact),
        mass=float(np.mean(u)),
        reference_mass=float(np.mean(exact)),
        mass_drift=mass_drift,
        periodic_TV=float(np.sum(np.abs(u - np.roll(u, 1)))),
        reference_TV=float(np.sum(np.abs(exact - np.roll(exact, 1)))),
        phase_shift=float(-np.angle(np.dot(first_mode, u) / np.dot(first_mode, exact)) / (2 * np.pi)),
        range_change=float(np.ptp(u) - np.ptp(exact)),
        minimum=float(np.min(u)),
        maximum=float(np.max(u)),
    )


def shift_checks():
    """Falsifiers are the wrong travel direction, lost wrap, and a missed final step."""
    n = 64
    rows = []
    for method in METHODS:
        for profile in (SMOOTH, PULSE):
            for speed in (-1.0, 1.0):
                spec = dict(profile, speed=speed)
                times = (0.0, 13 / 64, 1.0, 1 + 19 / 64)
                outputs = core_baseline(spec, n, times, method, cfl=1.0)
                initial = translated_cell_averages(spec, n, 0)
                for time, u in zip(times, outputs, strict=True):
                    exact = translated_cell_averages(spec, n, time)
                    values = diagnostics(u, exact, initial)
                    assert values["Linf"] <= SHIFT_TOL, (method, profile["family"], speed, time, values)
                    rows.append(dict(check="aligned_shift", method=method, profile=profile["family"],
                                     N=n, time=time, C=speed, limit_Linf=SHIFT_TOL, **values))

        # An output time between integer shifts requires a fractional stencil.
        # Compute that one update separately from the group time stepper.
        for speed in (-1.0, 1.0):
            spec = dict(PULSE, speed=speed)
            time = 13.25 / n
            previous = translated_cell_averages(spec, n, 13 / n)
            cells = np.arange(n)
            c = speed / 4
            if method == "upwind":
                hand_update = 0.75 * previous + 0.25 * previous[(cells - int(speed)) % n]
            else:
                hand_update = (
                    c * (c + 1) / 2 * previous[(cells - 1) % n]
                    + (1 - c**2) * previous
                    + c * (c - 1) / 2 * previous[(cells + 1) % n]
                )
            u = core_baseline(spec, n, [time], method, cfl=1.0)[0]
            update_residual = linf(u, hand_update)
            assert update_residual <= SHIFT_TOL, (method, speed, update_residual)
            exact = translated_cell_averages(spec, n, time)
            values = diagnostics(u, exact, translated_cell_averages(spec, n, 0))
            assert values["Linf"] > 0.02, (method, speed, values)
            rows.append(dict(check="shortened_shift", method=method, profile="square", N=n,
                             time=time, C=speed, final_C=c, comparison_Linf=update_residual,
                             limit_comparison_Linf=SHIFT_TOL, **values))
    return rows


def refinement_checks():
    """Falsifiers are incorrect smooth orders, mass drift, or unexpected pulse behaviour."""
    time = 5 / 32
    rows = []
    for method in METHODS:
        for profile in (SMOOTH, PULSE):
            spec = dict(profile, speed=1.0)
            previous = None
            for n in GRIDS:
                initial = translated_cell_averages(spec, n, 0)
                exact = translated_cell_averages(spec, n, time)
                u = core_baseline(spec, n, [time], method, cfl=0.5)[0]
                values = diagnostics(u, exact, initial)
                if previous is not None:
                    for norm in ("L1", "L2", "Linf"):
                        values[f"order_{norm}"] = float(np.log2(previous[norm] / values[norm]))
                if profile["family"] == "square":
                    values["transition_cells"] = int(np.count_nonzero((u > 0.1) & (u < 0.9)))
                    values["transition_width"] = values["transition_cells"] / n
                    if method == "upwind":
                        assert -MASS_TOL <= values["minimum"] <= values["maximum"] <= 1 + MASS_TOL, values
                        assert values["periodic_TV"] <= 2 + MASS_TOL, values
                        assert values["transition_cells"] > np.count_nonzero((exact > 0.1) & (exact < 0.9)), values
                    else:
                        assert values["minimum"] < -0.02 and values["maximum"] > 1.02, values
                        assert values["periodic_TV"] > 2.05, values
                rows.append(dict(check="fixed_C_refinement", method=method, profile=profile["family"],
                                 N=n, time=time, C=0.5, **values))
                previous = values

            if profile["family"] == "smooth":
                expected = 1 if method == "upwind" else 2
                for norm in ("L1", "L2", "Linf"):
                    assert abs(values[f"order_{norm}"] - expected) <= 0.15, (method, norm, values)
            else:
                assert 0.3 < values["order_L1"] < 0.85, (method, values)
                assert values["Linf"] > 0.2, (method, values)
    return rows


def stability_checks():
    """Falsifier is disagreement with the independently reduced Nyquist recurrence."""
    n, steps = 64, 60
    mode = (-1.0) ** np.arange(n)
    rows = []
    for method in METHODS:
        for c in (0.99, 1.0, 1.01):
            # Both neighbours equal -u on this mode. These are signed factors.
            factor = 1 - 2 * c if method == "upwind" else 1 - 2 * c**2
            u = mode.copy()
            peak_per_step_defect = 0.0
            for step in range(1, steps + 1):
                u = core_step(u, c, method)
                exact_amplitude = factor**step
                peak_per_step_defect = max(
                    peak_per_step_defect, linf(u, exact_amplitude * mode) / max(1, abs(exact_amplitude)),
                )
            measured = float(np.dot(u, mode) / n)
            assert peak_per_step_defect <= 1e-12, (method, c, peak_per_step_defect)
            if c > 1:
                assert abs(measured) > 2, (method, c, measured)
                outcome = "expected_growth"
            else:
                assert abs(measured) <= 1 + 1e-12, (method, c, measured)
                outcome = "bounded"
            rows.append(dict(check="nyquist_CFL", method=method, profile="nyquist", N=n,
                             time=c * steps / n, C=c, steps=steps, modal_amplitude=measured,
                             modal_reference=exact_amplitude, relative_modal_defect=peak_per_step_defect,
                             outcome=outcome))
    return rows


def deep_exact(n, time, steps_per_unit):
    """Trace edges with RK4 and integrate the initial mass between their feet."""
    feet = cell_edges(n)
    if time:
        steps = int(np.ceil(time * steps_per_unit))
        dt = time / steps

        def rhs(x):
            return -(DEEP["speed"] + DEEP["alpha"] * np.sin(2 * np.pi * x + DEEP["phase"]))

        for _ in range(steps):
            k1 = rhs(feet)
            k2 = rhs(feet + 0.5 * dt * k1)
            k3 = rhs(feet + 0.5 * dt * k2)
            k4 = rhs(feet + dt * k3)
            feet += dt / 6 * (k1 + 2 * (k2 + k3) + k4)
    antiderivative = feet - np.cos(2 * np.pi * feet) / (4 * np.pi)
    return n * np.diff(antiderivative)


def deep_checks():
    """Falsifiers are failure of mass conservation, refinement, or reference agreement."""
    rows = []
    times = (0.25, 0.5)
    previous = {}
    for n in GRIDS:
        initial = deep_exact(n, 0, 1024)
        faces = (np.arange(n) + 0.5) / n
        face_speeds = DEEP["speed"] + DEEP["alpha"] * np.sin(2 * np.pi * faces + DEEP["phase"])
        initial_flux = face_speeds * initial
        outputs = deep_baseline(DEEP, n, times, cfl=0.5)
        team_references = characteristic_reference(DEEP, n, times, map_grid=65536)
        for time, u, team_reference in zip(times, outputs, team_references, strict=True):
            exact = deep_exact(n, time, 1024)
            values = diagnostics(u, exact, initial)
            rk4_change = linf(deep_exact(n, time, 512), exact)
            map_difference = linf(team_reference, exact)
            assert rk4_change <= 5e-9, (n, time, rk4_change)
            assert map_difference <= 2e-6, (n, time, map_difference)
            assert rk4_change < 0.1 * values["Linf"] and map_difference < 0.1 * values["Linf"], (n, time, values)
            assert values["minimum"] >= -MASS_TOL, (n, time, values)
            # At C_j = a_j * dt/h <= 1, the flux update combines adjacent
            # fluxes convexly. The unweighted solution does not have this bound.
            flux = face_speeds * u
            flux_bound_violation = max(
                0.0, float(initial_flux.min() - flux.min()), float(flux.max() - initial_flux.max()),
            )
            assert flux_bound_violation <= MASS_TOL, (n, time, flux_bound_violation)
            if time in previous:
                values["order_L1"] = float(np.log2(previous[time]["L1"] / values["L1"]))
                assert values["order_L1"] > 0.6, (n, time, values)
            if n == GRIDS[-1]:
                assert abs(values["order_L1"] - 1) <= 0.2, (n, time, values)
            previous[time] = values
            rows.append(dict(check="deep_characteristics", method="flux_upwind", profile="sine",
                             N=n, time=time, C=0.5, rk4_refinement_Linf=rk4_change,
                             comparison_Linf=map_difference, limit_comparison_Linf=2e-6,
                             flux_bound_violation=flux_bound_violation, **values))

    # The characteristic travel time through one full period is 1/sqrt(a0^2-alpha^2).
    n = GRIDS[0]
    time = 1 / np.sqrt(DEEP["speed"] ** 2 - DEEP["alpha"] ** 2)
    initial = deep_exact(n, 0, 1024)
    recovered = deep_exact(n, time, 1024)
    team_reference = characteristic_reference(DEEP, n, [time], map_grid=65536)[0]
    ref_residual = linf(recovered, initial)
    map_residual = linf(team_reference, initial)
    assert ref_residual <= 5e-9 and map_residual <= 2e-6, (ref_residual, map_residual)
    rows.append(dict(check="deep_reference_full_period", method="characteristics", profile="sine",
                     N=n, time=time, rk4_period_Linf=ref_residual, comparison_Linf=map_residual,
                     limit_comparison_Linf=2e-6))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write the optional evidence CSV")
    args = parser.parse_args()
    rows = shift_checks() + refinement_checks() + stability_checks() + deep_checks()
    if args.output is not None:
        fields = dict.fromkeys(key for row in rows for key in row)
        with args.output.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(f"PASS: {len(rows)} Core/Deep evidence rows, including two deliberate CFL-violation cases.")


if __name__ == "__main__":
    main()
