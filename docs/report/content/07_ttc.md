# Chapter 7 — Telemetry, Tracking and Command (TT&C)

## 7.1 Role

TT&C owns the radio and the space-to-ground link. It sends every beacon, filters uplink
packets, queues good packets for the OBC, and executes authenticated emergency commands
by itself when the OBC is unresponsive. It also handles antenna deployment logic. Board:
"TTC PCB 10/2026 VJTI — Parth Kakirde, Pushkar Dube, Rayon Biswas"; schematic "TT&C
Board Rev A — LoRa (STM32F446 + RFM98W)".

![TT&C PCB — top layer](../images/ttc_pcb_top.png)

![TT&C schematic](../images/ttc_sch.png)

## 7.2 RF Chain

```
RFM98W module (U2, ANT pad 9)
  → [C6 DNP] → R2 0R → node [C7 DNP] → R18 0R (fitted) → J3 SMA edge connector
                                     → RG-316 cable → antenna
Alternative (DNP): R19 0R → LC lattice balun (L1/C23, C24/L2) → J9 dipole feed pads
```

- **Transceiver:** RFM98W-433S2 module (HopeRF, SX1278-based, 16 castellated pads).
  Module chosen over a discrete RF chain — pre-tuned RF, integrated PA, EM-first scope.
- **Modulation:** LoRa only (FSK/OOK never used).
- **Frequency:** downlink 433.300 MHz / uplink 433.800 MHz (split duplex on one
  half-duplex radio — it retunes between RX and TX). Both inside India's licence-free
  433.05–434.79 MHz segment; 10 dBm output.
- **LoRa settings:** SF9, 125 kHz, CR 4/8, sync word 0x12, explicit header, CRC on,
  preamble 8. Raw rate ≈ 1.1 kbit/s; 24-byte packet airtime ≈ 280 ms.
- **PA/LNA/RF switch:** the external PA, LNA and RF switch were evaluated and **dropped**
  after a link-budget exercise showed adequate margin — the RFM98W's internal PA
  suffices for EM distances and, at the lowest data rate, LEO. (The surviving link-budget
  numbers could not be fully reproduced — see open items.)
- **LC bandpass filter:** planned in early notes but **not fitted** in the schematic —
  open item for the next revision.
- **Balun:** the LC lattice on the alternative path is annotated "50 Ω to 50 Ω BAL @
  436 MHz" — its centre is slightly off the 433 MHz operating frequency; fitted values
  (18 nH / 7.5 pF) are nearest-standard. Which antenna path is populated is set by
  R18 vs R19 (fit one).

## 7.3 MCU and Peripherals

STM32F446RET6 (LQFP-64):

| Function | Pins |
|---|---|
| RFM98W SPI1 | PA4 NSS, PA5 SCK, PA6 MISO, PA7 MOSI; PC4 RESET |
| RFM DIO0–5 | PB0, PB1, PB12–PB15 (wired, polled via SPI instead) |
| OBC link | I2C3: PA8 SCL, PC9 SDA → J5, slave @ 0x33 |
| TMP102 temp sensor | I2C1 PB6/PB7 @ 0x48 |
| Deploy/RBF/burn logic | PC0 DEPLOY_SW, PC1 RBF_IN, PC2 BURN_EN → J2 |
| Status LED | PC11 → D7 via 1 kΩ |
| Planned reset lines | PC6→Pi RUN, PC7→ADCS NRST, PC8→Pi GLOBAL_EN (pin pads only — **hardware missing on final PCB**) |
| Debug | J4 Tag-Connect TC2030 (SWD) + USART1 log @115200 on J6 |
| Crystals | Y1 8 MHz HSE, Y2 32.768 kHz LSE |

**Power:** 3.3 V path (J1 → F1 0.5 A PTC → Q1 AO3401A reverse-polarity P-FET → +3V3) is
the fitted default; an alternative 5 V→LDO path (J7 → TPS7A2033) is DNP. Fit R14 or R15,
not both.

## 7.4 Protocol (Ground Link v4)

Custom packet protocol — not AX.25/CCSDS. All fields little-endian, max 24-byte payloads:

```
SAT_ID 0xC5 | TYPE | SEQ | body | CRC16-CCITT-FALSE (low byte first)
```

Types: CMD 0x01, ACK 0x02, TLM 0x03, FILE 0x04, ECMD 0x05, EVENT 0x06,
BEACON_OBC 0x10, BEACON_TTC 0x11.

- **Commands** carry TARGET (OBC/ADCS/TTC/EPS), CMD, args, a u32 counter and a 4-byte
  HMAC-SHA256 tag. Bad CRC/MAC/counter → silently dropped. Replay protection via
  monotonic counter persisted in flash.
- **ACKs/TLM/FILE** are built by the OBC; TT&C only transports them.
- **ECMD (emergency):** authenticated with a separate key and **executed by TT&C
  itself** — the OBC being hung cannot block it. Includes OBC reset, OBC power-cycle,
  OBC watchdog, ADCS reset, radio defaults, TX silence, beacon period, burn.
- **File downlink:** Selective-Repeat ARQ, window 16, block 200 B default (1–248),
  whole-file CRC-32, up to 65,535 blocks — used for camera image EXIF thumbnails first.
