# Build the solar panel model yourself

The MPPT code has to be tested before there is any hardware, so it needs a stand-in for the panel. That is what this model is. You give it the sunlight and the cell temperature, and it tells you the current at every voltage.

This guide starts with one photon and ends with `get_iv_curve(irradiance, temperature)`, the function the rest of the team calls. Your own version comes to about 85 lines of Python.

Read sections 1 to 8 first. Then open the [practice notebook](../notebooks/build_it_yourself.ipynb), close this guide, and try section 9 from memory. Section 11 is the story of how it was made, wrong turns included, and section 13 is for the night before the viva.

The panel is a Vikram Solar Eldora 50P: 50 W, 36 cells, 21.77 V with nothing connected and 3.04 A with the terminals shorted.

```mermaid
flowchart LR
    A["Datasheet"] --> B["Fit, once"]
    B --> C["Six saved numbers"]
    C --> D["Shift to today's<br/>sun and heat"]
    D --> E["Solve the equation"]
    E --> F["I-V curve"]
    F --> G["MPPT code"]
    F --> H["Data and validation"]
```

## 1. What happens inside a solar cell

Sunlight comes in packets called photons. In silicon, every outer electron is busy holding two atoms together, and pulling one loose costs 1.12 eV. That price is the band gap. A photon carrying more than that can pay it, which covers all visible light and some infrared, up to a wavelength of about 1100 nm.

When an electron breaks loose it leaves an empty spot called a hole. Picture a full cinema where one person stands up. Now there is a person walking around and an empty seat. If nothing else happens, they sit back down and you get nothing.

So the cell needs something that pulls the two apart, and that is the pn junction. Swap a few silicon atoms for phosphorus and each one brings a spare electron: that's n-type. Swap in boron and each one is an electron short, so it brings a hole: that's p-type.

Now join them. It's like opening a door between a room with 100 people and a room with 10. Electrons wander from the n side to the p side, and holes wander the other way. That is called diffusion. But every electron that leaves uncovers a positive atom behind it, and every hole that leaves uncovers a negative one. The border ends up with plus on the n side and minus on the p side. That is an electric field, and it grows until it holds the wandering back.

This field does the pulling. It points from n to p, so it sweeps electrons into the n side and holes into the p side. Being pushed by a field is called drift. Keep the two words apart: diffusion is wandering, drift is being pushed. Once the pair is on opposite sides, the easy way back together is through your wire, and that trip is the current.

![A photon frees an electron and a hole in the p side, and the field in the junction pulls the electron up to the n side](images/cell.svg)

**Key concept: light makes the pairs, the junction separates them, and the wire brings them back together.**

Try one with numbers. A green photon at 530 nm carries 1240 / 530 = 2.34 eV. Silicon can use 1.12 eV of it and the rest turns into heat. That is one reason this panel turns only 12.35 % of the sunlight into electricity.

- **Say this in the viva:** absorbed photons create electron-hole pairs, the junction's built-in field separates them, and they drive a current through the outside circuit.
- **What really goes on:** most pairs form in the thick p-type layer, away from the junction. They wander around at random, and only the ones that reach the junction before recombining add to the current.

## 2. The I-V curve

Forget silicon for a minute and picture a water tank. A pump (the sun) pushes water in at a steady rate. A tap at the bottom is whatever you plug into the panel. The water level is voltage, and the flow through the tap is current.

The tank has an overflow lip near the top. As the level gets close to it, water spills back out, and every extra centimetre makes it spill much faster.

![A tank with a pump, an overflow lip, a pinhole and a tap. The water level is voltage and the flow out of the tap is current](images/tank.svg)

The pinhole and the narrow pipe are small losses. They come in section 3.

- **Tap wide open.** Everything the pump gives runs straight out and the level stays at zero. This is short circuit: 0 V, and the current is Isc = 3.04 A.
- **Tap shut.** The level climbs until the spill equals the pump. This is open circuit: 0 A, and the voltage is Voc = 21.77 V.
- **Tap partly open.** The level rises and the flow hardly changes. At 15 V the panel still gives 2.97 A. Then the level nears the lip and the spill steals the flow.

Power is voltage times current. Wide open has no voltage and shut has no current, so both give zero watts. The best spot is just below the lip, at 17.89 V and 2.80 A. That makes 50.1 W, and it's called the maximum power point (MPP).

![I-V and P-V curves of the Eldora 50P in full sun, passing through the three datasheet points](../results/pv_model/iv_pv_stc.png)

| Keep these apart | What it means | Eldora 50P |
|---|---|---|
| Isc | current with the terminals shorted | 3.04 A |
| Voc | voltage with nothing connected | 21.77 V |
| Vmp, Imp | the point where V × I is largest | 17.89 V, 2.80 A |
| Fill factor | Pmp / (Voc × Isc), how square the curve is | 0.757 |
| Efficiency | power out / sunlight in | 12.35 % |

Check the last two by hand. Fill factor is 50.09 / (21.77 × 3.04) = 0.757. For efficiency you need the sunlight going in. Sunlight is measured in watts per square metre and called irradiance, and full sun is 1000 W/m². The panel is 0.666 m by 0.608 m, so it catches 405 W, and 50 / 405 = 12.35 %.

**Who picks the point on the curve? The load.** A resistor only allows I = V / R, which is a straight line from zero. The panel only allows its own curve. Both have to be true at once, so everything settles where the two cross. That straight line is called the load line.

![Load lines for 2, 6.39 and 20 ohms crossing the I-V curve, and the power each one gets](../results/pv_model/load_lines.png)

| Load | Settles at | Power |
|---|---|---|
| 2 Ω | 6.03 V, 3.02 A | 18.2 W |
| 6.39 Ω | 17.89 V, 2.80 A | 50.1 W |
| 20 Ω | 20.98 V, 1.05 A | 22.0 W |

