# Chapter 8 — Payload

## 8.1 Role

The payload is the science objective of the mission: **relative solar-flux measurement**
and **opportunistic Earth imaging**. Consistent with EM-first scope, the payload has
**no dedicated PCB** — all instruments connect directly to the OBC (Pi CM4) and are
powered through it.

## 8.1 Payload Complement

| Instrument | Part | Interface | Power | Notes |
|---|---|---|---|---|
| Solar flux sensor | TSL2591 | I2C @ 0x29 (Pi sensor bus) | ~0.2 mA | Relative light-intensity indicator; **not calibrated irradiance** — documented as such |
| Camera | Raspberry Pi Camera (CSI) | CSI-2 direct to CM4 | ~250 mA peak | Opportunistic nadir imaging via `rpicam-still`; EXIF thumbnails are the first downlinked files |

Dropped during the project (recorded decisions):

- **UV sensor (VEML6075)** — dropped Nov 2026 (payload reduced to flux + imaging).
- **Dedicated Payload STM32 board** — removed; sensors moved onto the Pi's buses.
- **USB webcam** — replaced by the Pi Camera on CSI (better integration, lower CPU).
- Magnetometer/IMU are **shared with ADCS** — no separate payload units (the payload
  reads ADCS telemetry for magnetic context rather than duplicating sensors).

## 8.2 Data Handling

- TSL2591 lux/IR readings are polled by the OBC and reported in the OBC beacon
  (`lux` field) and EPS GET_STATE telemetry.
- Camera captures are stored on the Pi's SD card; downlink uses the TT&C file-transfer
  protocol (Selective-Repeat ARQ, 200 B blocks, CRC-32). A 50 kB image takes ~8 min at
  the nominal link rate; the 3–5 kB EXIF thumbnail takes under a minute — thumbnails are
  the practical first downlink product.
- Sun/eclipse state for payload scheduling comes from ADCS sun sensors and the TSL2591
  itself.

## 8.3 Placement

Per the mechanical layout intent: the solar-flux sensor faces the zenith/top panel (away
from Earth albedo and the nadir camera); the camera sits on the nadir face with a clear
view of Earth. Final mounting is part of the mechanical design (Chapter 4 — teammate to
complete).

## 8.4 Status

- Sensors chosen and bus addresses assigned in ICD v0.9.
- Payload drivers implemented in the OBC software (`OBC/Payload/`), sim-tested.
- No hardware capture test recorded yet — pending board arrival and bring-up.
