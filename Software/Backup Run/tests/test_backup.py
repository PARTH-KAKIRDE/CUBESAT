"""Backup run tests, no hardware: register-level fake chips, the burn rules,
missing-sensor handling, and the Pi server + laptop client over a real local TCP
connection.   Run from Backup Run/:  python3 -m pytest -q tests"""
import io
import json
import socket
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pi"), str(ROOT / "laptop")]
import backup_obc as B   # noqa: E402
import gs_backup as G    # noqa: E402
import sensors as S      # noqa: E402


# ---------------------------------------------------------------- fake chips
class Chip:
    """Register map; reads auto-increment from the written register pointer."""
    def __init__(self, regs=None, width=1):
        self.regs, self.ptr, self.writes = dict(regs or {}), 0, []

    def write(self, data):
        self.ptr = data[0]
        if len(data) > 1:
            self.writes.append(bytes(data))
            self.on_write(data[0], bytes(data[1:]))

    def on_write(self, reg, val):
        for i, b in enumerate(val):
            self.regs[reg + i] = b

    def read(self, n):
        return bytes(self.regs.get(self.ptr + i, 0) for i in range(n))


class Bus:
    def __init__(self, chips):
        self.chips = chips

    def _c(self, addr):
        if addr not in self.chips:
            raise OSError(121, "Remote I/O error")
        return self.chips[addr]

    def write(self, addr, data):
        self._c(addr).write(data)

    def write_read(self, addr, data, n):
        c = self._c(addr)
        c.write(data)
        return c.read(n)


def be16(v):
    v &= 0xFFFF
    return [v >> 8, v & 0xFF]


def mpu(gyro=(131, -655, 0), acc=(16384, 0, -8192), temp=-1251):   # temp -1251 -> 32.85 C
    regs = {0x75: 0x68}
    data = sum((be16(a) for a in acc), []) + be16(temp) + sum((be16(g) for g in gyro), [])
    regs.update({0x3B + i: b for i, b in enumerate(data)})
    return Chip(regs)


class MMC(Chip):
    def __init__(self, ut=(25.0, -10.0, 40.0)):
        super().__init__({0x2F: 0x30})
        raw = [round(u / 100.0 * 16384) + 131072 for u in ut]
        self.regs.update({0: raw[0] >> 10, 1: (raw[0] >> 2) & 0xFF, 2: raw[1] >> 10, 3: (raw[1] >> 2) & 0xFF,
                          4: raw[2] >> 10, 5: (raw[2] >> 2) & 0xFF,
                          6: ((raw[0] & 3) << 6) | ((raw[1] & 3) << 4) | ((raw[2] & 3) << 2)})

    def on_write(self, reg, val):
        if reg == 0x09 and val[0] & 0x01:
            self.regs[0x08] = 0x01                     # measurement done


class INA(Chip):
    def __init__(self, vbus_mv=7600, cur_ma=450, shunt=0.1):
        super().__init__()
        self.v = {0xFE: 0x5449, 0xFF: 0x2260, 0x02: round(vbus_mv / 1.25),
                  0x01: round(cur_ma / 1000 * shunt / 2.5e-6) & 0xFFFF}

    def read(self, n):
        return bytes(be16(self.v.get(self.ptr, 0)))[:n]


class TMP(Chip):
    def read(self, n):                                 # 16-bit registers: 0 temperature, 1 config
        return bytes(be16({0x00: 0x1900, 0x01: 0x60A0}.get(self.ptr, 0)))[:n]


class TSL(Chip):
    def __init__(self, full=1200, ir=300):
        super().__init__({0x12: 0x50, 0x13: 0x01, 0x14: full & 0xFF, 0x15: full >> 8, 0x16: ir & 0xFF, 0x17: ir >> 8})

    def write(self, data):
        super().write(bytes([data[0] & 0x1F]) + bytes(data[1:]))


class LTR(Chip):
    def __init__(self, uvs=4600):
        super().__init__({0x06: 0xB2, 0x07: 0x08, 0x10: uvs & 0xFF, 0x11: (uvs >> 8) & 0xFF, 0x12: uvs >> 16})


