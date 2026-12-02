"""Closed-form results used as oracles by the validation tests.

Each function states the scenario in which its formula is exact. The
validation scenarios in :mod:`wilabv2xsim.validation.scenarios` build exactly
those conditions, so a disagreement beyond the Monte Carlo confidence interval
is a bug in the simulator (or in the formula), never a modelling gap.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike


# ---------------------------------------------------------------------------
# Slotted ALOHA, the reference for SB-DS with a single transmission
# ---------------------------------------------------------------------------

def aloha_throughput(load: ArrayLike) -> np.ndarray:
    """Infinite-population slotted ALOHA: S = G exp(-G).

    ``load`` is G, the mean number of transmissions per resource.
    """
    g = np.asarray(load, dtype=float)
    return g * np.exp(-g)


def sbds_success_probability(n_nodes: int, window_slots: int, subchannels: int = 1) -> float:
    """Probability that a transmission does not collide (finite-population ALOHA).

    Exact when:
    * ``n_nodes`` fixed nodes, equal received powers between all pairs, no
      noise limitation, an SINR threshold above 0 dB (any overlap destroys
      both packets) and no in-band emission;
    * each node generates one packet every ``window_slots`` slots with an
      independent uniform phase, and SB-DS picks one resource uniformly in a
      selection window that covers the period (no reservation is signalled,
      so sensing excludes nothing);
    * each packet occupies one of ``subchannels`` equal subchannels.

    The windows of a node follow one another without overlapping, so a node
    is in a given slot at most once. With T2 equal to the period and the
    default delay budget, also equal to it, the window is the W - 1 slots
    after the slot of generation (the next one would end after the budget):
    a node is in a given slot with probability 1/(W - 1), unless it is its
    slot of generation, which has probability 1/W. On the average over the
    phases every other node then occupies a given resource with probability
    1 / (W M), independently, so the success probability is
    (1 - 1 / (W M))^(N - 1). With a window of W slots this holds for any
    phases; with W - 1 the value for given phases changes by parts in 10^6
    (W = 200).
    """
    p = 1.0 / (window_slots * subchannels)
    return (1.0 - p) ** (n_nodes - 1)


def sbds_pair_prr(n_nodes: int, window_slots: int, subchannels: int = 1) -> float:
    """Packet reception ratio of one link in the scenario of :func:`sbds_success_probability`.

    The receiver must not transmit in the same slot (half duplex, probability
    1 - 1/W), and none of the other N - 2 nodes may use the same resource:

        PRR = (1 - 1/W) (1 - 1/(W M))^(N - 2)

    With one subchannel this equals the success probability (1 - 1/W)^(N - 1).
    """
    w, m = window_slots, subchannels
    return (1.0 - 1.0 / w) * (1.0 - 1.0 / (w * m)) ** (n_nodes - 2)


def sbds_prr_standard_error(n_nodes: int, window_slots: int, n_periods: float) -> float:
    """Standard error of the simulated PRR in the one-subchannel case: exact, end effects apart.

    With one subchannel a packet is received by every node or by none,
    according to whether it is alone in its slot: the PRR of a run of n
    periods is the number of slots with exactly one transmission over the
    n N packets. The outcomes are not independent, so the binomial formula
    over the packets is wrong: a collision destroys two or more packets at
    once, and a node transmits exactly once in each of its windows, which
    ties together the slots less than W apart (the slots are not independent
    units either). With Y_t = 1 when slot t carries exactly one transmission
    and mu = E[Y_t] = N (1 - 1/W)^(N-1) / W,

        n Var(PRR) = W [mu (1 - mu) + 2 sum_{d=1}^{W-1} (E[Y_t Y_{t+d}] - mu^2)] / N^2

    Two slots d < W apart are in two different windows of a node with
    probability d / W, its phase being uniform. So the node transmits in
    both with probability pi_2 = d / W^3, in a given one only with
    pi_1 = 1/W - d/W^3, in neither with pi_0 = 1 - 2/W + d/W^3, and

        E[Y_t Y_{t+d}] = N (N-1) pi_1^2 pi_0^(N-2) + N pi_2 pi_0^(N-1)

    It is the variance over runs that draw the phases of the nodes uniformly,
    as the simulator does, with a window of W slots and independent choices
    from one packet to the next. Left out: the terms of order 1/n at the two
    ends of the run; the slot that the delay budget takes from the window
    (see :func:`sbds_success_probability`); and the half-duplex exclusion,
    with which a node does not take again the slot position of its previous
    packet. For W = 200 the last two change the standard error by 0.01% and
    by 0.2% at most.
    """
    n, w = n_nodes, window_slots
    mu = n * (1.0 - 1.0 / w) ** (n - 1) / w
    d = np.arange(1, w)
    both = d / w ** 3
    one, neither = 1.0 / w - both, 1.0 - 2.0 / w + both
    pair = n * (n - 1) * one ** 2 * neither ** (n - 2) + n * both * neither ** (n - 1)
    v = w * (mu * (1.0 - mu) + 2.0 * float(np.sum(pair - mu * mu))) / n ** 2
    return math.sqrt(v / n_periods)


def sbds_throughput_per_resource(n_nodes: int, window_slots: int, subchannels: int = 1) -> float:
    """Successful transmissions per resource, the finite-N counterpart of G exp(-G)."""
    p = 1.0 / (window_slots * subchannels)
    return n_nodes * p * (1.0 - p) ** (n_nodes - 1)


# ---------------------------------------------------------------------------
# Noise-limited link with log-normal shadowing
# ---------------------------------------------------------------------------

def q_function(x: ArrayLike) -> np.ndarray:
    """Gaussian tail probability Q(x)."""
    x = np.asarray(x, dtype=float)
    return 0.5 * np.vectorize(math.erfc)(x / math.sqrt(2.0))


def noise_limited_prr(path_loss_db: ArrayLike, tx_power_dbm: float, noise_dbm: float,
                      sinr_threshold_db: float, shadowing_std_db: float) -> np.ndarray:
    """PRR of an isolated link with independent log-normal shadowing.

    The packet is received when P_tx - PL - X - N >= threshold, with
    X ~ N(0, sigma^2) in dB, so PRR = Q((PL + N + threshold - P_tx) / sigma).
    With sigma = 0 the PRR is a step at the distance where the margin is zero.
    """
    margin = tx_power_dbm - np.asarray(path_loss_db, dtype=float) - noise_dbm - sinr_threshold_db
    if shadowing_std_db == 0:
        return (margin >= 0).astype(float)
    return q_function(-margin / shadowing_std_db)


# ---------------------------------------------------------------------------
# IEEE 802.11p, two nodes: the collision window of CSMA/CA
# ---------------------------------------------------------------------------

def p11_two_node_collision_probability(offset_ns: int, cw: int = 15, slot_ns: int = 13_000) -> float:
    """Probability that the frames of two 802.11p nodes collide, given the offset of their packets.

    Exact when:
    * two nodes hear each other well above the detection thresholds, and
      generate one packet per period, the second ``offset_ns`` after the first
      (the offset is fixed for the whole run);
    * the period is long enough for both frames to be sent before the next
      packets (longer than two frames, two AIFS and two full backoffs);
    * each packet draws a backoff uniform on 0..CW slots, and a node in
      backoff that hears a frame start freezes, unless its own backoff ends
      less than one slot later: it cannot react in time and transmits too.

    The two backoffs end at instants that differ by offset + D slot, with
    D = n_2 - n_1 the difference of the two draws, P(D = d) = (CW + 1 - |d|) /
    (CW + 1)^2. The frames collide if and only if those instants are less
    than one slot apart (the clock is in integer nanoseconds):

        p(offset) = sum_d P(D = d) 1{|offset + d slot| <= slot - 1 ns}

    A collision destroys both frames; every other frame is received, so
    PRR = 1 - p(offset). Averaged over an offset uniform on the period T,
    p = (2 slot - 1 ns) / T, about 2 slot / T, whatever the contention window.
    """
    levels = cw + 1
    return sum((levels - abs(d)) / levels**2 for d in range(-cw, cw + 1)
               if abs(offset_ns + d * slot_ns) <= slot_ns - 1)
