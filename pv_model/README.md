# PV Modelling

This directory contains the photovoltaic modelling work for the Solar Energy
Harvesting System + MPPT project.

## Objectives

- Build a photovoltaic module model
- Implement the single-diode equivalent circuit
- Generate I-V and P-V characteristics
- Validate the model against a commercial module datasheet
- Study irradiance and temperature effects
- Provide a reusable PV model for the MPPT simulation

## Owner

Hirakjyoti Kalita

## Current Status

The model is finished. It matches the Vikram Solar Eldora 50P datasheet. The same method was checked against a Kyocera KC50T datasheet and against lab measurements of ten other panels ([benchmark](../docs/pv_model_benchmark.md)). The Eldora itself hasn't been measured yet.

| File | What it does |
|---|---|
| `single_diode.py` | the equation, the solver and the maximum power point |
| `fit_datasheet.py` | turns datasheet numbers into model parameters |
| `datasheets/` | what the makers printed, with sources |
| `params/` | the fitted parameters |
| `make_results.py` | rebuilds the tables and figures in `results/pv_model/` |
| `measured/` | lab measurements of real panels, with sources |
| `benchmark.py` | compares the model with them and rebuilds `results/benchmark/` |
| `tests/` | the checks |

Run these from the repo folder, one level up:

```bash
python -m pv_model.fit_datasheet
python -m pv_model.make_results
python -m pv_model.benchmark
python -m pytest pv_model -q
```

Start with the [handoff note](../docs/pv_model_handoff.md) to use the model, or the [build guide](../docs/BUILD_GUIDE.md) to understand it.
