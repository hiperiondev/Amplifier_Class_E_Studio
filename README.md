<div align="center">

# Class-E Studio

**Design, simulate and build class-E RF power amplifiers, from MOSFET choice to coil winding.**

![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-3776AB?logo=python&logoColor=white)
![License: GPL v3](https://img.shields.io/badge/license-GPLv3-blue)
![GUI: CustomTkinter](https://img.shields.io/badge/GUI-CustomTkinter-1f6feb)
![Languages: English and Spanish](https://img.shields.io/badge/UI-English%20%7C%20Espa%C3%B1ol-1a7f37)

**English** · [Español](README.es.md)

<img src="images/design_en.png" alt="Design tab: schematic of the power stage with calculated values, stresses and losses" width="900">

</div>

Class-E Studio is a desktop application for radio amateurs and RF experimenters. Enter the band, supply voltage and the power you
want **at the antenna**, and pick a MOSFET. It returns a complete, buildable design: component values, toroid windings, low-pass
filter, gate drive, heatsink, expected waveforms and SPICE netlists. It can also design the supply modulator for an EER
(envelope elimination and restoration) transmitter.

It goes beyond the classic Sokal equations. A nonlinear periodic solver retunes the network with voltage-dependent C<sub>oss</sub>,
finite switching time, component losses, whole-turn coils and the real low-pass filter as the load.

> [!IMPORTANT]
> The models have been checked against ngspice, **not against measurements on hardware**. Treat every design as a starting point:
> bring it up at reduced voltage, on a dummy load, and measure.

## Contents

- [Features](#features)
- [Installation](#installation)
- [Quick start](#quick-start)
- [A worked example](#a-worked-example-8-w-on-80-m)
- [How it works](#how-it-works)
- [SPICE export](#spice-export)
- [MOSFET database](#mosfet-database)
- [Limitations](#limitations)
- [Tests](#tests)
- [Project layout](#project-layout)
- [Adding a language](#adding-a-language)
- [Documentation](#documentation)
- [License and credits](#license-and-credits)

## Features

- **Complete power stage.** C1, C2, L2, matching network, RF choke or finite L1, and a 5- or 7-pole Chebyshev low-pass filter.
- **Buildable values.** Toroid, turns, wire gauge and length for each coil; an air-core alternative; capacitor voltage ratings; and
  E24 equivalents.
- **Realistic losses.** Conduction, switching, slow gate, body diode, coils, capacitors and C<sub>oss</sub>, each listed separately.
- **Robustness checks.** ±5 % sensitivity per component, combined tolerances, response across the band, 2:1 and 3:1 SWR, and
  detection of unstable (period-doubling) designs.
- **Warnings that help.** Each one comes with a recommendation calculated for your design. **Try solutions** re-runs the design with
  each proposed change and marks which ones work.
- **MOSFET guidance.** 38 transistors, with the usable frequency range, maximum supply voltage and maximum power updated as you type.
- **EER modulator.** Synchronous buck stage, envelope filter, delay alignment and linearity against supply voltage, for SSB, AM and
  digital modes.
- **Gate drive and thermal design.** Driver selection, total gate resistance, driver power and heatsink thermal resistance.
- **Export.** A self-contained HTML report with vector schematics, a plain-text report, and up to three ngspice netlists.
- **Comfortable interface.** English and Spanish, switchable on the fly; 80 to 300 % scaling; amateur-band buttons; and help on
  every field.

## Installation

You need Python 3.8 or later with Tkinter, plus [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter). NumPy is not
required: all the maths is pure Python.

```bash
git clone https://github.com/hiperiondev/Amplifier_Class_E_Studio.git
cd Amplifier_Class_E_Studio
python3 -m pip install customtkinter
```

| If you have… | Also run |
|---|---|
| Python 3.8 to 3.10 | `python3 -m pip install tomli` |
| Debian or Ubuntu | `sudo apt install python3-tk` |

Font loading is implemented for Linux, Windows and macOS, and nothing is installed on the system. The interface has been exercised on
Linux.

## Quick start

```bash
python3 Amplifier_Class_E_Studio.py
```

1. The application starts in Spanish. To switch, choose **English** under **Idioma** in the top bar.
2. Open **Settings** and press a band button, or type the frequency.
3. Set the maximum Vdd, the antenna power and the MOSFET. The coloured lines below the fields tell you whether the combination is
   reasonable.
4. Press **Calculate**, or Enter in any text field. A typical design takes 3 to 6 seconds; difficult ones can take 30.
5. Read the warnings at the end of **Design**, adjust, and repeat.
6. Use **Save report** and **Export SPICE** when you are happy with the result.

<img src="images/config_en.png" alt="Settings tab with band buttons, power stage, components and EER modulator fields" width="900">

Hover over any **?** to see what a field does and which values are usual:

<img src="images/help_en.png" alt="Help window for the QL field" width="800">

## A worked example: 8 W on 80 m

All the screenshots on this page come from the same design. To reproduce it, press **80 m**, set the antenna power to `8` and the
toroid core to `T106-2`, and leave everything else at its default (13.8 V, IRF510, QL = 5).

| Result | Value |
|---|---|
| Drain efficiency | 80.1 % (78.8 % including gate drive) |
| Supply current | 0.72 A |
| Peak drain voltage | 49 V, for a 100 V MOSFET |
| Peak drain voltage at 3:1 SWR, worst phase | 60 V |
| Second harmonic at the antenna | −68 dBc, simulated |
| Heatsink | ≤ 13.7 °C/W |

The program issues a single warning here: the IRF510 needs that heatsink.

The band table is worth a look too. With fixed components, the same amplifier gives 11.7 W at 3.5 MHz and 3.8 W at 4 MHz, and
loses zero-voltage switching at the low end. Class E is a narrow-band circuit, so design for the segment you actually use.

### Waveforms

Drain voltage falls back to zero, with zero slope, just before the MOSFET turns on. That is why switching losses are so low.

<img src="images/waveforms_en.png" alt="Simulated drain voltage and MOSFET current over one period" width="900">

### Components and windings

<img src="images/components_en.png" alt="Components tab: windings, capacitors and voltage ratings" width="900">

### Low-pass filter

<img src="images/lpf_en.png" alt="LPF tab: 7-pole filter with coil windings and harmonic rejection" width="900">

### EER modulator

<img src="images/eer_en.png" alt="EER tab: buck modulator, envelope filter and power stage" width="900">

### Construction and bring-up

<img src="images/build_en.png" alt="Construction tab: gate driver, decoupling, heatsink, probe and dummy load" width="900">

### HTML report

The report is a single file that opens in any browser and prints cleanly.

<img src="images/report_en.png" alt="First page of the HTML report" width="700">

## How it works

1. **Seed.** Sokal's equations (QEX, 2001) give initial values for R, C1, C2 and L2.
2. **Linear periodic solver.** A matrix-exponential solution adjusts them for zero-voltage switching (ZVS), zero-derivative switching
   (ZdVS) and output power.
3. **Nonlinear periodic solver.** External C1, C2 and the matching capacitor are retuned with whole-turn coils,
   C<sub>oss</sub>(v), current fall time, body diode, component losses and the real filter as the load.
4. **Real gate.** The same components are simulated with the driver, gate resistance, C<sub>gd</sub>(v) and channel. This gives the
   MOSFET dissipation, the driver power and the output at low supply voltage.

The filter presents 50 Ω only at the operating frequency. At the harmonics it is reactive and alters ZVS, so changing the number
of poles also changes C1, C2 and the matching capacitor.

### Main settings

<details>
<summary>What the less obvious fields do</summary>

| Field | Use |
|---|---|
| Antenna power / PEP | Power after the low-pass filter |
| QL | Loaded Q of L2-C2. Higher values filter harmonics better but increase losses and narrow the bandwidth |
| Min f, Max f | Band used for the response table. `0` means ±1 % |
| Measured tf 90–10 % | Current fall time measured with your driver. `0` lets the program estimate it |
| Gate drive voltage | High level of the square wave. It cannot exceed the MOSFET's maximum VGS |
| DC feed (L1) | `Auto` uses an RF choke, or a finite L1 if C<sub>oss</sub> does not fit in C1. `RFC` always uses a choke |
| Unloaded Q fields | Losses in the coils and capacitors. `0` for Lm and the filter copies the Q of L2 |
| FET Coss Q | Loss in the MOSFET output capacitance; 200 by default |
| Mounting capacitance | Tab, track and driver capacitance, in pF. It is subtracted from the C1 you fit |
| Lead inductance | Used only in the SPICE netlist |
| RFC ωL1/R | Relative reactance of the choke. `0` means 50 |
| Thermal interface | `Mica` (1.6 °C/W), `Direct` (0.5 °C/W) or `Manual` |
| EER: Q2 and Q3 | Modulator MOSFETs. `Auto` chooses the pair with the lowest loss |

</details>

## SPICE export

**Export SPICE** saves up to three netlists, written for ngspice:

| Default file | Contents |
|---|---|
| `clase_e.cir` | Stage with the low-pass filter; matches the report |
| `clase_e_RL.cir` | Stage directly on the load resistor, to compare with a measurement made without the filter |
| `clase_e_VDMOS.cir` | Stage with the filter and a VDMOS transistor and driver instead of an ideal switch (28 of the 38 MOSFETs) |

```bash
ngspice -b clase_e.cir
```

Results for the 80 m example, using the exported netlists unmodified:

| | Antenna power | Peak Vds | Vds at turn-on |
|---|---|---|---|
| Class-E Studio, ideal switch | 8.00 W | 48.8 V | 0.00 V |
| ngspice, `clase_e.cir` | 8.01 W | 48.8 V | 0.01 V |
| Class-E Studio, real gate | 7.97 W | 49 V | 0.8 V |
| ngspice, `clase_e_VDMOS.cir` | 7.88 W | 48.6 V | 0.81 V |

This is one design. Agreement gets worse when C<sub>oss</sub> dominates and peak Vds exceeds about 5 times Vdd.

## MOSFET database

Transistors live in [`mosfets.toml`](mosfets.toml), not in the code. The file also holds 6 modulator MOSFETs and 4 gate drivers.

<details>
<summary>The 38 MOSFETs and their practical limits</summary>

One device, 10 V gate drive (or the device's maximum), ignoring C<sub>oss</sub>. The limit due to C<sub>oss</sub> depends on Vdd and
power, and the program calculates it for each design. The Vdd column assumes negligible C<sub>oss</sub>; in practice it can be lower.

| MOSFET | Vdss (V) | Vdd ≤ (V) | Max f (MHz) | Limited by |
|---|---:|---:|---:|---|
| RD15HVF1 | 30 | 6.7 | 33 | driver minimum pulse |
| RD16HHF1 | 50 | 11 | 33 | driver minimum pulse |
| RD06HVF1 | 50 | 11 | 33 | driver minimum pulse |
| IRFZ44N | 55 | 12 | 3.8 | driver heating |
| IRFZ24N | 55 | 12 | 7.6 | gate charging |
| IRF3205 | 55 | 12 | 1.8 | driver heating |
| BS170 | 60 | 13 | 33 | driver minimum pulse |
| 2N7000 | 60 | 13 | 33 | driver minimum pulse |
| 2SK2231 | 60 | 13 | 13 | gate charging |
| VN66AF | 60 | 13 | 33 | driver minimum pulse |
| IRF510 | 100 | 22 | 13 | gate charging |
| IRF520 | 100 | 22 | 14 | gate charging |
| IRF530 | 100 | 22 | 9.2 | gate charging |
| IRF540 | 100 | 22 | 3.2 | driver heating |
| FQP13N10 | 100 | 22 | 12 | gate charging |
| IRF520N | 100 | 22 | 5.8 | gate charging |
| IRF530N | 100 | 22 | 5.8 | driver heating |
| IRF540N | 100 | 22 | 3 | driver heating |
| BLF574 | 110 | 25 | 22 | driver heating |
| MRF101AN | 133 | 30 | 33 | driver minimum pulse |
| IRFP250 | 200 | 45 | 2.6 | gate charging |
| IRF630 | 200 | 45 | 7.4 | gate charging |
| IRF640 | 200 | 45 | 4.2 | gate charging |
| IRF610 | 200 | 45 | 15 | gate charging |
| IRF620 | 200 | 45 | 22 | gate charging |
| IRF630N | 200 | 45 | 5.3 | gate charging |
| IRF640N | 200 | 45 | 3.8 | gate charging |
| IRFP240 | 200 | 45 | 3.8 | gate charging |
| IRFP250N | 200 | 45 | 2.4 | driver heating |
| IRFP260N | 200 | 45 | 1.2 | driver heating |
| IRF720 | 400 | 90 | 8.2 | gate charging |
| IRF730 | 400 | 90 | 10 | driver heating |
| IRF740 | 400 | 90 | 3.1 | gate charging |
| IXFN55N50 | 500 | 112 | 0.85 | driver heating |
| IRF820 | 500 | 112 | 4.2 | gate charging |
| IRF830 | 500 | 112 | 9.7 | driver heating |
| IRF840 | 500 | 112 | 5 | driver heating |
| IRFP460 | 500 | 112 | 1.5 | driver heating |

</details>

### Adding MOSFETs

Copy an existing `[mosfet.NAME]` block, change its name and fill in the datasheet values. Units are listed in the file header.

- `vdss_v`, `id_a` and `coss_pf` are mandatory. Without `rds_on_ohm` the device is loaded but cannot be selected.
- If `qg_nc`, `tf_ns`, `rthjc_c_w` or (without a heatsink) `rthja_c_w` is missing, the program **estimates** it and warns you in the
  design. For a reliable result, take those values from the datasheet.
- `coss_points` takes three or more `[Vds, Coss]` pairs read from the datasheet curve. It improves the peak Vds calculation.
- `tab` tells which terminal the tab is connected to: `drain` (default) or `source`.
- An unknown field or invalid value stops the program at start-up and names the MOSFET and the field.

## Limitations

- **No hardware validation yet.** Measurements from real builds are very welcome.
- Every included MOSFET has a C<sub>oss</sub> curve, but most end at 50 V. Above the last point the curve is extrapolated, and the
  report gives the resulting range of peak Vds.
- Avalanche is not modelled. A design whose peak Vds exceeds Vdss is marked as not valid.
- The Q of coils and capacitors is constant, and the loss in ferrite chokes uses small-signal data.
- Simulated harmonics do not include radiation or coupling in the layout.
- The band buttons follow the Argentine band plan. No MOSFET in the database goes above 33 MHz, so from 6 m upwards the program
  loads the band but reports it as out of range.
- Harmonic limits are based on FCC and ITU rules. Check the regulations that apply where you operate.

## Tests

```bash
python3 -m pip install pytest
python3 -m pytest tests -q
```

No display is needed. Tests that compare the solver with ngspice are skipped if `ngspice` is not installed; installing it is
recommended. The full suite is computation-heavy and can take well over ten minutes.

## Project layout

| Path | Contents |
|---|---|
| `Amplifier_Class_E_Studio.py` | Main application: design, reports, netlists and interface |
| `nlsolver.py` | Nonlinear periodic simulation of the stage |
| `schematics.py` | Schematics for the screen and SVG |
| `mosfets.py`, `mosfets.toml` | Transistor and driver database, with validation |
| `help_icon.py` | Field help |
| `font_loader.py`, `fonts/` | Orbitron typeface, loaded for this process only |
| `i18n.py`, `translations/` | Interface languages |
| `tests/` | Test suite |
| `docs/`, `images/` | Technical reference and screenshots |

## Adding a language

1. Copy `translations/en.json` to a new file, for example `translations/pt.json`.
2. Translate the values and leave the keys unchanged.
3. Add the language to `LANGUAGES` in `i18n.py`, for example `"pt": "Português"`.

It then appears in the language menu.

## Documentation

These documents are in Spanish:

- [Technical reference](docs/REFERENCIA_TECNICA.md): models, criteria, warnings and validation in depth
- [Changelog](CHANGELOG.md)
- [Status of corrections and open points](ESTADO_CORRECCIONES.md)

## License and credits

- Code: [GNU GPL v3](LICENSE).
- Orbitron typeface: [SIL Open Font License 1.1](fonts/OFL.txt).
- Based on [CLASS-E_DESIGN_CALCULATOR](https://github.com/hiperiondev/CLASS-E_DESIGN_CALCULATOR) and on the class-E work of
  Nathan O. Sokal and Frederick H. Raab.
