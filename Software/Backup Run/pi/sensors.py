"""Sensor drivers for the backup run: every sensor wired straight to the Pi 4B.

I2C (Pi i2c-1, pins 3 SDA / 5 SCL):
    MPU-6050   0x68  gyro, accelerometer, die temperature   (ADCS module, J12)
    MMC5983MA  0x30  magnetic field                         (ADCS module, J10)
    TMP102     0x48  temperature                            (TT&C board, or a module)
    INA226     0x40  battery voltage, load current          (EPS J11 module)
    TSL2591    0x29  visible / IR light, lux                (payload)
    LTR390     0x53  UV count, UV index                     (payload)
SPI (Pi SPI0, CE0):
    MCP3008          the five sun sensors (BPW34 + MCP6001 amplifier outputs)

Every driver has init() and read(). read() returns a dict, or raises OSError when
the chip does not answer; the caller (backup_obc.py) marks it missing and retries.
The register sequences are the ones the ADCS / EPS / payload code uses.
"""
from __future__ import annotations

import time


class SensorError(OSError):
    """The chip answered, but not as the right part."""


def s16(hi: int, lo: int) -> int:
    v = (hi << 8) | lo
    return v - 0x10000 if v & 0x8000 else v


# ---------------------------------------------------------------- buses

class I2CBus:
    """smbus2 wrapper: write(addr, bytes) and write_read(addr, bytes, n) as one transaction."""

    def __init__(self, bus_num: int):
        from smbus2 import SMBus, i2c_msg  # only on the Pi
        self._msg = i2c_msg
        self._bus = SMBus(bus_num)

    def write(self, addr: int, data: bytes) -> None:
        self._bus.i2c_rdwr(self._msg.write(addr, list(data)))

    def write_read(self, addr: int, data: bytes, n: int) -> bytes:
        w, r = self._msg.write(addr, list(data)), self._msg.read(addr, n)
        self._bus.i2c_rdwr(w, r)
        return bytes(r)

    def close(self) -> None:
        self._bus.close()


class SPIBus:
    """spidev wrapper for the MCP3008."""

    def __init__(self, bus: int, device: int, hz: int = 1_000_000):
        import spidev  # only on the Pi
        self._spi = spidev.SpiDev()
        self._spi.open(bus, device)
        self._spi.max_speed_hz = hz
        self._spi.mode = 0

    def xfer(self, data: list) -> list:
        return self._spi.xfer2(list(data))

    def close(self) -> None:
        self._spi.close()


# ---------------------------------------------------------------- I2C sensors

class MPU6050:
    """Gyro +-500 dps (65.5 LSB/dps), accelerometer +-2 g (16384 LSB/g)."""
    ADDR = 0x68
    IDS = (0x68, 0x70, 0x72, 0x98)          # MPU-6050, MPU-6500 die, clones (as on ADCS)

    def __init__(self, bus, addr: int = ADDR):
        self.bus, self.addr = bus, addr

    def _w(self, reg: int, val: int) -> None:
        self.bus.write(self.addr, bytes([reg, val]))

    def init(self) -> None:
        who = self.bus.write_read(self.addr, bytes([0x75]), 1)[0]
        if who not in self.IDS:
            raise SensorError(f"MPU-6050 bad WHO_AM_I 0x{who:02X}")
        self.who = who
        self._w(0x6B, 0x80)                  # device reset
        time.sleep(0.1)
        self._w(0x6B, 0x01)                  # wake, PLL on gyro X
        self._w(0x19, 9)                     # 100 Hz sample rate
        self._w(0x1A, 3)                     # DLPF 44 Hz
        self._w(0x1B, 0x08)                  # gyro +-500 dps
        self._w(0x1C, 0x00)                  # accel +-2 g

    def read(self) -> dict:
        b = self.bus.write_read(self.addr, bytes([0x3B]), 14)
        acc = [s16(b[2 * i], b[2 * i + 1]) / 16384.0 for i in range(3)]
        temp = s16(b[6], b[7]) / 340.0 + 36.53
        gyro = [s16(b[8 + 2 * i], b[9 + 2 * i]) / 65.5 for i in range(3)]
        return {"gyro_dps": [round(g, 2) for g in gyro], "accel_g": [round(a, 3) for a in acc],
                "temp_C": round(temp, 1)}


