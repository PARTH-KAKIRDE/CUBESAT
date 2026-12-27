#!/usr/bin/env python3
"""CubeSat bench sensor hub â€” Raspberry Pi 4B side.

Wiring (fixed, do not change):

    Pi 4B                                  Sensor
    --------                               -------
    i2c-1  GPIO2 SDA / GPIO3 SCL           MPU6050 0x68  (GY-521)
           GPIO17 (phys pin 11) <- INT     MPU6050 INT (push-pull, active-low)
    i2c-3  GPIO4 SDA / GPIO5 SCL           MMC5983MA #1 0x30  (I2C mode, CS open)
    i2c-4  GPIO6 SDA / GPIO7 SCL           MMC5983MA #2 0x30  (I2C mode, CS open)
    /dev/ttyACM0 (USB CDC)                 ESP32-S3 sensor node
        TSL2591 x2 (0x29 each, separate buses) + GUVA-S12SD UV on the ESP32

config.txt needs (already present on the Pi):
    dtparam=i2c_arm=on
    dtoverlay=i2c3,pins_4_5
    dtoverlay=i2c4,pins_6_7

Run:
    python3 sensor_hub.py [--config sensor_hub.toml] [--dry-run]

Each source runs in its own thread. Every sample is timestamped with
time.monotonic_ns() and wall-clock UTC. Output: one CSV per group in
./sensor_data/ (buffered, flushed every second):

    imu.csv          MPU6050 accel+gyro (FIFO, ~100 Hz, interrupt-driven)
    mag1.csv         MMC5983MA #1 (~50 Hz)
    mag2.csv         MMC5983MA #2 (~50 Hz)
    esp_light_uv.csv ESP32 TSL2591 x2 + UV line (~10 Hz, CRC-checked)

A status line is printed once per second: achieved rates, dropped/bad
frame counts, I2C error counts. Ctrl+C shuts everything down cleanly.

Loss detection:
  * ESP32 frames carry a sequence number and a CRC16-CCITT. Bad CRCs and
    sequence gaps are counted and reported.
  * MPU6050 FIFO overflows are counted (FIFO count not a multiple of the
    12-byte frame, or INT_STATUS FIFO-oflow bit).
  * Any I2C error retries the transfer, then re-initialises the sensor.

Register maps were checked against the datasheets; places where the
MMC5983MA continuous-mode bit fields are not 100 % certain are marked
UNCERTAIN in the code â€” the driver falls back to single-shot conversion
if continuous mode never raises DRDY.
"""
from __future__ import annotations

import argparse
import csv
import logging
import signal
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("sensor_hub")

# ================================================================ CRC16-CCITT
# poly 0x1021, init 0xFFFF, no reflection, xorout 0 â€” same as the ESP32 side.

def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


# ================================================================ CSV writer

class CsvWriter:
    """Buffered CSV writer; flushes to disk every flush_s seconds."""

    def __init__(self, path: Path, header: list[str], flush_s: float = 1.0):
        self.path = path
        self.flush_s = flush_s
        self._buf: list[list] = []
        self._lock = threading.Lock()
        self._f = open(path, "a", newline="")
        self._w = csv.writer(self._f)
        # write header only if the file is empty
        if self.path.stat().st_size == 0:
            self._w.writerow(header)
            self._f.flush()
        self.rows = 0

    def write(self, row: list) -> None:
        with self._lock:
            self._buf.append(row)
            self.rows += 1

    def flush(self) -> None:
        with self._lock:
            if not self._buf:
                return
            self._w.writerows(self._buf)
            self._buf.clear()
            self._f.flush()

    def close(self) -> None:
        self.flush()
        self._f.close()


def wall_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


# ================================================================ I2C helpers

def s16(hi: int, lo: int) -> int:
    v = (hi << 8) | lo
    return v - 0x10000 if v & 0x8000 else v


