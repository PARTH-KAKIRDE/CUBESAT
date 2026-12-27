# How to run the CubeSat bench system

Firmware on the boards, the OBC program on the Raspberry Pi, and a live screen on the laptop.

All paths are relative to the repository root unless they start with `/home/pi`. The bench software is in `Software/Bench Software`. The folder name contains a space, so **put it in quotes** in the terminal.

> **Status:** everything here has been tested on a PC against the firmware simulation, not yet on the real boards. For the first real run, follow [`Software/Bench Software/docs/BRINGUP.md`](Software/Bench%20Software/docs/BRINGUP.md) step by step.

## Contents

1. [What runs where](#1-what-runs-where)
2. [Two ways to see the readings](#2-two-ways-to-see-the-readings-on-the-laptop)
3. [What you need](#3-what-you-need)
4. [Steps](#4-steps) (A: laptop once, B: Pi once, C: every session)
5. [Where the data goes](#5-where-the-data-goes)
6. [Troubleshooting](#6-troubleshooting)

## 1. What runs where

| Part | What it does |
|---|---|
| **ADCS board** (STM32F446) | ADCS firmware. Reads the gyro, magnetometer and five sun sensors and runs B-dot detumbling. The coils are a model: it only reports the commands it would drive. Works as soon as it has power. |
| **TT&C board** (STM32F446) | TT&C firmware. Runs the 433 MHz LoRa radio: sends beacons, passes ground commands to the Pi and answers the emergency commands itself. Works as soon as it has power. |
| **Raspberry Pi 4B** (OBC) | The OBC program (Python). Once a second it polls ADCS and TT&C over I2C, reads the EPS (battery voltage, current) and the payload (camera, light, UV), runs ground commands, logs one telemetry record and, if Wi-Fi is enabled, sends it to the laptop. |
| **EPS board** | No processor. The Pi reads its INA226 over I2C and fires the solar-panel nichrome wire through its pyro MOSFET (GPIO17). |
| **Ground laptop** | The live screen (two ways, below) and `gs.py` for commands and image download over LoRa. |
| **LilyGO LoRa32** (USB) | The laptop's radio for the LoRa option. Runs `ground/lilygo_bridge/lilygo_bridge.ino`. |

**Start-up order: none needed.** ADCS and TT&C work on their own once powered. The OBC starts with the Pi (once the service is installed) and sends both boards their settings, and again whenever a board restarts.

## 2. Two ways to see the readings on the laptop

Both show the same screen: OBC mode and fault flags; ADCS mode, rotation rate, gyro, magnetometer, dB/dt, coil commands, sun direction and raw sun-sensor values; TT&C mode, radio state, counts, RSSI, board temperature; EPS voltage, current, power, power state, battery %; payload light, UV index, last image. Every section shows how long ago it was updated. Both log what they receive to `live_data/live_<date>.jsonl`. Add `--plain` to print lines instead of the screen.

**Option 1: Wi-Fi**

```
python3 ground/live_view.py wifi --host cubesat.local
```

- Needs the Pi and the laptop on the same Wi-Fi network, and `[wifi] enabled = true` in the Pi's `OBC/config/obc.toml`.
- Every reading, every second (the OBC's whole telemetry record, TCP 5006).
- Read-only: it never sends commands. Commands still go over LoRa (`gs.py`).
- Does not use the radio at all.

**Option 2: LoRa**

```
python3 ground/gs.py --port /dev/ttyUSB0 watch
```

- Needs the LilyGO bridge on the laptop and the TT&C radio link.
- Uses every beacon (one every 30 s) and requests one telemetry page every 10 s, in turn: EPS state, ADCS sensors, ADCS control, ADCS sun, TT&C radio, raw sun sensors. Each section refreshes about once a minute.
- Keeps the satellite on air about 6 % of the time, inside the 10 % that licence-free 433 MHz rules allow. `--period` changes the 10 s (never below 5 s).
- While it runs, nothing else can use the radio's serial port. Stop it with Ctrl+C before sending commands.

Both options can run at the same time (they use separate channels).

## 3. What you need

- **Laptop:** Python 3.8 or newer, git, `arm-none-eabi-gcc` (to build the firmware), `pyserial` (`pip install pyserial`, LoRa option only), `pytest` (`pip install pytest`, for the tests), and the Arduino IDE with RadioLib (once, to flash the LilyGO bridge).
- **Pi:** Raspberry Pi OS (Bookworm) and network access for the first setup. The setup script installs everything else (I2C tools, camera apps, the ARM compiler, OpenOCD for flashing, pyserial, pytest).
- **Boards:** ADCS and TT&C wired to the Pi as in [`docs/WIRING.md`](Software/Bench%20Software/docs/WIRING.md) (I2C link, and the SWD lines for flashing from the Pi, see [`docs/NO_PROGRAMMER.md`](Software/Bench%20Software/docs/NO_PROGRAMMER.md)).

## 4. Steps

### A. Once, on the laptop

**A1. Get the code**

```
git clone https://github.com/PARTH-KAKIRDE/CUBESAT.git
cd "CUBESAT/Software/Bench Software"
```

**A2. Make the two keys** (once; never put them in the repository)

```
python3 OBC/scripts/keygen.py
```

This creates `~/.cubesat/ground_key` (signs OBC commands) and `~/.cubesat/ttc_key` (signs TT&C emergency commands).

**A3. Build the firmware** (the TT&C build picks up `~/.cubesat/ttc_key` itself)

```
python3 firmware/build.py arm all
```

Result: `build/arm/adcs/adcs.elf` and `build/arm/ttc/ttc.elf`, plus `ttc_notx`, a TT&C build that never transmits. Use `ttc_notx` until an antenna or a dummy load is on the SMA connector.

**A4. Optional check on the PC** (no hardware)

```
python3 firmware/build.py test
python3 firmware/build.py sim
python3 -m pytest -q OBC/tests ICD/tests
```

**A5. For the LoRa option:** `pip install pyserial`, and flash the LilyGO bridge (`ground/lilygo_bridge/lilygo_bridge.ino`, see `ground/README.md`).

### B. Once, on the Pi

**B1. Get the code** (this exact folder: the service expects it)

```
git clone https://github.com/PARTH-KAKIRDE/CUBESAT.git /home/pi/cubesat
cd "/home/pi/cubesat/Software/Bench Software"
```

**B2. Install the packages**

```
bash OBC/scripts/setup_pi.sh
```

It prints lines to add to `/boot/firmware/config.txt` (I2C, the second I2C bus on GPIO4/5, the watchdog, UART, camera). Add them, then reboot:

```
sudo nano /boot/firmware/config.txt
sudo reboot
```

**B3. Give the Pi a name and join the Wi-Fi** (the same network as the laptop)

```
sudo hostnamectl set-hostname cubesat
sudo nmcli dev wifi connect "<SSID>" password "<password>"
hostname -I            # shows its IP address
```

**B4. Copy the ground key from the laptop** (run this **on the laptop**)

```
scp ~/.cubesat/ground_key pi@cubesat.local:/home/pi/.cubesat/
```

Then on the Pi:

```
chmod 600 /home/pi/.cubesat/ground_key
```

The TT&C key is built into the TT&C firmware and never goes to the Pi.

**B5. Copy the firmware from the laptop** (run this **on the laptop**, from `CUBESAT/Software/Bench Software`)

```
scp -r build/arm pi@cubesat.local:"'/home/pi/cubesat/Software/Bench Software/build/'"
```

**B6. Flash the boards** (on the Pi, from `Software/Bench Software`)

```
python3 OBC/scripts/swd_flash.py probe      # the chip answers
python3 OBC/scripts/swd_flash.py adcs
python3 OBC/scripts/swd_flash.py ttc        # or: swd_flash.py build/arm/ttc_notx/ttc_notx.elf
```

Each board must be connected for its turn (see `docs/NO_PROGRAMMER.md`).

**B7. Set the configuration** in `OBC/config/obc.toml`

| Setting | When |
|---|---|
| `[wifi] enabled = true` | for the Wi-Fi option |
| `[sensors] shunt_ohm, max_current_a` | from the INA226 module's shunt |
| `[adcs] mag_offset, sun_full_scale, sun_lit_threshold` | from bring-up |
| `[payload.ltr390] enabled = true` | once the UV sensor is fitted |
| `[pyro] enabled = true` | only for the solar-panel deployment test |

**B8. Check that everything answers**

```
python3 -m OBC scan                   # ADCS, TT&C, INA226, TSL2591 ...
python3 -m OBC status adcs
python3 -m OBC tlm adcs 0
```

**B9. Run the OBC by hand first** (Ctrl+C stops it)

```
python3 -m OBC --config OBC/config/obc.toml run
```

**B10. Then make it start at every boot**

```
sudo cp OBC/systemd/cubesat-obc.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now cubesat-obc
```

Useful:

```
journalctl -u cubesat-obc -f          # its log, live
sudo systemctl restart cubesat-obc    # after editing obc.toml
sudo systemctl stop cubesat-obc       # before running python3 -m OBC ... by hand
```

The full first-time bring-up, board by board, with every check, is in [`docs/BRINGUP.md`](Software/Bench%20Software/docs/BRINGUP.md). Follow it the first time.

### C. Every session

**C1. Power the stack.** EPS with a charged battery pack; the Pi starts the OBC by itself. Power it down before swapping a pack: the battery is on the bus.

**C2. On the laptop**, from `CUBESAT/Software/Bench Software`, pick one or both:

```
# Wi-Fi (laptop on the same network as the Pi).
# Use --host <the Pi's IP> if .local does not resolve (common on Windows).
python3 ground/live_view.py wifi --host cubesat.local

# LoRa (LilyGO bridge plugged in; /dev/ttyACM0 or COM5 depending on the PC)
python3 ground/gs.py --port /dev/ttyUSB0 watch
```

**C3. Commands, over LoRa** (stop `watch` first)

```
python3 ground/gs.py --port /dev/ttyUSB0 cmd obc hk          # housekeeping
python3 ground/gs.py --port /dev/ttyUSB0 cmd eps state       # battery / power state
python3 ground/gs.py --port /dev/ttyUSB0 cmd obc tlm adcs 0  # one telemetry page
python3 ground/gs.py --port /dev/ttyUSB0 get-file 0 --thumb  # newest image (thumbnail)
python3 ground/gs.py --port /dev/ttyUSB0 ecmd ttc ping       # TT&C itself, even with the Pi hung
python3 ground/gs.py --port /dev/ttyUSB0 shell               # stay connected, type commands
python3 ground/gs.py verbs                                   # every command
```

**C4. Solar-panel deployment** (nichrome wire, EPS pyro). Set `[pyro] enabled = true` in `obc.toml` and fit the J26 `PYRO_ARM` plug, then:

```
python3 ground/gs.py --port /dev/ttyUSB0 cmd eps pyro_arm
python3 ground/gs.py --port /dev/ttyUSB0 cmd eps pyro_fire 1000
```

The fire must follow the arm within 10 s; it is refused in SAFE mode or on low battery. **Test with a resistor first**, and set `enabled = false` again afterwards.

**C5. Stop.** Ctrl+C on the laptop programs. Shut the Pi down before removing power:

```
sudo shutdown -h now
```

## 5. Where the data goes

| Where | File |
|---|---|
| Pi | `/home/pi/cubesat_data/telemetry/telemetry_<day>.jsonl` (every second) |
| Pi | `/home/pi/cubesat_data/payload/payload_<day>.jsonl` |
| Pi | `/home/pi/cubesat_data/images/` |
| Laptop | `live_data/live_<date>.jsonl` (both live screens) |
| Laptop | `~/.cubesat/gs_log.jsonl` (every packet `gs.py` sent and received) |

## 6. Troubleshooting

| Symptom | What to check |
|---|---|
| `live_view` says "link: down" | Same Wi-Fi? `ping cubesat.local` (or the IP). `[wifi] enabled = true` and the OBC restarted? `systemctl status cubesat-obc` |
| A section says "[no data]" | That board is not answering: `python3 -m OBC scan` on the Pi; check its power and I2C wiring. |
| `watch`: "no answer" lines | The radio link: antenna or dummy load, the LilyGO port, distance. `gs.py ... listen` should show beacons every 30 s. |
| `gs.py`: "no usable ground_key" | Run `keygen.py` (A2) and copy the key (B4). |
| Commands are refused (`REFUSED`) | The Pi's `ground_key` does not match the laptop's. |
| `python3 -m OBC ...` says "busy", or strange I2C errors | The service is running: `sudo systemctl stop cubesat-obc` first. |
| Service does not start | `journalctl -u cubesat-obc -e`. The code must be at `/home/pi/cubesat/Software/Bench Software`. |
