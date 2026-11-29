# Chapter 11 — Fabrication, Integration and Verification

## 11.1 PCB Fabrication

Three boards were designed in KiCad 10 and panelized for fabrication:

| Board | Designer(s) | Outline | Layers |
|---|---|---|---|
| ADCS | Parth Kakirde, Pushkar Dube, Arpit Rajput | 85 × 84 mm | 2 × 1.6 mm FR-4 |
| EPS Rev 1.1 | Abhijit Dalal, Krish Sitafale | 85 × 84 mm | 2 × 1.6 mm FR-4 |
| TT&C Rev A | Parth Kakirde, Pushkar Dube, Rayon Biswas | 85 × 84 mm | 2 × 1.6 mm FR-4 |

Two fab-house variants of the panel exist (`PANEL_jlc/` for JLCPCB 173.3 × 187.3 mm,
`PANEL_pcbpower/` for PCB Power 189.3 × 187.3 mm), generated with KiKit
(`make_panel.py` → `kikit fab`). Boards are 3 mm apart on 5 mm mouse-bite tabs, with
tooling holes and fiducials. Design-rule compliance was checked against both houses'
limits (min track/clearance 0.15 mm, via 0.3/0.6 mm, silkscreen ≥1.0 mm in panels).
Remaining DRC items are cosmetic (8 silkscreen overlaps, 4 TMP102 pad flags).

![Fabrication panel — all three boards](../images/panel_pcb_top.png)

**Order status:** the fabricated boards have **arrived** and component soldering is in
progress; the mechanical casing has also arrived. Functional test results are not yet
available — bring-up is the immediate next phase.

## 11.2 Design Verification Performed

| Check | Result |
|---|---|
| KiCad ERC (all boards) | 0 errors (Rev 1.1 EPS; ADCS/TT&C per design records) |
| KiCad DRC | 0 violations on board files; only cosmetic panel-level items |
| Schematic ↔ PCB parity | Verified programmatically — all references and values match (ADCS 103 parts, EPS 47, TT&C per record) |
| Track width vs current | EPS power nets 1.0–2.5 mm sized per IPC-2221 estimate; +5V 1.5 mm flagged marginal at 5 A |
| Firmware unit tests | 1,616 checks passing (B-dot, sun algorithm, ECMD, flash, HMAC, airtime) |
| OBC tests | 114 passing |
| ICD tests | 52 + header consistency check passing |
| Whole-satellite link sim | 15/15 (incl. 10,000 PINGs, bad frames, mid-link unplug) |
| ARM cross-compile | Not yet run (no ARM toolchain on dev machine at last record) |

## 11.3 Assembly and Bring-Up Plan

Documented procedures exist (`Software/docs/BRINGUP.md`, `WIRING.md`,
`NO_PROGRAMMER.md`):

1. **Bench power:** set U1 = 5.0 V and U2 = 3.3 V with no load; verify rails at TP1–TP4.
2. **EPS checks:** INA226 reading (after shunt/pin-order verification), MPPT float at
   8.4 V, reverse-polarity FET, fuse ratings.
3. **STM32 programming:** SWD via Tag-Connect (ADCS, TT&C) — Pi can bit-bang flash
   (`swd_flash.py`); TT&C also has USART log.
4. **Sensor checks:** magnetometer/gyro who-am I, sun-channel torch test (photodiode
   polarity), coil polarity via compass check.
5. **Link test:** Pi ↔ slaves on both I2C buses (link test script, 20 ms budget), then
   end-to-end `OBC --sim` → real hardware migration.
6. **RF test:** LilyGO bridge ↔ TT&C on the bench, then range tests; update bridge
   defaults first.

## 11.4 Known Hardware Risks Carried into Bring-Up

- **TT&C final PCB out of parity** — J8, R20, R21, D9, D10 missing; BURN_EN floats;
  crystal caps "CL TBD". Wire patches only (boards already fabricated).
- **EPS mounting holes Ø4.3 mm vs ADCS/TT&C Ø4.0 mm** — standoff hardware must match.
- **INA226 module** — pin order (possible SDA/SCL swap), VBUS pin jumper, shunt value.
- **CN3722** — verify 8.4 V float and input rating vs panel Voc.
- **Q3 pyro MOSFET** — 3.3 V gate drive margin at burn current.
- **AGND/GND** — joined by R15 0 Ω on ADCS (confirmed fitted); EPS/TT&C follow their
  own ground schemes.
- **Sun photodiode orientation** — verify before wiring all six.
- **Deploy/RBF polarity** — wrong setting either false-flags deployment or wastes all
  three burn attempts.

## 11.5 Test Hardware Status

- PC-based simulation: complete and passing (this is the bulk of verification evidence).
- Physical boards: **received; soldering in progress**; mechanical casing received.
- Once assembled, the team will have a working ground-test CubeSat — hardware
  validation (bring-up, sensor checks, link tests, RF contact) is the immediate next
  phase.
