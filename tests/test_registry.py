"""Node registry and active state."""

import numpy as np
import pytest

from wilabv2xsim.core.registry import ActiveState, NodeRegistry, RegistryError, active_state
from wilabv2xsim.mobility import FixedNodes, Highway, MobilitySnapshot


def test_ids_are_dense_never_reused_and_kept_by_identity():
    r = NodeRegistry()
    assert r.register("cars", [10, 3]).tolist() == [0, 1]
    assert r.register("rsu", [10]).tolist() == [2]             # same source id, other namespace
    assert r.register("cars", [3, 99, 10]).tolist() == [1, 3, 0]   # known ids keep theirs
    assert len(r) == 4 and r.key(3) == ("cars", 99)
    assert r.resolve("cars", [99]).tolist() == [3]
    with pytest.raises(RegistryError):
        r.resolve("cars", [5])


def test_active_state_of_a_builtin_provider_keeps_indices_equal_to_ids():
    p = Highway(np.random.default_rng(4), road_length_m=400, density_per_km=25)
    r = NodeRegistry()
    a = active_state(r, "mobility", p.start(), None)
    assert a.node_ids.tolist() == list(range(a.n_nodes)) == a.index_by_node_id.tolist()
    assert np.array_equal(a.entered, a.node_ids) and a.exited.size == 0
    b = active_state(r, "mobility", p.update(100_000_000), a)
    assert np.array_equal(b.node_ids, a.node_ids) and b.entered.size == 0
    assert np.array_equal(b.distances(), p.update(100_000_000).distances())
    assert not b.positions.flags.writeable


def test_indices_refuse_absent_and_unknown_nodes():
    r = NodeRegistry()
    a = active_state(r, "m", FixedNodes(n_nodes=3).start(), None)
    assert a.indices([2, 0]).tolist() == [2, 0]
    with pytest.raises(RegistryError, match="unknown"):
        a.indices([3])
    state = ActiveState(0, np.array([0, 2]), np.zeros((2, 2)), np.zeros((2, 2)), np.array([0, -1, 1]),
                        np.array([], int), np.array([], int), np.array([], int))
    with pytest.raises(RegistryError, match="not present"):
        state.indices([1])


def _snap(t, ids, entered=(), exited=()):
    ids = np.array(ids, dtype=np.int64)
    return MobilitySnapshot(time_ns=t, ids=ids, positions=np.zeros((len(ids), 2)),
                            velocities=np.zeros((len(ids), 2)), entered=np.array(entered, dtype=np.int64),
                            exited=np.array(exited, dtype=np.int64), reset=np.array([], dtype=np.int64))


def test_nodes_that_enter_get_new_ids_and_a_node_that_comes_back_keeps_its_own():
    r = NodeRegistry()
    a = active_state(r, "m", _snap(0, [5, 9], entered=[5, 9]), None)
    b = active_state(r, "m", _snap(1, [5, 7], entered=[7], exited=[9]), a)
    assert b.node_ids.tolist() == [0, 2] and b.entered.tolist() == [2] and b.exited.tolist() == [1]
    assert b.index_by_node_id.tolist() == [0, -1, 1]
    c = active_state(r, "m", _snap(2, [5, 7, 9], entered=[9]), b)
    assert c.node_ids.tolist() == [0, 1, 2] and c.entered.tolist() == [1]   # 9 is node 1 again
    assert c.lookup([1, 2, 3]).tolist() == [1, 2, -1] and b.lookup([1, 2]).tolist() == [-1, 1]


def test_a_snapshot_that_does_not_follow_from_the_previous_one_is_refused():
    r = NodeRegistry()
    a = active_state(r, "m", _snap(0, [0, 1], entered=[0, 1]), None)
    with pytest.raises(RegistryError, match="never registered"):
        active_state(r, "m", _snap(1, [0, 1, 2]), a)              # 2 appears without entering
    with pytest.raises(RegistryError, match="do not follow"):
        active_state(r, "m", _snap(1, [0], exited=[]), a)          # 1 vanishes without exiting
    b = active_state(r, "m", _snap(1, [0], exited=[1]), a)
    with pytest.raises(RegistryError, match="do not follow"):
        active_state(r, "m", _snap(2, [0, 1]), b)                  # 1 comes back without entering
