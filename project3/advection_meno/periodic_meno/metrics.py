"""Cell-average metrics, with seed-level aggregation kept separate."""
from __future__ import annotations

import csv
from pathlib import Path
import numpy as np


def metrics(prediction, target, initial, *, core: bool = False) -> dict:
    p, y, u0 = (np.asarray(a, dtype=np.float64) for a in (prediction, target, initial))
    if (p.ndim != 1 or not p.size or p.shape != y.shape or p.shape != u0.shape
            or not all(np.isfinite(x).all() for x in (p, y, u0))):
        raise ValueError("metrics require matching finite one-dimensional arrays")
    error = p-y
    tv_p = np.abs(np.roll(p, -1)-p).sum()
    tv_y = np.abs(np.roll(y, -1)-y).sum()
    mass_error = abs(p.mean()-u0.mean())
    result = {
        "L1": float(np.abs(error).mean()), "L2": float(np.sqrt(np.mean(error**2))),
        "Linf": float(np.abs(error).max()),
        "relative_L2": float(np.linalg.norm(error)/max(np.linalg.norm(y), 1e-12)),
        "mass_abs": float(mass_error), "mass_relative": float(mass_error/max(abs(u0.mean()), 1e-8)),
        "TV": float(tv_p), "TV_abs_error": float(abs(tv_p-tv_y)),
        "overshoot": float(max(0., p.max()-y.max())),
        "undershoot": float(max(0., y.min()-p.min())),
        "amplitude_abs_error": float(abs(np.ptp(p)-np.ptp(y))),
        "min": float(p.min()), "max": float(p.max()),
        "quadratic_entropy_excess": float(max(0., np.mean(p*p)/2-np.mean(u0*u0)/2)),
    }
    if core and np.std(y) > 1e-10 and np.std(p) > 1e-10:
        correlation = np.fft.irfft(np.fft.rfft(p-p.mean()) * np.conj(np.fft.rfft(y-y.mean())), n=len(y))
        shift = int(np.argmax(correlation))
        shift = shift if shift <= len(y)//2 else shift-len(y)
        result["phase_abs_error"] = abs(shift)/len(y)
    return result


def summarize_rows(rows: list[dict], final_index: int) -> dict:
    groups = {}
    for row in rows:
        if row["time_index"] == 0:
            continue
        for scope in ("time_average", "final"):
            if scope == "final" and row["time_index"] != final_index:
                continue
            key = f'{row["split"]}/{row["problem"]}/{scope}'
            group = groups.setdefault(key, {})
            for metric, value in row.items():
                if metric in ("split", "problem", "trajectory", "time_index", "time"):
                    continue
                group.setdefault(metric, []).append(float(value))
    return {key: {metric: {"mean": float(np.mean(values)), "samples": len(values)}
                  for metric, values in group.items()} for key, group in groups.items()}


def write_rows(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def aggregate_seed_groups(seed_reports: list[dict]) -> dict:
    """Average test cases inside each seed, then compute sample std across seeds."""
    if not seed_reports:
        raise ValueError("No seed reports")
    keys = set(seed_reports[0]["groups"])
    if any(set(report["groups"]) != keys for report in seed_reports):
        raise ValueError("Seed reports have different metric groups")
    result = {}
    for key in sorted(keys):
        names = set(seed_reports[0]["groups"][key])
        if any(set(report["groups"][key]) != names for report in seed_reports):
            raise ValueError("Seed reports have different metric names")
        result[key] = {}
        for name in sorted(names):
            values = [report["groups"][key][name]["mean"] for report in seed_reports]
            result[key][name] = {"mean": float(np.mean(values)),
                                 "std": float(np.std(values, ddof=1)) if len(values) > 1 else None,
                                 "seed_values": values, "seeds": len(values)}
    return result