Same panel, same sun, and the wrong resistor wastes more than half the power. In full sun the best resistance is 17.89 / 2.80 = 6.39 Ω. At 200 W/m² it is 30 Ω. MPPT is the job of making whatever you plug in look like the best resistance of the moment.

**Key concept: over most of the curve the panel holds its current steady and the load decides the voltage. A battery does the opposite.**

## 3. The circuit

Swap each part of the tank for an electrical part and you have the single-diode model.

| In the tank | In the circuit | Symbol | Our panel, full sun, 25 °C |
|---|---|---|---|
| the pump | current source | Iph | 3.044 A |
| the overflow lip | diode | I0 and n | 2.06 × 10⁻⁹ A and 1.116 |
| a pinhole in the side | resistor across the diode | Rsh | 240.5 Ω |
| a narrow outlet pipe | resistor in the way out | Rs | 0.324 Ω |

![Single-diode circuit: a light current source, a diode and a shunt resistor side by side, and a series resistor on the way out](images/equivalent_circuit.svg)

**Why is there a diode when the sun is shining?** Because a solar cell is a pn junction, and light doesn't stop it being one. The voltage the panel builds up pushes its own junction forward, so part of the light current leaks back inside. That leak is what stops Voc climbing for ever.

Rs is the resistance of the metal lines, the contacts and the silicon itself. Rsh stands for the small paths where current sneaks across the junction, at defects and cell edges.

Here is where the current goes at the MPP. Light makes 3.044 A. The diode takes back 0.166 A and Rsh takes 0.078 A, so 2.800 A leaves the panel. On its way out it loses 2.80 × 0.324 = 0.91 V in Rs. In watts, 3.1 W is lost in the diode, 2.5 W in Rs and 1.5 W in Rsh.

What happens if you change one part and leave the rest alone:

| Change | What the curve does | Power |
|---|---|---|
| double Rs | the drop near Voc gets less steep, Voc stays | −5 % |
| cut Rsh to a quarter | the flat part starts to slope down | −8 % |
| 10 times I0 | Voc falls by 2.4 V | −13 % |
| half the light (Rsh doubles too, see section 7) | current halves, Voc falls by 0.7 V | −51 % |

**Key concept: current out = light current − diode leak − shunt leak.**

## 4. The equation, and why it's awkward

At the top wire, what comes in must go out:

```math
I = I_{ph} - I_{diode} - I_{sh}
```

Call the voltage across the diode x. The terminals see less than that, because Rs drops I × Rs on the way. So x = V + I × Rs. The diode follows the Shockley law and the shunt follows Ohm's law, which gives the whole model:

```math
I = I_{ph} - I_0\left[\exp\!\left(\frac{V + I R_s}{a}\right) - 1\right] - \frac{V + I R_s}{R_{sh}}
\qquad\text{with}\qquad a = \frac{n\,N_s\,k\,T}{q}
```

- V and I are the voltage and current at the panel's terminals.
- Iph is the current made by light, in amps.
- I0 is the diode's dark leakage, in amps. It is tiny, 2 nanoamps here.
- n is the ideality factor, between 1 and 2. It says how closely the diode follows the ideal law.
- Ns is the number of cells in series, 36. They share the voltage, so each one feels 1/36 of it.
- k is Boltzmann's constant, T the cell temperature in kelvin and q the charge of an electron.
- a is the voltage that makes the diode current grow 2.7 times. One ideal cell at 25 °C has kT/q = 25.7 mV, so ours is 1.116 × 36 × 0.02569 = 1.03 V.

**Where the exponential comes from.** The field at the junction is a hill for electrons that want to cross from n to p. Heat makes them jiggle, and a few always have enough energy to get over. Make the hill 60 millivolts higher and ten times fewer make it. Voltage across the diode lowers the hill, so every extra 60 mV on an ideal cell lets ten times more current leak back. That is all exp(x/a) says. For our 36 cells with n = 1.116 the same factor of ten takes 2.4 V, which is why 10 times I0 cost 2.4 V in the table in section 3.

Now try to solve for I. You can't, because I is on the left and also inside the exponential on the right. An equation like that is called implicit.

There is a neat way round it. Pick x first. Then the three currents are easy, I follows, and V = x − I × Rs. That draws the whole curve with no solving at all. The code uses this trick to find the MPP. But your teammates will ask "what is the current at 15 V?", and for that you need a solver.

**Key concept: Rs puts I on both sides of the equation. Without Rs you could calculate I directly.**

## 5. Newton's method, by hand

Move everything to one side and call it f. The right current makes f zero:

```math
f(I) = I_{ph} - I_0\left[e^{x/a} - 1\right] - \frac{x}{R_{sh}} - I, \qquad x = V + I R_s
```

Newton's method is like walking downhill in fog. You can't see the bottom, but you can feel the slope under your feet, so you walk as far as that slope says and check again:

```math
I_{new} = I - \frac{f(I)}{f'(I)}, \qquad f'(I) = -R_s\left(\frac{I_0}{a}e^{x/a} + \frac{1}{R_{sh}}\right) - 1
```

Do one with a calculator, at V = 17.89 V. The datasheet says the answer is 2.80 A.

1. Start too high, at I = Iph = 3.0441 A.
2. x = 17.89 + 3.0441 × 0.3240 = 18.8763 V.
3. Diode current = 2.0585 × 10⁻⁹ × exp(18.8763 / 1.03252) = 0.1792 A.
4. Shunt current = 18.8763 / 240.5 = 0.0785 A.
5. f = 3.0441 − 0.1792 − 0.0785 − 3.0441 = −0.2577.
6. Slope = −0.3240 × (0.1792 / 1.03252 + 1 / 240.5) − 1 = −1.0576.
7. New I = 3.0441 − 0.2577 / 1.0576 = 2.8004 A.

One step and you are half a milliamp away. A second step gives 2.80000. That's the scariest part of the whole model, and you just did it on a calculator.

