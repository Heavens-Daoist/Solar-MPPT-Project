"""Single-diode model of a solar panel.

    I = Iph - I0*(exp((V + I*Rs)/a) - 1) - (V + I*Rs)*Gsh

    Iph  current made by light                 (A)
    I0   leakage current of the dark diode     (A)
    a    n * Ns * kT/q, how sharply the diode turns on (V)
    Rs   series resistance: metal and contacts (ohm)
    Gsh  1/Rsh, leakage across the junction    (S)

I is on both sides, so `solve_current` finds it with Newton's method.
Units: volts, amps, watts, W/m2. Temperature is always CELL temperature in deg C.
"""
import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from scipy.optimize import brentq

BOLTZMANN = 1.380649e-23    # J/K
CHARGE = 1.602176634e-19    # C
KELVIN = 273.15
G_REF = 1000.0              # W/m2, standard test conditions (STC)
T_REF = 25.0                # deg C, STC

IRRADIANCE_RANGE = (0.0, 1400.0)     # W/m2; sun past a cloud edge can beat 1000
TEMPERATURE_RANGE = (-40.0, 85.0)    # deg C, operating range on the datasheet

PARAMS_DIR = Path(__file__).parent / "params"
DEFAULT_MODULE = "vikram_eldora_50p"


@dataclass(frozen=True)
class Circuit:
    """The five numbers in the equation at one irradiance and one temperature."""
    iph: float
    i0: float
    rs: float
    gsh: float
    a: float


def solve_current(voltage, c, tol=1e-10, max_steps=100):
    """Current at a given terminal voltage (number or array), by Newton's method.

    We look for the I that makes this zero:

        f(I) = Iph - I0*(exp((V + I*Rs)/a) - 1) - (V + I*Rs)*Gsh - I

    f only falls and only bends downwards as I grows. A tangent to such a curve always
    crosses zero at or above the true root, so once we start above the root every step
    moves down towards it. It can't overshoot, which is why no damping is needed.
    """
    v = np.asarray(voltage, dtype=float)

    # Two ceilings on I, so the start is above the root: the light current, and the current
    # that would push the diode past the highest voltage the light can hold it at.
    diode_limit = c.a * math.log1p(c.iph / c.i0)
    i = np.full(v.shape, c.iph)
    if c.rs > 0:
        i = np.minimum(i, np.maximum(diode_limit - v, 0.0) / c.rs)
        # Far above Voc the current is large and negative. From zero, Newton would need a step
        # for every a/Rs amps, which can be hundreds, so start close to the answer instead.
        pushed_limit = c.a * np.log1p((c.iph + np.maximum(v, 0.0) / c.rs) / c.i0)
        i = np.minimum(i, (pushed_limit - v) / c.rs)

    for _ in range(max_steps):
        x = v + i * c.rs                        # voltage across the diode itself
        diode = c.i0 * np.exp(x / c.a)
        f = c.iph - (diode - c.i0) - x * c.gsh - i
        slope = -c.rs * (diode / c.a + c.gsh) - 1.0
        step = f / slope
        i = i - step
        if np.all(np.abs(step) < tol):
            return i if i.ndim else float(i)
    raise RuntimeError(f"Newton did not settle in {max_steps} steps for V={voltage}")


def open_circuit_voltage(c):
    """Voltage where all the light current drains through the diode and the leakage path."""
    if c.iph <= 0:
        return 0.0
    ceiling = c.a * math.log1p(c.iph / c.i0) + 1e-6
    return brentq(lambda x: c.iph - c.i0 * math.expm1(x / c.a) - x * c.gsh, 0.0, ceiling, xtol=1e-12)


def max_power_point(c):
    """(Vmp, Imp) for one circuit.

    Use x, the voltage across the diode, as the variable. Then nothing is implicit:

        I(x) = Iph - I0*(exp(x/a) - 1) - Gsh*x      and      V(x) = x - Rs*I(x)

    and the top of the power curve is where dP/dx = 0.
    """
    if c.iph <= 0:
        return 0.0, 0.0

    def current(x):
        return c.iph - c.i0 * math.expm1(x / c.a) - c.gsh * x

    def dp_dx(x):
        i = current(x)
        di = -c.i0 / c.a * math.exp(x / c.a) - c.gsh
        return di * (x - c.rs * i) + i * (1.0 - c.rs * di)

    x = brentq(dp_dx, 0.0, open_circuit_voltage(c), xtol=1e-12)
    return x - c.rs * current(x), current(x)


@dataclass(frozen=True)
class IVCurve:
    """One I-V curve and its landmarks. Arrays run from V = 0 to V = Voc."""
    irradiance: float
    temperature: float
    voltage: np.ndarray
    current: np.ndarray
    power: np.ndarray
    isc: float
    voc: float
    vmp: float
    imp: float
    pmp: float

    @property
    def fill_factor(self):
        """How square the curve is: Pmp / (Voc * Isc)."""
        return self.pmp / (self.voc * self.isc) if self.pmp > 0 else 0.0


