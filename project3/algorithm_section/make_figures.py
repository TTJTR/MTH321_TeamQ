"""Plot the CSV evidence and generate the LaTeX tables used by Algorithm.tex."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
RESULTS, FIGURES, TABLES = (ROOT / name for name in ("results", "figures", "tables"))
COLORS = {"upwind": "#1b6991", "lax_wendroff": "#b74b26"}
LABELS = {"upwind": "Upwind", "lax_wendroff": "Lax–Wendroff"}
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "savefig.dpi": 220})


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [{key: float(value) if value and key not in
                 ("profile", "method", "experiment", "problem", "group", "metric") else value
                 for key, value in row.items()} for row in csv.DictReader(stream)]


def select(rows, **conditions):
    return [row for row in rows if all(row[key] == value for key, value in conditions.items())]


def column(rows, key):
    return np.array([row[key] for row in rows])


def save(fig, name):
    for suffix in ("pdf", "png"):
        fig.savefig(FIGURES / f"{name}.{suffix}", facecolor="white")
    plt.close(fig)


def core_profiles():
    rows = read(RESULTS / "core_profiles.csv")
    fig, axes = plt.subplots(1, 3, figsize=(10.4, 3.1), layout="constrained")
    for ax, profile, title in zip(axes, ("smooth", "square", "square"),
                                  ("(a) Smooth periodic bump", "(b) Square pulse", "(c) Falling front")):
        base = select(rows, profile=profile, method="upwind")
        ax.plot(column(base, "x"), column(base, "reference"), color="black", lw=1.8, label="Exact")
        for method, color in COLORS.items():
            series = select(rows, profile=profile, method=method)
            ax.plot(column(series, "x"), column(series, "prediction"), color=color,
                    ls="--" if method == "upwind" else "-.", label=LABELS[method])
        ax.set(title=title, xlabel="Position, x", ylabel="Cell average")
    axes[2].set(xlim=(0.56, 0.82), ylim=(-0.2, 1.2))
    axes[0].legend(frameon=False)
    save(fig, "fig01_core_profiles")


def convergence():
    rows = read(RESULTS / "core_errors.csv")
    fig, axes = plt.subplots(2, 2, figsize=(8.6, 5.9), layout="constrained")
    for ax, profile, key, title in zip(axes.flat, ("smooth", "square", "square", "square"),
                                      ("L2", "L1", "Linf", "fall_transition_width"),
                                      (r"(a) Smooth $L^2$", r"(b) Pulse $L^1$", r"(c) Pulse $L^\infty$",
                                       "(d) Falling-front width")):
        for method, color in COLORS.items():
            series = select(rows, profile=profile, method=method)
            ax.loglog(column(series, "h"), column(series, key), marker="o", color=color,
                      label=LABELS[method])
        ax.set(title=title, xlabel="Cell width, h", ylabel="Physical width" if key.endswith("width") else "Error")
        ax.grid(alpha=0.2, which="both")
    axes[0, 0].legend(frameon=False)
    save(fig, "fig02_core_refinement")


def stability_and_separation():
    modes = read(RESULTS / "core_stability.csv")
    ref = read(RESULTS / "separated_refinement.csv")
    fig, axes = plt.subplots(2, 2, figsize=(9, 6), layout="constrained")
    for index, (method, label) in enumerate(LABELS.items()):
        ax = axes[0, index]
        for cfl, color in zip((0.5, 1.0, 1.05), ("#1b6991", "#4b4b4b", "#b74b26")):
            series = select(modes, method=method, C=cfl)
            steps = column(series, "step")
            ax.semilogy(steps, column(series, "theory"), color=color, label=f"C = {cfl:g}")
            ax.semilogy(steps[::10], column(series, "observed")[::10], "o", color=color, ms=3)
        ax.set(title=f"({chr(97+index)}) {label}, mode k = 48", xlabel="Full time steps", ylabel="Mode amplitude")
    axes[0, 0].legend(frameon=False)
    for index, (experiment, dim) in enumerate((("space", "h"), ("time", "Δt"))):
        ax = axes[1, index]
        for method, color in COLORS.items():
            series = select(ref, method=method, experiment=experiment)
            ax.loglog(column(series, "scale"), column(series, "error"), "o-", color=color, label=LABELS[method])
        ax.set(title=f"({chr(99+index)}) {experiment.title()} error, mode k = 3", xlabel=dim, ylabel="Complex amplitude error")
        ax.grid(alpha=0.2, which="both")
    axes[1, 0].legend(frameon=False)
    save(fig, "fig03_stability_and_separation")


def extensions():
    rows = read(RESULTS / "extensions_profiles.csv")
    errors = read(RESULTS / "extensions_errors.csv")
    fig, axes = plt.subplots(1, 3, figsize=(10.9, 3.2), layout="constrained")
    for index, (problem, time, reference, method, color) in enumerate((
            ("deep", 0.5, "Characteristics", "Conservative upwind", "#1b6991"),
            ("open", 0.45, "Refined MUSCL–Godunov", "First-order Godunov", "#b74b26"))):
        ax = axes[index]
        data = select(rows, problem=problem, time=time)
        ax.plot(column(data, "x"), column(data, "initial"), ":", color="0.55", label="Initial profile")
        ax.plot(column(data, "x"), column(data, "reference"), color="black", label=reference)
        ax.plot(column(data, "x"), column(data, "prediction"), "--", color=color, label=method)
        if problem == "open":
            shock, = select(errors, problem="open", time=time, N=320)
            ax.axvline(shock["shock_reference"], color="0.45", ls=":", label="Exact shock location")
        ax.set(title=f"({chr(97+index)}) {problem.title()}, t = {time:g}", xlabel="Position, x", ylabel="Cell average")
        ax.legend(frameon=False, fontsize=8)
        error = select(errors, problem=problem, time=time)
        axes[2].loglog(column(error, "h"), column(error, "L1"), "o-", color=color, label=problem.title())
    axes[2].set(title=r"(c) Final $L^1$ error", xlabel="Cell width, h", ylabel="Error")
    axes[2].set_xticks([1/640, 1/320, 1/160, 1/80], ["1/640", "1/320", "1/160", "1/80"])
    axes[2].tick_params(axis="x", which="minor", labelbottom=False)
    axes[2].grid(alpha=0.2, which="both")
    axes[2].legend(frameon=False)
    save(fig, "fig04_extensions")


def write_numerical_table():
    rows = read(RESULTS / "core_errors.csv")
    pieces = [r"\begin{tabular}{llrrrr}", r"\toprule",
              r"Profile & Scheme & $E_1$ & $E_2$ & $E_\infty$ & Last $p_1$ \\", r"\midrule"]
    for row in select(rows, N=1600):
        name = LABELS[row["method"]].replace("–", "--")
        pieces.append(f'{row["profile"].title()} & {name} & {row["L1"]:.3e} & {row["L2"]:.3e} & '
                      f'{row["Linf"]:.3e} & {row["order_L1"]:.2f}' + r" \\")
    pieces.extend([r"\bottomrule", r"\end{tabular}"])
    (TABLES / "core_final.tex").write_text("\n".join(pieces) + "\n", encoding="ascii")


def meno_evidence():
    joint = read(ROOT / "input" / "meno_joint_report_extract.csv")
    external = read(ROOT / "input" / "meno_pdebench_summary.csv")
    problems = ("core", "deep", "open")
    groups = (("test", "Smooth"), ("test_highfreq", "High frequency"), ("test_square", "Square pulse"))
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.5), width_ratios=(1.8, 1), layout="constrained")
    for index, (group, title) in enumerate(groups):
        rows = [select(joint, group=f"{group}/{p}/final", metric="relative_L2")[0] for p in problems]
        axes[0].bar(np.arange(3) + (index - 1)*0.27, 100*column(rows, "mean"), 0.25,
                    yerr=100*column(rows, "std"), capsize=2, label=title,
                    color=("#1b6991", "#689c8f", "#b74b26")[index])
    axes[0].set(title="(a) Joint training, direct predictions at t = 1", xticks=range(3), ylim=(0, 142),
                xticklabels=[name.title() for name in problems], ylabel=r"Relative $L^2$ error (%)")
    axes[0].legend(frameon=False, fontsize=8, loc="upper left", ncols=2)
    rows = [select(external, group=f"test/core/{scope}", metric="relative_L2")[0]
            for scope in ("final", "time_average")]
    axes[1].bar(range(2), 100*column(rows, "mean"), yerr=100*column(rows, "std"),
                capsize=4, color=("#1b6991", "#689c8f"))
    axes[1].set(title="(b) PDEBench, separately trained", xticks=range(2), ylim=(0, 6.6),
                xticklabels=["Final, t = 2", "Time average"], ylabel=r"Relative $L^2$ error (%)")
    save(fig, "fig05_meno")
    pieces = [r"\begin{tabular}{llr}", r"\toprule", r"Evaluation & Scenario & Relative $L^2$ (\%) \\", r"\midrule"]
    for problem in problems:
        result, = select(joint, group=f"test/{problem}/final", metric="relative_L2")
        pieces.append(f'Joint training & {problem.title()}, smooth at $t=1$ & '
                      rf'${100*result["mean"]:.2f}\pm {100*result["std"]:.2f}$ \\')
    for scenario, result in zip(("Final at $t=2$", "20 positive times"), rows):
        pieces.append(f'PDEBench & {scenario} & '
                      rf'${100*result["mean"]:.2f}\pm {100*result["std"]:.2f}$ \\')
    pieces.extend([r"\bottomrule", r"\end{tabular}"])
    (TABLES / "meno.tex").write_text("\n".join(pieces) + "\n", encoding="ascii")


def core_diagnostic_figure():
    rows = read(RESULTS / "core_errors.csv")
    fig, axes = plt.subplots(2, 2, figsize=(8.8, 5.4), layout="constrained")
    panels = (("smooth", "phase_displacement", "First-harmonic displacement", "Signed displacement"),
              ("smooth", "amplitude_change", "Peak-to-trough change", "Signed change"),
              ("square", "TV", "Square-pulse total variation", "TV"),
              ("square", "overshoot", "Square-pulse overshoot", "Overshoot above reference"))
    for index, (ax, (profile, metric, title, units)) in enumerate(zip(axes.flat, panels)):
        for method, color in COLORS.items():
            cases = select(rows, method=method, profile=profile)
            ax.semilogx(column(cases, "h"), column(cases, metric), color=color,
                        marker="o" if method == "upwind" else "s",
                        ls="-" if method == "upwind" else "--", label=LABELS[method])
        if metric == "TV":
            ax.semilogx(column(cases, "h"), column(cases, "reference_TV"), color="0.25",
                        ls=":", label="Reference")
        else:
            ax.axhline(0, color="0.35", lw=0.8, ls=":")
        ax.set(title=f"({chr(97+index)}) {title}", xlabel="Cell width, h", ylabel=units)
        ax.grid(alpha=0.2)
    axes[0, 0].legend(frameon=False)
    axes[1, 0].legend(frameon=False)
    save(fig, "fig06_core_diagnostics")


def pulse_history_figure():
    rows = read(RESULTS / "core_pulse_history.csv")
    times, x = (np.unique(column(rows, label)) for label in ("time", "x"))
    field = {key: column(rows, key).reshape(len(times), len(x))
             for key in ("reference", "upwind", "lax_wendroff")}
    errors = {key: field[key] - field["reference"] for key in COLORS}
    limit = max(np.abs(error).max() for error in errors.values())
    fig, axes = plt.subplots(1, 3, figsize=(10.2, 3.4), sharey=True, layout="constrained")
    dx, dt = x[1] - x[0], times[1] - times[0]
    extent = (-dx/2, 1 + dx/2, -dt/2, times[-1] + dt/2)

    def render(ax, data, cmap, vmin, vmax):
        periodic = np.column_stack((data, data[:, 0]))
        return ax.imshow(periodic, extent=extent, aspect="auto", origin="lower",
                         interpolation="nearest", cmap=cmap, vmin=vmin, vmax=vmax)

    exact_map = render(axes[0], field["reference"], "viridis", 0, 1)
    fig.colorbar(exact_map, ax=axes[0], label="Reference value", shrink=0.82)
    for ax, (key, error) in zip(axes[1:], errors.items()):
        error_map = render(ax, error, "RdBu_r", -limit, limit)
        ax.set(title=f"{'(b)' if key == 'upwind' else '(c)'} {LABELS[key]} error")
    fig.colorbar(error_map, ax=axes[1:], label="Prediction − reference", shrink=0.82)
    axes[0].set(title="(a) Exact periodic pulse", ylabel="Time, t")
    for ax in axes:
        ax.set(xlim=(0, 1), ylim=(0, times[-1]), xlabel="Position, x")
    save(fig, "fig07_pulse_history")


def extension_reference_figure():
    rows = read(RESULTS / "extensions_errors.csv")
    fig, axes = plt.subplots(1, 3, figsize=(10.4, 3.5), layout="constrained")
    for index, (ax, (problem, time)) in enumerate(zip(axes, (("deep", 0.5), ("open", 0.45)))):
        cases = select(rows, problem=problem, time=time)
        h = column(cases, "h")
        ax.loglog(h, column(cases, "L1"), "o-", color="#1b6991", label="Baseline error")
        ax.loglog(h, column(cases, "reference_refinement_L1"), "s--", color="#b74b26",
                  label="Change in reference")
        ax.set(title=f"({chr(97+index)}) {problem.title()}, t = {time:g}", ylabel=r"$L^1$ difference")
        ax.legend(frameon=False, fontsize=8)
    cases = select(rows, problem="open", time=0.45)
    h = column(cases, "h")
    axes[2].loglog(h, 0.5*h, ":", color="0.35", lw=2.5, label="Half a cell")
    axes[2].loglog(h, column(cases, "shock_abs_error"), "o", mfc="none", color="#b74b26",
                  ms=7, label="Godunov estimate")
    axes[2].set(title="(c) Open shock-location error", ylabel="Periodic distance")
    axes[2].legend(frameon=False, fontsize=8)
    for ax in axes:
        ax.set_xticks([1/640, 1/320, 1/160, 1/80], ["1/640", "1/320", "1/160", "1/80"])
        ax.tick_params(axis="x", which="minor", labelbottom=False)
        ax.set(xlabel="Cell width, h")
        ax.grid(alpha=0.2, which="both")
    save(fig, "fig08_reference_checks")


def rollout_figure():
    relative = read(ROOT / "input" / "meno_joint_report_extract.csv")
    mass = read(ROOT / "input" / "meno_rollout_mass_report_extract.csv")
    problems = ("core", "deep", "open")
    groups = [f"rollout/{problem}/final" for problem in problems]
    fig, axes = plt.subplots(1, 2, figsize=(8.6, 3.55), layout="constrained")
    panels = ((relative, 100, r"(a) Relative $L^2$ error (%)"), (mass, 1, "(b) Absolute mass drift"))
    for ax, (data, scale, label) in zip(axes, panels):
        cases = [select(data, group=group)[0] for group in groups]
        means, stds = column(cases, "mean") * scale, column(cases, "std") * scale
        ax.bar(range(3), means, yerr=stds, color=("#1b6991", "#b74b26", "#558b7d"),
               capsize=5, width=0.56)
        ax.set(title=label, xticks=range(3), xticklabels=[problem.title() for problem in problems],
               ylim=(0, 1.22 * max(means + stds)))
        for j, (mean, std) in enumerate(zip(means, stds)):
            ax.annotate(f"{mean:.2f}%" if scale == 100 else f"{mean:.4f}", (j, mean + std),
                        xytext=(0, 5), textcoords="offset points", ha="center")
    save(fig, "fig09_meno_rollout")


def make_figures():
    FIGURES.mkdir(exist_ok=True)
    TABLES.mkdir(exist_ok=True)
    core_profiles()
    convergence()
    stability_and_separation()
    extensions()
    write_numerical_table()
    meno_evidence()
    core_diagnostic_figure()
    pulse_history_figure()
    extension_reference_figure()
    rollout_figure()


if __name__ == "__main__":
    make_figures()
