#!/usr/bin/env python3
"""Backup run, Pi 4B side. Worst case: every sensor wired straight to the Pi,
readings sent over Wi-Fi to the ground-station laptop (laptop/gs_backup.py),
and the solar-panel nichrome wire fired from here.

    python3 backup_obc.py [--config config.toml] [--dry-run]

Every period_s the Pi reads every enabled sensor, writes one JSON line to
<log_dir>/backup_<date>.jsonl, and sends it to every connected laptop.

Protocol (TCP, one JSON object per line, UTF-8):
    Pi -> laptop  {"type": "tlm", ...readings...}            every period_s
                  {"type": "reply", "cmd": ..., "ok": ..., "msg": ...}
                  {"type": "photo", "name": ..., "jpeg_b64": ...}
    laptop -> Pi  {"cmd": "ping" | "arm" | "fire" | "photo", "token": ..., "ms": ...}
Every command needs the token from config.toml.

Burn (nichrome wire through the EPS pyro MOSFET, GPIO17 -> EPS J6 pin 5):
  [burn] enabled = true, the J26 PYRO_ARM plug fitted, then "arm" and, within
  arm_window_s, "fire <ms>" (1..max_ms). Refused while the battery reads below
  min_vbus_mV. The output is low at start, after every burn and at exit.

--dry-run: no GPIO and no camera (for a PC); sensors that are not there just
read as missing.
"""
from __future__ import annotations

import argparse
import base64
import hmac
import json
import logging
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
try:
    import tomllib                     # Python 3.11+ (Pi OS Bookworm)
except ImportError:                    # older Pi OS: pip install tomli
    import tomli as tomllib
from datetime import datetime, timezone
from pathlib import Path

import sensors as S

log = logging.getLogger("backup")

DEFAULTS = {
    "server": {"port": 5005, "token": "", "period_s": 1.0, "max_clients": 4},
    "log": {"dir": "/home/pi/backup_data"},
    # New bench wiring: every sensor group has its own I2C bus.
    #   i2c-1 (GPIO2/3):  MPU6050 0x68
    #   i2c-3 (GPIO4/5):  MMC5983MA #1 0x30
    #   i2c-4 (GPIO6/7):  MMC5983MA #2 0x30
    #   i2c-1 also:       TMP102, INA226, TSL2591, LTR390 (if still wired there)
    # The ESP32-S3 node (TSL2591 x2 + GUVA UV) comes in over USB serial.
    "i2c": {"bus": 1},
    "mpu6050": {"enabled": True, "bus": 1},
    "mmc5983ma": {"enabled": True, "bus": 3},
    "mmc5983ma2": {"enabled": True, "bus": 4},
    "tmp102": {"enabled": True, "bus": 1},
    "ina226": {"enabled": True, "bus": 1, "shunt_ohm": 0.1, "max_current_a": 0.8},
    "tsl2591": {"enabled": True, "bus": 1, "gain": "low", "integration_ms": 100},
    "ltr390": {"enabled": True, "bus": 1, "gain": 18, "resolution_bits": 20,
               "counts_per_uvi": 2300.0, "window_factor": 1.0},
    "esp32": {"enabled": True, "port": "/dev/ttyACM0", "baud": 115200},
    "sun": {"enabled": True, "spi_bus": 0, "spi_device": 0, "vref": 3.3,
            "channels": {"+X": 0, "-X": 1, "+Y": 2, "-Y": 3, "+Z": 4}},
    "camera": {"enabled": True, "width": 1280, "height": 720, "quality": 80, "timeout_s": 20},
    "burn": {"enabled": False, "gpio": 17, "max_ms": 2000, "arm_window_s": 10, "min_vbus_mV": 6600},
}
RETRY_S = 5.0          # a missing sensor is tried again this often
PYRO_KEY = "PYRO"      # typed by the operator to arm


def load_config(path) -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    if path and Path(path).exists():
        with open(path, "rb") as f:
            user = tomllib.load(f)
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


# ---------------------------------------------------------------- burn

