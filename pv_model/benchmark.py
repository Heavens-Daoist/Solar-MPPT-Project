"""Compare the model with panels that somebody really measured.

    python -m pv_model.benchmark        (run from the repo root)

Lab matrix. A test lab measured ten silicon panels for NREL, each at 18 mixes of sunlight
(100 to 1100 W/m2) and cell temperature (15 to 65 deg C). Our fit gets only what a datasheet
prints: Isc, Voc, Vmp and Imp at 1000 W/m2 and 25 deg C, and two temperature coefficients.
It then has to predict the other 17 conditions.

Curve shape. A Photowatt PWP201 was measured at 25 points along one curve. Our fit gets four
landmarks of that curve and has to draw the rest.

The yardstick is NREL's six-parameter (CEC) model, fitted by NREL's own solver to the same panels.

MEASURED numbers are in pv_model/measured/ with their sources. What the models say is SIMULATED.
Tables and figures go to results/benchmark/.
"""
import csv
import math
from dataclasses import replace

import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import least_squares

from . import fit_datasheet as fd
from .make_results import AXIS, BLUES, GRID, INK, ORANGES, QUIET, dot, note, panels, refit, ring, write_csv
from .single_diode import (
    BOLTZMANN, CHARGE, G_REF, KELVIN, T_REF, Circuit, max_power_point, open_circuit_voltage, solve_current,
)

MEASURED = fd.HERE / "measured"
OUT = fd.HERE.parent / "results" / "benchmark"
ASSUMED_LOSS = 0.05     # the same low-light figure the Eldora fit uses
POLY = "polycrystalline"
STC = (1000, 25)

# Landmarks of the PWP201 curve as printed in arXiv:2005.06698, table I
PWP201 = {"cells": 36, "temperature": 45.0, "isc": 1.03163, "voc": 16.7753, "vmp": 12.6049, "imp": 0.9162}


# --- the lab matrix -----------------------------------------------------------------------

