"""Node positions: the mobility providers and the snapshots they report.

The contract, in two dimensions:

* a provider goes through created -> started -> stopped: :meth:`~MobilityProvider.start`
  gives the first snapshot, at time 0; :meth:`~MobilityProvider.update` the snapshot
  at a later time; :meth:`~MobilityProvider.stop` ends it, and stopping twice, or
  before the start, is harmless. Updating before the start or after the stop is
  an error, and so is a time earlier than the last one, which leaves the
  provider as it was. There is no restart;
* an update at the time of the last one gives the same geometry and no events;
* a :class:`MobilitySnapshot` lists the nodes present (``ids``, the provider's
  own identities, in increasing order), their positions and velocities, and
  what happened since the previous snapshot: the nodes that entered (all of
  them in the first snapshot), that exited, and that were reset, i.e. stayed
  but jumped, so that everything that depends on the continuity of their
  trajectory (the correlated shadowing of their links) starts again.

Between two updates positions are constant, as in the MATLAB version. Two
providers are built in:

* :class:`FixedNodes`: nodes that never move (validation scenarios, RSUs);
* :class:`Highway`: straight multi-lane highway, vehicles at constant speed,
  wrap-around at the end of the road (a ring), as the highway scenarios of
  the MATLAB version and of 3GPP TR 37.885 (Annex A, Table A-1).

A third, :class:`~wilabv2xsim.traces.TraceMobility`, replays a mobility trace
(SUMO FCD output, or a table as the MATLAB version reads), with vehicles that
enter and leave.

To write a new provider, subclass :class:`MobilityProvider`: set ``positions``
and ``velocities`` in ``__init__`` (and ``ids`` if the nodes change) and
implement :meth:`~MobilityProvider._advance`, or :meth:`~MobilityProvider._move_to`
for a provider that follows a clock of its own, such as a trace.
:func:`check_provider` checks it against the contract.

The highway and the fixed nodes keep the same nodes from start to end, with
identities 0 .. N-1; the simulation gives each identity a node id that it
keeps for the whole run (:mod:`wilabv2xsim.core.registry`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, final

import numpy as np


class MobilityError(RuntimeError):
    """A violated rule of the mobility contract (state, time order)."""


def _frozen(a, dtype=float) -> np.ndarray:
    a = np.array(a, dtype=dtype)
    a.setflags(write=False)
    return a


_NONE = _frozen([], dtype=np.int64)


@dataclass(frozen=True)
class MobilitySnapshot:
    """What a mobility provider reports at one instant. Its arrays are read-only."""

    time_ns: int
    ids: np.ndarray          # (N,) identities of the nodes present, increasing
    positions: np.ndarray    # (N, 2) metres
    velocities: np.ndarray   # (N, 2) metres per second
    entered: np.ndarray      # identities that entered since the previous snapshot
    exited: np.ndarray       # identities that exited
    reset: np.ndarray        # identities present before and after whose geometry jumped
    ring_length_m: float | None = None   # distances are measured along a ring of this length

    @property
    def n_nodes(self) -> int:
        return len(self.ids)

    def speeds(self) -> np.ndarray:
        """(N,) speed of each node, m/s."""
        return np.hypot(self.velocities[:, 0], self.velocities[:, 1])

    def distances(self) -> np.ndarray:
        """(N, N) matrix of distances, along the ring when the road wraps around."""
        delta = self.positions[:, None, :] - self.positions[None, :, :]
        if self.ring_length_m is not None:
            dx = np.abs(delta[..., 0])
            delta[..., 0] = np.minimum(dx, self.ring_length_m - dx)
        return np.hypot(delta[..., 0], delta[..., 1])


class MobilityProvider:
    """Base class of the mobility models.

    A subclass sets ``positions`` ((N, 2), m) and ``velocities`` ((N, 2), m/s) in
    ``__init__``, and ``ids`` ((N,), increasing integers) when the nodes present
    change; without ``ids`` the nodes are 0 .. N-1. It implements :meth:`_advance`,
    or :meth:`_move_to`. ``ring_length_m`` when distances wrap around a ring,
    ``static`` when positions never change (no periodic update). The snapshots
    derive what entered and what exited from ``ids``.
    """

    positions: np.ndarray
    velocities: np.ndarray
    ids: np.ndarray | None = None
    ring_length_m: float | None = None
    static: bool = False

    _state: str = "created"
    _time_ns: int = 0
    _present: np.ndarray = _NONE      # ids of the last snapshot

    def _advance(self, dt_s: float) -> np.ndarray:
        """Move the nodes by ``dt_s`` seconds; return the indices of the nodes that jumped."""
        raise NotImplementedError

    def _move_to(self, time_ns: int) -> np.ndarray:
        """Move the nodes to ``time_ns`` (later than the last time); return the indices of the nodes that
        jumped. By default it calls :meth:`_advance` with the time elapsed; a provider with a clock of its
        own (a trace) overrides this instead."""
        return self._advance((time_ns - self._time_ns) / 1e9)

    @property
    def state(self) -> str:
        """``created``, ``started`` or ``stopped``."""
        return self._state

    @final
    def start(self) -> MobilitySnapshot:
        """First snapshot, at time 0: every node present has entered."""
        if self._state != "created":
            raise MobilityError(f"start() on a provider that is {self._state}: there is no restart")
        self._state, self._time_ns = "started", 0
        return self._snapshot()

    @final
    def update(self, time_ns: int) -> MobilitySnapshot:
        """Snapshot at ``time_ns`` (not earlier than the last one)."""
        if self._state != "started":
            raise MobilityError(f"update() on a provider that is {self._state}")
        time_ns = int(time_ns)
        if time_ns < self._time_ns:
            raise MobilityError(f"update at {time_ns} ns, before the last one at {self._time_ns} ns")
        if time_ns == self._time_ns:
            return self._snapshot()
        reset = self._move_to(time_ns)
        self._time_ns = time_ns
        return self._snapshot(reset=reset)

    @final
    def stop(self) -> None:
        """End the provider; harmless twice, and before the start."""
        if self._state == "started":
            self._state = "stopped"

    def _snapshot(self, *, reset=_NONE) -> MobilitySnapshot:
        ids = _frozen(np.arange(len(self.positions)) if self.ids is None else self.ids, dtype=np.int64)
        before = self._present
        if np.array_equal(before, ids):
            entered = exited = _NONE
        else:
            entered = _frozen(np.setdiff1d(ids, before, assume_unique=True), dtype=np.int64)
            exited = _frozen(np.setdiff1d(before, ids, assume_unique=True), dtype=np.int64)
        reset = np.asarray(reset, dtype=np.int64)
        if reset.size and (reset.min() < 0 or reset.max() >= len(ids)):
            raise MobilityError(f"reset nodes are not present: indices {reset.tolist()} of {len(ids)} nodes")
        self._present = ids
        return MobilitySnapshot(
            time_ns=self._time_ns, ids=ids, positions=_frozen(self.positions),
            velocities=_frozen(self.velocities), entered=entered, exited=exited,
            reset=_frozen(ids[reset], dtype=np.int64),
            ring_length_m=self.ring_length_m)


class FixedNodes(MobilityProvider):
    """Nodes at given positions, or on a line at a given spacing."""

    static = True

    def __init__(self, positions: np.ndarray | None = None, *, n_nodes: int | None = None,
                 spacing_m: float = 0.0):
        if positions is None:
            if n_nodes is None:
                raise ValueError("give either positions or n_nodes")
            positions = np.column_stack([np.arange(n_nodes) * spacing_m, np.zeros(n_nodes)])
        self.positions = np.asarray(positions, dtype=float).reshape(-1, 2)
        self.velocities = np.zeros_like(self.positions)

    def _advance(self, dt_s: float) -> np.ndarray:
        return _NONE


class Highway(MobilityProvider):
    """Straight highway with ``lanes_per_direction`` lanes in each direction.

    Vehicles are dropped uniformly at random along the road with the given
    density (vehicles per km, over all lanes), spread evenly over the lanes,
    move at constant speed |N(v, sigma^2)|, and re-enter from the other end
    when they leave the road, so the number of vehicles is constant (WiLab
    ``initVehiclePositions``, ETSI-Highway). ``wrap_around`` only changes the
    distance metric: with it, distances are measured along the ring, and a
    vehicle that crosses the end of the road keeps its links; without it, the
    vehicle reappears at the other end of an open road, and is reported as
    reset.
    """

    def __init__(self, rng: np.random.Generator, *, road_length_m: float = 2000.0,
                 lanes_per_direction: int = 3, lane_width_m: float = 4.0,
                 density_per_km: float = 100.0, speed_kmh: float = 70.0,
                 speed_std_kmh: float = 0.0, wrap_around: bool = True):
        n = int(round(density_per_km * road_length_m / 1000.0))
        lanes = 2 * lanes_per_direction
        lane = rng.permutation(np.arange(n) % lanes)   # balanced lanes, as WiLab ETSI-Highway
        x = rng.uniform(0.0, road_length_m, size=n)
        y = (lane + 0.5) * lane_width_m
        speed = np.abs(rng.normal(speed_kmh, speed_std_kmh, size=n)) / 3.6
        direction = np.where(lane < lanes_per_direction, 1.0, -1.0)
        self.positions = np.column_stack([x, y])
        self.speeds = speed
        self.direction = direction
        self.length = road_length_m
        self.ring_length_m = road_length_m if wrap_around else None

    @property
    def velocities(self) -> np.ndarray:
        """Along the road, from ``direction`` and ``speeds`` (one source for both)."""
        return np.column_stack([self.direction * self.speeds, np.zeros(len(self.speeds))])

    def _advance(self, dt_s: float) -> np.ndarray:
        x = self.positions[:, 0] + self.direction * self.speeds * dt_s
        wrapped = np.mod(x, self.length)
        wrapped[wrapped >= self.length] = 0.0      # np.mod of a tiny negative number gives the length
        self.positions[:, 0] = wrapped
        if self.ring_length_m is not None:
            return _NONE
        # on an open road a vehicle that leaves at one end re-enters at the other: a new link geometry
        return np.flatnonzero(wrapped != x)


def check_provider(make: Callable[[], MobilityProvider], *, step_ns: int = 100_000_000,
                   steps: int = 30) -> None:
    """Check a provider against the mobility contract; ``make`` builds a fresh one.

    Raises ``AssertionError`` naming the broken rule. Used by the tests for the
    built-in providers; run it on a provider of your own before using it.
    """
    p = make()
    p.stop()                                       # before the start: harmless
    try:
        p.update(step_ns)
    except MobilityError:
        pass
    else:
        raise AssertionError("update() before start() must raise MobilityError")
    first = p.start()
    assert first.time_ns == 0, "the first snapshot is at time 0"
    n = first.n_nodes
    assert first.ids.shape == (n,) and np.all(np.diff(first.ids) > 0), "ids are unique and increasing"
    assert np.array_equal(first.entered, first.ids), "every node enters in the first snapshot"
    assert first.exited.size == 0 and first.reset.size == 0, "no exit or reset in the first snapshot"
    try:
        p.start()
    except MobilityError:
        pass
    else:
        raise AssertionError("a second start() must raise MobilityError")
    last = first
    for k in range(1, steps + 1):
        s = p.update(k * step_ns)
        assert s.time_ns == k * step_ns, "the snapshot carries the time of the update"
        for name in ("positions", "velocities"):
            a = getattr(s, name)
            assert a.shape == (s.n_nodes, 2) and np.isfinite(a).all(), f"{name} are (N, 2) and finite"
            assert not a.flags.writeable, f"{name} of a snapshot are read-only"
        assert np.all(np.diff(s.ids) > 0), "ids are unique and increasing"
        assert np.isin(s.entered, s.ids).all() and np.isin(s.reset, s.ids).all(), \
            "entered and reset nodes are present"
        assert not np.isin(s.exited, s.ids).any(), "exited nodes are not present"
        assert np.isin(s.exited, last.ids).all(), "an exited node was present before"
        assert not np.isin(s.entered, last.ids).any(), "an entered node was not present before"
        assert np.isin(s.reset, last.ids).all(), "a reset node was present before"
        assert np.array_equal(np.union1d(np.setdiff1d(last.ids, s.exited), s.entered), s.ids), \
            "the nodes present are those of before, without the exited, with the entered"
        same = p.update(k * step_ns)
        assert np.array_equal(same.positions, s.positions) and np.array_equal(same.velocities, s.velocities), \
            "an update at the same time gives the same geometry"
        assert same.entered.size == same.exited.size == same.reset.size == 0, \
            "an update at the same time gives no events"
        last = s
    try:
        p.update(last.time_ns - 1)
    except MobilityError:
        pass
    else:
        raise AssertionError("an update earlier than the last one must raise MobilityError")
    assert p.update(last.time_ns).time_ns == last.time_ns, "a rejected update leaves the provider as it was"
    p.stop()
    p.stop()                                       # twice: harmless
    try:
        p.update(last.time_ns + step_ns)
    except MobilityError:
        pass
    else:
        raise AssertionError("update() after stop() must raise MobilityError")
