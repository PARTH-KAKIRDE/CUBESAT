# Chapter 5 — Electrical Power System (EPS)

## 5.1 Role and Architecture

The EPS generates, stores and distributes power for the whole spacecraft. It is the only
subsystem with **no microcontroller**: the OBC (Pi CM4) monitors the bus through an
INA226 and controls the pyro line directly over GPIO. The EPS design is **Rev 1.1** in
KiCad, board text "EPS PCB 10/2026 VJTI — Abhijit Dalal, Krish Sitafale".

![EPS PCB — top layer](../images/eps_pcb_top.png)

![EPS schematic](../images/eps_sch.png)

## 5.2 Power Chain (as built)

```
SOLAR_IN J1 → F1 (TODO) → Q1 IRF4905 reverse-polarity P-FET → MPPT_IN+
  → U3 CN3722 2S MPPT charger module → VBUS (battery bus, ~6.2–8.4 V)
Battery 2S J4 (BATT+, BATT_MID, BATT−) ↔ J3 BMS module → VBUS
VBUS → J2 INA226 module shunt → VBUS_DIST
VBUS_DIST → F2 5A → U1 XL4015 buck → F5 5A → +5V rail
VBUS_DIST → F3 2.5A → U2 MP1584 buck → F6 2A → +3V3 rail
VBUS_DIST → F4 (TODO ≤2A) → J10 AUX_POWER_OUT (spare, bus voltage)
```

Key points:

- **The bus is battery voltage** (2S Li-ion, ~6.2–8.4 V). The charger and BMS modules
  autonomously switch between solar and battery.
- **The 3.3 V buck runs from VBUS_DIST**, not from 5 V — the two regulated rails are
  independent.
- **No switched loads** on the EM board — distribution is fused only (load switching is
  deferred to the flight model).
- **Protection:** reverse-polarity P-FET on the solar input (Q1, with 12 V zener gate
  clamp), polyfuses on every feed, TVS placeholder (D1, TODO pending panel Voc).

## 5.3 Connectors and Outputs

| Ref | Function | Notes |
|---|---|---|
| J1 | SOLAR_IN (JST-VH) | Solar array input |
| J4 / J3 | Battery pack / BMS module (JST-VH) | 2S pack with balance tap |
| J2 | INA226 module (8-pin) | Bus monitor @ 0x40, shunt between VBUS and VBUS_DIST |
| J6 | OBC_INTERFACE (JST-VH 5) | +5V, GND, SDA, SCL, PYRO_FIRE → the Pi |
| J8 | ADCS_3V3_POWER | +3V3 → ADCS board |
| J9 | TTC_POWER | +3V3 → TT&C board |
| J12, J13 | ADCS_5V_A / ADCS_5V_B | +5V → ADCS coil drivers (two feeds) |
| J10 | AUX_POWER_OUT | Spare protected output at bus voltage |
| J26 | PYRO_ARM | Remove-before-flight shorting plug (+5V → PYRO_ARMED) |
| J25 | Pyro screw terminal | Burn element (DRAIN / PYRO_ARMED) |
| TP1–TP4 | Test points | VBUS, +5V, +3V3, GND |

I2C pull-ups (4.7 kΩ) for the Pi sensor bus are fitted on the EPS (R2/R3). The INA226
sits on the Pi **sensor bus** (`/dev/i2c-3`), separate from the STM32 link bus.

## 5.4 Circuits of Note

### 5.4.1 Solar input and reverse polarity (Rev 1.1 fixes)

Q1 IRF4905 P-FET blocks reverse polarity on the solar input; D5 12 V zener clamps Vgs
(moved to the source side in Rev 1.1 so it actually clamps). C1 was upgraded from an
0805 ceramic to a 100 µF 50 V electrolytic after Rev 1.0's part was below panel voltage.
D1 TVS is a TODO — must have standoff > panel Voc and clamp < 28 V (CN3722 max).

### 5.4.2 MPPT charger

CN3722 2S module. Open checks: 8.4 V float voltage verification, eclipse reverse
leakage, and input maximum (28 V per review notes vs "~24 V" per the teammate power
report — resolve against the module datasheet).

### 5.4.3 Power monitoring (INA226)

The module's shunt sits in series between VBUS and VBUS_DIST, so it measures **total
spacecraft load current** (not solar or battery current separately). Firmware derives
charging state from the voltage trend corrected by I_load × R_int (0.15 Ω pack estimate).

**Open hardware notes (must verify before/at bring-up):**

