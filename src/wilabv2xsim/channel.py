"""Large-scale channel: path loss, vehicle blockage, shadowing, and fast fading.

The channel produces one matrix, ``gain_db[i, j]``: the large-scale gain from
node i to node j (negative path loss minus blockage plus shadowing). It is
recomputed at each mobility update and stays constant in between, as in
the MATLAB version (``computeChannelGain``), and published whole as a read-only
:class:`LinkGains` (``Channel.state``); :class:`LinkGainProvider` is what another
channel model implements. Fast fading, when enabled, is drawn independently for
each transmission and each receiver at reception time.

Path-loss models (ported from ``initiateChannelModelParameters`` of the MATLAB version):

* ``winner_b1``     WINNER+ B1 LOS (dual slope with breakpoint), WiLab model 0
* ``single_slope``  L0 + 10 beta log10(d), WiLab model 1
* ``3gpp_highway``  32.4 + 20 log10(f_GHz) + 10 beta log10(d) (TR 37.885 Table 6.2.1-1,
                    highway LOS, beta = 2); WiLab model 4, which always adds the blockage below
* ``constant``      the same loss for every link, for validation scenarios

Blockage (NLOSv), off by default, adds a fixed loss for each vehicle that
obstructs the link (``nlosv_db_per_vehicle``; 6.9 dB in the MATLAB version).
The value and the sum over vehicles are WiLab choices: ETSI TR 103 257-1
Sec. 5.4.2.4.1 gives one loss per blocked link, computed by knife-edge
diffraction or drawn at random.

The gain is capped at 0 dB (``min(1, gain)`` in WiLab), so very short
distances never amplify.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

SPEED_OF_LIGHT = 299_792_458.0
BOLTZMANN_DBM_HZ = -174.0  # thermal noise density at 290 K, dBm/Hz


def noise_dbm(bandwidth_hz: float, noise_figure_db: float) -> float:
    return BOLTZMANN_DBM_HZ + 10 * math.log10(bandwidth_hz) + noise_figure_db


# Loss at 1 m and exponent of the models that take them, used when they are not given:
# 3gpp_highway as TR 37.885 (32.4 dB before the 20 log10 f term), single_slope as WiLab model 1.
PATH_LOSS_DEFAULTS = {"3gpp_highway": (32.4, 2.0), "single_slope": (47.86, 2.2)}


@dataclass
class PathLoss:
    model: str = "3gpp_highway"
    carrier_ghz: float = 5.9
    l0_db: float | None = None    # single_slope / 3gpp_highway: loss at 1 m (3gpp: before the 20 log f term)
    beta: float | None = None     # path-loss exponent; None: the model's value (PATH_LOSS_DEFAULTS)
    antenna_height_m: float = 1.5  # winner_b1
    loss_db: float = 80.0         # constant

    def __post_init__(self) -> None:
        l0, beta = PATH_LOSS_DEFAULTS.get(self.model, (None, None))
        if self.l0_db is None:
            self.l0_db = l0
        if self.beta is None:
            self.beta = beta

    def __call__(self, d: np.ndarray) -> np.ndarray:
        """Path loss in dB for distances ``d`` in metres (d >= 1 m enforced)."""
        d = np.maximum(np.asarray(d, dtype=float), 1.0)
        f = self.carrier_ghz
        if self.model == "3gpp_highway":
            return self.l0_db + 20 * math.log10(f) + 10 * self.beta * np.log10(d)
        if self.model == "single_slope":
            return self.l0_db + 10 * self.beta * np.log10(d)
        if self.model == "winner_b1":
            h_eff = self.antenna_height_m - 1.0
            d_bp = 4 * h_eff * h_eff * f * 1e9 / SPEED_OF_LIGHT
            near = 27.0 + 20 * math.log10(f) + 22.7 * np.log10(d)
            far = 7.56 - 34.6 * math.log10(h_eff) + 2.7 * math.log10(f) + 40 * np.log10(d)
            return np.where(d <= d_bp, near, far)
        if self.model == "constant":
            return np.full_like(d, self.loss_db)
        raise ValueError(f"unknown path-loss model {self.model!r}")


def count_blocking_vehicles(positions: np.ndarray, ring_length_m: float | None = None,
                            threshold_m: float = 1.5, *, max_lanes: int = 32) -> np.ndarray:
    """Number of vehicles obstructing each link (WiLab ``calculateNLOSv``).

    A vehicle obstructs the link i-j when it is within ``threshold_m`` of the
    segment i-j and its projection falls inside the segment. On a ring road
    the segment is taken along the shorter way round.

    Vehicles on a highway sit on a few lanes. For a link and a lane, both
    conditions are affine in the abscissa of the candidate blocker, so each
    one is an open interval of abscissae, and the count is the number of lane
    vehicles inside the intersection, found by bisection on the sorted lane:
    O(N^2 lanes log N) instead of O(N^3) (20 times faster at 1000 vehicles,
    50 at 2000). With more than ``max_lanes`` distinct ordinates (free
    positions) it falls back to the direct count, which it reproduces.
    """
    x, y = positions[:, 0], positions[:, 1]
    lanes = np.unique(y)
    if len(lanes) > max_lanes:
        return _count_blocking_direct(positions, ring_length_m, threshold_m)
    ring = ring_length_m or None
    n = len(x)
    dx = x[None, :] - x[:, None]          # from i to j
    if ring:
        dx = (dx + ring / 2) % ring - ring / 2
    dy = y[None, :] - y[:, None]
    seg2 = dx * dx + dy * dy
    seg = np.sqrt(seg2)
    blocked = np.zeros((n, n), dtype=np.int32)
    eps = 1e-6   # the end points (projection 0 or 1: the link's own nodes) never block
    with np.errstate(divide="ignore", invalid="ignore"):
        for lane in lanes:
            xs = np.sort(x[y == lane])
            if ring:
                xs = np.concatenate([xs - ring, xs, xs + ring])
            py = lane - y[:, None] + np.zeros_like(dx)
            # distance from the line below the threshold: |px dy - py dx| < thr |ij|
            a = (py * dx - threshold_m * seg) / dy
            b = (py * dx + threshold_m * seg) / dy
            lo1, hi1 = np.minimum(a, b), np.maximum(a, b)
            flat = dy == 0                 # link along the lane: the condition is |py| < thr
            near = np.abs(py) < threshold_m
            lo1 = np.where(flat, np.where(near, -np.inf, np.inf), lo1)
            hi1 = np.where(flat, np.where(near, np.inf, -np.inf), hi1)
            # projection inside the segment: 0 < px dx + py dy < |ij|^2
            c = -py * dy / dx
            e = (seg2 - py * dy) / dx
            lo = np.maximum(lo1, np.minimum(c, e) + eps)
            hi = np.minimum(hi1, np.maximum(c, e) - eps)
            if ring:
                lo, hi = np.maximum(lo, -ring / 2), np.minimum(hi, ring / 2)
            valid = (hi > lo) & (seg2 > 0)
            xi = np.broadcast_to(x[:, None], dx.shape)[valid]
            count = np.searchsorted(xs, xi + hi[valid], "left") - np.searchsorted(xs, xi + lo[valid], "right")
            blocked[valid] += np.maximum(count, 0).astype(np.int32)
    return blocked


def _count_blocking_direct(positions: np.ndarray, ring_length_m: float | None = None,
                           threshold_m: float = 1.5) -> np.ndarray:
    """The same count, vehicle by vehicle: O(N^3), WiLab ``calculateNLOSv`` as written."""
    x, y = positions[:, 0], positions[:, 1]
    n = len(x)
    dx = x[None, :] - x[:, None]          # from i to j
    if ring_length_m:
        dx = (dx + ring_length_m / 2) % ring_length_m - ring_length_m / 2
    dy = y[None, :] - y[:, None]
    seg2 = dx * dx + dy * dy
    seg2[seg2 == 0] = np.inf
    blocked = np.zeros((n, n), dtype=np.int32)
    for k in range(n):
        px = x[k] - x[:, None]
        if ring_length_m:
            px = (px + ring_length_m / 2) % ring_length_m - ring_length_m / 2
        py = y[k] - y[:, None]
        t = (px * dx + py * dy) / seg2          # projection parameter along i -> j
        cross = np.abs(px * dy - py * dx) / np.sqrt(seg2)
        hit = (t > 0) & (t < 1) & (cross < threshold_m)
        hit[k, :] = False
        hit[:, k] = False
        blocked += hit
    return blocked


def _frozen(a) -> np.ndarray:
    a = np.array(a, dtype=float)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class LinkGains:
    """The large-scale state of every link after one update. Arrays are read-only, (N, N), indexed
    by the nodes of the active state the update was computed for."""

    gain_db: np.ndarray       # gain from node i to node j, dB, capped at 0
    distance_m: np.ndarray    # distance of the link, m


class LinkGainProvider:
    """What a channel model gives the rest of the simulation.

    :meth:`update` computes the large-scale gains of every link for the geometry of a mobility
    update and publishes them whole, as :attr:`state`: the MAC models read only the current state,
    never a mix of two updates, and cannot change it. :meth:`fading_db` draws the fast fading of
    the transmissions of one instant. The model never sees node identities: it gets positions,
    distances and, per link, how far its ends have moved since the last update (infinity after a
    jump, so that what depends on the past of the link starts again). When nodes have entered or
    left since the last update, ``previous_index`` gives, for each node, its index in the last
    update, or -1 for a node that was not there: a model that keeps a history of the links (the
    shadowing) carries it over by it.
    """

    state: LinkGains | None = None

    def update(self, positions: np.ndarray, distances: np.ndarray, moved_m: np.ndarray | float,
               ring_length_m: float | None = None, previous_index: np.ndarray | None = None) -> LinkGains:
        raise NotImplementedError

    def fading_db(self, shape) -> np.ndarray:
        raise NotImplementedError

    @property
    def gain_db(self) -> np.ndarray:
        """``state.gain_db``."""
        return self.state.gain_db

    @property
    def distance_m(self) -> np.ndarray:
        """``state.distance_m``."""
        return self.state.distance_m


class Channel(LinkGainProvider):
    """Large-scale gains between all nodes, refreshed at each mobility update."""

    def __init__(self, rng: np.random.Generator, path_loss: PathLoss, *,
                 shadowing_std_db: float = 3.0, decorrelation_m: float = 25.0,
                 nlosv_db_per_vehicle: float | None = None, rayleigh_fading: bool = False,
                 fading_rng: np.random.Generator | None = None):
        self.rng = rng
        self.path_loss = path_loss
        self.shadowing_std_db = shadowing_std_db
        self.decorrelation_m = decorrelation_m
        self.nlosv_db = nlosv_db_per_vehicle
        self.rayleigh_fading = rayleigh_fading
        self.fading_rng = fading_rng if fading_rng is not None else rng
        self.shadowing_db: np.ndarray | None = None   # the history of the links, internal to the model

    def update(self, positions: np.ndarray, distances: np.ndarray, moved_m: np.ndarray | float,
               ring_length_m: float | None = None, previous_index: np.ndarray | None = None) -> LinkGains:
        """Compute and publish the gains of the new geometry.

        Shadowing follows the Gudmundson model: with ``dm`` the entry of
        ``moved_m`` for the link,
        S_new = exp(-dm/D) S_old + sqrt(1 - exp(-2 dm/D)) N(0, sigma^2),
        and the matrix is kept symmetric (reciprocal links). The simulation
        passes as ``dm`` the larger of the distances travelled by the two nodes
        since the last update, and infinity for a vehicle that re-entered an
        open road. The MATLAB version 7.0 takes instead the change in the
        length of the link, |d(t) - d(t - dt)| (``updateDistanceChangeForShadowing``):
        there, two vehicles driving in the same direction at similar speeds keep
        almost the same shadowing. When the nodes changed (``previous_index``), the shadowing of
        the links between nodes present before and after is carried over, and a link with a new
        node gets a new, independent value.
        """
        n = len(positions)
        loss = self.path_loss(distances)
        if self.nlosv_db:
            loss = loss + self.nlosv_db * count_blocking_vehicles(positions, ring_length_m)
        if self.shadowing_std_db > 0:
            fresh = self.rng.standard_normal((n, n)) * self.shadowing_std_db
            old = self.shadowing_db
            if old is not None and previous_index is not None:
                prev = np.asarray(previous_index, dtype=np.int64)
                kept = np.flatnonzero(prev >= 0)
                old = np.zeros((n, n))
                old[np.ix_(kept, kept)] = self.shadowing_db[np.ix_(prev[kept], prev[kept])]
                new = prev < 0
                moved_m = np.array(np.broadcast_to(moved_m, (n, n)), dtype=float)
                moved_m[new, :] = np.inf
                moved_m[:, new] = np.inf
            if old is None:
                s = fresh
            else:
                a = np.exp(-np.asarray(moved_m) / self.decorrelation_m)
                s = a * old + np.sqrt(1 - a * a) * fresh
            s = np.triu(s, 1)
            self.shadowing_db = s + s.T
        else:
            self.shadowing_db = np.zeros((n, n))
        gain = -loss + self.shadowing_db
        np.fill_diagonal(gain, 0.0)
        self.state = LinkGains(gain_db=_frozen(np.minimum(gain, 0.0)), distance_m=_frozen(distances))
        return self.state

    def fading_db(self, shape) -> np.ndarray:
        """Rayleigh fading power gains in dB (exponential with unit mean), or zeros."""
        if not self.rayleigh_fading:
            return np.zeros(shape)
        return 10 * np.log10(self.fading_rng.exponential(1.0, size=shape))
