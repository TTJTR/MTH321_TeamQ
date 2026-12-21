"""Independent cell-average reference solutions for three periodic PDEs.

All represented samples are averages on cells centred at x_j=j/N, including
the cell that wraps around zero. Core/deep use cumulative mass characteristics;
open uses conservative MUSCL/minmod Godunov flux with SSP-RK2.
"""
from __future__ import annotations

import numpy as np


def primitive(x, spec: dict):
    """Unwrapped integral from zero, up to an irrelevant additive constant."""
    x = np.asarray(x, dtype=np.float64)
    if spec["family"] == "square":
        # Unit pulse on [start,start+width), periodically extended.
        z = x - spec["start"]
        whole = np.floor(z)
        return spec["height"] * (whole * spec["width"] + np.minimum(z - whole, spec["width"]))
    k = np.asarray(spec["k"], dtype=np.float64)
    c, s = np.asarray(spec["cos"]), np.asarray(spec["sin"])
    angle = 2 * np.pi * x[..., None] * k
    return spec["mean"] * x + np.sum((c * np.sin(angle) - s * np.cos(angle)) / (2 * np.pi * k), axis=-1)


def cell_averages(spec: dict, grid: int):
    centers = np.arange(grid, dtype=np.float64) / grid
    return grid * (primitive(centers + 0.5 / grid, spec) - primitive(centers - 0.5 / grid, spec))


def velocity(x, spec: dict):
    return spec["speed"] + spec["alpha"] * np.sin(2 * np.pi * np.asarray(x) + spec["phase"])


def characteristic_reference(spec: dict, grid: int, times, map_grid: int = 32768):
    centers = np.arange(grid, dtype=np.float64) / grid
    edges = (np.arange(grid + 1, dtype=np.float64) - 0.5) / grid
    if spec["alpha"] == 0:
        return np.stack([grid * np.diff(primitive(edges - spec["speed"] * t, spec)) for t in times])
    # dy/dx=1/a(x), so characteristics translate by time in y coordinates.
    # Piecewise linear inverse is controlled independently by map_grid.
    if spec["speed"] <= abs(spec["alpha"]):
        raise ValueError("characteristic reference requires strictly positive velocity")
    dense_x = np.linspace(0., 1., map_grid + 1)
    inverse_speed = 1 / velocity(dense_x, spec)
    travel = np.concatenate(([0.], np.cumsum((inverse_speed[:-1] + inverse_speed[1:]) / (2 * map_grid))))
    period = travel[-1]
    edge_turns = np.floor(edges)
    edge_y = np.interp(edges - edge_turns, dense_x, travel) + edge_turns * period
    result = []
    for t in times:
        y = edge_y - t
        turns = np.floor(y / period)
        foot = np.interp(y - turns * period, travel, dense_x) + turns
        result.append(grid * np.diff(primitive(foot, spec)))
    return np.stack(result)


def flux(u, beta):
    return u + 0.5 * beta * u * u


def godunov_flux(left, right, beta):
    if beta == 0:
        return left
    low = np.minimum(left, right)
    high = np.maximum(left, right)
    sonic = -1 / beta
    minimum = flux(np.clip(sonic, low, high), beta)
    maximum = np.maximum(flux(left, beta), flux(right, beta))
    return np.where(left <= right, minimum, maximum)


def minmod(a, b):
    return np.where(a * b > 0, np.sign(a) * np.minimum(np.abs(a), np.abs(b)), 0.)


def periodic_shift(values, offset):
    """Return values[j - offset] with indices taken modulo the grid size."""
    return np.roll(values, offset)


def flux_difference(right_flux, shift=periodic_shift):
    """Outgoing minus incoming flux, indexed by the cell on the left of a face."""
    return right_flux - shift(right_flux, 1)


def _output_times(times, cfl):
    if not np.isfinite(cfl) or cfl <= 0:
        raise ValueError("CFL must be finite and positive")
    times = np.asarray(list(times), dtype=np.float64)
    if (times.ndim != 1 or not times.size or not np.isfinite(times).all()
            or times[0] < 0 or np.any(np.diff(times) < 0)):
        raise ValueError("times must be finite, nonnegative and nondecreasing")
    return times


