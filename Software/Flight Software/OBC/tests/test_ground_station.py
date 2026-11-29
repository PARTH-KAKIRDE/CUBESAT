"""ground/gs.py against the simulated satellite (OBC app + ADCS/TT&C firmware), and
against a scripted radio for the timing cases."""
import importlib.util
import struct
import sys
from pathlib import Path

import pytest

import icd_defs as I
from OBC.comms import ground

SOFTWARE = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("gs", SOFTWARE / "ground" / "gs.py")
gs = importlib.util.module_from_spec(_spec)
sys.modules["gs"] = gs
_spec.loader.exec_module(gs)


def quiet(_):
    pass


@pytest.fixture
def station(sim_lib, tmp_path, monkeypatch):
    """A station on the simulated satellite. SimRadio builds its own SimLib; point it at the session one."""
    import OBC.factory as factory
    real = factory.build_sim
    monkeypatch.setattr(factory, "build_sim", lambda cfg, seed=1, sim=None: real(cfg, seed, sim_lib))
    keys = gs.sim_keys()
    radio = gs.SimRadio(keys)
    return gs.Station(radio, keys, tmp_path / "log.jsonl", out=quiet)


def test_cmd_with_tlm_parts(station):
    """EPS GET_STATE is 24 bytes: an ACK with 15 and one TLM part. Nothing is cut short."""
    r = station.command(I.GL_TGT_EPS, I.GL_EPS_GET_STATE)
    assert r.ok and r.total_len == I.GL_EPSS_LEN and len(r.data) == I.GL_EPSS_LEN
    d = gs.describe(I.GL_TGT_EPS, I.GL_EPS_GET_STATE, b"", r.data)
    assert d["vbatt_mV"] > 6000


def test_forwarded_telemetry_is_decoded(station):
    cmd, args = gs.build(gs.VERBS, "ttc", "tlm", ["0"])
    r = station.command(I.GL_TGT_TTC, cmd, args)
    assert r.ok and gs.describe(I.GL_TGT_TTC, cmd, args, r.data)["beacon_period_s"] > 0
    cmd, args = gs.build(gs.VERBS, "obc", "tlm", ["adcs", "0"])
    r = station.command(I.GL_TGT_OBC, cmd, args)
    assert r.ok and len(gs.describe(I.GL_TGT_OBC, cmd, args, r.data)["gyro_dps"]) == 3


def test_ecmd_and_its_event(station):
    assert station.emergency(I.GL_TGT_TTC, I.GL_E_PING, b"") == 0
    # The line-release EVENT can come with the ACK: it is not missed.
    k = struct.pack("<I", I.GL_REBOOT_KEY)
    assert station.emergency(I.GL_TGT_ADCS, I.GL_E_ADCS_RESET, k) == 0
    assert any(e["cmd"] == I.GL_E_ADCS_RESET and e["source"] == "ecmd" for e in station.events)
    assert station.emergency(I.GL_TGT_OBC, I.GL_E_OBC_RESET, k) == 0          # then OBC_BACK
    assert any(e["cmd"] == I.GL_EV_OBC_BACK for e in station.events)


def test_counters_are_separate_and_persisted(station):
    station.command(I.GL_TGT_OBC, I.GL_OBC_PING)
    station.command(I.GL_TGT_TTC, I.GL_E_PING, emergency=True)
    a = (station.key_dir / "ground_counter").read_text()
    b = (station.key_dir / "ttc_counter").read_text()
    assert int(a) > 0 and int(b) > 0
    assert station.command(I.GL_TGT_OBC, I.GL_OBC_PING).ok
    assert int((station.key_dir / "ground_counter").read_text()) > int(a)


class Lossy:
    """Wraps a radio and drops the first copy of some FILE blocks."""

    def __init__(self, inner, lose):
        self.inner, self.lose, self.seen = inner, set(lose), set()
        self.now, self.send, self.configure = inner.now, inner.send, inner.configure

    def poll(self, t):
        out = []
        for p in self.inner.poll(t):
            if p[0][I.GL_OFS_TYPE] == I.GL_T_FILE:
                k = struct.unpack_from("<H", p[0], I.GL_FILE_OFS_BLOCK)[0]
                if k in self.lose and k not in self.seen:
                    self.seen.add(k)
                    continue
            out.append(p)
        return out


def test_file_download_with_losses(station, tmp_path):
    station.radio = Lossy(station.radio, {0, 3, 7, 14})
    out = tmp_path / "img.jpg"
    assert station.get_file(0, False, out) == 0
    assert out.read_bytes() == gs.sim_image()


