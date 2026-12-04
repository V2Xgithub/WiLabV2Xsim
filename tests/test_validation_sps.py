"""SB-SPS with co-located nodes against exact results.

Each test is a notable case: strong assumptions, stated in the oracle
(``wilabv2xsim.validation.sps_colocated``), under which the result is exact,
so the simulator must agree within the Monte Carlo error alone. No test
uses a fitted factor or a tolerance read off the simulation. SB-SPS losses
come in bursts, so where the error is statistical it comes from independent
seeds or from the exact variance of the statistic, never from a binomial
formula over packets.
"""

import itertools
import math

import numpy as np
import pytest

from wilabv2xsim.config import load_config
from wilabv2xsim.simulation import Simulation, run
from wilabv2xsim.validation import sps_colocated as sc
from wilabv2xsim.validation.scenarios import (sps_colocated_config, sps_fixed_counter_config,
                                              sps_frozen_config, sps_two_node_config)

SLOTS = 100        # 100 ms at 15 kHz


# ---------------------------------------------------------------- the oracle itself

def test_lifetime_of_a_reservation():
    """Counter uniform on 5..15: E[C] = 10, E[min(C, C')] = 5 + sum_{i<=10} (i/11)^2 = 90/11."""
    life = sc.lifetime(0.0)
    assert life.mean == pytest.approx(10.0)
    assert life.mean_min == pytest.approx(90 / 11)
    assert life.cdf(9) == pytest.approx(5 / 11)
    # TS 38.321: each kept draw gives C more transmissions, E[L] = E[C] / (1 - p_keep)
    assert sc.lifetime(0.8).mean == pytest.approx(50.0)
    assert sc.lifetime(0.5).mean == pytest.approx(20.0)


def test_mean_residual_conflict_by_direct_sum():
    """E[min(L, R)] with P(R = r) = P(L >= r) / E[L], summed directly over the pairs."""
    life = sc.lifetime(0.0)
    surv = life.survival                       # P(L >= k), k = 1..15
    p_r = surv / life.mean
    expected = sum(life.pmf[l] * p_r[r - 1] * min(l, r) for l in range(1, 16) for r in range(1, 16))
    assert life.mean_min_residual == pytest.approx(expected)


def test_expected_selections_by_hand():
    """Counter on 5..15: one selection for the first 5 packets, a second one for the 6th with probability 1/11."""
    assert sc.expected_selections([1, 5]).tolist() == [1.0, 1.0]
    assert sc.expected_selections(6)[0] == pytest.approx(1 + 1 / 11)
    assert sc.expected_selections(7)[0] == pytest.approx(1 + 2 / 11)
    # a constant lifetime of 3: packets 1, 4, 7, ...
    assert sc.expected_selections([3, 4, 9, 10], counter=(3, 3)).tolist() == [1.0, 2.0, 3.0, 4.0]


