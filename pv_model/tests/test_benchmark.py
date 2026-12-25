"""Checks for the comparison with measured panels. Run from the repo root:  python -m pytest pv_model -q"""
import csv
import hashlib

import numpy as np
import pytest

from pv_model import benchmark as bm
from pv_model import fit_datasheet as fd
from pv_model.single_diode import Circuit

LAB = bm.read_lab_panels()
RUNS = {name: bm.compare(panel) for name, panel in LAB.items()}
POLY = [name for name in LAB if LAB[name]["technology"] == bm.POLY]
SUNNY = [r for name in POLY for r in bm.predicted(RUNS[name], 600)]


# --- is the measured data intact? ---------------------------------------------------------

@pytest.mark.parametrize("name, fingerprint", [
    ("nrel_lab_matrix.csv", "20b4f12be040d3e3"),
    ("nrel_lab_panels.csv", "80e4c97fbdcb42e9"),
    ("photowatt_pwp201.csv", "0b8eb7e69e7c6d23"),
])
def test_nobody_edited_the_measurements(name, fingerprint):
    """Measurements don't change. If you replaced a file on purpose, put its new fingerprint here."""
    text = (bm.MEASURED / name).read_text(encoding="utf-8")
    assert hashlib.sha256(text.encode()).hexdigest()[:16] == fingerprint


def test_lab_table_is_complete_and_consistent():
    assert len(LAB) == 10 and len(POLY) == 6
    for panel in LAB.values():
        assert len(panel["points"]) == 18
        for lab in panel["points"].values():
            assert lab["pmp"] == pytest.approx(lab["vmp"] * lab["imp"], rel=0.005)    # both were rounded
            assert lab["vmp"] < lab["voc"] and lab["imp"] < lab["isc"]


def test_pwp201_points_and_equation_give_the_published_error():
    """Published fit: PMC8045010, table 7, 2.425075 mA. One wrong digit in a point would move it."""
    v, i = bm.read_curve()
    published = Circuit(iph=1.030514, i0=3.482263e-6, rs=1.201271, gsh=1 / 981.98225,
                        a=fd.thermal_slope(1.35119, 36, 45.0))
    assert len(v) == 25
    assert 1000 * bm.rms(bm.equation_error(published, v, i)) == pytest.approx(2.425075, abs=2e-5)


# --- how good is the model? ---------------------------------------------------------------

def test_strong_sun_power_is_within_the_labs_uncertainty():
    assert len(SUNNY) == 66
    assert bm.rms(r["error"] for r in SUNNY) < 1.1
    assert max(abs(r["error"]) for r in SUNNY) < 2.8


def test_strong_sun_voltage_is_right_to_a_fifth_of_a_volt():
    assert max(abs(r["v"] - r["lab_v"]) for r in SUNNY) < 0.2


@pytest.mark.parametrize("name", POLY)
def test_polycrystalline_panels_score_no_worse_than_nrels_model(name):
    assert bm.weighted(RUNS[name]) < bm.weighted(RUNS[name], "standard_error")


def test_dim_light_error_is_still_what_the_docs_say():
    """The known weak spot. If this fails because it got better, update the docs."""
    dim = [bm.at(RUNS[name], 200, 25)["error"] for name in POLY]
    assert np.mean(dim) == pytest.approx(6.3, abs=0.1)
    assert min(dim) == pytest.approx(1.4, abs=0.1) and max(dim) == pytest.approx(8.3, abs=0.1)


def test_curve_shape_from_four_landmarks():
    v, i = bm.read_curve()
    assert bm.rms(bm.current_error(bm.curve_from_landmarks(), v, i)) / bm.PWP201["isc"] < 0.01


def test_best_possible_curve_matches_the_best_published_fit():
    v, i = bm.read_curve()
    best = bm.best_fit(bm.equation_error, v, i)
    assert 1000 * bm.rms(bm.equation_error(best, v, i)) == pytest.approx(2.425075, abs=2e-6)
    assert best.rs == pytest.approx(1.201271, rel=1e-4)
    assert 1 / best.gsh == pytest.approx(981.982, rel=1e-3)


# --- is NREL's model being run fairly? ----------------------------------------------------

def test_our_version_of_nrels_model_matches_pvlib():
    pvsystem = pytest.importorskip("pvlib").pvsystem
    for panel in LAB.values():
        stc = panel["points"][bm.STC]
        for g, t in panel["points"]:
            iph, i0, rs, rsh, a = pvsystem.calcparams_cec(
                g, t, alpha_sc=panel["isc_pct_per_c"] / 100 * stc["isc"], a_ref=panel["cec_a_v"], I_L_ref=panel["cec_il_a"],
                I_o_ref=panel["cec_i0_a"], R_sh_ref=panel["cec_rsh_ohm"], R_s=panel["cec_rs_ohm"], Adjust=panel["cec_adjust_pct"])
            c = bm.standard_circuit(panel, g, t)
            assert (c.iph, c.i0, c.rs, 1 / c.gsh, c.a) == pytest.approx((iph, i0, rs, rsh, a), rel=1e-6)


def test_saved_nrel_numbers_are_what_nrels_solver_gives():
    pytest.importorskip("pvlib")
    pytest.importorskip("PySAM")
    for panel in LAB.values():
        for key, value in bm.fit_standard_model(panel).items():
            assert panel[key] == pytest.approx(value, rel=1e-4)


# --- are the saved tables up to date? -----------------------------------------------------

def test_saved_tables_match_the_code(tmp_path, monkeypatch):
    """Fails if the model or the data changes and nobody re-runs the benchmark."""
    monkeypatch.setattr(bm, "OUT", tmp_path)
    bm.lab_tables()
    bm.dim_light_options()
    bm.leak_rules()
    bm.curve_table()
    fresh = sorted(tmp_path.iterdir())
    assert len(fresh) == 6
    for path in fresh:
        saved = fd.HERE.parent / "results" / "benchmark" / path.name
        now, then = (list(csv.reader(p.read_text(encoding="utf-8").splitlines())) for p in (path, saved))
        assert len(now) == len(then)
        for a, b in zip(now, then):
            assert [as_number(x) for x in a] == pytest.approx([as_number(x) for x in b], abs=0.011), path.name


def as_number(cell):
    """Tables mix words and numbers, and another computer may round the last digit the other way."""
    try:
        return float(cell)
    except ValueError:
        return sum(map(ord, cell))