def read_table(name):
    with open(MEASURED / name, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            yield {k: v if k in ("panel", "technology") else float(v) for k, v in row.items()}


def read_lab_panels():
    """The ten panels. points maps (irradiance, temperature) to what the lab measured there."""
    lab = {row["panel"]: {**row, "points": {}} for row in read_table("nrel_lab_panels.csv")}
    for row in read_table("nrel_lab_matrix.csv"):
        lab[row["panel"]]["points"][int(row["irradiance_w_m2"]), int(row["cell_temperature_c"])] = {
            "isc": row["isc_a"], "voc": row["voc_v"], "imp": row["imp_a"], "vmp": row["vmp_v"], "pmp": row["pmp_w"]}
    return lab


def as_datasheet(panel, loss=ASSUMED_LOSS):
    """Only what a maker would print. The other 17 conditions stay hidden from the fit."""
    stc = panel["points"][STC]
    return fd.Datasheet(
        cells=int(panel["cells"]), isc=stc["isc"], voc=stc["voc"], vmp=stc["vmp"], imp=stc["imp"],
        alpha=panel["isc_pct_per_c"] / 100 * stc["isc"], beta=panel["voc_pct_per_c"] / 100 * stc["voc"],
        low_light_loss=loss,
    )


def standard_circuit(panel, irradiance, temperature):
    """NREL's CEC model: our equation, with its own six numbers and its own rule for heat."""
    sun = irradiance / G_REF
    t, t_ref = temperature + KELVIN, T_REF + KELVIN
    gap_ref = 1.121                                     # eV, silicon's band gap at 25 deg C
    gap = gap_ref * (1 - 0.0002677 * (t - t_ref))       # it shrinks a little with heat
    growth = (t / t_ref) ** 3 * math.exp(CHARGE / BOLTZMANN * (gap_ref / t_ref - gap / t))
    alpha = panel["isc_pct_per_c"] / 100 * panel["points"][STC]["isc"] * (1 - panel["cec_adjust_pct"] / 100)
    return Circuit(
        iph=sun * (panel["cec_il_a"] + alpha * (temperature - T_REF)),
        i0=panel["cec_i0_a"] * growth,
        rs=panel["cec_rs_ohm"],
        gsh=sun / panel["cec_rsh_ohm"],
        a=panel["cec_a_v"] * t / t_ref,
    )


def fit_standard_model(panel):
    """Get NREL's six numbers from NREL's solver. Needs `pip install pvlib nrel-pysam`.

    The answers are saved in nrel_lab_panels.csv, so running the benchmark doesn't need either.
    """
    from pvlib.ivtools.sdm import fit_cec_sam

    ds = as_datasheet(panel)
    il, i0, rs, rsh, a, adjust = fit_cec_sam(
        celltype="multiSi" if panel["technology"] == POLY else "monoSi", v_mp=ds.vmp, i_mp=ds.imp, v_oc=ds.voc,
        i_sc=ds.isc, alpha_sc=ds.alpha, beta_voc=ds.beta, gamma_pmp=panel["pmp_pct_per_c"], cells_in_series=ds.cells)
    return {"cec_il_a": il, "cec_i0_a": i0, "cec_rs_ohm": rs, "cec_rsh_ohm": rsh, "cec_a_v": a, "cec_adjust_pct": adjust}


def compare(panel, loss=ASSUMED_LOSS):
    """One panel at all its conditions: what the lab measured and how far off each model is."""
    ours = refit(as_datasheet(panel, loss))
    rows = []
    for (g, t), lab in panel["points"].items():
        v, i, p = ours.mpp(g, t)
        v2, i2 = max_power_point(standard_circuit(panel, g, t))
        rows.append({"sun": g, "heat": t, "lab_p": lab["pmp"], "lab_v": lab["vmp"], "p": p, "v": v, "standard_p": v2 * i2,
                     "standard_v": v2, "error": 100 * (p / lab["pmp"] - 1), "standard_error": 100 * (v2 * i2 / lab["pmp"] - 1)})
    return rows


def weighted(rows, key="error"):
    """NREL's score in %: the average size of the power error, counting each condition by its sunlight."""
    return sum(r["sun"] * abs(r[key]) for r in rows) / sum(r["sun"] for r in rows)


def predicted(rows, low, high=math.inf):
    """The conditions between two light levels, without the one the fit was given."""
    return [r for r in rows if low <= r["sun"] <= high and (r["sun"], r["heat"]) != STC]


def rms(values):
    return float(np.sqrt(np.mean(np.square(list(values)))))


def at(rows, sun, heat):
    return next(r for r in rows if (r["sun"], r["heat"]) == (sun, heat))


def lab_tables():
    lab = read_lab_panels()
    results = {name: compare(panel) for name, panel in lab.items()}
    poly = [r for name, rows in results.items() if lab[name]["technology"] == POLY for r in rows]

    write_csv("conditions.csv", ["panel", "technology", "irradiance_w_m2", "cell_temperature_c", "pmp_measured_w", "pmp_model_w",
                                 "pmp_error_pct", "pmp_nrel_model_w", "nrel_model_error_pct", "vmp_measured_v", "vmp_model_v",
                                 "used_in_fit"],
              [(name, lab[name]["technology"], r["sun"], r["heat"], r["lab_p"], f"{r['p']:.3f}", f"{r['error']:+.2f}",
                f"{r['standard_p']:.3f}", f"{r['standard_error']:+.2f}", r["lab_v"], f"{r['v']:.3f}",
                "yes" if (r["sun"], r["heat"]) == STC else "no") for name, rows in results.items() for r in rows], OUT)

    summary = []
    for name, rows in results.items():
        lost = 1 - at(rows, 200, 25)["lab_p"] / (0.2 * at(rows, *STC)["lab_p"])
        summary.append((name, lab[name]["technology"], at(rows, *STC)["lab_p"], f"{100 * lost:.1f}", f"{weighted(rows):.2f}",
                        f"{weighted(rows, 'standard_error'):.2f}", lab[name]["cec_error_published_pct"],
                        f"{rms(r['error'] for r in predicted(rows, 600)):.2f}", f"{at(rows, 200, 25)['error']:+.1f}",
                        f"{at(rows, 200, 25)['standard_error']:+.1f}"))
    write_csv("panels.csv", ["panel", "technology", "pmp_stc_w", "measured_loss_at_200_pct", "weighted_error_pct",
                             "nrel_model_weighted_error_pct", "nrel_model_published_error_pct", "rms_error_from_600_up_pct",
                             "error_at_200_25_pct", "nrel_model_error_at_200_25_pct"], summary, OUT)

    by_sun = []
    for sun in (1100, 1000, 800, 600, 400, 200, 100):
        here = predicted(poly, sun, sun)
        errors, theirs = [r["error"] for r in here], [r["standard_error"] for r in here]
        volts = [r["v"] - r["lab_v"] for r in here]
        by_sun.append((sun, len(here), f"{np.mean(errors):+.1f}", f"{min(errors):+.1f}", f"{max(errors):+.1f}",
                       f"{np.mean(theirs):+.1f}", f"{np.mean(volts):+.2f}", f"{max(volts, key=abs):+.2f}"))
    write_csv("poly_by_sunlight.csv", ["irradiance_w_m2", "conditions", "mean_error_pct", "lowest_pct", "highest_pct",
                                       "nrel_model_mean_error_pct", "mean_vmp_error_v", "worst_vmp_error_v"], by_sun, OUT)
    return lab, results, summary, by_sun


def dim_light_options():
    """The one assumed number: what happens to the polycrystalline panels if it is set higher."""
    poly = [p for p in read_lab_panels().values() if p["technology"] == POLY]
    rows = []
    for loss in (0.05, 0.08, 0.10, 0.12):
        runs = [compare(p, loss) for p in poly]
        dim = [at(r, 200, 25)["error"] for r in runs]
        rows.append((f"{100 * loss:.0f}", f"{np.mean([weighted(r) for r in runs]):.2f}", f"{max(weighted(r) for r in runs):.2f}",
                     f"{np.mean(dim):+.1f}", f"{min(dim):+.1f}", f"{max(dim):+.1f}"))
    write_csv("dim_light_options.csv", ["assumed_low_light_loss_pct", "mean_weighted_error_pct", "worst_weighted_error_pct",
                                        "mean_error_at_200_25_pct", "lowest_pct", "highest_pct"], rows, OUT)
    return rows


def leak_rules():
    """Why real panels lose more in dim light: change only the rule for the leak and look again.

    Our model lets the leak shrink with the sunlight (Rsh goes as 1/G). Here the same fitted panels
    are also run with a leak that never changes. The measurements fall between the two.
    """
    poly = [p for p in read_lab_panels().values() if p["technology"] == POLY]
    rows = []
    for rule in ("shrinks with the sunlight (ours)", "stays the same"):
        errors = []
        for sun in (400, 200, 100):
            found = []
            for panel in poly:
                pv = refit(as_datasheet(panel))
                c = pv.circuit(sun, 25)
                v, i = max_power_point(c if "ours" in rule else replace(c, gsh=pv.gsh))
                found.append(100 * (v * i / panel["points"][sun, 25]["pmp"] - 1))
            errors.append(f"{np.mean(found):+.1f}")
        rows.append((rule, *errors))
    write_csv("leak_rules.csv", ["leak", "mean_error_at_400_pct", "mean_error_at_200_pct", "mean_error_at_100_pct"], rows, OUT)
    return rows


# --- the curve shape ----------------------------------------------------------------------

def read_curve():
    points = np.array([(r["voltage_v"], r["current_a"]) for r in read_table("photowatt_pwp201.csv")])
    return points[:, 0], points[:, 1]


def current_error(c, v, i):
    """Model current minus measured current, at each measured voltage."""
    return solve_current(v, c) - i


def equation_error(c, v, i):
    """What is left when the measured V and I both go into the equation.

    Papers on this data set use this one, because it needs no solving. It gives slightly bigger numbers.
    """
    x = v + i * c.rs
    return c.iph - c.i0 * np.expm1(x / c.a) - x * c.gsh - i


def curve_from_landmarks():
    """Our datasheet fit, given four landmarks and the assumed low-light loss.

    The fit works at 25 deg C and this panel was at 45, so the n it finds comes out 318/298 too
    big. Only that label is off. The circuit, and so the curve, is the right one.
    """
    ds = fd.Datasheet(cells=PWP201["cells"], isc=PWP201["isc"], voc=PWP201["voc"], vmp=PWP201["vmp"], imp=PWP201["imp"],
                      alpha=0.0, beta=0.0, low_light_loss=ASSUMED_LOSS)
    return fd.fit_at_stc(ds, fd.fit_ideality(ds)[0])


def best_fit(error, v, i):
    """The closest the equation can get to all 25 points when all five numbers are free."""
    start = curve_from_landmarks()

    def circuit(z):
        return Circuit(iph=z[0], i0=math.exp(z[1]), rs=z[2], gsh=z[3], a=z[4])

    found = least_squares(lambda z: error(circuit(z), v, i), [start.iph, math.log(start.i0), start.rs, start.gsh, start.a],
                          x_scale=[1, 1, 1, 1e-3, 0.1], xtol=1e-15, ftol=1e-15, gtol=1e-15, max_nfev=2000)
    return circuit(found.x)


def curve_table():
    v, i = read_curve()
    ours, best, papers = curve_from_landmarks(), best_fit(current_error, v, i), best_fit(equation_error, v, i)
    mine, floor = 1000 * current_error(ours, v, i), 1000 * current_error(best, v, i)
    write_csv("pwp201_curve.csv", ["voltage_v", "current_measured_a", "current_from_landmarks_a", "error_ma", "current_best_fit_a",
                                   "best_fit_error_ma"],
              [(a, b, f"{b + e / 1000:.5f}", f"{e:+.2f}", f"{b + f / 1000:.5f}", f"{f:+.2f}") for a, b, e, f in zip(v, i, mine, floor)], OUT)
    working = i >= 0        # the last four points lie past open circuit, where a panel never runs
    return {"landmarks_rms_ma": rms(mine), "landmarks_worst_ma": float(np.abs(mine[working]).max()),
            "best_rms_ma": rms(floor), "best_worst_ma": float(np.abs(floor).max()),
            "papers_rms_ma": rms(1000 * equation_error(papers, v, i)), "isc_a": PWP201["isc"], "ours": ours, "best": best}


# --- figures ------------------------------------------------------------------------------

def figure_lab_curves(name="mSi0166"):
    """Curves drawn from the datasheet numbers, with the lab's points on top."""
    panel = read_lab_panels()[name]
    pv = refit(as_datasheet(panel))
    fig, (left, right) = panels("The model's curves run through the lab's points. In dim light the knee sits a bit high")
    sweeps = ((left, [(g, 25) for g in (200, 400, 600, 800, 1000)], BLUES, "{0} W/m²", "25 °C, changing sunlight"),
              (right, [(1000, t) for t in (25, 50, 65)], ORANGES[1:], "{1} °C", "1000 W/m², changing heat"))
    for ax, conditions, colors, label, title in sweeps:
        for (g, t), color in zip(conditions, colors):
            c, lab = pv.iv_curve(g, t), panel["points"][g, t]
            ax.plot(c.voltage, c.current, color=color, lw=2, label=label.format(g, t))
            ring(ax, [0, lab["vmp"], lab["voc"]], [lab["isc"], lab["imp"], 0])
        ax.set(title=title, ylabel="Current (A)", ylim=(0, 3.3), xlim=(-0.4, 24))
    for (g, t), color in zip(sweeps[0][1], BLUES):
        note(left, f"{g} W/m²", (0.6, solve_current(0.6, pv.circuit(g, t))), (0, 8))
    right.legend(loc="lower left", frameon=False, fontsize=9, title=f"rings: MEASURED, 46 W panel {name}", title_fontsize=9,
                 alignment="left")
    return fig


def figure_power_error():
    """Every polycrystalline panel at every condition, for our model and for NREL's."""
    runs = [compare(panel) for panel in read_lab_panels().values() if panel["technology"] == POLY]
    rows = [r for run in runs for r in predicted(run, 0)]
    suns = sorted({r["sun"] for r in rows})
    fig, axes = panels("Six polycrystalline panels: good in strong sun, too generous in dim light")
    for ax, key, color, title in zip(axes, ("error", "standard_error"), (BLUES[2], ORANGES[1]),
                                     ("Our fit", "NREL's six-parameter model")):
        title += f": weighted error {np.mean([weighted(run, key) for run in runs]):.2f} %"
        ax.axhspan(-2.8, 2.8, color=GRID, lw=0, zorder=0)
        ax.axhline(0, color=AXIS, lw=1, zorder=1)
        ax.plot([r["sun"] for r in rows], [r[key] for r in rows], "o", ms=5, color=color, alpha=0.45, mec="none", zorder=3)
        means = [np.mean([r[key] for r in rows if r["sun"] == g]) for g in suns]
        ax.plot(suns, means, color=color, lw=2, zorder=4)
        for g, m in zip(suns, means):
            dot(ax, g, m, color)
        for g in (100, 200, 400):
            note(ax, f"{means[suns.index(g)]:+.1f} %", (g, means[suns.index(g)]), (11, 7))
        ax.set(title=title, xlabel="Sunlight (W/m²)", ylabel="Error in best power (%)", xlim=(50, 1150), ylim=(-5, 21))
    note(axes[0], "grey band: the lab's own ±2.8 %", (1140, -3.9), (0, 0), "right")
    return fig


def figure_curve_shape():
    """The PWP201: the measured points, our curve from four landmarks, and what is left over."""
    v, i = read_curve()
    ours, best = curve_from_landmarks(), best_fit(current_error, v, i)
    fig, (left, right) = panels("Drawn from four landmarks, the curve is 1 % off (RMS) from 25 measured points")
    grid = np.linspace(0, v[-1], 400)
    left.axhline(0, color=AXIS, lw=1)
    left.plot(grid, solve_current(grid, ours), color=BLUES[2], lw=2, label="drawn from four landmarks")
    ring(left, v, i, "25 measured points")
    left.legend(loc="lower left", frameon=False, fontsize=9)
    left.set(ylabel="Current (A)", ylim=(-0.4, 1.2), xlim=(-0.4, 18.5))
    right.axhline(0, color=AXIS, lw=1)
    right.axvline(open_circuit_voltage(best), color=QUIET, lw=1, ls=":")
    for c, color, label in ((ours, BLUES[2], "drawn from four landmarks"), (best, ORANGES[1], "best fit to all 25 points")):
        right.plot(v, 1000 * current_error(c, v, i), "-o", color=color, lw=1.5, ms=4, label=label)
    note(right, "Voc", (open_circuit_voltage(best), -27), (-5, 0), "right")
    right.legend(loc="lower left", frameon=False, fontsize=9)
    right.set(ylabel="Model minus measured (mA)", ylim=(-31, 31), xlim=(-0.4, 18.5))
    return fig


FIGURES = {
    "lab_curves.png": figure_lab_curves,
    "power_error.png": figure_power_error,
    "pwp201_curve.png": figure_curve_shape,
}


def main():
    plt.switch_backend("Agg")
    OUT.mkdir(parents=True, exist_ok=True)
    lab, results, summary, by_sun = lab_tables()

    print("Lab matrix: 18 conditions per panel. Weighted error = NREL's score, lower is better.\n")
    print(f"{'panel':10}{'type':18}{'power':>8}{'ours':>9}{'NREL model':>12}{'(published)':>13}{'ours at 200 W/m2':>19}")
    for r in summary:
        print(f"{r[0]:10}{r[1]:18}{r[2]:>6} W{r[4]:>7} %{r[5]:>10} %{r[6]:>11} %{r[8]:>17} %")

    poly = [r for name, rows in results.items() if lab[name]["technology"] == POLY for r in rows]
    for low in (600, 800):
        here = predicted(poly, low)
        print(f"\npolycrystalline, {low} W/m2 and up, {len(here)} conditions the fit never saw:")
        print(f"  power  RMS {rms(r['error'] for r in here):.2f} %, worst {max(abs(r['error']) for r in here):.1f} %"
              f"   (NREL model: RMS {rms(r['standard_error'] for r in here):.2f} %)")
        print(f"  Vmp    RMS {rms(r['v'] - r['lab_v'] for r in here):.2f} V, worst {max(abs(r['v'] - r['lab_v']) for r in here):.2f} V")

    print("\npolycrystalline, by sunlight:")
    for r in by_sun:
        print(f"  {r[0]:>5} W/m2: power {r[2]} % ({r[3]} to {r[4]}), NREL model {r[5]} %, Vmp {r[6]} V (worst {r[7]})")

    print("\nif the assumed low-light loss were set higher:")
    for r in dim_light_options():
        print(f"  {r[0]:>2} %: weighted error {r[1]} % on average, {r[2]} % at worst; at 200 W/m2 {r[3]} % ({r[4]} to {r[5]})")

    print("\nsame panels, only the rule for the leak changed (400, 200 and 100 W/m2, 25 deg C):")
    for r in leak_rules():
        print(f"  leak {r[0]}: {r[1]}, {r[2]} and {r[3]} %")

    c = curve_table()
    print(f"\nPWP201, 25 measured points, Isc {c['isc_a']} A:")
    print(f"  from four landmarks  RMS {c['landmarks_rms_ma']:.2f} mA = {c['landmarks_rms_ma'] / c['isc_a'] / 10:.2f} % of Isc,"
          f" worst {c['landmarks_worst_ma']:.1f} mA between 0 V and Voc")
    print(f"  best possible fit    RMS {c['best_rms_ma']:.4f} mA = {c['best_rms_ma'] / c['isc_a'] / 10:.2f} % of Isc")
    print(f"  the papers' formula  RMS {c['papers_rms_ma']:.6f} mA (best published: 2.425075)")

    for name, draw in FIGURES.items():
        fig = draw()
        fig.savefig(OUT / name, dpi=160, facecolor="white", metadata={"Software": None})
        plt.close(fig)
    print(f"\nwrote {len(list(OUT.iterdir()))} files to {OUT.relative_to(fd.HERE.parent)}")


if __name__ == "__main__":
    main()