The picture shows a harder point, 21 V, where the first guess is far off.

![Two tangent steps at 21 V, from 3.044 A to 1.303 A to 1.028 A, next to the answer at 1.024 A](../results/pv_model/newton_steps.png)

**Why it never goes wrong here.** f only falls as I grows, and it curves downwards. A tangent to a curve like that always reaches zero at or above the true answer. So if you start above the answer, every step slides down towards it and none can overshoot. Anywhere in the model's range it needs six steps at most.

**Key concept: guess, see what's left over, follow the slope, repeat.**

## 6. Finding the numbers from a datasheet

The equation has five unknowns: Iph, I0, n, Rs and Rsh. The datasheet gives you four facts:

1. The curve goes through (0 V, 3.04 A).
2. It goes through (21.77 V, 0 A).
3. It goes through (17.89 V, 2.80 A).
4. That last point is the top of the power curve, so the power curve is flat there.

**Facts 1 to 3.** Guess n and Rs. Then x = V + I × Rs is a plain number at each point, and the big equation turns into a straight line in Iph, I0 and 1/Rsh. Three points give three equations with three unknowns, which is a class 12 matrix problem:

```math
\begin{bmatrix} 1 & -(e^{x_1/a}-1) & -x_1 \\ 1 & -(e^{x_2/a}-1) & -x_2 \\ 1 & -(e^{x_3/a}-1) & -x_3 \end{bmatrix}
\begin{bmatrix} I_{ph} \\ I_0 \\ 1/R_{sh} \end{bmatrix}
= \begin{bmatrix} 3.04 \\ 0 \\ 2.80 \end{bmatrix}
```

**Fact 4.** Now adjust Rs until the top is flat in the right place. Power is V × I, so a flat top means:

```math
\frac{dP}{dV} = I + V\frac{dI}{dV} = 0
```

Remember that line. It is also the rule Incremental Conductance uses to find the MPP, so you will meet it again in the MPPT half of the project.

**The missing fact.** That leaves n. Try three values and look at what comes out:

| n you pick | Rs | Rsh | Power in full sun | Power at 200 W/m² |
|---|---|---|---|---|
| 1.0 | 0.403 Ω | 197 Ω | 50.1 W | 9.72 W |
| 1.2 | 0.269 Ω | 285 Ω | 50.1 W | 9.38 W |
| 1.4 | 0.145 Ω | 507 Ω | 50.1 W | 9.05 W |

All three pass through every datasheet point. They only disagree in dim light.

![Three fits with different n overlap in full sun and separate at 200 W/m²](../results/pv_model/why_the_datasheet_is_not_enough.png)

So the fifth fact has to come from somewhere other than full sun. The textbook choice (De Soto, 2006) is how fast Voc falls with heat. We tried it first and got n = 0.91. A diode's n should be between 1 and 2, so nobody could explain that number in a viva. It happens a lot: 27 % of the crystalline panels in the CEC list that ships with NREL's SAM software have a fitted n below 1.

We used dim light instead. Vikram's datasheet for a bigger panel in the same series says efficiency drops 5 % by 200 W/m². The 50P's own sheet doesn't say, so this number is borrowed and labelled ASSUMED everywhere in the repo. It gives n = 1.116.

Does a wrong guess matter? Going from 3 % to 8 % moves the power at 800 W/m² by 1.4 %, and at 200 W/m² by 5 %. So it hardly matters in good sun and matters more in dim light.

**When the maths gives nonsense.** Do the same with a Kyocera KC50T, whose datasheet says 6.2 %. You get n = 1.30 and Rsh = −556 Ω. A negative resistance would make power out of nothing. So the code stops at n = 1.11, where the leak reaches zero, and accepts that the KC50T model will be a little off in dim light.

**Key concept: matching the datasheet in full sun proves the fit worked. Many wrong sets of numbers match it too.**

## 7. What sun and heat do

**More sun** is a stronger pump. The current grows in step with it. The voltage hardly does, because the spill over the lip is exponential and a tiny rise in level handles a lot more water:

```math
V_{oc} \approx a \,\ln\frac{I_{ph}}{I_0}
```

Drop the sun from 1000 to 200 W/m² and Voc falls by a × ln 5 = 1.03 × 1.61 = 1.66 V. The current falls to a fifth.

**More heat** lowers the lip. I0 grows fast with temperature: 23 times bigger at 50 °C than at 25 °C. The datasheet says Voc falls 0.31 % per °C, which is 0.0675 V. At 60 °C that is 35 × 0.0675 = 2.4 V gone, leaving 19.4 V. The current creeps up by 0.058 % per °C, because warm silicon has a slightly smaller band gap and catches a few more photons.

- **Say this in the viva:** heat lets many more electrons jump the band gap by themselves, so I0 grows, and the diode swallows the light current at a lower voltage.
- **What really goes on:** two things fight. a = nNskT/q also grows with heat and tries to push Voc up. I0 grows so much faster that it wins easily.

These are the four lines that move the model to another day:

```math
\begin{aligned}
I_{ph}(G,T) &= \frac{G}{1000}\left[I_{ph} + \alpha\,(T - 25)\right] \\
I_0(T) &= I_0\left(\frac{T_K}{298.15}\right)^3 \exp\!\left[\frac{q E_a}{n k}\left(\frac{1}{298.15} - \frac{1}{T_K}\right)\right] \\
R_{sh}(G) &= R_{sh}\,\frac{1000}{G} \\
a(T) &= \frac{n N_s k T_K}{q}
\end{aligned}
```

G is sunlight in W/m², T is cell temperature in °C and T_K is the same in kelvin. α is the datasheet's current coefficient in A per °C. Rs stays the same.

