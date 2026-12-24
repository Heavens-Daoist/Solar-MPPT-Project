"""Turn datasheet numbers into the model's parameters.

    python -m pv_model.fit_datasheet        (run from the repo root)

reads pv_model/datasheets/*.json and writes pv_model/params/*.json.

The datasheet gives three points on one curve plus the fact that the middle one is the peak
of the power curve. That is four conditions for five unknowns (Iph, I0, n, Rs, Rsh), so one
more fact is needed. We use how much efficiency the panel loses at 200 W/m2.

    1. Guess n and Rs. The three points then become three linear equations for Iph, I0, Gsh.
    2. Adjust Rs until the power curve is flat at the datasheet's maximum power point.
    3. Adjust n until the low-light loss matches, keeping Rs and Gsh at or above zero.
    4. Pick the activation energy so that Voc falls with heat at the datasheet's rate.
"""
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

from .single_diode import BOLTZMANN, CHARGE, KELVIN, T_REF, Circuit, max_power_point

HERE = Path(__file__).parent
HOT = 50.0    # deg C, the second temperature used to match the Voc coefficient


@dataclass(frozen=True)
class Datasheet:
    """The numbers the fit uses, all in volts, amps and per deg C."""
    cells: int
    isc: float
    voc: float
    vmp: float
    imp: float
    alpha: float              # A/C
    beta: float               # V/C
    low_light_loss: float     # fraction of efficiency lost at 200 W/m2


