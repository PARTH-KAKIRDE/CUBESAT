# 2U CubeSat Engineering Model

A final-year capstone project at VJTI, Mumbai: the electronics, software and structure of an **engineering model** of a 2U CubeSat (10 × 10 × 20 cm), built to be tested and demonstrated on the bench.

## Mission

- Measure **relative solar flux** (TSL2591) and **UV** (LTR390).
- Take **Earth images** with a Raspberry Pi camera.
- **Detumble** with magnetorquers using the B-dot law.
- Send **telemetry** and receive **commands** over a 433 MHz LoRa link to a ground station.

## Subsystems

| Subsystem | Hardware | Job |
|---|---|---|
| **OBC** | Raspberry Pi 4B | Master: polls the boards, runs ground commands, payload and logging |
| **ADCS** | STM32F446, MPU-6050 gyro, MMC5983MA magnetometer, sun sensors, coil drivers | Attitude sensing and detumbling |
| **TT&C** | STM32F446, RFM98W (SX1278) LoRa at 433 MHz, TMP102 | Beacons, ground link, emergency commands |
| **EPS** | Solar panel, MPPT charger, 2S Li-ion, INA226, 5 V / 3.3 V bucks, pyro switch | Power, and the nichrome burn that releases the solar panels |
| **Ground station** | Laptop + LilyGO LoRa board | Commands, telemetry, live display |

The Pi talks to ADCS and TT&C over I2C (the ICD). The EPS has no microcontroller and is driven by the Pi directly.

## Repository

```
ADCS/  EPS/  TTC/        KiCad board designs (85 × 84 mm, stackable)
PANEL*/                  fabrication panels with Gerbers
satellite_parts/         structure: CAD, STEP/STL, ANSYS analysis
Software/
  Bench Software/        firmware, OBC, ICD, ground station, tests (what runs on the boards)
  Flight Software/       full-feature reference version (not changed)
  Backup Run/            fallback: all sensors on the Pi, Wi-Fi to a laptop
  How to Run.txt         step-by-step guide to running everything
docs/                    project record and design records
```

## Getting started

Read [`Software/How to Run.txt`](Software/How%20to%20Run.txt) for the full steps. In short, from `Software/Bench Software/`:

```
python3 firmware/build.py test          # firmware tests on a PC
python3 firmware/build.py arm all       # STM32 images
python3 -m pytest -q OBC/tests ICD/tests
```

Readings can be watched live on the laptop over Wi-Fi (`ground/live_view.py wifi`) or over the LoRa radio (`ground/gs.py watch`).

## Status

The boards are designed and the panels are ready for fabrication. The software builds and passes its tests against a PC simulation of the firmware. Bring-up on real hardware is next.

## Team

- **ADCS:** Parth Kakirde, Pushkar Dube, Arpit Rajput
- **EPS:** Abhijit Dalal, Krish Sitafale
- **TT&C:** Parth Kakirde, Pushkar Dube, Rayon Biswas

## License

[MIT](LICENSE)
