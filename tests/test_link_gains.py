"""The channel publishes the gains of every link whole, read-only, current only."""

import numpy as np
import pytest

from wilabv2xsim.channel import Channel, LinkGainProvider, LinkGains, PathLoss


def _channel():
    return Channel(np.random.default_rng(5), PathLoss(), shadowing_std_db=3.0)


def test_update_publishes_a_new_read_only_state():
    ch = _channel()
    pos = np.array([[0.0, 0.0], [50.0, 0.0], [120.0, 0.0]])
    d = np.abs(pos[:, None, 0] - pos[None, :, 0])
    first = ch.update(pos, d, 0.0)
    assert isinstance(first, LinkGains) and ch.state is first
    assert ch.gain_db is first.gain_db and ch.distance_m is first.distance_m
    with pytest.raises(ValueError):
        first.gain_db[0, 1] = 0.0
    second = ch.update(pos, d, np.full((3, 3), 10.0))
    assert ch.state is second and second is not first
    assert not np.array_equal(first.gain_db, second.gain_db)    # the old state is left as it was
    assert np.all(np.diag(second.gain_db) == 0) and np.all(second.gain_db <= 0)


def test_a_new_model_implements_the_two_methods():
    assert issubclass(Channel, LinkGainProvider)
    with pytest.raises(NotImplementedError):
        LinkGainProvider().update(np.zeros((1, 2)), np.zeros((1, 1)), 0.0)
