#!/usr/bin/env python3
"""
Ground station for the CubeSat (ICD v0.9, GL_VERSION 4). Run from Software/Bench Software.

  python3 ground/gs.py --port /dev/ttyUSB0 listen          print and log every packet
  python3 ground/gs.py --port /dev/ttyUSB0 cmd obc hk      a command through the OBC
  python3 ground/gs.py --port /dev/ttyUSB0 ecmd ttc ping   an emergency command (TT&C itself, no OBC)
  python3 ground/gs.py --port /dev/ttyUSB0 get-file 0 --thumb -o thumb.jpg
  python3 ground/gs.py --port /dev/ttyUSB0 shell           stay connected, type commands
  python3 ground/gs.py --port /dev/ttyUSB0 watch           live screen: beacons + telemetry in turn
  python3 ground/gs.py --sim ...                           the whole satellite simulated in this process
  python3 ground/gs.py verbs                               every command and its arguments

Radio: a LilyGO LoRa32 (SX1278, 433 MHz) running ground/lilygo_bridge, over USB
serial. The tool sends it the ICD radio settings on connect (transmit 433.800,
receive 433.300, SF9, 125 kHz, CR 4/8, 10 dBm) and checks its answer.

Keys and counters live in ~/.cubesat (OBC/scripts/keygen.py makes the keys):
  ground_key  OBC commands (cmd, get-file)   counter: ground_counter
  ttc_key     emergency commands (ecmd)      counter: ttc_counter
Every packet sent and received is appended to ~/.cubesat/gs_log.jsonl.
"""
from __future__ import annotations

import argparse
import json
import queue
import secrets
import shlex
import struct
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

SOFTWARE = Path(__file__).resolve().parents[1]
if str(SOFTWARE) not in sys.path:
    sys.path.insert(0, str(SOFTWARE))

from OBC import config as _cfg  # noqa: E402,F401  (puts ICD/python on sys.path)
import icd_defs as I  # noqa: E402
from icd_link import MODE_NAMES, status_name  # noqa: E402
from OBC.comms import arq, ground  # noqa: E402
from OBC.comms.slaves import AdcsClient, TtcClient  # noqa: E402
from ground.live_view import LiveState, Screen, log_record, render  # noqa: E402

KEY_DIR = Path.home() / ".cubesat"
MODES = {"safe": I.ICD_MODE_SAFE, "detumble": I.ICD_MODE_DETUMBLE, "nominal": I.ICD_MODE_NOMINAL}
TARGETS = {"obc": I.GL_TGT_OBC, "adcs": I.GL_TGT_ADCS, "ttc": I.GL_TGT_TTC, "eps": I.GL_TGT_EPS}
TARGET_NAMES = {v: k for k, v in TARGETS.items()}
GL_STATUS = {I.GL_ST_BAD_PACKET: "BAD_PACKET", I.GL_ST_COMM_FAULT: "COMM_FAULT", I.GL_ST_REFUSED: "REFUSED"}
BW_KHZ = {0: 62.5, 1: 125.0, 2: 250.0, 3: 500.0}


def st_name(st: int) -> str:
    return GL_STATUS.get(st) or status_name(st)


@dataclass
class RadioCfg:
    """What the bridge is set to. The ground mirrors TT&C: it transmits on the
    satellite's uplink and receives on its downlink."""
    up_hz: int = I.TTC_FREQ_UP_DEFAULT_HZ
    down_hz: int = I.TTC_FREQ_DOWN_DEFAULT_HZ
    sf: int = I.TTC_SF_DEFAULT
    bw: int = I.TTC_BW_DEFAULT
    cr: int = I.TTC_CR_DEFAULT
    power_dbm: int = I.TTC_POWER_DEFAULT_DBM
    sync: int = I.TTC_SYNC_DEFAULT

    def line(self) -> str:
        return (f"CFG {self.up_hz} {self.down_hz} {self.sf} {BW_KHZ[self.bw]:g} {self.cr} "
                f"{self.power_dbm} {self.sync:02x}")


# ------------------------------------------------------------------ radios
# A radio has send(pkt), poll(timeout) -> [(bytes, rssi, snr)], configure(RadioCfg), now() -> s.

