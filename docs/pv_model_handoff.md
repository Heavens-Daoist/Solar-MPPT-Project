# PV model: how to use it (for B and E)

`get_iv_curve(irradiance, temperature)` returns one I-V curve of a Vikram Solar Eldora 50P. You don't need to know the physics to call it, but you do need to get the units right.

## Quick start

From the repo folder, with `pip install numpy scipy matplotlib pytest` done once:

```python
from pv_model import get_iv_curve, load_module, cell_temperature

curve = get_iv_curve(800, 45)               # W/m2, CELL temperature in deg C
curve.voltage, curve.current, curve.power   # arrays from 0 V to Voc
curve.isc, curve.voc                        # 2.461 A, 20.18 V
curve.vmp, curve.imp, curve.pmp             # 16.43 V, 2.252 A, 36.99 W
```

Inside a loop, load the panel once and use its methods. They are much faster than building a whole curve.

```python
pv = load_module()
pv.current(15.0, 800, 45)          # current in A at a panel voltage
pv.mpp(800, 45)                    # (Vmp, Imp, Pmp)
pv.operating_point(10.0, 800, 45)  # (V, I) when the panel feeds 10 ohm
```

## Units and limits

| Quantity | Unit | Accepted |
|---|---|---|
| irradiance | W/m² | 0 to 1400 |
| temperature | °C, of the **cells** | −40 to 85 |
| voltage | V at the panel terminals | 0 and up |
| current | A, positive out of the panel | negative above Voc |

- Kelvin raises an error with a hint. The MPPT notebook uses kelvin, so subtract 273.15.
- Air temperature is not cell temperature. Convert it with `cell_temperature(air, irradiance)`. In 35 °C air and full sun it returns 66 °C.
- At night (0 W/m²) every landmark is zero and nothing crashes.
- Missing values (NaN) raise an error, so clean the weather data first.

## For B: MPPT

`operating_point` replaces the bracketing solver. For an ideal buck converter with load R_load at duty cycle D:

```python
v, i = pv.operating_point(R_load / D**2, irradiance, temperature)
```

`pv.mpp(irradiance, temperature)[2]` is the true maximum power, for tracking efficiency. One call takes 20 to 40 microseconds, so 5000 steps cost 0.1 to 0.2 s.

What changes when you swap out the placeholder curve:

| | Placeholder curve | This model |
|---|---|---|
| Voc in dim light | stays the same | drops by 1.66 V from 1000 to 200 W/m² |
| Vmp in dim light | stays the same | drops by 0.92 V over the same range |
| Voc per °C | −0.075 V | −0.0675 V |
| Isc with heat | no change | +0.058 % per °C |
| Full-sun peak | 17.5 V, 2.70 A (assumed) | 17.89 V, 2.80 A (datasheet) |

The best voltage now moves when the sun does. As a handoff test, the P&O and IncCond code in `MPPTAlgorithms.ipynb` was run on this model with only the two panel functions swapped. Both still track at 98.8 to 99.8 % (SIMULATED).

One metric needs care. In the ramp test the best voltage drifts by 0.44 V over the last 500 steps, so the standard deviation of V now mixes ripple with drift. Use V − Vmp there. That gives 0.034 V for IncCond and 0.075 V for P&O.

For a 2.7 Ω load, the best duty cycle is 0.65 at 1000 W/m² and 0.30 at 200 W/m² (25 °C).

## For E: data and validation

- Datasheet values are in `pv_model/datasheets/`, each with its source and date. Fitted values are in `pv_model/params/`. They are kept apart on purpose.
- `results/pv_model/validation.csv` lists every comparison and says whether the fit had already used that number. Only the rows marked `no` test the model.
- `results/pv_model/mpp_table.csv` has Isc, Voc, Vmp, Imp and Pmp for 100 to 1000 W/m² and 0 to 75 °C.
- [pv_model_benchmark.md](pv_model_benchmark.md) compares the model with panels measured in a lab. Those measurements are in `pv_model/measured/`, with sources, so you can test other models on them too.
- For energy totals on dull days, remember that the model reads high in dim light: about 6 % at 200 W/m² on the lab's panels.
- Assumptions, known errors and their likely causes are in [pv_model_limitations.md](pv_model_limitations.md).
- Label anything computed with this model SIMULATED.

## Check your install

Two reference curves are saved in `results/pv_model/`: `reference_curve_stc.csv` (1000 W/m², 25 °C) and `reference_curve_800wm2_45c.csv`. Compare them with your own output:

```python
import numpy as np
from pv_model import load_module

ref = np.genfromtxt("results/pv_model/reference_curve_800wm2_45c.csv", delimiter=",", names=True)
mine = load_module().current(ref["voltage_v"], 800, 45)
print(abs(mine - ref["current_a"]).max())   # should be below 0.0001
```

Or run all the checks with `python -m pytest pv_model -q`.

## Using another panel

Copy a file in `pv_model/datasheets/`, change the numbers and the `id`, and run `python -m pv_model.fit_datasheet`. Then pass the new id: `get_iv_curve(800, 45, module="your_panel_id")`.

If the panel changes, or a function name or unit does, A will tell B and E before pushing it.
