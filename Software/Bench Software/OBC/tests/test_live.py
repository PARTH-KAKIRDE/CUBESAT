"""Live telemetry on the laptop, both ways: the OBC's Wi-Fi feed (OBC/comms/wifi.py
+ ground/live_view.py) and the LoRa watch mode (ground/gs.py watch), against the
simulated satellite."""
import io
import json
import socket
import threading
import time
from pathlib import Path

import pytest

import icd_defs as I
from OBC.factory import build_sim

from .test_ground_station import gs, quiet, station  # noqa: F401  (fixture)

SOFTWARE = Path(__file__).resolve().parents[2]
import sys  # noqa: E402
sys.path.insert(0, str(SOFTWARE))
from ground import live_view as LV  # noqa: E402


def read_lines(sock, n, timeout=10.0):
    sock.settimeout(timeout)
    buf, out = b"", []
    while len(out) < n:
        chunk = sock.recv(65536)
        assert chunk, "server closed"
        buf += chunk
        while b"\n" in buf and len(out) < n:
            line, buf = buf.split(b"\n", 1)
            out.append(json.loads(line))
    return out


def test_wifi_off_by_default(cfg, sim_lib):
    app, _ = build_sim(cfg, sim=sim_lib)
    assert app.wifi is None


def test_wifi_feed_reaches_the_live_screen(cfg, sim_lib):
    cfg["wifi"] = {"enabled": True, "port": 0}
    app, sim = build_sim(cfg, sim=sim_lib)
    try:
        app.start()
        c = socket.create_connection(("127.0.0.1", app.wifi.port))
        time.sleep(0.1)                                   # accepted before the first tick
        for _ in range(12):                               # one slow poll (sun, radio) at tick 11
            app.tick()
        recs = read_lines(c, 12)
        assert all(r["type"] == "tlm" for r in recs) and recs[0]["adcs"]["sensors"]["gyro_dps"]
        st = LV.LiveState()
        for r in recs:
            st.from_obc_record(r)
        text = "\n".join(LV.render(st, "t", "up", stale_s=3.0))
        for want in ("OBC    mode NOMINAL", "ADCS   mode DETUMBLE", "gyro", "sun lit", "sun raw +X",
                     "TT&C   mode NOMINAL", "radio RX", "EPS    7600 mV", "I2C    adcs:"):
            assert want in text, (want, text)
        assert all(len(l) <= 79 for l in LV.render(st, "t", "up", 3.0))
        c.close()
        app.tick()                                        # a gone laptop is dropped, the OBC carries on
        app.tick()
        assert app.wifi.clients == []
    finally:
        app.close()


def test_wifi_viewer_against_a_fake_pi(tmp_path):
    """live_view.py wifi: connects, logs, and keeps the newest of each part."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    rec = {"type": "tlm", "t": "2026-12-02T10:00:00+00:00", "uptime_s": 5, "obc_mode": "NOMINAL", "comm_flags": 0,
           "adcs": {"status": {"mode": "NOMINAL"}, "control": {"rate_dps": 1.5}},
           "ttc": {"error": "NACK"}, "eps": {"vbus_mV": 7400.0, "current_mA": 300.0}, "lux": 120.0}

    def pi():
        conn, _ = srv.accept()
        conn.sendall((json.dumps(rec) + "\n").encode() * 3)
        time.sleep(0.5)
        conn.close()
    threading.Thread(target=pi, daemon=True).start()
    stop, out = threading.Event(), io.StringIO()
    t = threading.Thread(target=LV.wifi_view, args=("127.0.0.1", port, tmp_path, True, out, stop), daemon=True)
    t.start()
    time.sleep(1.5)
    stop.set()
    t.join(timeout=5)
    srv.close()
    assert out.getvalue().count("NOMINAL  V 7400.0 mV") == 3
    assert len((next(tmp_path.glob("live_*.jsonl"))).read_text().splitlines()) == 3


def test_lora_watch_fills_the_screen(station, tmp_path, capsys):  # noqa: F811
    live = LV.LiveState(clock=station.radio.now)
    assert gs.watch(station, 10.0, len(gs.WATCH_ROTATION) + 1, False, tmp_path, live=live) == 0
    for part in ("eps", "adcs.sensors", "adcs.control", "adcs.sun", "ttc.radio", "adcs.sun_mtq", "obc", "ttc.status"):
        assert live.get(part)[0], part                    # every request answered, and a beacon heard
    assert live.get("eps")[0]["vbus_mV"] > 6000
    text = "\n".join(LV.render(live, "t", "radio", stale_s=60))
    assert "ADCS   mode" in text and "EPS    " in text and "sun raw" in text
    screen = capsys.readouterr().out
    assert "\x1b[H" in screen and "CubeSat live (LoRa)" in screen
    assert list(tmp_path.glob("live_*.jsonl"))


def test_lora_watch_period_has_a_floor(station, tmp_path):  # noqa: F811
    t0 = station.radio.now()
    gs.watch(station, 0.5, 3, True, tmp_path)             # asked for 0.5 s: 5 s used instead
    assert station.radio.now() - t0 >= 2 * gs.WATCH_MIN_PERIOD_S - 0.1   # two waits between three requests
