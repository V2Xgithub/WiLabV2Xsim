"""Packet generation: when packets are generated and how large they are.

A traffic model answers two questions for each node: *how long until the next
packet* and *how many bytes is it*. Sizes and intervals are independent
choices, so any interval model can be combined with any size model:

    interval:  periodic | aperiodic (3GPP TR 37.885)
    size:      fixed | uniform_steps | choice

Variable sizes are first-class: every packet carries its own size, and the
MAC/PHY of each technology derives from it the frame duration (802.11p) or
the number of subchannels and the SINR threshold (NR sidelink).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Packet:
    """One application packet."""

    pid: int                 # unique id within the run
    source: int              # node id
    size_bytes: int
    generated_ns: int
    deadline_ns: int         # generation + packet delay budget
    tx_count: int = 0        # transmissions done (HARQ blind retransmissions)
    meta: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Sizes
# ---------------------------------------------------------------------------

class SizeModel:
    def draw(self, rng: np.random.Generator, node: int) -> int:
        raise NotImplementedError

    def largest(self) -> int:
        """Largest size the model can draw (used to check it fits the channel)."""
        raise NotImplementedError


@dataclass
class FixedSize(SizeModel):
    bytes: int = 300

    def draw(self, rng, node):
        return self.bytes

    def largest(self):
        return self.bytes


@dataclass
class UniformStepsSize(SizeModel):
    """Uniform over ``min, min+step, ..., max`` (TR 37.885 Sec. 6.1.5, aperiodic Model 1: 200:200:2000)."""

    min_bytes: int = 200
    max_bytes: int = 2000
    step_bytes: int = 200

    def draw(self, rng, node):
        n = (self.max_bytes - self.min_bytes) // self.step_bytes + 1
        return self.min_bytes + self.step_bytes * int(rng.integers(n))

    def largest(self):
        return self.min_bytes + self.step_bytes * ((self.max_bytes - self.min_bytes) // self.step_bytes)


@dataclass
class ChoiceSize(SizeModel):
    """Sizes drawn from a list with given probabilities (e.g. CAM with and without low-frequency container)."""

    values: tuple[int, ...] = (190, 300)
    probabilities: tuple[float, ...] = (0.8, 0.2)

    def draw(self, rng, node):
        return int(rng.choice(self.values, p=self.probabilities))

    def largest(self):
        return max(self.values)


# ---------------------------------------------------------------------------
# Intervals
# ---------------------------------------------------------------------------

class IntervalModel:
    def next_ns(self, rng: np.random.Generator, node: int) -> int:
        """Interval from one packet to the next."""
        raise NotImplementedError

    def mean_ns(self) -> int:
        """Mean interval."""
        raise NotImplementedError


@dataclass
class Periodic(IntervalModel):
    """Fixed period; the offset of each node is set by its first packet (:meth:`Traffic.first_ns`)."""

    interval_ns: int = 100_000_000

    def next_ns(self, rng, node):
        return self.interval_ns

    def mean_ns(self):
        return self.interval_ns


@dataclass
class Aperiodic(IntervalModel):
    """Constant part plus exponential part.

    TR 37.885 Sec. 6.1.5, aperiodic Model 1: 50 ms + Exp(mean 50 ms).
    """

    min_interval_ns: int = 50_000_000
    mean_extra_ns: int = 50_000_000

    def next_ns(self, rng, node):
        return self.min_interval_ns + int(rng.exponential(self.mean_extra_ns))

    def mean_ns(self):
        return self.min_interval_ns + self.mean_extra_ns


@dataclass
class Traffic:
    """Interval model + size model + packet delay budget + start window."""

    interval: IntervalModel
    size: SizeModel
    delay_budget_ns: int = 100_000_000
    start_window_ns: int = 1_000_000_000

    def first_ns(self, rng: np.random.Generator, node: int) -> int:
        """Time of the first packet of ``node``: uniform in [0, start window), for every interval model.

        As the MATLAB version (``mainInit.m``: "The packet generation times are
        initialized in a 1 second window"): the nodes enter the channel
        gradually, and each one sees the reservations of those already in.
        When all nodes start within one period instead, they all select
        their first SB-SPS resource almost blind, and the collisions last for
        seconds.
        """
        return int(rng.integers(self.start_window_ns))

    def entry_ns(self, rng: np.random.Generator, node: int) -> int:
        """Delay of the first packet of a node that enters during the run: uniform over one mean
        interval, at least 1 ns. The vehicle was already generating packets before it entered the scenario; as the
        MATLAB version (``mainPositionUpdate.m``: the next packet of a new vehicle within one
        ``allocationPeriod``)."""
        return int(rng.integers(1, self.interval.mean_ns() + 1))
