"""Validation against closed-form results.

Each test builds a scenario in which an analytical result is exact and
checks the simulation against it with a tolerance derived from the Monte
Carlo standard error (never a hand-tuned number). See
``wilabv2xsim.validation.analytic`` for the formulas and their conditions.
"""

import itertools
import math

import numpy as np
import pytest

from wilabv2xsim.simulation import run
from wilabv2xsim.validation import analytic

PERIOD_S = 0.1
SLOTS_PER_PERIOD = 200  # 100 ms at 30 kHz

# All nodes co-located, identical gains, no shadowing: any overlap on a
# subchannel is a collision (SINR ~ 0 dB < threshold), noise is negligible.
IDEAL_CHANNEL = {"path_loss": {"model": "constant", "loss_db": 80}, "shadowing_std_db": 0}


def _sbds(n_nodes, *, sl_subchannel_size=50, size=300, seed=1, duration=20.0, warmup=1.0, **tech):
    return run({
        "simulation": {"duration_s": duration, "warmup_s": warmup, "seed": seed},
        "scenario": {"type": "fixed", "n_nodes": n_nodes},
        "traffic": {"interval": {"type": "periodic", "period_s": PERIOD_S},
                    "size": {"type": "fixed", "bytes": size}},
        "channel": IDEAL_CHANNEL,
        "technology": {"type": "nr_sidelink", "scheduling": "sb_ds", "mcs": 7,
                       "sl_subchannel_size": sl_subchannel_size, "t2_ms": 100, **tech},
    })


def _check(measured, expected, n_samples=None, *, se=None, sigmas=4.0):
    if se is None:
        se = math.sqrt(expected * (1 - expected) / n_samples)
    assert abs(measured - expected) <= sigmas * se, (
        f"measured {measured:.4f}, expected {expected:.4f} +- {sigmas} x {se:.4f}")


@pytest.mark.parametrize("n_nodes, slots, periods", [(3, 3, 2), (2, 4, 2), (3, 4, 2), (2, 3, 3)])
def test_sbds_standard_error_by_enumeration(n_nodes, slots, periods):
    """The variance of the PRR of a run, against every phase and every choice.

    Time is closed on a ring of ``periods`` periods, so that the run has no
    ends: each node has a phase and picks one of the ``slots`` slots that
    follow each of its generations. The PRR is the number of packets alone in
    their slot over the number of packets.
    """
    ring, packets = slots * periods, n_nodes * periods
    values = []
    for phases in itertools.product(range(slots), repeat=n_nodes):
        for choice in itertools.product(range(slots), repeat=packets):
            used = [(phases[i] + k * slots + 1 + choice[i * periods + k]) % ring
                    for i in range(n_nodes) for k in range(periods)]
            values.append(sum(used.count(s) == 1 for s in used) / packets)
    assert analytic.sbds_pair_prr(n_nodes, slots, 1) == pytest.approx(np.mean(values))
    assert analytic.sbds_prr_standard_error(n_nodes, slots, periods) ** 2 == pytest.approx(np.var(values))


@pytest.mark.parametrize("n_nodes", [10, 50, 100, 200])
def test_sbds_single_subchannel_is_slotted_aloha(n_nodes):
    """One subchannel per slot: PRR = (1 - 1/W)^(N-1), W = slots per period.

    A collision destroys two or more packets at once, and a node transmits
    once in each window, so the tolerance uses the exact standard error of
    the PRR of a run, not the binomial one over the packets.
    """
    r = _sbds(n_nodes)
    prr = r.metrics.prr_within(10)
    periods = r.metrics.prr_total[:1].sum() / (n_nodes - 1) / n_nodes
    se = analytic.sbds_prr_standard_error(n_nodes, SLOTS_PER_PERIOD, periods)
    _check(prr, analytic.sbds_pair_prr(n_nodes, SLOTS_PER_PERIOD, 1), se=se)