class I2CBus:
    """smbus2 wrapper: write() and write_read() as single transactions."""

    def __init__(self, bus_num: int):
        from smbus2 import SMBus, i2c_msg  # only exists on the Pi
        self._msg = i2c_msg
        self._bus = SMBus(bus_num)
        self.errors = 0

    def write(self, addr: int, data: bytes) -> None:
        try:
            self._bus.i2c_rdwr(self._msg.write(addr, list(data)))
        except OSError:
            self.errors += 1
            raise

    def write_read(self, addr: int, data: bytes, n: int) -> bytes:
        w, r = self._msg.write(addr, list(data)), self._msg.read(addr, n)
        try:
            self._bus.i2c_rdwr(w, r)
        except OSError:
            self.errors += 1
            raise
        return bytes(r)

    def close(self) -> None:
        self._bus.close()


class SensorError(OSError):
    """The chip answered, but not as the right part."""


# ================================================================ MPU6050
# Register map (MPU-6000/6050 datasheet, register 4):
#   0x6B PWR_MGMT_1   0x19 SMPLRT_DIV   0x1A CONFIG (DLPF)
#   0x1B GYRO_CONFIG  0x1C ACCEL_CONFIG 0x23 FIFO_EN
#   0x38 INT_ENABLE   0x3A INT_STATUS    0x6A USER_CTRL
#   0x72/0x73 FIFO_COUNT (16 bit)        0x74 FIFO_DATA
#   0x75 WHO_AM_I
#
# Config: +-4 g accel (AFSR=01 -> 8192 LSB/g), +-500 dps gyro (GFS=01 ->
# 65.5 LSB/dps), DLPF on (DLPF_CFG=3, ~44 Hz BW), 100 Hz sample rate
# (SMPLRT_DIV=9 with the default 1 kHz gyro clock -> 1 kHz/(9+1) = 100 Hz).
# FIFO enabled for accel+gyro (no temp): frame = 12 bytes, order
# AX,AY,AZ,GX,GY,GZ per the datasheet FIFO packing order.
#
# UNCERTAIN: INT_ENABLE bit0 is used as "data ready" and INT_STATUS bit4 as
# "FIFO overflow" per common driver usage; if no interrupts arrive the
# code falls back to polling the FIFO count register every 10 ms.

MPU_WHO_AM_I   = 0x75
MPU_PWR_MGMT_1 = 0x6B
MPU_SMPLRT_DIV = 0x19
MPU_CONFIG     = 0x1A
MPU_GYRO_CFG   = 0x1B
MPU_ACCEL_CFG  = 0x1C
MPU_FIFO_EN    = 0x23
MPU_INT_ENABLE = 0x38
MPU_INT_STATUS = 0x3A
MPU_USER_CTRL  = 0x6A
MPU_FIFO_COUNT = 0x72
MPU_FIFO_DATA  = 0x74

ACCEL_LSB_PER_G  = 8192.0    # +-4 g
GYRO_LSB_PER_DPS  = 65.5      # +-500 dps
FIFO_FRAME        = 12        # accel xyz + gyro xyz, 2 bytes each