class SerialRadio:
    """LilyGO bridge over USB serial. A thread reads lines, so nothing is lost
    while the tool is busy or waiting at the shell prompt."""

    def __init__(self, port: str, baud: int = 115200, echo: Callable[[str], None] = print):
        import serial  # pip install pyserial

        self.echo = echo
        self.s = serial.Serial(port, baud, timeout=0.1)
        time.sleep(2.0)  # the ESP32 resets when the port opens
        self.s.reset_input_buffer()
        self.rx: "queue.Queue" = queue.Queue()
        self.text: "queue.Queue" = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self) -> None:
        while True:
            try:
                line = self.s.readline().decode(errors="replace").strip()
            except Exception as e:  # port unplugged
                self.text.put(f"ERR serial {e}")
                return
            if line.startswith("RX "):
                p = line.split()
                try:  # RX <rssi_dbm> <snr_db> <freq_err_hz> <hex>
                    self.rx.put((bytes.fromhex(p[4]), int(p[1]), float(p[2]), int(p[3])))
                except (IndexError, ValueError):
                    self.text.put(f"bad bridge line: {line}")
            elif line:
                self.text.put(line)

    @staticmethod
    def now() -> float:
        return time.monotonic()

    def configure(self, c: RadioCfg) -> None:
        self.s.write((c.line() + "\n").encode())
        end = time.monotonic() + 3.0
        while time.monotonic() < end:
            try:
                line = self.text.get(timeout=0.2)
            except queue.Empty:
                continue
            if line.startswith("OK"):
                self.echo(f"  [bridge] {line}")
                return
            if line.startswith("ERR"):
                raise SystemExit(f"bridge refused the radio settings: {line}")
        raise SystemExit("no answer from the bridge: is lilygo_bridge flashed, and the port right?")

    def send(self, pkt: bytes) -> None:
        self.s.write(f"TX {pkt.hex()}\n".encode())

    def poll(self, timeout: float):
        out = []
        end = time.monotonic() + timeout
        while True:
            while not self.text.empty():
                line = self.text.get()
                if line != "TXDONE":
                    self.echo(f"  [bridge] {line}")
            try:
                left = end - time.monotonic()
                out.append(self.rx.get(timeout=max(0.0, min(0.05, left))))
                continue
            except queue.Empty:
                pass
            if time.monotonic() >= end:
                return out


class SimRadio:
    """The whole satellite in this process: OBC application + ADCS/TT&C firmware
    simulation (build it with: python3 firmware/build.py sim). Time is simulated:
    poll(t) advances the satellite by t seconds. obc_hung=True never runs the OBC
    (emergency commands only)."""

    SIM_TTC_KEY = bytes(range(32))  # firmware/host/ttc_key_test.c

    def __init__(self, key_dir: Path, obc_hung: bool = False, image: Optional[bytes] = None):
        from OBC.factory import build_sim

        cfg = _cfg.load(None)
        cfg["obc"]["data_dir"] = tempfile.mkdtemp(prefix="gs_sim_")
        cfg["pyro"]["enabled"] = True
        cfg["payload"] = {"camera": {"period_s": 0}}
        cfg["ground"]["key_file"] = str(key_dir / "ground_key")
        self.app, self.sim = build_sim(cfg)
        self.obc_hung = obc_hung
        if not obc_hung:
            self.app.start()
        d = self.app.payload.cam.dir
        d.mkdir(parents=True, exist_ok=True)
        (d / "img_000001.jpg").write_bytes(image if image is not None else sim_image())
        self.next_tick = self.sim.now_ms()

    def now(self) -> float:
        return self.sim.now_ms() / 1000.0

    def configure(self, c: RadioCfg) -> None:
        pass  # the simulated link has no radio settings

    def send(self, pkt: bytes) -> None:
        self.sim.uplink(pkt, -97)

    def poll(self, timeout: float):
        out = []
        end = self.sim.now_ms() + int(round(timeout * 1000))
        while True:
            now = self.sim.now_ms()
            if not self.obc_hung and now >= self.next_tick:
                self.app.tick()  # the OBC main loop, once a second
                self.next_tick = now + 1000
                now = self.sim.now_ms()
            out += [(p, -97, 7.5, 0) for p in self.sim.downlink()]
            if now >= end:
                return out
            self.sim.run_ms(min(100, end - now, max(1, self.next_tick - now)))


def sim_image(n: int = 3000) -> bytes:
    """A stand-in camera image for --sim (fixed content, so a download can be checked)."""
    import random
    r = random.Random(42)
    return b"\xff\xd8" + bytes(r.randrange(256) for _ in range(n - 4)) + b"\xff\xd9"


# ------------------------------------------------------------------ commands
# verb -> (cmd, args builder(list of str) -> bytes, usage)

def _u16(a): return struct.pack("<H", int(a[0], 0))
def _key(k): return lambda a: struct.pack("<I", k)
def _none(a): return b""
def _mode(a): return bytes([MODES[a[0]]])


def _raw(a):
    return bytes.fromhex(a[1]) if len(a) > 1 else b""