@pytest.mark.parametrize("n,t,f", [(2, 3, 1), (3, 3, 2), (4, 3, 2), (4, 4, 1), (5, 2, 3)])
def test_frozen_assignment_by_enumeration(n, t, f):
    """Mean and variance of the PRR of a frozen blind assignment, against all (T F)^N assignments."""
    values = []
    for assignment in itertools.product(range(t * f), repeat=n):
        good = 0
        for i in range(n):
            if assignment.count(assignment[i]) == 1:                      # nobody else on the resource of i
                good += sum(assignment[j] // f != assignment[i] // f for j in range(n) if j != i)
        values.append(good / (n * (n - 1)))
    assert sc.frozen_prr_mean(n, t + 1, f) == pytest.approx(np.mean(values))
    assert sc.frozen_prr_variance(n, t + 1, f) == pytest.approx(np.var(values))


def test_two_node_chain_by_hand():
    """p_keep 0.8, two slots: r = 0.2, q = 0.5, a = 0.02, b = 0.18, a collision one period in ten."""
    a, b = sc.two_node_chain(0.8, 2)
    assert (a, b) == pytest.approx((0.02, 0.18))
    assert a / (a + b) == pytest.approx(0.1)
    # p_keep 0: both nodes select again in every period, the periods are independent
    assert sc.two_node_chain(0.0, 5) == pytest.approx((0.2, 0.8))
    mean, variance = sc.two_node_collided_periods(50, 0.0, 5)
    assert (mean, variance) == pytest.approx((50 * 0.2, 50 * 0.2 * 0.8))


@pytest.mark.parametrize("p_keep, w", [(0.8, 2), (0.4, 3)])
def test_two_node_collided_periods_by_enumeration(p_keep, w):
    """Mean and variance of the collided periods, against all the 2^10 paths of the chain."""
    periods = 10
    a, b = sc.two_node_chain(p_keep, w)
    step = {(0, 0): 1 - a, (0, 1): a, (1, 0): b, (1, 1): 1 - b}
    moments = np.zeros(3)
    for path in itertools.product((0, 1), repeat=periods):
        prob = (1 / w if path[0] else 1 - 1 / w) * math.prod(step[x, y] for x, y in zip(path, path[1:]))
        moments += prob * np.array([1, sum(path), sum(path) ** 2])
    mean, variance = sc.two_node_collided_periods(periods, p_keep, w)
    assert moments[0] == pytest.approx(1.0)
    assert mean == pytest.approx(moments[1])
    assert variance == pytest.approx(moments[2] - moments[1] ** 2)


def _three_node_step_by_rules(p_keep, w):
    """The transitions of three nodes from the rules themselves: who decodes whom, what is excluded, a uniform choice."""
    def kind(slots):
        return {3: 0, 2: 1, 1: 2}[len(set(slots))]
    r = 1 - p_keep
    step = np.zeros((3, 3))
    for before in ((0, 1, 2), (0, 0, 1), (0, 0, 0)):
        if max(before) >= w:
            continue
        alone = [before.count(s) == 1 for s in before]
        for again in itertools.product((False, True), repeat=3):
            p_again = math.prod(r if x else 1 - r for x in again)
            choices = []
            for i in range(3):
                if not again[i]:
                    choices.append([before[i]])
                    continue
                # i decoded j if j was alone in its slot (and so not in the slot of i); it avoids j if j stays
                excluded = {before[j] for j in range(3) if j != i and alone[j] and not again[j]}
                choices.append([s for s in range(w) if s not in excluded])
            n = math.prod(len(c) for c in choices)
            for after in itertools.product(*choices):
                step[kind(before), kind(after)] += p_again / n
    return step


@pytest.mark.parametrize("p_keep, w", [(0.8, 3), (0.4, 4), (0.8, 2), (0.0, 5)])
def test_three_node_chain_from_the_rules(p_keep, w):
    """The closed-form transitions, against the enumeration of every choice allowed by the rules."""
    start, step = sc.three_node_chain(p_keep, w)
    assert step.sum(axis=1) == pytest.approx(1.0) and (step >= 0).all()
    by_rules = _three_node_step_by_rules(p_keep, w)
    rows = [0, 1, 2] if w >= 3 else [1, 2]            # with two slots three nodes are never all apart
    assert step[rows] == pytest.approx(by_rules[rows])
    blind = np.bincount([{3: 0, 2: 1, 1: 2}[len(set(s))] for s in itertools.product(range(w), repeat=3)], minlength=3)
    assert start == pytest.approx(blind / w ** 3)
    if p_keep == 0:                                    # everybody selects again: every period is blind
        assert step == pytest.approx(np.tile(start, (3, 1)))


def test_three_node_chain_by_hand():
    """p_keep 0.8, three slots: from a pair, all together with 0.2 0.64 / 3 + 0.072 / 9."""
    _, step = sc.three_node_chain(0.8, 3)
    assert step[1, 2] == pytest.approx(0.2 * 0.64 / 3 + (2 * 0.04 * 0.8 + 0.008) / 9)
    assert step[0, 1] == pytest.approx(3 * 0.04 * 0.8 / 2 + 0.008 * 6 / 9)
    assert step[0, 2] == pytest.approx(0.008 / 9)


def test_chain_sum_moments():
    """The moments of a sum along a chain: the two-node closed form, and all the paths of a short chain."""
    a, b = sc.two_node_chain(0.8, 2)
    got = sc.chain_sum_moments((0.5, 0.5), ((1 - a, a), (b, 1 - b)), (0, 1), 500)
    assert got == pytest.approx(sc.two_node_collided_periods(500, 0.8, 2))
    start, step = sc.three_node_chain(0.4, 3)
    values, periods, moments = (0, 4, 6), 7, np.zeros(3)
    for path in itertools.product(range(3), repeat=periods):
        prob = start[path[0]] * math.prod(step[x, y] for x, y in zip(path, path[1:]))
        total = sum(values[x] for x in path)
        moments += prob * np.array([1, total, total ** 2])
    mean, variance = sc.three_node_lost_packets(periods, 0.4, 3)
    assert moments[0] == pytest.approx(1.0)
    assert mean == pytest.approx(moments[1])
    assert variance == pytest.approx(moments[2] - moments[1] ** 2)


# ------------------------------------------------------------ the simulator against them

def _check(measured, expected, se, sigmas=4.0):
    assert abs(measured - expected) <= sigmas * se, f"measured {measured:.5f}, exact {expected:.5f} +- {sigmas} x {se:.5f}"


@pytest.mark.parametrize("subchannels", [1, 2])
def test_sps_without_sensing_has_the_exact_prr(subchannels):
    """No reservation excluded: PRR = (1 - 1/S) (1 - 1/M)^(N - 2), whatever the counter.

    40 nodes, S = 100 slots, M = 100 or 200 resources (PRR 0.676 and 0.818).
    With two subchannels the half duplex (1/S) and the collisions (1/M) differ.
    Tolerance: 4 standard errors, estimated from the spread of 8 seeds.
    """
    prr = np.array([run(sps_colocated_config(40, subchannels, sensing=False, seed=seed, duration_s=25.0))
                    .metrics.prr_within(10) for seed in range(1, 9)])
    _check(prr.mean(), sc.blind_prr(40, SLOTS, subchannels), prr.std(ddof=1) / math.sqrt(len(prr)))


@pytest.mark.parametrize("subchannels", [1, 2])
def test_simultaneous_first_selections_are_blind(subchannels):
    """Sensing cannot see a reservation that has not been transmitted yet.

    40 nodes generate their first packet in the same slot and never leave
    their resource (p_keep = 1): each run is one blind, uniform assignment of
    the nodes to the 99 F resources of the common window. Over 150
    independent runs the mean PRR must be (1 - 1/99)(1 - 1/(99 F))^38, with
    the standard error given by the exact variance of the PRR of a run. Every
    run makes exactly 40 selections: nobody ever reselects.
    """
    runs = 150
    prr = []
    for seed in range(1, runs + 1):
        m = run(sps_frozen_config(40, subchannels, seed=seed)).metrics
        assert m.counters["selections"] == 40
        prr.append(m.prr_within(10))
    se = math.sqrt(sc.frozen_prr_variance(40, SLOTS, subchannels) / runs)
    _check(np.mean(prr), sc.frozen_prr_mean(40, SLOTS, subchannels), se)


@pytest.mark.parametrize("subchannels, counter, cycles", [(1, 15, 150), (2, 5, 300), (1, 1, 1500)])
def test_constant_counter_gives_a_new_blind_assignment_every_cycle(subchannels, counter, cycles):
    """A reservation that has ended leaves nothing behind for the sensing.

    40 nodes generate every packet in the same slot, the counter is always C
    and no resource is kept (p_keep = 0): all the nodes select again in the
    same slot every C periods. The last transmission of a reservation
    announces no period, and the one before it announces only that last one,
    so at the new selection nothing is excluded, and the selections of the
    other nodes are not yet transmitted: each cycle is a blind, uniform
    assignment to the 99 F resources, independent of the previous one. The
    half-duplex exclusion is off (it would exclude the slot just left). The
    run holds a whole number of cycles, so its PRR is the mean of that many
    independent cycles: exact mean, standard error from the exact variance
    of one assignment. The number of selections is exact: one per node and
    cycle. With C = 1 no SCI ever announces a period.
    """
    m = run(sps_fixed_counter_config(40, subchannels, counter=counter, cycles=cycles)).metrics
    assert m.counters["selections"] == 40 * cycles
    assert m.prr_total.sum() == 40 * 39 * counter * cycles
    se = math.sqrt(sc.frozen_prr_variance(40, SLOTS, subchannels) / cycles)
    _check(m.prr_within(10), sc.frozen_prr_mean(40, SLOTS, subchannels), se)


@pytest.mark.parametrize("p_keep, window_slots", [(0.8, 2), (0.4, 2), (0.8, 5)])
def test_two_nodes_with_counter_one_follow_the_two_state_chain(p_keep, window_slots):
    """A reservation that was heard is always avoided; one that was not is never.

    Two nodes generate every packet in the same slot, with the counter always
    1 and a window of w slots: every period each node stays with probability
    p_keep and says so in its SCI, or selects again. The collision of the
    two is the Markov chain of ``two_node_chain``: a node that selects alone
    avoids the other when it heard it, and chooses blindly when the two were
    in the same slot (half duplex). The number of collided periods of a run
    has an exact mean and an exact variance, from the first selection: one
    run of 30 000 periods, 4 standard deviations. Each collided period loses
    exactly the two packets of that period.
    """
    periods = 30_000
    m = run(sps_two_node_config(p_keep, window_slots, periods=periods)).metrics
    lost = int(m.prr_total.sum() - m.prr_rx.sum())
    assert m.prr_total.sum() == 2 * periods and lost % 2 == 0
    mean, variance = sc.two_node_collided_periods(periods, p_keep, window_slots)
    _check(lost / 2, mean, math.sqrt(variance))


@pytest.mark.parametrize("p_keep, window_slots", [(0.8, 3), (0.4, 3), (0.8, 2)])
def test_three_nodes_with_counter_one_follow_the_three_state_chain(p_keep, window_slots):
    """A third node cannot see the slot in which two others collide.

    As the two-node test, with three nodes: the state of a period is how they
    share the slots (all apart, a pair and one apart, all together). A node
    of the pair decodes the third and avoids it; the third decodes neither
    of two overlapping SCIs and chooses blindly, so it can fall on their slot.
    The receptions lost in a run (4 in a period with a pair, 6 with all
    together) have an exact mean and an exact variance: one run of 30 000
    periods, 4 standard deviations.
    """
    periods = 30_000
    m = run(sps_two_node_config(p_keep, window_slots, periods=periods, n_nodes=3)).metrics
    assert m.prr_total.sum() == 6 * periods
    mean, variance = sc.three_node_lost_packets(periods, p_keep, window_slots)
    _check(m.prr_total.sum() - m.prr_rx.sum(), mean, math.sqrt(variance))


def _sequential(n_nodes, start_window_s, *, sensing=True):
    """A run in which the nodes join at least one period apart, found by trying the seeds in order."""
    for seed in range(1, 500):
        sim = Simulation(load_config(sps_colocated_config(
            n_nodes, 1, sensing=sensing, p_keep=1.0, seed=seed, duration_s=start_window_s + 3.0,
            warmup_s=0.0, start_window_s=start_window_s)))
        if np.diff(np.sort(sim.first_packet_ns)).min() >= 100_000_000:
            return sim
    raise AssertionError("no seed with the nodes one period apart")


def test_nodes_that_join_one_period_apart_never_collide():
    """Sensing sees every reservation that has been transmitted once: no packet is ever lost.

    30 nodes join at least 100 ms apart and never leave their resource
    (p_keep = 1). Each newcomer has decoded an SCI of every node already in,
    excludes their resources and takes a free one. Not a statistical test:
    one lost reception is a failure. The same run without sensing loses
    packets (30 blind choices among 99 slots are all different with
    probability 1%), so the scenario does exercise the exclusion.
    """
    m = _sequential(30, 120.0).run().metrics
    assert m.prr_total.sum() > 0 and (m.prr_rx == m.prr_total).all()
    assert m.counters["selections"] == 30 and m.counters["threshold_increases"] == 0
    blind = _sequential(30, 120.0, sensing=False).run().metrics
    assert blind.prr_rx.sum() < blind.prr_total.sum()


@pytest.mark.slow
def test_sequential_joins_up_to_the_limit_of_the_20_percent_rule():
    """As above with 79 nodes: the last one still finds 21 of the 99 slots free, above the 20% of step 7."""
    m = _sequential(79, 600.0).run().metrics
    assert (m.prr_rx == m.prr_total).all()
    assert m.counters["selections"] == 79 and m.counters["threshold_increases"] == 0


@pytest.mark.parametrize("p_keep", [0.0, 0.8])
def test_reservation_lifetime_follows_the_counter_and_the_keep_rule(p_keep):
    """A reservation lasts C_1 + ... + C_G transmissions (TS 38.321): 10 on average, 50 with p_keep = 0.8.

    The simulator counts the selections of a run. Each node selects for its
    first packet and then once per reservation, so their expected number
    among its g packets is the renewal function of the lifetime, computed
    exactly. 20 nodes for 40 s, 6 seeds; the standard error comes from the
    spread, over the seeds, of the difference between count and expectation.
    """
    diff = []
    for seed in range(1, 7):
        sim = Simulation(load_config(sps_colocated_config(20, 1, p_keep=p_keep, seed=seed, duration_s=40.0)))
        packets = np.ceil((sim.end_ns - sim.first_packet_ns) / 100_000_000).astype(int)
        m = sim.run().metrics
        assert m.counters["generated"] == packets.sum()
        diff.append(m.counters["selections"] - sc.expected_selections(packets, p_keep).sum())
    diff = np.array(diff)
    _check(diff.mean(), 0.0, diff.std(ddof=1) / math.sqrt(len(diff)))


@pytest.mark.parametrize("make", [lambda seed: sps_frozen_config(40, 1, seed=seed),
                                  lambda seed: sps_fixed_counter_config(40, 2, counter=5, cycles=6, seed=seed)])
def test_simultaneous_selections_stay_blind_with_re_evaluation(make):
    """With one transmission per packet, re-evaluation cannot see a selection made in the same slot
    (TS 38.214 Sec. 8.1.4).

    Every node selects in the same slot; the SCIs that arrive before m - T3 announce the next
    period, outside the window. So re-evaluation finds nothing to replace, and the runs behind
    the exact laws above give the same results with it, bit for bit.
    """
    for seed in (1, 2, 3):
        cfg = make(seed)
        off = run(cfg).metrics
        cfg["technology"]["sl_reevaluation_enable"] = "new_selections"
        on = run(cfg).metrics
        assert on.counters["reevaluations"] > 0 and "reevaluation_replacements" not in on.counters
        assert np.array_equal(on.prr_rx, off.prr_rx) and np.array_equal(on.prr_total, off.prr_total)