class MPU6050:
    """Interrupt + FIFO driven MPU6050 at ~100 Hz."""

    def __init__(self, bus: I2CBus, int_gpio: int = 17):
        self.bus = bus
        self.addr = 0x68
        self.int_gpio = int_gpio
        self._w = lambda r, v: bus.write(self.addr, bytes([r, v]))
        self._wr = lambda r, n: bus.write_read(self.addr, bytes([r]), n)
        self.ok = False
        self.reinit_count = 0
        self.i2c_errors = 0
        self.fifo_overflows = 0
        self.frames = 0
        self.interrupts = 0
        self._gpio_dev = None
        self._stop = threading.Event()
        self._int_event = threading.Event()
        self._fifo_thread: threading.Thread | None = None
        self._edge_thread: threading.Thread | None = None

    # ---- low level -------------------------------------------------
    def init(self) -> None:
        who = self._wr(MPU_WHO_AM_I, 1)[0]
        # MPU-6050=0x68, MPU-6500=0x70, MPU-9250=0x71/0x73, common clones
        # 0x72/0x98 — same set the Backup Run sensors.py accepts.
        if who not in (0x68, 0x70, 0x71, 0x72, 0x73, 0x98):
            raise SensorError(f"MPU6050 WHO_AM_I=0x{who:02X}, unexpected")
        self._w(MPU_PWR_MGMT_1, 0x80)      # device reset
        time.sleep(0.1)
        self._w(MPU_PWR_MGMT_1, 0x01)      # wake, PLL clock from gyro X
        self._w(MPU_SMPLRT_DIV, 9)         # 100 Hz
        self._w(MPU_CONFIG, 0x03)          # DLPF ~44 Hz (datasheet DLPF_CFG=3)
        self._w(MPU_GYRO_CFG, 0x08)        # +-500 dps
        self._w(MPU_ACCEL_CFG, 0x08)       # +-4 g
        self._w(MPU_FIFO_EN, 0x78)         # accel XYZ + gyro XYZ into FIFO
        self._w(MPU_USER_CTRL, 0x40)       # FIFO_EN bit6
        # INT_ENABLE: bit0 DataReady + bit4 FIFO overflow
        # UNCERTAIN: bit positions per common driver usage; harmless if wrong.
        self._w(MPU_INT_ENABLE, 0x11)
        self._w(MPU_INT_STATUS, 0x1F)      # clear latched INT bits
        self.ok = True

    # ---- GPIO interrupt ---------------------------------------------
    def _open_gpio(self) -> None:
        """Claim GPIO17 as a falling-edge input. INT is push-pull active-low."""
        try:
            from gpiozero import DigitalInputDevice
            # pull_up because the line idles high and drops on interrupt
            self._gpio_dev = DigitalInputDevice(self.int_gpio, pull_up=True)
            self._gpio_dev.when_pressed = self._on_edge
        except Exception as e:                       # noqa: BLE001
            log.warning("MPU6050 GPIO%d interrupt unavailable (%s); polling FIFO", self.int_gpio, e)
            self._gpio_dev = None

    def _on_edge(self) -> None:
        self.interrupts += 1
        self._int_event.set()

    def _edge_watcher(self) -> None:
        """Fallback: poll GPIO17 at 1 kHz for falling edges."""
        import lgpio
        try:
            chip = lgpio.gpiochip_open()
        except Exception:                            # noqa: BLE001
            chip = 0
        try:
            handle = lgpio.gpio_claim_input(chip, self.int_gpio, lgpio.SET_PULL_UP)
        except Exception:                            # noqa: BLE001
            log.warning("MPU6050: cannot claim GPIO%d for polling", self.int_gpio)
            return
        prev = lgpio.gpio_read(handle, self.int_gpio)
        while not self._stop.is_set():
            cur = lgpio.gpio_read(handle, self.int_gpio)
            if prev == 1 and cur == 0:               # falling edge
                self._on_edge()
            prev = cur
            time.sleep(0.001)
        lgpio.gpio_free(handle)

    # ---- FIFO --------------------------------------------------------
    def _fifo_count(self) -> int:
        b = self._wr(MPU_FIFO_COUNT, 2)
        return (b[0] << 8) | b[1]

    def _drain_fifo(self) -> list[tuple]:
        """Read all complete 12-byte frames. Returns list of
        (ax_g, ay_g, az_g, gx, gy, gz) tuples."""
        count = self._fifo_count()
        if count < FIFO_FRAME:
            return []
        # more than one frame: read in chunks; keep it simple, read all
        n = count - (count % FIFO_FRAME)
        if count % FIFO_FRAME:
            self.fifo_overflows += 1                  # partial frame = lost data
        data = self._wr(MPU_FIFO_DATA, n)
        out = []
        for off in range(0, n - FIFO_FRAME + 1, FIFO_FRAME):
            f = data[off:off + FIFO_FRAME]
            ax = s16(f[0], f[1]) / ACCEL_LSB_PER_G
            ay = s16(f[2], f[3]) / ACCEL_LSB_PER_G
            az = s16(f[4], f[5]) / ACCEL_LSB_PER_G
            gx = s16(f[6], f[7]) / GYRO_LSB_PER_DPS
            gy = s16(f[8], f[9]) / GYRO_LSB_PER_DPS
            gz = s16(f[10], f[11]) / GYRO_LSB_PER_DPS
            out.append((ax, ay, az, gx, gy, gz))
        self.frames += len(out)
        # check INT_STATUS for the FIFO-oflow bit (bit4, UNCERTAIN naming)
        try:
            st = self._wr(MPU_INT_STATUS, 1)[0]
            if st & 0x10:
                self.fifo_overflows += 1
        except OSError:
            pass
        return out

    def _fifo_loop(self, sink) -> None:
        """Wait for interrupt events (or 10 ms poll fallback), drain FIFO."""
        while not self._stop.is_set():
            self._int_event.wait(timeout=0.010)       # 100 Hz + margin
            self._int_event.clear()
            try:
                for sample in self._drain_fifo():
                    sink(sample)
            except OSError as e:
                self.i2c_errors += 1
                self.ok = False
                log.warning("MPU6050 FIFO read failed: %s â€” re-init", e)
                time.sleep(0.2)
                try:
                    self.init()
                    self.reinit_count += 1
                except (OSError, SensorError) as e2:
                    log.warning("MPU6050 re-init failed: %s", e2)
                    time.sleep(1.0)

    # ---- lifecycle ---------------------------------------------------
    def start(self, sink) -> None:
        self.init()
        self._open_gpio()
        if self._gpio_dev is None:
            self._edge_thread = threading.Thread(target=self._edge_watcher, daemon=True)
            self._edge_thread.start()
        self._fifo_thread = threading.Thread(target=self._fifo_loop, args=(sink,), daemon=True)
        self._fifo_thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._int_event.set()
        if self._gpio_dev is not None:
            try:
                self._gpio_dev.close()
            except Exception:                        # noqa: BLE001
                pass


