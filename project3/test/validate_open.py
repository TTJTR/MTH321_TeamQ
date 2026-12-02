"""Check the Open Godunov runs against entropy-solution cell averages."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import numpy as np

from periodic_meno.references import burgers_reference, godunov_flux


MEAN = 1.0
AMPLITUDE = 0.5
WAVENUMBER = 2 * np.pi
FRAME_SPEED = 1.0 + MEAN
SHOCK_TIME = 1.0 / (WAVENUMBER * AMPLITUDE)
TIMES = (0.0, 0.25, 0.45)
GRIDS = (80, 160, 320, 640)
CONSERVATION_TOLERANCE = 1e-11


def entropy_cell_averages(n, time):
    """Integrate the entropy solution on cells centred at j/N, including j=0."""
    edges = (np.arange(n + 1, dtype=float) - 0.5) / n
    # In the frame moving at speed 2, w = u - 1 solves inviscid Burgers.
    # The primitive of w is even about y=0 and periodic, with the shock at y=1/2.
    folded = np.abs((edges - FRAME_SPEED * time + 0.5) % 1.0 - 0.5)
    # Solve y = xi + t*w0(xi) on the increasing branch. After shock formation
    # the cut at the turning point excludes characteristics swallowed by the shock.
    upper_foot = 0.5
    if time > SHOCK_TIME:
        upper_foot = np.arccos(-SHOCK_TIME / time) / WAVENUMBER
    lower = np.zeros_like(folded)
    upper = np.full_like(folded, upper_foot)
    for _ in range(60):
        foot = (lower + upper) / 2
        arrived_below_edge = foot + time * AMPLITUDE * np.sin(WAVENUMBER * foot) < folded
        lower = np.where(arrived_below_edge, foot, lower)
        upper = np.where(arrived_below_edge, upper, foot)
    foot = (lower + upper) / 2
    w = AMPLITUDE * np.sin(WAVENUMBER * foot)
    # The Hamilton-Jacobi primitive is continuous at the shock. Its edge
    # differences integrate w even when a cell straddles the discontinuity.
    primitive = AMPLITUDE * (1 - np.cos(WAVENUMBER * foot)) / WAVENUMBER + time * w**2 / 2
    return MEAN + n * np.diff(primitive)


def check_flux():
    # For f(u)=u+u^2/2, test endpoint minima/maxima and the sonic minimum at u=-1.
    left = np.array([0.5, 1.5, -2.0, 0.5, -3.0, -2.0])
    right = np.array([1.5, 0.5, 0.0, -3.0, -2.0, -3.0])
    expected = [0.625, 2.625, -0.5, 1.5, 0.0, 1.5]
    np.testing.assert_allclose(godunov_flux(left, right, beta=1.0), expected, atol=1e-14, rtol=0)


def check_invariants(fields, label):
    if not np.isfinite(fields).all():
        raise AssertionError(f"{label}: nonfinite output")
    masses = fields.mean(axis=1)
    variation = np.abs(fields - np.roll(fields, 1, axis=1)).sum(axis=1)
    energy = np.mean((fields - MEAN) ** 2, axis=1) / 2
    if np.max(np.abs(masses - MEAN)) > CONSERVATION_TOLERANCE:
        raise AssertionError(f"{label}: incorrect mass {masses}")
    if fields.min() < MEAN - AMPLITUDE - CONSERVATION_TOLERANCE or (
        fields.max() > MEAN + AMPLITUDE + CONSERVATION_TOLERANCE
    ):
        raise AssertionError(f"{label}: values outside the initial range")
    if np.any(np.diff(variation) > CONSERVATION_TOLERANCE):
        raise AssertionError(f"{label}: increasing periodic total variation {variation}")
    if np.any(np.diff(energy) > CONSERVATION_TOLERANCE):
        raise AssertionError(f"{label}: increasing quadratic entropy {energy}")
    return masses, variation, energy


def shock_face(u):
    return (np.argmax(u - np.roll(u, -1)) + 0.5) / u.size


def periodic_distance(x, y):
    return abs((x - y + 0.5) % 1.0 - 0.5)


def validate():
    check_flux()
    spec = dict(family="smooth", speed=1.0, mean=MEAN, k=[1], cos=[0.0],
                sin=[AMPLITUDE], phase=0.0, alpha=0.0, beta=1.0)
    rows = []
    previous = {}
    for n in GRIDS:
        exact = np.stack([entropy_cell_averages(n, t) for t in TIMES])
        baseline = burgers_reference(spec, n, TIMES, factor=1, cfl=0.4, second_order=False)
        fine_8 = burgers_reference(spec, n, TIMES, factor=8, cfl=0.4)
        fine_16 = burgers_reference(spec, n, TIMES, factor=16, cfl=0.4)
        for label, fields in (("Godunov", baseline), ("MUSCL 8x", fine_8), ("MUSCL 16x", fine_16)):
            np.testing.assert_allclose(fields[0], exact[0], atol=2e-12, rtol=0, err_msg=f"{label}, N={n}")
        baseline_mass, baseline_tv, baseline_entropy = check_invariants(baseline, f"Godunov, N={n}")
        check_invariants(fine_8, f"MUSCL 8x, N={n}")
        check_invariants(fine_16, f"MUSCL 16x, N={n}")

        for i, time in enumerate(TIMES[1:], 1):
            error = baseline[i] - exact[i]
            l1 = np.mean(np.abs(error))
            l1_8 = np.mean(np.abs(fine_8[i] - exact[i]))
            l1_16 = np.mean(np.abs(fine_16[i] - exact[i]))
            if not l1_16 < l1_8 < 0.05 * l1:
                raise AssertionError(f"N={n}, t={time}: fine reference errors {l1_8}, {l1_16} and baseline {l1}")
            order = np.log2(previous[time] / l1) if time in previous else None
            if order is not None and order <= 0:
                raise AssertionError(f"N={n}, t={time}: Godunov L1 did not decrease")
            if n == GRIDS[-1] and (l1 >= 0.01 or (time < SHOCK_TIME and not 0.75 < order < 1.2)):
                raise AssertionError(f"N={n}, t={time}: Godunov L1 {l1}, order {order}")
            previous[time] = l1

            row = dict(N=n, time=time, godunov_L1=l1, godunov_L2=np.sqrt(np.mean(error**2)),
                       godunov_Linf=np.max(np.abs(error)), godunov_L1_order=order,
                       muscl_8x_L1=l1_8, muscl_16x_L1=l1_16,
                       godunov_mass_error=abs(baseline_mass[i] - MEAN),
                       godunov_min=baseline[i].min(), godunov_max=baseline[i].max(),
                       godunov_TV_change=baseline_tv[i] - baseline_tv[0],
                       godunov_entropy_change=baseline_entropy[i] - baseline_entropy[0],
                       exact_shock=None, godunov_shock_error=None, muscl_16x_shock_error=None)
            if time > SHOCK_TIME:
                exact_shock = (0.5 + FRAME_SPEED * time) % 1.0
                godunov_distance = periodic_distance(shock_face(baseline[i]), exact_shock)
                fine_distance = periodic_distance(shock_face(fine_16[i]), exact_shock)
                if max(godunov_distance, fine_distance) > 1 / n + CONSERVATION_TOLERANCE:
                    raise AssertionError(f"N={n}: shock lies more than one coarse cell from x={exact_shock}")
                row.update(exact_shock=exact_shock, godunov_shock_error=godunov_distance,
                           muscl_16x_shock_error=fine_distance)
            rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, help="destination for the raw validation measurements")
    args = parser.parse_args()
    rows = validate()
    if args.csv is not None:
        args.csv.parent.mkdir(parents=True, exist_ok=True)
        with args.csv.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(f"Open validation passed: 6 Godunov flux cases and {len(rows)} grid/time pairs.")


if __name__ == "__main__":
    main()
