# Measured data

Other people measured everything in this folder on real panels. None of it comes from our own hardware.

| File | What it holds | Measured by |
|---|---|---|
| `nrel_lab_matrix.csv` | Isc, Voc, Imp, Vmp and Pmp of ten silicon panels at 18 mixes of sunlight and cell temperature | a test lab, for NREL |
| `nrel_lab_panels.csv` | each panel's type and temperature coefficients. The `cec_` columns are fitted, see below. | the same lab |
| `photowatt_pwp201.csv` | 25 points of one I-V curve: 36 cells, 45 °C, 1000 W/m² | Easwarakhanthan and others, 1986 |

## The NREL panels

The data were collected by NREL, Sandia Labs and CFV Solar during 2012-2014 and published by NREL in 2014 (W. Marion and others, NREL/TP-5200-61610, data at [doi:10.21948/1811521](https://doi.org/10.21948/1811521)). Anton Driesse of PV Performance Labs repackaged them as text files in [pvpltools](https://github.com/pvplabs/pvpltools), and the numbers here were copied from those files. pvpltools is licensed GPL-3.0, so the same licence covers the two `nrel_` files.

The lab used a flash simulator, a lamp that lights the panel for a moment so it can't warm up. Its stated uncertainty for silicon panels is ±2.8 % on Pmp, ±2.3 % on Isc and Imp, ±0.3 % on Voc and ±0.7 % on Vmp.

NREL writes "multi-crystalline" where the table here says polycrystalline. It means the same thing. NREL doesn't name the makers. The four 46 W panels have almost the same numbers as each other, and so do the two 81 W ones, so these are probably two products and not six (INFERRED).

The `cec_` columns belong to NREL's six-parameter model. The first six came out of NREL's own solver, through pvlib 0.16.2 and NREL-PySAM 8.0.0; `fit_standard_model()` in `pv_model/benchmark.py` repeats that. The last one is the error NREL published for the same model and panel, in A. Dobos and J. Freeman, [NREL/CP-6A20-68637](https://nrel.gov/docs/fy19osti/68637.pdf).

## The Photowatt curve

The points are from table A1 of Y. Bouali and B. Alamri, "Parameter Extraction for Photovoltaic Models with Flood-Algorithm-Based Optimization", [Mathematics 13(1), 19](https://www.mdpi.com/2227-7390/13/1/19). The last four lie past open circuit, so their currents are negative.

Many papers fit this curve. Their best error with the usual formula is 2.425 mA, and our equation gives the same number on this file, which confirms the points were copied correctly.