@pytest.mark.parametrize("n_nodes", [50, 200])
def test_sbds_several_subchannels_with_half_duplex(n_nodes):
    """Five subchannels, one per packet: PRR = (1 - 1/W) (1 - 1/(5W))^(N-2).

    The mean is exact. A collision loses two packets at all their receivers,
    and half duplex ties together the outcomes of a slot, so the error is not
    binomial over the packets: it comes from the spread of 8 independent
    runs.
    """
    prr = np.array([_sbds(n_nodes, sl_subchannel_size=10, size=100, seed=seed, duration=10.0).metrics.prr_within(10)
                    for seed in range(1, 9)])
    _check(prr.mean(), analytic.sbds_pair_prr(n_nodes, SLOTS_PER_PERIOD, 5), se=prr.std(ddof=1) / math.sqrt(len(prr)))


def test_sbds_aloha_throughput_curve():
    """Successes per resource: N p (1-p)^(N-1), p = 1/W (the finite-population form of G exp(-G)).

    The throughput is G times the PRR, so its standard error is G times the
    exact standard error of the PRR.
    """
    for n in (100, 200, 400):
        r = _sbds(n, duration=10.0)
        g = n / SLOTS_PER_PERIOD
        throughput = g * r.metrics.prr_within(10)  # one subchannel: success = reception
        periods = r.metrics.prr_total[:1].sum() / (n - 1) / n
        se = g * analytic.sbds_prr_standard_error(n, SLOTS_PER_PERIOD, periods)
        _check(throughput, analytic.sbds_throughput_per_resource(n, SLOTS_PER_PERIOD, 1), se=se)


def test_sbds_mean_paoi():
    """E[PAoI] = T / PRR + E[delay], for any loss process with periodic traffic.

    For each link the recorded peaks are the gaps between received
    generations plus the delay of the reception that ends each one. The gaps
    of a link add up to T per packet counted, plus T (b - e): b losses just
    before the first packet counted (the first gap starts in the warm-up), e
    losses after the last reception. So the measured mean PAoI is exactly
    T / PRR + mean delay, both measured in the same run, plus an end term.
    That term has zero mean when the losses are stationary before the first
    packet counted: the nodes start within the first second, so the warm-up
    is 3 s (with 1 s, 15% of the links have no reception before it ends, and
    the mean PAoI is 0.3% lower). The tolerance is 4 standard errors of the
    end term, from its spread over 6 seeds, plus half a bin of the delay
    histogram (the delay is read from the bin centres).
    """
    diff = []
    for seed in range(1, 7):
        m = _sbds(100, seed=seed, duration=8.0, warmup=3.0).metrics
        hist = m.delay_hist
        mean_delay = float((hist * (np.arange(len(hist)) + 0.5) * m.delay_bin_ms).sum() / hist.sum())
        diff.append(m.summary()["paoi_mean_ms"] - (PERIOD_S * 1e3 / m.prr_within(10) + mean_delay))
    diff = np.array(diff)
    assert abs(diff.mean()) <= 4 * diff.std(ddof=1) / math.sqrt(len(diff)) + m.delay_bin_ms / 2, diff


