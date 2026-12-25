#  Solar Energy Harvesting + MPPT

An end-to-end project exploring **solar PV energy harvesting and Maximum Power Point Tracking (MPPT)** , from solar-cell physics and mathematical modelling to Python simulation, MPPT algorithms, embedded C, and hardware.

###  Goals

* Understand **how and why solar cells work**.
* Build and validate a **single-diode PV model** in Python.
* Study how irradiance and temperature affect the **Maximum Power Point (MPP)**.
* Implement and compare **P&O and Incremental Conductance MPPT**.
* Understand and build the **buck converter** used to control the PV operating point.
* Deploy the selected MPPT algorithm on a **microcontroller using embedded C**.
* Test the system on hardware and compare **theoretical, simulated, datasheet, and measured results**.
* Document everything professionally and be able to **explain the entire system from first principles**.

**Core engineering chain:**
`PHYSICS → MODEL → SIMULATION → MPPT → FIRMWARE → HARDWARE → MEASUREMENT → VALIDATION`

The project follows the original Project C concept of taking solar modelling through MPPT and ultimately into embedded hardware. 

## PV panel model

`get_iv_curve(irradiance, temperature)` gives the current-voltage curve of a Vikram Solar Eldora 50P (50 W, 36 cells) for a chosen sunlight and cell temperature. It is a single-diode model fitted to the maker's datasheet.

![Curves from 200 to 1000 W/m²](results/pv_model/irradiance_sweep.png)

```python
from pv_model import get_iv_curve

curve = get_iv_curve(800, 45)              # W/m2, cell temperature in deg C
print(curve.vmp, curve.imp, curve.pmp)     # 16.43 V, 2.252 A, 36.99 W
```

**How good is it?** We tested the same method on lab measurements of six real polycrystalline panels, published by NREL. From 600 W/m² up, the predicted power is 1.1 % off (RMS), and the error is lower than that of NREL's own six-parameter model on all six panels. In dim light it reads high, by about 6 % at 200 W/m². The [benchmark](docs/pv_model_benchmark.md) has the full comparison. The Eldora 50P itself hasn't been measured yet.

![Model curves with lab measurements of a 46 W panel on top](results/benchmark/lab_curves.png)

**Run it** from this folder:

```bash
pip install numpy scipy matplotlib pytest
python -m pv_model.fit_datasheet     # datasheet values -> fitted parameters
python -m pv_model.make_results      # rebuilds results/pv_model/
python -m pv_model.benchmark         # compares with measured panels, rebuilds results/benchmark/
python -m pytest pv_model -q         # runs the checks
```

**Read more**

- [Build guide](docs/BUILD_GUIDE.md): the whole model from the first photon, with code you can write yourself
- [Practice notebook](notebooks/build_it_yourself.ipynb) ([open in Colab](https://colab.research.google.com/github/Heavens-Daoist/Solar-MPPT-Project/blob/main/notebooks/build_it_yourself.ipynb)): the same steps with blanks to fill in
- [Benchmark](docs/pv_model_benchmark.md): the model against panels measured in a lab, and against NREL's own model
- [Validation notebook](notebooks/pv_model_validation.ipynb): the comparisons with datasheets and with the lab, with the code
- [Assumptions and limitations](docs/pv_model_limitations.md)
- [Handoff for the MPPT and data work](docs/pv_model_handoff.md)
- [Derivation](docs/pv_model_derivation.md), in report style