COMMON = {
    "ping": (I.ICD_CMD_PING, _none, ""),
    "version": (I.ICD_CMD_GET_VERSION, _none, ""),
    "status": (I.ICD_CMD_GET_STATUS, _none, "(the OBC's last poll)"),
    "mode": (I.ICD_CMD_SET_MODE, _mode, "safe|detumble|nominal"),
    "tlm": (I.ICD_CMD_GET_TELEMETRY, lambda a: bytes([int(a[0])]), "<page>"),
}
VERBS = {
    "obc": {
        "ping": (I.GL_OBC_PING, _none, ""),
        "hk": (I.GL_OBC_GET_HK, _none, ""),
        "mode": (I.GL_OBC_SET_MODE, _mode, "safe|detumble|nominal"),
        "image": (I.GL_OBC_CAPTURE_IMAGE, _none, ""),
        "tlm": (I.GL_OBC_GET_SLAVE_TLM, lambda a: bytes([TARGETS[a[0]], int(a[1])]), "adcs|ttc <page>"),
        "file_abort": (I.GL_OBC_FILE_ABORT, lambda a: bytes([int(a[0])]), "<xfer>"),
        "reboot": (I.GL_OBC_REBOOT, _key(I.GL_REBOOT_KEY), ""),
    },
    "eps": {
        "get": (I.GL_EPS_GET, _none, ""),
        "state": (I.GL_EPS_GET_STATE, _none, ""),
        "pyro_arm": (I.GL_EPS_PYRO_ARM, _key(I.GL_PYRO_KEY), ""),
        "pyro_fire": (I.GL_EPS_PYRO_FIRE, _u16, "<ms>"),
    },
    "adcs": {
        **COMMON,
        "config": (I.ADCS_CMD_GET_CONFIG, _none, ""),
        "bdot_gain": (I.ADCS_CMD_SET_BDOT_GAIN, lambda a: struct.pack("<I", int(a[0], 0)), "<gain>"),
        "detumble_thresh": (I.ADCS_CMD_SET_DETUMBLE_THRESH,
                            lambda a: struct.pack("<HHH", *map(int, a[:3])), "<exit_cdps> <enter_cdps> <dwell_s>"),
        "bdot_timing": (I.ADCS_CMD_SET_BDOT_TIMING, lambda a: struct.pack("<HH", *map(int, a[:2])),
                        "<period_ms> <settle_ms>"),
        "mag_offset": (I.ADCS_CMD_SET_MAG_OFFSET, lambda a: struct.pack("<hhh", *map(int, a[:3])), "<x> <y> <z> (LSB)"),
        "gyro_offset": (I.ADCS_CMD_SET_GYRO_OFFSET, lambda a: struct.pack("<hhh", *map(int, a[:3])),
                        "<x> <y> <z> (LSB)"),
        "sun_config": (I.ADCS_CMD_SET_SUN_CONFIG, lambda a: struct.pack("<HH", *map(int, a[:2])), "<lit> <full>"),
        "sun_disabled": (I.ADCS_CMD_SET_SUN_DISABLED, lambda a: bytes([int(a[0], 0)]), "<face mask>"),
        "mtq": (I.ADCS_CMD_MTQ_MANUAL, lambda a: struct.pack("<hhhH", *map(int, a[:4])), "<dx> <dy> <dz> <ms>"),
    },
    "ttc": {
        **COMMON,
        "radio": (I.TTC_CMD_GET_RADIO, _none, ""),
        "beacon_period": (I.TTC_CMD_SET_BEACON_PERIOD, _u16, "<s> (0 = off)"),
    },
}
# Bench TT&C: emergency commands on TT&C itself only (no emergency lines to
# the Pi or ADCS, no burn wire, no radio silence; Flight Software has them).
EVERBS = {
    "ttc": {
        "ping": (I.GL_E_PING, _none, ""),
        "reset": (I.GL_E_TTC_RESET, _key(I.GL_REBOOT_KEY), "(reboots TT&C after the ACK)"),
        "radio_defaults": (I.GL_E_RADIO_DEFAULTS, _none, "(back to the default radio settings)"),
        "events": (I.GL_E_GET_EVENTS, _none, ""),
    },
}


def build(table: dict, tgt: str, verb: str, args: List[str]):
    if verb == "raw" and table is VERBS:
        if not args:
            raise ValueError("raw <cmd> [hex args]")
        return int(args[0], 0), _raw(args)
    try:
        cmd, fn, _ = table[tgt][verb]
    except KeyError:
        raise ValueError(f"unknown command '{tgt} {verb}' (see: gs.py verbs)") from None
    try:
        return cmd, fn(args)
    except (IndexError, KeyError, ValueError, struct.error) as e:
        raise ValueError(f"bad arguments for '{tgt} {verb}': {e or 'missing'}") from None


def verbs_text() -> str:
    lines = []
    for title, table, word in (("commands (through the OBC)", VERBS, "cmd"), ("emergency commands", EVERBS, "ecmd")):
        lines.append(title + ":")
        for tgt, vs in table.items():
            for v, (_, _, use) in vs.items():
                lines.append(f"  {word} {tgt} {v} {use}".rstrip())
            if table is VERBS and tgt in ("adcs", "ttc"):
                lines.append(f"  {word} {tgt} raw <cmd> [hex args]")
    return "\n".join(lines)


# ------------------------------------------------------------------ decoding answers

class _Canned:
    """Lets the OBC's slave-telemetry decoders (OBC/comms/slaves.py) read bytes that came by radio."""

    def __init__(self, data: bytes):
        self.data, self.recovered = data, {}

    def call(self, cmd, payload=b""):
        return self.data