@pytest.mark.parametrize("t1_ms,t2_ms,first,last", [(0.5, 20, 1, 20), (3, 20, 3, 20), (1, 5, 1, 5)])
def test_sbds_slot_is_uniform_over_the_selection_window(t1_ms, t2_ms, first, last):
    """SB-DS picks the slot uniformly in [n + T1, n + T2], n the slot of generation.

    Two nodes whose windows never overlap (their slots of generation are
    further apart than the window: the seed is chosen so), half-duplex
    exclusion off, so nothing is ever excluded: every packet is received,
    and its delay, generation to end of reception, is r slots plus a fraction
    of a slot, with r uniform on T1..T2 and independent from packet to
    packet. Exactly: no reception lost, no r outside the window, every slot
    of the window used; statistically: the mean of r is (T1 + T2) / 2 with
    standard error sqrt((w^2 - 1) / (12 n)), w slots, n packets.
    """
    from wilabv2xsim.config import load_config
    from wilabv2xsim.simulation import Simulation
    for seed in range(1, 200):
        sim = Simulation(load_config({
            "simulation": {"duration_s": 300.0, "warmup_s": 0.0, "seed": seed},
            "scenario": {"type": "fixed", "n_nodes": 2},
            "traffic": {"interval": {"type": "periodic", "period_s": PERIOD_S},
                        "size": {"type": "fixed", "bytes": 100}},
            "channel": IDEAL_CHANNEL,
            "technology": {"type": "nr_sidelink", "scheduling": "sb_ds", "bandwidth_mhz": 10, "scs_khz": 15,
                           "sl_subchannel_size": 50, "mcs": 12, "t1_ms": t1_ms, "t2_ms": t2_ms,
                           "half_duplex_exclusion": False}}))
        slot = sim.first_packet_ns // 1_000_000 % 100          # slot of generation within the period
        apart = min(abs(int(slot[0] - slot[1])), 100 - abs(int(slot[0] - slot[1])))
        if apart > last and (sim.first_packet_ns % 1_000_000).min() > 0:
            break
    m = sim.run().metrics
    assert (m.prr_rx == m.prr_total).all()
    r_counts = np.bincount(np.arange(len(m.delay_hist)) // 8, weights=m.delay_hist)   # 8 bins of 0.125 ms per slot
    n = r_counts.sum()
    assert r_counts[:first].sum() == 0 and r_counts[last + 1:].sum() == 0 and (r_counts[first:last + 1] > 0).all()
    w = last - first + 1
    mean_r = float((r_counts * np.arange(len(r_counts))).sum() / n)
    _check(mean_r, (first + last) / 2, se=math.sqrt((w * w - 1) / 12 / n))


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_11p_two_nodes_collide_only_within_one_slot(seed):
    """Two 802.11p nodes: their frames collide iff the two backoffs end less than one slot apart.

    Period 2 ms, first packets within 100 us of each other, so the offset of
    the two nodes is fixed and small; each period the two backoff draws
    decide. The probability of a collision given the offset is
    ``p11_two_node_collision_probability``; a collision loses both frames, and
    every other frame is received. 10 000 periods: binomial standard error
    over the periods (the draws of different periods are independent).
    """
    from wilabv2xsim.config import load_config
    from wilabv2xsim.simulation import Simulation
    sim = Simulation(load_config({
        "simulation": {"duration_s": 20.0, "warmup_s": 0.0, "seed": seed},
        "scenario": {"type": "fixed", "n_nodes": 2},
        "traffic": {"interval": {"type": "periodic", "period_s": 0.002}, "size": {"type": "fixed", "bytes": 100},
                    "start_window_s": 1e-4},
        "channel": IDEAL_CHANNEL,
        "technology": {"type": "ieee80211p", "mcs": 2}}))
    p = analytic.p11_two_node_collision_probability(int(sim.first_packet_ns[1] - sim.first_packet_ns[0]))
    m = sim.run().metrics
    frames = int(m.prr_total.sum())
    lost = frames - int(m.prr_rx.sum())
    assert m.counters["dropped_before_tx"] == 0 and frames >= 19_990
    if p == 0:
        assert lost == 0
    else:
        _check(lost / frames, p, frames / 2)


def _link_budget(technology):
    """A two-node link with 300-byte packets: the technology, its noise power in dBm and its SINR threshold in dB.

    For NR the threshold is the larger of the data and SCI thresholds.
    """
    from wilabv2xsim.channel import noise_dbm
    from wilabv2xsim.ieee80211p import phy as p11
    from wilabv2xsim.nr.phy import SidelinkPhy
    if technology == "nr_sidelink":
        phy = SidelinkPhy(mcs_index=7, sl_subchannel_size=50)
        tech = {"type": "nr_sidelink", "scheduling": "sb_ds", "mcs": 7, "sl_subchannel_size": 50, "t2_ms": 100}
        return tech, noise_dbm(50 * phy.prb_bandwidth_hz, 9), max(phy.sinr_threshold_db(1), 0.0)
    return {"type": "ieee80211p", "mcs": 2}, noise_dbm(10e6, 9), p11.sinr_threshold_db(300, 2)


@pytest.mark.parametrize("technology", ["nr_sidelink", "ieee80211p"])
def test_shadowed_noise_limited_link(technology):
    """Two fixed nodes, noise only, log-normal shadowing: the link works with probability Q(-margin / sigma).

    The shadowing of a fixed link is drawn once per run, X ~ N(0, sigma^2) in
    dB, and there is no fading: in a run the link either works or does not.
    Two checks over 1000 seeds, with sigma = 4 dB and a margin of 4 dB (one
    sigma, where the probability is most sensitive to sigma). Exact, run by
    run: the link works if and only if the SNR with the shadowing drawn in
    that run reaches the threshold. Statistical: the number of runs in which
    it works is binomial with ``noise_limited_prr``, here Q(-1) = 0.84. The
    two technologies draw the same shadowing, so their counts are equal and
    only the run-by-run check differs. A run works when at least one packet is received; a
    working link still loses a few packets (NR: those sent in the slot in
    which the receiver transmits), never all of them. The nodes start within
    the first second, so each run lasts 2 s and every node sends at least 10
    packets (with 1 s a node can start too late to send any).
    """
    from wilabv2xsim.config import load_config
    from wilabv2xsim.simulation import Simulation
    tech, noise, thr = _link_budget(technology)
    sigma, margin, seeds = 4.0, 4.0, 1000
    tx_dbm = 23 + 3 + 3                                    # power and the two antenna gains
    loss_db = tx_dbm - noise - thr - margin
    working = 0
    for seed in range(1, seeds + 1):
        sim = Simulation(load_config({
            "simulation": {"duration_s": 2.0, "warmup_s": 0.0, "seed": seed},
            "scenario": {"type": "fixed", "n_nodes": 2, "spacing_m": 100},
            "traffic": {"interval": {"type": "periodic", "period_s": PERIOD_S},
                        "size": {"type": "fixed", "bytes": 300}},
            "channel": {"path_loss": {"model": "constant", "loss_db": loss_db}, "shadowing_std_db": sigma},
            "technology": tech}))
        shadowing = float(sim.channel.shadowing_db[0, 1])
        received = int(sim.run().metrics.prr_rx.sum())
        assert (received > 0) == (margin + shadowing >= 0), (seed, shadowing, received)
        working += received > 0
    _check(working / seeds, float(analytic.noise_limited_prr(loss_db, tx_dbm, noise, thr, sigma)), seeds)


@pytest.mark.parametrize("technology", ["nr_sidelink", "ieee80211p"])
def test_rayleigh_noise_limited_link(technology):
    """Two nodes, Rayleigh fading only: P(success) = exp(-thr / mean SNR).

    NR also loses the packets that fall in the slot where the receiver
    transmits (half duplex, probability 1/W); 802.11p senses the channel
    and avoids that.
    """
    loss_db = 112.0
    tech, noise, thr_db = _link_budget(technology)
    r = run({
        "simulation": {"duration_s": 60.0, "warmup_s": 1.0, "seed": 4},
        "scenario": {"type": "fixed", "n_nodes": 2, "spacing_m": 100},
        "traffic": {"interval": {"type": "periodic", "period_s": PERIOD_S},
                    "size": {"type": "fixed", "bytes": 300}},
        "channel": {"path_loss": {"model": "constant", "loss_db": loss_db}, "shadowing_std_db": 0,
                    "rayleigh_fading": True},
        "technology": tech,
    })
    snr_db = 23 + 3 + 3 - loss_db - noise
    expected = math.exp(-(10 ** ((thr_db - snr_db) / 10)))
    if technology == "nr_sidelink":
        expected *= 1 - 1 / SLOTS_PER_PERIOD
    prr = r.metrics.prr_within(200)
    _check(prr, expected, r.metrics.prr_total.sum())


def test_same_seed_same_results_different_seed_different_results():
    a = _sbds(30, duration=3.0, seed=11).metrics
    b = _sbds(30, duration=3.0, seed=11).metrics
    c = _sbds(30, duration=3.0, seed=12).metrics
    assert (a.prr_rx == b.prr_rx).all() and (a.paoi_hist == b.paoi_hist).all()
    # co-located nodes: the PRR has a single bin, so compare the delays too (two seeds can share a count)
    assert not ((a.prr_rx == c.prr_rx).all() and (a.delay_hist == c.delay_hist).all())
