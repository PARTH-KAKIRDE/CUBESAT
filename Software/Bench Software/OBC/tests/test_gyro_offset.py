"""Gyro zero-rate offset, OBC + real (bench) ADCS firmware in simulation.

The bench ADCS measures the offset itself in the 5 s after boot when the board
is still, and has no telemetry page for it (page 3 answers BAD_PARAM). The OBC
only sends a manual value: [adcs] gyro_offset from obc.toml, or one set from
the ground, re-sent after every ADCS reset. The result is checked on page 0,
which reports the gyro with the offset removed."""
import struct

import icd_defs as I  # noqa: E402
from icd_link import SlaveError, SlaveLink  # noqa: E402
from OBC.comms.bus import SimBus  # noqa: E402
from OBC.comms.slaves import AdcsClient  # noqa: E402
from OBC.factory import build_sim  # noqa: E402

from .test_obc_sim import acks_for, cmd, run, uplink_and_wait

BIAS_DPS = (2.0, -1.5, 1.0)                     # |bias| 2.69 dps: above the 2.00 dps "detumbled" limit
BIAS_LSB = [round(b * I.ADCS_GYRO_LSB_PER_DPS_X10 / 10) for b in BIAS_DPS]   # 131, -98, 66


def probe(sim):
    return AdcsClient(SlaveLink(SimBus(sim), I.ICD_ADDR_ADCS, "probe"))


def reboot_adcs(sim, rate=(0.0, 0.0, 0.0)):
    sim.lib.sim_adcs_set_rate_dps(*rate)
    sim.lib.sim_adcs_set_gyro_bias_dps(*BIAS_DPS)
    sim.lib.sim_reset_slave(I.ICD_ADDR_ADCS)


def gyro_lsb(sim):
    """Page 0 gyro (offset removed), in LSB, with the board still."""
    return [round(v * I.ADCS_GYRO_LSB_PER_DPS_X10 / 10) for v in probe(sim).sensors()["gyro_dps"]]


def close_to(a, b, tol=4):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_still_boot_is_calibrated_by_adcs_alone(cfg, sim_lib):
    app, sim = build_sim(cfg, sim=sim_lib)
    reboot_adcs(sim)                                    # on the bench: still
    app.start()
    run(app, 8)
    sim.lib.sim_adcs_set_rate_dps(0.0, 0.0, 0.0)
    assert close_to(gyro_lsb(sim), [0, 0, 0])           # bias removed by ADCS's own measurement
    try:
        probe(sim).telemetry_raw(3)
        raise AssertionError("page 3 should not exist on the bench ADCS")
    except SlaveError:
        pass


def test_boot_while_moving_keeps_the_bias(cfg, sim_lib):
    app, sim = build_sim(cfg, sim=sim_lib)
    reboot_adcs(sim, rate=(10.0, -8.0, 6.0))            # moving: ADCS keeps no offset
    app.start()
    run(app, 8)
    sim.lib.sim_adcs_set_rate_dps(0.0, 0.0, 0.0)
    run(app, 1)
    assert close_to(gyro_lsb(sim), BIAS_LSB)


def test_manual_value_is_sent_and_resent_after_a_reset(cfg, sim_lib):
    cfg["adcs"]["gyro_offset"] = BIAS_LSB
    app, sim = build_sim(cfg, sim=sim_lib)
    reboot_adcs(sim, rate=(10.0, -8.0, 6.0))
    app.start()
    run(app, 8)
    sim.lib.sim_adcs_set_rate_dps(0.0, 0.0, 0.0)
    run(app, 1)
    assert close_to(gyro_lsb(sim), [0, 0, 0])
    reboot_adcs(sim, rate=(10.0, -8.0, 6.0))            # reset while moving
    run(app, 8)                                         # the OBC re-sends the manual value
    sim.lib.sim_adcs_set_rate_dps(0.0, 0.0, 0.0)
    run(app, 1)
    assert close_to(gyro_lsb(sim), [0, 0, 0])


def test_ground_override_is_forwarded_and_survives_a_reset(cfg, sim_lib):
    app, sim = build_sim(cfg, sim=sim_lib)
    app.start()
    run(app, 2)
    out = uplink_and_wait(app, sim, cmd(70, I.GL_TGT_ADCS, I.ADCS_CMD_SET_GYRO_OFFSET, struct.pack("<hhh", *BIAS_LSB)))
    assert acks_for(out, 70)[0]["status"] == I.ICD_ST_OK
    reboot_adcs(sim, rate=(10.0, -8.0, 6.0))            # moving: ADCS alone would keep no offset
    run(app, 8)
    sim.lib.sim_adcs_set_rate_dps(0.0, 0.0, 0.0)
    run(app, 1)
    assert close_to(gyro_lsb(sim), [0, 0, 0])           # the ground's value, re-sent after the reset
    # Out of range is refused by ADCS and reported to the ground.
    out = uplink_and_wait(app, sim, cmd(71, I.GL_TGT_ADCS, I.ADCS_CMD_SET_GYRO_OFFSET,
                                        struct.pack("<hhh", I.ADCS_GYRO_OFS_MAX + 1, 0, 0)))
    assert acks_for(out, 71)[0]["status"] == I.ICD_ST_BAD_PARAM
