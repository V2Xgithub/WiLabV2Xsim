"""NR sidelink MAC rules that the analytical tests cannot see.

Each test checks one rule of ``nr/sidelink.py``. An internal stress test in
October 2026 found these rules broken (a new packet inheriting the previous
transmission, the keep decided too late, reservations reused past their
deadline, the start of the nodes, and the half duplex of the SCI), and the
review of 4 November 2026 moved them to the standard: the packet reaches the MAC at the end of its slot of generation;
the selection window is [n+T1, n+T2] from that slot, where T2 bounds the
start of a transmission and the delay budget its reception; every booked
transmission of a reused reservation fits the window; the reselection
counter follows TS 38.321 (keep drawn at counter 1, counter drawn again at
0); the first packets are spread over the start window; a node that
transmits decodes no SCI.
"""

import math
import warnings

import numpy as np
import pytest

from wilabv2xsim import traffic as traffic_module
from wilabv2xsim.config import load_config
from wilabv2xsim.nr import sidelink
from wilabv2xsim.nr.mode2 import Sci
from wilabv2xsim.simulation import Simulation, run
from wilabv2xsim.traffic import FixedSize, Periodic, Traffic

SLOT_NS = 500_000  # 30 kHz
IDEAL_CHANNEL = {"path_loss": {"model": "constant", "loss_db": 80}, "shadowing_std_db": 0}
APERIODIC = {"type": "aperiodic", "min_interval_s": 0.05, "mean_extra_s": 0.05}


def _sensed(*, slot, start, length, rri_slots, rsrp_dbm, reserved=()):
    """What a node keeps of a decoded SCI: its content and the RSRP the node measured on it."""
    return Sci(slot=slot, start=start, length=length, rri_slots=rri_slots, reserved=reserved), rsrp_dbm


def _cfg(n_nodes, *, interval=None, budget=0.1, duration=6.0, seed=1, size=300, **tech):
    return load_config({
        "simulation": {"duration_s": duration, "warmup_s": 0.0, "seed": seed},
        "scenario": {"type": "fixed", "n_nodes": n_nodes},
        "traffic": {"interval": interval or {"type": "periodic", "period_s": 0.1},
                    "size": {"type": "fixed", "bytes": size}, "delay_budget_s": budget},
        "channel": IDEAL_CHANNEL,
        "technology": {"type": "nr_sidelink", "mcs": 7, "sl_subchannel_size": 10, **tech},
    })


def _spy(obj, name, before):
    """Call ``before(*args)`` ahead of every call of the method ``obj.name``."""
    original = getattr(obj, name)

    def wrapper(*args):
        before(*args)
        return original(*args)

    setattr(obj, name, wrapper)


@pytest.mark.parametrize("scheduling", ["sb_ds", "sb_sps"])
@pytest.mark.parametrize("n_tx", [1, 2, 3])
def test_every_packet_has_one_outcome_and_a_possible_delay(scheduling, n_tx):
    """Aperiodic traffic with T2 longer than the shortest interval, so packets replace each other.

    A packet reaches the MAC at the end of its slot of generation: no
    transmission is credited to a packet generated while it was on air (the
    earliest transmission is the next slot, so every delay exceeds one slot,
    0.5 ms at 30 kHz), and every generated packet has exactly one outcome or
    is still in the MAC at the end.
    """
    with pytest.warns(UserWarning, match="shortest generation interval"):
        s = Simulation(_cfg(40, interval=APERIODIC, scheduling=scheduling, n_transmissions=n_tx,
                            sl_prob_resource_keep=0.8 if scheduling == "sb_sps" else 0.0, t2_ms=100))
    outcomes = []
    _spy(s.metrics, "outcome", lambda *a: outcomes.append(a[0]))
    r = s.run()
    m = r.metrics
    assert m.counters["replaced_before_completion"] + m.counters["dropped_before_tx"] > 0  # the case is exercised
    assert m.counters["generated"] == len(outcomes) + s.tech.pending()
    one_slot = int(0.5 / m.delay_bin_ms)  # bins below one slot
    assert m.delay_hist[:one_slot].sum() == 0
    assert m.delay_hist.sum() > 0