def _rhs(u, beta, dx, second_order, shift):
    if second_order:
        slope = minmod(u - shift(u, 1), shift(u, -1) - u)
        left = u + 0.5 * slope
        right = shift(u - 0.5 * slope, -1)
    else:
        left, right = u, shift(u, -1)
    edge_flux = godunov_flux(left, right, beta)
    return -flux_difference(edge_flux, shift) / dx


def burgers_reference(spec: dict, grid: int, times, factor: int = 4,
                      cfl: float = 0.4, second_order: bool = True, *,
                      shift=periodic_shift):
    """SSP-RK2/minmod on a fine mesh, conservatively restricted to target cells.

    Fine centres are offset so each coarse cell is exactly a union of factor
    fine cells. This avoids half-cell shifts when factor is even.
    """
    if not 0 < cfl <= 0.45 or factor < 1:
        raise ValueError("invalid reference CFL or factor")
    count, beta = grid * factor, spec["beta"]
    dx = 1 / count
    edges = -0.5 / grid + np.arange(count + 1) / count
    u = np.diff(primitive(edges, spec)) * count
    current, result = 0., []
    for output_time in _output_times(times, cfl):
        while current < output_time - 1e-13:
            max_speed = np.max(np.abs(1 + beta * u))
            dt = min(cfl * dx / max(max_speed, 1e-12), output_time - current)
            first = u + dt * _rhs(u, beta, dx, second_order, shift)
            u = (0.5 * u + 0.5 * (first + dt * _rhs(first, beta, dx, second_order, shift))
                 if second_order else first)
            current += dt
        result.append(u.reshape(grid, factor).mean(axis=1))
    return np.stack(result)


def reference(spec: dict, grid: int, times, settings: dict):
    if spec["problem"] == "open":
        return burgers_reference(spec, grid, times, settings["reference_factor"], settings["reference_cfl"])
    return characteristic_reference(spec, grid, times, settings["reference_map_grid"])


def core_step(u, courant: float, method: str, *, shift=periodic_shift):
    """Advance a periodic cell-average field by one signed Courant step."""
    if method == "upwind":
        upstream = shift(u, 1 if courant >= 0 else -1)
        return u - abs(courant) * (u - upstream)
    if method == "lax_wendroff":
        before, after = shift(u, 1), shift(u, -1)
        return u - 0.5 * courant * (after - before) + 0.5 * courant**2 * (after - 2*u + before)
    raise ValueError(method)


def core_baseline(spec: dict, grid: int, times, method: str, cfl: float = 0.5, *, shift=periodic_shift):
    """Original required upwind / Lax-Wendroff, with a justified shortened final step."""
    if method not in ("upwind", "lax_wendroff"):
        raise ValueError(method)
    u, current, result = cell_averages(spec, grid), 0., []
    speed = spec["speed"]
    for output_time in _output_times(times, cfl):
        while current < output_time - 1e-13:
            dt = min(cfl / (grid * max(abs(speed), 1e-12)), output_time - current)
            u = core_step(u, speed * dt * grid, method, shift=shift)
            current += dt
        result.append(u.copy())
    return np.stack(result)


def deep_baseline(spec: dict, grid: int, times, cfl: float = 0.5, *, shift=periodic_shift):
    """Conservative first-order upwind using a at cell faces (positive a)."""
    u, current, result = cell_averages(spec, grid), 0., []
    faces = (np.arange(grid) + 0.5) / grid
    a = velocity(faces, spec)
    if not np.isfinite(a).all() or np.any(a <= 0):
        raise ValueError("deep upwind requires positive finite face speeds")
    for output_time in _output_times(times, cfl):
        while current < output_time - 1e-13:
            dt = min(cfl / (grid * a.max()), output_time - current)
            edge_flux = a * u
            u -= dt * grid * flux_difference(edge_flux, shift)
            current += dt
        result.append(u.copy())
    return np.stack(result)
