"""Rebuild every table and figure in results/pv_model/.

    python -m pv_model.make_results        (run from the repo root)

Everything written here is SIMULATED unless a column or label says DATASHEET.
"""
import csv
import json
from dataclasses import replace

import matplotlib.pyplot as plt
import numpy as np

from . import fit_datasheet as fd
from .single_diode import PVModule, load_module, solve_current

OUT = fd.HERE.parent / "results" / "pv_model"
ELDORA, KYOCERA = "vikram_eldora_50p", "kyocera_kc50t"

BLUES = ["#84b9f3", "#519ced", "#257de0", "#1757ac", "#0e3d7e"]    # light to dark = dim to bright
ORANGES = ["#f39a6b", "#d95f1f", "#a34110", "#6b2604"]             # light to dark = cool to hot
INK, QUIET, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def sheet(panel):
    return json.loads((fd.HERE / "datasheets" / f"{panel}.json").read_text(encoding="utf-8"))


def write_csv(name, header, rows, folder=OUT):
    with open(folder / name, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


# --- tables -------------------------------------------------------------------------------

def reference_curves():
    """Two curves a teammate can compare against to check their install."""
    pv = load_module(ELDORA)
    for name, g, t in (("reference_curve_stc.csv", 1000, 25), ("reference_curve_800wm2_45c.csv", 800, 45)):
        c = pv.iv_curve(g, t, points=101)
        write_csv(name, ["voltage_v", "current_a", "power_w"],
                  [(f"{v:.5f}", f"{i:.6f}", f"{p:.5f}") for v, i, p in zip(c.voltage, c.current, c.power)])


def mpp_table():
    pv = load_module(ELDORA)
    rows = []
    for t in (0, 15, 25, 35, 45, 55, 65, 75):
        for g in (100, 200, 400, 600, 800, 1000):
            c = pv.iv_curve(g, t, points=2)
            rows.append((g, t, f"{c.isc:.4f}", f"{c.voc:.3f}", f"{c.vmp:.3f}", f"{c.imp:.4f}",
                         f"{c.pmp:.3f}", f"{c.fill_factor:.4f}"))
    write_csv("mpp_table.csv", ["irradiance_w_m2", "cell_temperature_c", "isc_a", "voc_v", "vmp_v", "imp_a",
                                "pmp_w", "fill_factor"], rows)


def temperature_coefficient(pv, what):
    """Percent per deg C between 25 and 50 deg C at 1000 W/m2."""
    cold, hot = (getattr(pv.iv_curve(1000, t, points=2), what) for t in (25, 50))
    return (hot / cold - 1) / 25 * 100


def validation():
    """Model against datasheet, saying for each number whether the fit had already used it."""
    rows = []

    def add(panel, quantity, condition, unit, printed, model, used, relative=True):
        rows.append((panel, quantity, condition, unit, f"{printed:.4g}", f"{model:.4g}", f"{model - printed:+.3f}",
                     f"{(model / printed - 1) * 100:+.1f}" if relative else "", "yes" if used else "no"))

    for panel in (ELDORA, KYOCERA):
        d, pv = sheet(panel), load_module(panel)
        stc = pv.iv_curve(1000, 25)
        for name, unit in (("isc", "A"), ("voc", "V"), ("vmp", "V"), ("imp", "A")):
            add(d["name"], name, "1000 W/m2, 25 C", unit, d["stc"][name], getattr(stc, name), True)
        beta = d["temperature_coefficients"]["voc"]
        printed = beta["value"] if beta["unit"] == "%/C" else beta["value"] / d["stc"]["voc"] * 100
        add(d["name"], "voc coefficient", "25 to 50 C", "%/C", printed, temperature_coefficient(pv, "voc"), True, False)

    d, pv = sheet(ELDORA), load_module(ELDORA)
    add(d["name"], "pmp coefficient", "25 to 50 C", "%/C", d["temperature_coefficients"]["pmp"]["value"],
        temperature_coefficient(pv, "pmp"), False, False)

    d, pv = sheet(KYOCERA), load_module(KYOCERA)
    point = d["second_point"]
    c = pv.iv_curve(point["irradiance"], point["cell_temperature"])
    for name, unit in (("isc", "A"), ("voc", "V"), ("vmp", "V"), ("imp", "A"), ("pmp", "W")):
        add(d["name"], name, "800 W/m2, 47 C", unit, point[name], getattr(c, name), False)
    # The sheet says efficiency drops 6.2 % by 200 W/m2, which is the same as this much power.
    kept = 1 - d["low_light"]["efficiency_loss_pct"] / 100
    add(d["name"], "pmp", "200 W/m2, 25 C", "W", 0.2 * kept * d["stc"]["vmp"] * d["stc"]["imp"],
        pv.mpp(200, 25)[2], False)

    write_csv("validation.csv", ["panel", "quantity", "condition", "unit", "datasheet", "model", "difference",
                                 "error_pct", "used_in_fit"], rows)
    return rows


def refit(ds, name="what-if"):
    """Fit a changed datasheet and wrap it as a panel, for the sensitivity table."""
    n, _ = fd.fit_ideality(ds)
    c = fd.fit_at_stc(ds, n)
    return PVModule(name, name, ds.cells, c.iph, c.i0, n, c.rs, c.gsh, fd.fit_activation_energy(ds, c, n), ds.alpha, 45)


def sensitivity():
    """How much the borrowed low-light number matters: refit with other values of it."""
    _, ds = fd.read_datasheet(fd.HERE / "datasheets" / f"{ELDORA}.json")
    rows = []
    for loss in (3.0, 4.5, 5.0, 6.2, 8.0, 10.0, 12.0):
        pv = refit(replace(ds, low_light_loss=loss / 100))
        hot, dim = pv.mpp(800, 45), pv.mpp(200, 25)
        rows.append((loss, f"{pv.n:.3f}", f"{pv.rs:.3f}", f"{1 / pv.gsh:.0f}", f"{pv.ea:.3f}",
                     f"{hot[2]:.2f}", f"{hot[0]:.2f}", f"{dim[2]:.2f}", f"{dim[0]:.2f}"))
    write_csv("sensitivity.csv", ["assumed_low_light_loss_pct", "n", "rs_ohm", "rsh_ohm", "ea_ev",
                                  "pmp_800wm2_45c_w", "vmp_800wm2_45c_v", "pmp_200wm2_25c_w", "vmp_200wm2_25c_v"], rows)
    return rows


# --- figures ------------------------------------------------------------------------------

def panels(title, count=2):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9.5, "axes.edgecolor": AXIS, "axes.labelcolor": QUIET, "text.color": INK,
                         "xtick.color": QUIET, "ytick.color": QUIET})
    fig, axes = plt.subplots(1, count, figsize=(5.2 * count if count > 1 else 6.8, 4.3), layout="constrained")
    fig.suptitle(title, x=0.01, ha="left", fontsize=12.5, fontweight="bold")
    for ax in fig.axes:
        ax.grid(color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_xlabel("Panel voltage (V)")
    return fig, axes


def dot(ax, x, y, color):
    ax.plot(x, y, "o", ms=7, color=color, mec="white", mew=1.5, zorder=5)


def ring(ax, x, y, label=None):
    ax.plot(x, y, "o", ms=8, mfc="white", mec=INK, mew=1.5, zorder=6, label=label, linestyle="none", clip_on=False)


def note(ax, text, xy, offset, ha="left"):
    ax.annotate(text, xy, xytext=offset, textcoords="offset points", ha=ha, va="center", fontsize=9, color=INK)


def figure_stc():
    d, c = sheet(ELDORA)["stc"], load_module(ELDORA).iv_curve(1000, 25)
    fig, (left, right) = panels("The fitted curve goes through all three datasheet points")
    left.plot(c.voltage, c.current, color=BLUES[2], lw=2)
    right.plot(c.voltage, c.power, color=BLUES[2], lw=2)
    ring(left, [0, d["vmp"], d["voc"]], [d["isc"], d["imp"], 0], "DATASHEET point")
    ring(right, [d["vmp"]], [d["vmp"] * d["imp"]])
    note(left, "Isc 3.04 A", (0, d["isc"]), (12, 10))
    note(left, "max power\n17.89 V, 2.80 A", (d["vmp"], d["imp"]), (-14, -20), "right")
    note(left, "Voc 21.77 V", (d["voc"], 0), (-12, 12), "right")
    note(right, "50.1 W at 17.89 V", (d["vmp"], d["vmp"] * d["imp"]), (-14, 4), "right")
    left.legend(loc="lower left", frameon=False, fontsize=9)
    left.set(ylabel="Current (A)", ylim=(0, 3.5), xlim=(-0.4, 23.5))
    right.set(ylabel="Power (W)", ylim=(0, 58), xlim=(-0.4, 23.5))
    return fig


def figure_load_lines():
    """A resistor and a panel have to agree on V and I, so they settle where the two lines cross."""
    pv = load_module(ELDORA)
    c = pv.iv_curve(1000, 25)
    fig, (left, right) = panels("Same panel, same sun: the load decides how much power you get")
    left.plot(c.voltage, c.current, color=BLUES[2], lw=2)
    right.plot(c.voltage, c.power, color=BLUES[2], lw=2)
    for ohm, label_v, p_text, side in ((2, 3.4, (10, -4), "left"), (6.39, 9.5, (-12, 4), "right"),
                                       (20, 13.5, (-12, 0), "right")):
        v, i = pv.operating_point(ohm, 1000, 25)
        end = min(3.4 * ohm, 23)
        left.plot([0, end], [0, end / ohm], color=QUIET, lw=1.1, ls="--")
        color = ORANGES[1] if ohm == 6.39 else QUIET
        dot(left, v, i, color)
        dot(right, v, v * i, color)
        note(left, f"{ohm:g} Ω", (label_v, label_v / ohm), (8, -7))
        note(right, f"{ohm:g} Ω: {v * i:.1f} W", (v, v * i), p_text, side)
    left.set(ylabel="Current (A)", ylim=(0, 3.6), xlim=(0, 23.5))
    right.set(ylabel="Power (W)", ylim=(0, 58), xlim=(0, 23.5))
    return fig


def sweep(title, conditions, colors, labels, anchor_v=None):
    pv = load_module(ELDORA)
    fig, (left, right) = panels(title)
    peaks = []
    for (g, t), color, label in zip(conditions, colors, labels):
        c = pv.iv_curve(g, t)
        left.plot(c.voltage, c.current, color=color, lw=2)
        right.plot(c.voltage, c.power, color=color, lw=2, label=label)
        peaks.append((c.vmp, c.imp, c.pmp, color))
        if anchor_v is not None:
            note(left, label, (anchor_v, solve_current(anchor_v, pv.circuit(g, t))), (0, 8))
    left.plot([p[0] for p in peaks], [p[1] for p in peaks], color=QUIET, lw=1, zorder=4)
    right.plot([p[0] for p in peaks], [p[2] for p in peaks], color=QUIET, lw=1, zorder=4)
    for vmp, imp, pmp, color in peaks:
        dot(left, vmp, imp, color)
        dot(right, vmp, pmp, color)
    right.legend(loc="upper left", frameon=False, fontsize=9, title="dots: maximum power", title_fontsize=9,
                 alignment="left")
    left.set(ylabel="Current (A)", ylim=(0, 3.6), xlim=(0, 25))
    right.set(ylabel="Power (W)", ylim=(0, 60), xlim=(0, 25))
    return fig


def figure_irradiance():
    suns = (200, 400, 600, 800, 1000)
    return sweep("Less sun cuts the current. The best voltage moves by less than 1 V",
                 [(g, 25) for g in suns], BLUES, [f"{g} W/m²" for g in suns], anchor_v=0.6)


def figure_temperature():
    heat = (0, 25, 50, 75)
    return sweep("Heat cuts the voltage, and the best operating point moves with it",
                 [(1000, t) for t in heat], ORANGES, [f"{t} °C" for t in heat])


def figure_ambiguity():
    """Why four datasheet numbers can't fix five parameters."""
    _, ds = fd.read_datasheet(fd.HERE / "datasheets" / f"{ELDORA}.json")
    fig, (left, right) = panels("Same datasheet curve in full sun, different answers in dim light")
    for n, color in ((1.0, BLUES[0]), (1.2, BLUES[2]), (1.4, BLUES[4])):
        c = fd.fit_at_stc(ds, n)
        pv = PVModule("", "", ds.cells, c.iph, c.i0, n, c.rs, c.gsh, 1.12, ds.alpha, 45)
        full, dim = pv.iv_curve(1000, 25), pv.iv_curve(200, 25)
        left.plot(full.voltage, full.power, color=color, lw=2)
        right.plot(dim.voltage, dim.power, color=color, lw=2, label=f"n = {n:.1f}, Rs = {c.rs:.2f} Ω: {dim.pmp:.1f} W")
        dot(right, dim.vmp, dim.pmp, color)
    ring(left, [ds.vmp], [ds.vmp * ds.imp], "DATASHEET maximum power")
    note(left, "three curves,\nalmost one line", (9, 27), (18, -12))
    left.legend(loc="upper left", frameon=False, fontsize=9)
    right.legend(loc="upper left", frameon=False, fontsize=9)
    left.set(title="1000 W/m²", ylabel="Power (W)", ylim=(0, 60), xlim=(0, 23.5))
    right.set(title="200 W/m²", ylabel="Power (W)", ylim=(0, 13), xlim=(0, 23.5))
    return fig


def figure_kc50t():
    d, pv = sheet(KYOCERA), load_module(KYOCERA)
    point = d["second_point"]
    fig, (left, right) = panels("Fitted at 1000 W/m², the KC50T model lands within 2 % at 800 W/m² and 47 °C")
    for (g, t, p, color, label) in ((1000, 25, d["stc"], BLUES[4], "1000 W/m², 25 °C (fitted)"),
                                    (point["irradiance"], point["cell_temperature"], point, ORANGES[1],
                                     "800 W/m², 47 °C (predicted)")):
        c = pv.iv_curve(g, t)
        left.plot(c.voltage, c.current, color=color, lw=2, label=label)
        right.plot(c.voltage, c.power, color=color, lw=2, label=label)
        ring(left, [0, p["vmp"], p["voc"]], [p["isc"], p["imp"], 0])
        ring(right, [p["vmp"]], [p["pmp"]])
    left.legend(loc="lower left", frameon=False, fontsize=9, title="rings: DATASHEET values", title_fontsize=9,
                alignment="left")
    left.set(ylabel="Current (A)", ylim=(0, 3.8), xlim=(-0.4, 23.5))
    right.set(ylabel="Power (W)", ylim=(0, 62), xlim=(-0.4, 23.5))
    return fig


def figure_newton(v=21.0):
    """Newton's method on one hard point, high up the steep side of the curve.

    It starts from Iph, like the hand calculation in the build guide. solve_current itself
    starts from the lower of two ceilings, so here it would begin at 2.473 A.
    """
    c = load_module(ELDORA).circuit(1000, 25)

    def f(i):
        x = v + i * c.rs
        return c.iph - c.i0 * np.expm1(x / c.a) - x * c.gsh - i

    def slope(i):
        return -c.rs * (c.i0 / c.a * np.exp((v + i * c.rs) / c.a) + c.gsh) - 1

    fig, ax = panels(f"Newton's method at {v:g} V: each step slides down to the answer", count=1)
    grid = np.linspace(0, c.iph, 300)
    ax.plot(grid, f(grid), color=BLUES[2], lw=2, label="f(I), zero at the answer")
    ax.axhline(0, color=AXIS, lw=1)
    guess = c.iph
    for step in range(2):
        nxt = guess - f(guess) / slope(guess)
        ax.plot([guess, nxt], [f(guess), 0], color=ORANGES[1], lw=1.2, label="tangent" if step == 0 else None)
        ax.plot([nxt, nxt], [0, f(nxt)], color=QUIET, lw=1, ls=":")
        dot(ax, guess, f(guess), ORANGES[1])
        note(ax, f"guess {step + 1}: {guess:.3f} A", (guess, f(guess)), (-10, -9), "right")
        guess = nxt
    note(ax, f"guess 3: {guess:.3f} A", (guess, 0), (12, 13))
    ring(ax, [solve_current(v, c)], [0], f"answer: {solve_current(v, c):.3f} A")
    ax.legend(loc="lower left", frameon=False, fontsize=9)
    ax.set(xlabel="Guess for the current (A)", ylabel="f(I) (A)", xlim=(0, 3.2), ylim=(-4.4, 1.9))
    return fig


FIGURES = {
    "iv_pv_stc.png": figure_stc,
    "load_lines.png": figure_load_lines,
    "irradiance_sweep.png": figure_irradiance,
    "temperature_sweep.png": figure_temperature,
    "why_the_datasheet_is_not_enough.png": figure_ambiguity,
    "kc50t_prediction.png": figure_kc50t,
    "newton_steps.png": figure_newton,
}


def main():
    plt.switch_backend("Agg")
    OUT.mkdir(parents=True, exist_ok=True)
    reference_curves()
    mpp_table()
    for row in validation():
        print("{:35} {:16} {:16} {:>8} {:>8} {:4} {:>7} {:>6} %  used in fit: {}".format(
            row[0], row[1], row[2], row[4], row[5], row[3], row[6], row[7] or "-", row[8]))
    print()
    for row in sensitivity():
        print("low-light loss {} % -> n {}, Rs {}, Rsh {}, P(800,45) {} W, P(200,25) {} W".format(
            row[0], row[1], row[2], row[3], row[5], row[7]))
    for name, draw in FIGURES.items():
        fig = draw()
        fig.savefig(OUT / name, dpi=160, facecolor="white", metadata={"Software": None})
        plt.close(fig)
    print(f"\nwrote {len(list(OUT.iterdir()))} files to {OUT.relative_to(fd.HERE.parent)}")


if __name__ == "__main__":
    main()
