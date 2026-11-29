# Appendices

## Appendix A — Board Summary

| Board | Size | Layers | MCU | Key functions |
|---|---|---|---|---|
| EPS Rev 1.1 | 85 × 84 mm | 2 | none | MPPT charge, 2S battery, 5 V/3.3 V bucks, INA226, pyro, fused distribution |
| ADCS | 85 × 84 mm | 2 | STM32F446RET6 | B-dot detumble, 3× DRV8833 MTQ, 6× TIA sun sensors, MMC5983MA+MPU-6050, I2C slave 0x32 |
| TT&C Rev A | 85 × 84 mm | 2 | STM32F446RET6 | RFM98W LoRa 433 MHz, TMP102, deploy/burn logic, ECMD, I2C slave 0x33 |

Common: 74 × 76 mm M4 mounting pattern, JST-PH/JST-XH connectors, Tag-Connect SWD (ADCS,
TT&C), test points on all boards.

## Appendix B — I2C Address Map

| Address | Device | Bus | Board |
|---|---|---|---|
| 0x32 | ADCS STM32 | Pi link `/dev/i2c-1` | ADCS J11 |
| 0x33 | TT&C STM32 | Pi link `/dev/i2c-1` | TT&C J5 |
| 0x40 | INA226 (EPS monitor) | Pi sensor `/dev/i2c-3` | EPS J2/J6 |
| 0x41 | INA226 #2 (battery I) — not fitted | Pi sensor | battery cable splice |
| 0x29 | TSL2591 solar flux | Pi sensor | payload |
| 0x30 | MMC5983MA magnetometer | ADCS local I2C1 | ADCS J10 |
| 0x68 | MPU-6050 IMU | ADCS local I2C1 | ADCS J12 |
| 0x48 | TMP102 temperature | TT&C local I2C1 | TT&C |

## Appendix C — RF Parameters

| Parameter | Value |
|---|---|
| Transceiver | RFM98W-433S2 (SX1278) module |
| Downlink / uplink | 433.300 / 433.800 MHz |
| Band | LoRa, SF9, 125 kHz, CR 4/8, sync 0x12 |
| TX power | 10 dBm (PA_BOOST, max 17) |
| Raw bit rate | ~1.1 kbit/s; 24 B packet ≈ 280 ms airtime |
| Regulatory basis | India licence-free 433.05–434.79 MHz, 10 mW ERP (project ICD claim — confirm) |
| Antenna | SMA edge → RG-316 → COTS antenna (decision open) |

## Appendix D — Open Items Consolidated

**Must resolve before report final / flight model:**

1. OBC exact model marking (CM4 vs 4B in ICD text) and real current draw.
2. Mounting-hole diameter reconciliation (Ø4.0 vs Ø4.3 mm).
3. Panel fabrication variant used (JLCPCB vs PCB Power) — boards received; record which
   file was sent for the report's fabrication section.
4. Sun-sensor count documentation (board/firmware = 6; old notes = 2).
5. Air-core MTQ final parameters and dipole requirement (0.01 vs 0.05 A·m²).
6. Link budget recompute with real antenna gains; antenna type decision.
7. Regulatory route (licence-free vs amateur) and ERP compliance.
8. TT&C final-PCB missing parts (J8, R20, R21, D9, D10) — patch or respin.
9. EPS: panel Voc/Isc → D1 TVS, F1 fuse; battery capacity; INA226 shunt/pin-order;
   CN3722 float voltage; two-burn-path decision.
10. Mechanical chapter content (structure, mass, deployment) — teammate to supply.
11. Clock source note: both STM32s run on internal 16 MHz HSI despite fitted crystals
    on TT&C (firmware choice, not a defect).
12. Reasons for several Nov-2026 changes were never recorded (RPi model switch, TIA
   values, UV drop, webcam→Pi Camera, sun-sensor reduction) — documented as EM trade-offs.

## Appendix E — Source Documents

- `docs/fyp_record.md` — master project record (decisions/revisions)
- `docs/Mission_Notes.md` — early mission notes
- `docs/Electronics/{EPS,ADCS,TTC}/` — subsystem design records
- `docs/Electronics/Panels_and_Fabrication.md` — panel/fab record
- `Software/ICD/ICD.md` v0.9 — interface control document
- `Software/CHANGELOG.md` — software revision history
- `docs/Solar-panel.pdf` — solar array analysis
- `docs/CubeSat EPS — Power Need and Solar Panel Selection.pdf` — power budget (unverified)
- `docs/refrence/` — reference reports (TrafoGuard FYP, merged literature PDF)
- `satellite_parts/` — mechanical CAD (SolidWorks/STEP/STL), Ansys model