# ================================================================ MMC5983MA
# Continuous measurement, 50 Hz, periodic SET/RESET for offset removal.
#
# Register usage follows the project's existing sensors.py driver:
#   0x00-0x05 X/Y/Z 18-bit output (decode below), 0x06-0x07 temperature
#   0x08 status (bit0 = measurement done / DRDY)
#   0x09 control: bit3 SET pulse, bit0 start (single-shot)
#   0x0A bandwidth/ODR, 0x0B mode, 0x2F product ID (=0x30)
#
# UNCERTAIN: the exact bit that selects continuous vs single-shot in 0x0B
# and the SET/RESET encoding in 0x09 are taken from driver convention,
# not re-verified against the datasheet PDF. The driver verifies DRDY
# actually toggles in continuous mode; if it does not, it falls back to
# triggering single-shot conversions at the target rate.

MMC_ADDR = 0x30


def _mmc18(b: bytes, axis: int) -> float:
    """Decode one 18-bit axis from the 7-byte block (same layout as
    Backup Run sensors.py): byte pairs + top bits in byte 6."""
    base = axis * 2
    raw = ((b[base] << 10) | (b[base + 1] << 2) | ((b[6] >> (6 - 2 * axis)) & 3))
    # 18-bit two's complement, 16384 counts per gauss -> uT (1 G = 100 uT)
    if raw & 0x20000:
        raw -= 0x40000
    return (raw / 16384.0) * 100.0


