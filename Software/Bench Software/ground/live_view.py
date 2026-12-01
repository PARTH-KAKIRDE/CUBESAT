#!/usr/bin/env python3
"""Live telemetry screen for the ground-station laptop, fed two ways:

  python3 ground/live_view.py wifi --host cubesat.local [--port 5006] [--plain]
        Wi-Fi: the OBC's full record every second ([wifi] enabled = true on the Pi).
        Read-only; commands still go over the radio.
  python3 ground/gs.py --port /dev/ttyUSB0 watch [--period 10]
        LoRa: the same screen, from beacons and telemetry pages requested in turn
        (one request per period, to stay inside the licence-free 10 % airtime).

Run from Software/Bench Software. Both keep the newest value of every section
and show how old it is. Every record is logged to <log-dir>/live_<date>.jsonl.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

SOFTWARE = Path(__file__).resolve().parents[1]
if str(SOFTWARE / "ICD" / "python") not in sys.path:
    sys.path.insert(0, str(SOFTWARE / "ICD" / "python"))
import icd_defs as I                  # noqa: E402
from icd_link import MODE_NAMES        # noqa: E402

RADIO_STATES = {I.TTC_RS_OFF: "OFF", I.TTC_RS_RX: "RX", I.TTC_RS_TX: "TX"}
CF_NAMES = {getattr(I, n): n[6:] for n in dir(I) if n.startswith("GL_CF_")}
FACES = ["+X", "-X", "+Y", "-Y", "+Z", "-Z"]


def mode_name(m):
    return MODE_NAMES.get(m, str(m)) if isinstance(m, int) else m


def fmt(v, nd=None, unit=""):
    if v is None:
        return "--"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float) and nd is not None:
        return f"{v:.{nd}f}{unit}"
    return f"{v}{unit}"


def vec(v, nd=2):
    return "--" if not v else " ".join(f"{x:+.{nd}f}" for x in v)


def flag_names(bits, table):
    return ",".join(n for b, n in sorted(table.items()) if bits & b) or "none"


class LiveState:
    """The newest value of every part, with when it came in."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.parts: dict = {}
        self.messages: list = []

    def put(self, name: str, d) -> None:
        if d:
            self.parts[name] = (d, self.clock())

    def get(self, name: str):
        return self.parts.get(name, (None, None))

    def age(self, name: str):
        _, t = self.get(name)
        return None if t is None else self.clock() - t

    def note(self, text: str) -> None:
        self.messages = (self.messages + [f"{datetime.now():%H:%M:%S} {text}"])[-20:]

    # ---- feeds
    def from_obc_record(self, rec: dict) -> None:
        """One OBC tick record (Wi-Fi). Slow parts (sun, radio) and payload samples
        are not in every record: their last value stays."""
        self.put("obc", {k: rec.get(k) for k in ("obc_mode", "uptime_s", "comm_flags", "t")})
        if rec.get("cpu_temp_C") is not None:
            self.put("cpu", {"cpu_temp_C": rec["cpu_temp_C"]})
        self.put("links", rec.get("links"))
        for sub in ("adcs", "ttc"):
            d = rec.get(sub, {})
            if "error" in d:
                self.put(f"{sub}.status", {"mode": "NO ANSWER", "error": d["error"]})
            for k, v in d.items():
                if k != "error":
                    self.put(f"{sub}.{k}", v)
        self.put("eps", rec.get("eps"))
        if rec.get("lux") is not None:
            self.put("lux", {"lux": rec["lux"]})
        for k, v in rec.get("payload", {}).items():
            if isinstance(v, dict):
                self.put(f"payload.{k}", v)

    def from_beacon(self, d: dict) -> None:
        """A beacon heard over LoRa."""
        if d["type"] == "BEACON_OBC":
            self.put("obc", {"obc_mode": mode_name(d["obc_mode"]), "uptime_s": d["uptime_s"],
                             "comm_flags": d["comm_flags"]})
            self.put("cpu", {"cpu_temp_C": d["cpu_temp_C"]})
            self.put("adcs.status", {"mode": mode_name(d["adcs_mode"])})
            self.put("ttc.status", {"mode": mode_name(d["ttc_mode"])})
            self.put("beacon.adcs", {"rate_dps": d["adcs_rate_dps"]})
            self.put("beacon.eps", {"vbus_mV": d["vbatt_mV"], "current_mA": d["ibus_mA"]})
            self.put("lux", {"lux": d["lux"]})
        elif d["type"] == "BEACON_TTC":
            self.put("ttc.status", {"mode": mode_name(d["mode"]), "faults": d["faults"]})
            self.put("ttc.beacon", {"temp_C": d["temp_C"], "rx_count": d["rx_count"], "last_rssi": d["last_rssi"],
                                    "obc_contact": d["obc_contact"]})
        if "rssi" in d:
            self.put("link", {"rssi": d["rssi"], "snr": d["snr"]})

    def from_eps_state(self, s: dict) -> None:
        """EPS GET_STATE (LoRa), in the same keys as the OBC's own EPS record."""
        v, i = s.get("vbatt_mV"), s.get("iload_mA")
        self.put("eps", {"vbus_mV": v, "current_mA": i, "power_mW": None if v is None or i is None else v * abs(i) / 1000,
                         "power_state": s.get("state"), "soc_pct": s.get("soc_pct"),
                         "low_battery": s.get("flags", {}).get("low_batt"), "sunlit": s.get("sun", {}).get("lit"),
                         "e_load_mWh": s.get("e_load_mWh")})