class MMC5983MA:
    """Single-shot measurement after a SET pulse; 18 bit, 16384 counts per gauss."""
    ADDR = 0x30

    def __init__(self, bus, addr: int = ADDR):
        self.bus, self.addr = bus, addr

    def _w(self, reg: int, val: int) -> None:
        self.bus.write(self.addr, bytes([reg, val]))

    def init(self) -> None:
        self._w(0x0A, 0x80)                  # software reset
        time.sleep(0.015)
        pid = self.bus.write_read(self.addr, bytes([0x2F]), 1)[0]
        if pid != 0x30:
            raise SensorError(f"MMC5983MA bad product id 0x{pid:02X}")
        self._w(0x0A, 0x00)                  # 100 Hz bandwidth (8 ms measurement)
        self._w(0x0B, 0x00)                  # single-shot

    def read(self) -> dict:
        self._w(0x08, 0x01)                  # clear Meas_M_Done
        self._w(0x09, 0x08)                  # SET pulse (re-magnetise)
        time.sleep(0.001)
        self._w(0x09, 0x01)                  # start one measurement
        for _ in range(20):                  # up to ~20 ms
            time.sleep(0.001)
            if self.bus.write_read(self.addr, bytes([0x08]), 1)[0] & 0x01:
                break
        else:
            raise OSError("MMC5983MA measurement timeout")
        b = self.bus.write_read(self.addr, bytes([0x00]), 7)
        raw = [(b[0] << 10) | (b[1] << 2) | ((b[6] >> 6) & 3),
               (b[2] << 10) | (b[3] << 2) | ((b[6] >> 4) & 3),
               (b[4] << 10) | (b[5] << 2) | ((b[6] >> 2) & 3)]
        ut = [(r - 131072) / 16384.0 * 100.0 for r in raw]   # 1 gauss = 100 uT
        return {"field_uT": [round(x, 2) for x in ut],
                "total_uT": round(sum(x * x for x in ut) ** 0.5, 2)}


class TMP102:
    ADDR = 0x48

    def __init__(self, bus, addr: int = ADDR):
        self.bus, self.addr = bus, addr

    def init(self) -> None:
        self.bus.write_read(self.addr, bytes([0x01]), 2)   # config register: it answers

    def read(self) -> dict:
        b = self.bus.write_read(self.addr, bytes([0x00]), 2)
        raw = s16(b[0], b[1]) >> 4                         # 12 bit, 0.0625 degC
        return {"temp_C": round(raw * 0.0625, 2)}


class INA226:
    """Bus voltage and load current. Current from the shunt register (I = V / R)."""
    ADDR = 0x40
    CONFIG = 0x4000 | (0b011 << 9) | (0b100 << 6) | (0b100 << 3) | 0b111   # 64 avg, continuous

    def __init__(self, bus, addr: int = ADDR, shunt_ohm: float = 0.1, max_current_a: float = 0.8):
        self.bus, self.addr, self.shunt = bus, addr, shunt_ohm
        self.cal = round(0.00512 / ((max_current_a / 32768.0) * shunt_ohm))

    def _rd(self, reg: int) -> int:
        b = self.bus.write_read(self.addr, bytes([reg]), 2)
        return (b[0] << 8) | b[1]

    def _wr(self, reg: int, val: int) -> None:
        self.bus.write(self.addr, bytes([reg, val >> 8, val & 0xFF]))

    def init(self) -> None:
        if self._rd(0xFE) != 0x5449 or self._rd(0xFF) != 0x2260:
            raise SensorError("INA226 bad manufacturer / die id")
        self._wr(0x00, self.CONFIG)
        self._wr(0x05, self.cal)

    def read(self) -> dict:
        shunt = self._rd(0x01)
        shunt = shunt - 0x10000 if shunt & 0x8000 else shunt
        vbus_mv = self._rd(0x02) * 1.25
        cur_ma = shunt * 2.5e-6 / self.shunt * 1000.0
        return {"vbus_mV": round(vbus_mv, 1), "current_mA": round(cur_ma, 1),
                "power_mW": round(vbus_mv * abs(cur_ma) / 1000.0, 1), "clipped": abs(shunt) >= 32700}