TLM_DECODERS = {
    I.GL_TGT_ADCS: {I.ADCS_TLM_PAGE_SENSORS: AdcsClient.sensors, I.ADCS_TLM_PAGE_SUN_MTQ: AdcsClient.sun_mtq,
                    I.ADCS_TLM_PAGE_CTRL: AdcsClient.control,
                    I.ADCS_TLM_PAGE_SUN: AdcsClient.sun},
    I.GL_TGT_TTC: {I.TTC_TLM_PAGE_RADIO: TtcClient.radio, I.TTC_TLM_PAGE_COUNTERS: TtcClient.counters},
}


def _tlm(target: int, page: int, data: bytes) -> dict:
    fn = TLM_DECODERS.get(target, {}).get(page)
    if fn is None:
        return {"hex": data.hex()}
    cls = AdcsClient if target == I.GL_TGT_ADCS else TtcClient
    return fn(cls(_Canned(data)))


def describe(target: int, cmd: int, args: bytes, data: bytes, emergency: bool = False) -> dict:
    u = struct.unpack_from
    try:
        if emergency:
            if target == I.GL_TGT_TTC and cmd == I.GL_E_PING:
                return ground.parse_eping(data)
            if target == I.GL_TGT_TTC and cmd == I.GL_E_GET_EVENTS:
                return {"events": [dict(e, name=event_name(e["target"], e["cmd"]), result=st_name(e["result"]))
                                   for e in ground.parse_events(data)]}
            if data == bytes([I.GL_EA_REPORT_FOLLOWS]):
                return {"report": "follows in an EVENT"}
        elif target == I.GL_TGT_OBC:
            if cmd == I.GL_OBC_GET_HK and len(data) == I.GL_HK_LEN:
                return {"uptime_s": u("<I", data, I.GL_HK_OFS_UPTIME_S)[0],
                        "obc_mode": MODE_NAMES.get(data[I.GL_HK_OFS_OBC_MODE]),
                        "comm_flags": data[I.GL_HK_OFS_COMM_FLAGS], "vbatt_mV": u("<H", data, I.GL_HK_OFS_VBATT)[0],
                        "ibus_mA": u("<h", data, I.GL_HK_OFS_IBUS)[0], "pbus_mW": u("<H", data, I.GL_HK_OFS_PBUS)[0],
                        "cpu_temp_C": u("<b", data, I.GL_HK_OFS_CPU_TEMP)[0],
                        "disk_free_pct": data[I.GL_HK_OFS_DISK_FREE], "lux": u("<H", data, I.GL_HK_OFS_LUX)[0]}
            if cmd == I.GL_OBC_GET_SLAVE_TLM and len(args) == 2:
                return _tlm(args[0], args[1], data)
            if cmd == I.GL_OBC_FILE_START and len(data) == I.GL_FS_LEN:
                return arq.parse_start_info(data)
        elif target == I.GL_TGT_EPS:
            if cmd == I.GL_EPS_GET and len(data) == I.GL_EPS_LEN:
                return {"vbatt_mV": u("<H", data, I.GL_EPS_OFS_VBATT)[0],
                        "current_mA": u("<h", data, I.GL_EPS_OFS_IBUS)[0],
                        "power_mW": u("<H", data, I.GL_EPS_OFS_PBUS)[0],
                        "low_battery": bool(data[I.GL_EPS_OFS_LOW_BATT]), "pyro_fires": data[I.GL_EPS_OFS_PYRO_FIRES]}
            if cmd == I.GL_EPS_GET_STATE:
                from OBC.EPS.EPS import decode_state
                return decode_state(data)
        else:
            if cmd == I.ICD_CMD_GET_STATUS and len(data) == I.ICD_GET_STATUS_RESP_LEN:
                return {"mode": MODE_NAMES.get(data[I.ICD_STATUS_OFS_MODE]), "flags": data[I.ICD_STATUS_OFS_FLAGS],
                        "faults": u("<H", data, I.ICD_STATUS_OFS_FAULTS)[0],
                        "uptime_s": u("<I", data, I.ICD_STATUS_OFS_UPTIME_S)[0]}
            if cmd == I.ICD_CMD_GET_VERSION and len(data) >= 5:
                return {"fw": f"{data[0]}.{data[1]}.{data[2]}", "icd": f"{data[3]}.{data[4]}"}
            if cmd == I.ICD_CMD_GET_TELEMETRY and len(args) == 1:
                return _tlm(target, args[0], data)
            if target == I.GL_TGT_ADCS and cmd == I.ADCS_CMD_GET_CONFIG:
                return AdcsClient(_Canned(data)).config()
            if target == I.GL_TGT_TTC and cmd == I.TTC_CMD_GET_RADIO:
                return TtcClient(_Canned(data)).get_radio()
    except (ValueError, struct.error, IndexError, ground.PacketError) as e:
        return {"hex": data.hex(), "decode_error": str(e)}
    return {"hex": data.hex()} if data else {}


def event_name(target: int, cmd: int) -> str:
    special = {I.GL_EV_RADIO_REVERTED: "RADIO_REVERTED", I.GL_EV_BOOT: "BOOT", I.GL_EV_NV_BLANK: "NV_BLANK"}
    if cmd in special:
        return special[cmd]
    for v, (c, _, _) in EVERBS.get(TARGET_NAMES.get(target, ""), {}).items():
        if c == cmd:
            return f"{TARGET_NAMES[target]}_{v}"
    return f"0x{cmd:02X}"