def render(st: LiveState, title: str, link: str, stale_s: float) -> list:
    def age(*names):
        ages = [a for a in (st.age(n) for n in names) if a is not None]
        if not ages:
            return "  [no data]"
        a = min(ages)
        return f"  [{a:.0f} s ago]" if a > stale_s else ""

    g = lambda n: st.get(n)[0] or {}      # noqa: E731
    L = [f"{title}   link: {link}", "=" * 78]
    o, cpu = g("obc"), g("cpu")
    L.append(f"OBC    mode {fmt(o.get('obc_mode'))}   up {fmt(o.get('uptime_s'))} s   "
             f"CPU {fmt(cpu.get('cpu_temp_C'), 1, ' C')}   flags {flag_names(o.get('comm_flags') or 0, CF_NAMES)}"
             + age("obc"))
    a_st, sen, ctl, sun, smq = g("adcs.status"), g("adcs.sensors"), g("adcs.control"), g("adcs.sun"), g("adcs.sun_mtq")
    rate = ctl.get("rate_dps", g("beacon.adcs").get("rate_dps"))
    L.append(f"ADCS   mode {fmt(a_st.get('mode'))}   rate {fmt(rate, 2, ' deg/s')}   "
             f"detumbled {fmt(ctl.get('detumbled'))}   coils {fmt(ctl.get('coils_active'))}"
             + age("adcs.status", "adcs.control", "beacon.adcs"))
    mag_age = "" if sen.get("mag_age_ms") is None else f" ({sen['mag_age_ms']} ms old)"
    L.append(f"       gyro {vec(sen.get('gyro_dps'))} deg/s   mag {vec(sen.get('mag_uT'), 1)} uT{mag_age}"
             + age("adcs.sensors"))
    L.append(f"       dB/dt {vec(ctl.get('dbdt_uT_s'))} uT/s   coil duty {fmt(smq.get('duty_permille'))} permille   "
             f"IMU {fmt(ctl.get('imu_temp_C'), 1, ' C')}")
    flags = ("HIDDEN " if sun.get("hidden") else "") + ("PREDICTED " if sun.get("predicted") else "")
    L.append(f"       sun {'lit' if sun.get('lit') else 'dark' if sun else '--'} {vec(sun.get('vector'))}   "
             f"faces lit {fmt(sun.get('lit_faces'))}  dead {fmt(sun.get('dead_faces'))} {flags}" + age("adcs.sun"))
    raw = smq.get("sun_raw")
    if raw:
        L.append("       sun raw " + "  ".join(f"{f} {c}" for f, c in zip(FACES, raw)) + age("adcs.sun_mtq"))
    t_st, rad, tb = g("ttc.status"), g("ttc.radio"), g("ttc.beacon")
    L.append(f"TT&C   mode {fmt(t_st.get('mode'))}   radio {RADIO_STATES.get(rad.get('radio_state'), '--')}   "
             f"rx {fmt(rad.get('rx_count', tb.get('rx_count')))}  tx {fmt(rad.get('tx_count'))}   "
             f"last RSSI {fmt(rad.get('last_rssi_dbm', tb.get('last_rssi')))} dBm   "
             f"board {fmt(rad.get('board_temp_C', tb.get('temp_C')), 1, ' C')}"
             + age("ttc.status", "ttc.radio", "ttc.beacon"))
    e = g("eps") or g("beacon.eps")
    L.append(f"EPS    {fmt(e.get('vbus_mV'), 0, ' mV')}   {fmt(e.get('current_mA'), 0, ' mA')}   "
             f"{fmt(e.get('power_mW'), 0, ' mW')}   state {fmt(e.get('power_state'))}   SOC {fmt(e.get('soc_pct'), 0, ' %')}"
             f"   low batt {fmt(e.get('low_battery'))}" + age("eps", "beacon.eps"))
    tsl, uv, cam = g("payload.tsl2591"), g("payload.ltr390"), g("payload.camera")
    lux = tsl.get("lux", g("lux").get("lux"))
    L.append(f"PAYLOAD lux {fmt(lux)}   UV index {fmt(uv.get('uvi'))}   last image {fmt(cam.get('image'))}"
             + age("payload.tsl2591", "lux"))
    lk = g("link")
    if lk:
        L.append(f"RADIO  last packet RSSI {fmt(lk.get('rssi'))} dBm  SNR {fmt(lk.get('snr'))} dB" + age("link"))
    links = g("links")
    if links:
        L.append("I2C    " + "   ".join(f"{n}: {d['ok']} ok {d['fail']} failed{' COMM_FAULT' if d['comm_fault'] else ''}"
                                        for n, d in links.items()))
    L += ["-" * 78] + st.messages[-4:]
    return [l[:79] for l in L]


