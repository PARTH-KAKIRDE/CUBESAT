#!/usr/bin/env python3
"""Backup run, ground-station laptop side. Python 3.8+, standard library only
(Linux, macOS, Windows Terminal).

    python3 gs_backup.py --host cubesat.local --token <password> [--plain] [--log-dir gs_data]

Shows the Pi's readings live (redrawn in place every second) with a command line
underneath. Every reading is logged to <log-dir>/gs_<date>.jsonl; photos are
saved in <log-dir>/photos/.

Commands:
    ping            check the link and the token
    photo           take a picture with the Pi camera and download it
    arm             arm the nichrome burn (asks you to type PYRO)
    fire <ms>       burn for <ms> milliseconds (within 10 s of arm)
    help, quit
--plain prints one summary line per reading instead of the live screen.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import json
import os
import socket
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

STALE_S = 3.0
DASH_ROWS = 24          # the live screen; the command line is below it


def fmt(v, unit="", nd=None):
    if v is None:
        return "--"
    if isinstance(v, float) and nd is not None:
        return f"{v:.{nd}f}{unit}"
    return f"{v}{unit}"


def vec(v, nd=2):
    return "--" if not v else "  ".join(f"{x:+.{nd}f}" for x in v)


def missing(d):
    return not d or d.get("status") == "MISSING"


def render(t: dict, age_s, link: str, messages: list) -> list:
    """The live screen as a list of lines (pure: easy to test)."""
    L = []
    head = f"CubeSat backup run   link: {link}"
    if t:
        head += f"   #{t.get('seq')}  {t.get('t', '')[:19]}"
    L.append(head)
    if t and age_s is not None and age_s > STALE_S:
        L.append(f"** NO DATA for {age_s:.0f} s: the values below are old **")
    L.append("=" * 78)
    if not t:
        L.append("waiting for the first reading...")
    else:
        imu, mag, temp = t.get("imu", {}), t.get("mag", {}), t.get("temp", {})
        pwr, light, uv, sun = t.get("power", {}), t.get("light", {}), t.get("uv", {}), t.get("sun", {})
        L.append("GYRO  (MPU-6050)   " + ("missing" if missing(imu) else
                 f"{vec(imu.get('gyro_dps'))} deg/s   temp {fmt(imu.get('temp_C'), ' C')}"))
        L.append("ACCEL (MPU-6050)   " + ("missing" if missing(imu) else f"{vec(imu.get('accel_g'), 3)} g"))
        L.append("MAG   (MMC5983MA)  " + ("missing" if missing(mag) else
                 f"{vec(mag.get('field_uT'), 1)} uT   |B| {fmt(mag.get('total_uT'), ' uT')}"))
        L.append("TEMP  (TMP102)     " + ("missing" if missing(temp) else fmt(temp.get('temp_C'), " C")))
        L.append("POWER (INA226)     " + ("missing" if missing(pwr) else
                 f"{fmt(pwr.get('vbus_mV'), ' mV')}   {fmt(pwr.get('current_mA'), ' mA')}   "
                 f"{fmt(pwr.get('power_mW'), ' mW')}" + ("   CLIPPED (shunt full scale)" if pwr.get("clipped") else "")))
        L.append("LIGHT (TSL2591)    " + ("missing" if missing(light) else
                 f"{light.get('status')}   lux {fmt(light.get('lux'))}   full {fmt(light.get('full'))}   "
                 f"ir {fmt(light.get('ir'))}"))
        L.append("UV    (LTR390)     " + ("missing" if missing(uv) else
                 f"{uv.get('status')}   UV index {fmt(uv.get('uvi'))}   count {fmt(uv.get('uvs'))}"))
        if missing(sun):
            L.append("SUN   (MCP3008)    missing")
        else:
            c, v = sun.get("counts", {}), sun.get("volts", {})
            L.append("SUN   (MCP3008)    " + "  ".join(f"{f} {c[f]:4d}" for f in c) + f"   brightest {sun.get('brightest')}")
            L.append("                   " + "  ".join(f"{f} {v[f]:.2f}V" for f in v))
        b = t.get("burn", {})
        state = "BURNING" if b.get("burning") else "ARMED" if b.get("armed") else "safe"
        L.append(f"BURN  (nichrome)   {'enabled' if b.get('enabled') else 'disabled in config'}   {state}   "
                 f"fires {fmt(b.get('fires'))}")
        L.append(f"PI                 CPU {fmt(t.get('cpu_temp_C'), ' C')}   laptops connected {fmt(t.get('clients'))}")
        errs = [f"{k}: {d['error']}" for k, d in t.items() if isinstance(d, dict) and d.get("error")]
        for e in errs[:3]:
            L.append("  ! " + e[:74])
    L += ["-" * 78] + [m[:78] for m in messages[-5:]]
    L.append("commands: ping | photo | arm | fire <ms> | help | quit")
    return [l[:79] for l in L[:DASH_ROWS]]


def summary(t: dict) -> str:
    p, g = t.get("power", {}), t.get("imu", {})
    return (f"#{t.get('seq')} {t.get('t')}  V {fmt(p.get('vbus_mV'))} mV  I {fmt(p.get('current_mA'))} mA  "
            f"gyro {vec(g.get('gyro_dps'))}  |B| {fmt(t.get('mag', {}).get('total_uT'))} uT  "
            f"lux {fmt(t.get('light', {}).get('lux'))}  UVI {fmt(t.get('uv', {}).get('uvi'))}  "
            f"burn {'ON' if t.get('burn', {}).get('burning') else 'off'}")


class Ground:
    def __init__(self, host: str, port: int, token: str, log_dir: Path, plain: bool, out=None):
        self.host, self.port, self.token, self.plain, self.out = host, port, token, plain, out or sys.stdout
        self.log_dir = log_dir
        self.sock = None
        self.link = "connecting"
        self.last, self.last_t = {}, None
        self.messages = []
        self.lock = threading.Lock()
        self.running = True

    # ---- link
    def connect_loop(self) -> None:
        while self.running:
            try:
                s = socket.create_connection((self.host, self.port), timeout=5)
                s.settimeout(None)
                self.sock, self.link = s, f"up ({self.host}:{self.port})"
                self.note(f"connected to {self.host}:{self.port}")
                self.receive(s)
            except OSError as e:
                self.link = f"down ({e.__class__.__name__}), retrying"
            self.sock = None
            self.draw()
            time.sleep(2)

    def receive(self, s) -> None:
        buf = b""
        while self.running:
            chunk = s.recv(65536)
            if not chunk:
                self.note("link closed by the Pi")
                return
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    self.on_message(json.loads(line))
                except ValueError:
                    pass

    def on_message(self, m: dict) -> None:
        typ = m.get("type")
        if typ == "tlm":
            self.last, self.last_t = m, time.monotonic()
            self.log(m)
            if self.plain:
                print(summary(m), file=self.out, flush=True)
            else:
                self.draw()
        elif typ == "reply":
            self.note(f"[{m.get('cmd')}] {'OK' if m.get('ok') else 'REFUSED'}: {m.get('msg')}")
        elif typ == "photo":
            d = self.log_dir / "photos"
            d.mkdir(parents=True, exist_ok=True)
            p = d / m["name"]
            p.write_bytes(base64.b64decode(m["jpeg_b64"]))
            self.note(f"photo saved: {p}")

    def send(self, msg: dict) -> bool:
        if self.sock is None:
            self.note("not connected")
            return False
        msg["token"] = self.token
        try:
            self.sock.sendall((json.dumps(msg) + "\n").encode())
            return True
        except OSError as e:
            self.note(f"send failed: {e}")
            return False

    # ---- output
    def log(self, m: dict) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        with open(self.log_dir / f"gs_{datetime.now():%Y-%m-%d}.jsonl", "a") as f:
            f.write(json.dumps(m) + "\n")

    def note(self, text: str) -> None:
        self.messages.append(f"{datetime.now():%H:%M:%S} {text}")
        del self.messages[:-20]
        if self.plain:
            print(text, file=self.out, flush=True)
        else:
            self.draw()

    def draw(self) -> None:
        if self.plain:
            return
        age = None if self.last_t is None else time.monotonic() - self.last_t
        lines = render(self.last, age, self.link, self.messages)
        lines += [""] * (DASH_ROWS - len(lines))
        with self.lock:
            # Save the cursor (it sits on the command line), redraw the top, restore it.
            self.out.write("\x1b7\x1b[H" + "".join(f"\x1b[2K{l}\n" for l in lines) + "\x1b8")
            self.out.flush()

    def ticker(self) -> None:
        while self.running:          # keeps the "NO DATA" warning fresh when the Pi goes quiet
            time.sleep(1)
            if self.last_t is not None and time.monotonic() - self.last_t > STALE_S:
                self.draw()

    # ---- commands
    def command(self, line: str) -> bool:
        """Run one typed command; False = quit."""
        parts = line.split()
        if not parts:
            return True
        c = parts[0].lower()
        if c in ("quit", "exit", "q"):
            return False
        if c == "help":
            self.note("ping | photo | arm (type PYRO) | fire <ms> (within 10 s of arm) | quit")
        elif c == "ping":
            self.send({"cmd": "ping"})
        elif c == "photo":
            self.send({"cmd": "photo"})
        elif c == "arm":
            key = self.ask("Type PYRO to arm the nichrome burn: ")
            if key.strip() == "PYRO":
                self.send({"cmd": "arm", "key": "PYRO"})
            else:
                self.note("not armed")
        elif c == "fire":
            if len(parts) != 2 or not parts[1].isdigit():
                self.note("usage: fire <ms>, e.g. fire 1000")
            else:
                self.send({"cmd": "fire", "ms": int(parts[1])})
        else:
            self.note(f"unknown command {c!r} (help)")
        return True

    def ask(self, prompt: str) -> str:
        self.prompt_line()
        return input(prompt)

    def prompt_line(self) -> None:
        if not self.plain:
            with self.lock:
                self.out.write(f"\x1b[{DASH_ROWS + 2};1H\x1b[2K")
                self.out.flush()

    def run(self) -> int:
        if not self.plain:
            if os.name == "nt":
                os.system("")                   # switch on ANSI escapes in the Windows console
            self.out.write("\x1b[2J")
            self.prompt_line()
        threading.Thread(target=self.connect_loop, daemon=True).start()
        threading.Thread(target=self.ticker, daemon=True).start()
        try:
            while True:
                self.prompt_line()
                if not self.command(input("> ")):
                    break
        except (KeyboardInterrupt, EOFError):
            pass
        self.running = False
        if self.sock is not None:
            self.sock.close()
        print()
        return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Backup-run ground station (terminal)")
    ap.add_argument("--host", default="cubesat.local", help="the Pi (name or IP)")
    ap.add_argument("--port", type=int, default=5005)
    ap.add_argument("--token", default=os.environ.get("CUBESAT_TOKEN"), help="or set CUBESAT_TOKEN")
    ap.add_argument("--log-dir", default="gs_data")
    ap.add_argument("--plain", action="store_true", help="one line per reading, no live screen")
    a = ap.parse_args(argv)
    token = a.token or getpass.getpass("token (the [server] token in the Pi's config.toml): ")
    return Ground(a.host, a.port, token, Path(a.log_dir), a.plain).run()


if __name__ == "__main__":
    sys.exit(main())