class Scripted:
    """A radio that delivers given packets at given times after each send."""

    def __init__(self, script):
        self.t, self.script, self.sent, self.due = 0.0, script, [], []

    def now(self):
        return self.t

    def configure(self, c):
        pass

    def send(self, pkt):
        self.sent.append(pkt)
        for dt, make in self.script.pop(0) if self.script else []:
            self.due.append((self.t + dt, make(pkt)))

    def poll(self, timeout):
        self.t += timeout
        out = [(p, -100, 5.0, 0) for at, p in self.due if at <= self.t]
        self.due = [(at, p) for at, p in self.due if at > self.t]
        return out


def _beacon(_):
    return ground._seal(bytes([I.GL_SAT_ID, I.GL_T_BEACON_TTC, 1]) + bytes(I.GL_BT_LEN - 5))


def test_a_beacon_does_not_cut_the_wait_short(tmp_path):
    """The old tool stopped listening 0.5 s after any packet; an ACK 6 s later was lost."""
    def ack(pkt):
        return ground.build_ack(pkt[I.GL_OFS_SEQ], I.GL_TGT_OBC, I.GL_OBC_PING, I.ICD_ST_OK)[0]
    keys = gs.sim_keys()
    radio = Scripted([[(0.5, _beacon), (6.0, ack)]])
    st = gs.Station(radio, keys, None, out=quiet)
    r = st.command(I.GL_TGT_OBC, I.GL_OBC_PING)
    assert r.ok and len(radio.sent) == 1


def test_only_the_matching_ack_counts(tmp_path):
    """Same SEQ but another command (e.g. an old cached ACK): ignored, then retried."""
    def other(pkt):
        return ground.build_ack(pkt[I.GL_OFS_SEQ], I.GL_TGT_OBC, I.GL_OBC_GET_HK, I.ICD_ST_OK)[0]

    def right(pkt):
        return ground.build_ack(pkt[I.GL_OFS_SEQ], I.GL_TGT_OBC, I.GL_OBC_PING, I.ICD_ST_OK)[0]
    keys = gs.sim_keys()
    radio = Scripted([[(1.0, other)], [(1.0, right)]])
    st = gs.Station(radio, keys, None, out=quiet)
    r = st.command(I.GL_TGT_OBC, I.GL_OBC_PING)
    assert r.ok and len(radio.sent) == 2
    assert radio.sent[0] == radio.sent[1]          # a retry is the same packet (answered from the ACK cache)


def test_missing_tlm_part_is_reported_not_truncated(tmp_path):
    def ack(pkt):
        return ground.build_ack(pkt[I.GL_OFS_SEQ], I.GL_TGT_EPS, I.GL_EPS_GET_STATE, I.ICD_ST_OK,
                                bytes(I.GL_EPSS_LEN))[0]          # the ACK only, its TLM part lost
    keys = gs.sim_keys()
    radio = Scripted([[(1.0, ack)]])
    st = gs.Station(radio, keys, None, out=quiet)
    r = st.command(I.GL_TGT_EPS, I.GL_EPS_GET_STATE)
    assert r.status == I.ICD_ST_OK and r.data is None
    assert st.report(I.GL_TGT_EPS, I.GL_EPS_GET_STATE, b"", r) == 1


def test_every_verb_builds_a_valid_command():
    key = bytes(range(32))
    sample = {"mode": ["safe"], "tlm": ["0"], "file_abort": ["1"], "pyro_fire": ["500"], "bdot_gain": ["1000"],
              "detumble_thresh": ["100", "300", "60"], "bdot_timing": ["500", "50"], "mag_offset": ["1", "2", "3"],
              "gyro_offset": ["1", "2", "3"], "sun_config": ["10", "4000"], "sun_disabled": ["0"],
              "mtq": ["100", "0", "0", "1000"], "beacon_period": ["30"], "burn_fire": ["1000"],
              "silence": ["10"], "burn": ["1000"], "power_cycle": ["5"], "watchdog": ["10"]}
    for table, ptype in ((gs.VERBS, I.GL_T_CMD), (gs.EVERBS, I.GL_T_ECMD)):
        for tgt, verbs in table.items():
            for v in verbs:
                a = sample.get(v, [])
                if (tgt, v) == ("obc", "tlm"):
                    a = ["adcs", "0"]
                cmd, args = gs.build(table, tgt, v, a)
                pkt = ground.build_cmd(1, gs.TARGETS[tgt], cmd, args, key=key, counter=200, ptype=ptype)
                assert ground.check(pkt)


def test_radio_cfg_line_matches_the_icd():
    line = gs.RadioCfg().line().split()
    assert line[0] == "CFG"
    assert int(line[1]) == I.TTC_FREQ_UP_DEFAULT_HZ and int(line[2]) == I.TTC_FREQ_DOWN_DEFAULT_HZ
    assert line[3:] == [str(I.TTC_SF_DEFAULT), "125", str(I.TTC_CR_DEFAULT), str(I.TTC_POWER_DEFAULT_DBM),
                        f"{I.TTC_SYNC_DEFAULT:02x}"]