class Screen:
    """Redraws the whole screen in place (ANSI). plain=True: print nothing here."""

    def __init__(self, plain: bool = False, out=None):
        self.plain, self.out, self.started = plain, out or sys.stdout, False

    def draw(self, lines: list) -> None:
        if self.plain:
            return
        if not self.started:
            if os.name == "nt":
                os.system("")                 # ANSI escapes in the Windows console
            self.out.write("\x1b[2J")
            self.started = True
        self.out.write("\x1b[H" + "".join(f"\x1b[2K{l}\n" for l in lines) + "\x1b[J")
        self.out.flush()


def log_record(log_dir: Path, rec: dict) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    with open(log_dir / f"live_{datetime.now():%Y-%m-%d}.jsonl", "a") as f:
        f.write(json.dumps(rec, default=str) + "\n")


# ---------------------------------------------------------------- Wi-Fi viewer

def wifi_view(host: str, port: int, log_dir: Path, plain: bool, out=None, stop=None) -> int:
    out = out or sys.stdout
    st, scr = LiveState(), Screen(plain, out)
    link = ["connecting"]
    title = "CubeSat live (Wi-Fi)"

    def redraw():
        scr.draw(render(st, title, link[0], stale_s=3.0))

    def ticker():                             # keeps the ages moving when nothing arrives
        while not (stop and stop.is_set()):
            time.sleep(1)
            redraw()
    threading.Thread(target=ticker, daemon=True).start()
    while not (stop and stop.is_set()):
        try:
            with socket.create_connection((host, port), timeout=5) as s:
                s.settimeout(1.0)
                link[0] = f"up ({host}:{port})"
                st.note(f"connected to {host}:{port}")
                buf = b""
                while not (stop and stop.is_set()):
                    try:
                        chunk = s.recv(65536)
                    except socket.timeout:
                        continue
                    if not chunk:
                        st.note("the Pi closed the connection")
                        break
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        try:
                            rec = json.loads(line)
                        except ValueError:
                            continue
                        st.from_obc_record(rec)
                        log_record(log_dir, rec)
                        if plain:
                            e, a = rec.get("eps", {}), rec.get("adcs", {}).get("control", {})
                            print(f"{rec.get('t')}  {rec.get('obc_mode')}  V {fmt(e.get('vbus_mV'))} mV  "
                                  f"I {fmt(e.get('current_mA'))} mA  rate {fmt(a.get('rate_dps'))} deg/s  "
                                  f"lux {fmt(rec.get('lux'))}", file=out, flush=True)
                        redraw()
        except OSError as e:
            link[0] = f"down ({e.__class__.__name__}), retrying"
            redraw()
            time.sleep(2)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="feed", required=True)
    w = sub.add_parser("wifi", help="the OBC's telemetry over Wi-Fi")
    w.add_argument("--host", default="cubesat.local")
    w.add_argument("--port", type=int, default=5006)
    w.add_argument("--log-dir", type=Path, default=Path("live_data"))
    w.add_argument("--plain", action="store_true", help="one line per record, no live screen")
    a = ap.parse_args(argv)
    try:
        return wifi_view(a.host, a.port, a.log_dir, a.plain)
    except KeyboardInterrupt:
        print()
        return 0


if __name__ == "__main__":
    sys.exit(main())
