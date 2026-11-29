# ADCS firmware (STM32F446, fw 0.5.1, ICD v0.7)

Attitude control board: it stops the satellite tumbling after deployment (B-dot detumbling with three magnetorquers), works out where the Sun is from its sun sensors (and so whether the satellite is in eclipse), and serves all of it to the OBC over I2C (address 0x32). Register-level C, no HAL.

Build, test and flash from `Software/` (the build system and the shared STM32 code are in `../firmware`):

```
python3 firmware/build.py arm adcs        # -> build/arm/adcs/adcs.elf (.bin, .hex)
python3 firmware/build.py test            # host unit tests, ADCS logic in the simulator
python3 OBC/scripts/swd_flash.py adcs     # flash from the Pi (docs/NO_PROGRAMMER.md)
python3 -m OBC tlm adcs                   # read all telemetry pages from the Pi
```

## Files

| File | What |
|---|---|
| `adcs_app.c/.h` | The application: modes, control cycle, gyro offset, faults, ICD commands and telemetry. **Portable**: no registers, only `adcs_hw.h`. |
| `bdot.c/.h` | The B-dot law (pure maths, unit-tested). |
| `adcs_hw.h` | The hardware interface the app uses. Two implementations: `hw_stm32.c` (the board) and `../firmware/host/adcs_hw_sim.c` (a rigid-body simulation for PC tests). |
| `hw_stm32.c` | The board: MPU-6050 gyro and MMC5983MA magnetometer on I2C1, three DRV8833 coil drivers on TIM8/TIM3/TIM1 PWM, six sun-sensor channels (BPW34 photodiodes via MCP6001 transimpedance amplifiers) on ADC1. Pin map checked against `ADCS.kicad_pcb`. |
| `board_config.h` | Bench-check settings: sensor axis map and signs, coil polarity, which sun-sensor channel is on which face, sensor addresses, PWM frequency. |
| `main.c` | Boot and the main loop. |

Shared code used from elsewhere: `../ICD/slave/` (I2C framing, common commands, modes, status flags) and `../firmware/stm32/` (startup, clock, watchdog, I2C slave/master drivers, log).

## How it works

**Main loop** (`main.c`): one pass is `adcs_step()` (poll the ICD link, gyro task, control task, health task), the I2C stuck-bus check, the log drain and a watchdog kick (2 s). Nothing in a pass may block for more than about 10 ms, because the OBC expects an answer within 20 ms. The I2C slave interrupt only copies bytes, and commands are executed in the loop.

**Boot:** self-test of the gyro and magnetometer. With a magnetometer it enters **DETUMBLE by itself** (it never waits for the OBC); without one it goes to SAFE. The 5 s gyro offset measurement starts.

**Control cycle** (every `period_ms`, default 1000 ms), a small state machine in `control_task()`:

```
ACTUATE ──period over──> coils OFF ──settle_ms (20)──> SETTLE: start one magnetometer measurement
   ^                                                         |
   |                                       MEASURE: poll every 2 ms (from 9 ms, give up at 50 ms)
   └── coils ON with the new duty <── B-dot <── read sun sensors <── sample ready
```

The magnetometer is **only ever sampled with the coils off**, so it reads the Earth's field and not the coils' own field. The simulator checks this on every sample (`sim_adcs_dirty_mag_samples() == 0`).

**B-dot** (`bdot.c`): `dB/dt = (B_now − B_prev) / dt` from two clean samples taken with the same offset, then `duty = −(gain/1000) · dB/dt` per axis (‰ of full drive). If any axis would exceed ±1000 ‰, all three are scaled down together so the dipole keeps its direction. A tumbling satellite sees the field rotate in its own frame. Opposing that change makes the coils' torque act against the spin.
- A cycle whose magnetometer read failed drives no coil. It does not re-apply the last duty.
- After SET_MAG_OFFSET, a mode change or new timing, the next sample starts a new pair, so an offset jump is never taken for a rotation.

**Sun sensors** (ICD v0.6, v0.7): BPW34 photodiodes on all **six** faces. They are the ADCS's attitude sensor and have nothing to do with the payload's TSL2591 solar-flux sensor on the Pi. With no pointing control any face can face the Sun, and an earlier 5-face design read as eclipse whenever its bare face did. Once per cycle, coils off, `sun_update()` works out:
- **Sun direction:** each face reads ≈ full × cos(angle to the Sun). Of each opposite pair only the brighter face is used, because the Sun lights only one; the other reading is albedo or noise. Component = ±brighter / full.
  - Albedo on a face *at right angles* to the Sun is not removed. It tilts the vector by about atan(glow / sun), roughly 9° for a glow of 0.15 × full beside a full Sun.
  - It can't be removed without knowing where the Earth is. Dropping faces below `lit` would be worse, because it also throws away real sunlight arriving at a shallow angle.
