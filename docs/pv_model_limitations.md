# PV model: assumptions and limitations

The model reproduces the Eldora 50P datasheet at standard test conditions and is within about 2 % of a second panel's datasheet at 800 W/m² and 47 °C. It has not been compared with a measured panel. Until that happens, treat its output as SIMULATED.

## What was assumed

| Assumption | Why | If it's wrong |
|---|---|---|
| The panel matches its datasheet. | Nothing has been measured yet. | The maker allows ±3 % on voltages and currents and up to +4.99 W on power. This is probably the largest error. |
| Efficiency at 200 W/m² is 5 % below its value at 1000 W/m². | The 50P sheet has no low-light figure. This is Vikram's figure for the 60-cell Eldora Prime. | Between 3 % and 8 %, power moves by 1.4 % at 800 W/m², 45 °C and by 5 % at 200 W/m², 25 °C. See `results/pv_model/sensitivity.csv`. |
| Rs is constant. | Standard practice for this model. | Metal resistance rises with heat, so the model loses too little power when hot. |
| Rsh is proportional to 1/irradiance. | Empirical rule from De Soto and others (2006). | Affects dim light most. |
| The light current is proportional to irradiance. | Holds well for silicon. | Ignores changes in the colour of sunlight and reflection at low sun angles. |
| All 36 cells are identical and evenly lit. | Lets one diode stand for the whole panel. | Any shade breaks it. See below. |
| Cell temperature is known. | It is an input. | 5 °C of error moves Voc by 0.34 V and power by about 0.9 W in full sun. |

`cell_temperature()` estimates the last one from air temperature with the NOCT rule. It ignores real wind speed, so expect a few degrees of error.

## Where the model is off, and why

| Check (not used in the fit) | Datasheet | Model | Error |
|---|---|---|---|
| KC50T power at 800 W/m², 47 °C | 38 W | 38.71 W | +1.9 % |
| KC50T best voltage at 800 W/m², 47 °C | 15.3 V | 15.60 V | +1.9 % |
| KC50T power at 200 W/m², 25 °C | 10.15 W | 10.50 W | +3.4 % |
| Eldora 50P power lost per °C | 0.41 % | 0.37 % | 0.04 points too small |

All four errors point the same way: the model is slightly generous in heat and in dim light.

**Dim light.** A real cell has a second kind of recombination, inside the junction itself, with an ideality factor near 2. It takes a bigger share of the current when the light is weak. A single diode with one n can't show that. A two-diode model could, but it has more unknowns than these datasheets can settle. (INFERRED from diode theory. We haven't tested it here.)

**Heat.** The datasheet's own numbers explain most of this. Vikram gives −0.31 % per °C for Voc and −0.41 % for power. The gap between them means the curve must also lose squareness quickly, and a constant Rs can't do that fully.

There is also a hint that the datasheet flatters the panel. For the 60-cell Eldora VSP.60.AAA.05, Vikram prints −0.29 % per °C for Voc. The CEC module list, which is based on lab tests, has −0.328 %. If the 50P is similar, its voltage on a hot afternoon will be 1 to 2 % lower than this model says. (INFERRED.)

**Does it matter for MPPT?** Not for comparing algorithms. P&O and Incremental Conductance only see the shape of the curve and where its peak moves, and both are realistic. It matters for energy totals and for sizing hardware near a limit. Leave at least 5 % margin there.

## What the model can't do

- **Partial shading.** The 50P has two bypass diodes. With one part shaded, a real power curve can have two peaks. This model always has one, so it can't show an MPPT algorithm getting stuck on the wrong one.
- **Fast changes.** Each call is a steady state. Panel capacitance and warm-up time are missing.
- **Voltages below zero.** There is no reverse breakdown.
- **Ageing, dirt and mismatch between cells.**

## Valid range

| Input | Accepted | Checked against a datasheet |
|---|---|---|
| Irradiance | 0 to 1400 W/m² | 200, 800 and 1000 W/m² |
| Cell temperature | −40 to 85 °C | 25 to 50 °C |

Values outside the accepted range raise a `ValueError`. Values inside it but far from the checked ones are extrapolation.

## What would improve it

1. Trace the I-V curve of the actual panel and record its cell temperature and irradiance. Then refit to those points.
2. Trace it again at low light, which replaces the borrowed 5 %.
3. Trace it cold and hot, which replaces the datasheet's temperature coefficients.
