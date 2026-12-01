# 2U CubeSat Engineering Model

A student capstone project at VJTI, Mumbai: the electronics, software and structure of an **engineering model (EM)** of a 2U CubeSat (10 × 10 × 20 cm). The EM is built to be tested and demonstrated on the bench. A later space-ready design is meant to be derived from it.

**Mission (passive science data collection):**
- **Relative solar flux** with a TSL2591 light sensor, and **UV** with an LTR390.
- **Earth imaging** with a Raspberry Pi camera.
- **Detumbling** with magnetorquers and the B-dot law: a couple of orbits is enough, and no precision pointing is needed.
- **Telemetry and commands** over a 433 MHz LoRa link to a ground station.

## System

```
                         ┌──────────────── 433 MHz LoRa ────────────────┐
                         │                                              │
  ┌──────────────────────┴───────┐                       ┌──────────────┴─────────────┐
  │ TT&C  STM32F446 + RFM98W     │                       │ Ground station             │
  │ beacons, ground packets,     │                       │ LilyGO LoRa bridge + laptop│
  │ emergency commands           │                       │ (ground/gs.py)             │
  └──────────────┬───────────────┘                       └────────────────────────────┘
                 │ I2C (ICD v0.9)
  ┌──────────────┴───────────────┐     ┌───────────────────────────────────────────┐
  │ OBC  Raspberry Pi 4B         │─────│ Payload: Pi camera, TSL2591, LTR390        │
  │ master: polls the boards,    │     └───────────────────────────────────────────┘
  │ runs ground commands, logs   │     ┌───────────────────────────────────────────┐
  │                              │─────│ EPS (no MCU): INA226, pyro MOSFET (GPIO)   │
  └──────────────┬───────────────┘     │ solar panel → MPPT charger → 2S Li-ion     │
                 │ I2C (ICD v0.9)      └───────────────────────────────────────────┘
  ┌──────────────┴───────────────┐
  │ ADCS  STM32F446              │
  │ MPU-6050 gyro, MMC5983MA mag,│
  │ 5 sun sensors, 3 coil drivers│
  └──────────────────────────────┘
```

- **The Pi 4B is the master (OBC).** It polls ADCS and TT&C over I2C, drives the EPS directly (its INA226 monitor and the pyro output), runs the payload and executes ground commands.
- **ADCS and TT&C each have an STM32F446RET6.** They run their own jobs without waiting for the Pi: ADCS detumbles by itself, and TT&C beacons and answers emergency commands even with the Pi hung.
- **The EPS has no microcontroller.**

## Boards

All three are 85 × 84 mm, 2-layer, with the same 74 × 76 mm mounting-hole pattern, so they stack.

| Board | Folder | Main parts | Design record |
|---|---|---|---|
| **ADCS** | [`ADCS/`](ADCS) | STM32F446RET6; MPU-6050 gyro and MMC5983MA magnetometer modules; 5 BPW34 sun sensors with MCP6001 transimpedance amplifiers; 3 DRV8833 drivers for the X/Y/Z magnetorquers | [ADCS](docs/Electronics/ADCS/ADCS_Design_Record.md) |
| **EPS** (Rev 1.1) | [`EPS/CubeSat_EPS/`](EPS/CubeSat_EPS) | solar input with reverse-polarity protection; CN3722 2S MPPT charger; 2S Li-ion pack with BMS; INA226 load monitor; XL4015 5 V and MP1584 3.3 V bucks; IRLZ44N pyro switch (J26 arm plug) | [EPS](docs/Electronics/EPS/EPS_Design_Record.md) |
| **TT&C** (Rev A) | [`TTC/`](TTC) | STM32F446RET6; RFM98W (SX1278) LoRa at 433 MHz, SMA or dipole output; TMP102 temperature sensor | [TT&C](docs/Electronics/TTC/TTC_Design_Record.md) |

- **Panels for fabrication:** [`PANEL/`](PANEL), [`PANEL_jlc/`](PANEL_jlc) (JLCPCB) and [`PANEL_pcbpower/`](PANEL_pcbpower) (PCB Power). Each holds the three boards on one panel, with Gerbers, made by the `make_panel.py` scripts. See [Panels and fabrication](docs/Electronics/Panels_and_Fabrication.md).
- **Structure:** [`satellite_parts/`](satellite_parts) has the SolidWorks assemblies, STEP/STL files and an ANSYS modal analysis of the 2U frame.

