# 2U CubeSat Engineering Model

**Design and Development of a 2U CubeSat Engineering Model**: a B.Tech final-year project at the Electronics Engineering Department, VJTI Mumbai (2026–27), supervised by Dr. N. S. Agrawal.

This repository holds everything for a **ground-based engineering model (EM)** of a 10 × 10 × 20 cm CubeSat: three custom PCBs, the CAD for the machined enclosure, the flight-style software, and the design records. The EM validates the architecture, interfaces and software of a satellite bus. **It is not a flight unit** and makes no claim of space qualification.

> **Want to run it?** Go to [**HOW_TO_RUN.md**](HOW_TO_RUN.md).
> **Want the full story?** Read the [project report](Documents/report/CubeSat_Report_final.docx).

## Mission

A small science platform for low Earth orbit (600 km near-polar orbit assumed for the analysis; no launch is planned):

| Objective | How |
|---|---|
| Relative solar flux | TSL2591 light sensor (relative intensity, not calibrated irradiance) |
| Ultraviolet intensity | UV sensor on the Pi (GUVA-S12SD in the report; LTR390 in the current bench software) |
| Magnetic field along the orbit | MMC5983MA magnetometer, shared with the ADCS |
| Earth imaging | Raspberry Pi camera, nadir-facing; EXIF thumbnails are downlinked first |
| Detumbling | B-dot control with three magnetorquers; the only attitude requirement is to slow the tumble, no pointing |
| Telemetry and commands | Authenticated 433 MHz LoRa link to a ground station |

## Architecture

```
                        433 MHz LoRa
  Ground laptop ◄──────────────────────► TT&C  (STM32F446 + RFM98W, addr 0x33) ──┐
  (gs.py + LilyGO bridge)                                                        │ I²C link bus
        ▲                                                                        ├──────────►  OBC
        └──── Wi-Fi live feed (bench only) ────────────────────────────────────  │            Raspberry Pi
                                                ADCS (STM32F446, addr 0x32) ─────┘                │
                                                 magnetometer, gyro, sun sensors,                 │ I²C sensor bus
                                                 3 × DRV8833 coil drivers                         ├─ EPS: INA226 (0x40), pyro GPIO
                                                                                                  └─ Payload: TSL2591 (0x29), UV, camera
```

The **OBC** is the I²C master and runs the mission logic, payload, logging and ground commands. **ADCS** and **TT&C** are STM32F446 slaves that run on their own once powered. The **EPS** has no microcontroller; the Pi reads it and fires the pyro channel. The interface between all of them is defined once, in the [ICD](Software/Bench%20Software/ICD) (v0.9).

| Subsystem | Key hardware | What it does |
|---|---|---|
| **EPS** | Solar input with reverse-polarity FET, CN3722 MPPT charger, 2S Li-ion pack with BMS, XL4015 (5 V) and MP1584 (3.3 V) bucks, INA226 monitor, pyro MOSFET | Generates, stores and distributes power; the pyro channel burns the nichrome wire that releases the solar panels |
| **ADCS** | STM32F446, MMC5983MA magnetometer, MPU-6050 gyro, BPW34 sun sensors via transimpedance amplifiers, 3 × DRV8833 | Reads attitude sensors and runs B-dot detumbling; the coils are a demonstration model |
| **TT&C** | STM32F446, RFM98W (SX1278) LoRa, TMP102 | Beacons, authenticated command link (Ground Link v4, HMAC-SHA256, replay protection), file downlink with selective-repeat ARQ, emergency commands |
| **Payload** | TSL2591, UV sensor, Pi camera, shared magnetometer | Science measurements and imaging, driven by the OBC |
| **Mechanical** | CNC-machined 2U aluminium enclosure, hinged 4-panel solar array | Holds the three-board stack (84 × 85 mm boards, 74 × 76 mm hole pattern) |
| **Ground station** | Laptop, LilyGO TTGO LoRa32 bridge | Commands, telemetry, live display, image download |

## Repository

| Folder | Contents |
|---|---|
| [`EPS/`](EPS), [`ADCS/`](ADCS), [`TTC/`](TTC) | KiCad projects for the three boards (2-layer FR-4, 1.6 mm) |
| [`PANEL/`](PANEL), [`PANEL_jlc/`](PANEL_jlc), [`PANEL_pcbpower/`](PANEL_pcbpower) | Manufacturing panels with Gerbers: original, JLCPCB version, and the PCB Power version (the one preferred, as it can be fabricated in India) |
| [`Software/Bench Software/`](Software/Bench%20Software) | **The working software**: STM32 firmware, OBC (Python), ICD, ground station, tests. Start here. |
| [`Software/Flight Software/`](Software/Flight%20Software) | Full-feature reference version (frozen) |
| [`satellite_parts/`](satellite_parts) | Enclosure CAD (SolidWorks, STEP, STL), magnetorquer model, ANSYS analysis |
| [`Documents/`](Documents) | Design record for each board, panel and fabrication notes, the project report |