- **Sunlit / eclipse:** a face counts as sunlit only at or above `lit`, the **albedo threshold**, so the Earth's glow cannot fake daylight. This is the only place the threshold rejects albedo. The OBC's EPS uses it for its eclipse decision.
- **Self-checks (fw 0.5.1).** Before this, `sun_ok` was false only when an ADC conversion timed out. The dead-diode logic only catches **one** dark face in daylight, against the gyro-tracked Sun. A common-mode fault (TIA supply, GNDA, VDDA) that reads every channel dark looked like a permanent eclipse. Now:
  - **ADC reference:** VREFINT (ADC1_IN17) is converted in the same pass as the sun channels, 4 samples at 480 cycles.
    - It is checked against the factory VREFINT_CAL at 0x1FFF7A2A, or against the datasheet 1.18–1.24 V if CAL looks wrong.
    - The implied VDDA must stay within 3.0–3.6 V. Out of range for 3 cycles → fault SUN_ADC and sun data HIDDEN (unknown, never eclipse).
  - **Dark too long:** no face lit for `ADCS_SUN_MAX_DARK_S` = 45 min → fault SUN_DARK, sun data HIDDEN until a face reads lit.
    - LEO eclipses last at most about 36 min, and with a diode on every face some face sees the Sun all through daylight.
    - The **5-face build has it off**: the Sun can sit behind the bare face for hours (high β angle with a slow spin about the Sun line), so any limit would trip falsely. There, HIDDEN from the gyro tracker is the only protection.
  - **OBC cross-check:** a dark ADCS vote is dropped from the eclipse decision while the battery clearly charges (`OBC/EPS/EPS.py`, `_sun_crosscheck`).
  - **Spare pins for a later GNDA check:** PB0, PB1 and PC0–PC5 are ADC-capable and **unconnected** on the ADCS PCB (`ADCS.kicad_pcb`: `unconnected-(U1-PB0-Pad26)` etc.).
    - A divider from 3.3 V to GNDA on one of them would catch a lifted GNDA/GND tie (the 0 Ω single-point link).
    - It needs a bodge wire to a 0.5 mm-pitch LQFP pin, so it's an option only; nothing in the firmware uses it.
  - **Not done yet:** a stuck-at-zero / zero-variance check. First measure the dark readings and noise per channel (bench list).
- **Gyro tracking:** between measurements the last Sun direction is turned with the gyro. That covers a diode failing in orbit:
  - In daylight the six readings must add up to a unit vector. If light is missing, the dark face on the side the tracked Sun favours is suspected. Still dark after 5 cycles while the Sun should light it, it is marked **dead** (fault SUN_DIODE) and its axis is filled in from |s| = 1.
  - With the Sun behind a dead face everything reads dark: ADCS reports **HIDDEN**, meaning unknown, not eclipse, together with the tracked direction.
  - A dead face that lights up again is trusted again. The ground can also switch faces off (`SET_SUN_DISABLED`).
- Page 4 carries all of it. `SET_SUN_CONFIG` sets `full` (measure it within ~10 %) and `lit`.

With no pointing law, ADCS reports the Sun direction in the satellite's own frame. The full orientation (Sun plus magnetic field, compared with where they should be for the time and orbit position) is for the OBC or ground to compute later.

A 5-face build (no −Z diode) still exists: `-DSUN_NO_MZ`, build target `adcs_5face`, and `FW_DEFS="-DSUN_NO_MZ" python3 firmware/build.py test`.

**Rate and DETUMBLED:** the gyro is read every 100 ms, with the zero-rate offset removed. When the rate stays below `exit_rate` (2.00 °/s) for `dwell_s` (60 s), ADCS reports DETUMBLED and moves itself to NOMINAL. Above `enter_rate` (5.00 °/s) the flag clears again. The 3 °/s gap between the limits is 60 times the gyro noise (about 0.05 °/s), so the modes can't bounce.