# ------------------------------------------------------------------ the station

@dataclass
class Result:
    seq: int = 0
    status: Optional[int] = None       # None: no ACK
    data: Optional[bytes] = None       # None: TLM parts missing
    total_len: int = 0
    events: List[dict] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.status == I.ICD_ST_OK


class Station:
    # Waits, in seconds. An OBC command goes TT&C queue -> OBC poll (1 s) -> TT&C
    # queue -> listen gap and airtime; a FILE burst ahead of it adds tens of seconds.
    CMD_WAIT = 15.0          # per try
    TLM_WAIT = 10.0          # after the last part, for the next one
    ECMD_WAIT = 2.0          # per try: one 200-byte block in flight (1.6 s) + the ACK
    ECMD_TRIES = 10
    BURST_QUIET = 6.0        # no FILE packet this long: the burst is over

    def __init__(self, radio, key_dir: Path = KEY_DIR, log_path: Optional[Path] = None,
                 out: Callable[[str], None] = print, radio_cfg: Optional[RadioCfg] = None):
        self.radio, self.key_dir, self.out = radio, key_dir, out
        self.log = open(log_path, "a") if log_path else None
        self.radio_cfg = radio_cfg or RadioCfg()
        self.counters = {I.GL_T_CMD: ground.CounterStore(key_dir / "ground_counter"),
                         I.GL_T_ECMD: ground.CounterStore(key_dir / "ttc_counter")}
        self.keys = {}
        self.file_rx: Optional[arq.FileReceiver] = None
        self.early_file: List[bytes] = []   # FILE blocks that came with the FILE_START ACK
        self.last_file_rx = 0.0
        self.show_beacons = True
        self.listeners: List[Callable[[dict], None]] = []   # called with every decoded packet (watch)
        self.events: List[dict] = []   # recent EVENTs: a report can arrive while the ACK is awaited
        radio.configure(self.radio_cfg)

    # -- keys, sequence numbers
    def key(self, ptype: int) -> bytes:
        if ptype not in self.keys:
            name = "ground_key" if ptype == I.GL_T_CMD else "ttc_key"
            try:
                self.keys[ptype] = ground.load_key(self.key_dir / name)
            except (OSError, ground.PacketError) as e:
                raise SystemExit(f"no usable {name} in {self.key_dir} ({e}). Run: python3 OBC/scripts/keygen.py")
        return self.keys[ptype]

    def next_seq(self) -> int:
        f = self.key_dir / "gs_seq"
        try:
            s = (int(f.read_text()) + 1) & 0xFF
        except (OSError, ValueError):
            s = secrets.randbelow(256)
        f.write_text(str(s))
        return s

    # -- packets in and out
    def _log(self, direction: str, raw: bytes, **kw) -> None:
        if self.log:
            self.log.write(json.dumps({"t": time.time(), "dir": direction, "hex": raw.hex(), **kw}) + "\n")
            self.log.flush()

    def send(self, pkt: bytes) -> None:
        self._log("tx", pkt)
        self.radio.send(pkt)

    def pump(self, timeout: float) -> List[dict]:
        """Receive for `timeout` s. Every packet is decoded, logged, fed to a file
        transfer if one is running, and EVENTs and beacons are printed."""
        got = []
        for raw, rssi, snr, ferr in self.radio.poll(timeout):
            try:
                d = ground.parse_downlink(raw)
            except ground.PacketError:
                d = {"type": "INVALID"}
            d.update(rssi=rssi, snr=snr)
            self._log("rx", raw, rssi=rssi, snr=snr, freq_err_hz=ferr, type=d["type"])
            if d["type"] == "FILE":
                if self.file_rx is not None:
                    self.file_rx.feed(raw)
                else:
                    self.early_file = self.early_file[-63:] + [raw]
                self.last_file_rx = self.radio.now()
            elif d["type"] == "EVENT":
                self.events = self.events[-31:] + [d]
                self.out("  EVENT " + json.dumps(event_view(d)))
            elif d["type"].startswith("BEACON") and self.show_beacons:
                self.out(f"  {d['type']} rssi {rssi} snr {snr:g}")
            for fn in self.listeners:
                fn(d)
            got.append(d)
        return got

    # -- one command, with retransmission
    def command(self, target: int, cmd: int, args: bytes = b"", emergency: bool = False,
                tries: Optional[int] = None, wait: Optional[float] = None) -> Result:
        ptype = I.GL_T_ECMD if emergency else I.GL_T_CMD
        seq = self.next_seq()
        pkt = ground.build_cmd(seq, target, cmd, args, key=self.key(ptype),
                               counter=self.counters[ptype].next(), ptype=ptype)
        tries = tries or (self.ECMD_TRIES if emergency else 3)
        wait = wait or (self.ECMD_WAIT if emergency else self.CMD_WAIT)

        def mine(d):
            return d["seq"] == seq and d["target"] == target and d["cmd"] == cmd

        res = Result(seq=seq)
        for attempt in range(1, tries + 1):
            self.out(f"-> {'ecmd' if emergency else 'cmd'} {TARGET_NAMES.get(target, target)} 0x{cmd:02X} "
                     f"args {args.hex() or '-'} seq {seq} (try {attempt})")
            self.send(pkt)  # the same packet: the satellite answers a repeat from its ACK cache
            end = self.radio.now() + wait
            parts: List[dict] = []
            ack = None
            while self.radio.now() < end:
                for d in self.pump(min(0.5, max(0.0, end - self.radio.now()))):
                    if d["type"] == "ACK" and mine(d) and d["emergency"] == emergency and ack is None:
                        ack = d
                        end = max(end, self.radio.now() + self.TLM_WAIT)  # room for its TLM parts
                    elif d["type"] == "TLM" and mine(d) and not emergency:
                        parts.append(d)
                        end = max(end, self.radio.now() + self.TLM_WAIT)
                if ack is not None:
                    res.status, res.total_len = ack["status"], ack["total_len"]
                    res.data = ground.reassemble([ack] + parts)
                    if res.data is not None:
                        return res
            if ack is not None:
                return res  # ACK in, some TLM parts never came: data stays None
        return res

    # -- printing a result
    def report(self, target: int, cmd: int, args: bytes, r: Result, emergency: bool = False) -> int:
        if r.status is None:
            self.out("no ACK")
            return 2
        self.out(f"<- {st_name(r.status)}")
        if r.data is None:
            self.out(f"   incomplete answer: {r.total_len} bytes announced, TLM parts missing")
            return 1
        info = describe(target, cmd, args, r.data, emergency)
        if info:
            self.out(json.dumps(info, indent=2))
        return 0 if r.ok else 1

    # -- emergency command with its execution report
    def emergency(self, target: int, cmd: int, args: bytes, event_wait: Optional[float] = None) -> int:
        r = self.command(target, cmd, args, emergency=True)
        rc = self.report(target, cmd, args, r, emergency=True)
        if target == I.GL_TGT_TTC and cmd == I.GL_E_RADIO_DEFAULTS and r.ok:
            self.radio_cfg = RadioCfg(power_dbm=self.radio_cfg.power_dbm)  # TT&C sends the EVENT on the defaults: follow it
            self.radio.configure(self.radio_cfg)
        if r.ok and r.data == bytes([I.GL_EA_REPORT_FOLLOWS]):
            rc = self.wait_event(target, cmd, r.seq, event_wait)
        return rc

    def wait_event(self, target: int, cmd: int, seq: int, wait: Optional[float]) -> int:
        """After REPORT_FOLLOWS: the EVENT with the result."""
        if wait is None:
            wait = 30.0
        self.out(f"   waiting up to {wait:.0f} s for the EVENT")
        end = self.radio.now() + wait
        backlog = list(self.events)   # already received, e.g. together with the ACK
        while self.radio.now() < end:
            for d in backlog + self.pump(0.5):
                if d["type"] != "EVENT" or d["ecmd_seq"] != seq or d["source"] != "ecmd":
                    continue
                if d["target"] == target and d["cmd"] == cmd:
                    return 0 if d["result"] == I.ICD_ST_OK else 1
            backlog = []
        self.out("   no EVENT")
        return 2

    # -- file download (Selective Repeat, ICD section 11)
    def get_file(self, image: int, thumb: bool, out_path: Path, rounds: int = 60) -> int:
        args = struct.pack("<HB", image, 1 if thumb else 0)
        self.early_file = []
        r = self.command(I.GL_TGT_OBC, I.GL_OBC_FILE_START, args)
        if not r.ok or r.data is None:
            return self.report(I.GL_TGT_OBC, I.GL_OBC_FILE_START, args, r) or 1
        info = arq.parse_start_info(r.data)
        self.out(f"<- file: {info['size']} bytes, {info['blocks']} blocks of {info['block']}, window {info['window']}")
        rx = arq.FileReceiver(info)
        for raw in self.early_file:   # the burst starts right behind the ACK
            rx.feed(raw)
        self.early_file = []
        self.file_rx, self.last_file_rx = rx, self.radio.now()
        t0, stuck, have = self.radio.now(), 0, -1
        beacons, self.show_beacons = self.show_beacons, False
        try:
            for _ in range(rounds):
                while self.radio.now() - self.last_file_rx < self.BURST_QUIET:  # until the burst ends
                    self.pump(0.5)
                self.out(f"   {len(rx.got)}/{rx.blocks} blocks, {self.radio.now() - t0:.0f} s")
                # Every FILE_ACK is a new request (fresh counter), never a repeat of the last one.
                a = self.command(I.GL_TGT_OBC, I.GL_OBC_FILE_ACK, rx.ack_args(), tries=1)
                self.last_file_rx = self.radio.now()
                if rx.done:
                    break
                if a.ok and a.data[:1] == b"\x00":
                    self.out("   the satellite closed the transfer before it was complete")
                    return 1
                stuck = stuck + 1 if len(rx.got) == have else 0
                have = len(rx.got)
                if stuck >= 5:
                    self.out("   no progress in 5 rounds: giving up (FILE_ABORT)")
                    self.command(I.GL_TGT_OBC, I.GL_OBC_FILE_ABORT, bytes([rx.xfer]), tries=1)
                    return 2
            data = rx.data()  # checks the CRC-32
        except ground.PacketError as e:
            self.out(f"   {e}")
            return 1
        finally:
            self.file_rx, self.show_beacons = None, beacons
        out_path.write_bytes(data)
        dt = max(1e-9, self.radio.now() - t0)
        self.out(f"saved {out_path} ({len(data)} bytes, CRC-32 ok, {dt:.0f} s, {len(data) / dt:.0f} B/s, "
                 f"{rx.duplicates} duplicate blocks)")
        return 0