**Radio:** downlink 433.300 MHz, uplink 433.800 MHz, SF9 / 125 kHz / CR 4/8, 10 dBm. Both channels sit inside India's licence-free 433 MHz band.

## Software

All in [`Software/`](Software), in three versions:

| Folder | What | Use |
|---|---|---|
| [`Software/Bench Software/`](Software/Bench%20Software) | **The current software**, trimmed for the bench demo. ADCS and TT&C firmware (register-level C, no HAL), the OBC (Python on the Pi), the ICD, the ground station, a PC simulation of the firmware, and the tests. | what runs on the boards |
| [`Software/Flight Software/`](Software/Flight%20Software) | The full version with every orbit-only feature: antenna deployment, emergency lines, duty-cycle limit, ADCS self-checks, and more. | reference, not changed |
| [`Software/Backup Run/`](Software/Backup%20Run) | **Fallback.** Every sensor is wired straight to the Pi, readings go over Wi-Fi to a laptop terminal, and the solar-panel burn is fired from there. It needs no STM32 firmware and no radio. | if the main stack does not work out |

**Bench setup:**
- The magnetorquer is a non-operating model. ADCS computes and reports the coil commands it would drive.
- The antenna is fixed (no deployment).
- The solar panels are released by a nichrome wire, fired by the EPS pyro from the Pi.
- The battery packs are charged off the board and swapped in, with the stack powered down.

**Build and test on a PC** (from `Software/Bench Software/`):
```
python3 firmware/build.py test        # firmware host tests (gcc)
python3 firmware/build.py sim         # PC simulation library of the real firmware
python3 firmware/build.py arm all     # STM32 images (arm-none-eabi-gcc)
python3 -m pytest -q OBC/tests ICD/tests
```
Start with [`Software/Bench Software/README.md`](Software/Bench%20Software/README.md), then the bring-up procedure in [`docs/BRINGUP.md`](Software/Bench%20Software/docs/BRINGUP.md).

## Repository layout

```
ADCS/                 ADCS board: KiCad project, BOM, Gerbers
EPS/                  EPS board: KiCad project (CubeSat_EPS/), schematic PDF
TTC/                  TT&C board: KiCad project, schematic PDF, project libraries
PANEL*/               fabrication panels of the three boards
satellite_parts/      structure: CAD, STEP/STL, ANSYS analysis
Software/
  Bench Software/     current firmware, OBC, ICD, ground station, tests, docs
  Flight Software/    full-feature reference version
  Backup Run/         fallback: all sensors on the Pi, Wi-Fi to a laptop
docs/                 project record, design records, mission notes, report
```

## Documentation

- [`docs/fyp_record.md`](docs/fyp_record.md): the master project record (decisions, revisions and the reasons for them).
- [`docs/Mission_Notes.md`](docs/Mission_Notes.md): early mission and subsystem notes.
- **Design records:** [ADCS](docs/Electronics/ADCS/ADCS_Design_Record.md), [EPS](docs/Electronics/EPS/EPS_Design_Record.md), [TT&C](docs/Electronics/TTC/TTC_Design_Record.md), [panels and fabrication](docs/Electronics/Panels_and_Fabrication.md).
- **Software:**
  - [ICD](Software/Bench%20Software/ICD/ICD.md): the board-to-board and radio interface.
  - [Wiring](Software/Bench%20Software/docs/WIRING.md).
  - [Bring-up](Software/Bench%20Software/docs/BRINGUP.md).
  - [Changelog](Software/Bench%20Software/CHANGELOG.md).
- [`docs/README.md`](docs/README.md): the open items still to resolve.

## Status

- **Boards:** the three are designed and routed (KiCad DRC 0 recorded for TT&C and EPS Rev 1.1), and the fabrication panels are ready.
- **Software:** builds and passes its tests on a PC, using the firmware simulation.
- **Still to do:** bring-up on real hardware, following the checks in `docs/BRINGUP.md`.

## Team

From the PCB silkscreen:
- **ADCS:** Parth Kakirde, Pushkar Dube, Arpit Rajput.
- **EPS:** Abhijit Dalal, Krish Sitafale.
- **TT&C:** Parth Kakirde, Pushkar Dube, Rayon Biswas.

Electronics lead: Parth Kakirde.

## License

[MIT](LICENSE).
