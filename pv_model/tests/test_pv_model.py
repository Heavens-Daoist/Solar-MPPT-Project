"""Checks for the PV model. Run from the repo root:  python -m pytest pv_model -q"""
import json
import math

import numpy as np
import pytest
from scipy.optimize import brentq

from pv_model import cell_temperature, get_iv_curve, load_module
from pv_model import fit_datasheet as fd
from pv_model.single_diode import (
    BOLTZMANN, CHARGE, Circuit, max_power_point, open_circuit_voltage, solve_current,
)

PANELS = ["vikram_eldora_50p", "kyocera_kc50t"]
SUN = [50, 200, 400, 600, 800, 1000, 1200]
HEAT = [-10, 0, 25, 45, 60, 85]


def equation(v, i, c):
    """What is left over when (V, I) goes into the single-diode equation. Zero is a solution."""
    x = v + i * c.rs
    return c.iph - c.i0 * np.expm1(x / c.a) - x * c.gsh - i


# --- the solver ---------------------------------------------------------------------------

@pytest.mark.parametrize("panel", PANELS)
def test_every_point_satisfies_the_equation(panel):
    pv = load_module(panel)
    for g in SUN:
        for t in HEAT:
            c = pv.circuit(g, t)
            v = np.linspace(0, 1.05 * open_circuit_voltage(c), 60)
            assert np.max(np.abs(equation(v, solve_current(v, c), c))) < 1e-9


def test_newton_agrees_with_a_bracketing_solver():
    c = load_module().circuit(800, 45)
    for v in np.linspace(0, 20, 21):
        slow = brentq(lambda i: equation(v, i, c), -10, 10, xtol=1e-13)
        assert solve_current(v, c) == pytest.approx(slow, abs=1e-9)


def test_newton_agrees_with_the_explicit_form():
    """Pick the diode voltage x first and both I and V follow with no solving at all."""
    c = load_module().circuit(600, 35)
    x = np.linspace(0.5, open_circuit_voltage(c), 100)
    i = c.iph - c.i0 * np.expm1(x / c.a) - c.gsh * x
    v = x - i * c.rs
    assert np.allclose(solve_current(v, c), i, atol=1e-9)


def test_reduces_to_the_ideal_diode_without_resistances():
    c = Circuit(iph=3.0, i0=1e-9, rs=0.0, gsh=0.0, a=1.0)
    v = np.array([0.0, 10.0, 20.0])
    assert np.allclose(solve_current(v, c), 3.0 - 1e-9 * np.expm1(v))


def test_newton_settles_for_odd_parameters():
    rng = np.random.default_rng(0)
    for _ in range(300):
        c = Circuit(iph=rng.uniform(0.01, 10), i0=10 ** rng.uniform(-12, -6), rs=rng.uniform(0, 2),
                    gsh=rng.uniform(0, 0.02), a=rng.uniform(0.5, 3))
        v = np.linspace(0, open_circuit_voltage(c), 20)
        assert np.max(np.abs(equation(v, solve_current(v, c), c))) < 1e-8


def test_newton_settles_far_above_open_circuit():
    """A simulation can ask for a silly voltage. Up there each step is only about a/Rs amps, so it needs many."""
    for g, t in ((0, 25), (200, 25), (1000, 25), (1400, -40)):
        c = load_module().circuit(g, t)
        v = np.array([30.0, 130.0, 500.0])
        i = solve_current(v, c)
        assert np.all(i < 0)
        assert np.max(np.abs(equation(v, i, c) / i)) < 1e-9


def test_max_power_point_beats_a_fine_sweep():
    pv = load_module()
    for g in SUN:
        for t in HEAT:
            curve = pv.iv_curve(g, t, points=4001)
            assert curve.pmp >= curve.power.max() - 1e-12
            assert curve.pmp == pytest.approx(curve.power.max(), rel=1e-5)


# --- the fit ------------------------------------------------------------------------------

@pytest.mark.parametrize("panel", PANELS)
def test_stc_matches_the_datasheet(panel):
    stc = json.loads((fd.HERE / "datasheets" / f"{panel}.json").read_text(encoding="utf-8"))["stc"]
    curve = get_iv_curve(1000, 25, module=panel)
    for name in ("isc", "voc", "vmp", "imp"):
        assert getattr(curve, name) == pytest.approx(stc[name], rel=1e-6)


@pytest.mark.parametrize("panel", PANELS)
def test_saved_parameters_are_what_the_fit_gives(panel):
    """Fails if someone edits params/ by hand or changes the fit without re-running it."""
    fresh = fd.fit(fd.HERE / "datasheets" / f"{panel}.json")["fitted"]
    saved = json.loads((fd.HERE / "params" / f"{panel}.json").read_text(encoding="utf-8"))["fitted"]
    for name, value in fresh.items():
        assert saved[name] == (None if value is None else pytest.approx(value, rel=1e-6))


def test_voc_falls_at_the_datasheet_rate():
    pv = load_module()
    drop = (pv.iv_curve(1000, 50).voc - pv.iv_curve(1000, 25).voc) / 25
    assert drop == pytest.approx(-0.0031 * 21.77, rel=1e-6)


def test_dim_light_costs_the_share_in_the_datasheet_file():
    """Goes through the public functions, so it also checks that Gsh shrinks with the sun."""
    pv = load_module()
    sheet = json.loads((fd.HERE / "datasheets" / f"{pv.id}.json").read_text(encoding="utf-8"))
    kept = 1 - sheet["low_light"]["efficiency_loss_pct"] / 100
    assert pv.mpp(200, 25)[2] / (0.2 * pv.mpp(1000, 25)[2]) == pytest.approx(kept, abs=1e-6)


