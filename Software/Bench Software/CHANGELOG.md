# Changelog

## 2026-12-02: Live telemetry on the laptop, over Wi-Fi and over LoRa

The normal system now has a live screen like the Backup Run's, two ways (the choice can wait: both are there):
- **Wi-Fi:**
  - `OBC/comms/wifi.py`: the OBC sends its 1 s telemetry record, unchanged, to every laptop connected on TCP 5006. It is off until `[wifi] enabled = true`.
  - The feed is read-only: nothing a client sends is acted on, and commands still go over the radio.
  - A stalled laptop is dropped after 1 s, so it never holds up the tick.
  - `ground/live_view.py wifi --host cubesat.local` shows it.
- **LoRa:**
  - `gs.py watch` builds the same screen from the beacons plus one telemetry page per `--period` (default 10 s), in turn: EPS state, then ADCS pages 0, 2, 4, then TT&C page 0, then ADCS page 1.
  - That is about 6 % of the satellite's airtime, inside the licence-free 10 %. The period is never below 5 s.
  - The station gained a packet-listener hook (`Station.listeners`) for the beacons.
- **The shared screen** (`ground/live_view.py`) shows OBC, ADCS, TT&C, EPS and payload, with the age of each part. It keeps the newest value of the slow parts (sun, radio, payload samples) and logs to `live_data/`.
- **Fixed along the way:**
  - The watch loop could spin forever when less than 1 ms of a period was left (the radio clock ticks in ms). Found by the new test.
  - The live screens bound `sys.stdout` at import. This also affected the Backup Run laptop program.
  - The `python3 -m OBC` usage text put `--config` / `--sim` after `run` (they go before).
- **Tests:** `OBC/tests/test_live.py` (5): the Wi-Fi feed from the simulated satellite to the screen; a dropped laptop; the viewer against a fake Pi; the LoRa watch fills every part from the simulated satellite and its beacons; the period floor. OBC: 160 passed, ICD: 56 passed, firmware 1742 checks, 0 failed.

## 2026-12-02: Bench Software, UV sensor LTR390 replaces VEML6075; tidy-up

- **Payload UV sensor:** the VEML6075 is discontinued, so its driver is replaced by an **LTR390** (LTR-390UV-01) driver in `OBC/Payload/Payload.py`, in UV mode.
  - It reads the 20-bit UV count in one transaction when the chip reports a new result, and gives the UV index from 2300 counts/UVI at gain 18 and 20 bit, scaled for the gain and resolution set. That datasheet figure must be checked against a reference at bring-up.
  - It also reports saturation, and sets the chip up again after a power loss (its power-on status bit).
  - Settings: `[payload.ltr390]` (`enabled`, `gain`, `resolution_bits`, `counts_per_uvi`, `window_factor`). Off until fitted.
  - ICD: `ICD_ADDR_LTR390` = 0x53, a normal constant (the VEML6075 address was a commented-out line). `obc.toml` is the only switch. `python3 -m OBC scan` lists it when enabled.
- **Removed backward-compatibility code** for firmware older than the bench builds: the simulator-binding guards for ICD < v0.5–v0.7 (`OBC/comms/bus.py`) and the 12-byte TT&C page 1 case (`OBC/comms/slaves.py`).
- **Tidy-up:**
  - Unused code removed: `ground.Ack`, `SimLib.ttc_resets()`, `TtcClient.set_radio()` (the OBC never sends SET_RADIO).
  - The flight-only field names that only filled the layout are now reserved fields that read 0: `TTC_TLM0_OFS_RESERVED` (u8), `TTC_TLM1_OFS_RESERVED` (u32), `GL_EP_OFS_RESERVED` (u8[6]). The layout test understands `u8[n]`.
  - The TT&C flash-journal keys are renumbered 0, 1, 2 (emergency counter, reset report, init), without the gaps kept for the flight build's keys.
  - Stale test counts in the READMEs fixed; "not yet committed" removed from the headings.
  - `Things to Do.txt` and `Software/Backup Run/` are local only (git-ignored).
- **Docs:** ICD.md section 1 (address table), WIRING, NO_PROGRAMMER, OBC README.
- **Tests:** the VEML6075 tests are replaced by LTR390 tests on a register-level fake: off by default, UV index, saturation, gain/resolution scaling, window factor, wrong part, re-setup after a power loss. Firmware: 1742 checks, 0 failed. OBC: 155 passed. ICD: 56 passed.

## 2026-12-02: Bench Software, EPS (Pi side) for the bench demo

The bench power system is the solar panel and the 2S battery. The packs are charged off the board with a separate charger and swapped in with the stack powered down. `OBC/EPS/EPS.py` follows:
- **Power state from the battery only:** CHARGING / FULL / DISCHARGING from the load-corrected voltage trend (5 min window, ±1 mV/min), or FULL at 8.3 V. In between, the last state stays; before the first decision it is UNKNOWN.
  - It no longer depends on the sun sensors, so a lamp on the panel, or the ADCS board in the dark, reads right.
  - With INA226 #2 (still switchable, off) the battery current decides.
- **Sun flag, information only:** ADCS (page 4) or the TSL2591 sees light; dark only from fresh ADCS; HIDDEN or stale = unknown.
- **Removed:**
  - the sun/eclipse power state;
  - the 15 s sun debounce;
  - the ADCS-dark-while-charging cross-check;
  - the raw-count sun fallback for ADCS firmware without page 4 (`sun_adc_threshold`).
- **Kept:**
  - low-battery SAFE and recovery, the critical-battery SD sync;
  - the INA226 checks (clipped, implausible bus voltage, unplug and recover);
  - SOC from voltage, the energy counter, min/max;
  - the pyro, which fires the solar-panel nichrome wire.
