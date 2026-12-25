# PV model: benchmark against measured panels

We tested the model on measurements that other people made on real panels. From 600 W/m² up, its power for polycrystalline panels like ours is 1.1 % off (RMS) and 2.6 % off at worst. The lab's own uncertainty is ±2.8 %. In dim light it promises too much: about 6 % at 200 W/m² and 11 % at 100 W/m².

The Eldora 50P itself is not among these panels. Nobody has measured it yet.

To repeat everything here, run `python -m pv_model.benchmark` from the repo folder. It takes a few seconds.

## What we compared with

**Ten panels measured in a lab for NREL.** Each one was measured at 18 mixes of sunlight (100 to 1100 W/m²) and cell temperature (15 to 65 °C). Six are polycrystalline like the Eldora (NREL writes multi-crystalline, which is the same thing). Four of those are nearly its size: 36 cells, 46 W, 22.0 V, 2.74 A.

For each panel our fit got what a datasheet would give it: Isc, Voc, Vmp and Imp at 1000 W/m² and 25 °C, and two temperature coefficients. It also used our assumed 5 % low-light loss. The other 17 conditions were predicted.

**NREL's own model.** This is the six-parameter CEC model from their SAM software. NREL's solver fitted it to the same numbers, so both models sat the same exam.

**A classic measured curve.** The Photowatt PWP201 has 36 cells and was measured at 25 points along one curve. Many papers use it to compare ways of fitting this equation.

## Power