class SPI:
    def __init__(self, counts):
        self.counts = counts

    def xfer(self, data):
        ch = (data[1] >> 4) & 0x07
        v = self.counts.get(ch, 0)
        return [0, (v >> 8) & 0x03, v & 0xFF]


def all_chips():
    return {0x68: mpu(), 0x30: MMC(), 0x48: TMP(), 0x40: INA(),
            0x29: TSL(), 0x53: LTR()}


# ---------------------------------------------------------------- drivers
def test_drivers_decode():
    bus = Bus(all_chips())
    m = S.MPU6050(bus); m.init(); r = m.read()
    assert r["gyro_dps"] == [2.0, -10.0, 0.0] and r["accel_g"] == [1.0, 0.0, -0.5] and r["temp_C"] == pytest.approx(32.85, abs=0.06)
    g = S.MMC5983MA(bus); g.init(); r = g.read()
    assert r["field_uT"] == pytest.approx([25.0, -10.0, 40.0], abs=0.01)
    t = S.TMP102(bus); t.init()
    assert t.read()["temp_C"] == 25.0                          # 0x190 * 0.0625
    p = S.INA226(bus); p.init(); r = p.read()
    assert r["vbus_mV"] == 7600 and r["current_mA"] == pytest.approx(450, abs=0.1) and not r["clipped"]
    lt = S.TSL2591(bus); lt.init(); r = lt.read()
    assert r["status"] == "OK" and r["lux"] > 0
    u = S.LTR390(bus); u.init(); r = u.read()
    assert r == {"status": "OK", "uvs": 4600, "uvi": 2.0}
    s = S.SunSensors(SPI({0: 1023, 1: 0, 2: 512, 3: 10, 4: 300}), {"+X": 0, "-X": 1, "+Y": 2, "-Y": 3, "+Z": 4})
    s.init(); r = s.read()
    assert r["counts"]["+X"] == 1023 and r["volts"]["+Y"] == pytest.approx(1.652, abs=0.001) and r["brightest"] == "+X"


def test_esp32_frame_parse_and_crc():
    body = b"ESP,7,12345,100,5,250.5,200,8,300.25,210.4,2.104,0"
    crc = S.crc16_ccitt(body)
    line = b"$" + body + b"*" + f"{crc:04X}".encode() + b"\n"
    r = S.ESP32Link.parse(line)
    assert r["seq"] == 7 and r["tsl1_lux"] == 250.5 and r["tsl2_full"] == 200
    assert r["uv_mV"] == 210.4 and r["flags"] == 0
    with pytest.raises(ValueError):                      # bad CRC
        S.ESP32Link.parse(b"$" + body + b"*DEAD\n")
    with pytest.raises(ValueError):                      # missing markers
        S.ESP32Link.parse(b"ESP,1,2\n")
    # known-answer check: CRC16-CCITT("123456789") = 0x29B1
    assert S.crc16_ccitt(b"123456789") == 0x29B1


def test_wrong_chip_is_an_error():
    with pytest.raises(S.SensorError):
        S.MPU6050(Bus({0x68: Chip({0x75: 0x12})})).init()
    with pytest.raises(OSError):
        S.TMP102(Bus({})).init()


# ---------------------------------------------------------------- station
def test_station_missing_sensors_and_retry(monkeypatch):
    cfg = B.load_config(None)
    chips = all_chips()
    del chips[0x30]                                            # magnetometer not plugged in
    bus = Bus(chips)
    st = B.Station(cfg, {1: bus, 3: bus, 4: bus}, None, SPI({0: 100}))
    clock = [1000.0]
    monkeypatch.setattr(B.time, "monotonic", lambda: clock[0])
    r = st.sample()
    assert r["mag"]["status"] == "MISSING" and "gyro_dps" in r["imu"] and r["power"]["vbus_mV"] == 7600
    chips[0x30] = MMC()                                        # plugged in: found on the next retry
    clock[0] += 1
    assert st.sample()["mag"]["status"] == "MISSING"           # not yet (retry every 5 s)
    clock[0] += B.RETRY_S
    assert "field_uT" in st.sample()["mag"]
    del chips[0x40]                                            # INA226 unplugged while running
    clock[0] += 1
    assert st.sample()["power"]["status"] == "MISSING" and st.vbus_mv() is None