**Where the I0 line comes from.** I0 is made by the electrons and holes that heat shakes loose with no light at all. In pure silicon, electrons times holes (ni² in your textbook) grows as T³ × exp(−Eg / kT), where Eg is the band gap. Divide the value at one temperature by the value at 25 °C and you get the second line. The n is there because our diode isn't ideal.

Ea takes the place of Eg, so it should land close to 1.12 eV. The code picks the value that makes Voc fall at the datasheet's rate and gets 1.08 eV. Landing 4 % from theory is a good sign.

![Curves from 200 to 1000 W/m²: the current scales with the sun and the best voltage moves by less than 1 V](../results/pv_model/irradiance_sweep.png)

![Curves from 0 to 75 °C: the voltage and the best operating point move left as the cells heat up](../results/pv_model/temperature_sweep.png)

| | More sun | More heat |
|---|---|---|
| Isc | up in step with the sun | up a hair |
| Voc | up a little | down a lot |
| Vmp | nearly the same | down a lot |
| Power | up almost in step | down |

**The mistake everyone makes once.** The model wants the temperature of the cells, and cells in the sun run much hotter than the air. The datasheet's NOCT of 45 °C means the cells reach 45 °C in 20 °C air at 800 W/m². Scale that up: in 35 °C air and full sun, the cells sit at about 35 + 25 × 1000 / 800 = 66 °C, and the 50 W panel gives about 42 W.

**Key concept: the sun sets the current and heat sets the voltage.**

## 8. How we know it works

There are two separate questions, and people mix them up.

**Is the code solving the equation properly?**

- pvlib is a widely used open-source solar library. It gives the same currents to within a trillionth of an amp.
- NREL's SAM software comes with fitted numbers for another panel, the Kyocera KC200GT. Give our fit the same datasheet points and the same n, and it returns their Rs (0.3255 Ω) and Rsh (171.6 Ω).
- An online circuit simulator, with the same four parts and a 6.39 Ω load, shows 17.89 V and 2.8 A.
- We broke the code on purpose in 12 places. The tests caught 11, so we added one more test and now they catch all 12.

**Does the equation describe a real panel?** The points used in the fit can't answer that, since they match by design. These numbers were kept away from the fit:

| Check | Datasheet | Model | Difference |
|---|---|---|---|
| KC50T at 800 W/m², 47 °C: Isc | 2.67 A | 2.671 A | +0.1 % |
| Voc | 19.7 V | 19.65 V | −0.3 % |
| Vmp | 15.3 V | 15.60 V | +1.9 % |
| Imp | 2.49 A | 2.482 A | −0.3 % |
| Power | 38 W | 38.71 W | +1.9 % |
| KC50T at 200 W/m², 25 °C: power | 10.15 W | 10.50 W | +3.4 % |
| Eldora 50P: power lost per °C | 0.41 % | 0.37 % | too small |

![KC50T curves at 1000 and 800 W/m² with the datasheet values marked](../results/pv_model/kc50t_prediction.png)

The model is good in strong sun and a bit optimistic in heat and dim light. Nobody has measured the real panel yet, so all of this is a model compared with paper.

**Key concept: only a number the fit never saw can test the fit.**

## 9. Build it yourself in Google Colab

