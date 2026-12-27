# 2U CubeSat Engineering Model

A final-year capstone project at VJTI, Mumbai: the electronics, software and structure of an **engineering model** of a 2U CubeSat (10 × 10 × 20 cm), built to be tested and demonstrated on the bench.

> **Want to run it?** Start with [**HOW_TO_RUN.md**](HOW_TO_RUN.md).

## Mission

- Measure **relative solar flux** (TSL2591) and **UV** (LTR390).
- Take **Earth images** with a Raspberry Pi camera.
- **Detumble** with magnetorquers using the B-dot law.
- Send **telemetry** and receive **commands** over a 433 MHz LoRa link to a ground station.

## How it fits together

```
 Ground laptop ──LoRa 433 MHz──> TT&C ──┐
      ^                                  ├─ I2C ──> OBC (Raspberry Pi 4B)
      └────────── Wi-Fi (optional) ──────┘            │   │
                                              ADCS ───┘   └── EPS (INA226, pyro)
```

| Subsystem | Hardware | Job |
|---|---|---|
| **OBC** | Raspberry Pi 4B | Master: polls the boards, runs ground commands, payload and logging |
| **ADCS** | STM32F446, MPU-6050 gyro, MMC5983MA magnetometer, sun sensors, coil drivers | Attitude sensing and detumbling |
| **TT&C** | STM32F446, RFM98W (SX1278) LoRa at 433 MHz, TMP102 | Beacons, ground link, emergency commands |
| **EPS** | Solar panel, MPPT charger, 2S Li-ion, INA226, 5 V / 3.3 V bucks, pyro switch | Power, and the nichrome burn that releases the solar panels |
| **Ground station** | Laptop + LilyGO LoRa board | Commands, telemetry, live display |

The Pi talks to ADCS and TT&C over I2C (the ICD). The EPS has no microcontroller and is driven by the Pi directly.

## Repository

| Folder | Contents |
|---|---|
| [`ADCS/`](ADCS), [`EPS/`](EPS), [`TTC/`](TTC) | KiCad board designs (85 × 84 mm, stackable) |
| `PANEL/`, [`PANEL_jlc/`](PANEL_jlc), [`PANEL_pcbpower/`](PANEL_pcbpower) | Fabrication panels with Gerbers (original, JLCPCB, PCB Power) |
| [`satellite_parts/`](satellite_parts) | Structure: CAD, STEP/STL, ANSYS analysis |
| [`Software/Bench Software/`](Software/Bench%20Software) | Firmware, OBC, ICD, ground station and tests: what runs on the boards |
| [`Software/Flight Software/`](Software/Flight%20Software) | Full-feature reference version (frozen, not changed) |
| [`docs/`](docs) | Design records for each board, panel notes, report |

## Quick start (no hardware needed)

From `Software/Bench Software/`:

```
python3 firmware/build.py test          # firmware tests on a PC
python3 firmware/build.py arm all       # build the STM32 images
pip install pytest
python3 -m pytest -q OBC/tests ICD/tests
```

Setting up the Pi, flashing the boards and watching live readings are all in [HOW_TO_RUN.md](HOW_TO_RUN.md).

## Status

The boards are designed and the panels are ready for fabrication. The software builds and passes its tests against a PC simulation of the firmware. Bring-up on real hardware is next.

## Team

- **ADCS:** Parth Kakirde, Pushkar Dube, Arpit Rajput
- **EPS:** Abhijit Dalal, Krish Sitafale
- **TT&C:** Parth Kakirde, Pushkar Dube, Rayon Biswas

## License

[MIT](LICENSE)