def event_view(d: dict) -> dict:
    return {"no": d["no"], "source": d["source"], "what": event_name(d["target"], d["cmd"]),
            "target": TARGET_NAMES.get(d["target"], d["target"]), "result": st_name(d["result"]),
            "ecmd_seq": d["ecmd_seq"], "detail": d["detail"], "sat_uptime_s": d["uptime_s"]}


# ------------------------------------------------------------------ CLI

def add_actions(sub) -> None:
    ls = sub.add_parser("listen", help="print every packet")
    ls.add_argument("seconds", nargs="?", type=float, default=0, help="0 = until Ctrl+C")
    for word in ("cmd", "ecmd"):
        c = sub.add_parser(word, help="command through the OBC" if word == "cmd" else "emergency command (TT&C)")
        c.add_argument("target", choices=list(TARGETS))
        c.add_argument("verb")
        c.add_argument("args", nargs="*")
        if word == "ecmd":
            c.add_argument("--event-wait", type=float, help="seconds to wait for the EVENT report")
    f = sub.add_parser("get-file", help="download an image (Selective Repeat)")
    f.add_argument("image", nargs="?", type=int, default=0, help="0 = newest, else counting back")
    f.add_argument("--thumb", action="store_true", help="the EXIF thumbnail only (fast)")
    f.add_argument("-o", "--out", type=Path, help="output file")
    sub.add_parser("verbs", help="list every command")
    w = sub.add_parser("watch", help="live screen from beacons and telemetry requested in turn")
    w.add_argument("--period", type=float, default=WATCH_PERIOD_S,
                   help=f"seconds between requests (default {WATCH_PERIOD_S:g}, at least {WATCH_MIN_PERIOD_S:g})")
    w.add_argument("--cycles", type=int, default=0, help="stop after this many requests (0 = until Ctrl+C)")
    w.add_argument("--plain", action="store_true", help="print the requests and answers, no live screen")
    w.add_argument("--log-dir", type=Path, default=Path("live_data"))


