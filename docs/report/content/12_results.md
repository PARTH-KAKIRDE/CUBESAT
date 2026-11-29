# Chapter 12 — Results and Discussion

## 12.1 What Was Achieved

Within a single-semester capstone timeline, the team delivered:

1. **Three fabricated PCBs** — EPS (Rev 1.1), ADCS, TT&C (Rev A) — designed in KiCad,
   panelized for two fab houses, DRC/ERC clean.
2. **A complete flight-software stack** — OBC application (Python), two STM32 firmwares
   (C), ICD v0.9 as a single-source-of-truth interface, and a ground-station tool —
   all implemented and verified in PC simulation.
3. **A documented architecture** — master–slave Pi+STM32 design with independent
   STM32 safety functions, authenticated ground link, and emergency-command path that
   works even with a hung OBC.
4. **An honest engineering record** — every design decision, revision, rejection and
   open item is documented with sources, so the report's claims are traceable.

## 12.2 Verification Results

| Area | Evidence | Status |
|---|---|---|
| PCB design rule checks | ERC 0 / DRC 0 on all boards | Verified (tool) |
| Schematic–layout parity | Programmatic check, all refs match | Verified |
| Firmware logic | 1,616 checks: detumble law, sun algorithm ≤1.2° grid error, fault recovery, ECMD security (replay/forgery rejected), flash journal, HMAC vectors | Sim-verified |
| OBC software | 114 tests: EPS state machine, links, ARQ, commands | Sim-verified |
| End-to-end link | 15/15 link tests incl. 10,000 PINGs and mid-link unplug | Sim-verified |
| Build for target | ARM compile | Not yet run |
| Hardware function | Boards received, soldering in progress | **Pending bring-up** |
| RF link | — | **Not yet tested** |

## 12.3 Key Design Decisions and Trade-offs

| Decision | Driver | Consequence |
|---|---|---|
| 2U instead of 3U | Compressed timeline, mass/volume | Air-core MTQs; tighter budgets |
| Pi CM4 as OBC, always on | Original brief; Linux needed for payload/protocols | ~2–3 W continuous draw dominates budget |
| EPS with no MCU | EM simplicity | Pi does all power management; single point of dependency |
| Payload with no PCB | EM simplicity | Sensors on Pi buses; less isolation |
| Modules (RFM98W, MPU-6050, MMC5983MA) | Risk reduction | Pre-tuned RF, known-good sensors |
| I2C backbone, dual buses on Pi | Pi UART limit; STM32 master/slave constraint | Clean separation of link vs sensor buses |
| No external PA/LNA | Link budget (claimed; numbers lost) | Simpler RF; margin to be re-verified |
| Custom authenticated protocol | Security + replay protection | More software, but ECMD safety path justifies it |
| Six sun sensors fitted | Board/final firmware | Better sun coverage than the "two" in early notes |
| Uniform trace widths | Routing simplicity | Some tracks wider than theoretically needed |

## 12.4 Honest Limitations

This is an **engineering model** — several items are designed but not yet proven:

- **No functional hardware test results yet** — boards have arrived and assembly is in
  progress; all firmware evidence so far is simulation.
- **The link budget is unverified** — the "sufficient margin" claim can't be reproduced;
  a reference calculation suggests SF9/10 dBm is marginal at low elevation.
- **Power budget is preliminary** — blocked on MTQ current, panel Voc/Isc, and CM4 draw.
- **TT&C PCB/schematic mismatch** — missing parts on the fabricated board.
- **Mechanical subsystem undocumented** — structure, mass budget and deployment pending.
- **Regulatory path unresolved** — licence-free vs amateur band; antenna gain vs ERP cap.
- **Known doc contradictions** resolved in favor of the final design: CM4 (not Pi 4B),
  2U (not 3U), 433 MHz (not 437), six sun sensors (board/firmware), INA226 (fitted part).

## 12.5 Lessons and Methodology Value

The project demonstrates a repeatable student-spacecraft workflow: evidence-based design
records → independent verification → simulation-first firmware → honest status tracking.
The ICD-as-code approach (C headers compiled into firmware, Python generated from the
same source) eliminated an entire class of interface bugs before hardware existed.
