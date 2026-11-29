# Chapter 6 — Attitude Determination and Control System (ADCS)

## 6.1 Role and Success Criterion

The ADCS stops the satellite tumbling after deployment. **Success criterion: detumble
within a couple of orbits.** No precision pointing is required; the NOMINAL-mode pointing
law is explicitly TBD. The board is "ADCS PCB 10/2026 VJTI — Parth Kakirde, Pushkar Dube,
Arpit Rajput", 85 × 84 mm, 2-layer.

![ADCS PCB — top layer](../images/adcs_pcb_top.png)

![ADCS PCB — bottom layer](../images/adcs_pcb_bottom.png)

![ADCS schematic](../images/adcs_sch.png)

## 6.2 Architecture

```
EPS 3.3V (J14, F2 500mA) ──► 3.3V rail ──► STM32F446 (U1), 6× MCP6001 TIAs, sensor modules
EPS 5V   (J15, F1 2A)   ──► 5V rail   ──► 3× DRV8833 VM (U3 X, U4 Y, U5 Z)

Pi (I2C master) ◄── J11 ──► I2C3 PA8/PC9, slave @ 0x32
MMC5983MA module ◄── J10 ──► I2C1 PB6/PB7 (master) @ 0x30
MPU-6050 module  ◄── J12 ──► I2C1, INT → PA15
BPW34 ×6 ◄── J4..J9 ──► MCP6001 TIA ×6 ──► PA0..PA5 (ADC1 ch0–5)
STM32 PWM ──► DRV8833 ──► AOUT ──► J1/J2/J3 ──► air-core coils X/Y/Z
SWD/SWO ◄── J16 Tag-Connect TC2030
```

- **MCU:** STM32F446RET6 (LQFP-64), internal 16 MHz HSI (no crystal fitted), SWD debug
  via Tag-Connect TC2030, log over SWO.
- **Magnetometer and IMU are off-board modules** on JST-PH headers — the MMC5983MA on a
  flex-cable daughterboard position away from the coils, the MPU-6050 (GY-521 style) on
  J12. This keeps ferrous/module magnetics away from the coils and the Earth's-field
  measurement.
- **Two grounds:** GND (digital/power) and GNDA (analog: TIAs, VSSA), joined at a single
  point by R15 0 Ω — standard mixed-signal discipline.

## 6.3 Bill of Materials (key parts)

| Ref | Part | Function |
|---|---|---|
| U1 | STM32F446RETx | MCU |
| U3–U5 | DRV8833PWP ×3 | MTQ drivers, one per axis (A-bridge only) |
| U6–U11 | MCP6001-OT ×6 | Sun-sensor transimpedance amps |
| R4–R9 | 680 Ω | TIA feedback resistors |
| C15–C20 | 22 pF | TIA feedback capacitors |
| R1/R2/R3 (1 Ω) | AISEN sense | Coil current sense → test points |
| F1 / F2 | 2 A / 500 mA | 5 V / 3.3 V input fuses |
| J1–J3 | JST-PH 2-pin | Coils X/Y/Z (air-core, off-board) |
| J4–J9 | JST-PH 2-pin | Photodiodes SS1–SS6 |
| J10 / J12 | JST-PH 4/8-pin | Magnetometer / MPU-6050 modules |
| J11 | JST-PH 3-pin | Pi link (SDA, SCL, GND) |
| J14 / J15 | JST-XH | 3.3 V / 5 V power in |
| J16 | Tag-Connect TC2030 | SWD debug |
| TP1–TP20 | Test pads | Rails, coil outputs, TIA outputs, AISEN |

## 6.4 Sensor Suite

| Sensor | Interface | Address / channel | Notes |
|---|---|---|---|
| MMC5983MA magnetometer | I2C1 | 0x30 | Sampled **only with coils off** (20 ms settle) |
| MPU-6050 gyro/accel | I2C1 + INT@PA15 | 0x68 | Gyro every 100 ms, ±500 °/s, zero-rate offset at boot |
| BPW34 sun sensors ×6 | ADC1 ch0–5 via TIA | — | Zero-bias photovoltaic TIA: Vout = I_photo × 680 Ω |

- **Magnetometer** on a flex-cable daughterboard keeps it clear of coil fields; sampled
  strictly between coil pulses.
- **Gyro** provides angular rate for B-dot refinement and Sun-vector propagation between
  ADC samples; its zero-rate offset is measured automatically at boot.
- **Sun sensors:** BPW34 photodiodes into MCP6001 TIAs. Six channels are fitted on the
  board (one per face). Firmware treats the brighter diode of each opposite pair as the
  face reading, classifies sunlit/eclipse by threshold, and detects dead diodes.
  [Note: earlier project notes mentioned reducing to two sensors; the fabricated board
  and firmware use all six channels.]

### 6.4.1 TIA design revision