class TSL2591:
    ADDR = 0x29
    CMD = 0xA0
    GAINS = {"low": (0x00, 1.0), "med": (0x10, 25.0), "high": (0x20, 428.0), "max": (0x30, 9876.0)}

    def __init__(self, bus, addr: int = ADDR, gain: str = "low", integration_ms: int = 100):
        if gain not in self.GAINS or integration_ms not in (100, 200, 300, 400, 500, 600):
            raise ValueError("TSL2591: gain low|med|high|max, integration_ms 100..600 in steps of 100")
        self.bus, self.addr, self.gain, self.atime = bus, addr, gain, integration_ms
        self.gain_bits, self.again = self.GAINS[gain]
        self.max_count = 36863 if integration_ms == 100 else 65535

    def _reg(self, reg: int, n: int) -> bytes:
        return self.bus.write_read(self.addr, bytes([self.CMD | reg]), n)

    def init(self) -> None:
        if self._reg(0x12, 1)[0] != 0x50:
            raise SensorError("TSL2591 bad id")
        self.bus.write(self.addr, bytes([self.CMD | 0x01, self.gain_bits | (self.atime // 100 - 1)]))
        self.bus.write(self.addr, bytes([self.CMD | 0x00, 0x03]))   # power on, ALS on

    def read(self) -> dict:
        if not self._reg(0x13, 1)[0] & 0x01:
            return {"status": "NOT_READY"}
        b = self._reg(0x14, 4)                                      # full + IR in one transaction
        full, ir = b[0] | (b[1] << 8), b[2] | (b[3] << 8)
        sat = full >= self.max_count or ir >= self.max_count
        lux = None
        if not sat:
            cpl = self.atime * self.again / 408.0
            lux = round(max(0.0, (full - 1.64 * ir) / cpl, (0.59 * full - 0.86 * ir) / cpl), 2) if full else 0.0
        return {"status": "SATURATED" if sat else "OK", "full": full, "ir": ir, "lux": lux}


class LTR390:
    """UV mode. UV index from 2300 counts/UVI at gain 18, 20 bit (datasheet; check it)."""
    ADDR = 0x53
    GAIN_CODES = {1: 0, 3: 1, 6: 2, 9: 3, 18: 4}
    RES_CODES = {20: (0, 400.0), 19: (1, 200.0), 18: (2, 100.0), 17: (3, 50.0), 16: (4, 25.0), 13: (5, 12.5)}
    RATE_CODES = [(25, 0), (50, 1), (100, 2), (200, 3), (500, 4), (1000, 5), (2000, 6)]

    def __init__(self, bus, addr: int = ADDR, gain: int = 18, resolution_bits: int = 20,
                 counts_per_uvi: float = 2300.0, window_factor: float = 1.0):
        if gain not in self.GAIN_CODES or resolution_bits not in self.RES_CODES:
            raise ValueError("LTR390: gain 1|3|6|9|18, resolution_bits 20|19|18|17|16|13")
        self.bus, self.addr, self.gain, self.bits, self.wfac = bus, addr, gain, resolution_bits, window_factor
        self.res_code, it_ms = self.RES_CODES[resolution_bits]
        self.rate_code = next(c for ms, c in self.RATE_CODES if ms >= it_ms)
        self.sens = counts_per_uvi * (gain / 18.0) * (it_ms / 400.0)
        self.max_count = (1 << resolution_bits) - 1

    def init(self) -> None:
        if self.bus.write_read(self.addr, bytes([0x06]), 1)[0] >> 4 != 0xB:
            raise SensorError("LTR390 bad part id")
        self.bus.write(self.addr, bytes([0x04, (self.res_code << 4) | self.rate_code]))
        self.bus.write(self.addr, bytes([0x05, self.GAIN_CODES[self.gain]]))
        self.bus.write(self.addr, bytes([0x00, 0x0A]))               # UVS mode, enabled

    def read(self) -> dict:
        st = self.bus.write_read(self.addr, bytes([0x07]), 1)[0]
        if st & 0x20:                                                # it lost power: set up again
            self.init()
            return {"status": "NOT_READY"}
        if not st & 0x08:
            return {"status": "NOT_READY"}
        b = self.bus.write_read(self.addr, bytes([0x10]), 3)
        uvs = (b[0] | (b[1] << 8) | (b[2] << 16)) & 0xFFFFF
        sat = uvs >= self.max_count
        return {"status": "SATURATED" if sat else "OK", "uvs": uvs,
                "uvi": None if sat else round(uvs / self.sens * self.wfac, 2)}


# ---------------------------------------------------------------- SPI ADC

class SunSensors:
    """MCP3008 (10 bit, single-ended). One channel per sun-sensor face."""

    def __init__(self, spi, channels: dict, vref: float = 3.3):
        if any(not 0 <= ch <= 7 for ch in channels.values()):
            raise ValueError("MCP3008 channels are 0..7")
        self.spi, self.channels, self.vref = spi, channels, vref

    def _adc(self, ch: int) -> int:
        r = self.spi.xfer([0x01, (0x08 | ch) << 4, 0x00])
        return ((r[1] & 0x03) << 8) | r[2]

    def init(self) -> None:
        self._adc(next(iter(self.channels.values())))            # one conversion: SPI works

    def read(self) -> dict:
        counts = {face: self._adc(ch) for face, ch in self.channels.items()}
        return {"counts": counts, "volts": {f: round(c / 1023.0 * self.vref, 3) for f, c in counts.items()},
                "brightest": max(counts, key=counts.get)}


# ---------------------------------------------------------------- ESP32 link
# The ESP32-S3 sensor node (esp32/sensor_node.ino) streams one ASCII line per
# sample over USB CDC serial (/dev/ttyACM0, 115200 8N1):
#   $ESP,<seq>,<millis>,<tsl1_full>,<tsl1_ir>,<tsl1_lux>,<tsl2_full>,<tsl2_ir>,
#       <tsl2_lux>,<uv_mV>,<uv_index>,<status_flags>*<CRC16-CCITT hex>\n
# CRC16-CCITT: poly 0x1021, init 0xFFFF, no reflection, xorout 0, computed
# over the ASCII strictly between '$' and '*'.
# Commands the Pi can send: "PING" -> "PONG", "RATE <hz>", "STATUS".

def crc16_ccitt(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


ESP_FRAME_FIELDS = 12   # "ESP" + 11 values between '$' and '*'


class ESP32Link:
    """Reader thread for the ESP32 sensor node. latest() returns the most
    recent parsed sample (or None). read() for the Station interface returns
    the latest sample dict, raising OSError when nothing has arrived yet."""

    def __init__(self, port: str = "/dev/ttyACM0", baud: int = 115200):
        self.port, self.baud = port, baud
        self._latest = None
        self._lock = __import__("threading").Lock()
        self.frames = 0
        self.bad_crc = 0
        self.seq_gaps = 0
        self.reconnects = 0
        self.last_seq = None
        self.last_rx = 0.0
        self._stop = __import__("threading").Event()
        self._ser = None
        self._thread = None

    @staticmethod
    def parse(line: bytes) -> dict:
        line = line.strip()
        if not line.startswith(b"$") or b"*" not in line:
            raise ValueError("bad frame markers")
        body, _, crc_hex = line[1:].partition(b"*")
        if crc16_ccitt(body) != int(crc_hex.strip() or b"0", 16):
            raise ValueError("CRC mismatch")
        f = body.decode("ascii").split(",")
        if len(f) != ESP_FRAME_FIELDS or f[0] != "ESP":
            raise ValueError("bad field count")
        v = [float(x) for x in f[1:]]
        return {"seq": int(v[0]), "esp_ms": v[1],
                "tsl1_full": int(v[2]), "tsl1_ir": int(v[3]), "tsl1_lux": v[4],
                "tsl2_full": int(v[5]), "tsl2_ir": int(v[6]), "tsl2_lux": v[7],
                "uv_mV": v[8], "uv_index": v[9], "flags": int(v[10])}

    def _open(self):
        import serial
        self._ser = serial.Serial(self.port, self.baud, timeout=0.5)
        self.reconnects += 1

    def _loop(self):
        import threading, time as _t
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
                        if "CRC" in str(e):
                            self.bad_crc += 1
                        continue
                    seq = rec["seq"]
                    if self.last_seq is not None and seq != self.last_seq + 1:
                        self.seq_gaps += 1
                    self.last_seq = seq
                    rec["t"] = _t.time()
                    with self._lock:
                        self._latest = rec
                    self.frames += 1
                    self.last_rx = _t.time()
            except Exception:
                try:
                    if self._ser:
                        self._ser.close()
                except Exception:
                    pass
                self._ser = None
                _t.sleep(1.0)

    def start(self):
        self._thread = __import__("threading").Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        try:
            if self._ser:
                self._ser.close()
        except Exception:
            pass

    def init(self):
        pass    # connection is managed by the reader thread

    def read(self) -> dict:
        with self._lock:
            rec = self._latest
        if rec is None:
            raise OSError("ESP32 no data yet")
        age = time.time() - self.last_rx
        if age > 5.0:
            raise OSError(f"ESP32 stale ({age:.0f}s)")
        return {"status": "OK", "seq": rec["seq"], "esp_ms": rec["esp_ms"],
                "tsl1": {"full": rec["tsl1_full"], "ir": rec["tsl1_ir"],
                         "lux": rec["tsl1_lux"]},
                "tsl2": {"full": rec["tsl2_full"], "ir": rec["tsl2_ir"],
                         "lux": rec["tsl2_lux"]},
                "uv": {"mV": rec["uv_mV"], "index_approx": rec["uv_index"]},
                "flags": rec["flags"]}

    def send_cmd(self, cmd: str):
        try:
            if self._ser and self._ser.is_open:
                self._ser.write((cmd + "\n").encode())
        except Exception:
            pass


def cpu_temp_c():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return round(int(f.read()) / 1000.0, 1)
    except OSError:
        return None