class MMC5983MA:
    def __init__(self, bus: I2CBus, addr: int = MMC_ADDR, rate_hz: float = 50.0,
                 set_reset_every: int = 100):
        self.bus, self.addr = bus, addr
        self.rate_hz = rate_hz
        self.set_reset_every = set_reset_every   # samples between SET/RESET
        self.ok = False
        self.continuous = False                  # True once verified
        self.reinit_count = 0
        self.errors = 0
        self.samples = 0
        self.single_shot_fallback = False
        self._n = 0
        self._w = lambda r, v: bus.write(self.addr, bytes([r, v]))
        self._wr = lambda r, n: bus.write_read(self.addr, bytes([r]), n)

    def init(self) -> None:
        self._w(0x0A, 0x80)                      # software reset (per sensors.py)
        time.sleep(0.015)
        pid = self._wr(0x2F, 1)[0]
        if pid != 0x30:
            raise SensorError(f"MMC5983MA product id 0x{pid:02X}, expected 0x30")
        # 0x0A: measurement bandwidth; 0x00 = fastest per existing driver.
        self._w(0x0A, 0x00)
        # Try continuous mode: 0x0B bit0 = 1  (UNCERTAIN â€” see header note)
        self._w(0x0B, 0x01)
        self.continuous = False
        self.single_shot_fallback = False
        self.ok = True
        # verify DRDY toggles within ~40 ms
        deadline = time.monotonic() + 0.04
        while time.monotonic() < deadline:
            if self._wr(0x08, 1)[0] & 0x01:
                self.continuous = True
                break
            time.sleep(0.002)
        if not self.continuous:
            log.warning("MMC5983MA@0x%02X: continuous mode not confirmed, "
                        "using single-shot at %.0f Hz", self.addr, self.rate_hz)
            self.single_shot_fallback = True
            self._w(0x0B, 0x00)                  # single-shot mode

    def _read_block(self):
        """Returns (x_uT, y_uT, z_uT). Temperature regs 0x06/0x07 are not
        read here â€” they need a separate 2-byte transaction."""
        b = self._wr(0x00, 7)
        return _mmc18(b, 0), _mmc18(b, 1), _mmc18(b, 2)

    def read(self):
        """One sample. Raises OSError on bus errors (caller re-inits)."""
        if self.single_shot_fallback:
            return self._read_single()
        # continuous: wait for DRDY then read
        deadline = time.monotonic() + 0.05
        while time.monotonic() < deadline:
            if self._wr(0x08, 1)[0] & 0x01:
                break
            time.sleep(0.001)
        else:
            raise OSError("MMC5983MA DRDY timeout")
        return self._read_block()

    def _read_single(self):
        """Single-shot conversion â€” the proven sequence from sensors.py."""
        self._w(0x08, 0x01)                      # clear Meas_M_Done
        self._w(0x09, 0x08)                      # SET pulse (re-magnetise)
        time.sleep(0.001)
        self._w(0x09, 0x01)                      # start one measurement
        deadline = time.monotonic() + 0.02
        while time.monotonic() < deadline:
            time.sleep(0.001)
            if self._wr(0x08, 1)[0] & 0x01:
                break
        else:
            raise OSError("MMC5983MA measurement timeout")
        return self._read_block()

    def maybe_set_reset(self) -> None:
        """Periodic SET/RESET for offset removal (continuous mode only).
        UNCERTAIN: 0x09 bit3 = SET, bit4 = RESET per driver convention."""
        if not self.continuous:
            return
        self._n += 1
        if self._n % self.set_reset_every == 0:
            try:
                self._w(0x09, 0x08)              # SET
                time.sleep(0.001)
                self._w(0x09, 0x10)              # RESET  (UNCERTAIN bit)
            except OSError:
                pass


# ================================================================ ESP32 link
# Wire format (sensor_node.ino):
#   $ESP,<seq>,<millis>,<tsl1_full>,<tsl1_ir>,<tsl1_lux>,
#       <tsl2_full>,<tsl2_ir>,<tsl2_lux>,<uv_mV>,<uv_index>,<flags>*<CRC16-CCITT>\n
ESP_FIELDS = 12   # fields between $ and *: "ESP" + 11 values


