# CubeSat flight software

**Scenario: the satellite in orbit.** It runs for months with no one watching. The ground is reachable only for a few minutes per pass, and every subsystem must keep itself and the satellite safe on its own. That includes when another board has crashed, the battery is low, or a sensor has failed.

**This folder is the reference version and isn't being worked on now.** Day-to-day work happens in `../Bench Software/`. Changes made there aren't copied here automatically.

## What "flight" means for the code

- **Autonomy:**
  - ADCS runs the whole detumble cycle by itself.
  - TT&C deploys the antenna and executes emergency commands without the OBC.
  - Every hold the OBC commands lapses after 10 min of OBC silence, so a dead OBC can't leave a board stuck.
- **Power safety:**
  - Coils stay off after a boot until the OBC's power decision (or 90 s).
  - The OBC re-sends SAFE every poll while the battery is low.
  - Battery thresholds sit above the BMS cut-off.
- **Fault detection:**
  - B-dot divergence (a sign error), driver faults, and sensor loss with retries.
  - Sun-sensor self-checks: ADC reference, too-long darkness, and an eclipse cross-check against the battery.
  - A window on the gyro-offset calibration.
- **Security:**
  - HMAC-signed ground commands with replay counters.
  - Separate keys for OBC commands and TT&C emergency commands, kept outside the repo.
- **Radio rules:** licence-free 433 MHz band, 10 dBm, with a duty-cycle limit.

The full rules are in `ICD/ICD.md`, the history in `CHANGELOG.md`, and the per-board details in each folder's README.

## State

ICD v0.9 / ground link v4, ADCS fw 0.5.1, TT&C fw 0.4.3, ground station `ground/gs.py`, all uncommitted at the time of the split. It passes on a PC: firmware host tests (six- and five-face sun builds), OBC tests, and ARM builds. It has **not** run on the real boards yet.

**Still open for a real flight:**
- the bench measurements (sensor axes and signs, sun sensor scale, BMS trip/release voltages, gyro offset over temperature);
- the two-level SAFE (investigated, not built);
- the radio licence.

## Folders

```
Flight Software/
├── ICD/        interface control document v0.9: headers (source of truth), Python master, slave link layer
├── OBC/        OBC flight software (Python, Raspberry Pi 4B): main loop, EPS, payload, links to ADCS / TT&C / ground
├── ADCS/       ADCS firmware (STM32F446): detumbling, sun direction / eclipse, sensors, coils, gyro offset
├── TTC/        TT&C firmware (STM32F446): LoRa radio, beacons, antenna deployment, emergency commands
├── ground/     ground station: laptop tool (gs.py) and LilyGO LoRa bridge
├── firmware/   build system, shared STM32 code, Nucleo dummy slave, PC simulation and firmware tests
├── docs/       Pi setup, wiring, bring-up checklists
└── build/      firmware build output (created by firmware/build.py)
```

| Folder | Read first |
|---|---|
| `ICD/` | [ICD/ICD.md](ICD/ICD.md) (the interface), [ICD/README.md](ICD/README.md) |
| `OBC/` | [OBC/README.md](OBC/README.md) |
| `ADCS/` | [ADCS/README.md](ADCS/README.md) |
| `TTC/` | [TTC/README.md](TTC/README.md) |
| `ground/` | [ground/README.md](ground/README.md) |
| `firmware/` | [firmware/README.md](firmware/README.md) |
| `docs/` | [RPI_SETUP.md](docs/RPI_SETUP.md), [WIRING.md](docs/WIRING.md), [BRINGUP.md](docs/BRINGUP.md), [NO_PROGRAMMER.md](docs/NO_PROGRAMMER.md) |
| Changes | [CHANGELOG.md](CHANGELOG.md) |

## Build and test on a PC

Run from this folder (quote the name: `cd "Software/Flight Software"`). It needs `gcc` and Python 3.11+ with `pytest`.

```
python3 firmware/build.py test                      # firmware unit tests
FW_DEFS="-DSUN_NO_MZ" python3 firmware/build.py test  # the 5-face sun build
python3 firmware/build.py check                     # compile-check all STM32 files
python3 firmware/build.py sim                       # PC simulation library
python3 -B -m pytest -q OBC/tests                   # OBC tests (some need the sim library)
python3 ICD/tools/gen_icd_py.py --check             # icd_defs.py matches the headers
python3 -m OBC --sim run --ticks 30                 # the whole OBC against the simulated boards
python3 firmware/build.py arm all                   # real firmware (needs arm-none-eabi-gcc)
```

When updating this folder, update this README too: what the code is about, and how it basically works.