**Gyro offset** (ICD v0.5): an MPU-6050 reads a few °/s even at rest, which alone could keep the rate above 2 °/s forever. For the first 5 s after boot ADCS averages the gyro. It keeps the mean only if the board was still: the gyro moved < 0.5 °/s and the raw magnetometer < 0.5 µT on every axis, which also catches a slow steady spin. Telemetry page 3 shows the result (AUTO or REJECTED). In orbit ADCS boots tumbling, so the OBC re-sends the value it saved on the bench (`SET_GYRO_OFFSET`).
- **Blind spot:** a steady spin about an axis close to the magnetic field barely changes the magnetometer, so it can pass as "still". The spin is then taken for offset; the simulator shows 1 °/s about an axis with 8 µT across it accepted.
- A spin exactly about the field direction is invisible to the magnetometer, and B-dot can't damp it either.

**Who owns what** (fw 0.5.1, rules in `../ICD/ICD.md` section 8):
- **ADCS owns the detumble cycle**, using its own sensors: when to start, when it's done, when to start again, and its own detumble faults (divergence, nFAULT, lost sensors).
- **The OBC only steps in for what ADCS can't see:** battery and EPS power limits, thermal limits, mission-phase rules, and ground commands. It doesn't judge detumble progress.
- **With the OBC dead, nothing stays stuck in a state the OBC commanded.** Every commanded hold lapses after `ADCS_SAFE_HOLD_MAX_SILENT_S` (600 s) without a valid OBC frame. Any OBC contact keeps it.

**Modes** (`mode_task()` in `adcs_app.c`):

