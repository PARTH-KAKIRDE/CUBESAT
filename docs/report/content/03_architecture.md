# Chapter 3 — System Architecture and Mission Concept

## 3.1 Mission Concept of Operations

The engineering model is a passive science platform in ~600 km polar LEO:

1. **Deployment:** the 2U spacecraft is released from its deployer with some residual
   angular rate.
2. **Detumble:** the ADCS autonomously runs B-dot detumbling until the angular rate falls
   below ~2 °/s, within a couple of orbits.
3. **Nominal operations:** the OBC schedules payload measurements (solar flux sampling,
   occasional imaging), maintains EPS telemetry, and exchanges data with the ground
   during passes.
4. **Ground link:** TT&C beacons every ~30 s; the ground station commands and receives
   telemetry through the authenticated LoRa link.

## 3.2 Subsystem Overview

The system is organized into five subsystems:

| Subsystem | Implementation |
|---|---|
| Structure (STR) | Custom frame / panel stack; three 85 × 84 mm PCBs on a shared 74 × 76 mm pattern |
| EPS | Custom board: MPPT charger, 2S battery, dual buck rails, INA226 monitor — **no MCU** |
| OBC / C&DH | Raspberry Pi Compute Module 4 (always on) — master of the I2C link |
| ADCS | STM32F446RET6 + MMC5983MA magnetometer + MPU-6050 IMU + 6× BPW34 sun sensors + 3× DRV8833 MTQ drivers + air-core coils |
| TT&C | STM32F446RET6 + RFM98W LoRa module + LC balun + antenna interface |
| Payload | TSL2591 solar flux sensor + Pi Camera — **no dedicated board**, wired to the OBC |

![Latest design overview](../images/latest_design.jpeg)

## 3.3 Master–Slave Control Architecture

The original brief specified a Raspberry Pi + STM32 master–slave configuration, retained
in the final design:

- **Master — Raspberry Pi CM4 (OBC):** always powered; runs the mission state machine
  (SAFE / NOMINAL / science modes), manages EPS over I2C+GPIO, reads the INA226, runs the
  payload (camera, TSL2591), handles all ground commands, and polls both STM32 slaves.
- **Slaves — STM32F446RET6 on ADCS and TT&C:** run their own subsystem functions
  independently. ADCS boots straight into DETUMBLE without waiting for the OBC and keeps
  detumbling if the OBC link is lost. TT&C owns the radio, beacon timing, uplink
  filtering and emergency commands.

This independence matters for safety: the STM32s keep their critical functions alive even
if the OBC hangs, and TT&C can execute authenticated emergency commands (OBC reset,
power-cycle, watchdog, ADCS reset, radio defaults, burn) without the OBC.

### 3.3.1 Known architectural limitation

I2C is master→slave only: an STM32 slave cannot initiate contact with the OBC. In an
emergency the slave can hold its last state but cannot raise an interrupt over I2C. A
dedicated interrupt line to the OBC is the planned fix; it cannot be added to the
fabricated boards and is deferred to the next board revision.

## 3.4 Inter-Subsystem Bus Architecture

Two I2C buses on the Pi:

| Bus | Pi pins | Devices | Purpose |
|---|---|---|---|
| Link bus `/dev/i2c-1` | GPIO2/3 | ADCS @ 0x32, TT&C @ 0x33 | Command/telemetry between OBC and STM32 slaves, 100 kHz |
| Sensor bus `/dev/i2c-3` | GPIO4/5 | INA226 @ 0x40, TSL2591 @ 0x29 | Payload + EPS sensors wired directly to the OBC |

Each STM32 additionally runs a **local I2C bus** (I2C1) to its own sensors — MPU-6050 and
MMC5983MA on ADCS, TMP102 on TT&C — isolated from the Pi-facing bus so a misbehaving
sensor cannot hang the command link.

Interface frames are defined by **ICD v0.9** (`Software/ICD/`): fixed 32-byte responses,
CRC-16/CCITT-FALSE, per-command status codes, and a strict transaction budget (5 ms
turnaround, 20 ms worst-case reply).

## 3.5 Space-to-Ground Link

```
Ground PC (gs_tool.py) --USB--> LilyGO LoRa32 (433 MHz) --LoRa--> RFM98W on TT&C board
                                                              |
                                              SPI1 <-> STM32F446 (TT&C)
                                                              |
                                              I2C3 slave 0x33 <-> Pi OBC (I2C master)
```

- **Split frequency:** uplink (ground→sat) 433.8 MHz, downlink (sat→ground) 433.3 MHz —
  inside India's licence-free 433.05–434.79 MHz band at 10 dBm (10 mW ERP limit).
- **LoRa:** SF9, 125 kHz, CR 4/8, sync word 0x12, ~1.1 kbit/s raw.
- **Protocol:** custom GL v4 — authenticated commands (HMAC-SHA256 + replay counter),
  OBC-built telemetry beacons, selective-repeat ARQ file downlink (200 B blocks, CRC-32),
  emergency commands executed autonomously by TT&C.
- **Beaconing:** TT&C beacon every ~30 s; the OBC beacon carries system state (battery,
  mode, ADCS rate, temperature, illuminance).

## 3.6 Software Stack

| Element | Platform | Language / OS |
|---|---|---|
| OBC flight software | Raspberry Pi CM4 | Python 3, Linux (PREEMPT-RT planned) |
| ADCS firmware | STM32F446RET6 | C, bare-metal superloop + watchdog |
| TT&C firmware | STM32F446RET6 | C, same shared STM32 platform code |
| Ground software | Laptop / Pi | Python `gs_tool.py`, LilyGO bridge firmware |

The firmware for both STM32 boards shares a common build system (`firmware/build.py`),
CRC/link layer (`ICD/slave/`), and hardware-abstraction layer supporting both the real
boards and a PC simulation — which is how 1,600+ firmware checks run without hardware.

## 3.7 Design Heritage and Decisions

The architecture evolved under EM-first discipline. Notable decisions and their drivers:

- **RPi + STM32 mix** (original brief): the Pi's Linux environment handles payload,
  storage and complex protocols; the STM32s give deterministic real-time control of
  sensors and the radio.
- **EPS has no MCU:** the Pi manages power directly — simplest possible EPS, matching the
  EM scope.
- **Payload has no PCB:** sensors wire to the Pi — removes a whole board and its design
  risk.
- **I2C everywhere** (no CAN/UART backbone): the Pi's single reliable UART and the
  STM32's inability to be master+slave on one I2C peripheral shaped the two-bus design.
- **Modules over discretes:** RFM98W, MPU-6050, MMC5983MA modules avoid RF matching and
  sensor-analog risk.
- **2U over 3U:** compressed timeline and mass/volume; drove air-core MTQs.