class Burn:
    def __init__(self, cfg: dict, dry_run: bool = False):
        self.cfg = cfg
        self.armed_until = 0.0
        self.burning = False
        self.fires = 0
        self._lock = threading.Lock()
        self._dev = None
        if cfg["enabled"] and not dry_run:
            from gpiozero import DigitalOutputDevice  # only on the Pi
            self._dev = DigitalOutputDevice(cfg["gpio"], active_high=True, initial_value=False)
        self._set(False)

    def _set(self, on: bool) -> None:
        if self._dev is not None:
            self._dev.value = 1 if on else 0

    def arm(self, key: str):
        if not self.cfg["enabled"]:
            return False, "burn disabled in config.toml ([burn] enabled = false)"
        if key != PYRO_KEY:
            return False, f"wrong arm key (type: arm {PYRO_KEY})"
        self.armed_until = time.monotonic() + self.cfg["arm_window_s"]
        log.warning("burn ARMED for %s s", self.cfg["arm_window_s"])
        return True, f"armed for {self.cfg['arm_window_s']} s"

    def fire(self, ms: int, vbus_mv):
        with self._lock:
            if not self.cfg["enabled"]:
                return False, "burn disabled in config.toml"
            if self.burning:
                return False, "already burning"
            if time.monotonic() > self.armed_until:
                return False, "not armed (or the arm window ran out)"
            if not 0 < ms <= self.cfg["max_ms"]:
                return False, f"duration must be 1..{self.cfg['max_ms']} ms"
            if vbus_mv is not None and vbus_mv < self.cfg["min_vbus_mV"]:
                return False, f"battery {vbus_mv:.0f} mV is below {self.cfg['min_vbus_mV']} mV"
            self.armed_until = 0.0
            self.burning = True
            self.fires += 1
        log.warning("burn FIRE %d ms", ms)
        threading.Thread(target=self._pulse, args=(ms,), daemon=True).start()
        return True, f"burning {ms} ms"

    def _pulse(self, ms: int) -> None:
        try:
            self._set(True)
            time.sleep(ms / 1000.0)
        finally:
            self._set(False)
            self.burning = False
            log.warning("burn done")

    def status(self) -> dict:
        return {"enabled": self.cfg["enabled"], "armed": time.monotonic() < self.armed_until,
                "burning": self.burning, "fires": self.fires}

    def close(self) -> None:
        self._set(False)


# ---------------------------------------------------------------- station

class Station:
    """Owns the sensors; sample() reads them all once.
    buses: {bus_number: I2CBus}. Each device picks its bus from its config
    section ([mpu6050] bus = 1, [mmc5983ma] bus = 3, ...)."""

    def __init__(self, cfg: dict, buses: dict, esp=None, spi=None):
        self.cfg = cfg
        self.devs = {}
        c = cfg

        def bus_for(section: str):
            n = c.get(section, {}).get("bus", c["i2c"]["bus"])
            return buses.get(n)

        if c["mpu6050"]["enabled"] and bus_for("mpu6050") is not None:
            self.devs["imu"] = S.MPU6050(bus_for("mpu6050"))
        if c["mmc5983ma"]["enabled"] and bus_for("mmc5983ma") is not None:
            self.devs["mag"] = S.MMC5983MA(bus_for("mmc5983ma"))
        if c.get("mmc5983ma2", {}).get("enabled") and bus_for("mmc5983ma2") is not None:
            self.devs["mag2"] = S.MMC5983MA(bus_for("mmc5983ma2"))
        if c["tmp102"]["enabled"] and bus_for("tmp102") is not None:
            self.devs["temp"] = S.TMP102(bus_for("tmp102"))
        if c["ina226"]["enabled"] and bus_for("ina226") is not None:
            self.devs["power"] = S.INA226(bus_for("ina226"),
                                          shunt_ohm=c["ina226"]["shunt_ohm"],
                                          max_current_a=c["ina226"]["max_current_a"])
        if c["tsl2591"]["enabled"] and bus_for("tsl2591") is not None:
            self.devs["light"] = S.TSL2591(bus_for("tsl2591"),
                                           gain=c["tsl2591"]["gain"],
                                           integration_ms=c["tsl2591"]["integration_ms"])
        if c["ltr390"]["enabled"] and bus_for("ltr390") is not None:
            u = c["ltr390"]
            self.devs["uv"] = S.LTR390(bus_for("ltr390"), gain=u["gain"],
                                       resolution_bits=u["resolution_bits"],
                                       counts_per_uvi=u["counts_per_uvi"],
                                       window_factor=u["window_factor"])
        if esp is not None:
            self.devs["esp"] = esp
        if spi is not None and c["sun"]["enabled"]:
            self.devs["sun"] = S.SunSensors(spi, c["sun"]["channels"], c["sun"]["vref"])
        self.ok = {k: False for k in self.devs}
        self.retry_at = {k: 0.0 for k in self.devs}
        self.last = {}

    def sample(self) -> dict:
        now = time.monotonic()
        rec = {}
        for name, dev in self.devs.items():
            if not self.ok[name]:
                if now < self.retry_at[name]:
                    rec[name] = {"status": "MISSING"}
                    continue
                try:
                    dev.init()
                    self.ok[name] = True
                    log.info("%s found", name)
                except (OSError, ValueError) as e:
                    self.retry_at[name] = now + RETRY_S
                    rec[name] = {"status": "MISSING", "error": str(e)[:80]}
                    continue
            try:
                rec[name] = dev.read()
            except OSError as e:
                self.ok[name] = False
                self.retry_at[name] = now + RETRY_S
                rec[name] = {"status": "MISSING", "error": str(e)[:80]}
                log.warning("%s lost: %s", name, e)
        rec["cpu_temp_C"] = S.cpu_temp_c()
        self.last = rec
        return rec

    def vbus_mv(self):
        return self.last.get("power", {}).get("vbus_mV")