| Mode | Coils | How it gets there, and how it leaves |
|---|---|---|
| SAFE | drivers asleep | Sensing, the rate and DETUMBLED estimate, and all telemetry keep running; only the coils stop. That makes SAFE the OBC's power tool (low battery), so there's no separate coil inhibit. **Fault SAFE:** back to DETUMBLE once the faults have been clear for 30 s (doubling on repeats) and the OBC has been silent for 30 s. **Commanded SAFE:** held while the OBC talks; after 600 s of silence it becomes SAFE/AUTO and takes the same recovery path. |
| DETUMBLE | B-dot | **At boot, by itself (AUTO), with no OBC.** Moves to NOMINAL (AUTO) as soon as it is DETUMBLED, whatever put it in DETUMBLE. The OBC's "DETUMBLE when the OBC enters NOMINAL" is only a backup; ADCS doesn't depend on it. |
| NOMINAL | off, drivers asleep | Pointing law TBD. **Automatic NOMINAL:** back to DETUMBLE after the rate has stayed above `enter_rate` for `ADCS_REENTER_DWELL_S` (10 s: 100 gyro reads, so one bad sample can't switch modes; a real spin-up lasts far longer). **Commanded NOMINAL** (bench, ground): held, even while spinning, as long as the OBC talks; after 600 s of silence it becomes automatic. Manual coil pulses (`MTQ_MANUAL`, ≤ 10 s) wake the drivers for the pulse only. |

Every automatic change goes through `enter_mode()`, which restarts the divergence watch and the dB/dt pairing. A commanded mode change switches the coils off at once.

**Boot coil hold (power permission):**
- After every boot, the coils stay at zero and the drivers asleep until the OBC sends its first SET_MODE, or for `ADCS_BOOT_COIL_HOLD_S` (90 s) at most.
- Sensing, the gyro calibration and telemetry start at once. Page 2 shows the flag `BOOT_HOLD`.
- **Why:** ADCS boots within milliseconds, the Pi in 20–40 s. After an ADCS watchdog reset during a low-battery SAFE, or the BMS releasing a flat pack, the coil load would otherwise come before anyone can say no.
- **On the OBC side:** it sends that SET_MODE only after it has judged the battery (3 EPS polls). That's SAFE (re-sent every poll while the OBC is in SAFE) or, when the battery is fine, DETUMBLE as the permission.
- The divergence watch starts fresh when the hold ends, so a rate drifting up with no torque during the hold can't count as divergence.

**Known limitations:**
- **With a dead gyro, ADCS never re-enters DETUMBLE after a re-tumble in NOMINAL**, because the rate is unknown. (A gyro that dies in DETUMBLE just keeps B-dot running, since B-dot doesn't need it.)
- **A bench script that commands NOMINAL or SAFE and then goes quiet loses the hold after 10 minutes.**
  - NOMINAL becomes automatic, so moving the board above 5 °/s for 10 s starts the coils.
  - SAFE recovers to DETUMBLE about 30 s after that.
  - Keep pinging ADCS during long bench tests.
- **A boot while spinning about the magnetic field direction can fool the gyro calibration** (see Gyro offset). The OBC catches it when it has a reference.
  - Once an offset is stored, or with `gyro_offset_baseline` set, an automatic result further than `gyro_offset_max_jump_dps` from it is rejected and the reference sent.
  - The rejection is logged and counted in telemetry (`adcs.gyro_offset_check`).
  - With no reference the first result is stored but marked **unverified**.

**Battery:** with its own detumble cycle and the hold lapses, ADCS can spend power without the OBC. The only protection that works without the Pi is the BMS module on EPS J3. Its trip voltage, its release voltage, and especially the gap between them must be measured (see the bench list).

**Faults and autonomy** (`health_task()`):
- Three magnetometer failures in a row in DETUMBLE → SAFE. A coil driver nFAULT lasting 3 cycles → SAFE.
- Dead sensors are retried every 5 s.
- If ADCS is in SAFE because of a fault, the magnetometer and drivers are fine for 30 s, and the OBC has been silent for 30 s, it resumes DETUMBLE on its own. A dead gyro or sun ADC does not block this, since B-dot needs neither.
- If the fault comes straight back (a shorted driver), each wait doubles (30 s … 32 min). Ten clean minutes, or any command from the OBC, resets it.
- Fault bits are sticky until the OBC has read them with GET_STATUS.
- **BDOT_DIVERGING** (fw 0.5.1) catches a coil or magnetometer **sign error**, which turns B-dot into a spin-up law. The simulator can't catch that, so the BRINGUP compass check is the real protection; this is the in-flight backstop.
  - The mean `rate_norm` over each 10 min of coil activity in DETUMBLE is compared with the lowest window mean since the watch started.
  - The fault is raised if two windows in a row are above it by ×1.25 **and** +1 °/s.
  - It is **report only**: ADCS keeps detumbling. The flag stays until the OBC commands a mode.
  - The watch restarts on any mode change, gain change or loss of the gyro.
  - In the simulator a reversed sign is flagged after about 30 min, and a normal 2 h detumble is never flagged.
- With the gyro failed, `rate_norm` reads 0xFFFF (unknown).

**ICD interface:**
- **Commands:** set gain, set thresholds, set timing, read config, manual coil pulse, set magnetometer offset, set gyro offset, set sun config, disable sun faces (0x20–0x28). The OBC re-sends all settings after every ADCS reset.
- **Telemetry pages:**
  - Page 0: field, gyro rates, magnetometer sample age.
  - Page 1: raw sun-sensor counts, coil duty.
  - Page 2: dB/dt, rate, temperature, flags, I2C counters.
  - Page 3: gyro offset.
  - Page 4: Sun direction, sunlit / eclipse / hidden, lit and dead faces.

## Bench values still to set (docs/BRINGUP.md section 2)

- Axis map and signs in `board_config.h`, from the rotation and compass check.
- Coil polarity (`MTQ_SIGN`), from the compass check.
- Hard-iron magnetometer offset, in `obc.toml` `[adcs] mag_offset`.
- Gyro offset: power ADCS up once untouched and check `tlm adcs 3` shows AUTO. Write that value into `obc.toml` `[adcs] gyro_offset_baseline` (the OBC's reference before it has stored one).
- Gyro offset **over temperature** (as cold and as hot as practical). The spread sets `gyro_offset_max_jump_dps` (now 0.5 °/s, provisional).
- Sun sensors: the **dark reading and noise per channel** (value and spread with the board covered). That decides whether a stuck-at-zero check is safe.
- IMU chip: the boot log prints `imu_id`.
  - 0x68 is an MPU-6050; 0x70 an MPU-6500; 0x72 and 0x98 are clones, accepted but **unverified**. Check gyro scale and sign on the bench.
  - `imu_temp` uses the MPU-6050 formula, so an MPU-6500 die reads about **15 °C high** (25 °C shows as about 40 °C). It is telemetry only.
- BMS on EPS J3: identify the module and measure its over-discharge **trip voltage, release voltage, and the gap between them**. If release is close to trip, the satellite can cycle: cut, release, load, cut.
- Sun sensors: which channel (J4–J9) is on which face, in `board_config.h` (placeholder: SS1..SS6 = +X, −X, +Y, −Y, +Z, −Z). Then `full` (one diode facing the Sun, within ~10 %) and `lit` (above the Earth-albedo glow), in `obc.toml` `[adcs]`.
