# ADCS board

The **Attitude Determination and Control System** board of the 2U CubeSat engineering model. It slows the satellite's tumble with magnetorquers (B-dot control), works out where the Sun is, and reports everything to the on-board computer over I²C.

KiCad 2-layer board, 1.6 mm FR-4, **85.2 × 84.2 mm**, with the same 74 × 76 mm mounting-hole pattern as the EPS and TT&C boards so the three stack.

## What is on the board

| Part | Function |
|---|---|
| **STM32F446RET6** (U1) | Runs the ADCS firmware, on the internal 16 MHz clock |
| **3 × DRV8833** (U3–U5) | One H-bridge per axis (X, Y, Z) driving external air-core coils; each is current-limited to about 200 mA by a 1 Ω sense resistor |
| **6 × MCP6001** (U6–U11) | Transimpedance amplifiers for up to six BPW34 sun-sensor photodiodes (680 Ω feedback, 22 pF) |
| MMC5983MA magnetometer | Off-board module on J10 (I²C, 0x30), meant to sit on a flex cable away from the coils |
| MPU-6050 gyro | Off-board module on J12 (I²C, 0x68, interrupt on PA15) |
| Fuses | F1 2 A on the 5 V input, F2 500 mA on the 3.3 V input |
| Test points | 20 (rails, coil outputs, amplifier outputs, current sense) |

The board has no sensors soldered on it apart from the amplifiers: the magnetometer, gyro, photodiodes and coils all connect through JST connectors.

## Connectors

| Ref | Use |
|---|---|
| J1, J2, J3 | Magnetorquer coils X, Y, Z |
| J4–J9 | Sun-sensor photodiodes SS1–SS6 |
| J10 | Magnetometer module |
| J11 | Link to the Raspberry Pi (I²C slave, address **0x32**) |
| J12 | MPU-6050 gyro module |
| J14 | 3.3 V in from the EPS |
| J15 | 5 V in from the EPS (coil drivers) |
| J16 | Tag-Connect TC2030 for SWD and SWO debug |

Two ground nets are used, GND and GNDA (analogue), joined at one point by the 0 Ω resistor R15.

## Files

| File | What |
|---|---|
| `ADCS.kicad_sch`, `ADCS.kicad_pcb`, `ADCS.kicad_pro` | KiCad schematic, layout and project |
| `ADCS.csv` | Bill of materials (KiCad export: reference, value, footprint) |
| `ADCS_Gerber/` | Gerbers and drill files for this board on its own |
| `Library.pretty/`, `fp-lib-table` | Footprint library (Tag-Connect) |
| `temp-freerouting.dsn` | Leftover autorouter export |

To order, use one of the panel folders ([`PANEL_jlc/`](../PANEL_jlc), [`PANEL_pcbpower/`](../PANEL_pcbpower)) rather than these single-board Gerbers.

## Firmware

The firmware is in [`Software/Bench Software/ADCS/`](../Software/Bench%20Software/ADCS) (bench build) and, as a reference, [`Software/Flight Software/ADCS/`](../Software/Flight%20Software/ADCS). It runs B-dot detumbling, computes the Sun direction, calibrates the gyro at boot and serves telemetry and commands to the OBC.

On the bench the magnetorquers are a **non-operating model**: the firmware reports the coil duty it would apply, and a scope or LED on a coil output shows it.

## Status

- The board is designed, manufactured, assembled and powered up. Its schematic and PCB were checked with ERC and DRC and reviewed by an external engineer.
- The firmware passes its PC simulation tests. It has not yet been flashed and run on this board.
- Up to six sun-sensor channels exist, but only some photodiodes are fitted, and the bench firmware is set up for five faces. Which channel is on which face is set in `board_config.h`.
- Coil polarity, axis orientation and the magnetometer offset are set during bring-up. See [`docs/BRINGUP.md`](../Software/Bench%20Software/docs/BRINGUP.md).

The full design record is in [`Documents/Electronics/ADCS/`](../Documents/Electronics/ADCS/ADCS_Design_Record.md).

**Designed by** Parth Kakirde, Pushkar Dube and Arpit Rajput (VJTI).
