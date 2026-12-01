# CubeSat bench software

**Scenario: a bench test and demonstration, not a flight.** The boards sit on a table, powered from a bench supply or the EPS, and are watched and commanded from a laptop. The point is to show how each subsystem works and that the boards talk to each other. Surviving months in orbit with nobody watching is not the goal.

**This is the folder we're working on.** `../Flight Software/` keeps the full flight version as a reference and isn't being changed.

## What "bench" means for the code

- **Only code that matters on the bench.** A feature that exists only to survive orbit, with no operator present, is left out or kept simple. Examples:
  - holds that lapse after the OBC goes silent,
  - boot coil holds and staged power-saving levels,
  - calibration cross-checks,
  - long-eclipse and sensor self-checks.
- **The magnetorquers are a demonstration model.** They aren't driven to turn the satellite. The ADCS software shows how detumbling works: it reads the sensors, computes B-dot, and reports the coil commands it *would* apply. Nothing depends on the coils really moving anything.
- **An operator is always there.** Recovery from faults can be manual (a command, a reset, a power cycle), not autonomous.
- **Clear, explainable behaviour wins over robustness.** The code should be easy to walk through in a demo.

## Status

Trimmed for the bench (ICD v0.9 wire format):
- **ADCS** (fw 0.5.1 bench): five sun sensors, the magnetorquer a model; no orbit-only holds, watches or self-checks. See `ADCS/README.md`.
- **TT&C** (fw 0.4.3 bench): radio, beacons, a small set of emergency commands; no antenna deployment, emergency lines or duty-cycle budget. See `TTC/README.md`.
- **EPS** (Pi side, `OBC/EPS/EPS.py`): solar panel and battery; packs are charged off the board. Power state from the battery only; the pyro fires the solar-panel nichrome wire.
- **ICD, OBC, ground station:** follow the three above.

Still to do: the bring-up on the real boards (`../Things to Do.txt`, `docs/BRINGUP.md`).

## Folders

```
Bench Software/
├── ICD/        interface between the boards: C headers (source of truth), Python master, slave link layer
├── OBC/        OBC software (Python, Raspberry Pi 4B): main loop, EPS, payload, links to ADCS / TT&C / ground
├── ADCS/       ADCS firmware (STM32F446): sensors, B-dot detumbling, sun direction
├── TTC/        TT&C firmware (STM32F446): LoRa radio, beacons, emergency commands (no antenna deployment on the bench)
├── ground/     ground station: laptop tool (gs.py) and LilyGO LoRa bridge
├── firmware/   build system, shared STM32 code, PC simulation and firmware tests
├── docs/       Pi setup, wiring, bring-up checklists
└── build/      build output (created by firmware/build.py)
```

## Build and test on a PC

Run from this folder. The folder name has a space, so quote it: `cd "Software/Bench Software"`.

```
python3 firmware/build.py test          # firmware unit tests
python3 firmware/build.py sim           # PC simulation library (real firmware logic, simulated hardware)
python3 -B -m pytest -q OBC/tests       # OBC tests (needs pytest)
python3 -m OBC --sim run --ticks 30     # the whole OBC against the simulated boards
python3 ground/gs.py --sim cmd obc hk   # ground station against the simulated satellite
python3 firmware/build.py arm all       # real firmware (needs arm-none-eabi-gcc)
```

## To be written when the bench software is finished

- What each part does on the bench, and how it works (OBC, ADCS, TT&C, EPS, ground).
- The bench setup: which boards are real, how they're powered and wired, what the laptop does.
- The demo walk-through: what to run, and what to show and explain at each step.