# watch: one request per period, in turn. Each answer is 1-2 downlink packets
# (about 0.3-0.6 s on air at SF9), so 10 s keeps the satellite near 6 % airtime
# with the beacons, inside the licence-free 10 %.
WATCH_PERIOD_S = 10.0
WATCH_MIN_PERIOD_S = 5.0
WATCH_ROTATION = [                     # (verb, args, live-state part)
    ("eps", "state", [], "eps"),
    ("obc", "tlm", ["adcs", "0"], "adcs.sensors"),
    ("obc", "tlm", ["adcs", "2"], "adcs.control"),
    ("obc", "tlm", ["adcs", "4"], "adcs.sun"),
    ("obc", "tlm", ["ttc", "0"], "ttc.radio"),
    ("obc", "tlm", ["adcs", "1"], "adcs.sun_mtq"),
]


def watch(st: Station, period: float, cycles: int, plain: bool, log_dir: Path,
          live: Optional[LiveState] = None) -> int:
    period = max(period, WATCH_MIN_PERIOD_S)
    live = live or LiveState(clock=st.radio.now)
    scr = Screen(plain)
    if not plain:
        st.out = live.note                 # the command lines go to the message area
    st.show_beacons = False

    def redraw():
        scr.draw(render(live, "CubeSat live (LoRa)", f"radio, one request every {period:g} s",
                        stale_s=period * len(WATCH_ROTATION)))

    def on_packet(d: dict) -> None:
        if d["type"].startswith("BEACON"):
            live.from_beacon(d)
            log_record(log_dir, d)
            redraw()
    st.listeners.append(on_packet)
    n = 0
    try:
        while cycles == 0 or n < cycles:
            start = st.radio.now()
            tgt_name, verb, args, part = WATCH_ROTATION[n % len(WATCH_ROTATION)]
            cmd, raw_args = build(VERBS, tgt_name, verb, args)
            tgt = TARGETS[tgt_name]
            r = st.command(tgt, cmd, raw_args, tries=1, wait=max(period - 1.0, 4.0))
            if r.ok and r.data is not None:
                d = describe(tgt, cmd, raw_args, r.data)
                if part == "eps":
                    live.from_eps_state(d)
                else:
                    live.put(part, d)
                log_record(log_dir, {"part": part, **d})
                if plain:
                    print(f"{part}: {json.dumps(d)}", flush=True)
            else:
                live.note(f"{tgt_name} {verb} {' '.join(args)}: {'no answer' if r.status is None else st_name(r.status)}")
            redraw()
            n += 1
            if cycles and n >= cycles:
                break
            while (left := period - (st.radio.now() - start)) > 0.05:   # radio clocks tick in ms
                st.pump(min(1.0, left))
                redraw()
    except KeyboardInterrupt:
        pass
    finally:
        st.listeners.remove(on_packet)
    return 0