def read_datasheet(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    stc = d["stc"]

    def per_degree(name, reference):
        c = d["temperature_coefficients"][name]
        return c["value"] / 100 * reference if c["unit"] == "%/C" else c["value"]

    sheet = Datasheet(
        cells=d["cells_in_series"], isc=stc["isc"], voc=stc["voc"], vmp=stc["vmp"], imp=stc["imp"],
        alpha=per_degree("isc", stc["isc"]), beta=per_degree("voc", stc["voc"]),
        low_light_loss=d["low_light"]["efficiency_loss_pct"] / 100,
    )
    return d, sheet


def thermal_slope(n, cells, temperature=T_REF):
    """a = n * Ns * kT/q in volts."""
    return n * cells * BOLTZMANN * (temperature + KELVIN) / CHARGE


def through_three_points(ds, n, rs):
    """Step 1: with n and Rs fixed, find Iph, I0 and Gsh from Isc, Voc and the MPP.

    Each point (V, I) gives   Iph - I0*(exp(x/a) - 1) - Gsh*x = I   with x = V + I*Rs,
    which is a plain linear equation in the three unknowns.
    """
    a = thermal_slope(n, ds.cells)
    points = [(0.0, ds.isc), (ds.voc, 0.0), (ds.vmp, ds.imp)]
    rows, currents = [], []
    for v, i in points:
        x = v + i * rs
        rows.append([1.0, -math.expm1(x / a), -x])
        currents.append(i)
    iph, i0, gsh = np.linalg.solve(np.array(rows), np.array(currents))
    return Circuit(iph=float(iph), i0=float(i0), rs=rs, gsh=float(gsh), a=a)


def power_slope_at_mpp(ds, n, rs):
    """dP/dV at the datasheet's MPP. Zero when the peak really sits there."""
    c = through_three_points(ds, n, rs)
    g = c.i0 / c.a * math.exp((ds.vmp + ds.imp * rs) / c.a) + c.gsh
    di_dv = -g / (1 + g * rs)
    return ds.imp + ds.vmp * di_dv


def fit_at_stc(ds, n):
    """Step 2: the Rs that puts the power peak on the datasheet's MPP, for a given n."""
    rs_max = (ds.voc - ds.vmp) / ds.imp    # beyond this the MPP would sit above Voc
    lo, hi = -0.2 * rs_max, 0.999 * rs_max
    rs = brentq(lambda r: power_slope_at_mpp(ds, n, r), lo, hi, xtol=1e-14)
    return through_three_points(ds, n, rs)


def low_light_loss(c, irradiance=200.0):
    """Fraction of efficiency lost when the sun drops from 1000 W/m2, at 25 deg C."""
    sun = irradiance / 1000.0
    dim = Circuit(iph=c.iph * sun, i0=c.i0, rs=c.rs, gsh=c.gsh * sun, a=c.a)
    v1, i1 = max_power_point(c)
    v2, i2 = max_power_point(dim)
    return 1.0 - (v2 * i2) / (sun * v1 * i1)


def largest_physical_n(ds):
    """The biggest n for which neither Rs nor Gsh has gone negative."""
    def margin(n):
        c = fit_at_stc(ds, n)
        return min(c.rs, c.gsh * 100)    # both are positive while the fit is physical

    if margin(1.0) < 0:
        raise ValueError("no physical fit with n >= 1; check the datasheet numbers")
    n = 1.0
    while n < 2.0 and margin(n + 0.01) >= 0:
        n += 0.01
    return brentq(margin, n, n + 0.01, xtol=1e-12) if n < 2.0 else 2.0


def fit_ideality(ds):
    """Step 3: the n that gives the low-light loss, or the physical limit if none does."""
    top = largest_physical_n(ds)

    def miss(n):
        return low_light_loss(fit_at_stc(ds, n)) - ds.low_light_loss

    if miss(1.0) >= 0:
        return 1.0, "n held at 1: even an ideal diode loses more than the target at low light"
    if miss(top) <= 0:
        return top, "low-light target not reachable: n stopped where Rsh or Rs would turn negative"
    return brentq(miss, 1.0, top, xtol=1e-12), "low-light target met"


def fit_activation_energy(ds, c, n):
    """Step 4: the energy (eV) that makes Voc drop at the datasheet's rate.

    At HOT the open-circuit voltage should be Voc + beta*(HOT - 25). That fixes I0 at HOT,
    and the ratio of the two I0 values fixes the energy in I0 ~ T^3 * exp(-Ea/(n*k*T)).
    """
    t, t_ref = HOT + KELVIN, T_REF + KELVIN
    voc_hot = ds.voc + ds.beta * (HOT - T_REF)
    iph_hot = c.iph + ds.alpha * (HOT - T_REF)
    i0_hot = (iph_hot - voc_hot * c.gsh) / math.expm1(voc_hot / thermal_slope(n, ds.cells, HOT))
    return n * BOLTZMANN / CHARGE * (math.log(i0_hot / c.i0) - 3 * math.log(t / t_ref)) / (1 / t_ref - 1 / t)


def fit(path):
    """Fit one datasheet file and return the dictionary saved in params/."""
    raw, ds = read_datasheet(path)
    n, low_light_note = fit_ideality(ds)
    c = fit_at_stc(ds, n)
    leaky = c.gsh > 1e-9    # below this the leakage path is as good as absent
    return {
        "id": raw["id"],
        "name": raw["name"],
        "label": "FITTED to datasheet values. Not measured on a panel.",
        "cells_in_series": ds.cells,
        "isc_temperature_coefficient_a_per_c": ds.alpha,
        "noct": raw["noct"],
        "fitted": {
            "photocurrent_a": c.iph,
            "saturation_current_a": c.i0,
            "ideality_factor": n,
            "series_resistance_ohm": c.rs,
            "shunt_resistance_ohm": 1.0 / c.gsh if leaky else None,
            "activation_energy_ev": fit_activation_energy(ds, c, n),
        },
        "low_light": {
            "target_loss_pct": 100 * ds.low_light_loss,
            "target_label": raw["low_light"]["label"],
            "model_loss_pct": 100 * low_light_loss(c),
            "note": low_light_note,
        },
        "made_by": "python -m pv_model.fit_datasheet",
    }


def main():
    for path in sorted((HERE / "datasheets").glob("*.json")):
        result = fit(path)
        out = HERE / "params" / path.name
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        f, low = result["fitted"], result["low_light"]
        rsh = f["shunt_resistance_ohm"]
        print(result["name"])
        print(f"  Iph {f['photocurrent_a']:.4f} A   I0 {f['saturation_current_a']:.3e} A   n {f['ideality_factor']:.4f}")
        print(f"  Rs  {f['series_resistance_ohm']:.4f} ohm   Rsh {'none' if rsh is None else f'{rsh:.1f} ohm'}"
              f"   Ea {f['activation_energy_ev']:.4f} eV")
        print(f"  low-light loss {low['model_loss_pct']:.2f} % (target {low['target_loss_pct']:.1f} %, "
              f"{low['target_label']}): {low['note']}")
        print(f"  saved {out.relative_to(HERE.parent)}\n")


if __name__ == "__main__":
    main()