# ---------------------------------------------------------------- burn
def test_burn_rules(monkeypatch):
    cfg = dict(B.DEFAULTS["burn"], enabled=True, max_ms=500)
    b = B.Burn(cfg, dry_run=True)
    assert b.fire(100, 7600)[0] is False                       # not armed
    assert b.arm("nope")[0] is False
    assert b.arm("PYRO")[0] is True
    assert b.fire(600, 7600)[0] is False                       # longer than max_ms
    assert b.fire(100, 6000)[0] is False                       # battery too low
    ok, _ = b.fire(50, 7600)
    assert ok and b.status()["burning"] and b.fires == 1
    assert b.fire(50, 7600)[0] is False                        # arm used up
    time.sleep(0.15)
    assert not b.status()["burning"]
    off = B.Burn(dict(B.DEFAULTS["burn"]), dry_run=True)       # disabled by default
    assert off.arm("PYRO")[0] is False


# ---------------------------------------------------------------- end to end
def test_pi_server_and_laptop_client(tmp_path):
    cfg = B.load_config(None)
    cfg["server"].update(port=0, token="secret", period_s=0.2)
    cfg["burn"]["enabled"] = True
    st = B.Station(cfg, {1: Bus(all_chips()), 3: Bus(all_chips()), 4: Bus(all_chips())}, None, SPI({0: 900, 4: 50}))
    burn = B.Burn(cfg["burn"], dry_run=True)
    srv = B.Server(cfg, st, burn, tmp_path / "pi", camera_ok=False)
    pi = threading.Thread(target=B.run, args=(cfg, st, burn, srv, tmp_path / "pi", 25), daemon=True)
    pi.start()

    out = io.StringIO()
    gs = G.Ground("127.0.0.1", srv.port, "secret", tmp_path / "gs", plain=True, out=out)
    threading.Thread(target=gs.connect_loop, daemon=True).start()
    for _ in range(50):
        if gs.last:
            break
        time.sleep(0.1)
    assert gs.last["imu"]["gyro_dps"] == [2.0, -10.0, 0.0] and gs.last["sun"]["brightest"] == "+X"
    gs.command("ping")
    gs.send({"cmd": "arm", "key": "PYRO"})
    time.sleep(0.3)
    gs.command("fire 100")
    gs.command("photo")                                        # no camera here: refused
    bad = G.Ground("127.0.0.1", srv.port, "wrong", tmp_path / "gs2", plain=True, out=io.StringIO())
    threading.Thread(target=bad.connect_loop, daemon=True).start()
    time.sleep(0.5)
    bad.command("ping")
    time.sleep(0.6)
    text = "\n".join(gs.messages)
    assert "[ping] OK: pong" in text and "[arm] OK" in text and "[fire] OK: burning 100 ms" in text
    assert "[photo] REFUSED: camera not available" in text
    assert any("wrong token" in m for m in bad.messages)
    assert burn.fires == 1
    gs.running = bad.running = False
    pi.join(timeout=10)
    srv.close()
    logs = list((tmp_path / "pi").glob("backup_*.jsonl"))
    assert logs and json.loads(logs[0].read_text().splitlines()[0])["type"] == "tlm"
    assert list((tmp_path / "gs").glob("gs_*.jsonl"))
    assert "#" in out.getvalue() and "mV" in out.getvalue()      # plain summary lines


def test_render_with_and_without_data():
    lines = G.render({}, None, "connecting", [])
    assert "waiting for the first reading" in "\n".join(lines)
    st = B.Station(B.load_config(None), {1: Bus(all_chips()), 3: Bus(all_chips()), 4: Bus(all_chips())}, None, SPI({0: 1023}))
    t = {"type": "tlm", "seq": 3, "t": "2026-12-02T10:00:00+00:00", **st.sample(),
         "burn": {"enabled": True, "armed": True, "burning": False, "fires": 0}, "clients": 1}
    text = "\n".join(G.render(t, 10.0, "up", ["hello"]))
    for want in ("GYRO", "+2.00", "MAG", "TEMP", "25.0 C", "POWER", "7600", "LIGHT", "UV index 2.0",
                 "SUN", "ARMED", "NO DATA for 10 s", "hello"):
        assert want in text, want
    assert all(len(l) <= 79 for l in G.render(t, 0, "up", ["x" * 200]))