![Curves drawn by the model for a 46 W panel, with the lab's points on top](../results/benchmark/lab_curves.png)

This is mSi0166, one of the two 46 W panels where our model does worst.

| Panel | Type | Our error | NREL's model, run here | NREL's model, as published |
|---|---|---|---|---|
| mSi0166 | polycrystalline, 46 W | 1.68 % | 1.83 % | 1.83 % |
| mSi0188 | polycrystalline, 46 W | 1.68 % | 2.01 % | 1.68 % |
| mSi0247 | polycrystalline, 46 W | 1.22 % | 1.95 % | 1.92 % |
| mSi0251 | polycrystalline, 46 W | 1.15 % | 1.94 % | 1.92 % |
| mSi460A8 | polycrystalline, 81 W | 0.72 % | 1.87 % | 1.82 % |
| mSi460BB | polycrystalline, 81 W | 0.73 % | 1.50 % | 1.48 % |
| xSi11246 | monocrystalline, 77 W | 2.94 % | 1.37 % | 0.86 % |
| xSi12922 | monocrystalline, 82 W | 0.84 % | 0.76 % | 0.57 % |
| HIT05662 | heterojunction, 218 W | 0.85 % | 0.69 % | 0.52 % |
| HIT05667 | heterojunction, 214 W | 0.63 % | 0.81 % | 0.67 % |

The error is NREL's score: the average size of the power error, with each condition counted by its sunlight. Their paper describes it in words and prints no formula. Ours gives their published figure to within 0.05 points on five of the six polycrystalline panels.

Our fit has the lower error on all six polycrystalline panels. NREL's is better on three of the other four, so don't use this fit on a monocrystalline panel without checking it.

## Sunlight and heat

![Power error against sunlight for both models](../results/benchmark/power_error.png)

These are the six polycrystalline panels, without the one condition the fit was given.

| Sunlight | Our power error, average | Lowest to highest | NREL's model, average | Our Vmp error, average |
|---|---|---|---|---|
| 1100 W/m² | +0.1 % | −0.7 to +1.3 % | −0.6 % | +0.02 V |
| 1000 W/m² | +0.1 % | −1.0 to +1.5 % | −0.4 % | +0.02 V |
| 800 W/m² | +0.5 % | −1.2 to +1.7 % | +0.9 % | +0.02 V |
| 600 W/m² | +1.2 % | −1.1 to +2.6 % | +2.6 % | +0.04 V |
| 400 W/m² | +2.5 % | −0.5 to +4.5 % | +5.0 % | +0.12 V |
| 200 W/m² | +6.2 % | +0.9 to +10.0 % | +10.1 % | +0.36 V |
| 100 W/m² | +11.5 % | +1.8 to +16.2 % | +16.8 % | +0.81 V |

Heat is not a problem. At 1000 W/m² and 65 °C the six panels land between −0.9 and +1.5 %.

The best voltage, which is what an MPPT algorithm hunts for, is within 0.25 V of the lab's from 400 W/m² up.

## Curve shape

![The PWP201's 25 measured points, our curve and the error along it](../results/benchmark/pwp201_curve.png)

Given four landmarks of this curve and the 5 % figure, our fit draws the rest with an RMS error of 9.8 mA, which is 1 % of Isc. When all five numbers are free, the same equation gets to 2.05 mA. The difference is the price of using a datasheet in place of a full curve.

The papers measure the error in a slightly different way. By their formula our best fit gives 2.425 mA, the same as the best ones published.

## What goes wrong in dim light

The two ends of the curve are fine. At 200 W/m² and 25 °C, Isc and Voc are both within 1 %. The knee between them is the problem. In the model the curve gets squarer as the light drops: on the 46 W panels its fill factor goes from 0.76 to 0.78. On the real ones it falls to 0.73.

**The direct cause is the 5 % low-light loss we borrowed** from a bigger Vikram panel. The fit makes the model lose exactly that much by 200 W/m². The lab measured the same thing on its own panels:

| Panels | Efficiency lost at 200 W/m² (MEASURED) |
|---|---|
| four polycrystalline, 46 W | 11 to 12 % |
| two polycrystalline, 81 W | 6 and 10 % |
| two monocrystalline | −2 and 2.5 % |
| two heterojunction | 2.6 % |

**The physics behind it is the leak through Rsh.** Our model follows De Soto's rule, where the leak shrinks in step with the sunlight. We ran the same panels again and changed only that rule:

| Leak | Error at 400 W/m² | at 200 W/m² | at 100 W/m² |
|---|---|---|---|
| shrinks with the sunlight (ours) | +2.5 % | +6.3 % | +11.7 % |
| stays the same | −0.5 % | −1.7 % | −6.4 % |

The real panels fall between the two. That suggests their leak does shrink in dim light, but by less than our rule says, so it takes a bigger share of a small current.

**Would a higher number than 5 % be better?** It helps the small panels and hurts one of the bigger ones:

| Assumed loss | Average error of the six (NREL's score) | Error at 200 W/m², average | Lowest to highest |
|---|---|---|---|
| 5 %, as now | 1.20 % | +6.3 % | +1.4 to +8.3 % |
| 8 % | 0.83 % | +3.0 % | −1.8 to +4.9 % |
| 10 % | 0.83 % | +1.4 % | −2.8 to +2.6 % |
| 12 % | 1.02 % | −0.2 % | −2.8 to +2.3 % |

**We left the Eldora at 5 %.** That is what its maker prints for a bigger Eldora, and changing it would change numbers the team already uses. If the Eldora behaves like the lab's 46 W panels, the 9.5 W the model gives at 200 W/m² is really about 8.8 W.

To try 10 %, change `efficiency_loss_pct` in `pv_model/datasheets/vikram_eldora_50p.json` and run `python -m pv_model.fit_datasheet`. Full-sun power stays at 50.1 W. Power at 800 W/m² and 45 °C drops from 37.0 to 36.5 W, and at 200 W/m² from 9.5 to 9.0 W.

## How far this goes

- The four 46 W panels have almost the same numbers as each other, and so do the two 81 W ones. They are probably two products, so count this as two tests and not six. (INFERRED. NREL doesn't name the makers.)
- A lab lamp is cleaner than the sky. Outdoors the light changes colour, wind moves the temperature and dirt covers the glass.
- None of these panels was shaded, and the model can't do shade anyway.

The test that would settle it is one curve in full sun and one in dim light, traced on the panel the team buys.

## Sources

- W. Marion and others, NREL/TP-5200-61610 (2014), data at [doi:10.21948/1811521](https://doi.org/10.21948/1811521). Repackaged by Anton Driesse in [pvpltools](https://github.com/pvplabs/pvpltools).
- A. Dobos and J. Freeman, [NREL/CP-6A20-68637](https://nrel.gov/docs/fy19osti/68637.pdf). The published errors of NREL's model.
- Y. Bouali and B. Alamri, [Mathematics 13(1), 19](https://www.mdpi.com/2227-7390/13/1/19), table A1. The 25 points of the PWP201, first measured by T. Easwarakhanthan and others in 1986.
- [arXiv:2005.06698](https://arxiv.org/pdf/2005.06698), table I. The PWP201's four landmarks.
- [PMC8045010](https://pmc.ncbi.nlm.nih.gov/articles/PMC8045010/), table 7. The best published fits of the PWP201.

Exact files, licences and uncertainties are in [pv_model/measured/](../pv_model/measured/README.md).
