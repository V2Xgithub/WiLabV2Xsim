"""SB-SPS with co-located nodes: exact results used as oracles.

Every result here is exact under the assumptions stated in its docstring:
there is no fitted factor, no inner simulation and no approximation. The
common scenario: N nodes at the same point (every node receives every other
one with the same power, no fading, no shadowing), periodic traffic with a
period equal to the reservation period, one subchannel per packet, a single
transmission, S slots and F subchannels per period (M = S F resources), a
selection window of the S - 1 slots after the slot of generation, and any
overlap of two transmissions lost by every receiver, SCI included (equal
powers give an SINR below 0 dB, under both thresholds). Half duplex: a node
receives nothing in a slot where it transmits.

The notable cases:

* the lifetime of a reservation (:func:`lifetime`) and the number of
  selections it implies in a run (:func:`expected_selections`): the counter
  and the keep rule of TS 38.321 Sec. 5.22.1;
* no sensing (:func:`blind_prr`): no reservation is excluded, so the PRR is
  that of independent uniform choices, for any counter and keep probability;
* sensing with simultaneous first selections that are never changed
  (:func:`frozen_prr_mean`, :func:`frozen_prr_variance`): a reservation not
  yet transmitted is invisible, so the choices are blind;
* sensing with simultaneous nodes and a constant counter, no resource kept:
  every node selects again in the same slot every C periods, and the last
  transmission of a reservation announces nothing, so each cycle is a new
  blind assignment, independent of the previous one (the same two
  functions, with the variance divided by the number of cycles);
* two simultaneous nodes with the counter always 1 (:func:`two_node_chain`,
  :func:`two_node_collided_periods`): the keep draw of every period makes
  the lifetime memoryless, and the collision of the two nodes is a
  two-state Markov chain in which a reservation that was heard is always
  avoided, and one that was not is never;
* three such nodes (:func:`three_node_chain`, :func:`three_node_lost_packets`):
  a third node decodes neither of two overlapping SCIs, so it cannot avoid
  the slot of a collision; a chain with three states;
* sensing with nodes that join one period apart or more and never reselect:
  every reservation is seen, and no packet is ever lost (the test needs no
  formula).

With sensing, a random counter and many nodes there is no simple exact
result: the published models are approximations, and an approximate model
is not an oracle. That case is covered here only through the rules that the
notable cases isolate.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike


# ---------------------------------------------------------------------------
# Reservation lifetime
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Lifetime:
    """Law of the lifetime L of a reservation, in transmissions on the same resource."""

    pmf: np.ndarray        # pmf[k] = P(L = k), k = 0, 1, ... (pmf[0] = 0)

    @property
    def mean(self) -> float:
        return float(np.arange(self.pmf.size) @ self.pmf)

    @property
    def survival(self) -> np.ndarray:
        """P(L >= k) for k = 1, 2, ..."""
        return np.cumsum(self.pmf[::-1])[::-1][1:]

    @property
    def mean_min(self) -> float:
        """E[min(L, L')] of two independent lifetimes: two fresh reservations that start together."""
        return float(np.sum(self.survival ** 2))

    @property
    def mean_min_residual(self) -> float:
        """E[min(L, R)], R the residual life of a running reservation seen at a random period.

        P(R = r) = P(L >= r) / E[L] (renewal theory). It is the mean length of a conflict
        without sensing: a fresh reservation against one already running.
        """
        surv = self.survival
        surv_r = np.cumsum((surv / self.mean)[::-1])[::-1]
        return float(np.sum(surv * surv_r))

    def cdf(self, k: int) -> float:
        """P(L <= k)."""
        return float(self.pmf[:k + 1].sum())


def lifetime(p_keep: float = 0.0, counter: tuple[int, int] = (5, 15)) -> Lifetime:
    """Lifetime of a reservation under TS 38.321 Sec. 5.22.1, when only the counter and the keep draw end it.

    The counter is uniform on ``counter`` (inclusive). Each draw of C gives C
    transmissions; when the counter runs out the resource is kept with
    probability ``p_keep`` and a new counter is drawn. So L = C_1 + ... + C_G,
    G geometric on {1, 2, ...} with parameter 1 - p_keep, and
    E[L] = E[C] / (1 - p_keep). (The MATLAB code before 7.0 redrew at counter 1
    and gave C - 1 per kept draw: E[L] = (E[C] - p_keep) / (1 - p_keep), 46 at 0.8.)
    """
    a, b = counter
    if not 1 <= a <= b:
        raise ValueError("the counter range must satisfy 1 <= min <= max")
    if not 0 <= p_keep < 1:
        raise ValueError("p_keep must be in [0, 1)")
    fc = np.zeros(b + 1)
    fc[a:] = 1.0 / (b - a + 1)
    pmf = np.zeros(b + 1)
    term, weight = fc, 1.0 - p_keep     # law of C_1 + ... + C_g, and P(G = g)
    while weight > 1e-14:
        if term.size > pmf.size:
            pmf = np.concatenate([pmf, np.zeros(term.size - pmf.size)])
        pmf[:term.size] += weight * term
        term = np.convolve(term, fc)
        weight *= p_keep
    return Lifetime(pmf / pmf.sum())


# ---------------------------------------------------------------------------
# Without sensing: exact
# ---------------------------------------------------------------------------

def blind_prr(n_nodes: int, slots: int, subchannels: int = 1) -> float:
    """PRR of a link of SB-SPS without sensing, co-located nodes: exact.

    No reservation is excluded, so each node picks its resources from its own
    history (the slots it excludes for half duplex) and its own random draws:
    the resource processes of the nodes are independent. Averaged over the
    phase of generation, the resource of each node is uniform over the
    M = S F resources of every period. A packet is received if the receiver
    does not transmit in the slot of the transmitter (1 - 1/S) and none of the
    other N - 2 nodes is on its resource:

        PRR = (1 - 1/S) (1 - 1/M)^(N - 2)

    for any counter and any keep probability, which only change how long a
    conflict lasts (E[min(L, R)] periods, :attr:`Lifetime.mean_min_residual`).
    It is the same mean as SB-DS (:func:`~wilabv2xsim.validation.analytic.sbds_pair_prr`).
    """
    m = slots * subchannels
    return (1.0 - 1.0 / slots) * (1.0 - 1.0 / m) ** (n_nodes - 2)


# ---------------------------------------------------------------------------
# The number of selections in a run
# ---------------------------------------------------------------------------

def expected_selections(packets: ArrayLike, p_keep: float = 0.0,
                        counter: tuple[int, int] = (5, 15)) -> np.ndarray:
    """Expected number of resource selections of a node among its first ``packets`` packets.

    Exact when nothing but the counter triggers a reselection (fixed packet
    size, periodic traffic, a window that always contains the reservation):
    the node selects for its first packet, then for the packet that follows
    each reservation, so the selections are the renewals of the lifetimes
    L_1, L_2, ... (:func:`lifetime`), and

        E[selections among the first g packets] = sum_{k >= 0} P(L_1 + ... + L_k <= g - 1).

    Computed with the renewal equation u(0) = 1, u(n) = sum_l P(L = l) u(n - l),
    where u(n) is the probability that packet n + 1 is the first of a
    reservation. For large g it grows as g / E[L].
    """
    g = np.atleast_1d(np.asarray(packets, dtype=np.int64))
    if g.min() < 0:
        raise ValueError("packets must be non-negative")
    pmf = lifetime(p_keep, counter).pmf
    top = int(g.max())
    u = np.zeros(max(top, 1))
    u[0] = 1.0
    for n in range(1, top):
        steps = np.arange(1, min(n, pmf.size - 1) + 1)
        u[n] = float(pmf[steps] @ u[n - steps])
    cumulative = np.concatenate([[0.0], np.cumsum(u)])
    return cumulative[g]


# ---------------------------------------------------------------------------
# Simultaneous first selections, never changed
# ---------------------------------------------------------------------------

def frozen_prr_mean(n_nodes: int, slots: int, subchannels: int = 1) -> float:
    """Mean PRR when all the nodes select at the same instant and never reselect.

    Exact when every node generates its first packet in the same slot (a
    start window not longer than one slot) and ``sl_prob_resource_keep`` is 1.
    At the first selection nobody has transmitted yet, so every node chooses
    blindly and uniformly among the (S - 1) F resources of the common window
    (the slot of generation is outside it), independently of the others, and
    the assignment never changes. A link works if the receiver is not in the
    slot of the transmitter and no other node is on its resource:

        E[PRR] = (1 - 1/(S-1)) (1 - 1/((S-1) F))^(N-2)

    The PRR of one run is a function of that single assignment; its spread
    over independent runs is :func:`frozen_prr_variance`.
    """
    t = slots - 1
    return (1.0 - 1.0 / t) * (1.0 - 1.0 / (t * subchannels)) ** (n_nodes - 2)


def frozen_prr_variance(n_nodes: int, slots: int, subchannels: int = 1) -> float:
    """Variance over independent runs of the PRR of :func:`frozen_prr_mean`.

    The PRR of a run is W / (N (N - 1)), with W the number of ordered pairs
    (i, j) such that nobody else is on the resource of i and j is not in the
    slot of i. E[W^2] is a sum over the couples of ordered pairs, grouped by
    the nodes they share: the same pair, the reversed pair, the same
    transmitter, the same receiver, a chain (the receiver of one is the
    transmitter of the other, two orders), and four distinct nodes. With
    T = S - 1, a = 1 - 1/T, b = 1 - 1/(T F), c = 1 - 2/(T F),
    d = 1 - 1/T - 1/(T F), e = 1 - 2/T and s = (F - 1)/(T F) (two
    transmitters in the same slot on different subchannels):

        N (N-1) E[PRR^2] = a b^(N-2) + a c^(N-2)
                           + (N-2) [a^2 b^(N-3) + (s a + a e) c^(N-3) + 2 a d c^(N-3)]
                           + (N-2)(N-3) (s a^2 + a d^2) c^(N-4)
    """
    n, t, f = n_nodes, slots - 1, subchannels
    a, b, c = 1 - 1 / t, 1 - 1 / (t * f), 1 - 2 / (t * f)
    d, e, s = 1 - 1 / t - 1 / (t * f), 1 - 2 / t, (f - 1) / (t * f)
    total = a * b ** (n - 2) + a * c ** (n - 2)
    if n >= 3:
        total += (n - 2) * (a * a * b ** (n - 3) + (s * a + a * e) * c ** (n - 3) + 2 * a * d * c ** (n - 3))
    if n >= 4:
        total += (n - 2) * (n - 3) * (s * a * a + a * d * d) * c ** (n - 4)
    second_moment = total / (n * (n - 1))
    return second_moment - frozen_prr_mean(n_nodes, slots, subchannels) ** 2


# ---------------------------------------------------------------------------
# Two nodes, counter always 1: a two-state Markov chain
# ---------------------------------------------------------------------------

def two_node_chain(p_keep: float, window_slots: int) -> tuple[float, float]:
    """Transition probabilities of the collision of two simultaneous nodes with the counter always 1.

    Assumptions: two nodes that generate every packet in the same slot, one
    subchannel, a selection window of w = ``window_slots`` slots (w >= 2), the
    reselection counter always 1, no half-duplex exclusion. With the counter
    at 1 the keep draw is made at every transmission (TS 38.321
    Sec. 5.22.1.2): a node selects again in the next period with probability
    r = 1 - p_keep, independently of the past, and its SCI announces the next
    period exactly when it stays. X_k = 1 when the two nodes transmit in the
    same slot in period k; neither hears the other there (half duplex). From
    one period to the next:

    * both select again (r^2): neither announced anything, the choices are
      blind and uniform, X = 1 with probability q = 1/w;
    * one selects again (2 r (1 - r)): if it heard the other (X was 0) it
      avoids its slot, X = 0; if it did not (X was 1) its choice is blind,
      X = 1 with probability q;
    * neither does ((1 - r)^2): X does not change.

    So X is a Markov chain with a = P(1 | 0) = r^2 q and
    b = P(0 | 1) = r (2 - r) (1 - q). Its stationary collision probability is
    a / (a + b) = r q / (r q + (2 - r) (1 - q)), and the PRR is one minus it.
    Returns ``(a, b)``.
    """
    if not 0 <= p_keep < 1:
        raise ValueError("p_keep must be in [0, 1)")
    if window_slots < 2:
        raise ValueError("the window must hold at least two slots")
    r, q = 1 - p_keep, 1 / window_slots
    return r * r * q, r * (2 - r) * (1 - q)


def two_node_collided_periods(periods: int, p_keep: float, window_slots: int) -> tuple[float, float]:
    """Mean and variance of the number of collided periods among the first ``periods`` of a run.

    The chain of :func:`two_node_chain` from its first period, in which both
    nodes select blindly: P(X_0 = 1) = q. With pi = a / (a + b) and
    lam = 1 - a - b:

        p_k = P(X_k = 1) = pi + (q - pi) lam^k
        P(X_j = 1 | X_i = 1) = pi + (1 - pi) lam^(j - i),   j > i

    so the mean is the sum of the p_k, and the variance is
    sum_k p_k (1 - p_k) + 2 sum_{i<j} (p_i P(X_j = 1 | X_i = 1) - p_i p_j).
    Each node loses its packet in a collided period and in no other.
    """
    a, b = two_node_chain(p_keep, window_slots)
    pi, lam, q = a / (a + b), 1 - a - b, 1 / window_slots
    k = np.arange(periods)
    p = pi + (q - pi) * lam ** k
    after = periods - 1 - k                                   # periods after k
    geometric = lam * (1 - lam ** after) / (1 - lam)          # sum of lam^(j - k) over j > k
    later = p[::-1].cumsum()[::-1] - p                        # sum of p_j over j > k
    covariance = p * (after * pi + (1 - pi) * geometric - later)
    return float(p.sum()), float((p * (1 - p)).sum() + 2 * covariance.sum())


# ---------------------------------------------------------------------------
# Three nodes, counter always 1: a three-state Markov chain
# ---------------------------------------------------------------------------

def three_node_chain(p_keep: float, window_slots: int) -> tuple[np.ndarray, np.ndarray]:
    """The chain of three simultaneous nodes with the counter always 1: first period and transitions.

    The assumptions of :func:`two_node_chain`, with three nodes. The state of
    a period is how the nodes share the slots, in this order: all apart (D),
    two together and one apart (P), all together (T). What a node hears
    decides what it can avoid:

    * in D every node decodes the SCIs of the other two;
    * in P the two nodes of the pair decode the third one, alone in its slot,
      and not each other (half duplex); the third one decodes neither of the
      two, whose SCIs overlap with equal power;
    * in T nobody decodes anything.

    Every period each node stays with probability 1 - r = p_keep, and its SCI
    says so, or selects again. A node that selects again excludes the slots
    of the nodes that stay and that it decoded, and picks one of the others
    uniformly; nodes that select in the same period do not see each other.
    With u = 1 - r, q = 1/w, v = 1/(w - 1) and the three nodes placed blindly,
    beta = (D, P, T) = ((w-1)(w-2) q^2, 3 (w-1) q^2, q^2):

        from D:  P: 3 r^2 u v + r^3 beta_P       T: r^3 beta_T
        from P:  D: (2 r u^2 + r^2 u)(1 - v) + (2 r^2 u + r^3) beta_D
                 T: r u^2 q + (2 r^2 u + r^3) beta_T
        from T:  D: (3 r^2 u + r^3) beta_D
                 P: 3 r u^2 (1 - q) + (3 r^2 u + r^3) beta_P

    and the rest of each row stays where it is. The term r u^2 q from P to T
    is the third node alone selecting again: it falls on the slot of the pair
    with probability q because it cannot see it. Returns ``(start, step)``:
    ``start`` is beta, the first period, and ``step[x, y]`` the probability of
    state y after state x. With w = 2 the state D is never reached.
    """
    if not 0 <= p_keep < 1:
        raise ValueError("p_keep must be in [0, 1)")
    if window_slots < 2:
        raise ValueError("the window must hold at least two slots")
    w = window_slots
    r, u, q, v = 1 - p_keep, p_keep, 1 / w, 1 / (w - 1)
    beta = np.array([(w - 1) * (w - 2), 3 * (w - 1), 1]) * q * q
    step = np.zeros((3, 3))
    step[0, 1] = 3 * r * r * u * v + r ** 3 * beta[1]
    step[0, 2] = r ** 3 * beta[2]
    step[1, 0] = (2 * r * u * u + r * r * u) * (1 - v) + (2 * r * r * u + r ** 3) * beta[0]
    step[1, 2] = r * u * u * q + (2 * r * r * u + r ** 3) * beta[2]
    step[2, 0] = (3 * r * r * u + r ** 3) * beta[0]
    step[2, 1] = 3 * r * u * u * (1 - q) + (3 * r * r * u + r ** 3) * beta[1]
    step[np.arange(3), np.arange(3)] = 1 - step.sum(axis=1)
    return beta, step


def chain_sum_moments(start: ArrayLike, step: ArrayLike, values: ArrayLike, periods: int) -> tuple[float, float]:
    """Mean and variance of sum_k values[X_k] over the first ``periods`` periods of a Markov chain.

    With p_k the distribution of X_k (p_0 = ``start``, p_k = p_{k-1} ``step``)
    and f the values minus their mean over the run, so that the sum of f has
    zero mean:

        mean     = sum_k p_k . values
        variance = sum_k p_k . f^2 + 2 sum_{i<j} E[f(X_i) f(X_j)]
        E[f(X_i) f(X_j)] = p_i . (f * step^(j-i) f)

    The double sum is taken exactly, with h_n = step f + ... + step^n f.
    """
    start, step, values = (np.asarray(x, dtype=float) for x in (start, step, values))
    p = np.empty((periods, len(start)))
    p[0] = start
    for k in range(1, periods):
        p[k] = p[k - 1] @ step
    mean = float((p @ values).sum())
    f = values - mean / periods
    h = np.zeros((periods, len(start)))
    g = f.copy()
    for n in range(1, periods):
        g = step @ g
        h[n] = h[n - 1] + g
    variance = (p @ (f * f)).sum() + 2 * (p * (f * h[::-1])).sum()
    return mean, float(variance)


def three_node_lost_packets(periods: int, p_keep: float, window_slots: int) -> tuple[float, float]:
    """Mean and variance of the receptions lost in the first ``periods`` periods of :func:`three_node_chain`.

    Each period has 6 receptions (3 packets, 2 receivers each). In D none is
    lost. In P the packet of the single node is received by the other two,
    and the packets of the pair by nobody (one receiver transmits in that
    slot, the other gets two overlapping packets): 4 lost. In T all 6.
    """
    start, step = three_node_chain(p_keep, window_slots)
    return chain_sum_moments(start, step, (0, 4, 6), periods)