The feedback values were revised from Rf 47 kΩ / Cf 10 pF to **680 Ω / 22 pF** during
design review. Analysis shows the original values would saturate the MCP6001 output in
full sunlight (~3.5 mA photocurrent × 47 kΩ ≫ 3.3 V rail); 680 Ω keeps the output near
2.4 V — inside the ADC range and consistent with the firmware's default full-scale
count of ~3000. The non-inverting inputs are AGND-referenced; feedback components are
not grounded (correct AGND/GND discipline).

**Harness check pending:** photodiode polarity must be verified with a torch before
final wiring — on a single supply the TIA output can only swing positive, so the
cathode must face the op-amp input.

## 6.5 Magnetorquers

- **Drivers:** three DRV8833 H-bridges, **one per axis** (A-channel only, B unused).
  Per-axis parts are deliberate: DRV8833 thermal shutdown is per-die, so a fault on one
  axis cannot cascade to another.
- **VM = EPS 5 V rail.** VCP = 0.01 µF to VM (datasheet-corrected), VINT = 2.2 µF,
  nSLEEP pulled down 100 kΩ (asleep at boot), nFAULT pulled up 10 kΩ.
- **AISEN = 1 Ω** per axis → driver current limit ≈ 200 mV/1 Ω ≈ **200 mA per coil**.
  Coil current is observable only at TP18–TP20 (1 mV = 1 mA).
- **PWM:** TIM8 (X), TIM3 (Y), TIM1 (Z) at 20 kHz (16 MHz / 800).
- **Coils:** air-core, off-board, on J1–J3. Turns/wire/dipole are recorded in the
  design record; PCB-trace coils were rejected (~537× below requirement). Iron-core
  rod coils (15-turn, ~0.059 A·m²) were the earlier design, superseded by air-core.

## 6.6 Firmware (fw 0.5.0)

Bare-metal C on the STM32, ~1,400 lines, sim-tested (1,354 firmware checks passing on
PC). Provenance note: the base firmware came from a reference codebase and was reviewed
and fixed line-by-line by the team (fw 0.3.0–0.5.0 are the team's changes).

**Control cycle (1 s period):** coils off → 20 ms settle → magnetometer measure (poll
from 9 ms, timeout 50 ms) → sun sensors → B-dot → coils on with new duty.

**B-dot law:** duty‰ = −(gain/1000)·dB/dt; default gain 300,000; if any axis saturates,
all three scale together to preserve dipole direction.

**Detumbled flag:** rate < 2.00 °/s sustained 60 s; clears above 5.00 °/s (hysteresis).

**Modes:** SAFE (drivers asleep), DETUMBLE (boot default), NOMINAL (coils off,
MTQ_MANUAL test pulses allowed). Autonomy: resumes DETUMBLE by itself 30 s after a
sensor/driver fault clears if the OBC is silent; back-off doubles to 32 min.

**I2C slave interface @ 0x32** on Pi link bus (I2C3, PA8/PC9), 32-byte frames per ICD v0.9,
commands 0x20–0x28 (B-dot gain, thresholds, timing, MTQ manual, offsets, sun config).
Telemetry pages 0–4: field+gyro, raw sun+coil duty, dB/dt+rate+temp+flags, gyro offset,
sun direction+eclipse+dead faces.

## 6.7 PCB Design

- 85 × 84 mm, 2 layers, 1.6 mm FR-4; 965 track segments (0.5 mm power runs, 0.2 mm
  signal, 0.15 mm fine); 98 vias (0.6/0.3 mm, 0.2 mm thermal vias under DRV8833s).
- Uniform width scheme chosen for routing simplicity over a theoretically optimal one.
- 20 test points covering rails, coil outputs, TIA outputs and AISEN.
- Ground fill on both layers; AGND/GND as separate nets joined at R15.
- DRC clean; schematic↔PCB parity verified programmatically (all 103 references match).

## 6.8 Verification Status

- **Sim-tested:** B-dot law, gyro offset, recovery back-off, sun direction on a 324-point
  grid (≤1.2°), albedo rejection, dead-diode detection — all passing in the firmware
  simulator (1,354 checks).
- **Not yet hardware-tested:** flashing to the real board, sensor reads, coil drive,
  sun channels, Pi link — boards received, bring-up pending.
- **Bench values TBD at bring-up:** axis maps/signs, coil polarity, mag hard-iron
  offset, gyro offset, sun channel→face map, light thresholds.

## 6.9 Open Items

1. Air-core coil final parameters vs dipole requirement (0.01 vs 0.05 A·m² in notes —
   settle which applies).
2. Coil current cap (200 mA) vs coil design.
3. Photodiode orientation check at harness build.
4. VDDA references raw 3.3 V (no LC/REF3033 as originally intended) — expect some ADC
   noise.
5. Sun-sensor count in docs (2 vs 6) — board and firmware use 6.
6. Mounting-hole size mismatch with EPS (Ø4.0 vs Ø4.3 mm).
