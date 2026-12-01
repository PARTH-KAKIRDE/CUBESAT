# Ground station (ICD v0.9, GL_VERSION 4)

A laptop plus a USB LoRa radio. The radio is a **LilyGO LoRa32 (T3, 433 MHz, SX1278)**, the same chip as TT&C, running `lilygo_bridge/` over USB serial. The radio hardware is not final yet: only `SerialRadio` in `gs.py` and the sketch depend on it, and everything else can be tried now with `--sim`.

```
python3 OBC/scripts/keygen.py                        # once: ~/.cubesat/ground_key and ttc_key
pip install pyserial                                 # for --port

python3 ground/gs.py --sim cmd obc hk                # the simulated satellite, no hardware
python3 ground/gs.py --port /dev/ttyUSB0 listen      # beacons, EVENTs, everything
python3 ground/gs.py --port /dev/ttyUSB0 cmd obc hk
python3 ground/gs.py --port /dev/ttyUSB0 ecmd ttc ping
python3 ground/gs.py --port /dev/ttyUSB0 get-file 0 --thumb -o thumb.jpg
python3 ground/gs.py --port /dev/ttyUSB0 shell       # stay connected: type commands, nothing missed in between
python3 ground/gs.py --port /dev/ttyUSB0 watch       # live screen over LoRa: beacons + telemetry in turn
python3 ground/live_view.py wifi --host cubesat.local   # live screen over Wi-Fi: every reading, every second
python3 ground/gs.py verbs                           # every command and its arguments
```

`--sim-obc-hung` runs the simulation with the OBC stopped (emergency commands only). In `--sim` the satellite also has one stand-in image for `get-file`.

## Files

| File | What |
|---|---|
| `gs.py` | The tool. It uses the OBC's own packet code (`OBC/comms/ground.py`), file receiver (`OBC/comms/arq.py`) and telemetry decoders (`OBC/comms/slaves.py`), and the ICD constants (`icd_defs`), so it can't drift from the satellite. |
| `live_view.py` | The live screen (OBC, ADCS, TT&C, EPS, payload, with the age of each part), fed over Wi-Fi (`wifi`) or by `gs.py watch` over LoRa |
| `lilygo_bridge/lilygo_bridge.ino` | LilyGO firmware (Arduino IDE, RadioLib 6.x/7.x). `TX <hex>` / `CFG ...` in, `RX <rssi> <snr> <freq_err> <hex>` out. |

## Live screen: two ways

| | Over Wi-Fi: `live_view.py wifi` | Over LoRa: `gs.py watch` |
|---|---|---|
| Needs | Pi and laptop on the same Wi-Fi network; `[wifi] enabled = true` in the Pi's `obc.toml` | the LilyGO bridge and the radio link |
| Updates | every reading, every second (the OBC's whole telemetry record) | beacons (every 30 s) plus one telemetry page per `--period` (default 10 s), in turn: EPS state, ADCS sensors, control, sun, TT&C radio, sun raw. Each part is refreshed about once a minute |
| Airtime | none | about 6 % of the satellite's time on air at the default period, inside the licence-free 10 % (`--period` is never below 5 s) |
| Commands | none (read-only); use `gs.py` | none while watching; stop it (Ctrl+C) and use `cmd` |

Both show OBC, ADCS, TT&C, EPS and payload with how long ago each part was updated, and log what they get to `live_data/live_<date>.jsonl`. `--plain` prints lines instead of the live screen. Try them on a PC: `gs.py --sim watch`, and `python3 -m OBC --sim --config <a copy of obc.toml with [wifi] enabled> run` with `live_view.py wifi --host 127.0.0.1`.

## How it works

- **Radio settings** come from the ICD (`TTC_*_DEFAULT`) and are sent to the bridge on connect: transmit 433.800 MHz (the satellite's uplink), receive 433.300 MHz, SF9, 125 kHz, CR 4/8, sync 0x12, 10 dBm. The bridge retunes for every packet it sends. It refuses more than `MAX_POWER_DBM` (10 dBm, the licence-free 10 mW ERP); `--power` sets less.
- **Keys and counters** are in `~/.cubesat`. `ground_key` signs OBC commands and `ttc_key` signs emergency commands. Each key has its own counter (`ground_counter`, `ttc_counter`), written with fsync before the packet goes out: `max(last + 1, unix time)`, so keep the laptop clock right.
- **Commands** are sent up to 3 times, each time the same packet, so the OBC answers a repeat from its ACK cache instead of running the command again. The tool waits 15 s for each try, because the answer goes TT&C → OBC (1 s poll) → TT&C, and can queue behind a file burst. An answer only counts if SEQ, target and command all match. Long answers wait for all their TLM parts. If one is missing, the tool says the answer is incomplete instead of printing part of it.
- **Emergency commands** are repeated every 2 s, up to 10 times, until the ACK comes back. The ICD asks for about every 100 ms, but the ground is half duplex too. A 2 s window still hears the ACK behind one 200-byte FILE block (1.6 s) that TT&C may be in the middle of sending. When the ACK says the result follows, the tool waits for the EVENT. The bench TT&C takes `ecmd ttc ping|reset|radio_defaults|events` only (no emergency lines, burn or radio silence). After `ecmd ttc radio_defaults`, the bridge goes back to the defaults too, because the EVENT comes on them.
- **File download** (Selective Repeat):
  - FILE_START, then collect blocks until 6 s pass with no block (the burst is over).
  - Then FILE_ACK, a fresh command every round, never a repeat.
  - The final FILE_ACK closes the transfer, and the CRC-32 is checked.
  - After 5 rounds with no progress, the tool gives up with FILE_ABORT.
- **Log:** every packet in and out goes to `~/.cubesat/gs_log.jsonl`, with time, RSSI, SNR and frequency error.

## Before trusting it on the air

- Flash the sketch. `listen` on the bench with the `ttc` build and a dummy load: a `BEACON_TTC` arrives about 5 s after TT&C boots (BRINGUP.md section 3).
- The sketch hasn't been compiled here (no Arduino toolchain). The first build may need small fixes for your RadioLib version.
- Check that the board's own transmissions don't show up as `RX` after each `TX`. The sketch clears the receive flag after each transmit for exactly this reason.
- Frequency error (`freq_err_hz` in the log): it should stay well under ±20 kHz at 125 kHz bandwidth. A large steady offset means the LilyGO crystal is off.