- **ICD:**
  - `GL_PS_SUN_CHARGING` / `_SUN_FULL` / `_SUN_DISCHARGING` are renamed `GL_PS_CHARGING` / `_FULL` / `_DISCHARGING`, with the same codes 2 / 3 / 4. `GL_PS_ECLIPSE` (1) is flight only.
  - `GL_SUNF_LIT` is information only. Wire format unchanged.
- **OBC:** no raw sun-sensor feed to the EPS; `[eps] sun_adc_threshold` removed from `obc.toml`.
- **Docs:** ICD.md (GET_STATE), OBC README, BRINGUP section 5 (charging check, pack swap, low battery with a supply on J4), top README status.
- **Tests:**
  - The EPS tests are rewritten: the sun flag, battery-only states, a flat trend keeps the state, load steps fake no trend. The INA226 #2 tests on the switched-on copy pass with the new states.
  - OBC + ICD: 210 passed. Firmware unchanged: 1742 checks, 0 failed.

## 2026-12-02: Bench Software, TT&C trimmed for the bench demo

`Bench Software/TTC/` is now a bench build of fw 0.4.3. The full flight version stays in `Flight Software/TTC/`. On the bench the antenna is already open, header J2 (MISSION) is not connected, header J8 (emergency lines) is not fitted, and the solar-panel nichrome wire is fired by the EPS pyro from the Pi.
- **Kept:**
  - the LoRa radio (split frequency, priority queue, listen gap, RX hold), beacons, the RX/TX queues and QUEUE_TX_PART;
  - SAFE on a radio failure, with automatic recovery; a commanded SAFE stays until the next command;
  - the SET_RADIO confirm/revert;
  - the `ttc_notx` build.
  - The emergency commands E_PING, E_TTC_RESET, E_RADIO_DEFAULTS and E_GET_EVENTS, still checked with the TT&C key and the replay counter in flash. A flash fault no longer blocks them (all four are harmless to replay).
- **Removed:**
  - automatic antenna deployment, the burn wire, BURN_ARM / BURN_FIRE / DEPLOY_RESET (now UNKNOWN_CMD). BURN_EN is held low.
  - the emergency lines and the OBC watchdog: E_OBC_RESET, E_OBC_POWER_CYCLE, E_OBC_WATCHDOG, E_ADCS_RESET, and the OBC_BACK / NOT_BACK reports;
  - E_BURN, E_TX_SILENCE, E_BEACON_PERIOD;
  - the commanded-SAFE burn hold and its 10 min lapse;
  - the downlink duty-cycle budget. Keep bench sessions under the licence-free 10 %.
  - `ttc_app.c`: 1101 → 755 lines.
- **ICD** (`cubesat_icd.h`, `ground_link.h`, regenerated `icd_defs.py`, `ICD.md`, `README.md`): wire format v0.9 unchanged.
  - Removed constants: `TTC_CMD_BURN_*`, `TTC_CMD_DEPLOY_RESET`, `TTC_BURN_*`, `TTC_AUTODEPLOY_*`, `TTC_DEPLOY*`, `TTC_DF_*`, `TTC_SAFE_HOLD_MAX_SILENT_S`, `TTC_DUTY_*`, `GL_E_OBC_*`, `GL_E_ADCS_RESET`, `GL_E_BURN`, `GL_E_TX_SILENCE`, `GL_E_BEACON_PERIOD` and their limits, and the events OBC_BACK, OBC_NOT_BACK, DEPLOYED and SILENCE_END.
  - The telemetry and E_PING bytes for removed features keep their offsets, marked flight only, and read 0.
- **OBC and ground station:**
  - `TtcClient` loses burn_arm, burn_fire and deploy_reset, and the deploy/burn decoding.
  - The OBC no longer forwards BURN_ARM / BURN_FIRE from the ground.
  - `gs.py` keeps `ecmd ttc ping|reset|radio_defaults|events` only.
  - The flash script's messages no longer mention a deployed flag.