- Most INA226 modules ship with a 0.1 Ω shunt → only ~0.82 A full scale; the satellite
  can draw ~2 A at low battery. Plan: swap to R010–R020 and set `shunt_ohm`/`max_current_a`.
- J2 pin order vs the module's actual pinout — SDA/SCL may need a crossed wire pair.
- The module's VBUS pin must be jumpered to IN− on the module or bus voltage reads ~0.
- A second INA226 (0x41) for dedicated battery-current sensing is planned but not fitted
  (splice into the battery cable — no PCB change needed).

### 5.4.4 Regulated rails

- **U1 XL4015 → +5V:** feeds the OBC and ADCS coil drivers. F2 5 A in / F5 5 A out.
  Track-width check: the 1.5 mm +5V track is marginal at the full 5 A fuse rating —
  verify against real OBC draw (a Pi CM4 can pull ~3 A).
- **U2 MP1584 → +3V3:** feeds both STM32 boards and sensors. F3 2.5 A in / F6 2 A out
  (2 A = module continuous rating). Rev 1.1 fixed swapped IN/OUT pin labels that would
  have shorted the module.
- Both modules are **adjustable — set 5.0 V / 3.3 V with no load before connecting.**

### 5.4.5 Pyro channel (remove-before-flight safe)

Pi GPIO (PYRO_FIRE, GPIO17 per software) → R15 100 Ω → Q3 IRLZ44N gate (10 kΩ pull-down).
The burn load sits between PYRO_ARMED (+5V through the J26 arm plug) and DRAIN; D6 SS34
is the flyback diode. Without the J26 shorting plug the pyro cannot fire. Open item:
the IRLZ44N is specified at Vgs 4–5 V but the Pi drives 3.3 V — verify full enhancement
at burn current or add a gate driver. A second burn path exists in the TT&C firmware
(BURN_EN) — the team must pick one for the flight article.

### 5.4.6 Power indicator

D8 red LED + R4 220 Ω on +5V (~14 mA continuous — noted for power-budget runs).

## 5.5 Bill of Materials (key parts)

| Ref | Part | Function |
|---|---|---|
| U3 | CN3722 2S MPPT module | Solar charger |
| U1 | XL4015 buck module | 5 V rail |
| U2 | MP1584 buck module | 3.3 V rail |
| J2 | INA226 module | Bus monitor |
| Q1 | IRF4905 (TO-220) | Reverse-polarity P-FET |
| D5 | 1SMA5927 12 V zener | Q1 gate clamp |
| D1 | TVS — TODO | Solar input clamp |
| C1 | 100 µF 50 V electrolytic | Solar input bulk |
| Q3 | IRLZ44N (TO-220) | Pyro low-side switch |
| D6 | SS34 | Pyro flyback |
| F1–F6 | Polyfuses 1.5×Isc / 5A / 2.5A / ≤2A / 5A / 2A | Distribution protection |
| H1–H4 | M4 Ø4.3 mm | Mounting, 74 × 76 mm |

## 5.6 Power Budget (preliminary — teammate report, unverified)

| Situation | Power | Current @ 7.4 V |
|---|---|---|
| Normal running | ~6 W | ~0.9 A |
| Worst case | ~8.5 W | ~1.3 A |

The breakdown behind these figures, battery capacity, eclipse fraction and MTQ current
draw were not finalized — MTQ characterization was the blocking item. See Chapter 10.

## 5.7 Software Interface

`Software/OBC/EPS/EPS.py` implements the OBC side: INA226 at 0x40, 64-sample averaging,
power-state estimation (sun/eclipse from ADCS + TSL2591, charging from voltage trend),
SAFE entry below 6.6 V, SD-card sync below 6.2 V. Ground commands `GL_EPS_GET` and
`GL_EPS_GET_STATE` return battery voltage, load/battery current, solar power, SOC, state
and flags. Unit tests exist (`OBC/tests/test_eps.py`); no hardware run is recorded yet.

## 5.8 Status and Open Items

- Schematic/PCB: complete, Rev 1.1, ERC 0 errors / DRC 0 (per design record; KiCad files
  in `EPS/CubeSat_EPS/`).
- Manufacturing: boards **received**; soldering in progress.
- Open: D1 TVS part, F1/F4 fuse values, INA226 pin-order/shunt checks, CN3722 float
  voltage, buck set-points, Q3 gate drive at 3.3 V, battery capacity, two-burn-path
  decision, INA219-vs-INA226 naming in older docs (the fitted part is INA226).
