"""The mobility contract: every provider passes check_provider."""

import numpy as np
import pytest

from wilabv2xsim.mobility import (FixedNodes, Highway, MobilityError, MobilityProvider, check_provider)

PROVIDERS = {
    "fixed": lambda: FixedNodes(n_nodes=5, spacing_m=10.0),
    "fixed_positions": lambda: FixedNodes(np.array([[0.0, 0.0], [3.0, 4.0]])),
    "ring": lambda: Highway(np.random.default_rng(1), road_length_m=500, density_per_km=40,
                            speed_kmh=120, speed_std_kmh=12),
    "open_road": lambda: Highway(np.random.default_rng(2), road_length_m=500, density_per_km=40,
                                 speed_kmh=120, speed_std_kmh=12, wrap_around=False),
}


@pytest.mark.parametrize("name", PROVIDERS)
def test_builtin_providers_pass_the_contract(name):
    check_provider(PROVIDERS[name])


def test_the_check_catches_a_provider_that_breaks_the_contract():
    class Drifting(FixedNodes):
        """Moves even when asked for the same instant again."""
        static = False

        def _advance(self, dt_s):
            self.positions = self.positions + 1.0
            return np.array([], dtype=np.int64)

    class Forgetful(Highway):
        """Reports, as reset, a node that is not there."""

        def _advance(self, dt_s):
            super()._advance(dt_s)
            return np.array([len(self.positions) + 7])

    check_provider(lambda: Drifting(n_nodes=3))   # same time: update() does not call _advance
    with pytest.raises(MobilityError, match="reset nodes are not present"):   # refused by the base class
        check_provider(lambda: Forgetful(np.random.default_rng(0), road_length_m=200, density_per_km=20))


def test_snapshot_is_a_copy_that_cannot_be_changed():
    p = FixedNodes(n_nodes=3, spacing_m=1.0)
    s = p.start()
    with pytest.raises(ValueError):
        s.positions[0, 0] = 9.0
    p.positions[0, 0] = 9.0        # the provider's own state does not leak into an old snapshot
    assert s.positions[0, 0] == 0.0


def test_open_road_jump_resets_only_the_vehicle_that_jumped():
    p = Highway(np.random.default_rng(3), road_length_m=300, density_per_km=30, speed_kmh=100,
                wrap_around=False)
    s = p.start()
    jumped = set()
    for k in range(1, 200):
        x_before = s.positions[:, 0].copy()
        s = p.update(k * 100_000_000)
        moved_back = np.flatnonzero(np.abs(s.positions[:, 0] - x_before) > 100)   # crossed the end
        assert set(s.reset.tolist()) == set(moved_back.tolist())
        jumped |= set(s.reset.tolist())
    assert jumped, "in 20 s at 100 km/h on 300 m some vehicle must re-enter"


def test_lifecycle_errors_name_the_state():
    p = FixedNodes(n_nodes=2)
    with pytest.raises(MobilityError, match="created"):
        p.update(1)
    p.start()
    p.stop()
    with pytest.raises(MobilityError, match="stopped"):
        p.update(1)
    with pytest.raises(MobilityError, match="no restart"):
        p.start()
    assert isinstance(p, MobilityProvider) and p.state == "stopped"
