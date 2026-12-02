"""Nodes that enter and leave during a run.

A scripted provider (:class:`Roster`) puts nodes at fixed positions on a line
and changes which ones are present at given times. The tests check the rules
of a changing population: a node generates packets only while present, its
first packet comes within one interval of its entry, a receiver counts only
while present, a node that comes back keeps its node id, the packets in the
MAC of a node that leaves are censored, a transmission on air when its node
leaves is cut (NR) or ends without an outcome (802.11p), and every packet is
accounted for. The shadowing of the links between nodes that stay is carried
over unchanged.
"""

import numpy as np
import pytest

from wilabv2xsim.channel import Channel, PathLoss
from wilabv2xsim.config import load_config
from wilabv2xsim.ieee80211p.mac import TX
from wilabv2xsim.mobility import MobilityProvider, check_provider
from wilabv2xsim.simulation import Simulation

S = 1_000_000_000
IDEAL_CHANNEL = {"path_loss": {"model": "constant", "loss_db": 80}, "shadowing_std_db": 0}
X = [0.0, 50.0, 100.0, 150.0, 200.0, 250.0]
ROSTER = [(0, {0, 1, 2, 3}), (1 * S, {0, 1, 2, 3, 4, 5}), (2 * S, {1, 3, 4, 5}),
          (3 * S, {0, 1, 3, 4, 5}), (4 * S, {3, 4})]


class Roster(MobilityProvider):
    """Nodes at fixed positions on a line; the ones present change at given times."""

    def __init__(self, x, roster, leave=None):
        self.x = np.asarray(x, dtype=float)
        self.roster = sorted(roster, key=lambda r: r[0])
        self.leave = leave          # leave(t, ids) -> ids that leave now, for good
        self.gone: set[int] = set()
        self._set(0)

    def present(self, t):
        return {i for i in [r for t0, r in self.roster if t0 <= t][-1] if i not in self.gone}

    def _set(self, t):
        if self.leave is not None:
            self.gone |= set(self.leave(t, self.present(t)))
        self.ids = np.array(sorted(self.present(t)), dtype=np.int64)
        self.positions = np.column_stack([self.x[self.ids], np.zeros(len(self.ids))])
        self.velocities = np.zeros((len(self.ids), 2))

    def _move_to(self, time_ns):
        self._set(time_ns)
        return np.array([], dtype=np.int64)


def _cfg(technology, *, duration=5.0, update=0.1, size=300, **traffic):
    return load_config({
        "simulation": {"duration_s": duration, "warmup_s": 0.0, "seed": 3, "position_update_s": update},
        "scenario": {"type": "fixed", "n_nodes": 1},     # replaced by the provider
        "traffic": {"size": {"type": "fixed", "bytes": size}, **traffic},
        "channel": IDEAL_CHANNEL,
        "technology": technology,
    })


TECHNOLOGIES = [
    {"type": "nr_sidelink", "scheduling": "sb_sps"},
    {"type": "nr_sidelink", "scheduling": "sb_sps", "n_transmissions": 2, "sl_prob_resource_keep": 0.8},
    {"type": "nr_sidelink", "scheduling": "sb_ds", "n_transmissions": 3},
    {"type": "nr_sidelink", "scheduling": "sb_sps", "n_transmissions": 2, "sl_reevaluation_enable": True},
    {"type": "ieee80211p"},
]


def _record(s):
    """Generations (node, time) and outcomes (source, generated, receivers, success, rx_time, recorded)."""
    gens, outs = [], []
    on_packet, outcome = s.tech.on_packet, s.metrics.outcome

    def spy_packet(pkt):
        gens.append((pkt.source, pkt.generated_ns))
        return on_packet(pkt)

    def spy_outcome(source, generated, receivers, distances, success, rx_time):
        outs.append((source, generated, np.array(receivers), np.array(success),
                     np.broadcast_to(rx_time, np.shape(success)).copy(), s.sim.now))
        return outcome(source, generated, receivers, distances, success, rx_time)

    s.tech.on_packet, s.metrics.outcome = spy_packet, spy_outcome
    return gens, outs