Open [the practice notebook in Colab](https://colab.research.google.com/github/Heavens-Daoist/Solar-MPPT-Project/blob/main/notebooks/build_it_yourself.ipynb). It has the same eight steps with the important lines left blank, and a check after each one. Here are the answers, with the output you should see.

### Step 1. How sharp is the diode?

This is `a` from section 4. Everything else needs it.

```python
import math
import numpy as np
import matplotlib.pyplot as plt
from scipy.optimize import brentq

k = 1.380649e-23       # Boltzmann constant, J/K
q = 1.602176634e-19    # charge of one electron, C

def thermal_slope(n, cells, temp_c):
    """a = n * cells * kT/q, in volts"""
    return n * cells * k * (temp_c + 273.15) / q

print(thermal_slope(1, 1, 25))          # one ideal cell at 25 C
print(thermal_slope(1.1163, 36, 25))    # our panel
```

You should see:

```text
0.02569257912108585
1.032502538623253
```

### Step 2. The solver

Section 5, line by line. `x` is the diode voltage, `f` is what's left over and `slope` is how fast it changes.

```python
def solve_current(v, iph, i0, rs, gsh, a):
    """Current at voltage v, by Newton's method"""
    i = iph                                      # start too high on purpose
    for step in range(100):
        x = v + i * rs                           # voltage across the diode
        diode = i0 * math.exp(x / a)
        f = iph - (diode - i0) - x * gsh - i     # what's left over: we want 0
        slope = -rs * (diode / a + gsh) - 1      # how fast f changes as i changes
        new_i = i - f / slope
        if abs(new_i - i) < 1e-10:
            return new_i
        i = new_i
    raise RuntimeError("no answer after 100 steps")

panel = dict(iph=3.0441, i0=2.0585e-9, rs=0.3240, gsh=1/240.5, a=1.03252)
for v in (0, 10, 17.89, 21):
    print(v, "V ->", round(solve_current(v, **panel), 3), "A")
```

You should see:

```text
0 V -> 3.04 A
10 V -> 2.998 A
17.89 V -> 2.8 A
21 V -> 1.024 A
```

The numbers in `panel` are the answers you will find for yourself in steps 4 to 6. Borrow them for now.

### Step 3. Draw the curve and find the peak

Solve at 2000 voltages, multiply to get power, and take the biggest.

```python
def curve(p, points=2000):
    """V, I and P from short circuit up to open circuit"""
    v = np.linspace(0, 25, points)
    i = np.array([solve_current(x, **p) for x in v])
    keep = i >= 0
    return v[keep], i[keep], (v * i)[keep]

v, i, power = curve(panel)
best = power.argmax()
print(f"max power {power[best]:.2f} W at {v[best]:.2f} V and {i[best]:.2f} A")

fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4))
left.plot(v, i);      left.set(xlabel="Voltage (V)", ylabel="Current (A)")
right.plot(v, power); right.set(xlabel="Voltage (V)", ylabel="Power (W)")
plt.show()
```

You should see:

```text
max power 50.09 W at 17.88 V and 2.80 A
```

It says 17.88 V because the grid is 0.0125 V wide. Step 6 finds the exact peak.

### Step 4. Three points, three unknowns

The matrix from section 6. `expm1(z)` is exp(z) − 1, worked out in a way that stays accurate when z is small.

```python
sheet = dict(isc=3.04, voc=21.77, vmp=17.89, imp=2.80, cells=36,
             alpha=0.058 / 100 * 3.04,      # A per C
             beta=-0.31 / 100 * 21.77)      # V per C

def three_points(n, rs):
    """With n and Rs guessed, the three datasheet points give Iph, I0 and Gsh"""
    a = thermal_slope(n, sheet["cells"], 25)
    rows, currents = [], []
    for v, i in [(0, sheet["isc"]), (sheet["voc"], 0), (sheet["vmp"], sheet["imp"])]:
        x = v + i * rs
        rows.append([1, -math.expm1(x / a), -x])      # expm1(z) is exp(z) - 1
        currents.append(i)
    iph, i0, gsh = np.linalg.solve(rows, currents)
    return dict(iph=iph, i0=i0, rs=rs, gsh=gsh, a=a)

p = three_points(1.1163, 0.3240)
print(f"Iph {p['iph']:.4f} A, I0 {p['i0']:.3e} A, Rsh {1/p['gsh']:.0f} ohm")
```

You should see:

```text
Iph 3.0441 A, I0 2.058e-09 A, Rsh 240 ohm
```

### Step 5. Rs from the flat top

`brentq` finds where a function crosses zero between two values. Here the function is dP/dV at the datasheet's MPP.

```python
def slope_at_peak(n, rs):
    """dP/dV at the datasheet's maximum power point. Should be 0."""
    p = three_points(n, rs)
    x = sheet["vmp"] + sheet["imp"] * rs
    g = p["i0"] / p["a"] * math.exp(x / p["a"]) + p["gsh"]
    return sheet["imp"] - sheet["vmp"] * g / (1 + g * rs)

def fit_rs(n):
    """The Rs that puts the top of the power curve on the datasheet's point"""
    rs = brentq(lambda r: slope_at_peak(n, r), 0, 1.3)
    return three_points(n, rs)

for n in (1.0, 1.2, 1.4):
    p = fit_rs(n)
    print(f"n = {n}: Rs {p['rs']:.3f} ohm, Rsh {1/p['gsh']:.0f} ohm")
```

You should see:

```text
n = 1.0: Rs 0.403 ohm, Rsh 197 ohm
n = 1.2: Rs 0.269 ohm, Rsh 285 ohm
n = 1.4: Rs 0.145 ohm, Rsh 507 ohm
```

This is the cleverest step in the fit, so go slowly. For the slope of the I-V curve, differentiate the equation on both sides. With g = (I0/a) × exp(x/a) + 1/Rsh, you get dI/dV = −g / (1 + g × Rs).

### Step 6. n from dim light

`max_power` uses the trick from section 4: with x as the variable, nothing needs solving.

```python
def voc_of(p):
    """Open-circuit voltage: where the diode and the leak swallow all the light current"""
    return brentq(lambda x: p["iph"] - p["i0"] * math.expm1(x / p["a"]) - p["gsh"] * x, 0, 40)

def max_power(p):
    """Exact (V, I) at the peak, using the diode voltage x as the variable"""
    def current(x):
        return p["iph"] - p["i0"] * math.expm1(x / p["a"]) - p["gsh"] * x
    def dp_dx(x):
        i = current(x)
        di = -p["i0"] / p["a"] * math.exp(x / p["a"]) - p["gsh"]
        return di * (x - p["rs"] * i) + i * (1 - p["rs"] * di)
    x = brentq(dp_dx, 0, voc_of(p))
    return x - p["rs"] * current(x), current(x)

def low_light_loss(p):
    """Share of efficiency lost when the sun drops from 1000 to 200 W/m2"""
    v1, i1 = max_power(p)
    v2, i2 = max_power({**p, "iph": 0.2 * p["iph"], "gsh": 0.2 * p["gsh"]})
    return 1 - (v2 * i2) / (0.2 * v1 * i1)

n = brentq(lambda guess: low_light_loss(fit_rs(guess)) - 0.05, 1.0, 1.5)
panel = fit_rs(n)

print(f"n {n:.4f}, Rs {panel['rs']:.4f} ohm, Rsh {1/panel['gsh']:.1f} ohm")
print(f"Iph {panel['iph']:.4f} A, I0 {panel['i0']:.3e} A")
```

You should see:

```text
n 1.1163, Rs 0.3240 ohm, Rsh 240.5 ohm
Iph 3.0441 A, I0 2.058e-09 A
```

### Step 7. Another day, another temperature

The four lines from section 7. Ea is found the same way as everything else: try values until Voc at 50 °C comes out right.

```python
def at(sun, temp_c, ea):
    """The five numbers at another irradiance (W/m2) and cell temperature (C)"""
    t, t0 = temp_c + 273.15, 298.15
    return dict(
        iph=sun / 1000 * (panel["iph"] + sheet["alpha"] * (temp_c - 25)),
        i0=panel["i0"] * (t / t0)**3 * math.exp(q * ea / (n * k) * (1 / t0 - 1 / t)),
        rs=panel["rs"],
        gsh=panel["gsh"] * sun / 1000,
        a=thermal_slope(n, sheet["cells"], temp_c))

target = sheet["voc"] + sheet["beta"] * 25           # what Voc should be at 50 C
ea = brentq(lambda e: voc_of(at(1000, 50, e)) - target, 0.8, 1.5)

print(f"Ea {ea:.4f} eV")
for sun, temp in [(1000, 25), (800, 45), (200, 25), (1000, 60)]:
    v, i = max_power(at(sun, temp, ea))
    print(f"{sun} W/m2, {temp} C: {v*i:.2f} W at {v:.2f} V")
```

You should see:

```text
Ea 1.0805 eV
1000 W/m2, 25 C: 50.09 W at 17.89 V
800 W/m2, 45 C: 36.99 W at 16.43 V
200 W/m2, 25 C: 9.52 W at 16.97 V
1000 W/m2, 60 C: 43.58 W at 15.46 V
```

### Step 8. Hand it over

```python
def get_iv_curve(irradiance, temperature):
    """The function your teammates call"""
    return curve(at(irradiance, temperature, ea))

for temp in (0, 25, 50, 75):
    v, i, power = get_iv_curve(1000, temp)
    plt.plot(v, power, label=f"{temp} C")
plt.xlabel("Voltage (V)"); plt.ylabel("Power (W)"); plt.legend(); plt.show()
```

You should see four power curves, each lower and further left as the cells get hotter.

That's the whole model, and you wrote it. The version in the repo does the same things and adds input checks, saved numbers and tests.

**One harder question to try.** Put the KC50T's numbers in `sheet` (Isc 3.31, Voc 21.7, Vmp 17.4, Imp 3.11, alpha 0.00133, beta −0.0821) and use n = 1.10. Predict its power at 800 W/m² and 47 °C before you look at section 8. You should get 38.7 W.

## 10. Build the panel in a circuit simulator

This one runs in your browser. It shows that four ordinary parts, wired together, give the datasheet's numbers.

[Open the finished circuit](https://lushprojects.com/circuitjs/circuitjs.html?cct=%24%201%200.000005%2010.20027730826997%2050%205%2043%205e-11%0A34%20panel%200%202.0585e-9%200%2039.92%200%201%0Ai%20176%20336%20176%20176%200%203.0441%0Aw%20176%20176%20288%20176%200%0Ad%20288%20176%20288%20336%202%20panel%0Aw%20288%20176%20400%20176%200%0Ar%20400%20176%20400%20336%200%20240.5%0Ar%20400%20176%20528%20176%200%200.324%0A370%20528%20176%20624%20176%201%200%200%0Ar%20624%20176%20624%20336%200%206.389%0Aw%20176%20336%20288%20336%200%0Aw%20288%20336%20400%20336%200%0Aw%20400%20336%20624%20336%200%0Ag%20176%20336%20176%20368%200%0Ap%20720%20176%20720%20336%201%200%200%0Aw%20624%20176%20720%20176%200%0Aw%20624%20336%20720%20336%200%0A38%207%200%201%2041%20Load%5Csresistance%0A38%200%200%200.3044%203.0441%20Light%5Cscurrent%0A). Drag **Load resistance** and watch the meters:

| Load | Voltmeter | Ammeter | Power |
|---|---|---|---|
| 1 Ω | 3.03 V | 3.03 A | 9.2 W |
| 6.4 Ω | 17.9 V | 2.80 A | 50.1 W |
| 10 Ω | 19.97 V | 2.00 A | 39.9 W |
| 40 Ω | 21.39 V | 0.53 A | 11.4 W |

Then drag **Light current** down and see how little the voltage cares, until the current runs short.

To build it from an empty page, open [CircuitJS](https://lushprojects.com/circuitjs/circuitjs.html) on a laptop, choose Circuits → Blank Circuit, and use the Draw menu:

1. Inputs and Sources → Add Current Source, arrow pointing up. Double-click it and set 3.0441 A.
2. Active Components → Add Diode, pointing down, next to the source. Double-click it, choose Create New Advanced Model, and set Saturation Current 2.0585e-9 and Emission Coefficient 39.92.
3. Add Resistor, next to the diode, 240.5 Ω. This is Rsh.
4. Add Resistor along the top wire, 0.324 Ω. This is Rs.
5. Outputs and Labels → Add Ammeter in the top wire, then a load resistor down to the bottom wire, then a voltmeter across the load.
6. Join the bottom ends with wires and add a ground.

If the link above ever breaks, choose File → Import From Text and paste in [panel_circuitjs.txt](panel_circuitjs.txt).

The 39.92 is n × 36 cells, slightly adjusted because the simulator assumes 27 °C: a / 0.025865 = 1.03252 / 0.025865.

## 11. How it was made, and what's in the repo

This is the order the work was done in, with the wrong turns left in.

1. **Read what the model has to feed.** The task brief asks for `get_iv_curve(irradiance, temperature)`. The MPPT notebook already in the repo needs the current at any voltage and a panel of about 50 W.
2. **Picked a panel.** The Eldora 50P has 36 cells and prints Isc, Voc, Vmp, Imp and all the temperature coefficients. The KC50T came along as a test case, because its datasheet prints a second operating point.
3. **Typed the datasheets into JSON files**, with a link to each source, so no number is buried in the code.
4. **Wrote the solver first** and checked it against the hand calculation in section 5.
5. **Tried the textbook fit.** It gave n = 0.91, so the temperature fact was swapped for the low-light one.
6. **Tried the new fit on the KC50T.** It gave a negative Rsh, so the fit got a rule that stops it there.
7. **Compared with other people's work:** pvlib, NREL's numbers for the KC200GT, and the circuit simulator.
8. **Predicted the KC50T's second point** and wrote down how far off the model was.
9. **Broke the code in 12 places** to see if the tests noticed. They missed one, so that got its own test.
10. **Ran the MPPT notebook's trackers on the new panel.** They still collect 98.8 to 99.8 % of the available energy, so the handoff works.

Every table and picture comes out of one command, so nobody can improve a number by hand.

| File | What it does |
|---|---|
| `pv_model/single_diode.py` | the equation, the Newton solver, the MPP finder, sun and heat |
| `pv_model/fit_datasheet.py` | steps 4 to 7: datasheet in, six numbers out |
| `pv_model/datasheets/*.json` | what the makers printed, with links |
| `pv_model/params/*.json` | the fitted numbers, written by the fit |
| `pv_model/make_results.py` | rebuilds every table and picture in `results/pv_model/` |
| `pv_model/tests/` | 31 checks, including the ones in section 8. Two of them need pvlib. |
| `notebooks/pv_model_validation.ipynb` | the comparison with the datasheets |
| `docs/pv_model_handoff.md` | how B and E use the model |
| `docs/pv_model_limitations.md` | what was assumed and where it breaks |
| `docs/pv_model_derivation.md` | sections 4 to 7 in report style, with references |

Run it from the repo folder:

```bash
pip install numpy scipy matplotlib pytest
python -m pv_model.fit_datasheet     # datasheet -> params
python -m pv_model.make_results      # params -> tables and figures
python -m pytest pv_model -q         # all checks
```

Using it takes two lines:

```python
from pv_model import get_iv_curve
curve = get_iv_curve(800, 45)        # W/m2, cell temperature in C
print(curve.vmp, curve.imp, curve.pmp)
```

To add another panel, copy one file in `datasheets/`, type in the new numbers and run the fit again.

## 12. Where the model is wrong

Say these before the examiner does.

- **It describes an average panel on paper.** The datasheet allows ±3 % on voltage and current, and up to 4.99 W extra power. The panel you buy will differ.
- **n rests on a borrowed number.** That can shift dim-light power by 2 to 3 %.
- **It is a bit optimistic in heat and dim light,** by about 1.5 % at 60 °C and maybe 3 % at 200 W/m².
- **It can't do shade.** With part of the panel shaded, bypass diodes switch on and the power curve can have two peaks. This model always has one.
- **It has no memory.** Real cells take minutes to warm up. Here the temperature is whatever you type in.

A measured curve of your own panel would fix the first two. That is the most useful next step for this part of the project.

## 13. Viva questions

Cover the answers and say yours out loud first.

### About the panel

**Why is a solar cell not simply a voltage source?** Light limits its current. Short it and you get 3.04 A, with no big surge. From 0 to 15 V the current only falls from 3.04 to 2.97 A, so it acts like a current source until it gets near Voc.

**Why does the model have a diode when the panel is lit?** The cell is a pn junction. The voltage it makes pushes its own junction forward, and some of the light current leaks back through it. That leak sets Voc.

**Why is maximum power not at Isc or Voc?** Power is V × I. At Isc the voltage is zero and at Voc the current is zero. The peak sits in between, where dP/dV = 0.

**Why does sunlight mainly change current while heat shifts voltage?** Each useful photon gives at most one pair, so current follows the light. Voltage follows ln(Iph/I0). A fifth of the light costs 1.66 V. Going from 25 to 50 °C multiplies I0 by 23 and costs 1.69 V, with almost no change in current.

**What are standard test conditions?** 1000 W/m², cells at 25 °C, and an agreed colour mix of sunlight called AM1.5. Every datasheet uses them so that panels can be compared. A real panel almost never sees them, because in 1000 W/m² the cells are far hotter than 25 °C.

**Where does the other 88 % of the sunlight go?** Photons below 1.12 eV pass straight through. Photons above it waste the extra as heat. Some pairs recombine before the junction gets them. The glass reflects a little, and the metal lines, the frame and the gaps between cells catch light that makes no current.

**What is the ideality factor?** It says how closely the diode follows the ideal law. n = 1 means recombination happens mostly outside the junction, and n = 2 means it happens mostly inside it. Ours is 1.116.

### About the maths

**Why is the diode current exponential?** Electrons need enough heat energy to get over the junction's barrier, and the share that has it changes ten times for every 60 mV. Voltage across the diode lowers the barrier.

**Why is the equation implicit?** The diode feels V + I × Rs, so I sits inside the exponential and also on the left side. With Rs = 0 it would be explicit.

**Why Newton's method, and why does it always settle?** f(I) only falls and only curves downwards, so tangents land at or above the root. Starting from above, every step moves down towards it. It takes six steps at most in our range.

**How fast does it get there?** Each step roughly squares the error. At 21 V, starting from 3.044 A, the error goes 0.28 A, 0.005 A, 0.000001 A, and then too small to matter.

**Isn't there an exact formula?** There is one with the Lambert W function. Computers work that out by repeated steps too, so Newton on the original equation is simpler to follow. We used pvlib's Lambert W version to check ours.

**Why one diode and not two?** The two-diode model has a second diode with n = 2, for recombination inside the junction. That part matters most in dim light. We fold both into one diode with n between 1 and 2. PVsyst and the CEC database do the same, and our datasheet has too few facts to pin down more.

**How would you model two panels?** In series the voltages add: double Ns, Rs and Rsh and leave Iph and I0 alone. In parallel the currents add: double Iph and I0 and halve Rs and Rsh.

**Five unknowns from four facts, so how?** We added a fifth: 5 % efficiency loss at 200 W/m², borrowed from the same maker's bigger panel. It is labelled ASSUMED, and `results/pv_model/sensitivity.csv` shows what happens if it's wrong.

**Why not the usual De Soto method?** It gave n = 0.91 for this panel, which has no physical meaning.

**Why was Rsh negative for the KC50T?** Its rounded datasheet numbers and its low-light figure don't fit one diode with a real resistor. A negative resistor would create power, so the fit stops where the leak reaches zero.

**What is Ea?** The energy that sets how fast I0 grows with heat. Theory says about 1.12 eV for silicon. Matching the datasheet's Voc coefficient gave 1.08 eV.

**Why does Rsh go up when the sun goes down?** It's a pattern seen in measured panels, which De Soto's paper turned into Rsh ∝ 1/G. We didn't derive it.

### About trust

**How do you know the code is right?** It matches pvlib, NREL's published fit of another panel, and a circuit simulator. That shows the maths is solved properly. It doesn't show that the model matches a real panel.

**So how good is the model?** On the KC50T's second datasheet point, which the fit never saw, it is within 2 %. NIST tested this type of model and found it predicts mono- and polycrystalline panels to within about 6 % RMS.

**How would you measure this curve on a real panel?** Connect a load you can vary, step it from short circuit to open circuit, and log V and I at each step. Log the irradiance and the temperature at the back of a cell at the same time, or the curve can't be compared with anything. Go quickly, before the cells warm up.

**Could you read Rs and Rsh off a measured curve?** Roughly. At Isc our curve falls 1 mA for every 0.24 V, which is 241 Ω, almost exactly Rsh. At Voc its slope is 0.67 Ω. The diode makes up a / Isc = 0.34 Ω of that, and the 0.33 Ω left over is close to Rs.

**What is the difference between simulated and measured?** A simulated number comes out of equations and assumptions. A measured one comes off an instrument connected to hardware, and has its own uncertainty. Everything in this part is simulated, fitted or from a datasheet.

**Why didn't you use the I-V graph on the Eldora datasheet?** It's a sketch. Its 1000 W/m² curve only starts at 15 V and meets zero near 22.2 V, while the table on the same page says 21.77 V.

**Which assumption would you blame first if a real panel disagrees?** The panel itself, since the datasheet allows ±3 %. Then the cell temperature, which is usually estimated. Then the borrowed low-light number.

### About the rest of the project

**Why do we need MPPT if the panel already gives power?** The load picks the operating point. A 6.4 Ω resistor is perfect in full sun. At 200 W/m² the same resistor gets 2.3 W out of the 9.5 W available.

**Why use a converter and not just change the load?** The load is whatever you're powering, and the sun changes all day. A buck converter makes a load R look like R / D² to the panel, where D is the duty cycle. For a 2.7 Ω load the best D is 0.65 in full sun and 0.30 at 200 W/m².

**Why does P&O oscillate around the MPP?** It only learns by moving. At the peak every step lowers the power, so it turns back, steps past the peak and turns back again. Smaller steps shrink the wobble and slow the tracking.

**What condition does Incremental Conductance use?** dP/dV = 0, which rearranges to dI/dV = −I/V. It's the same equation we used to find Rs.

**Why must the firmware loop run at a known interval?** After each change in duty cycle the converter needs time to settle. Read too early and you measure the transient, so the next step can go the wrong way.

**What do ADC scaling errors do?** A wrong gain makes the watts wrong but leaves the peak in the same place, so P&O still finds it. An offset is worse, because it adds a fixed error to every reading and moves the peak the controller sees.

**What fails first if the current sensor is backwards?** Power reads negative, so more power looks like less. The controller climbs the wrong way and runs to one end of its duty range. That's why the loop needs duty limits.

## 14. One sentence to remember, and a quick test

**A solar panel is a light-driven current source with a diode across it: the sun sets the current, heat sets the voltage, and the load picks the point in between.**

1. The sun drops from 1000 to 500 W/m². What happens to Voc?
   a) halves   b) falls by about 0.7 V   c) stays exactly the same   d) rises
