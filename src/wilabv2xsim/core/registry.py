"""Node identities: the registry and the active state.

A mobility provider names its nodes with its own identities (source ids, for
example the vehicle ids of a trace). The :class:`NodeRegistry` gives each pair
(namespace, source id) a node id, dense from 0 and never reused, so that a
node keeps its id for the whole run: if it leaves and comes back, and when
several providers (vehicles, roadside units) share a run. The registry holds
identities only, no positions and no flags.

The :class:`ActiveState` is the compact view of the nodes present at one
instant: their node ids in increasing order, their positions and velocities,
and, for every registered node id, its index in that view (-1 if absent). The
gains of the channel are indexed by that view. An index must never be kept
across two active states, since it can change when nodes enter or leave; a
node id can.

The highway and the fixed nodes keep their nodes for the whole run, so node
id, source id and index coincide. With a trace, nodes enter and leave: the
models keep what belongs to a node (MAC state, the age of its links) by node
id, and what belongs to the geometry of an instant (the gains of the links)
by index. A node that leaves and comes back keeps its node id, and starts
again as a new node.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..mobility import MobilitySnapshot


class RegistryError(RuntimeError):
    """An unknown identity, or a snapshot whose nodes do not follow from the previous one."""


class NodeRegistry:
    """(namespace, source id) -> node id, dense from 0, never reused, for one run."""

    def __init__(self) -> None:
        self._node_id: dict[tuple[str, int], int] = {}
        self._keys: list[tuple[str, int]] = []

    def __len__(self) -> int:
        return len(self._keys)

    def register(self, namespace: str, source_ids) -> np.ndarray:
        """Node ids of ``source_ids``; the new ones get the next free ids, in the order given."""
        out = np.empty(len(source_ids), dtype=np.int64)
        for k, sid in enumerate(np.asarray(source_ids, dtype=np.int64).tolist()):
            key = (namespace, sid)
            if key not in self._node_id:
                self._node_id[key] = len(self._keys)
                self._keys.append(key)
            out[k] = self._node_id[key]
        return out

    def resolve(self, namespace: str, source_ids) -> np.ndarray:
        """Node ids of identities already registered; an unknown one is an error."""
        try:
            return np.array([self._node_id[(namespace, sid)]
                             for sid in np.asarray(source_ids, dtype=np.int64).tolist()], dtype=np.int64)
        except KeyError as err:
            raise RegistryError(f"{err.args[0]} was never registered") from None

    def key(self, node_id: int) -> tuple[str, int]:
        """(namespace, source id) of a node id."""
        return self._keys[node_id]


def _frozen(a, dtype) -> np.ndarray:
    a = np.array(a, dtype=dtype)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class ActiveState:
    """The nodes present at one instant, as the simulation indexes them. Arrays are read-only."""

    time_ns: int
    node_ids: np.ndarray          # (N,) increasing; the index of a node is its position here
    positions: np.ndarray         # (N, 2) metres
    velocities: np.ndarray        # (N, 2) metres per second
    index_by_node_id: np.ndarray  # (registered,) index in this view, -1 if absent
    entered: np.ndarray           # node ids
    exited: np.ndarray
    reset: np.ndarray
    ring_length_m: float | None = None

    @property
    def n_nodes(self) -> int:
        return len(self.node_ids)

    def lookup(self, node_ids) -> np.ndarray:
        """Indices of node ids, -1 for a node that is absent or was registered after this state."""
        ids = np.asarray(node_ids, dtype=np.int64)
        known = (ids >= 0) & (ids < len(self.index_by_node_id))
        out = np.full(ids.shape, -1, dtype=np.int64)
        out[known] = self.index_by_node_id[ids[known]]
        return out

    def indices(self, node_ids) -> np.ndarray:
        """Indices of node ids that are present; an absent or unknown one is an error."""
        ids = np.asarray(node_ids, dtype=np.int64)
        if ids.size and (ids.min() < 0 or ids.max() >= len(self.index_by_node_id)):
            raise RegistryError(f"unknown node id among {ids.tolist()}")
        idx = self.index_by_node_id[ids]
        if np.any(idx < 0):
            raise RegistryError(f"node ids {ids[idx < 0].tolist()} are not present")
        return idx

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


def active_state(registry: NodeRegistry, namespace: str, snap: MobilitySnapshot,
                 previous: ActiveState | None) -> ActiveState:
    """The active state of a snapshot; ``previous`` is None for the first one.

    The nodes that enter are registered, in increasing order of their source ids: a new identity
    gets the next free node id, one that comes back keeps its own. A snapshot whose nodes are not
    those of ``previous`` without the exited and with the entered raises :class:`RegistryError`.
    """
    registry.register(namespace, snap.entered if previous is not None else snap.ids)
    node_ids = registry.resolve(namespace, snap.ids)
    entered = registry.resolve(namespace, snap.entered)
    exited = registry.resolve(namespace, snap.exited)
    if previous is not None and (entered.size or exited.size or len(node_ids) != previous.n_nodes):
        expected = np.union1d(np.setdiff1d(previous.node_ids, exited), entered)
        if not np.array_equal(expected, np.sort(node_ids)):
            raise RegistryError(f"at {snap.time_ns} ns the nodes present do not follow from the previous "
                                "ones and the nodes that entered and exited")
    order = np.argsort(node_ids, kind="stable")
    node_ids = node_ids[order]
    index = np.full(len(registry), -1, dtype=np.int64)
    index[node_ids] = np.arange(len(node_ids))
    return ActiveState(
        time_ns=snap.time_ns, node_ids=_frozen(node_ids, np.int64),
        positions=_frozen(snap.positions[order], float), velocities=_frozen(snap.velocities[order], float),
        index_by_node_id=_frozen(index, np.int64), entered=_frozen(entered, np.int64),
        exited=_frozen(exited, np.int64), reset=_frozen(registry.resolve(namespace, snap.reset), np.int64),
        ring_length_m=snap.ring_length_m)


def fixed_population(n_nodes: int) -> ActiveState:
    """The nodes 0 .. n-1, present from start to end, at the origin: for a model built on its own
    (a test of a MAC), without a mobility provider."""
    ids = np.arange(n_nodes)
    none = np.array([], dtype=np.int64)
    return ActiveState(time_ns=0, node_ids=_frozen(ids, np.int64), positions=_frozen(np.zeros((n_nodes, 2)), float),
                       velocities=_frozen(np.zeros((n_nodes, 2)), float), index_by_node_id=_frozen(ids, np.int64),
                       entered=_frozen(ids, np.int64), exited=_frozen(none, np.int64),
                       reset=_frozen(none, np.int64))