# ---------------------------------------------------------------- camera

def take_photo(cfg: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    name = out_dir / datetime.now().strftime("photo_%Y%m%d_%H%M%S.jpg")
    exe = shutil.which("rpicam-still") or shutil.which("libcamera-still")
    if exe is None:
        raise OSError("rpicam-still not found (sudo apt install rpicam-apps)")
    subprocess.run([exe, "-n", "-t", "1000", "--width", str(cfg["width"]), "--height", str(cfg["height"]),
                    "-q", str(cfg["quality"]), "-o", str(name)],
                   check=True, capture_output=True, timeout=cfg["timeout_s"])
    return name


# ---------------------------------------------------------------- server

class Server:
    def __init__(self, cfg: dict, station: Station, burn: Burn, log_dir: Path, camera_ok: bool):
        self.cfg, self.station, self.burn, self.log_dir = cfg, station, burn, log_dir
        self.camera_ok = camera_ok and cfg["camera"]["enabled"]
        self.clients = []
        self.lock = threading.Lock()
        self.photo_busy = False
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("0.0.0.0", cfg["server"]["port"]))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    # ---- sending
    def send(self, conn, msg: dict) -> None:
        data = (json.dumps(msg) + "\n").encode()
        try:
            with self.lock:
                conn.sendall(data)
        except OSError:
            self._drop(conn)

    def broadcast(self, msg: dict) -> None:
        for c in list(self.clients):
            self.send(c, msg)

    def _drop(self, conn) -> None:
        with self.lock:
            if conn in self.clients:
                self.clients.remove(conn)
        try:
            conn.close()
        except OSError:
            pass

    # ---- receiving
    def _accept(self) -> None:
        while True:
            try:
                conn, addr = self.sock.accept()
            except OSError:
                return
            if len(self.clients) >= self.cfg["server"]["max_clients"]:
                conn.close()
                continue
            conn.settimeout(None)
            with self.lock:
                self.clients.append(conn)
            log.info("laptop connected from %s", addr[0])
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    def _client(self, conn) -> None:
        buf = b""
        try:
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    if line.strip():
                        self.handle(conn, line)
                if len(buf) > 65536:
                    break
        except OSError:
            pass
        self._drop(conn)

    def handle(self, conn, line: bytes) -> None:
        try:
            m = json.loads(line)
            cmd = str(m.get("cmd", ""))
        except (ValueError, AttributeError):
            self.send(conn, {"type": "reply", "cmd": "?", "ok": False, "msg": "bad JSON"})
            return
        token = self.cfg["server"]["token"]
        if not token or not hmac.compare_digest(str(m.get("token", "")), token):
            self.send(conn, {"type": "reply", "cmd": cmd, "ok": False, "msg": "wrong token"})
            return
        if cmd == "ping":
            ok, msg = True, "pong"
        elif cmd == "arm":
            ok, msg = self.burn.arm(str(m.get("key", "")))
        elif cmd == "fire":
            try:
                ms = int(m.get("ms", 0))
            except (TypeError, ValueError):
                ms = 0
            ok, msg = self.burn.fire(ms, self.station.vbus_mv())
        elif cmd == "photo":
            ok, msg = self._photo(conn)
        else:
            ok, msg = False, f"unknown command {cmd!r}"
        log.info("cmd %s -> %s (%s)", cmd, ok, msg)
        self.send(conn, {"type": "reply", "cmd": cmd, "ok": ok, "msg": msg})

    def _photo(self, conn):
        if not self.camera_ok:
            return False, "camera not available"
        if self.photo_busy:
            return False, "a photo is already being taken"
        self.photo_busy = True

        def run():
            try:
                p = take_photo(self.cfg["camera"], self.log_dir / "photos")
                self.send(conn, {"type": "photo", "name": p.name,
                                 "jpeg_b64": base64.b64encode(p.read_bytes()).decode()})
            except (OSError, subprocess.SubprocessError) as e:
                self.send(conn, {"type": "reply", "cmd": "photo", "ok": False, "msg": f"camera failed: {e}"[:120]})
            finally:
                self.photo_busy = False
        threading.Thread(target=run, daemon=True).start()
        return True, "taking a photo (a few seconds)"

    def close(self) -> None:
        self.sock.close()
        for c in list(self.clients):
            self._drop(c)


