# Chapter 9 — Flight Software and Ground Segment

## 9.1 Software Architecture

The software follows the same master–slave split as the hardware:

```
┌──────────────────────────── OBC (Pi CM4, Python) ────────────────────────────┐
│  main loop: SAFE/NOMINAL state machine, mission scheduling, payload, logging  │
│  EPS driver (INA226), payload drivers (TSL2591, camera), file store           │
│  I2C master: link bus (ADCS 0x32, TT&C 0x33) + sensor bus (INA226, TSL2591)   │
└───────┬──────────────────────────────┬───────────────────────────────────────┘
        │ I2C link bus                  │ LoRa (via TT&C)
   ┌────▼─────┐                   ┌─────▼──────┐         ┌─────────────────────┐
   │  ADCS    │                   │   TT&C     │  LoRa  │  Ground: gs_tool.py │
   │ STM32F4  │                   │  STM32F4   │◄──────► │  + LilyGO bridge    │
   │ fw 0.5.0 │                   │  fw 0.4.2  │ 433MHz │  on LilyGO LoRa32   │
   └──────────┘                   └────────────┘        └─────────────────────┘
```

- **ICD v0.9** (`Software/ICD/`) is the single source of truth for both buses: C headers
  compiled into the firmware and a generated Python module for the OBC — nothing is
  hand-copied, and a consistency check (`gen_icd_py.py --check`) guards drift.
- **Ground link v4** (`ground_link.h`) defines the LoRa packet protocol with HMAC
  authentication and replay counters.

## 9.2 OBC Flight Software (Python)

Package `Software/OBC/` (~114 unit tests, 32 of which run against the firmware
simulation library):

- **Main loop / state machine:** SAFE (low battery <6.6 V), NOMINAL, science scheduling.
- **EPS:** INA226 polling (64-sample average, ~141 ms cadence), power-state estimation
  (sun/eclipse, charging, SOC), thresholds (low 6.6 V → SAFE, recover 7.0 V, critical
  6.2 V → sync storage, full 8.3 V).
- **Links:** `TtcClient` for TT&C commands/telemetry/file transfer; slave link layer for
  ADCS/TT&C I2C transactions with BUSY retry within the 20 ms budget.
- **Ground commands:** routed through the OBC with per-target allowlists; SET_RADIO is
  deliberately **not** forwardable from the ground (a wrong value would cut the uplink
  with no way back).
- **Storage:** SD-card logging with sync-on-critical-battery; file downlink server side
  (ARQ sender).
- Runs as a systemd service on the Pi (`OBC/systemd/`); setup in `docs/RPI_SETUP.md`.

## 9.3 STM32 Firmware

Both boards share `firmware/` platform code (build system, I2C slave link layer, flash
journal, hardware abstraction with a simulated-hardware backend).

| Board | Version | Size | Highlights |
|---|---|---|---|
| ADCS | fw 0.5.0 | ~1,400 lines | B-dot detumble, sun algorithm, gyro offset, 5 telemetry pages, 9 ICD commands |
| TT&C | fw 0.4.2 | ~1,000 lines | LoRa driver, beacons, queues, ECMD, burn/deploy, flash journal, SET_RADIO revert |

Build: `firmware/build.py arm all` (ARM GCC); `build.py test` runs 1,616 firmware checks;
`build.py sim` produces a host library that runs the **real firmware logic** on the PC —
the basis of all simulation evidence in this report.

## 9.4 Interface Control Document (ICD v0.9)

- **I2C link:** Pi master ↔ slaves at 0x32/0x33, 100 kHz, fixed 32-byte responses,
  CRC-16/CCITT-FALSE, 20 ms reply budget, BUSY/re-read semantics that make retransmission
  safe (a command never runs twice).
- **Sensor bus:** INA226 0x40, TSL2591 0x29 on `/dev/i2c-3`; link bus on `/dev/i2c-1`.
  (Clock-stretching caveat documented with a bit-bang fallback overlay.)
- **Ground link:** packet types, HMAC auth, counters, ARQ file transfer, ECMD set,
  beacon formats, mode/state definitions — all in `ICD.md` + headers.

## 9.5 Ground Segment

- **Prototype station:** LilyGO TTGO LoRa32 (SX1278, whip antenna) as a USB-serial bridge
  (`TX <hex>` / `CFG <freq> <sf> <bw> <cr> <power> <sync>` / `RX ...`), driven by
  `gs_tool.py` on a laptop.
- **Simulation mode:** `gs_tool.py --sim` runs the entire satellite (both STM32 firmwares
  + OBC logic) on the PC — used for the 15/15 link tests and protocol development.
- **Pending:** update bridge defaults to 433.3/433.8 MHz CR 4/8; pass prediction; RF
  contact test; visualization tooling.

## 9.6 Verification Summary (software)

| Test layer | Coverage | Status |
|---|---|---|
| Firmware unit tests | 1,616 checks: B-dot, sun grid, recovery, ECMD, flash, HMAC vectors, airtime | Passing (PC) |
| Compile check | 47 STM32 files | Passing |
| OBC tests | 114 tests incl. EPS state machine, links, ARQ | Passing (PC) |
| ICD tests | 52 tests + header↔Python consistency | Passing |
| Whole-satellite sim | `OBC --sim`, link tests 15/15 (10,000 PINGs, bad frames, unplug) | Passing |
| ARM build | `build.py arm` | **Not run** — no ARM toolchain on dev PC at last record |
| Hardware bring-up | Flash, sensors, radio, Pi link | **Pending** — boards received, assembly in progress |

## 9.7 Known Software Limitations

- No ARM-compiled binary verified yet (compile-checked only).
- Watchdog and I2C slave drivers compile-checked but not exercised on hardware.
- No store-and-forward on TT&C; no Doppler compensation; uptime wraps at 49.7 days.
- STM32→OBC emergency signalling limited to I2C (slaves cannot initiate) — needs a
  hardware interrupt line on the next board revision.