def test_the_roster_follows_the_mobility_contract():
    check_provider(lambda: Roster(X, ROSTER), step_ns=S // 10, steps=50)


@pytest.mark.parametrize("technology", TECHNOLOGIES)
def test_nodes_generate_and_receive_only_while_present(technology):
    p = Roster(X, ROSTER)
    s = Simulation(_cfg(technology), mobility=p)
    gens, outs = _record(s)
    r = s.run()
    c = r.metrics.counters
    assert c["generated"] == len(outs) + c["in_mac_at_end"] + c.get("in_mac_at_exit", 0)
    for node, t in gens:
        assert node in p.present(t)                      # the node ids are the identities here
    assert {n for n, t in gens if 2 * S <= t < 3 * S} == {1, 3, 4, 5}
    assert {n for n, t in gens if t >= 3 * S} >= {0}     # back after leaving, with its node id
    for n in (4, 5):                                    # entered at 1 s: first packet within one period
        assert 1 * S < min(t for k, t in gens if k == n) <= 1 * S + S // 10
    for source, generated, receivers, success, rx_time, _ in outs:
        assert source not in receivers
        for rx, ok, t in zip(receivers, success, rx_time):
            if ok:      # decided at the end of a slot or frame, before a change at the same instant
                assert rx in p.present(t - 1)
    received = sum(o[3].sum() for o in outs)
    assert received > 0.9 * sum(len(o[2]) for o in outs)              # an ideal channel


@pytest.mark.parametrize("technology", [TECHNOLOGIES[0], TECHNOLOGIES[3]])
def test_a_node_that_leaves_on_air(technology):
    """Node 1 leaves at the first position update that finds it transmitting. NR: the update period
    is not a whole number of slots, so updates fall inside slots and the transmission is cut; 802.11p:
    long frames, which end without an outcome."""
    hit, last_slot = [], [None]       # last slot in which node 1 transmitted (NR)
    s = None

    def on_air(t, ids):
        if s is None or 1 not in ids:
            return ()
        if technology["type"] == "ieee80211p":
            busy = s.tech.state[1] == TX
        else:
            busy = last_slot[0] is not None and \
                last_slot[0] * s.tech.slot_ns < t < (last_slot[0] + 1) * s.tech.slot_ns
        if busy:
            hit.append(t)
            return (1,)
        return ()

    p = Roster(X[:3], [(0, {0, 1, 2})], leave=on_air)
    kw = {"size": 2000} if technology["type"] == "ieee80211p" else {}
    tech = {**technology, "mcs": 0} if technology["type"] == "ieee80211p" else \
        {**technology, "reselection_counter": [1000, 1000]}
    s = Simulation(_cfg(tech, duration=45.0, update=0.10025, **kw), mobility=p)
    if technology["type"] != "ieee80211p":
        slot_start = s.tech._slot_start

        def spy_slot_start(slot):
            pid = s.tech.booked.get(slot, {}).get(1, (None,))[0]
            pkt = s.tech.ue[1].packet
            if pid is not None and pkt is not None and pkt.pid == pid:
                last_slot[0] = slot
            return slot_start(slot)
        s.tech._slot_start = spy_slot_start
    gens, outs = _record(s)
    r = s.run()
    c = r.metrics.counters
    assert len(hit) == 1 and c["in_mac_at_exit"] >= 1
    assert c["generated"] == len(outs) + c["in_mac_at_end"] + c["in_mac_at_exit"]
    assert not [o for o in outs if o[0] == 1 and o[5] >= hit[0]]   # the packet on air has no outcome
    assert not [o for o in outs if 1 in o[2] and o[1] > hit[0]]     # and node 1 receives nothing new


def test_a_reevaluation_booked_before_a_node_left_never_acts_after_it_comes_back():
    """Node 1 leaves at 1 s and comes back at 1.2 s. Its tokens after the return are all above those
    booked before it left, so a re-evaluation still queued from before never matches its new packet."""
    p = Roster(X[:3], [(0, {0, 1, 2}), (1 * S, {0, 2}), (6 * S // 5, {0, 1, 2})])
    s = Simulation(_cfg({"type": "nr_sidelink", "scheduling": "sb_ds", "sl_reevaluation_enable": True},
                        duration=3.0), mobility=p)
    tokens = []
    book = s.tech._book_reevaluation

    def spy(node, ue, now_slot):
        book(node, ue, now_slot)
        if node == 1:
            tokens.append((s.sim.now, ue.reeval_token))

    s.tech._book_reevaluation = spy
    r = s.run()
    before = [k for t, k in tokens if t < 1 * S]
    after = [k for t, k in tokens if t >= 6 * S // 5]
    assert before and after and min(after) > max(before)
    assert r.metrics.counters["reevaluations"] > 0


def test_shadowing_of_the_links_that_stay_is_carried_over():
    ch = Channel(np.random.default_rng(1), PathLoss(model="constant"), shadowing_std_db=3.0)
    pos = np.column_stack([np.arange(4) * 10.0, np.zeros(4)])
    d = np.abs(pos[:, None, 0] - pos[None, :, 0])
    before = ch.update(pos, d, 0.0).gain_db.copy()
    # node 1 left, node 3 stays (now index 2), and a new node is at index 3
    keep = np.array([0, 2, 3, -1])
    pos2 = np.vstack([pos[[0, 2, 3]], [[100.0, 0.0]]])
    d2 = np.abs(pos2[:, None, 0] - pos2[None, :, 0])
    after = ch.update(pos2, d2, 0.0, previous_index=keep).gain_db
    assert np.array_equal(after[:3, :3], before[np.ix_([0, 2, 3], [0, 2, 3])])   # nobody moved
    assert np.array_equal(after, after.T) and not np.isin(after[3, :3], before).any()