# ---------------------------------------------------------------- main loop

def write_log(log_dir: Path, rec: dict) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    day = rec["t"][:10]
    with open(log_dir / f"backup_{day}.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")


def run(cfg: dict, station: Station, burn: Burn, server: Server, log_dir: Path, ticks=None) -> None:
    period = cfg["server"]["period_s"]
    seq, nxt = 0, time.monotonic()
    while ticks is None or seq < ticks:
        rec = {"type": "tlm", "seq": seq, "t": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        rec.update(station.sample())
        rec["burn"] = burn.status()
        rec["clients"] = len(server.clients)
        try:
            write_log(log_dir, rec)
        except OSError as e:
            log.error("log write failed: %s", e)
        server.broadcast(rec)
        seq += 1
        nxt += period
        time.sleep(max(0.0, nxt - time.monotonic()))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Backup run: all sensors on the Pi, readings over Wi-Fi")
    ap.add_argument("--config", default=str(Path(__file__).with_name("config.toml")))
    ap.add_argument("--dry-run", action="store_true", help="no GPIO, no camera, no I2C/SPI (PC test)")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s %(message)s")
    cfg = load_config(a.config)
    if not cfg["server"]["token"]:
        log.error("set [server] token in %s first (every command needs it)", a.config)
        return 2
    buses: dict = {}
    esp = None
    spi = None
    if not a.dry_run:
        # open one I2CBus per bus number used by an enabled sensor section
        bus_secs = ["mpu6050", "mmc5983ma", "mmc5983ma2", "tmp102",
                    "ina226", "tsl2591", "ltr390"]
        needed = {cfg[s].get("bus", cfg["i2c"]["bus"])
                  for s in bus_secs if cfg.get(s, {}).get("enabled")}
        for n in sorted(needed):
            try:
                buses[n] = S.I2CBus(n)
            except (OSError, ImportError) as e:
                log.error("I2C bus %s: %s (enable I2C in raspi-config)", n, e)
        if cfg["sun"]["enabled"]:
            try:
                spi = S.SPIBus(cfg["sun"]["spi_bus"], cfg["sun"]["spi_device"])
            except (OSError, ImportError) as e:
                log.error("SPI: %s (enable SPI: sudo raspi-config)", e)
        if cfg["esp32"]["enabled"]:
            esp = S.ESP32Link(port=cfg["esp32"]["port"], baud=cfg["esp32"]["baud"])
            esp.start()
            log.info("ESP32 link on %s", cfg["esp32"]["port"])
    log_dir = Path(cfg["log"]["dir"])
    station = Station(cfg, buses, esp, spi)
    burn = Burn(cfg["burn"], dry_run=a.dry_run)
    server = Server(cfg, station, burn, log_dir, camera_ok=not a.dry_run)
    log.info("listening on port %d; logging to %s", server.port, log_dir)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))   # systemd stop: still switch the burn off
    try:
        run(cfg, station, burn, server, log_dir)
    except KeyboardInterrupt:
        pass
    finally:
        burn.close()
        server.close()
        if esp is not None:
            esp.stop()
        for b in buses.values():
            try:
                b.close()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