- **Reliability:** same-packet retransmission returns the cached ACK without re-running
  the command; priority queue (4 deep) for ECMD ACKs and EVENTs; TT&C listens ≥150 ms
  between non-priority packets and never transmits over an incoming packet.

**Beaconing:** TT&C beacon every ~30 s (min 10 s, ≥60 s in SAFE) carrying uptime, mode,
faults, counters, temperature, RSSI. If the OBC beacon is stale (>~3 periods), TT&C
sends its own 20-byte beacon so the ground always sees the satellite.

**Modes:** BOOT → SAFE (radio failed) / NOMINAL; DETUMBLE treated as NOMINAL.
SAFE still beacons and answers ACK/TLM but refuses OBC burn commands; a commanded SAFE
(low battery) also holds automatic deployment and burns.

## 7.5 Antenna Deployment (v0.9 feature)

Firmware implements burn-wire deployment: at boot, RBF must be out for 60 s → 5 s burn
pulse → retry after 60 s, **at most 3 burns in the satellite's life**; the deployed flag
sets when the deploy switch reads deployed for 2 s. Deployment is inhibited in commanded
SAFE. **Caveat:** the burn-power stage is off-board (BURN_EN is a logic output to an
external MOSFET), and the final PCB lacks the J8 stage, R20 BURN_EN pull-down, R21 NSS
pull-up and D9/D10 ESD parts fitted in the newer schematic — see open items.

## 7.6 Firmware (fw 0.4.2)

~1,000-line application on the shared STM32 platform: radio task (poll, RX parse, TX,
timeout restart, 1 s RX hold, priority queue, 150 ms listen gap), ECMD handler, queues
(8-deep RX/TX), flash journal (sector 7, append-only, CRC-16 records, watchdog-safe
compaction), confirm/revert for SET_RADIO (reverts after 10 min unconfirmed), beacon
timing, housekeeping (TMP102, fault bits). Same provenance note as ADCS: base code from a
reference repo, team-reviewed and extended (0.2.1→0.4.2).

Host-side tests cover SHA-256/HMAC vectors (FIPS/RFC), flash journal, every ECMD path,
replay/forgery rejection, radio revert, QUEUE_TX_PART, airtime and split-frequency
logic — all passing in simulation. **No RF hardware test has been performed.**

## 7.7 Link Budget (honest status)

- The project's earlier claim "link budget confirmed adequate margin" **cannot be
  reproduced** from surviving records; the original numbers were not saved.
- A reference calculation (600 km, 433.3 MHz, unity-gain antennas, 10 dBm): FSPL
  ~141 dB zenith to ~154 dB horizon; SX1278 sensitivity ≈ −129.5 dBm at SF9. At SF9/10 dBm
  the margin is negative at low elevation; SF11–SF12 or antenna gain restores it.
- Polarization loss, cable loss and antenna pattern are unquantified; the 10 mW ERP cap
  also limits the ground transmitter.
- **Action for flight model:** recompute with real antenna gains; consider SF11/SF12 for
  low-elevation passes.

## 7.8 Ground Segment

- **Hardware:** LilyGO TTGO LoRa32 (433 MHz SX1278, whip antenna) running a USB-serial
  bridge (`lilygo_bridge.ino`, RadioLib). PC tool `gs_tool.py` (listen/cmd/keygen/`--sim`).
- **Status:** code exists and is simulation-tested; **no RF contact has been documented**.
  The bridge header still carries stale defaults (436.5 MHz, CR 4/5) — must be updated to
  433.3/433.8 MHz, CR 4/8. Pass prediction/antenna tracking software: not implemented.

## 7.9 PCB Design and Known Gaps

- 85 × 84 mm, 2-layer, 1.6 mm; 679 routed segments (0.15/0.2/0.5 mm widths), 81 vias,
  4 × M4 holes, 3 fiducials.
- RF path ~28.7 mm of 0.5 mm track — ~109 Ω characteristic impedance on the default
  stackup (not a controlled 50 Ω; short enough that the effect is modest, but unquantified).
- **Final PCB is out of parity with the schematic:** missing J8 (spare header), R20
  (BURN_EN pull-down), R21 (NSS pull-up), D9/D10 (OBC I2C ESD), and crystal-cap values
  read "CL TBD". If the panel was fabricated from this file, those parts are absent on
  the real boards — burn enable floats at reset (risk of unintended burn-MOSFET gate
  state) and there is no OBC-line ESD.
- Crystal caps: schematic 8.2 pF (HSE) / 6.8 pF (LSE) vs "CL TBD" on PCB — verify against
  the crystal load spec at bring-up.

## 7.10 Open Items

1. Link budget recompute with real antenna gains; antenna decision (turnstile COTS /
   fixed dipole / deployable) still open.
2. Regulatory route: licence-free 433 MHz (ICD) vs amateur 435–438 MHz — confirm with
   the team/WPC.
3. Final-PCB missing parts (J8, R20, R21, D9, D10) — wire-patch or next revision.
4. Balun centre frequency (436 MHz) vs operating frequency (433 MHz).
5. Deploy/RBF pin polarity unverified — wrong polarity either flags deployed instantly
   or burns all three attempts.
6. Two burn paths (EPS pyro vs TT&C BURN_EN) — pick one.
7. Ground tool/bridge default updates; gs_tool ECMD support unverified.
8. 49.7-day uptime wrap in firmware counters.
