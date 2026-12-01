# Backup run (worst case)

If the normal stack (ADCS and TT&C firmware, I2C link, LoRa) does not work out, this is the fallback:
- **every sensor is wired straight to the Raspberry Pi 4B**, whichever board it belongs to;
- the Pi reads them all once a second and sends the readings **over Wi-Fi** to the ground-station laptop, which shows them live in a terminal;
- the laptop can also **fire the nichrome wire** that deploys the solar panels, and take a photo.

It does not need the ADCS or TT&C firmware, the STM32 boards, the I2C link protocol (ICD) or the LoRa radio: only the Pi, the sensor modules, the EPS (power and the pyro MOSFET) and a Wi-Fi network.

```
 sensor modules ──I2C (pins 3/5)──┐
 sun sensors ──MCP3008──SPI0──────┤
 Pi camera ──CSI──────────────────┤
                                  ├── Raspberry Pi 4B: pi/backup_obc.py ──Wi-Fi, TCP 5005──> laptop: gs_backup.py
 EPS pyro MOSFET <──GPIO17────────┘    (log on the SD card)                                 (live screen + log)
```

```
Backup Run/
├── pi/backup_obc.py       Pi program: sensors, log, TCP server, burn, camera
├── pi/sensors.py          sensor drivers (same register sequences as the ADCS / EPS / payload code)
├── pi/config.toml         settings (token, addresses, burn limits)
├── pi/backup-obc.service  systemd unit (start at boot)
├── laptop/gs_backup.py    ground-station terminal (Python 3.8+, standard library only)
└── tests/test_backup.py   PC tests with fake chips (python3 -m pytest -q tests)
```

## Sensors

| Sensor | From | Bus | Address | Reads |
|---|---|---|---|---|
| MPU-6050 (GY-521) | ADCS (J12 module) | I2C | 0x68 | gyro (°/s), accelerometer (g), die temperature |
| MMC5983MA | ADCS (J10 module) | I2C | 0x30 | magnetic field (µT), \|B\| |
| TMP102 | TT&C board (or a TMP102 module) | I2C | 0x48 | temperature |
| INA226 | EPS (J11 module) | I2C | 0x40 | battery voltage, load current, power |
| TSL2591 | payload | I2C | 0x29 | lux, full / IR counts |
| LTR390 (LTR-390UV-01) | payload | I2C | 0x53 | UV index, UV count |
| 5× sun sensor (BPW34 + MCP6001) | ADCS | analog → **MCP3008** on SPI | CH0–CH4 | voltage per face (+X, −X, +Y, −Y, +Z) |
| Pi camera | payload | CSI | — | photos on command |
| Nichrome burn | EPS pyro (IRLZ44N, J26 plug) | GPIO17 out | — | solar-panel deployment |

The addresses do not clash, so all six I2C sensors share one bus. A sensor that is not plugged in just shows `missing` on the laptop and is tried again every 5 s; the rest keep working.

## Wiring to the Pi

| Pi pin | Signal | Goes to |
|---|---|---|
| 1 (3.3 V), 17 (3.3 V) | power | VCC of every sensor module and the MCP3008 (use 3.3 V modules) |
| 6, 9, 14, 20, 25… | GND | every module, the MCP3008, the EPS ground |
| 3 (GPIO2, SDA) | I2C1 SDA | SDA of MPU-6050, MMC5983MA, TMP102, INA226 (EPS J6-3), TSL2591, LTR390 |
| 5 (GPIO3, SCL) | I2C1 SCL | SCL of the same |
| 19 (GPIO10, MOSI) | SPI0 MOSI | MCP3008 pin 11 (DIN) |
| 21 (GPIO9, MISO) | SPI0 MISO | MCP3008 pin 12 (DOUT) |
| 23 (GPIO11, SCLK) | SPI0 SCLK | MCP3008 pin 13 (CLK) |
| 24 (GPIO8, CE0) | SPI0 CE0 | MCP3008 pin 10 (CS) |
| 11 (GPIO17) | burn | EPS J6 pin 5 (PYRO_FIRE → IRLZ44N gate) |
| CSI | camera | Pi camera ribbon |

MCP3008: pins 16 (VDD) and 15 (VREF) to 3.3 V, pins 14 (AGND) and 9 (DGND) to GND, CH0–CH4 (pins 1–5) to the sun-sensor outputs (+X, −X, +Y, −Y, +Z; change `[sun] channels` if wired differently).

Things to check on the hardware:
- **Sun sensors:** the BPW34 diodes need their MCP6001 amplifiers, which sit on the ADCS board. Either power the ADCS board's 3.3 V (its STM32 is not needed) and take each amplifier output (the nets that go to STM32 PA0–PA4) to the MCP3008, or build the same 680 Ω transimpedance stage next to the MCP3008. Without an amplifier a bare diode reads ~0.
- **TMP102:** it is soldered on the TT&C board, on the TT&C STM32's own I2C (PB6/PB7). To use it, wire that SDA/SCL to the Pi and keep the TT&C STM32 unpowered or in reset (two masters on one bus do not work), or use a separate TMP102 module.
- **One master only:** the Pi's I2C1 is normally the link to ADCS and TT&C. In this mode unplug those links (ADCS J11, TT&C J5).
- **Pull-ups:** the Pi has 1.8 kΩ on pins 3/5, enough with the modules' own.
- **Burn:** the EPS pyro MOSFET switches the nichrome wire from the battery; the J26 PYRO_ARM plug must be fitted. Test with a resistor first.

