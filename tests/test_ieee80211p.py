"""IEEE 802.11p MAC: the backoff draw, and the slots kept when the backoff freezes."""

from types import SimpleNamespace

import numpy as np
import pytest

from wilabv2xsim import traffic as traffic_module
from wilabv2xsim.config import load_config
from wilabv2xsim.ieee80211p.mac import SLOT_NS, Ieee80211p
from wilabv2xsim.simulation import Simulation


class _Clock:
    now = 0

    def schedule(self, *args, **kwargs):
        return None


def test_backoff_is_uniform_from_0_to_cw():
    cfg = SimpleNamespace(aifsn=6, bandwidth_mhz=10.0, noise_figure_db=9.0, cw=15)
    mac = Ieee80211p(_Clock(), np.random.default_rng(1), cfg, channel=None, metrics=None, nodes=1)
    draws = []
    for _ in range(16_000):
        mac._start_backoff(0, new=True)
        draws.append(mac.backoff_slots[0])
        assert mac.backoff_end[0] == mac.aifs_ns + draws[-1] * SLOT_NS
    counts = np.bincount(draws, minlength=16)
    assert len(counts) == 16                      # values 0..15 only
    # each of the 16 values has probability 1/16: 1000 expected, standard deviation 31
    assert counts.min() > 1000 - 5 * 31 and counts.max() < 1000 + 5 * 31


class _Draws:
    """The backoff draws of a test, in the order in which the nodes draw them."""

    def __init__(self, values):
        self.values = list(values)

    def integers(self, low, high):
        return self.values.pop(0)


@pytest.mark.parametrize("frame_start_ns, kept", [
    (50_000, 4),      # during the AIFS: no slot has ended
    (140_000, 2),     # the example of the wiki: two slots ended, the third has begun
    (148_999, 2),     # the third slot has 1 ns left: it has not ended (kept 1 before 28 November 2026)
    (149_000, 1),     # the third slot has just ended, and the backoff ends exactly one slot later
    (149_001, None),  # within one slot of the end: the node transmits anyway, and the frames collide
])
def test_frozen_backoff_keeps_the_slots_that_have_not_ended(monkeypatch, frame_start_ns, kept):
    """A slot of the backoff counts only once it has ended (docs/wiki/IEEE-802.11p.md, the example).

    Node 1 draws 4 slots at t0 on an idle channel: it would transmit 110 + 4 x 13 = 162 us later.
    Node 0 draws 0 slots, timed so that its frame of 448 us starts ``frame_start_ns`` after t0.
    Node 1 freezes with ``kept`` slots and transmits AIFS + ``kept`` slots after the frame.
    """
    t0, aifs, frame = 1_000_000, 110_000, 448_000
    first = [t0 + frame_start_ns - aifs, t0]
    monkeypatch.setattr(traffic_module.Traffic, "first_ns", lambda self, rng, node: first[node])
    sim = Simulation(load_config({
        "simulation": {"duration_s": 0.01, "warmup_s": 0.0},
        "scenario": {"type": "fixed", "n_nodes": 2},
        "traffic": {"interval": {"type": "periodic", "period_s": 1.0}, "size": {"type": "fixed", "bytes": 300},
                    "start_window_s": 0.005},
        "channel": {"path_loss": {"model": "constant", "loss_db": 80}, "shadowing_std_db": 0},
        "technology": {"type": "ieee80211p", "mcs": 2}}))
    tech = sim.tech
    tech.rng = _Draws([0, 4] if first[0] <= first[1] else [4, 0])
    starts, frozen = {}, []
    end_backoff = tech._end_backoff

    def spy(node):
        end_backoff(node)
        starts[node] = sim.sim.now
        if node == 0:
            frozen.append(int(tech.backoff_slots[1]))

    tech._end_backoff = spy
    sim.run()
    assert starts[0] == t0 + frame_start_ns
    if kept is None:
        assert frozen == [4] and starts[1] == t0 + aifs + 4 * SLOT_NS      # never frozen
    else:
        assert frozen == [kept]
        assert starts[1] == starts[0] + frame + aifs + kept * SLOT_NS