2. Which parameter makes the equation implicit?
   a) Rsh   b) I0   c) Rs   d) n
3. A fit passes through Isc, Voc and the MPP perfectly. What have you proved?
   a) the model is right   b) the fit worked   c) n is correct   d) the panel is good
4. The air is 30 °C with full sun. Which temperature goes into `get_iv_curve`?
   a) 25   b) 30   c) about 61   d) 303
5. The fit gives Rsh = −556 Ω. What do you do?
   a) use it, the numbers match   b) take the absolute value   c) reject it   d) set Rs negative too
6. A panel gets hotter at constant sunlight. What does its best operating voltage do?
   a) falls   b) rises   c) doesn't move   d) becomes Voc

Answers: 1b, 2c, 3b, 4c (30 + 25 × 1000/800), 5c, 6a.

## Sources

- [Vikram Solar Eldora 50P datasheet](https://www.enfsolar.com/Product/pdf/Crystalline/53aa9298e3e0d.pdf), VSPL/ENG/SC/08 Rev 01.
- [Vikram Solar Eldora Prime 1500V datasheet](https://cdn.enfsolar.com/Product/pdf/Crystalline/5b1f72a5abba7.pdf), VSL/ENG/SC/119 Rev 02. The 5 % low-light figure.
- [Kyocera KC50T datasheet](https://www.energymatters.com.au/images/kyocera/KC50T.pdf), LIE/I09F0709-SAGKM.
- [PVsyst: standard one-diode model](https://www.pvsyst.com/help/physical-models-used/pv-module-standard-one-diode-model/index.html). The equation, the I0 formula and the 1.12 eV band gap.
- [Sandia PV Performance Modeling Collaborative: De Soto five-parameter model](https://pvpmc.sandia.gov/?p=406). How Iph, Rsh, Rs and n change with sun and heat.
- W. De Soto, S. A. Klein, W. A. Beckman, "Improvement and validation of a model for photovoltaic array performance", Solar Energy 80 (2006) 78-88, [doi:10.1016/j.solener.2005.06.010](https://doi.org/10.1016/j.solener.2005.06.010).
- [M. T. Boyd and others, "Evaluation and Validation of Equivalent Circuit Photovoltaic Solar Cell Performance Models"](https://www.nist.gov/node/577671), Journal of Solar Energy Engineering 133 (2011). The 6 % figure.
- The CEC module list from NREL's SAM software, release 2018.11.11 r2, as shipped with [pvlib 0.16.2](https://pypi.org/project/pvlib/0.16.2/). The KC200GT values and the 27 % count.