## Pi setup (once)

1. Pi OS Bookworm. `sudo raspi-config` → Interface Options: enable **I2C**, **SPI**, and the camera if asked. Reboot.
2. Packages: `sudo apt install python3-smbus2 python3-spidev python3-gpiozero rpicam-apps i2c-tools`
3. Name: `sudo hostnamectl set-hostname cubesat` (the laptop then finds it as `cubesat.local`).
4. Wi-Fi, the same network as the laptop (router or phone hotspot): `sudo nmcli dev wifi connect "<SSID>" password "<password>"`. Check with `hostname -I`.
5. Copy this folder: `scp -r "Backup Run" pi@cubesat.local:~/backup_run`
6. Edit `~/backup_run/pi/config.toml`: set `[server] token` (a password), the INA226 shunt, and the sun-sensor channels.
7. Check the wiring: `i2cdetect -y 1` should show 29, 30, 40, 48, 53, 68.
8. Run it by hand: `python3 ~/backup_run/pi/backup_obc.py`. Then, to start at boot:
   ```
   sudo cp ~/backup_run/pi/backup-obc.service /etc/systemd/system/
   sudo systemctl enable --now backup-obc
   journalctl -u backup-obc -f        # its log
   ```

The Pi also logs every reading itself in `/home/pi/backup_data/backup_<date>.jsonl` (photos in `photos/`), so nothing is lost if the Wi-Fi drops.

## Laptop

Join the same Wi-Fi, then:
```
python3 laptop/gs_backup.py --host cubesat.local --token <password>
```
(or the Pi's IP if `.local` does not resolve, common on Windows: `--host 192.168.x.y`; or set `CUBESAT_TOKEN`). Make the terminal at least 80 × 28.

The screen redraws every second; type commands at the `>` line:

| Command | Does |
|---|---|
| `ping` | checks the link and the token |
| `photo` | takes a picture with the Pi camera; saved in `gs_data/photos/` |
| `arm` | asks you to type `PYRO`, then arms the burn for 10 s |
| `fire <ms>` | burns the nichrome wire for `<ms>` (1–2000), within 10 s of `arm` |
| `help`, `quit` | |

Every reading is also saved on the laptop in `gs_data/gs_<date>.jsonl`. `--plain` prints one line per reading instead of the live screen. If the Pi goes quiet, a `NO DATA` warning appears; the program reconnects by itself.

## Deploying the solar panels

1. On the Pi, `config.toml`: `[burn] enabled = true` (and `max_ms`, `min_vbus_mV`), then restart: `sudo systemctl restart backup-obc`.
2. Fit the J26 PYRO_ARM plug. Check the battery reading on the laptop.
3. `arm`, type `PYRO`, then within 10 s `fire 1000` (start short; repeat if the wire has not cut through).
4. The laptop shows `BURNING` and then `safe`. Burns are refused when not armed, longer than `max_ms`, below `min_vbus_mV`, or while one is running. GPIO17 is low at start, after every burn, and when the program stops.
5. Set `enabled = false` again afterwards.

## Troubleshooting

| Symptom | Check |
|---|---|
| A sensor reads `missing` | `i2cdetect -y 1` must show its address; check 3.3 V, GND, SDA/SCL. The error text under the readings says why (no answer, or a wrong chip id). |
| Every I2C sensor missing | I2C not enabled (`sudo raspi-config`), or ADCS / TT&C still connected to pins 3/5 |
| Sun sensors all ~0 | SPI not enabled; MCP3008 VREF not at 3.3 V; amplifiers not powered (see the wiring notes). An absent MCP3008 also reads 0 |
| Laptop: `link: down` | Same Wi-Fi? `ping cubesat.local` (or the IP from `hostname -I`); is `backup-obc` running (`systemctl status backup-obc`)? Port 5005 blocked by a firewall? |
| `wrong token` | `--token` must match `[server] token` in the Pi's `config.toml` |
| `burn disabled in config.toml` | `[burn] enabled = true`, then restart the service |
| `camera failed` | `rpicam-still --list-cameras`; the ribbon cable orientation |
| `NO DATA for N s` | the Pi stopped sending: Wi-Fi dropped or the program stopped; it reconnects by itself |

## Tests (PC, no hardware)

```
cd "Backup Run" && python3 -m pytest -q tests
```
Fake chips at register level for every driver; missing and re-plugged sensors; the burn rules; and the Pi server with the laptop client over a real local TCP connection (token, ping, arm, fire, photo refused without a camera, logs on both sides).
