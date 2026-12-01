# ADCS firmware: bench build (STM32F446, fw 0.5.1 bench, ICD v0.9)

The attitude board for the **bench demo**. It reads its sensors (gyro, magnetometer, five sun sensors), runs the B-dot detumbling law, works out where the Sun is, and serves it all to the OBC over I2C (address 0x32).

The magnetorquers are a **non-operating model**. ADCS computes and reports the coil duty it would apply (telemetry page 1). The PWM outputs and driver enables still work, so a scope or an LED on a coil output shows the commands.

This is a trimmed copy of the flight firmware. The full version, with every orbit-only feature, is in `../../Flight Software/ADCS/`. The control cycle and the B-dot output are unchanged. The same simulator inputs give the same duty and mode sequence in both builds, except where a removed feature acts.

Build, test and flash from `Software/Bench Software/`:

```
python3 firmware/build.py arm adcs        # -> build/arm/adcs/adcs.elf (.bin, .hex)
python3 firmware/build.py test            # host unit tests, ADCS logic in the simulator
python3 OBC/scripts/swd_flash.py adcs     # flash from the Pi (docs/NO_PROGRAMMER.md)
python3 -m OBC tlm adcs                   # read the telemetry pages from the Pi
```

## Files

| File | What |
|---|---|
| `adcs_app.c/.h` | The application: modes, control cycle, gyro offset, sun sensors, faults, ICD commands and telemetry. Portable: it touches hardware only through `adcs_hw.h`. |
| `bdot.c/.h` | The B-dot law (pure maths, unit-tested). |
| `adcs_hw.h` | The hardware interface. `hw_stm32.c` is the board; `../firmware/host/adcs_hw_sim.c` is a rigid-body simulation for PC tests. |
| `hw_stm32.c` | The board: MPU-6050 gyro and MMC5983MA magnetometer on I2C1, three DRV8833 coil drivers on TIM8/TIM3/TIM1 PWM, sun-sensor channels (BPW34 + MCP6001 transimpedance amplifiers) on ADC1. |
| `board_config.h` | Bench-check settings: sensor axis maps and signs, coil polarity, sun channel per face (five faces, none on −Z), addresses, PWM. |
| `main.c` | Boot and the main loop. |

Shared code from elsewhere: `../ICD/slave/` (I2C framing, common commands, modes, status flags) and `../firmware/stm32/` (startup, clock, watchdog, I2C drivers, log).

## How it works

**Main loop:** `adcs_step()` polls the OBC link and runs the gyro, mode, control and health tasks. The watchdog (2 s) is kicked every pass, and nothing in a pass blocks for long, so the OBC always gets an answer.

**Control cycle** (every `period_ms`, default 1000 ms):

```
ACTUATE ──period over──> coils OFF ──settle_ms (20)──> SETTLE: start one magnetometer measurement
   ^                                                         |
   |                                       MEASURE: poll every 2 ms (from 9 ms, give up at 50 ms)
   └── coils ON with the new duty <── B-dot <── read sun sensors <── sample ready
```

The magnetometer is **only sampled with the coils off**, so it reads the Earth's field and not the coils' own.

**B-dot** (`bdot.c`): `dB/dt = (B_now − B_prev) / dt` from two clean samples, then `duty = −(gain/1000) · dB/dt` per axis (‰ of full drive). If an axis would exceed ±1000 ‰, all three are scaled down together, so the dipole keeps its direction. The coils' torque then opposes the rotation.
- A cycle whose magnetometer read failed drives no coil.
- After SET_MAG_OFFSET, a mode change or new timing, the next sample starts a new pair, so an offset jump is never taken for a rotation.

**Gyro offset:** for the first 5 s after power-up ADCS averages the gyro. It keeps the mean as the offset only if the board was still: the gyro moved < 0.5 °/s and the magnetometer < 0.5 µT. **Power the board up and leave it untouched for 5 s.** SET_GYRO_OFFSET sets the offset by hand. Page 0 reports the gyro with the offset removed.

**Sun sensors:** five BPW34 diodes, on +X, −X, +Y, −Y and +Z. There is none on −Z.
- **Direction:** each face reads ≈ `full` × cos(angle to the Sun). Of each opposite pair the brighter face is used, giving the component ±brighter / `full`. Along Z only +Z has a diode. When +Z is dark but other faces are lit, the −Z component comes from |s| = 1 (flag BLIND_SIDE).
- **Sunlit:** a face at or above `lit` counts as lit. No lit face = eclipse (or covered).
- **Tracker:** between measurements the last Sun direction is turned with the gyro. If every face goes dark but the tracked Sun is where no diode is (the bare −Z face, or a face switched off), the flags are **HIDDEN + PREDICTED**: "unknown, here is where it should be", not eclipse.
- **Dead diodes, report only:** if light is missing in daylight, the dark face the tracked Sun says should be lit is suspected. After 5 cycles it is flagged dead (page 4 `dead_faces`, fault SUN_DIODE). **A flagged face still counts** for the vector and the lit count. Take it out by hand with SET_SUN_DISABLED. A face that reads lit again loses the flag.
- **Face disable:** SET_SUN_DISABLED takes faces out of the vector and the lit count; 0 puts them all back.
- **Sun ADC fault** (a conversion timeout): the flags read HIDDEN, the lit faces 0, and the fault is SUN_ADC. That's "unknown", so the OBC doesn't take it for an eclipse.