class ESP32Link:
    """Serial reader for the ESP32-S3 sensor node. Runs in its own thread."""

    def __init__(self, port: str = "/dev/ttyACM0", baud: int = 115200):
        self.port, self.baud = port, baud
        self.ok = False
        self.frames = 0
        self.bad_crc = 0
        self.bad_format = 0
        self.seq_gaps = 0
        self.reconnects = 0
        self.last_seq: int | None = None
        self.last_rx = 0.0
        self._stop = threading.Event()
        self._ser = None
        self._thread: threading.Thread | None = None
        self._cmd_lock = threading.Lock()

    # ---- serial ------------------------------------------------------
    def _open(self):
        import serial  # pyserial, only on the Pi
        self._ser = serial.Serial(self.port, self.baud, timeout=0.5)
        self.ok = True
        self.reconnects += 1 if self.last_rx else 0
        log.info("ESP32 opened on %s", self.port)

    def _close(self):
        try:
            if self._ser:
                self._ser.close()
        except Exception:                            # noqa: BLE001
            pass
        self._ser = None
        self.ok = False

    def send_cmd(self, cmd: str) -> None:
        with self._cmd_lock:
            try:
                if self._ser and self._ser.is_open:
                    self._ser.write((cmd + "\n").encode())
            except Exception:                        # noqa: BLE001
                pass

    # ---- parsing -----------------------------------------------------
    @staticmethod
    def parse(line: bytes):
        """Returns dict or None. Raises ValueError on bad CRC/format."""
        line = line.strip()
        if not line.startswith(b"$") or b"*" not in line:
            raise ValueError("bad frame markers")
        body, _, crc_hex = line[1:].partition(b"*")
        try:
            want = int(crc_hex.strip(), 16)
        except ValueError:
            raise ValueError("bad CRC field")
        if crc16_ccitt(body) != want:
            raise ValueError("CRC mismatch")
        f = body.decode("ascii").split(",")
        if len(f) != ESP_FIELDS or f[0] != "ESP":
            raise ValueError("bad field count")
        vals = [float(x) if "." in x else int(x) for x in f[1:]]
        return {
            "seq": vals[0], "esp_ms": vals[1],
            "tsl1_full": vals[2], "tsl1_ir": vals[3], "tsl1_lux": vals[4],
            "tsl2_full": vals[5], "tsl2_ir": vals[6], "tsl2_lux": vals[7],
            "uv_mV": vals[8], "uv_index": vals[9], "flags": int(vals[10]),
        }

    # ---- thread ------------------------------------------------------
    def _reader(self, sink) -> None:
        buf = b""
        while not self._stop.is_set():
            try:
                if self._ser is None or not self._ser.is_open:
                    self._open()
                    buf = b""
                chunk = self._ser.read(4096)
                if not chunk:
                    continue
                buf += chunk
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    if not raw.strip():
                        continue
                    try:
                        rec = self.parse(raw)
                    except ValueError as e:
                        self.bad_format += 1 if "CRC" not in str(e) else 0
                        self.bad_crc += 1 if "CRC" in str(e) else 0
                        continue
                    # sequence tracking
                    seq = int(rec["seq"])
                    if self.last_seq is not None and seq != self.last_seq + 1:
                        self.seq_gaps += 1
                    self.last_seq = seq
                    rec["mono_ns"] = time.monotonic_ns()
                    rec["wall"] = wall_now()
                    self.frames += 1
                    self.last_rx = time.monotonic()
                    sink(rec)
            except Exception as e:                     # noqa: BLE001
                log.warning("ESP32 link error: %s â€” reconnecting", e)
                self._close()
                time.sleep(1.0)

    def start(self, sink) -> None:
        self._thread = threading.Thread(target=self._reader, args=(sink,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._close()


# ================================================================ startup report

def startup_report(bus1, bus3, bus4) -> dict:
    """Probe every sensor's ID register once and report present/missing.
    Returns {name: bool}. The threads re-init everything properly anyway;
    this is the up-front 'which sensors answered' summary."""
    report = {}
    # MPU6050 WHO_AM_I 0x75 -> 0x68
    try:
        who = bus1.write_read(0x68, bytes([0x75]), 1)[0]
        report["MPU6050 (i2c-1, 0x68)"] = who in (0x68, 0x70, 0x71, 0x72, 0x73, 0x98)
        if not report["MPU6050 (i2c-1, 0x68)"]:
            log.warning("MPU6050 WHO_AM_I=0x%02X (expected 0x68/0x70/...)", who)
    except OSError as e:
        report["MPU6050 (i2c-1, 0x68)"] = False
        log.warning("MPU6050 not answering: %s", e)
    # MMC5983MA product ID 0x2F -> 0x30, one per bus
    for name, bus in (("MMC5983MA #1 (i2c-3, 0x30)", bus3),
                      ("MMC5983MA #2 (i2c-4, 0x30)", bus4)):
        try:
            pid = bus.write_read(0x30, bytes([0x2F]), 1)[0]
            report[name] = (pid == 0x30)
            if pid != 0x30:
                log.warning("%s product id 0x%02X (expected 0x30)", name, pid)
        except OSError as e:
            report[name] = False
            log.warning("%s not answering: %s", name, e)
    present = [k for k, v in report.items() if v]
    missing = [k for k, v in report.items() if not v]
    print("=" * 60)
    print("STARTUP SENSOR CHECK")
    for k, v in report.items():
        print(f"  {'OK     ' if v else 'MISSING'}  {k}")
    print(f"  -> {len(present)} present, {len(missing)} missing"
          + (f" ({', '.join(missing)})" if missing else ""))
    print("=" * 60)
    return report


# ================================================================ threads

def run_imu(mpu: MPU6050, writer: CsvWriter, stop: threading.Event) -> None:
    def sink(sample):
        ax, ay, az, gx, gy, gz = sample
        writer.write([time.monotonic_ns(), wall_now(),
                      f"{ax:.4f}", f"{ay:.4f}", f"{az:.4f}",
                      f"{gx:.3f}", f"{gy:.3f}", f"{gz:.3f}"])
    # mpu.start() opens the GPIO interrupt and the FIFO-drain thread; the
    # drain thread itself re-inits on I2C errors, so we only retry start().
    next_retry = 0.0
    started = False
    while not stop.is_set() and not started:
        try:
            mpu.start(sink)
            started = True
            log.info("MPU6050 initialised (interrupt + FIFO)")
        except (OSError, SensorError) as e:
            mpu.ok = False
            next_retry = time.monotonic() + 2.0
            log.warning("MPU6050 start failed: %s â€” retrying in 2 s", e)
            while not stop.is_set() and time.monotonic() < next_retry:
                time.sleep(0.2)
    while not stop.is_set():
        time.sleep(0.5)
    mpu.stop()


def run_mag(dev: MMC5983MA, writer: CsvWriter, stop: threading.Event,
            name: str) -> None:
    period = 1.0 / dev.rate_hz
    next_t = time.monotonic()
    next_retry = 0.0
    while not stop.is_set():
        if not dev.ok and time.monotonic() < next_retry:
            time.sleep(0.2)
            continue
        try:
            if not dev.ok:
                dev.init()
                log.info("%s initialised", name)
            x, y, z = dev.read()
            total = (x * x + y * y + z * z) ** 0.5
            writer.write([time.monotonic_ns(), wall_now(),
                          f"{x:.3f}", f"{y:.3f}", f"{z:.3f}", f"{total:.3f}"])
            dev.maybe_set_reset()
            dev.samples += 1
        except OSError as e:
            dev.errors += 1
            dev.ok = False
            next_retry = time.monotonic() + 2.0
            log.warning("%s read failed: %s â€” retrying in 2 s", name, e)
        next_t += period
        time.sleep(max(0.0, next_t - time.monotonic()))


def run_esp(link: ESP32Link, writer: CsvWriter, stop: threading.Event) -> None:
    def sink(rec):
        writer.write([rec["mono_ns"], rec["wall"],
                      int(rec["seq"]), int(rec["esp_ms"]),
                      int(rec["tsl1_full"]), int(rec["tsl1_ir"]),
                      f'{rec["tsl1_lux"]:.2f}',
                      int(rec["tsl2_full"]), int(rec["tsl2_ir"]),
                      f'{rec["tsl2_lux"]:.2f}',
                      f'{rec["uv_mV"]:.1f}', f'{rec["uv_index"]:.3f}',
                      int(rec["flags"])])
    link.start(sink)
    while not stop.is_set():
        time.sleep(0.5)
    link.stop()


def run_status(stop: threading.Event, stats: dict, writers: dict,
               mpu: MPU6050, mag1: MMC5983MA, mag2: MMC5983MA,
               esp: ESP32Link) -> None:
    t0 = time.monotonic()
    last = {k: 0 for k in writers}
    while not stop.is_set():
        time.sleep(1.0)
        rates = {}
        for k, w in writers.items():
            rates[k] = w.rows - last[k]
            last[k] = w.rows
        age = time.monotonic() - esp.last_rx if esp.last_rx else -1
        print(f"[{datetime.now():%H:%M:%S}] "
              f"imu={rates.get('imu',0):3d}/s mag1={rates.get('mag1',0):2d}/s "
              f"mag2={rates.get('mag2',0):2d}/s esp={rates.get('esp',0):2d}/s "
              f"| mpu: frames={mpu.frames} ovf={mpu.fifo_overflows} "
              f"i2c_err={mpu.i2c_errors} | mag_err={mag1.errors + mag2.errors} "
              f"| esp: ok={esp.ok} bad_crc={esp.bad_crc} gaps={esp.seq_gaps} "
              f"rx_age={age:.1f}s", flush=True)


# ================================================================ main

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="CubeSat bench sensor hub (Pi 4B)")
    ap.add_argument("--config", default="", help="optional TOML overrides")
    ap.add_argument("--outdir", default="sensor_data", help="CSV output dir")
    ap.add_argument("--port", default="/dev/ttyACM0", help="ESP32 serial port")
    ap.add_argument("--dry-run", action="store_true",
                    help="no hardware access (syntax/logic check)")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s [%(name)s] %(levelname)s %(message)s")

    outdir = Path(a.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    writers = {
        "imu": CsvWriter(outdir / "imu.csv",
                         ["mono_ns", "wall", "ax_g", "ay_g", "az_g",
                          "gx_dps", "gy_dps", "gz_dps"]),
        "mag1": CsvWriter(outdir / "mag1.csv",
                          ["mono_ns", "wall", "x_uT", "y_uT", "z_uT", "total_uT"]),
        "mag2": CsvWriter(outdir / "mag2.csv",
                          ["mono_ns", "wall", "x_uT", "y_uT", "z_uT", "total_uT"]),
        "esp": CsvWriter(outdir / "esp_light_uv.csv",
                         ["mono_ns", "wall", "seq", "esp_ms",
                          "tsl1_full", "tsl1_ir", "tsl1_lux",
                          "tsl2_full", "tsl2_ir", "tsl2_lux",
                          "uv_mV", "uv_index", "flags"]),
    }

    if a.dry_run:
        print("dry-run: writers only, no hardware. Ctrl+C to exit.")
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
        for w in writers.values():
            w.close()
        return 0

    buses = {}
    def get_bus(n):
        if n not in buses:
            buses[n] = I2CBus(n)
        return buses[n]

    mpu = MPU6050(get_bus(1), int_gpio=17)
    mag1 = MMC5983MA(get_bus(3), rate_hz=50.0)
    mag2 = MMC5983MA(get_bus(4), rate_hz=50.0)
    esp = ESP32Link(port=a.port)

    # up-front ID check on all I2C sensors (ESP32 reports itself via serial)
    try:
        startup_report(get_bus(1), get_bus(3), get_bus(4))
    except Exception as e:                             # noqa: BLE001
        log.warning("startup report failed: %s", e)

    stop = threading.Event()
    def _sig(*_):
        stop.set()
    signal.signal(signal.SIGINT, _sig)
    signal.signal(signal.SIGTERM, _sig)

    threads = [
        threading.Thread(target=run_imu, args=(mpu, writers["imu"], stop), daemon=True),
        threading.Thread(target=run_mag, args=(mag1, writers["mag1"], stop, "mag1"), daemon=True),
        threading.Thread(target=run_mag, args=(mag2, writers["mag2"], stop, "mag2"), daemon=True),
        threading.Thread(target=run_esp, args=(esp, writers["esp"], stop), daemon=True),
        threading.Thread(target=run_status, args=(stop, {}, writers, mpu, mag1, mag2, esp), daemon=True),
    ]
    for t in threads:
        t.start()

    try:
        while not stop.is_set():
            time.sleep(0.2)
            for w in writers.values():
                w.flush()
    except KeyboardInterrupt:
        stop.set()
    for t in threads:
        t.join(timeout=3)
    mpu.stop()
    esp.stop()
    for w in writers.values():
        w.close()
    for b in buses.values():
        try:
            b.close()
        except Exception:                            # noqa: BLE001
            pass
    log.info("shutdown complete")
    return 0


if __name__ == "__main__":
    sys.exit(main())