Inside `Software/Bench Software/`: `ICD/` (interface headers and Python), `OBC/`, `ADCS/` and `TTC/` (firmware), `ground/` (`gs.py`, `live_view.py`, LilyGO bridge), `firmware/` (build system, PC simulation, tests), and `docs/` (wiring, Pi setup, bring-up checklists).

## Quick start (no hardware needed)

From `Software/Bench Software/`:

```
python3 firmware/build.py test          # firmware tests on a PC
python3 firmware/build.py arm all       # build the STM32 images (needs arm-none-eabi-gcc)
pip install pytest
python3 -m pytest -q OBC/tests ICD/tests
```

Setting up the Pi, flashing the boards and watching live readings are in [HOW_TO_RUN.md](HOW_TO_RUN.md). The first run on real boards should follow [`docs/BRINGUP.md`](Software/Bench%20Software/docs/BRINGUP.md).

## Status

What has been **done and tested**, and what has **not**, kept separate on purpose:

| Area | State |
|---|---|
| Three PCBs (EPS, ADCS, TT&C) | Designed, manufactured, hand-assembled and powered up. ERC/DRC clean; ADCS reviewed by an external engineer |
| Enclosure | CNC-machined; mass and centre of gravity not measured |
| Payload sensors and camera | Tested on hardware and working |
| Firmware, OBC, ICD, ground software | Pass their tests **on a PC against a simulation of the firmware** (1742 firmware checks, 160 OBC tests, 56 ICD tests in the latest bench run) |
| Flashing and running on the real STM32 boards, the Pi link | Not yet done |
| Magnetorquer, antenna | Demonstration models only. The B-dot logic can be shown on the bench; real detumbling needs a suspension rig |
| 433 MHz radio link | Link budget calculated only. Not tested over the air; the bench demo uses Wi-Fi for live readings |
| Power | Load budget (3.5–4.5 W nominal, up to ~9 W peak) is an estimate. The four-panel array is probably too small to close the energy balance (≤ 3.6 W with only one wing facing the sun); needs measurement |

**Known limitations** (full list in the report, chapters 4–8):
- Only two of the six sun-sensor channels on the ADCS board are populated in the report's hardware; the bench firmware is set up for five.
- The TT&C PCB is missing J8, R20, R21, D9 and D10 from the schematic, so the hardware reset, burn and ESD circuits should not be relied on.
- Mounting-hole diameters differ between boards (EPS 4.3 mm, ADCS and TT&C 4.0 mm).
- The INA226 module's stock 0.1 Ω shunt limits it to ~0.8 A; a 10–20 mΩ shunt is needed.
- Prototype radio frequencies (433.300 and 433.800 MHz) have no regulatory clearance for space use.

## Next steps

Bring-up of the firmware on the real boards; measure load current and panel I-V and redo the energy balance; build and test the air-core coils; measure the antenna (VSWR, gain, output power) and test the radio over the air; fix the TT&C layout and mounting holes in the next board revision.

## Documentation

- [`HOW_TO_RUN.md`](HOW_TO_RUN.md): set up and run the bench system
- [`Documents/report/`](Documents/report): the full project report
- [`Documents/Electronics/`](Documents/Electronics): EPS, ADCS and TT&C design records, panel and fabrication notes, link budget
- [`Software/Bench Software/README.md`](Software/Bench%20Software/README.md): what "bench" means for the code, and what was left out
- [`Software/Bench Software/ICD/ICD.md`](Software/Bench%20Software/ICD/ICD.md): the interface control document

## Team

**Report authors:** Parth Kakirde, Abhijit Dalal, Aahaan Phadnis. **Supervisor:** Dr. N. S. Agrawal, Electronics Engineering Department, VJTI.

**Board design:**
- **ADCS:** Parth Kakirde, Pushkar Dube, Arpit Rajput
- **EPS:** Abhijit Dalal, Krish Sitafale
- **TT&C:** Parth Kakirde, Pushkar Dube, Rayon Biswas

## License

[MIT](LICENSE)