- **Flash journal:** keys 0, 1 and 3 (the flight build's) are never written by the bench build. They are kept if present, so a board flashed with either build reads the same journal.
- **Docs:** TTC README rewritten (modes, emergency set, what was removed and why); BRINGUP section 3 (no burn-wire step); WIRING (J2 and J8 not used).
- **Tests:**
  - Firmware host tests rewritten for the bench: the removed commands answer UNKNOWN_CMD and their fields read 0, and there is no duty-cycle budget (airtime above the flight limit over 300 s).
  - Firmware: 1742 checks, 0 failed. OBC + ICD: 213 passed.

## 2026-12-01: Bench Software, docs and OBC finish following the bench ADCS

- **Docs:**
  - `docs/BRINGUP.md` step 9: five sun faces. The dead-diode check now takes the face out with SET_SUN_DISABLED before expecting HIDDEN; a flagged face is still used on the bench.
  - `docs/WIRING.md`: J9/SS6 (−Z) is not fitted on the bench.
  - `firmware/README.md`: 1884 checks; the 5-face target is gone.
- **OBC:**
  - `config.py`, `obc_app.py`: comments match the bench ADCS. The OBC stores no gyro offset, and the DETUMBLE after an OBC SAFE is needed, since a commanded SAFE stays.
  - `python3 -m OBC tlm adcs 3` (or any page that doesn't exist) prints an error instead of crashing.
- Comment fixes in `firmware/build.py`, `firmware/host/adcs_hw_sim.c`, `ADCS/adcs_app.c` and `OBC/EPS/EPS.py`.
- **Tests:** firmware 1884 checks, 0 failed; OBC + ICD 214 passed.

## 2026-11-29: Bench Software, ICD and OBC follow the bench ADCS

- **ICD** (`cubesat_icd.h`, regenerated `icd_defs.py`, `ICD.md`, `README.md`): a bench edition, wire format v0.9 unchanged.
  - **Removed constants:**
    - `ADCS_REENTER_DWELL_S`, `ADCS_SAFE_HOLD_MAX_SILENT_S`, `ADCS_BOOT_COIL_HOLD_S`, `ADCS_CF_BOOT_HOLD`;
    - `ADCS_FLT_BDOT_DIVERGING` and `ADCS_FLT_SUN_DARK` (bits 9 and 10 now read 0);
    - the sun self-check constants;
    - the page 3 layout (`ADCS_TLM_PAGE_GYRO_CAL`, `ADCS_TLM3_*`). The `ADCS_GCAL_*` states are now internal to `ADCS/adcs_app.h`.
  - **Documentation:**
    - five sun faces (none on −Z) and dead diodes as report only;
    - HIDDEN also on a sun ADC fault;
    - the bench mode rules: recovery after 10 s, commanded modes stay, no hold lapses or boot hold.
- **OBC:**
  - **Removed:**
    - the gyro-offset window and storage (`_gyro_offset_logic`, `adcs_gyro_offset.json`, `gyro_offset_max_jump_dps`, `gyro_offset_baseline`, `gyro_offset_check` telemetry);
    - the page 3 reads (`AdcsClient.gyro_cal`, `tlm adcs 3`, the ground station's page 3 decoder);
    - the boot power permission (`_adcs_power`, `eps_polls`, `mode_decided`);
    - the `boot_hold` and `BDOT_DIVERGING` decoding.
  - **Kept:**
    - a manual `[adcs] gyro_offset`, and a ground SET_GYRO_OFFSET (in memory), re-sent after every ADCS reset;
    - SAFE re-sent to ADCS on every poll while the OBC is in SAFE.
  - **Unchanged, not ADCS-specific:** the EPS eclipse cross-check.
- **Tests:**
  - OBC: 157 passed. `test_gyro_offset.py` is rewritten for the bench (checked on page 0); the two boot-hold tests are deleted; the reset-during-SAFE test now checks ADCS is SAFE again within one poll.
  - Sun tests updated: five faces; a dead diode flagged, still used, taken out by hand, then HIDDEN.
  - ICD tests: 57 passed. Firmware: 1884 checks, 0 failed.

## 2026-11-29: Bench Software, ADCS trimmed for the bench demo

`Bench Software/ADCS/` is now a bench build of fw 0.5.1. The full flight version stays in `Flight Software/ADCS/`. The control cycle (settle → measure → actuate) and the B-dot output are unchanged. The same simulator inputs give identical duty, dB/dt, rate and modes in both builds, except where a removed feature acts (`build/compare/flight_vs_bench.py`).
- **Kept:**
  - sensing and B-dot;
  - the 5 s boot gyro calibration (without its telemetry page 3) and SET_GYRO_OFFSET;
  - the gyro Sun tracker with HIDDEN/PREDICTED;
  - HIDDEN on a sun ADC fault;
  - dead-diode detection, now **report only** (a flagged face still counts);
  - SET_SUN_DISABLED;
  - MTQ_MANUAL.
- **Simplified:**
  - SAFE after a magnetometer fault returns to DETUMBLE once it has worked for `ADCS_RECOVER_WAIT_MS` (10 s), with no growing waits and no OBC-silence condition. A commanded SAFE or NOMINAL stays until the next command.
  - An automatic NOMINAL re-enters DETUMBLE as soon as the rate is above 5 °/s.
- **Removed:**
  - the divergence watch, the boot coil hold, the hold lapses and the re-tumble dwell;
  - nFAULT → SAFE (now report only);
  - the VREFINT and too-long-dark checks, and the MPU sleep check;
  - the six-face build. The bench hardware has five sun sensors, none on −Z; target `adcs_5face` is gone, since `adcs` is the 5-face build.
- **ICD and OBC unchanged:**
  - Fields for removed features read 0, and page 3 answers BAD_PARAM.
  - 14 OBC tests that check removed features fail against the bench ADCS: the gyro-offset window and page 3, the boot coil hold, six sun faces, and dead-face exclusion. They will go when the OBC is trimmed.
- **Tests:**
  - New `test_adcs_recovery`, `test_adcs_modes` and `test_adcs_sun_bench`, and a rewritten `test_adcs_gyro_offset`.
  - The tests for removed features are deleted.
  - Firmware host tests: 1884 checks, 0 failed.
- `adcs_app.c`: 1005 → 805 lines.

## 2026-11-28: ADCS fw 0.5.1

An outside review of the ADCS firmware was checked against the full tree. These items were real and are fixed:
- **A failed magnetometer read re-applied the last duty**, computed for an attitude 1–3 s old, for up to 3 cycles. Now a cycle without a fresh sample drives no coil.
- **SET_SUN_CONFIG and SET_SUN_DISABLED ran the whole sun update.** That could push a suspect diode to dead, since the OBC sends the config after every ADCS boot, and it reset the gyro tracker to an old reading. Now commands only recompute what telemetry shows.
- **A wrong coil/magnetometer sign** (B-dot becomes spin-up) is now reported as the new fault **BDOT_DIVERGING** (bit 9, report only). It compares 10 min window means with the lowest one, and needs two rising windows in a row.
- **Cheap hardening:**
  - Meas_M_Done is cleared before every MMC5983MA start.
  - The sun ADC averages 4 samples.
  - The PWM ARR is derived from the clock, with compile-time checks on the clock assumptions.

Wrong or overstated in that review:
- The clock is not PLL: it's HSI 16 MHz, all buses /1.
- `gpio_write` before `gpio_config` is the correct order, because the GPIO clocks are already on.
- The 9 ms first poll is not a deadline, since it polls until done.
- Its albedo fix (drop faces below `lit`) would cost 20°+. Albedo on a face at right angles to the Sun is a real but small error, now documented instead.

Found in the same pass:
- **SET_MAG_OFFSET gave a full-duty wrong coil pulse after every ADCS boot.** `have_prev = false` was undone by the very next sample, which paired with a sample taken under the old offset. The same flaw made the dB/dt restart after a mode change, a timing change or auto-recovery ineffective.
- MTQ_MANUAL right after SAFE→NOMINAL left the drivers asleep until the next cycle.
- A silently reset MPU-6050 (it wakes in SLEEP, and its data freezes while reads still succeed) is now treated as a failed read.
- `rate_norm` reads 0xFFFF with the gyro failed, instead of the last value.

**Second pass: mode ownership and power permission.**

ADCS now owns the whole detumble cycle; the OBC steps in only for power, thermal, mission-phase and ground reasons.
- **ADCS changes its own modes:**
  - DETUMBLE → NOMINAL (AUTO) once DETUMBLED. The OBC's promotion and the `adcs_auto_nominal` key are gone.
  - An automatic NOMINAL returns to DETUMBLE after the rate has stayed above 5 °/s for `ADCS_REENTER_DWELL_S` (10 s). Before, nobody re-entered DETUMBLE after a re-tumble.
  - Detumbled means below 2 °/s for 60 s, so the gap is 3 °/s against about 0.05 °/s of gyro noise.
- **Commanded holds lapse.** A commanded SAFE or NOMINAL becomes AUTO after `ADCS_SAFE_HOLD_MAX_SILENT_S` (600 s) without OBC contact. SAFE then recovers like a fault-SAFE. Before, a commanded SAFE with a dead OBC was held forever.
- **Boot coil hold.**
  - After every boot ADCS senses but drives no coil until the OBC's first SET_MODE, or 90 s at most (page 2 flag BOOT_HOLD).
  - The OBC sends it only after judging the battery (3 EPS polls). That's SAFE, or DETUMBLE as the permission.
  - The divergence watch restarts when the hold ends.
- **OBC re-sends SAFE to ADCS every poll while the OBC is in SAFE.** Before, it sent SAFE once, and `configure_adcs()` didn't re-send the mode. An ADCS watchdog reset during a low-battery SAFE brought the coils back on.
- **SAFE is not changed.** It already stops only the coils (sensing, estimates and telemetry continue), so it stays the OBC's power tool and no separate coil inhibit was added.
- **A sun ADC fault reads HIDDEN (unknown), not eclipse.** The EPS used to count it as a fresh dark vote.
- **Gyro offset changes no longer trip BDOT_DIVERGING.** SET_GYRO_OFFSET and the boot calibration restart the watch.
- **Coil drivers sleep in NOMINAL** except during MTQ_MANUAL, and nFAULT is read only while they're awake.
- **IMU WHO_AM_I:** accepts 0x68 (MPU-6050), 0x70 (MPU-6500), and 0x72 / 0x98 (clones, unverified), and logs the ID at boot.
  - `imu_temp` keeps the MPU-6050 formula: an MPU-6500 die reads about 15 °C high. It's telemetry only.
- **Battery protection without the OBC:** only the BMS module on EPS J3. Its trip voltage, release voltage and the gap between them are not recorded yet (bench item).
- **Found, not changed:** a boot while spinning about the field direction can fool the gyro calibration, and the OBC then saves that offset as the bench value (README).

**Third pass: gyro calibration window and sun-sensor self-checks.**
- **Gyro offset window (OBC).**
  - A boot while spinning about an axis near B can fake an offset, and the OBC used to store any automatic result.
  - Now an automatic result further than `gyro_offset_max_jump_dps` (0.5 °/s, provisional) from the reference is rejected and the reference sent. The reference is the stored value, or the new integration `gyro_offset_baseline`. Each rejection is logged and counted in `adcs.gyro_offset_check`.
  - A result inside the window becomes the stored value once ADCS reaches NOMINAL (drift tracking).
  - With no reference the first result is stored but marked unverified.
  - A ground SET_GYRO_OFFSET becomes the stored value. Before, it was a manual override lost at OBC restart.
- **Sun ADC reference (ADCS).** VREFINT is converted with the sun channels every cycle and checked against VREFINT_CAL (or the datasheet range). VDDA outside 3.0–3.6 V for 3 cycles → SUN_ADC and HIDDEN. Before, `sun_ok` only meant "no conversion timeout".
- **Dark too long (ADCS, six-face build).** No face lit for 45 min (longer than any LEO eclipse) → new fault SUN_DARK (bit 10) and HIDDEN until a face reads lit. Off in the 5-face build, where the Sun can sit behind the bare face for hours.
- **Eclipse cross-check (OBC EPS).** ADCS dark while the battery clearly charges for 300 s → its eclipse vote is dropped and logged until it reads lit. The evidence is solar power ≥ 300 mW with INA226 #2, otherwise the corrected voltage rising ≥ 5 mV/min; there is no solar-panel current sensor.

Tests: `test_adcs_review_051`, `test_adcs_modes_051` and `test_adcs_sun_selfcheck`; every check in them fails without its fix (checked by removing each fix). Firmware host tests: 6261 checks, 0 failed (5-face build 6440). OBC tests: 164 passed, including the ADCS-led modes, power permission, gyro window and EPS cross-check tests. ARM builds clean, `gcc -fanalyzer` clean.

## 2026-11-28: ground station, `ground/` (new)

The old base-repo tool (`~/Downloads/code/ground`, written before ICD v0.4) can't talk to the current satellite. Its review found:
- **Blockers:** the bridge used one frequency (436.5 MHz) where v0.9 splits uplink 433.800 / downlink 433.300, and the tool imported the old `cubesat_obc` package.
- **Bugs:**
  - Any packet, a beacon included, cut the ACK wait to 0.5 s.
  - A long answer with missing TLM parts was printed as if it were complete.
  - An ACK was matched by SEQ only.
  - The counter file wasn't crash-safe, and there was one counter for both keys.
  - The key was kept next to the script, inside the public repo.
  - 17 dBm transmit power, and the radio settings were never sent or checked.
  - The bridge likely reported its own transmissions as received.
- **Missing:** emergency commands, the file download, and EPS GET_STATE.

**New:**
- `ground/gs.py` covers `listen`, `cmd`, `ecmd` (followed by its EVENT), `get-file` (Selective Repeat, CRC-32 checked), `shell` and `verbs`.
  - It has a `--sim` mode with the whole satellite simulated, and logs every packet.
  - It reuses `OBC/comms/ground.py`, `arq.py`, the telemetry decoders in `slaves.py`, and `icd_defs`.
- `ground/lilygo_bridge/` adds split frequency, clears its own TxDone, caps power at 10 dBm and reports frequency error. It hasn't been compiled here (no Arduino toolchain).

**Tests:** `OBC/tests/test_ground_station.py`, 10 tests:
- Against the simulation: TLM parts, decoded telemetry, an ECMD and its EVENT, separate counters, and a file download with lost blocks.
- With a scripted radio: a beacon mid-wait, a non-matching ACK, a lost TLM part, every verb, and the CFG line.
- OBC + ICD: 212 passed.

## 2026-11-28: TT&C third review, fw 0.4.3

**Fixed:**
- **Flag store holes** (`ttc_nv.c`). A write that failed without programming anything left a fully erased slot, and `scan()` stopped at the first erased slot. On the next boot the newer records after the hole were ignored. New writes went into the hole and then failed on the slots that already held data. After one more boot, an older record sitting behind a newer one won, which could roll back the ECMD counter (a replay window above the build-time floor) or the deploy flags. Now `scan()` reads the whole sector and steps over erased slots, and `append()` marks a failed slot torn (w0 = 0).
- **OBC watchdog spacing** (`ttc_app.c` `emergency_task`). The thresholds were counted from the OBC's last contact only. A watchdog switched on during a long outage therefore fired its reset and both power cycles back to back, the Pi never had time to boot, and the watchdog then gave up. Each action now waits `wdt_min` after the previous action ends. From a fresh contact the timing is unchanged.

**Tests:** firmware 1680 checks, 0 failed. New checks in `test_ttc_nv` (hole, torn marking) and `test_ttc_emergency` (watchdog switched on an hour into an outage). ARM ttc / ttc_notx build clean.

## 2026-11-16: TT&C second review, fw 0.4.3

**Scope:** every file in `TTC/` read in full, plus the TT&C simulator and the parts of `icd_node`, `icd_link` and `i2c_slave` that TT&C depends on. Each finding was reproduced in the simulator before it was fixed.

**Fixed:**
- **Deployed flag only with the RBF plug out.** On the bench, an unplugged J2 deploy-switch wire reads "deployed" through its 10k pull-up. That set the flash flag for good, and the satellite would never deploy on its own (`ttc_app.c` `deploy_task`).
- **Commanded SAFE stops holding burns once the OBC is silent for 10 min** (`TTC_SAFE_HOLD_MAX_SILENT_S`). Before, an OBC that commanded SAFE (low battery) and then died blocked automatic deployment and the ground's `E_BURN` until TT&C rebooted.
- **Emergency commands fail closed when the counter can't be saved.** Before, a flash write failure meant the command still ran, and after the next TT&C reset the same recorded packet was accepted again. Now only commands whose replay is harmless run (`E_PING`, `E_GET_EVENTS`, `E_TTC_RESET`, `E_RADIO_DEFAULTS`); the others get `HW_FAULT`.
- **Downlink duty-cycle limit, 75 %**, an airtime budget (`TTC_DUTY_PERMILLE`, `TTC_DUTY_BURST_MS` = 45 s). It started at the licence-free rules' 10 % and was raised to 75 % by project decision, because 10 % made bench tests too slow (a 50 kB image took 74 min). 75 % is above the licence-free limit; this is now ICD section 13, issue 3. Before, back-to-back long packets kept the transmitter on 93 % of the time. ECMD ACKs and EVENTs are never delayed by it. A packet longer than the whole budget (SF12) goes once the budget is full.
- **Busy emergency lines:** `E_OBC_RESET` / `E_OBC_POWER_CYCLE` / `E_ADCS_RESET` get `BUSY` while their line is still asserted. This reverses the 0.4.2 "accepted" note: the first command's EVENT used to be lost. A new Pi action now closes an open OBC_BACK watch as NOT_BACK, where before that report was overwritten.
- **Radio failure while running → SAFE by fault**, as at boot. While the radio is down, TT&C refuses SET_MODE NOMINAL/DETUMBLE (`HW_FAULT`).
- **Same-mode SET_MODE takes ownership** (`icd_node.c`, shared by both slaves): `mode_reason` becomes command. Before, a SAFE commanded while the slave was already in SAFE by a fault was ignored, and the slave left SAFE by itself once the fault cleared. On TT&C that meant a low-battery SAFE didn't hold burns; on ADCS, detumbling restarted. Nothing else runs on a same-mode request, so re-sending DETUMBLE doesn't reset B-dot.
- **The OBC re-sends its mode to TT&C** in `configure_ttc()`, both at start-up and after every TT&C reset (`obc_app.py`). Before, a TT&C reset during a low-battery SAFE brought it back in NOMINAL with burns enabled, and an OBC restart never lifted a SAFE left over from the previous run.
- **Retransmitted ECMD ACK:** when the priority queue is full, the oldest packet now makes room, as it already did for a new ACK. Before, the retransmitted ACK was dropped silently.
- **Counters:** `ecmd_ok` now counts only commands executed with status OK. `ecmd_ok` and `ecmd_rejected` are now on telemetry page 1, which grows from 12 to 16 bytes. `OBC/comms/slaves.py` reads the two new fields only when the page has them.
- **SX127x errata 2.1 and 2.3** (500 kHz sensitivity, spurious reception below 500 kHz) applied in `sx1278.c`, with the values from Semtech's LoRaMac-node driver. Still to be checked on the bench.

**Checked, no change:** the over-current trip (100 mA) against 17 dBm. The SX1278 draws about 87 mA at +17 dBm on PA_BOOST, so the trip has margin. The first review report flagged it wrongly.

**Tests:**
- Firmware: 1663 checks, 0 failed (5-face variant: 1662).
- New: `test_ttc_review_fixes`. Against the 0.4.2 `ttc_app.c` / `icd_node.c` it fails 13 checks. The one that passes there is the SF12 long-packet guard, which tests the new limiter.
- OBC + ICD: 143 + 59 passed. The new `test_ttc_mode_follows_the_obc` fails without the `obc_app.py` change.
- The two file-downlink tests now wait for the burst to end, as a ground station does, instead of for 4–6 fixed ticks; a 16-block window of 200-byte blocks is about 26 s of airtime.
- STM32: check 47 files; ARM ttc / ttc_notx / adcs clean.

## 2026-11-15 (6): TT&C firmware moved to `Software/TTC/`

- `firmware/ttc/` → `TTC/` (git history kept), next to `ADCS/` and `OBC/`, with its own README. `firmware/build.py` builds it from there; target names are unchanged (`ttc`, `ttc_notx`). Older CHANGELOG entries still say `firmware/ttc/`.

## 2026-11-15 (5): TT&C code review, fw 0.4.2

**Scope:** every TT&C-specific file, read in full:
- `firmware/ttc/`: `ttc_app.c/h`, `ttc_nv.c/h`, `hmac_sha256.c/h`, `sx1278.c`, `hw_stm32.c`, `ttc_hw.h`, `main.c`;
- the simulator `firmware/host/ttc_hw_sim.c`;
- the OBC's TT&C client (`TtcClient`) and the forwarding allowlist.

The shared I2C/ICD layer (`icd_link.c`, `icd_node.c`, `i2c_slave.c`) was **not** re-reviewed here.

**Fixed:**
- **The deploy switch is debounced while burning.** It must read deployed for 50 ms (`TTC_DEPLOY_DEBOUNCE_MS`). One noisy reading from the burn current could end every automatic burn early and waste all 3 lifetime attempts.
- **`BURN_FIRE` is refused while any burn runs.** An OBC fire during an automatic burn restarted the deadline: up to 13 s of continuous burn, and the auto-burn report was lost.
- **The watchdog now starts before `ttc_init`.** The boot-time flag-store compaction (sector erase, CPU stalled up to 2 s) and the radio init could otherwise hang the board forever.

**Tried and reverted:** making the "packet coming in" hold restart only on RX/TX. A stale hold could then expire just as a real packet arrived, and the TT&C would transmit over it. The original rule is kept: any quiet moment lets a packet out, and a steady signal is held at most 1 s. A new test covers constant interference.

**Checked, no change needed:**
- **Emergency commands:** constant-time MAC compare; counter stored before acting; retransmission cache; key length 0 = disabled.
- **Packets and queues:** queue bounds and slot sizes; QUEUE_TX_PART offsets, overflow and lost parts; the OBC can't forward DEPLOY_RESET or QUEUE_TX_PART from the ground.
- **Flash store:** torn-record handling and compaction order.
- **Radio timing:** airtime formula vs the driver's low-data-rate rule; TX timeouts for 255-byte packets; the SX1278 uses the LF port (RSSI −164) and the FIFO pointers are correct.
- **Watchdog:** escalation and overflow bounds; event-log indexing.

**Accepted (noted, not changed):**
- A second emergency pulse on a line that is already asserted extends it, and only the newer command gets an EVENT.
- The event number is u16, so it wraps after 65535 events.
- If the radio is dead, a pending E_TTC_RESET waits; nothing could have delivered it anyway.

**Tests:** firmware 1616 checks (5-face 1615). Each fix has a regression test, and each of those tests fails without its fix (checked). OBC + ICD 201 passed. STM32 check 47 files; ARM all clean. The receive-only build: 72 transmit-dependent checks fail, by design.

## 2026-11-15 (4): key handling

- **`OBC/scripts/keygen.py`** makes both keys at once in `~/.cubesat/`:
  - `ground_key` for OBC commands; it goes to the Pi.
  - `ttc_key` for TT&C emergency commands; it is built into the firmware and never goes to the Pi.

  The files are mode 600 in a 700 folder. The script won't overwrite without `--force` and refuses to write inside the (public) repo.
- **`firmware/build.py`** finds `~/.cubesat/ttc_key` by itself. It refuses the public host-test key, and a TT&C key equal to `ground_key`.
- **`ground.CounterStore`:** a ground-side counter per key. It is Unix time or more, and saved (fsync + rename) before use, so a counter is never reused, even across a crash or a clock set back.
- **`ground.load_key`** warns if other users can read the key file.
- **`.gitignore`:** now also covers `ttc_key`, the generated `ttc_key.c`, counter files and `.cubesat/`. The public host-test key file stays tracked.
- Tests: OBC + ICD 201 passed.

## 2026-11-15 (3): emergency priority and execution reports, TT&C fw 0.4.1

- **Priority:** ECMD ACKs and the new EVENT packets have their own 4-deep queue, sent before everything else. This replaces the one-slot buffer, which lost an ACK when two ECMDs came in close together. TT&C now listens for at least 150 ms between non-priority packets and never transmits over an incoming packet (capped at 1 s), so an emergency command gets in during a file burst. Before this, the satellite was deaf for the whole burst.
- **Execution reports:** new `GL_T_EVENT` 0x06 (18 B), reporting the end of every deferred emergency action and every autonomous TT&C action:
  - OBC/ADCS line released, then OBC back or OBC not back.
  - Burn result and ms burned; radio defaults or revert, sent on the new settings.
  - TT&C reset (reported after the reboot, via flash); silence end; deployed flag; boot.

  ACKs of deferred commands carry `GL_EA_REPORT_FOLLOWS`. New `GL_E_GET_EVENTS` 0x06 returns the last 3 events. Simulator: optional half-duplex radio model.
- **Flags vs full-chip erase:**
  - `swd_flash.py erase` keeps sector 7; the full wipe is now `wipe-flags`, which asks for confirmation.
  - The emergency counter has a floor, the build time (`ttc_ecmd_ctr_floor`, written by build.py; host tests use 100).
  - A blank or wiped flag store is reported (EVENT NV_BLANK 0x86, new flag key TTC_NV_INIT).
  - After a wipe, a deployed antenna is re-detected without burning.
- Tests: firmware 1608 checks (5-face 1607), OBC + ICD 198 passed. Earlier in this entry, before the erase fix: firmware 1597 checks (5-face 1596; a run with the listen gap set to 1 ms fails the priority check, as it should), OBC + ICD 198 passed, STM32 check 47 files, ARM all clean.

## 2026-11-15 (2): ICD v0.9, GL_VERSION 4, TT&C fw 0.4.0

- **Frequency:** defaults 433.300 MHz down / 433.800 MHz up, 10 dBm, inside India's licence-free 433.05–434.04 MHz segment (v0.8's 433.000 MHz spilled below 433.05). `TTC_FREQ_MIN_HZ` = 433.05 MHz.
- **Automatic antenna deployment** (TT&C boot procedure): RBF out for 60 s → 5 s burn, retry 60 s later, at most 3 burns in the satellite's life. DEPLOY_SW reading deployed for 2 s sets a flash flag; later boots never burn on their own. `TTC_CMD_DEPLOY_RESET` 0x49 clears it (bench only, RBF in). TLM0 deploy flags DEPLOYED_FLAG / AUTO_ACTIVE, TLM1 auto_attempts.
- **Flash flag store** (`firmware/ttc/ttc_nv.c`): append-only journal in STM32 sector 7; linker script stops code at 384 KB.
- **Emergency commands** (GL_T_ECMD 0x05): TT&C checks HMAC + flash-kept counter with its own key (`TTC_KEY_FILE`) and executes without the OBC: ping, TT&C reset, radio defaults, beacon period, radio silence, burn; Pi RUN reset, Pi power cycle (GLOBAL_EN), OBC watchdog (off by default); ADCS NRST reset. ACK target has 0x80 set. New `firmware/ttc/hmac_sha256.c`.
- **SET_RADIO confirm/revert:** unconfirmed settings revert after 10 min to the last good ones (fault RADIO_REVERTED 0x0080).
- **Queues:** RX and TX queues have their own depth and slot size (the TX queue used the RX depth constant). TX slots are 255 bytes.
- **Long FILE packets:** `TTC_CMD_QUEUE_TX_PART` 0x48; FILE blocks up to 248 bytes, default `file_block = 200` (~3× throughput); FILE_START answer +block_len (13 B); FILE_START variant 1 sends the JPEG's EXIF thumbnail (rpicam `--thumb 160:120:60`). TX timeout now scales with airtime.
- Tests: firmware 1541 checks (5-face 1540), OBC + ICD 197 passed, STM32 check 47 files, ARM all targets clean.

## 2026-11-15: ICD v0.8, ground link v3, TT&C fw 0.3.0

- **Split frequency:** TT&C receives on the uplink (default 433.500 MHz) and retunes to the downlink (433.000 MHz) for each transmission. SET_RADIO/GET_RADIO grow from 9 to 13 bytes (freq_up u32 at offset 9); freq_up must be above freq_down. `TTC_FREQ_DEFAULT_HZ` is now `TTC_FREQ_DOWN_DEFAULT_HZ` / `TTC_FREQ_UP_DEFAULT_HZ`.
- **FEC:** default LoRa coding rate 4/8 (was 4/5). A 24-byte packet takes 280 ms instead of 206 ms. The explicit header carries the CR, so receivers follow automatically.
- **ACKs in SAFE:** TT&C now accepts ACK and TLM packets in SAFE, so commands sent in SAFE are acknowledged (was ICD open issue 1). Other downlink is still refused in SAFE.
- **File downlink, Selective Repeat ARQ:** new FILE packet (0x04) and OBC commands FILE_START/FILE_ACK/FILE_ABORT (0x20–0x22). Sender in the OBC, receiver for the ground station: `OBC/comms/arq.py`. obc.toml: `file_window`, `file_timeout_s`.
- **No bit stuffing,** by decision: LoRa frames are length-delimited, so stuffing would add bytes and no protection. Framing and protection are documented in ICD.md section 11.
- Tests: firmware host tests for split frequency, the new radio validation and SAFE ACKs; `OBC/tests/test_arq.py` (lossy-channel runs up to 50 % loss); end-to-end image download through the simulated TT&C.

## 2026-11-14

### Layout
- **OBC split by subsystem:** `OBC/EPS/EPS.py`, `OBC/Payload/Payload.py`, `OBC/comms/` (`bus.py`, `slaves.py`, `ground.py`). The commands changed to `python3 OBC/EPS/EPS.py` and `python3 OBC/Payload/Payload.py`; `python3 -m OBC` is unchanged.
- **Firmware ported** from the base repo into `firmware/`: build system, shared STM32 code, TT&C, Nucleo dummy slave, PC simulation and its tests. Everything builds against `ICD/` (the base repo's `firmware/common/` was identical to `ICD/slave/` and is not copied).
- **ADCS has its own folder,** `ADCS/`, like `OBC/` and `ICD/`.
- **`docs/` rewritten** for this repo from the base repo's docs: `RPI_SETUP.md`, `WIRING.md`, `BRINGUP.md`, `NO_PROGRAMMER.md`. Personal paths and the Pi's IP address were left out, and the SWO baud rate is corrected (115200, not 2 MHz).
- **New:** `README.md` (overview, all build and test commands) and `ADCS/README.md` (how ADCS works).
- The 22 OBC simulation tests that used to be skipped now run (`python3 firmware/build.py sim`).

The ADCS and TT&C firmware came from the base repo (`~/Downloads/code.zip`); nobody on the team wrote it. It was reviewed line by line, and the fixes below came out of that review.

### Shared STM32 code (both boards)
- **Watchdog:** started before it is configured (ST's order). The old order waited on IWDG flags that only clear once the watchdog clock runs, so it could hang at boot.
- **I2C slave:** a second end-of-transfer after a read (STOP after the master's NACK) could re-queue the previous command and run it twice. Fixed in two places: `stm32/i2c_slave.c` tracks the transfer direction, and `ICD/slave/icd_link.c` clears the receive buffer when a read starts.
- **I2C master:** the per-wait timeout went from 5 to 2 ms, so failed sensor reads cannot hold the main loop past the OBC's 20 ms reply window.
- TT&C fw 0.2.1 (shared fixes only; TT&C's own code is not reviewed yet).

### ADCS
- **fw 0.3.0, ICD v0.5: gyro zero-rate offset.** MPU-6050 modules read a few °/s at rest, which could keep the rate above the 2 °/s detumbled limit forever.
  - ADCS measures the offset for 5 s after every boot and keeps it only if the board was still (gyro and raw magnetometer steady).
  - `SET_GYRO_OFFSET` (0x26) overrides it, and telemetry page 3 reports it.
  - The OBC saves the bench value (`adcs_gyro_offset.json`) and re-sends it when ADCS boots tumbling in orbit.
- **fw 0.3.0, recovery:** automatic recovery from fault-SAFE waits only for the magnetometer and coil drivers (a dead gyro or sun ADC no longer blocks it). A fault that returns right after recovery doubles the wait, from 30 s up to 32 min. A commanded mode change switches the coils off at once.
- **fw 0.4.0, ICD v0.6: sun sensors.** ADCS turns its BPW34 readings into a Sun direction (body frame) and a sunlit/eclipse flag, on telemetry page 4. `SET_SUN_CONFIG` (0x27) sets full scale and the lit (albedo) threshold. The EPS eclipse decision uses this flag (older firmware: raw values).
- **fw 0.5.0, ICD v0.7: a sun diode on every face.** With no pointing control a bare face reads as eclipse whenever it faces the Sun (about 5 % of directions).
  - Of each opposite pair only the brighter face is used, so albedo on the far face is ignored.
  - Gyro tracking of the Sun backs up a diode that fails in orbit. Missing light identifies the dead diode (fault `SUN_DIODE`), and the Sun behind it is reported HIDDEN (unknown, not eclipse).
  - `SET_SUN_DISABLED` (0x28) lets the ground switch faces off.
  - A 5-face build remains (`-DSUN_NO_MZ`, target `adcs_5face`).
- The sun sensors (BPW34, attitude) and the payload's TSL2591 (solar flux, science) are separate systems.

### Tests (all on PC)

| Test | Before | Now |
|---|---|---|
| Firmware checks | 91 | 1354 (1353 in the 5-face build) |
| STM32 compile check | 34 files | 43 files |
| OBC tests | 102 (22 skipped) | 114 (none skipped with the simulation built) |
| ICD tests | 47 | 52 |
| Link test | — | 15/15 against both simulated boards |

Each fix was also checked by putting the bug back and confirming a test fails.

### Not done yet
- **ARM builds:** not run (no ARM compiler on the development PC).
- **Untested driver code:** the drivers that only run on the chip (watchdog, I2C slave) are compile-checked only. Check them on the first flash.
- **Bench values** (`docs/BRINGUP.md`):
  - sun-sensor face mapping, full scale and lit threshold;
  - gyro offset;
  - axis map and coil polarity;
  - magnetometer hard-iron offset.
- **TT&C review:** still to do.
- **Ground tool:** `gs_tool.py` and the LilyGO bridge are still in the base repo.
