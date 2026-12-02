"""First-stage SCI of ``nr/sidelink.py``: decided per transmission, half duplex, combining of retransmissions.

The SCI SINR is the power density of a transmission on its first subchannel
(the PSCCH) over the density of every other transmission covering that
subchannel, plus the noise. A receiver combines the data of the transmissions
it can locate: those whose SCI it decoded (``own``, the default, TS 38.214
Sec. 8.3), or also those announced by the decoded SCI of the previous one
(``located``). The data outcome never feeds back into the MAC, so runs that
differ only in the combining rule have the same transmissions.
"""

import numpy as np
import pytest

from wilabv2xsim.config import load_config
from wilabv2xsim.simulation import Simulation, run
from wilabv2xsim.traffic import Packet

IDEAL_CHANNEL = {"path_loss": {"model": "constant", "loss_db": 80}, "shadowing_std_db": 0}


def _cfg(n_nodes, *, duration=2.0, seed=1, size=300, **tech):
    return load_config({
        "simulation": {"duration_s": duration, "warmup_s": 0.0, "seed": seed},
        "scenario": {"type": "fixed", "n_nodes": n_nodes},
        "traffic": {"interval": {"type": "periodic", "period_s": 0.1},
                    "size": {"type": "fixed", "bytes": size}, "delay_budget_s": 0.1},
        "channel": IDEAL_CHANNEL,
        "technology": {"type": "nr_sidelink", "mcs": 7, "sl_subchannel_size": 10, **tech},
    })


def _highway(**tech):
    return load_config("nr_sbsps_highway", {"simulation.duration_s": 1.5, "simulation.warmup_s": 0.5,
                                            **{f"technology.{k}": v for k, v in tech.items()}})


def _three_attempts(mode, sinr_share, sci_ok):
    """Feed three transmissions of one packet of node 0 to ``_receive``; the one that decodes it at node 1."""
    s = Simulation(_cfg(3, scheduling="sb_ds", n_transmissions=3, pssch_combining=mode, size=100))
    tech, ue = s.tech, s.tech.ue[0]
    ue.packet = Packet(0, 0, 100, 0, 10**8)
    ue.pending_slots = [1, 2, 3]
    for slot in ue.pending_slots:       # booked as the MAC does: an SCI announces the next one where it is booked
        tech._book(slot, 0, ue.packet.pid, 0, 1)
    thr = 10 ** (tech.phy.sinr_threshold_db(1) / 10)
    no_hd = np.zeros(3, dtype=bool)
    for k, slot in enumerate([1, 2, 3]):
        sinr = np.array([0.0, sinr_share[k] * thr, 0.0])
        ok = np.array([False, sci_ok[k], False])
        tech._receive(0, slot, sinr, ok, no_hd, np.zeros(3), 0, 1)
        if ue.received[0]:       # receivers of node 0 are nodes 1 and 2
            return k + 1
    return None


@pytest.mark.parametrize("mode, expected", [("own", None), ("located", 3)])
def test_only_transmissions_the_receiver_can_locate_are_combined(mode, expected):
    # SCI decoded only at the second transmission; each carries 0.6 of the data threshold.
    # own: only the second counts (0.6). located: the second announced the third (1.2).
    assert _three_attempts(mode, [0.6, 0.6, 0.6], [False, True, False]) == expected


def test_located_means_announced_by_the_previous_transmission():
    # SCI decoded only at the first transmission: it announces the second, not the third (0.4 + 0.4 < 1)
    assert _three_attempts("located", [0.4, 0.4, 0.4], [True, False, False]) is None


@pytest.mark.parametrize("mode", ["own", "located"])
def test_no_decoded_sci_means_no_data(mode):
    # the data of each transmission alone would be enough, but no SCI is decoded
    assert _three_attempts(mode, [1.5, 1.5, 1.5], [False, False, False]) is None


@pytest.mark.parametrize("margin_db, received", [(2.0, False), (-2.0, True)])
def test_sci_sinr_is_not_summed_over_transmissions(margin_db, received):
    """Two nodes, no interference, three transmissions: the SCI threshold just above or below its SINR.

    Above, no single SCI is decoded, so nothing is received, although three summed SCI SINRs would pass.
    """
    probe = Simulation(_cfg(2, scheduling="sb_ds", n_transmissions=3, size=100))
    t = probe.tech
    sci_db = 10 * np.log10(10 ** ((23 + 3 + 3 - 80) / 10) / t.phy.subchannels_for(800) / t.noise_sub_mw)
    m = run(_cfg(2, scheduling="sb_ds", n_transmissions=3, size=100, min_sci_sinr_db=float(sci_db + margin_db))
            ).metrics
    assert m.prr_total.sum() > 0
    assert (m.prr_rx.sum() == m.prr_total.sum()) if received else m.prr_rx.sum() == 0


@pytest.mark.parametrize("mode", ["own", "located"])
def test_node_transmitting_in_a_slot_decodes_neither_sci_nor_data_of_it(mode):
    """With the SCI threshold at -inf ("always decodable") half duplex still applies, to data and SCI."""
    s = Simulation(_cfg(60, size=100, scheduling="sb_sps", n_transmissions=2, min_sci_sinr_db=float("-inf"),
                        pssch_combining=mode, duration=1.5))
    calls = {}
    original = s.tech._receive

    def spy(node, slot, sinr, sci_ok, half_duplex, *rest):
        calls.setdefault(slot, []).append((node, sinr.copy(), sci_ok.copy()))
        return original(node, slot, sinr, sci_ok, half_duplex, *rest)

    s.tech._receive = spy
    s.run()
    shared = 0
    for txs in calls.values():
        nodes = [c[0] for c in txs]
        shared += len(nodes) > 1
        for _, sinr, ok in txs:
            assert not ok[nodes].any()
            assert (sinr[nodes] == 0).all()
    assert shared > 0


def test_combining_rule_changes_no_mac_decision_and_orders_the_prr():
    res = {mode: run(_highway(n_transmissions=3, pssch_combining=mode)).metrics for mode in ("own", "located")}
    assert res["own"].counters == res["located"].counters
    assert (res["own"].prr_total == res["located"].prr_total).all()
    assert (res["own"].prr_rx <= res["located"].prr_rx).all()
    assert res["own"].prr_rx.sum() < res["located"].prr_rx.sum()


def test_one_transmission_is_the_same_under_both_rules():
    prr = [run(_highway(pssch_combining=m)).metrics.prr_rx for m in ("own", "located")]
    assert (prr[0] == prr[1]).all()
