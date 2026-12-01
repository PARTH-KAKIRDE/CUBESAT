# TT&C firmware: bench build (STM32F446, fw 0.4.3 bench, ICD v0.9)

The radio board for the **bench demo**. It owns the LoRa link (an RFM98W / SX1278), sends every beacon, passes ground packets to and from the OBC over I2C (address 0x33), and answers a small set of **emergency commands** by itself, even with the OBC (Pi) hung. Register-level C, no HAL.

This is a trimmed copy of the flight firmware. The full version, with antenna deployment, the emergency lines and the duty-cycle limit, is in `../../Flight Software/TTC/`. On the bench:
- the antenna is already open, so nothing is connected to J2 (MISSION). BURN_EN is held low.
- the solar-panel nichrome wire is fired by the **EPS pyro** from the Pi, not by TT&C.
- J8 (the emergency lines to the Pi and ADCS) is not fitted.

Build, test and flash from `Software/Bench Software/` (the build system and the shared STM32 code are in `../firmware`):

```
python3 OBC/scripts/keygen.py             # once: ~/.cubesat/ground_key + ~/.cubesat/ttc_key
python3 firmware/build.py arm ttc         # -> build/arm/ttc/ttc.elf (.bin, .hex), key from ~/.cubesat/ttc_key
python3 firmware/build.py arm ttc_notx    # build that never transmits (no antenna or dummy load)
python3 firmware/build.py test            # host unit tests, TT&C logic in the simulator
python3 OBC/scripts/swd_flash.py ttc      # flash from the Pi (docs/NO_PROGRAMMER.md); keeps flash sector 7
python3 -m OBC tlm ttc                    # read the telemetry pages from the Pi
```

## Files

| File | What |
|---|---|
| `ttc_app.c/.h` | The application: radio scheduling, queues (RX, TX, emergency priority), beacons, emergency commands and EVENT reports, SET_RADIO confirm/revert, ICD commands and telemetry. **Portable**: no registers, only `ttc_hw.h`. |
| `ttc_nv.c/.h` | Flag store: an append-only journal in flash sector 7 (emergency counter, pending reset report). Portable. |
| `hmac_sha256.c/.h` | SHA-256 / HMAC-SHA256 for emergency-command MACs (tested against FIPS 180-4 / RFC 4231 vectors). Portable. |
| `ttc_hw.h` | The hardware interface the app uses. Two implementations: `hw_stm32.c` + `sx1278.c` (the board) and `../firmware/host/ttc_hw_sim.c` (radio as packet queues, simulated flash, optional half-duplex model). |
| `hw_stm32.c` | The board: TMP102, LED, BURN_EN held low, flash sector 7 driver, system reset. Pin map from `TTC_LoRa.kicad_pcb`. |
| `sx1278.c` | LoRa driver over SPI1: split frequency (RX on the uplink, retune to the downlink for each TX), PA_BOOST power, packets up to 255 bytes, "packet coming in" detection. |
| `main.c` | Boot (watchdog first, then `ttc_init`, then the I2C slave) and the main loop. |

Shared code used from elsewhere: `../ICD/slave/` (I2C framing, common commands, modes, status flags) and `../firmware/stm32/` (startup, clock, watchdog, I2C slave/master, SPI1, log). The emergency key is generated into `build/arm/ttc/ttc_key.c` by `build.py` (never in the repo); the host tests use the public test key in `../firmware/host/ttc_key_test.c`.

## How it works

- **Main loop:** `ttc_step()` = ICD link, beacon timer, radio task, housekeeping; then the I2C stuck-bus check, the log and a watchdog kick (4 s). Nothing blocks: the radio is polled, never waited on.
- **Radio:** receives on 433.800 MHz, transmits on 433.300 MHz (10 dBm, SF9, 125 kHz, CR 4/8). Emergency ACKs and EVENTs go first; after every other packet it listens 150 ms so the ground can get a command in. A radio failure at any time puts TT&C in SAFE until the chip answers again.
- **No duty-cycle limit** on the bench build. India's licence-free 433 MHz rules allow 10 %: keep bench sessions and file downloads short.
- **Ground commands:** normal ones are only filtered (satellite ID, length, CRC) and queued for the OBC, which checks the MAC. Emergency ones (`GL_T_ECMD`) are checked here with the TT&C key and a replay counter kept in flash, and executed at once.
- **SET_RADIO revert:** new settings are kept only if a ground packet is heard on them within 10 min; otherwise TT&C goes back to the last good ones.

The full behaviour (commands, modes, packets) is in [`../ICD/ICD.md`](../ICD/ICD.md) sections 6, 8 and 11.

## Modes

| Mode | What TT&C does | Enters | Leaves |
|---|---|---|---|
| BOOT | radio and sensor init | power-up | NOMINAL at once (SAFE if the radio does not answer) |
| NOMINAL (DETUMBLE is the same) | receive, beacon, send OBC packets | boot, a command, the radio recovering | a command, or a radio failure |
| SAFE | receive; beacon at least every 60 s; QUEUE_TX takes only ACK and TLM (no FILE) | radio failure, or a command | **after a radio failure:** NOMINAL once the radio answers again (SET_MODE NOMINAL gets HW_FAULT meanwhile). **Commanded SAFE:** stays until the next command. |

Emergency commands work in every mode.

## Emergency commands (bench set)

| `gs.py ecmd ttc ...` | Command | What |
|---|---|---|
| `ping` | E_PING | uptime, mode, faults, seconds since the OBC last talked |
| `reset` | E_TTC_RESET | reboots TT&C after the ACK; an EVENT after the reboot confirms it |
| `radio_defaults` | E_RADIO_DEFAULTS | back to the default radio settings after the ACK (the way back from a bad SET_RADIO); EVENT on the new settings |
| `events` | E_GET_EVENTS | the last three EVENTs, newest first |

Anything else answers UNKNOWN_CMD. TT&C also sends EVENTs by itself at boot (BOOT, or NV_BLANK when the flag store is empty) and when it reverts unconfirmed radio settings (RADIO_REVERTED).

## Removed from the flight version (and why)

| Removed | Flight purpose |
|---|---|
| Automatic antenna deployment (burn 60 s after the RBF plug comes out, 3 lifetime tries, deployed flag in flash) | release a folded antenna in orbit, even if the Pi never boots |
| OBC burn commands (BURN_ARM, BURN_FIRE) and DEPLOY_RESET | manual antenna burn, and resetting the flag between bench runs |
| Emergency lines: E_OBC_RESET, E_OBC_POWER_CYCLE, E_ADCS_RESET, and the OBC watchdog | reset or power-cycle a hung Pi or ADCS from the ground (needs J8, not fitted) |
| E_BURN, E_TX_SILENCE, E_BEACON_PERIOD | emergency burn, radio silence, beacon change without the OBC |
| Commanded SAFE holding burns until 10 min of OBC silence | a dead OBC must not stop the antenna deploying |
| Downlink duty-cycle budget (75 %) | stay inside the licence over a long mission |

The ICD wire format is unchanged. Telemetry and E_PING bytes for removed features read 0, and their commands answer UNKNOWN_CMD.

## Bench checks before trusting it

- Generate the keys (`keygen.py`) and build `ttc` with them, or every emergency command is ignored.
- SX127x errata settings (fw 0.4.3, `sx1278.c`): compare the receive sensitivity and false-packet rate at 125 kHz with the 0.4.2 build.
- Use `ttc_notx` until an antenna or a dummy load is on the SMA connector.