@pytest.mark.parametrize("panel", PANELS)
def test_parameters_are_physical(panel):
    pv = load_module(panel)
    assert 1.0 <= pv.n <= 2.0
    assert pv.rs > 0 and pv.gsh >= 0 and pv.i0 > 0
    assert 1.0 < pv.ea < 1.25    # silicon's band gap is 1.12 eV


def test_fit_matches_nrels_published_kc200gt():
    """NREL's CEC list gives a_ref, Rs, Rsh and IL for the Kyocera KC200GT.

    Hand our fit the same four datasheet points and the same n, and it should return the rest.
    Values: SAM CEC module library, release 2018.11.11 r2, as shipped with pvlib 0.16.2.
    """
    sheet = fd.Datasheet(cells=54, isc=8.21, voc=32.9, vmp=26.3, imp=7.61, alpha=0, beta=0, low_light_loss=0)
    n = 1.428123 / fd.thermal_slope(1.0, 54)
    c = fd.fit_at_stc(sheet, n)
    assert c.rs == pytest.approx(0.325514, rel=1e-3)
    assert 1 / c.gsh == pytest.approx(171.605301, rel=1e-3)
    assert c.iph == pytest.approx(8.225574, rel=1e-5)


def test_villalvas_published_kc200gt_numbers_give_his_power():
    """Table II of Villalva et al. 2009: these five values should give 200.143 W."""
    c = Circuit(iph=8.214, i0=9.825e-8, rs=0.221, gsh=1 / 415.405, a=1.3 * 54 * BOLTZMANN * 298.15 / CHARGE)
    v, i = max_power_point(c)
    assert v * i == pytest.approx(200.143, abs=0.05)


# --- numbers the fit never saw ------------------------------------------------------------

def test_kc50t_second_datasheet_point():
    """800 W/m2 and 47 C is printed on the sheet but not used in the fit."""
    sheet = json.loads((fd.HERE / "datasheets" / "kyocera_kc50t.json").read_text(encoding="utf-8"))["second_point"]
    curve = get_iv_curve(sheet["irradiance"], sheet["cell_temperature"], module="kyocera_kc50t")
    for name in ("isc", "voc", "vmp", "imp", "pmp"):
        assert getattr(curve, name) == pytest.approx(sheet[name], rel=0.025)


def test_power_temperature_coefficient_is_close():
    """Datasheet: -0.41 %/C. The fit doesn't use it. The model lands near -0.37."""
    pv = load_module()
    gamma = (pv.mpp(1000, 50)[2] / pv.mpp(1000, 25)[2] - 1) / 25 * 100
    assert gamma == pytest.approx(-0.41, abs=0.05)


# --- behaviour a panel must show ----------------------------------------------------------

def test_current_follows_light_and_voltage_follows_heat():
    pv = load_module()
    dim, bright, hot = pv.iv_curve(500, 25), pv.iv_curve(1000, 25), pv.iv_curve(1000, 60)
    assert dim.isc / bright.isc == pytest.approx(0.5, rel=0.01)
    assert 0.95 < dim.voc / bright.voc < 1.0
    assert hot.voc < bright.voc and hot.pmp < bright.pmp and hot.isc > bright.isc


def test_load_line():
    pv = load_module()
    v, i = pv.operating_point(10.0, 800, 45)
    assert v / i == pytest.approx(10.0)
    assert i == pytest.approx(pv.current(v, 800, 45), abs=1e-9)
    vmp, imp, _ = pv.mpp(800, 45)
    assert pv.operating_point(vmp / imp, 800, 45) == pytest.approx((vmp, imp), rel=1e-6)


def test_night_gives_zero_without_crashing():
    curve = get_iv_curve(0, 20)
    assert curve.pmp == curve.voc == curve.isc == curve.fill_factor == 0
    assert load_module().current(12.0, 0, 20) < 0    # in the dark it draws current, like any diode


@pytest.mark.parametrize("sun, heat", [(-1, 25), (5000, 25), (math.nan, 25), (800, 298.15), (800, math.nan)])
def test_bad_inputs_are_refused(sun, heat):
    with pytest.raises(ValueError):
        get_iv_curve(sun, heat)


def test_kelvin_gets_a_hint():
    with pytest.raises(ValueError, match="kelvin"):
        get_iv_curve(800, 298.15)


def test_cell_temperature_at_noct_conditions():
    assert cell_temperature(20, 800, noct=45) == 45
    assert cell_temperature(30, 0) == 30


# --- against an independent library, when it is installed ---------------------------------

@pytest.mark.parametrize("panel", PANELS)
def test_against_pvlib(panel):
    pvsystem = pytest.importorskip("pvlib").pvsystem
    pv = load_module(panel)
    for g in SUN:
        for t in HEAT:
            c = pv.circuit(g, t)
            rsh = 1 / c.gsh if c.gsh else np.inf
            curve = pv.iv_curve(g, t)
            theirs = pvsystem.i_from_v(curve.voltage, c.iph, c.i0, c.rs, rsh, c.a, method="lambertw")
            assert np.allclose(curve.current, theirs, atol=1e-9)
            peak = pvsystem.singlediode(c.iph, c.i0, c.rs, rsh, c.a)
            assert curve.pmp == pytest.approx(float(peak["p_mp"]), rel=1e-9)