@pytest.mark.parametrize("n_tx", [1, 3])
def test_reused_reservation_never_books_after_the_deadline(n_tx):
    """SB-SPS, aperiodic traffic, budget and T2 of 50 ms, RRI of 100 ms (defect 8).

    A reservation is reused only if all its transmissions fit the window:
    none is booked in or before the slot of generation, none starts after
    generation + T2 or ends after the deadline, and no reception arrives
    after the budget.
    """
    s = Simulation(_cfg(60, interval=APERIODIC, budget=0.05, scheduling="sb_sps", n_transmissions=n_tx,
                        sl_prob_resource_keep=0.8, t2_ms=50, rri_ms=100))
    booked = []

    def check(slot, node, *booking):
        pkt = s.tech.ue[node].packet
        booked.append((slot, s.sim.now // SLOT_NS, pkt.generated_ns, pkt.deadline_ns))

    _spy(s.tech, "_book", check)
    m = s.run().metrics
    b = np.array(booked)
    assert len(b) > 0
    assert (b[:, 0] >= b[:, 2] // SLOT_NS + 1).all()           # n + T1, T1 = 1 slot
    assert (b[:, 0] >= b[:, 1]).all()                          # never in the past
    assert ((b[:, 0] + 1) * SLOT_NS <= b[:, 3]).all()          # the slot ends by the deadline
    assert (b[:, 0] * SLOT_NS <= b[:, 2] + 50_000_000).all()   # and starts by generation + T2
    assert m.delay_hist[int(50 / m.delay_bin_ms):].sum() == 0
    assert m.counters["selections"] < m.counters["generated"]  # reservations are reused


@pytest.mark.parametrize("scheduling", ["sb_ds", "sb_sps"])
def test_t2_equal_to_the_period_replaces_nothing(scheduling):
    """Periodic traffic, T2 equal to the period, budget twice the period (point 1.1 of the review).

    The last slot of the window is n + T2 and can be the slot in which the
    next packet of the node is generated; that packet reaches the MAC when
    the slot ends, so nothing is replaced, with no need for a T2 one slot
    shorter than the period. No transmission goes beyond that slot (with
    SB-DS, which selects for every packet, some use it), and no delay
    exceeds T2 by one slot or more.
    """
    s = Simulation(_cfg(80, budget=0.2, scheduling=scheduling, n_transmissions=2,
                        sl_prob_resource_keep=0.8 if scheduling == "sb_sps" else 0.0, t2_ms=100, duration=8.0))
    beyond = []    # booked slot minus the slot of generation, minus T2 in slots

    def check(slot, node, *booking):
        beyond.append(slot - s.tech.ue[node].packet.generated_ns // SLOT_NS - 200)

    _spy(s.tech, "_book", check)
    m = s.run().metrics
    assert m.counters["replaced_before_completion"] == 0
    assert m.counters["dropped_before_tx"] == 0
    assert max(beyond) <= 0
    if scheduling == "sb_ds":
        assert max(beyond) == 0                                        # the slot n + T2 is used
    assert m.delay_hist[int(100.5 / m.delay_bin_ms) + 1:].sum() == 0   # at most T2 + one slot


def _windows(monkeypatch, first_ns, **overrides):
    """(first, last) of every selection of node 0, whose first packet is at ``first_ns``."""
    monkeypatch.setattr(traffic_module.Traffic, "first_ns",
                        lambda self, rng, node: first_ns if node == 0 else 10**13)
    seen, original = [], sidelink.select_resources

    def spy(**kw):
        seen.append((kw["first_slot"], kw["last_slot"]))
        return original(**kw)

    monkeypatch.setattr(sidelink, "select_resources", spy)
    r = Simulation(_cfg(2, interval={"type": "periodic", "period_s": 0.01}, duration=0.035, size=100,
                        scs_khz=15, t1_ms=0, t2_ms=10, scheduling="sb_ds", **overrides)).run()
    return seen, r.metrics


@pytest.mark.parametrize("first_ns", [123_000, 0])
def test_window_of_the_example(monkeypatch, first_ns):
    """1 ms slots, T1 = 0, T2 = 10 ms, a packet every 10 ms from 0.123 ms (or 0).

    The example of Vittorio: the window of the first packet is slots 1..10,
    the last one starting at 10 ms, and the packet generated at 10.123 ms
    gets 11..20. A budget equal to T2 bounds the reception, so its last slot
    is the one that ends by generation + budget: 1..9.
    """
    seen, m = _windows(monkeypatch, first_ns, budget=0.02)
    assert seen == [(1, 10), (11, 20), (21, 30), (31, 40)]
    assert m.counters["dropped_before_tx"] == 0
    seen, _ = _windows(monkeypatch, first_ns, budget=0.01)
    assert seen == [(1, 9), (11, 19), (21, 29), (31, 39)]


@pytest.mark.parametrize("aligned", [False, True])
@pytest.mark.parametrize("scheduling, n_tx", [("sb_ds", 1), ("sb_ds", 3), ("sb_sps", 1), ("sb_sps", 3)])
def test_no_packet_is_replaced_when_the_window_fits_the_interval(monkeypatch, aligned, scheduling, n_tx):
    """min(T2, budget) equal to the period: nothing replaced, also when every generation is a slot start."""
    if aligned:
        original = traffic_module.Traffic.first_ns
        monkeypatch.setattr(traffic_module.Traffic, "first_ns",
                            lambda self, rng, node: original(self, rng, node) // SLOT_NS * SLOT_NS)
    m = run(_cfg(60, budget=0.2, scheduling=scheduling, n_transmissions=n_tx, t2_ms=100,
                 sl_prob_resource_keep=0.8 if scheduling == "sb_sps" else 0.0)).metrics
    assert m.counters["replaced_before_completion"] == 0
    assert m.counters["dropped_before_tx"] == 0
    assert m.delay_hist[:int(0.5 / m.delay_bin_ms)].sum() == 0          # more than one slot
    assert m.delay_hist[int(100.5 / m.delay_bin_ms) + 1:].sum() == 0    # at most T2 + one slot


def _trace(s):
    """Run ``s`` and trace it.

    Returns the first transmissions (node, slot, counter, start, announces, selections so far),
    every transmission (node, slot, attempt, counter, start, announces of its packet, nodes that
    decoded its SCI) and the stored SCIs ((slot, start) -> announced RRI).
    """
    tx, every, sci, sel, cur, flag = [], [], {}, {}, {}, {}
    receive, schedule, select = s.tech._receive, s.tech._schedule, sidelink.select_resources

    def spy_receive(node, slot, sinr, sci_ok, *args):
        ue = s.tech.ue[node]
        start = int(args[2])                # half_duplex, prx_dbm, start, length
        if ue.attempt == 0:
            flag[node] = ue.counter > 1 or (ue.counter == 1 and bool(ue.keep))
            tx.append((node, slot, ue.counter, start, flag[node], sel.get(node, 0)))
        every.append((node, slot, ue.attempt, ue.counter, start, flag[node], int(sci_ok.sum())))
        return receive(node, slot, sinr, sci_ok, *args)

    def spy_schedule(node):
        cur["node"] = node
        return schedule(node)

    def spy_select(**kw):
        r = select(**kw)
        if r is not None:
            sel[cur["node"]] = sel.get(cur["node"], 0) + 1
        return r

    def spy_sci(**kw):
        sci[(kw["slot"], kw["start"])] = kw["rri_slots"]
        return original(**kw)

    s.tech._receive, s.tech._schedule = spy_receive, spy_schedule
    sidelink.select_resources, original = spy_select, sidelink.Sci
    sidelink.Sci = spy_sci
    try:
        s.run()
    finally:
        sidelink.Sci, sidelink.select_resources = original, select
    return tx, every, sci


@pytest.mark.parametrize("n_tx", [1, 2])
def test_reselection_counter_follows_ts38321(n_tx):
    """Counter decremented after the last transmission, keep drawn while it is 1, counter drawn again at 0.

    TS 38.321 Sec. 5.22.1.3.1a (decrement), 5.22.1.2 (the draw made "when
    SL_RESOURCE_RESELECTION_COUNTER was equal to 1", reselection at 0 if it
    is above p_keep) and 5.22.1.1 (at 0 and kept: new counter, same
    reservation; RRI 0 in the SCI if the reservation is not used for the next
    initial occasion). Periodic traffic with RRI, T2 and budget equal to the
    period, so the only reselections are those of the counter. Along the
    packets of each node the counter goes down by one per packet, and it does
    not change between the transmissions of a packet; the packet sent at
    counter 1 announces the period exactly when the resource is kept; a kept
    resource gets a new counter in [5, 15] on the same slot and subchannel.
    The SCI of every transmission, retransmissions included, announces the
    period exactly when its packet does.
    """
    p_keep, rri = 0.8, 200
    s = Simulation(_cfg(30, size=100, scheduling="sb_sps", n_transmissions=n_tx, sl_prob_resource_keep=p_keep,
                        t2_ms=100, rri_ms=100, duration=40.0, seed=3))
    tx, every, sci = _trace(s)
    decisions = kept = 0
    for node in range(30):
        mine = [t for t in tx if t[0] == node]
        assert 5 <= mine[0][2] <= 15
        for a, b in zip(mine, mine[1:]):
            same = b[5] == a[5]                       # no selection in between
            if same:
                assert b[1] == a[1] + rri and b[3] == a[3]
            if a[2] > 1:
                assert same and b[2] == a[2] - 1      # one decrement per packet, no draw
            else:                                     # a was sent at counter 1
                assert a[2] == 1 and 5 <= b[2] <= 15
                decisions += 1
                kept += same
                assert same == a[4]                   # kept iff a announced the period
    p = kept / decisions
    assert abs(p - p_keep) <= 4 * math.sqrt(p_keep * (1 - p_keep) / decisions), (p, decisions)
    first_counter = {}
    for node, slot, attempt, counter, *_ in every:
        if attempt == 0:
            first_counter[node] = counter
        assert counter == first_counter[node]           # the same counter for every transmission
    # every SCI with a single transmitter, decoded by someone: a missing record means "no period"
    senders = {}
    for t in every:
        senders.setdefault((t[1], t[4]), []).append(t)
    checked = [(sci.get(k, 0) > 0) == v[0][5] for k, v in senders.items() if len(v) == 1 and v[0][6] > 0]
    retx = sum(1 for v in senders.values() if len(v) == 1 and v[0][2] > 0)
    assert len(checked) > 1000 and all(checked)
    assert (retx > 1000) == (n_tx > 1)


def test_reselection_counter_range_can_be_set():
    """``reselection_counter`` replaces the range of TS 38.321: every draw is in it, every value is drawn.

    A draw is the counter of the first packet of a node and of each packet
    that follows one sent at counter 1 (p_keep = 0: a new selection). A range
    written backwards is rejected.
    """
    s = Simulation(_cfg(20, size=100, scheduling="sb_sps", t2_ms=100, rri_ms=100, duration=30.0, seed=3,
                        sl_prob_resource_keep=0.0, reselection_counter=[2, 4]))
    tx, _, _ = _trace(s)
    draws = []
    for node in range(20):
        mine = [t for t in tx if t[0] == node]
        draws += [mine[0][2]] + [b[2] for a, b in zip(mine, mine[1:]) if a[2] == 1]
        assert all(b[2] == a[2] - 1 for a, b in zip(mine, mine[1:]) if a[2] > 1)
    assert len(draws) > 1000 and set(draws) == {2, 3, 4}
    with pytest.raises(ValueError, match="above the largest"):
        _cfg(20, scheduling="sb_sps", reselection_counter=[15, 5])


def test_no_reuse_after_an_unannounced_occasion():
    """T2 longer than the interval and the RRI: packets are replaced between their transmissions.

    A replaced packet that went on air counts as sent (a choice that TS 38.321
    Sec. 5.22.1.3.1a NOTE 1 leaves to the UE), so its counter goes down: a
    reservation whose last SCI carried RRI 0 is never used again, and the
    counter cannot freeze.
    """
    iv = {"type": "aperiodic", "min_interval_s": 0.095, "mean_extra_s": 0.005}
    with pytest.warns(UserWarning):
        s = Simulation(_cfg(30, interval=iv, size=100, scheduling="sb_sps", n_transmissions=2,
                            sl_prob_resource_keep=0.8, t2_ms=150, rri_ms=100, budget=0.15, duration=30.0, seed=1))
    tx, _, _ = _trace(s)
    assert s.metrics.counters["replaced_before_completion"] > 100   # the case is exercised
    bad = pairs = 0
    for node in range(30):
        mine = [t for t in tx if t[0] == node]
        for a, b in zip(mine, mine[1:]):
            bad += b[5] == a[5] and not a[4]
            if b[5] == a[5] and a[2] > 1:     # same reservation: one decrement per packet sent,
                pairs += 1                     # replaced or not
                assert b[2] == a[2] - 1
    assert bad == 0 and pairs > 1000


def _reuses(tx, n_nodes):
    """Consecutive first transmissions of a node on the same reservation (no selection in between)."""
    pairs = []
    for node in range(n_nodes):
        mine = [t for t in tx if t[0] == node]
        pairs += [(a, b) for a, b in zip(mine, mine[1:]) if b[5] == a[5]]
    return pairs


@pytest.mark.parametrize("reselect_after", [None, 1, 2])
def test_occasions_with_nothing_to_send_are_skipped_up_to_sl_reselect_after(reselect_after):
    """A reservation goes on across periods in which no resource is used (TS 38.321 Sec. 5.22.1.2).

    Aperiodic traffic, 50 ms plus an exponential time of mean 50 ms, with a
    period of 100 ms: a packet often comes after an occasion has gone by. The
    reservation is reused at a later occasion, on the same subchannels, and
    each skipped period counts as an unused transmission opportunity: with
    sl-ReselectAfter = N, two packets share a reservation only if fewer than N
    periods went by unused between them (N = 1: never one). Absent
    (sl-ReselectAfter is optional in TS 38.331), skipped periods end nothing.
    The counter goes down by one per packet sent, whatever the periods skipped.
    """
    with pytest.warns(UserWarning):
        s = Simulation(_cfg(30, interval=APERIODIC, size=100, scheduling="sb_sps", rri_ms=100, t2_ms=100,
                            duration=20.0, seed=2, sl_reselect_after=reselect_after))
    tx, _, _ = _trace(s)
    rri = 200                                          # 100 ms in 0.5 ms slots
    pairs = _reuses(tx, 30)
    skipped = []
    for a, b in pairs:
        gap, rest = divmod(b[1] - a[1], rri)
        assert rest == 0 and gap >= 1 and b[3] == a[3]
        skipped.append(gap - 1)
        if a[2] > 1:
            assert b[2] == a[2] - 1
    assert len(pairs) > 1000
    if reselect_after is None:
        assert sum(k >= 2 for k in skipped) > 100      # long gaps are exercised
    else:
        assert max(skipped) < reselect_after
        assert (reselect_after == 1) or any(k == reselect_after - 1 for k in skipped)
    with pytest.raises(ValueError):
        _cfg(2, scheduling="sb_sps", sl_reselect_after=10)


@pytest.mark.parametrize("reselect_after, reused", [(None, True), (9, True), (8, False)])
def test_sl_reselect_after_counts_the_periods_skipped_between_packets(reselect_after, reused):
    """Packets every 900 ms on a reservation of 100 ms: 8 periods go by unused between two packets.

    The next packet finds its occasion 9 periods after the last one, inside its
    window. The reservation is reused with sl-ReselectAfter absent or n9, and
    with n8 every packet reselects.
    """
    with pytest.warns(UserWarning):    # the period of the reservation differs from the generation period
        s = Simulation(_cfg(20, interval={"type": "periodic", "period_s": 0.9}, size=100, scheduling="sb_sps",
                            rri_ms=100, duration=30.0, seed=1, sl_reselect_after=reselect_after))
    tx, _, _ = _trace(s)
    pairs = _reuses(tx, 20)
    assert all(b[1] - a[1] == 9 * 200 for a, b in pairs)
    assert (len(pairs) > 300) if reused else not pairs


@pytest.mark.parametrize("period_s, reused", [(1.0, True), (1.1, False)])
def test_a_second_without_transmissions_ends_the_reservation(period_s, reused):
    """TS 38.321 Sec. 5.22.1.2: reselection if nothing was sent on the reservation during the last second.

    With packets every 1.1 s the reservation, of 100 ms, is idle for more than
    a second before each packet, so every packet reselects, also with
    sl-ReselectAfter absent (null here: with the default 3, the ten periods
    skipped would end the reservation first). With packets every second on a
    reservation of 1000 ms, the last transmission is less than a second
    before the next packet, and the reservation is reused.
    """
    rri = 100 if period_s == 1.1 else None
    ctx = pytest.warns(UserWarning) if rri else warnings.catch_warnings()
    with ctx:
        s = Simulation(_cfg(20, interval={"type": "periodic", "period_s": period_s}, size=100,
                            scheduling="sb_sps", rri_ms=rri, duration=40.0, seed=1, sl_reselect_after=None))
    tx, _, _ = _trace(s)
    pairs = _reuses(tx, 20)
    assert (len(pairs) > 300) if reused else not pairs
    assert all(b[1] - a[1] == 2000 for a, b in pairs)


def test_counter_range_uses_the_ceilings_of_the_standard():
    """[5 k, 15 k] with k = ceil(100 / max(20, P)) for P below 100 ms (TS 38.321 Sec. 5.22.1.1)."""
    from wilabv2xsim.nr.mode2 import reselection_counter_range
    assert reselection_counter_range(100) == (5, 15)
    assert reselection_counter_range(50) == (10, 30)
    assert reselection_counter_range(30) == (20, 60)
    assert reselection_counter_range(99) == (10, 30)
    assert reselection_counter_range(10) == (25, 75)


@pytest.mark.slow
def test_keep_raises_prr_under_load():
    """150 co-located nodes on one subchannel: with the keep drawn at counter 1, p_keep = 0.8 helps (defect 2).

    With the keep drawn at counter 0 the last occasion before a kept
    resource was not announced, and here p_keep = 0.8 lowered the PRR by
    0.04-0.08; now it raises it by about 0.1 (0.05-0.17 over 8 seeds).
    """
    def prr(keep, seed):
        cfg = _cfg(150, size=300, scheduling="sb_sps", sl_prob_resource_keep=keep, t2_ms=100, duration=6.0,
                   seed=seed, sl_subchannel_size=50)
        cfg.simulation.warmup_s = 2.0
        return run(cfg).metrics.prr_within(10)

    gain = np.array([prr(0.8, s) - prr(0.0, s) for s in (1, 2, 3)])
    assert (gain > 0.03).all(), gain


def test_first_packets_spread_over_the_start_window():
    """The first packet of each node is uniform in [0, start_window_s), 1 s by default (defect 12)."""
    assert load_config().traffic.start_window_s == 1.0
    t = Traffic(Periodic(100_000_000), FixedSize(300), start_window_ns=1_000_000_000)
    rng = np.random.default_rng(1)
    first = np.array([t.first_ns(rng, k) for k in range(20_000)])
    assert first.min() >= 0 and first.max() < 1_000_000_000
    assert abs(first.mean() - 5e8) < 4 * 1e9 / math.sqrt(12 * len(first))
    # 400 nodes, 100 ms period, 0.5 s simulated: 1.5 packets per node on average
    # (5 if every node started within the first period)
    # packets per node: 0 with probability 0.5, k = 1..5 with probability 0.1 (mean 1.5, variance 3.25)
    m = run(_cfg(400, size=100, scheduling="sb_ds", duration=0.5)).metrics
    assert abs(m.counters["generated"] - 400 * 1.5) < 4 * math.sqrt(400 * 3.25)


def test_node_transmitting_in_a_slot_stores_no_reservation_from_it():
    """With min_sci_sinr_db = -inf ("SCI always decodable") half duplex still applies to sensing."""
    s = Simulation(_cfg(60, size=100, scheduling="sb_sps", min_sci_sinr_db=float("-inf"), t2_ms=100,
                        duration=3.0))
    s.run()
    clashes = 0
    for ue in s.tech.ue:
        own = set(ue.own_tx)
        clashes += sum(sci.slot in own for sci, _ in ue.sensed)
    assert clashes == 0
    # the case is exercised: some slots carry more than one transmission
    slots = [slot for ue in s.tech.ue for slot in ue.own_tx]
    assert len(slots) > len(set(slots))


def test_sensed_reservations_do_not_pile_up_between_selections():
    """A node forgets the SCIs its next selection could not use, also while it does not select.

    With ``sl_prob_resource_keep`` 1 no node ever selects again, and the lists were pruned only at a
    selection: every SCI ever decoded stayed in memory (19 nodes x 10 SCIs per second each).
    Pruning them on reception drops only what the next selection would drop, so the results
    are those of a run that never prunes early, bit for bit.
    """
    runs = {}
    for early in (True, False):
        with pytest.warns(UserWarning):     # CFG_NR_KEEP_NOT_3GPP
            s = Simulation(_cfg(20, size=100, scheduling="sb_sps", sl_prob_resource_keep=1.0, duration=10.0))
        if not early:
            for ue in s.tech.ue:
                ue.sensed_limit = 10**9
        s.run()
        runs[early] = s
    m, ref = runs[True].metrics, runs[False].metrics
    assert m.counters["selections"] == 20                       # no node selects twice
    assert max(len(ue.sensed) for ue in runs[False].tech.ue) > 1500    # the case is exercised
    assert max(len(ue.sensed) for ue in runs[True].tech.ue) <= 64
    assert m.counters == ref.counters and np.array_equal(m.prr_rx, ref.prr_rx)
    assert np.array_equal(m.delay_hist, ref.delay_hist) and np.array_equal(m.paoi_hist, ref.paoi_hist)


def test_pruning_on_reception_changes_no_selection():
    """The same check where nodes do select and re-evaluate: SB-SPS under load, two transmissions."""
    runs = {}
    for early in (True, False):
        s = Simulation(_cfg(60, size=100, scheduling="sb_sps", n_transmissions=2, duration=3.0,
                            sl_prob_resource_keep=0.0, sl_reevaluation_enable="new_selections"))
        if not early:
            for ue in s.tech.ue:
                ue.sensed_limit = 10**9
        s.run()
        runs[early] = s.metrics
    m, ref = runs[True], runs[False]
    assert m.counters["selections"] > 100 and m.counters["reevaluations"] > 50
    assert m.counters == ref.counters and np.array_equal(m.prr_rx, ref.prr_rx)
    assert np.array_equal(m.delay_hist, ref.delay_hist) and np.array_equal(m.paoi_hist, ref.paoi_hist)


def test_one_slot_interval_with_aligned_generations_loses_nothing(monkeypatch):
    """A packet every slot, each generated exactly at a slot start: each one is decided at the end of its slot.

    The packet of slot n + 1 is generated on the tick at which the packet of
    slot n is decided; it waits for its own decision instead of replacing it.
    """
    original = traffic_module.Traffic.first_ns
    monkeypatch.setattr(traffic_module.Traffic, "first_ns",
                        lambda self, rng, node: original(self, rng, node) // SLOT_NS * SLOT_NS)
    m = run(_cfg(10, interval={"type": "periodic", "period_s": 0.0005}, budget=0.001, t2_ms=0.5,
                 scheduling="sb_ds", half_duplex_exclusion=False, duration=0.5)).metrics
    assert m.counters["dropped_before_tx"] == 0
    assert m.counters["transmissions"] >= m.counters["generated"] - 2 * 10


def test_half_duplex_blocks_the_first_slot_of_the_window():
    """The window can start at the decision slot: a projected own transmission there must be excluded."""
    from wilabv2xsim.nr.mode2 import Mode2Params, _half_duplex_slots, select_resources
    params = Mode2Params(hd_rri_slots=(100, 200))
    assert 1000 in _half_duplex_slots([900], 1000, 3, params)
    picks = {select_resources(rng=np.random.default_rng(seed), now_slot=1000, first_slot=1000, last_slot=1003,
                              n_subchannels=1, length=1, n_tx=1, params=params, own_tx_slots=[900]).slots[0]
             for seed in range(200)}
    assert 1000 not in picks and picks == {1001, 1002, 1003}


def test_half_duplex_ignores_transmissions_older_than_the_sensing_window():
    """Step 5 of TS 38.214 Sec. 8.1.4 projects the slots not monitored in the sensing window only.

    Sensing window of 200 slots, decision at slot 1000: a transmission at slot 850 is in the
    window and its period of 200 slots excludes slot 1050; one at slot 500 is older, and its
    period of 600 slots must not exclude slot 1100. Before 28 November 2026 it did: the list of
    own transmissions was cut to the window only when the node transmitted again.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, _half_duplex_slots, candidate_set
    params = Mode2Params(sensing_slots=200, hd_rri_slots=(200, 600))
    assert _half_duplex_slots([500, 850], 1000, 200, params) == {1050, 1450}
    assert _half_duplex_slots([800], 1000, 200, params) == {1000, 1400}
    assert _half_duplex_slots([799], 1000, 200, params) == {1399}     # n - T0 (n = 999): still in the window
    assert _half_duplex_slots([798], 1000, 200, params) == set()      # one slot older: out of it
    cs = candidate_set(now_slot=1000, first_slot=1000, last_slot=1199, n_subchannels=2, length=1,
                       params=params, own_tx_slots=[500, 850])
    assert cs.candidates == 2 * 199 and not cs.contains(1050, 0) and cs.contains(1100, 0)


def test_the_sensing_window_starts_at_n_minus_t0():
    """TS 38.214 Sec. 8.1.4 step 2: the sensing window is [n - T0, n - T_proc,0).

    Sensing window of 200 slots, n = 10000 (the MAC decides at slot 10001). An SCI decoded in slot
    9800 = n - T0 with a period of 400 slots is kept and excludes slot 10200, the last of the window;
    one decoded a slot earlier is forgotten. Before 4 December 2026 slot n - T0 was forgotten too.
    """
    from types import SimpleNamespace
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    params = Mode2Params(t2_slots=200, sensing_slots=200)
    ue = SimpleNamespace(sensed=[_sensed(slot=s, start=0, length=1, rri_slots=400, rsrp_dbm=-80.0)
                                 for s in (9799, 9800)])
    sidelink.NrSidelink._prune(SimpleNamespace(mode2=params), ue, 10001)
    assert [sci.slot for sci, _ in ue.sensed] == [9800]
    cs = candidate_set(now_slot=10001, first_slot=10001, last_slot=10200, n_subchannels=1, length=1,
                       params=params, sensed=ue.sensed)
    assert not cs.contains(10200, 0) and int(cs.survivors.sum()) == 199


def test_half_duplex_projects_with_the_t2_of_step_6():
    """Step 5 of TS 38.214 Sec. 8.1.4 borrows condition 6 c, so it projects a slot not monitored
    ceil(T2 / P) times with the same T2 as step 6, counted from n.

    15 kHz (one slot per ms), n = 10000, T2 = 101 ms: window 10001..10101. The node transmitted in
    slot 9953; with the period of 50 ms the slot is projected to 10003, 10053 and 10103 (three
    times, ceil(101 / 50)). 10103 is past the window, but with SB-SPS (RRI 20 ms) the candidate
    10083 repeats there and is excluded: 91 candidates are left. Before 4 December 2026 step 5
    counted with T2 - 1, projected twice and kept 95.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, _half_duplex_slots, candidate_set
    params = Mode2Params(t2_slots=101, sensing_slots=1100,
                         hd_rri_slots=(50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000))
    assert 10103 in _half_duplex_slots([9953], 10001, 101, params)
    cs = candidate_set(now_slot=10001, first_slot=10001, last_slot=10101, n_subchannels=1, length=1,
                       params=params, own_tx_slots=[9953], rri_slots=20, reselection_counter=5)
    assert not cs.contains(10083, 0) and cs.candidates == 91


def test_every_repetition_of_the_candidate_is_checked_against_half_duplex():
    """Step 5 with SB-SPS (TS 38.214 Sec. 8.1.4, condition 6 c for j = 0 .. C_resel - 1): every future
    occurrence of the candidate counts, with no time limit.

    30 kHz, sensing window of 100 ms (200 slots), n = 10000, RRI 20 ms (40 slots), counter 5. The
    node transmitted in slot 9950; the period of 200 ms projects it to 10350, where the fourth
    repetition of the candidate 10190 falls. Before 4 December 2026 the half-duplex slots beyond
    now_slot + T0 = 10201 were ignored, and 10190 stayed. With the window of 1100 ms that limit is
    beyond every projection, and both exclude it.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    periods = tuple(2 * p for p in (50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000))
    for sensing in (200, 2200):
        params = Mode2Params(t2_slots=200, sensing_slots=sensing, hd_rri_slots=periods)
        cs = candidate_set(now_slot=10001, first_slot=10001, last_slot=10200, n_subchannels=1, length=1,
                           params=params, own_tx_slots=[9950], rri_slots=40, reselection_counter=5)
        assert not cs.contains(10190, 0), sensing


def test_recency_is_counted_from_the_slot_of_the_request():
    """TS 38.214 Sec. 8.1.4 condition 6 c repeats a reservation Q = ceil(T2 / P) times when P < T2
    and the SCI is at most one period old: n' - m <= P', counted from the slot of the request n.

    30 kHz, n = 10000 (the MAC decides at slot 10001), T2 = 200 slots, period 100 slots. An SCI
    decoded in slot 9900, exactly one period before n, is kept and repeats to 10000 and 10100, so
    10100 is excluded; the same holds for a slot the node did not monitor. Before 4 December 2026
    the age was counted from n + 1, as in WiLab: the SCI was forgotten (its first repetition, slot
    10000, had passed) and 10100 stayed a candidate.
    """
    from types import SimpleNamespace
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    params = Mode2Params(t2_slots=200, hd_rri_slots=(100,))
    ue = SimpleNamespace(sensed=[_sensed(slot=9900, start=0, length=1, rri_slots=100, rsrp_dbm=-80.0)])
    sidelink.NrSidelink._prune(SimpleNamespace(mode2=params), ue, 10001)
    assert len(ue.sensed) == 1
    window = dict(now_slot=10001, first_slot=10001, last_slot=10200, n_subchannels=1, length=1, params=params)
    cs = candidate_set(**window, sensed=ue.sensed)
    assert not cs.contains(10100, 0) and int(cs.survivors.sum()) == 199
    cs = candidate_set(**window, own_tx_slots=[9900])
    assert not cs.contains(10100, 0) and cs.candidates == 199


def test_short_sensing_window_excludes_nothing_for_older_transmissions():
    """A packet every 300 ms with a sensing window of 100 ms: the previous transmission of the node
    is out of the window at every selection, so half duplex excludes no candidate. Before, the
    period of 300 ms projected it on a slot of the window in nearly every selection."""
    s = Simulation(_cfg(2, interval={"type": "periodic", "period_s": 0.3}, scheduling="sb_ds",
                        sl_sensing_window_ms=100, duration=30.0))
    seen, original = [], sidelink.select_resources

    def spy(**kw):
        sel = original(**kw)
        seen.append((sel.candidates, (kw["last_slot"] - kw["first_slot"] + 1) * (kw["n_subchannels"] - kw["length"] + 1)))
        return sel

    sidelink.select_resources = spy
    try:
        s.run()
    finally:
        sidelink.select_resources = original
    assert len(seen) > 150 and all(candidates == total for candidates, total in seen)


def test_sensed_period_is_projected_over_the_whole_window():
    """T_scal of TS 38.214 Sec. 8.1.4 is T2, counted from the slot of generation n, not from the decision slot.

    n = 999, decision at 1000, window [1000, 1200]; an SCI decoded at 800 reserves every 200 slots: 1000
    and 1200 are both excluded.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, select_resources
    sensed = [_sensed(slot=800, start=0, length=1, rri_slots=200, rsrp_dbm=-50.0)]
    params = Mode2Params(t1_slots=1, sl_tx_percentage=0.1)
    picks = {select_resources(rng=np.random.default_rng(seed), now_slot=1000, first_slot=1000, last_slot=1200,
                              n_subchannels=1, length=1, n_tx=1, params=params, sensed=sensed).slots[0]
             for seed in range(400)}
    assert not picks & {1000, 1200}


def test_half_duplex_exclusion_of_the_whole_window_is_undone():
    """TS 38.214 Sec. 8.1.4, step 5a: a window that half duplex excludes whole is used whole, not abandoned."""
    import numpy as np
    from wilabv2xsim.nr.mode2 import Mode2Params, select_resources
    params = Mode2Params(hd_rri_slots=(200,))
    window = range(1001, 1011)
    common = dict(rng=np.random.default_rng(1), now_slot=1000, first_slot=1001, last_slot=1010,
                  n_subchannels=1, length=1, n_tx=1, params=params)
    blind_all = select_resources(**common, own_tx_slots=[s - 200 for s in window])
    assert blind_all is not None and blind_all.half_duplex_undone and blind_all.candidates == 10
    blind_some = select_resources(**common, own_tx_slots=[s - 200 for s in window[:5]])
    assert not blind_some.half_duplex_undone and blind_some.candidates == 5
    assert blind_some.slots[0] in window[5:]


def test_threshold_increase_counts_all_the_candidates_of_the_window():
    """TS 38.214 Sec. 8.1.4 step 7: the threshold rises while fewer than X% of M_total survive.

    Window 1001..1010 on one subchannel (M_total = 10). Half duplex excludes 1001..1005, SCIs at
    -100 dBm reserve 1006..1009: one resource survives the initial threshold, 10% of M_total. It
    would be enough against the 5 candidates left by half duplex (as in the MATLAB code before 7.0), but not
    against M_total: the threshold rises above -100 dBm and all of 1006..1010 survive.
    """
    import numpy as np
    from wilabv2xsim.nr.mode2 import Mode2Params, select_resources
    params = Mode2Params(hd_rri_slots=(200,), sl_thres_rsrp_dbm=-110.0)
    sensed = [_sensed(slot=s - 100, start=0, length=1, rri_slots=100, rsrp_dbm=-100.0)
              for s in range(1006, 1010)]
    sel = select_resources(rng=np.random.default_rng(1), now_slot=1000, first_slot=1001, last_slot=1010,
                           n_subchannels=1, length=1, n_tx=1, params=params, sensed=sensed,
                           own_tx_slots=[s - 200 for s in range(1001, 1006)])
    assert not sel.half_duplex_undone and sel.candidates == 5
    assert sel.threshold_dbm > -100.0 and sel.survivors == 5


def test_short_window_no_longer_loses_packets():
    """Before 19 November 2026: T2 = 5 ms on the ALOHA scenario failed 8% of the selections."""
    import warnings
    from wilabv2xsim.simulation import run
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = run("validation_aloha", {"simulation.duration_s": 3.0, "technology.t2_ms": 5})
    c = r.metrics.counters
    assert c["selection_failures"] == 0 and c["half_duplex_undone"] > 0
    assert "RUN_HALF_DUPLEX_UNDONE" in {d["code"] for d in r.diagnostics}


@pytest.mark.parametrize("n_sensed", [1, 40])
def test_an_rsrp_equal_to_the_threshold_does_not_exclude(n_sensed):
    """TS 38.214 Sec. 8.1.4 step 6 b excludes a resource whose RSRP is *higher than* the threshold.

    n = 10000, window 10001..10200 on one subchannel, SCIs with a period of 200 slots announcing
    the first ``n_sensed`` slots. At exactly -94 dBm they exclude nothing, at -93.9 dBm they
    exclude their slots: with one SCI the loop decides, with 40 (more than 32 announced resources)
    the vectorized count.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    params = Mode2Params(t2_slots=200, sl_thres_rsrp_dbm=-94.0)
    for rsrp, kept in ((-94.0, 200), (-93.9, 200 - n_sensed)):
        sensed = [_sensed(slot=9801 + k, start=0, length=1, rri_slots=200, rsrp_dbm=rsrp) for k in range(n_sensed)]
        cs = candidate_set(now_slot=10001, first_slot=10001, last_slot=10200, n_subchannels=1, length=1,
                           params=params, sensed=sensed)
        assert cs.threshold_dbm == -94.0 and int(cs.survivors.sum()) == kept


@pytest.mark.parametrize("n_slots", [20, 200])
def test_step_7_raises_the_threshold_as_far_as_it_takes(n_slots):
    """TS 38.214 Sec. 8.1.4 step 7 has no limit on the passes: the threshold rises until X% survive.

    Initial threshold -128 dBm, the lowest finite value of SL-Thres-RSRP, and every candidate of the
    window announced by an SCI received at -10 dBm. The threshold must reach -8 dBm, 40 increases,
    and then every candidate survives; it is the threshold reported. Before 4 December 2026 the
    search stopped after 40 passes at -11 dBm with no candidate left, as in WiLab. With 20 slots the
    loop decides, with 200 the vectorized count.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    params = Mode2Params(t2_slots=n_slots, sl_thres_rsrp_dbm=-128.0)
    sensed = [_sensed(slot=10001 - n_slots + k, start=0, length=1, rri_slots=n_slots, rsrp_dbm=-10.0)
              for k in range(n_slots)]
    cs = candidate_set(now_slot=10001, first_slot=10001, last_slot=10000 + n_slots, n_subchannels=1, length=1,
                       params=params, sensed=sensed)
    assert cs.threshold_dbm == -8.0 and int(cs.survivors.sum()) == n_slots


def _reference_candidates(*, now_slot, first_slot, last_slot, n_subchannels, length, params, own_tx_slots,
                          sensed, rri_slots, reselection_counter):
    """Steps 1-7 as written before 26 November 2026, loop by loop: the reference of the vectorized code."""
    from wilabv2xsim.nr.mode2 import _half_duplex_slots
    lo, hi = first_slot, last_slot
    n_slots, n_starts = hi - lo + 1, n_subchannels - length + 1
    available = np.ones((n_slots, n_starts), dtype=bool)
    if params.half_duplex_exclusion and len(own_tx_slots):
        blind = _half_duplex_slots(own_tx_slots, now_slot, hi - (first_slot - max(1, params.t1_slots)), params)
        for s in blind:
            if lo <= s <= hi:
                available[s - lo, :] = False
        if rri_slots > 0 and blind and reselection_counter > 0:
            for s in range(lo, hi + 1):
                if available[s - lo, 0]:
                    for i in range(1, 10 * reselection_counter):
                        t = s + i * rri_slots
                        if t in blind:
                            available[s - lo, :] = False
                            break
    m_total = n_slots * n_starts
    candidates = int(available.sum())
    undone = candidates < params.sl_tx_percentage / 100 * m_total
    if undone:
        available[:] = True
        candidates = m_total
    occupied = []
    for r, rsrp_dbm in sensed:
        q_max = 0
        if r.rri_slots > 0:
            t2 = hi - (first_slot - max(1, params.t1_slots))
            recent = now_slot - 1 - r.slot <= r.rri_slots
            q_max = math.ceil(t2 / r.rri_slots) if (r.rri_slots < t2 and recent) else 1
        # the resources of the SCI as received (the one it was sent on is in the past), and of the
        # same SCI taken as received again q periods later
        for q in range(q_max + 1):
            for s, a in ((r.slot, r.start),) + tuple(r.reserved):
                if lo <= s + q * r.rri_slots <= hi:
                    occupied.append((rsrp_dbm, s + q * r.rri_slots, a, r.length))
    top = max((o[0] for o in occupied), default=-math.inf)
    step = 0
    while True:     # step 7 until X% survive; at the strongest RSRP nothing is excluded, so it ends
        threshold = params.sl_thres_rsrp_dbm + step * params.threshold_step_db
        survivors = available.copy()
        for rsrp, s, a, ln in occupied:
            if rsrp > threshold:
                survivors[s - lo, max(0, a - length + 1):min(n_starts - 1, a + ln - 1) + 1] = False
        if (survivors.sum() >= params.sl_tx_percentage / 100 * m_total or not math.isfinite(threshold)
                or threshold >= top):
            break
        step += 1
    return survivors, threshold, candidates, undone


def _random_selection_case(rng, case):
    """A random window, pool, own transmissions and sensed SCIs: the arguments of ``candidate_set``.

    Also how many announced retransmissions are on other subchannels than their SCI.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params
    moved = 0
    now = 5000
    lo = now + int(rng.integers(0, 6))
    hi = lo + int(rng.integers(0, 220 if case % 2 else 30))    # short windows are the crowded ones
    n_sub = int(rng.integers(1, 11))
    length = int(rng.integers(1, n_sub + 1))
    rri = int(rng.choice([0, 40, 100, 200]))
    params = Mode2Params(t1_slots=int(rng.integers(1, 4)), half_duplex_exclusion=bool(rng.random() < 0.8),
                         hd_rri_slots=(100, 200, 400, 1000), sensing_slots=2200,
                         sl_tx_percentage=float(rng.choice([20, 35, 50])))
    own = sorted(set(int(x) for x in now - rng.integers(1, 2200, size=int(rng.integers(0, 25)))))
    if case % 5 == 0:   # transmissions one period before most of the window: step 5a undoes them
        own = sorted(set(own) | {lo + k - 100 for k in range(hi - lo + 1) if lo + k - 100 < now and rng.random() < 0.9})
    sensed = []
    for _ in range(int(rng.integers(0, 300))):
        a = int(rng.integers(0, n_sub)); ln = int(rng.integers(1, n_sub - a + 1))
        period = int(rng.choice([0, 40, 100, 200]))
        target = lo + int(rng.integers(0, hi - lo + 1))        # a slot of the window
        if period and rng.random() < 0.5:
            s = target - period * int(rng.integers(1, 3))       # its period lands in the window
        else:
            s = now - int(rng.integers(1, 1100))
        reserved = ()
        if rng.random() < 0.4:      # a retransmission in the window, half of them on other subchannels
            reserved = ((target, a if rng.random() < 0.5 else int(rng.integers(0, n_sub - ln + 1))),)
            moved += reserved[0][1] != a
        sensed.append(_sensed(slot=min(s, now - 1), start=a, length=ln, rri_slots=period,
                              rsrp_dbm=-94.0 + 3.0 * int(rng.integers(-10, 7)), reserved=reserved))
    kw = dict(now_slot=now, first_slot=lo, last_slot=hi, n_subchannels=n_sub, length=length, params=params,
              own_tx_slots=own, sensed=sensed, rri_slots=rri, reselection_counter=int(rng.integers(0, 16)))
    return kw, moved


def test_vectorized_steps_1_to_7_match_the_loops():
    """``candidate_set`` gives exactly the set, threshold and counts of the loops it replaced.

    Random windows, pools, own transmissions and sensed reservations (periodic, dynamic, with
    retransmissions on the subchannels of their SCI or on others), RSRPs on the 3 dB grid of the
    thresholds so that the > of step 6 is tested at equality, crowded enough for the threshold
    to rise. ``select_resources`` keeps its random stream, so every result of the simulator stays
    the same (tests/test_golden.py).
    """
    from wilabv2xsim.nr.mode2 import candidate_set
    rng = np.random.default_rng(7)
    raised = undone_seen = moved = 0
    for case in range(400):
        kw, moved_here = _random_selection_case(rng, case)
        moved += moved_here
        params = kw["params"]
        cs = candidate_set(**kw)
        survivors, threshold, candidates, undone = _reference_candidates(**kw)
        assert np.array_equal(cs.survivors, survivors), case
        assert (cs.threshold_dbm, cs.candidates, cs.undone) == (threshold, candidates, undone), case
        raised += threshold > params.sl_thres_rsrp_dbm
        undone_seen += undone
    assert raised > 50 and undone_seen > 5      # the threshold search and step 5a are exercised
    assert moved > 1000                         # and so are retransmissions on other subchannels


@pytest.mark.parametrize("n_sensed", [20, 200])
def test_infinite_thresholds_exclude_every_announced_resource_or_none(n_sensed):
    """SL-Thres-RSRP of TS 38.331 starts at minus infinity and ends at plus infinity.

    A window of 200 slots and 5 subchannels, 1000 candidates of one subchannel, and ``n_sensed``
    SCIs with a period that each announce one of them, all different. With 20 of them
    ``candidate_set`` goes threshold by threshold, with 200 it counts every threshold at once (more
    than 32 announced resources): both give the set counted by hand. At plus infinity nothing is
    excluded. At minus infinity every announced resource is, whatever its RSRP, and only those; the
    others are left even if they are fewer than X%, because minus infinity cannot rise.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    sensed = [_sensed(slot=801 + (7 * i) % 200, start=i % 5, length=1, rri_slots=200, rsrp_dbm=-100.0 - i % 7)
              for i in range(n_sensed)]
    free = np.ones((200, 5), dtype=bool)
    for sci, _rsrp in sensed:
        free[sci.slot + 200 - 1001, sci.start] = False
    assert free.sum() == 1000 - n_sensed
    for percent in (20, 99):                # 99%: more than the candidates that no SCI announces
        kw = dict(now_slot=1000, first_slot=1001, last_slot=1200, n_subchannels=5, length=1, sensed=sensed)
        low = candidate_set(params=Mode2Params(sl_thres_rsrp_dbm=-math.inf, half_duplex_exclusion=False,
                                               sl_tx_percentage=percent), **kw)
        assert np.array_equal(low.survivors, free) and low.threshold_dbm == -math.inf
        high = candidate_set(params=Mode2Params(sl_thres_rsrp_dbm=math.inf, half_duplex_exclusion=False,
                                                sl_tx_percentage=percent), **kw)
        assert high.survivors.all() and high.threshold_dbm == math.inf


def test_infinite_thresholds_match_the_loops():
    """At minus and plus infinity too ``candidate_set`` gives the set of the loops it replaced.

    The random cases of :func:`test_vectorized_steps_1_to_7_match_the_loops`, with wider candidates,
    half duplex and its undoing, and announced retransmissions. At minus infinity the reference
    stops after one pass, as ``candidate_set`` does: the threshold cannot rise.
    """
    from dataclasses import replace

    from wilabv2xsim.nr.mode2 import candidate_set
    rng = np.random.default_rng(11)
    vectorised = below = 0
    for case in range(200):
        kw, _moved = _random_selection_case(rng, case)
        for th in (-math.inf, math.inf):
            kw["params"] = replace(kw["params"], sl_thres_rsrp_dbm=th)
            cs = candidate_set(**kw)
            survivors, threshold, candidates, undone = _reference_candidates(**kw)
            assert np.array_equal(cs.survivors, survivors), (case, th)
            assert (cs.threshold_dbm, cs.candidates, cs.undone) == (threshold, candidates, undone), (case, th)
            if th > 0:
                assert cs.survivors.sum() == candidates, case
            else:
                below += cs.survivors.sum() < kw["params"].sl_tx_percentage / 100 * survivors.size
        vectorised += len(kw["sensed"]) > 100
    assert vectorised > 50 and below > 50      # both ways of counting, and fewer than X% left


def test_announced_retransmission_is_excluded_on_its_own_subchannels():
    """An SCI can indicate a retransmission on other subchannels than its own, of the same width
    ('Frequency resource assignment', TS 38.212 Sec. 8.3.1.1; TS 38.214 Sec. 8.1.5).

    Five subchannels, candidates of two. An SCI sent in slot 995 on subchannels 0-1 indicates
    slot 1003 from subchannel 3, that is subchannels 3-4. In slot 1003 the candidates that start
    on subchannels 2 and 3 share a subchannel with it and are excluded; those that start on 0
    and 1 are not, although the SCI itself was sent there. No other slot loses anything.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    sensed = [_sensed(slot=995, start=0, length=2, rri_slots=0, rsrp_dbm=-50.0, reserved=((1003, 3),))]
    cs = candidate_set(now_slot=1000, first_slot=1001, last_slot=1010, n_subchannels=5, length=2,
                       params=Mode2Params(half_duplex_exclusion=False), sensed=sensed)
    expected = np.ones((10, 4), dtype=bool)
    expected[1003 - 1001, 2:] = False
    assert np.array_equal(cs.survivors, expected)
    assert cs.contains(1003, 0) and cs.contains(1003, 1) and not cs.contains(1003, 3)


def _excluded(sensed, *, threshold=-110.0):
    """The (slot, subchannel) pairs that sensing excludes: decision at slot 1000, window 1001 to
    1200, five subchannels, candidates of one, no half duplex."""
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    cs = candidate_set(now_slot=1000, first_slot=1001, last_slot=1200, n_subchannels=5, length=1, sensed=sensed,
                       params=Mode2Params(sl_thres_rsrp_dbm=threshold, half_duplex_exclusion=False))
    assert cs.threshold_dbm == threshold
    return {(1001 + int(row), int(col)) for row, col in zip(*np.nonzero(~cs.survivors))}


def test_sci_with_a_period_repeats_every_resource_it_indicates():
    """Step 6 c) of TS 38.214 Sec. 8.1.4: an SCI with a period is taken as received again one
    period later, and determines there the resources of Sec. 8.1.5, the announced ones too.

    The SCI of slot 950, on subchannel 1, has a period of 200 slots and announces a retransmission
    in slot 960 on subchannel 3. Both are in the past; one period later they are slots 1150 and
    1160, and the node excludes both although it knows nothing of an SCI sent in slot 960.
    Without a period, an SCI excludes only the retransmission it announces.
    """
    periodic = _sensed(slot=950, start=1, length=1, rri_slots=200, rsrp_dbm=-100.0, reserved=((960, 3),))
    assert _excluded([periodic]) == {(1150, 1), (1160, 3)}
    dynamic = _sensed(slot=995, start=1, length=1, rri_slots=0, rsrp_dbm=-100.0, reserved=((1010, 3),))
    assert _excluded([dynamic]) == {(1010, 3)}


def test_announced_resource_repeats_as_many_periods_as_its_sci():
    """The announced resources follow the q of their SCI: Q periods, and one for an old SCI.

    A period of 40 slots is shorter than the window (T2 = 200 slots) and the SCI of slot 990 is
    less than one period old, so Q = ceil(200 / 40) = 5: the SCI is taken as received in slots
    1030, 1070, 1110, 1150 and 1190, each time with the retransmission 15 slots later, and the
    retransmission it announced itself is in slot 1005. The sixth copy would be in slot 1230.

    An SCI more than one period old has Q = 1, and its only copy is in the past (slot 990 for
    the SCI of slot 790 with a period of 200); the retransmission of that copy, 25 slots later,
    is in slot 1015 and is excluded. Slot 1190, two periods after the SCI, is not: a copy is not
    taken as received again in its turn.
    """
    short = _sensed(slot=990, start=1, length=1, rri_slots=40, rsrp_dbm=-100.0, reserved=((1005, 3),))
    assert _excluded([short]) == ({(990 + 40 * q, 1) for q in range(1, 6)} | {(1005 + 40 * q, 3) for q in range(5)})
    old = _sensed(slot=790, start=1, length=1, rri_slots=200, rsrp_dbm=-100.0, reserved=((815, 3),))
    assert _excluded([old]) == {(1015, 3)}


def test_each_reservation_of_a_resource_counts_with_its_own_rsrp():
    """Step 6 is per SCI: a candidate goes if one SCI that reserves it is above the threshold.

    The SCI of slot 950 (subchannel 1) announces slot 960 on subchannel 3, and the SCI sent
    there has the same period: one period later, slot 1160 on subchannel 3 is reserved by both,
    each with the RSRP its node measured. With the first at -100 dBm and the second at -120 dBm,
    a threshold of -110 dBm excludes slots 1150 and 1160; with the two swapped only slot 1160,
    now through the second SCI; above both, at -99 dBm, nothing. The RSRPs are never added.
    """
    def pair(first_dbm, second_dbm):
        return [_sensed(slot=950, start=1, length=1, rri_slots=200, rsrp_dbm=first_dbm, reserved=((960, 3),)),
                _sensed(slot=960, start=3, length=1, rri_slots=200, rsrp_dbm=second_dbm)]
    assert _excluded(pair(-100.0, -120.0)) == {(1150, 1), (1160, 3)}
    assert _excluded(pair(-120.0, -100.0)) == {(1160, 3)}
    assert _excluded(pair(-100.0, -100.0), threshold=-99.0) == set()
    # the same with many other reservations around, which is the other way of counting
    crowd = [_sensed(slot=801 + i, start=0, length=1, rri_slots=200, rsrp_dbm=-150.0) for i in range(40)]
    assert _excluded(pair(-100.0, -120.0) + crowd) == {(1150, 1), (1160, 3)}
    assert _excluded(pair(-120.0, -100.0) + crowd) == {(1160, 3)}


def test_sci_is_remembered_until_its_last_repeated_resource():
    """``Sci.last`` is the last slot in which the SCI reserves anything, and the MAC forgets the
    SCI after it: with a period, one period after the last resource it indicates."""
    assert Sci(slot=950, start=1, length=1, rri_slots=200, reserved=((960, 3),)).last == 1160
    assert Sci(slot=950, start=1, length=1, rri_slots=200).last == 1150
    assert Sci(slot=950, start=1, length=1, rri_slots=0, reserved=((960, 3),)).last == 960
    assert Sci(slot=950, start=1, length=1, rri_slots=0).last == 950


def test_retransmission_is_picked_among_all_the_surviving_resources():
    """A blind retransmission is any resource left in S_A, on whatever subchannels (TS 38.321 Sec. 5.22.1.1).

    Three slots, four positions. Only two resources survive: the first position of the first
    slot and the last position of the last slot. A packet with two transmissions takes both,
    the earlier one first, each with its own first subchannel.
    """
    from wilabv2xsim.nr.mode2 import CandidateSet, Mode2Params, choose
    survivors = np.zeros((3, 4), dtype=bool)
    survivors[0, 0] = survivors[2, 3] = True
    cs = CandidateSet(lo=1000, length=2, survivors=survivors, threshold_dbm=-110.0, candidates=12, undone=False)
    for seed in range(20):
        sel = choose(cs, rng=np.random.default_rng(seed), n_tx=2, params=Mode2Params())
        assert sel.slots == [1000, 1002] and sel.starts == [0, 3] and sel.length == 2


def test_retransmission_is_uniform_over_the_resources_it_can_take():
    """Every resource of the other slots within 31 slots is as likely as any other.

    Forty slots by five positions, all surviving. Given the first resource, the retransmission
    is in another slot at most 31 away; in one case out of five it starts on the same
    subchannel, and its slot is before the first one about as often as after. Tolerances: four
    standard errors of a proportion.
    """
    from wilabv2xsim.nr.mode2 import CandidateSet, Mode2Params, choose
    cs = CandidateSet(lo=0, length=1, survivors=np.ones((40, 5), dtype=bool), threshold_dbm=-110.0,
                      candidates=200, undone=False)
    rng, n = np.random.default_rng(5), 6000
    same = columns = 0
    for _ in range(n):
        sel = choose(cs, rng=rng, n_tx=2, params=Mode2Params())
        assert 1 <= sel.slots[1] - sel.slots[0] <= 31
        same += sel.starts[0] == sel.starts[1]
        columns += sel.starts[1]
    assert abs(same / n - 1 / 5) <= 4 * math.sqrt(0.2 * 0.8 / n)
    assert abs(columns / n - 2.0) <= 4 * math.sqrt(2.0 / n)      # positions 0..4: mean 2, variance 2


def test_three_transmissions_can_each_be_announced_by_the_one_before():
    """With any subchannels, each transmission is still at most 31 slots after the one before it,
    so the SCI of each one can indicate the next ('Time resource assignment', TS 38.214 Sec. 8.1.5)."""
    from wilabv2xsim.nr.mode2 import CandidateSet, Mode2Params, choose
    cs = CandidateSet(lo=0, length=1, survivors=np.ones((200, 5), dtype=bool), threshold_dbm=-110.0,
                      candidates=1000, undone=False)
    rng, wide = np.random.default_rng(9), 0
    for _ in range(2000):
        sel = choose(cs, rng=rng, n_tx=3, params=Mode2Params())
        gaps = np.diff(sel.slots)
        assert len(sel.slots) == 3 and gaps.min() >= 1 and gaps.max() <= 31
        wide += sel.slots[2] - sel.slots[0] > 31
    assert wide > 200        # the three of them often span more than 31 slots


def _transmissions(s):
    """Run ``s``; the SCIs made ((node, slot) -> (first subchannel, reserved)) and what went on air
    ((node, slot) -> (first subchannel, attempt, selections of the node so far))."""
    tech = s.tech
    receive, original, select = tech._receive, sidelink.Sci, sidelink.select_resources
    announced, on_air, cur, selections = {}, {}, {}, {}

    def spy_receive(node, slot, sinr, sci_ok, half_duplex, prx_dbm, start, length):
        cur["node"] = node
        on_air[(node, slot)] = (int(start), tech.ue[node].attempt, selections.get(node, 0))
        return receive(node, slot, sinr, sci_ok, half_duplex, prx_dbm, start, length)

    def spy_sci(**kw):
        announced[(cur["node"], kw["slot"])] = (int(kw["start"]), kw["reserved"])
        return original(**kw)

    def spy_select(**kw):
        sel = select(**kw)
        if sel is not None:
            selections[cur["deciding"]] = selections.get(cur["deciding"], 0) + 1
        return sel

    decide = tech._decide

    def spy_decide(node, ue, pkt):
        cur["deciding"] = node
        return decide(node, ue, pkt)

    tech._receive, tech._decide, sidelink.Sci, sidelink.select_resources = spy_receive, spy_decide, spy_sci, spy_select
    try:
        s.run()
    finally:
        sidelink.Sci, sidelink.select_resources = original, select
    return announced, on_air


@pytest.mark.parametrize("scheduling", ["sb_ds", "sb_sps"])
def test_sci_announces_the_retransmission_where_it_goes(scheduling):
    """The SCI of a transmission indicates the next one where it is sent: its slot and its first
    subchannel, the two things 'Time resource assignment' and 'Frequency resource assignment' signal.

    Packets of one subchannel in a pool of five, two transmissions: the retransmission is on
    another subchannel four times out of five (four standard errors of a proportion).
    """
    s = Simulation(_cfg(20, size=100, scheduling=scheduling, n_transmissions=2, duration=4.0))
    announced, on_air = _transmissions(s)
    indicated = [(node, own, reserved[0]) for (node, _), (own, reserved) in announced.items() if reserved]
    sent = [(own, start) for node, own, (slot, start) in indicated if (node, slot) in on_air]
    assert len(sent) > 600
    for node, own, (slot, start) in indicated:
        assert on_air.get((node, slot), (start,))[0] == start      # sent there, unless the run ended first
    if scheduling == "sb_ds":   # one selection per packet; with SB-SPS the packets of a reservation repeat it
        moved = sum(own != start for own, start in sent) / len(sent)
        assert abs(moved - 4 / 5) <= 4 * math.sqrt(0.8 * 0.2 / len(sent))
    else:
        assert any(own != start for own, start in sent)


def test_a_reservation_keeps_the_subchannels_of_each_transmission():
    """SB-SPS, two transmissions: while a reservation is reused, each of the two comes back one
    period later on its own subchannels, which need not be those of the other one."""
    rri = 200
    s = Simulation(_cfg(20, size=100, scheduling="sb_sps", n_transmissions=2, sl_prob_resource_keep=0.8,
                        t2_ms=100, rri_ms=100, duration=10.0, seed=2))
    _, on_air = _transmissions(s)
    reused = apart = 0
    for (node, slot), (start, attempt, selections) in on_air.items():
        later = on_air.get((node, slot + rri))
        if later is not None and later[2] == selections:       # no selection in between: the same reservation
            assert later[:2] == (start, attempt)
            reused += 1
        if attempt == 1:
            first = [v[0] for (n, t), v in on_air.items() if n == node and v[1] == 0 and v[2] == selections
                     and 0 < slot - t <= 31]
            apart += bool(first) and first[0] != start
    assert reused > 1000 and apart > 100


# ------------------------------------------------------------------ re-evaluation

def _first_resources(s):
    """Spy on the selections: (decision slot, first selected slot) of each one, in order."""
    seen = []
    original = sidelink.select_resources

    def spy(**kw):
        sel = original(**kw)
        if sel is not None:
            seen.append((kw["now_slot"], sel.slots[0]))
        return sel

    sidelink.select_resources = spy
    return seen, original


def test_every_selection_more_than_t3_ahead_is_re_evaluated_once():
    """TS 38.321 Sec. 5.22.1.2a: the resources of a new selection are re-evaluated T3 slots before the
    SCI that first announces them.

    SB-DS with one transmission: every packet selects, and no SCI announces anything, so no
    re-evaluation can find a reason to move. Exactly the selections whose first slot is more
    than T3 = 5 slots after the decision are re-evaluated, none is replaced, and the results are
    those of a run without re-evaluation, bit for bit (no random draw is added).
    """
    runs = {}
    for enable in ("disabled", "new_selections"):
        s = Simulation(_cfg(20, scheduling="sb_ds", duration=4.0, sl_reevaluation_enable=enable))
        seen, original = _first_resources(s)
        try:
            s.run()
        finally:
            sidelink.select_resources = original
        runs[enable] = (s.metrics, seen)
    m, seen = runs["new_selections"]
    end_slot = 4.0e9 // SLOT_NS                   # a re-evaluation after the end of the run never happens
    eligible = sum(now < first - 5 <= end_slot for now, first in seen)
    assert 0 < eligible < len(seen)          # some selections fall within T3 and are not re-evaluated
    assert m.counters["reevaluations"] == eligible and "reevaluation_replacements" not in m.counters
    off = runs["disabled"][0]
    assert np.array_equal(m.prr_rx, off.prr_rx) and np.array_equal(m.paoi_hist, off.paoi_hist)


def test_re_evaluation_moves_off_a_resource_announced_after_the_selection():
    """A reservation announced after the selection on the selected resource makes the node move.

    After the first selection of node 0 an SCI with a strong RSRP is recorded, announcing a
    retransmission on the very resource node 0 chose. At m - T3 the resource is out of S_A:
    node 0 replaces it with one that does not overlap it, transmits there, keeps its counter
    (TS 38.321 Sec. 5.22.1.2a replaces resources in the selected grant; it draws no new counter)
    and reuses the new resource every period. The replacement is re-evaluated in turn if it is
    more than T3 ahead.
    """
    s = Simulation(_cfg(2, size=100, scheduling="sb_sps", rri_ms=100, duration=1.5, sl_reevaluation_enable="new_selections"))
    tech, info = s.tech, {}
    book, reevaluate, receive = tech._book_reevaluation, tech._reevaluate, tech._receive
    tx0 = []

    def spy_book(node, ue, now_slot):
        if node == 0 and not info and ue.pending_slots[0] - tech.mode2.t3_slots > now_slot:
            m = ue.pending_slots[0]
            info.update(slot=m, start=ue.res_starts[0], length=ue.res_length, counter=ue.counter)
            ue.sensed.append(_sensed(slot=now_slot - 1, start=ue.res_starts[0], length=ue.res_length, rri_slots=0,
                                     rsrp_dbm=0.0, reserved=((m, ue.res_starts[0]),)))
        return book(node, ue, now_slot)

    def spy_reevaluate(node, token, first_slot):
        before = tech.ue[node].counter
        reevaluate(node, token, first_slot)
        if node == 0:
            assert tech.ue[node].counter == before

    def spy_receive(node, slot, *args):
        if node == 0 and tech.ue[0].attempt == 0:
            tx0.append((slot, tech.ue[0].res_starts[0]))
        return receive(node, slot, *args)

    tech._book_reevaluation, tech._reevaluate, tech._receive = spy_book, spy_reevaluate, spy_receive
    s.run()
    assert info and s.metrics.counters["reevaluation_replacements"] >= 1
    slot, start = next((t for t in tx0 if t[0] > info["slot"] - 5), tx0[-1])
    assert slot != info["slot"] or start + info["length"] <= info["start"] or info["start"] + info["length"] <= start
    later = [t for t in tx0 if t[0] > slot][:5]
    assert later and all(t == (slot + 200 * (k + 1), start) for k, t in enumerate(later))


@pytest.mark.parametrize("mode", ["disabled", "new_selections", "not_signalled"])
def test_only_not_signalled_re_evaluates_the_occasion_after_skipped_ones(mode):
    """TS 38.321 Sec. 5.22.1.2a NOTE 6 leaves it to the UE; re-evaluated, that occasion always moves.

    Packets every 900 ms on a reservation of 100 ms: a packet that keeps the reservation uses it
    after 8 skipped occasions, which no SCI announced. Every decision is either a new selection or
    such a reuse. disabled books no re-evaluation; new_selections books one at every new
    selection and none at a reuse; not_signalled at both. Each re-evaluation of a reused
    occasion moves it: the node's last transmission on the reservation, 900 ms earlier, is
    projected onto the occasion by the half-duplex step (900 ms is in the list of periods), and
    the slot is excluded on every subchannel (TS 38.214 Sec. 8.1.4, step 5).
    """
    with pytest.warns(UserWarning):
        s = Simulation(_cfg(20, interval={"type": "periodic", "period_s": 0.9}, size=100, scheduling="sb_sps",
                            rri_ms=100, duration=30.0, seed=1, sl_reselect_after=None, sl_prob_resource_keep=0.0,
                            sl_reevaluation_enable=mode))
    tech, c = s.tech, s.metrics.counters
    decide, book, reevaluate = tech._decide, tech._book_reevaluation, tech._reevaluate
    decisions = {"selection": 0, "reuse": 0}
    booked = {"selection": 0, "reuse": 0, "replacement": 0}
    runs = {"selection": [0, 0], "reuse": [0, 0], "replacement": [0, 0]}   # [run, moved]
    origin = {}                        # node -> (kind of what booked its re-evaluation, token)
    where = {"in": None}

    def spy_decide(node, ue, pkt):
        selections = c.get("selections", 0)
        where["in"] = "decide"
        decide(node, ue, pkt)
        where["in"] = None
        kind = "selection" if c.get("selections", 0) > selections else "reuse"
        decisions[kind] += 1
        if origin.get(node, (None, None))[0] == "decide":
            origin[node] = (kind, origin[node][1])
            booked[kind] += 1

    def spy_book(node, ue, now_slot):
        book(node, ue, now_slot)
        if where["in"] == "decide":
            origin[node] = ("decide", ue.reeval_token)
        else:
            origin[node] = ("replacement", ue.reeval_token)
            booked["replacement"] += 1

    def spy_reevaluate(node, token, first_slot):
        ue = tech.ue[node]
        live = (token == ue.reeval_token and ue.packet is not None and ue.attempt == 0 and bool(ue.pending_slots)
                and ue.pending_slots[0] == first_slot)
        kind = origin[node][0] if origin.get(node, (None, None))[1] == token else None
        moved = c.get("reevaluation_replacements", 0)
        where["in"] = "reevaluate"
        reevaluate(node, token, first_slot)
        where["in"] = None
        if live:
            runs[kind][0] += 1
            runs[kind][1] += c.get("reevaluation_replacements", 0) > moved

    tech._decide, tech._book_reevaluation, tech._reevaluate = spy_decide, spy_book, spy_reevaluate
    s.run()
    sent = decisions["selection"] - c.get("selection_failures", 0)
    assert decisions["reuse"] > 200 and decisions["selection"] > 50
    if mode == "disabled":
        assert sum(booked.values()) == 0 and "reevaluations" not in c
        return
    assert booked["selection"] == sent
    assert booked["reuse"] == (decisions["reuse"] if mode == "not_signalled" else 0)
    assert c["reevaluations"] == sum(r[0] for r in runs.values())
    if mode == "not_signalled":
        assert runs["reuse"][0] > 200 and runs["reuse"][1] == runs["reuse"][0]
    else:
        assert runs["reuse"] == [0, 0]


def test_a_replacement_is_re_evaluated_at_its_own_cut_off():
    """TR 37.985 Sec. 6.3.2.2: resources chosen at a re-evaluation have their own cut-off m' - T3.

    SB-DS, one transmission, a window of 20 slots (T2 = 10 ms). At every new selection of node 0
    more than T3 = 5 slots ahead, an SCI with a strong RSRP is recorded that announces a
    transmission on the very slot and subchannels chosen, so the re-evaluation at m - T3 always
    replaces the resource with some m' in the window left. A replacement more than T3 slots
    ahead is re-evaluated exactly once more, at m' - T3, with m' still its first slot; a closer
    one is not re-evaluated. No other re-evaluation of node 0 takes place.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        s = Simulation(_cfg(2, size=100, scheduling="sb_ds", duration=3.0, t2_ms=10,
                            sl_reevaluation_enable="new_selections"))
    tech, c = s.tech, s.metrics.counters
    t3 = tech.mode2.t3_slots
    book, reevaluate = tech._book_reevaluation, tech._reevaluate
    where = {"in": None}
    expected, checks, replacements = [], [], []    # (slot, first pending slot); (slot, m')

    def spy_book(node, ue, now_slot):
        m = ue.pending_slots[0]
        if node == 0 and where["in"] is None and m - t3 > now_slot:
            ue.sensed.append(_sensed(slot=now_slot - 1, start=ue.res_starts[0], length=ue.res_length, rri_slots=0,
                                     rsrp_dbm=0.0, reserved=((m, ue.res_starts[0]),)))
            expected.append((m - t3, m))
        return book(node, ue, now_slot)

    def spy_reevaluate(node, token, first_slot):
        ue = tech.ue[node]
        now = tech.sim.now // tech.slot_ns
        live = (node == 0 and token == ue.reeval_token and ue.packet is not None and ue.attempt == 0
                and bool(ue.pending_slots) and ue.pending_slots[0] == first_slot)
        if live:
            checks.append((now, ue.pending_slots[0]))
        moved = c.get("reevaluation_replacements", 0)
        where["in"] = "reevaluate"
        reevaluate(node, token, first_slot)
        where["in"] = None
        if live and c.get("reevaluation_replacements", 0) > moved:
            replacements.append((now, ue.pending_slots[0]))

    tech._book_reevaluation, tech._reevaluate = spy_book, spy_reevaluate
    s.run()
    far = [(r, m) for r, m in replacements if m - t3 > r]
    near = [(r, m) for r, m in replacements if m - t3 <= r]
    assert len(far) >= 5 and len(near) >= 5                     # both cases are exercised
    expected += [(m - t3, m) for _, m in far]
    end = 3.0e9 // SLOT_NS - 1                                  # bookings after the end never run
    assert sorted(x for x in checks if x[0] < end) == sorted(x for x in expected if x[0] < end)


def test_a_check_left_by_a_replaced_packet_does_not_run_on_the_next_one():
    """With T1 >= T3 + 2 slots, outside TS 38.214 (Sec. 8.1.4: T1 <= T_proc,1 = T3), a packet can
    replace the previous one before its first transmission and keep the reservation at a later
    occasion, booking no check (new_selections). The check booked for the previous packet must not
    run on that occasion, at the wrong slot: every check that runs is T3 slots before the first slot
    it checks, and the case does occur.

    SB-SPS, aperiodic traffic (50 ms plus an exponential time of mean 50 ms), reservation period 20 ms,
    window 100 ms, T1 = 10 slots. Before the fix 2.4% of the checks ran at the wrong slot.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        s = Simulation(_cfg(20, interval={"type": "aperiodic", "min_interval_s": 0.05, "mean_extra_s": 0.05},
                            size=100, scheduling="sb_sps", rri_ms=20, t1_ms=5, duration=20.0,
                            sl_reevaluation_enable="new_selections"))
    tech = s.tech
    t3 = tech.mode2.t3_slots
    reevaluate = tech._reevaluate
    runs, stale = [], [0]

    def spy_reevaluate(node, token, first_slot):
        ue = tech.ue[node]
        now = tech.sim.now // tech.slot_ns
        guard = token == ue.reeval_token and ue.packet is not None and ue.attempt == 0 and bool(ue.pending_slots)
        live = guard and ue.pending_slots[0] == first_slot
        if guard and not live:
            stale[0] += 1                          # what the token alone let through before
        elif live:
            runs.append((now, ue.pending_slots[0]))
        before = s.metrics.counters.get("reevaluations", 0)
        reevaluate(node, token, first_slot)
        assert s.metrics.counters.get("reevaluations", 0) - before == int(live)

    tech._reevaluate = spy_reevaluate
    s.run()
    assert stale[0] > 0 and len(runs) > 100
    assert all(now == first - t3 for now, first in runs)


def test_the_window_left_can_need_a_lower_threshold_and_exclude_a_resource():
    """Re-evaluation can move a resource that no new SCI announced (TS 38.214 Sec. 8.1.4).

    The steps run again over the window left at slot m - T3, and the threshold starts again from
    its configured value. One subchannel, window of 100 slots: the first 90 are reserved at
    -100 dBm, so the 20% rule raises the threshold to -98 dBm and the chosen slot 1095, under an
    old reservation at -108 dBm, survives. In the last 10 slots, at m - T3, the first threshold
    (-110 dBm) leaves enough, and the same old reservation now excludes slot 1095.
    """
    from wilabv2xsim.nr.mode2 import Mode2Params, candidate_set
    params = Mode2Params(t1_slots=1, half_duplex_exclusion=False, sl_thres_rsrp_dbm=-110.0)
    sensed = [_sensed(slot=s - 100, start=0, length=1, rri_slots=100, rsrp_dbm=-100.0)
              for s in range(1001, 1091)]
    sensed.append(_sensed(slot=995, start=0, length=1, rri_slots=100, rsrp_dbm=-108.0))
    common = dict(n_subchannels=1, length=1, params=params, sensed=sensed)
    whole = candidate_set(now_slot=1001, first_slot=1001, last_slot=1100, **common)
    left = candidate_set(now_slot=1091, first_slot=1091, last_slot=1100, **common)
    assert whole.threshold_dbm == -98.0 and whole.contains(1095, 0)
    assert left.threshold_dbm == -110.0 and not left.contains(1095, 0)