## Modes

| Mode | Coils | Enters | Leaves |
|---|---|---|---|
| BOOT | off | power-up | DETUMBLE at once (SAFE if there's no magnetometer) |
| DETUMBLE | B-dot | boot, a command, recovery, or a re-tumble | **NOMINAL by itself** once DETUMBLED: rate < `exit_rate` (2 °/s) for `dwell_s` (60 s) |
| NOMINAL | off, drivers asleep | by itself (DETUMBLED), or a command | **automatic NOMINAL:** back to DETUMBLE as soon as the rate is > `enter_rate` (5 °/s). **Commanded NOMINAL:** stays until the next command. |
| SAFE | off, drivers asleep | magnetometer failure in DETUMBLE, or a command | **after a fault:** DETUMBLE once the magnetometer has worked again for `ADCS_RECOVER_WAIT_MS` (10 s, set in `adcs_app.h`). **Commanded SAFE:** stays until the next command. |

- There is no bouncing between the modes: going back to NOMINAL needs 60 s below 2 °/s again.
- Sensors and telemetry run in every mode.
- MTQ_MANUAL (a coil pulse ≤ 10 s) works in NOMINAL and wakes the drivers for the pulse only.
- A coil-driver nFAULT is only reported (fault bits DRVX/Y/Z).

## Removed from the flight version (and why)

All of these exist to survive months in orbit with no one watching. On the bench an operator is there, and the coils are a model.

| Removed | Flight purpose |
|---|---|
| B-dot divergence watch (BDOT_DIVERGING) | spots a coil sign error over hours in orbit |
| Boot coil hold (CF_BOOT_HOLD) | no coil load on a weak battery before the Pi boots |
| Commanded holds lapsing after 10 min of OBC silence; the 10 s re-tumble dwell | a dead OBC must not leave ADCS stuck |
| Growing waits before automatic recovery | a shorted driver must not be restarted again and again |
| Coil-driver nFAULT → SAFE | protect real coils and drivers |
| Sun self-checks (VREFINT reference, dark > 45 min) | long-term sensor health in orbit |
| Dead diodes taken out of the vector | a broken diode in orbit can't be fixed by hand |
| Telemetry page 3 (gyro calibration details) | ground diagnosis of the boot calibration |
| MPU-6050 sleep check | an IMU reset by radiation or brownout |
| Six-face build | the bench hardware has five sun sensors |

The ICD is unchanged. Telemetry fields for removed features read 0, page 3 answers BAD_PARAM, and the unchanged OBC handles both.

## Demo guide

1. **Boot:** power up and leave the board still for 5 s (gyro calibration). `python3 -m OBC status adcs` shows DETUMBLE.
2. **Hold still → NOMINAL:** after 60 s below 2 °/s, ADCS reports DETUMBLED and moves to NOMINAL by itself. Page 1 shows the duty at 0.
3. **Spin it → DETUMBLE:** turn the board faster than 5 °/s. It goes straight back to DETUMBLE.
   - Page 1 shows the B-dot duty it would drive.
   - Page 2 shows dB/dt and the rate.
4. **Unplug the magnetometer → SAFE → recovers:**
   - In DETUMBLE, pull the MMC5983MA cable. After 3 failed cycles ADCS goes to SAFE, with fault MAG.
   - Plug it back in. It's found again within 5 s and, 10 s later, ADCS is back in DETUMBLE.
5. **Lamp → sun direction:** shine a lamp on the board. Page 4 shows the direction and the lit faces.
   - **Covering every lit face by hand** reads as eclipse (flags 0), because the tracked Sun is still where a diode is.
   - **Turning the board so the lamp shines on the bare −Z face** (keep it moving smoothly, so the gyro follows) gives HIDDEN + PREDICTED, with the tracked direction.
6. **Bad channel:** `SET_SUN_DISABLED` with that face's bit takes it out by hand. Page 4 `dead_faces` shows it.

## Bench values still to set (docs/BRINGUP.md section 2)

- Axis maps and signs in `board_config.h`, from the rotation and compass check.
- Coil polarity (`MTQ_SIGN`), from the compass check.
- Hard-iron magnetometer offset, in `obc.toml` `[adcs] mag_offset`.
- Sun sensors: which channel (J4–J8) is on which face (placeholder: SS1..SS5 = +X, −X, +Y, −Y, +Z), then `full` and `lit` in `obc.toml` `[adcs]`.
- IMU chip: the boot log prints `imu_id`. 0x68 = MPU-6050; 0x70 = MPU-6500; 0x72 and 0x98 are clones, accepted but unverified (an MPU-6500 die reads `imu_temp` about 15 °C high).