def run_action(st: Optional[Station], a) -> int:
    if a.action == "verbs":
        print(verbs_text())
        return 0
    if a.action == "listen":
        st.out("listening (Ctrl+C to stop)")
        end = st.radio.now() + a.seconds if a.seconds else None
        beacons, st.show_beacons = st.show_beacons, False   # printed in full below instead
        try:
            while end is None or st.radio.now() < end:
                for d in st.pump(1.0):
                    if d["type"] != "EVENT":          # pump() already printed EVENTs
                        st.out("  " + json.dumps(d))
        except KeyboardInterrupt:
            pass
        finally:
            st.show_beacons = beacons
        return 0
    if a.action in ("cmd", "ecmd"):
        table = VERBS if a.action == "cmd" else EVERBS
        try:
            cmd, args = build(table, a.target, a.verb, a.args)
        except ValueError as e:
            st.out(str(e))
            return 64
        tgt = TARGETS[a.target]
        if a.action == "ecmd":
            return st.emergency(tgt, cmd, args, a.event_wait)
        return st.report(tgt, cmd, args, st.command(tgt, cmd, args))
    if a.action == "get-file":
        out = a.out or Path(f"img_{time.strftime('%Y%m%d_%H%M%S')}{'_thumb' if a.thumb else ''}.jpg")
        return st.get_file(a.image, a.thumb, out)
    if a.action == "shell":
        return shell(st)
    if a.action == "watch":
        return watch(st, a.period, a.cycles, a.plain, a.log_dir)
    return 64


def shell(st: Station) -> int:
    ap = argparse.ArgumentParser(prog="", add_help=False, exit_on_error=False)
    sub = ap.add_subparsers(dest="action", required=True)
    add_actions(sub)
    w = sub.add_parser("wait")
    w.add_argument("seconds", type=float)
    print("shell: cmd / ecmd / get-file / listen [s] / wait <s> / verbs / quit")
    while True:
        st.pump(0.0)
        try:
            line = input("gs> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line in ("quit", "exit"):
            return 0
        try:
            a = ap.parse_args(shlex.split(line))
        except (argparse.ArgumentError, SystemExit, ValueError) as e:
            print(f"? {e}" if str(e) else "?")
            continue
        try:
            if a.action == "wait":
                st.pump(a.seconds)
            else:
                rc = run_action(st, a)
                if rc:
                    print(f"(exit {rc})")
        except KeyboardInterrupt:
            print("^C")


def sim_keys() -> Path:
    """--sim: throw-away keys. The simulated TT&C has the public test key built in."""
    d = Path(tempfile.mkdtemp(prefix="gs_keys_"))
    (d / "ground_key").write_text(secrets.token_hex(32) + "\n")
    (d / "ttc_key").write_text(SimRadio.SIM_TTC_KEY.hex() + "\n")
    for f in ("ground_key", "ttc_key"):
        (d / f).chmod(0o600)
    return d


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--port", help="serial port of the LilyGO bridge (/dev/ttyUSB0, /dev/ttyACM0, COM5)")
    g.add_argument("--sim", action="store_true", help="simulated satellite in this process")
    ap.add_argument("--sim-obc-hung", action="store_true", help="--sim with the OBC never running")
    ap.add_argument("--key-dir", type=Path, default=KEY_DIR)
    ap.add_argument("--log", type=Path, help="packet log (default KEY_DIR/gs_log.jsonl; none with --sim)")
    ap.add_argument("--power", type=int, default=I.TTC_POWER_DEFAULT_DBM, help="transmit power, dBm")
    sub = ap.add_subparsers(dest="action", required=True)
    add_actions(sub)
    sub.add_parser("shell", help="stay connected and type commands")
    a = ap.parse_args(argv)
    if a.action == "verbs":
        return run_action(None, a)
    if a.sim_obc_hung:
        a.sim = True
    if not (a.sim or a.port):
        ap.error("one of --port or --sim is required")
    if a.sim:
        key_dir = sim_keys()
        radio = SimRadio(key_dir, obc_hung=a.sim_obc_hung)
        log = a.log
    else:
        key_dir = a.key_dir.expanduser()
        radio = SerialRadio(a.port)
        log = a.log or key_dir / "gs_log.jsonl"
    st = Station(radio, key_dir, log, radio_cfg=RadioCfg(power_dbm=a.power))
    return run_action(st, a)


if __name__ == "__main__":
    sys.exit(main())