@dataclass(frozen=True)
class PVModule:
    """A panel: five circuit values at STC plus how they move with sun and heat."""
    id: str
    name: str
    cells: int       # cells in series
    iph: float       # A at STC
    i0: float        # A at STC
    n: float         # ideality factor
    rs: float        # ohm
    gsh: float       # S at 1000 W/m2
    ea: float        # eV, sets how fast I0 grows with temperature
    alpha: float     # A/C, temperature coefficient of the light current
    noct: float      # deg C

    def circuit(self, irradiance=G_REF, temperature=T_REF):
        """Move the STC values to another irradiance (W/m2) and cell temperature (deg C)."""
        _check_inputs(irradiance, temperature)
        sun = irradiance / G_REF
        t, t_ref = temperature + KELVIN, T_REF + KELVIN
        growth = (t / t_ref) ** 3 * math.exp(self.ea * CHARGE / (self.n * BOLTZMANN) * (1 / t_ref - 1 / t))
        return Circuit(
            iph=sun * (self.iph + self.alpha * (temperature - T_REF)),
            i0=self.i0 * growth,
            rs=self.rs,
            gsh=self.gsh * sun,
            a=self.n * self.cells * BOLTZMANN * t / CHARGE,
        )

    def current(self, voltage, irradiance=G_REF, temperature=T_REF):
        """Current (A) at a terminal voltage. Goes negative past Voc, as a real panel does."""
        return solve_current(voltage, self.circuit(irradiance, temperature))

    def mpp(self, irradiance=G_REF, temperature=T_REF):
        """(Vmp, Imp, Pmp): the target an MPPT algorithm is trying to reach."""
        v, i = max_power_point(self.circuit(irradiance, temperature))
        return v, i, v * i

    def operating_point(self, resistance, irradiance=G_REF, temperature=T_REF):
        """(V, I) where the panel settles when it feeds a resistance in ohms.

        For a buck converter feeding R_load at duty cycle D, pass resistance = R_load / D**2.
        """
        if not resistance > 0:
            raise ValueError("resistance must be above 0 ohm")
        c = self.circuit(irradiance, temperature)
        # A load is just more series resistance with the far end shorted, so the same solver works.
        i = solve_current(0.0, replace(c, rs=c.rs + resistance))
        return i * resistance, i

    def iv_curve(self, irradiance=G_REF, temperature=T_REF, points=200):
        """The full curve from short circuit to open circuit, as an IVCurve."""
        c = self.circuit(irradiance, temperature)
        voc = open_circuit_voltage(c)
        v = np.linspace(0.0, voc, points)
        i = solve_current(v, c)
        vmp, imp = max_power_point(c)
        return IVCurve(irradiance, temperature, v, i, v * i, float(i[0]), voc, vmp, imp, vmp * imp)


def _check_inputs(irradiance, temperature):
    lo, hi = IRRADIANCE_RANGE
    if not lo <= irradiance <= hi:
        raise ValueError(f"irradiance={irradiance} W/m2 is outside {lo:g} to {hi:g}")
    lo, hi = TEMPERATURE_RANGE
    if not lo <= temperature <= hi:
        hint = " That looks like kelvin; subtract 273.15." if 200 < temperature < 400 else ""
        raise ValueError(f"temperature={temperature} is outside {lo:g} to {hi:g} deg C (cell temperature).{hint}")


def cell_temperature(air_temperature, irradiance, noct=45.0):
    """Estimate cell temperature from air temperature (deg C) and irradiance (W/m2).

    NOCT is how hot the cells get at 800 W/m2 in 20 deg C air with a 1 m/s breeze. This
    scales that rise with the sun. It ignores the actual wind, so expect a few degrees of error.
    """
    return air_temperature + (noct - 20.0) * irradiance / 800.0


def load_module(module=DEFAULT_MODULE):
    """Read a fitted panel from pv_model/params/."""
    path = PARAMS_DIR / f"{module}.json"
    if not path.exists():
        known = ", ".join(sorted(p.stem for p in PARAMS_DIR.glob("*.json")))
        raise ValueError(f"no fitted panel called '{module}'. Available: {known}")
    d = json.loads(path.read_text(encoding="utf-8"))
    f = d["fitted"]
    rsh = f["shunt_resistance_ohm"]
    return PVModule(
        id=d["id"], name=d["name"], cells=d["cells_in_series"],
        iph=f["photocurrent_a"], i0=f["saturation_current_a"], n=f["ideality_factor"],
        rs=f["series_resistance_ohm"], gsh=0.0 if rsh is None else 1.0 / rsh,
        ea=f["activation_energy_ev"], alpha=d["isc_temperature_coefficient_a_per_c"], noct=d["noct"],
    )


def get_iv_curve(irradiance, temperature, module=DEFAULT_MODULE, points=200):
    """I-V curve of a fitted panel at an irradiance (W/m2) and cell temperature (deg C)."""
    return load_module(module).iv_curve(irradiance, temperature, points)
