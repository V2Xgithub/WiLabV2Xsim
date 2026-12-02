"""Named random-number streams.

Every subsystem draws from its own stream, derived from the run seed and the
stream name. Adding draws in one subsystem therefore does not change the
numbers seen by the others, and two runs with the same seed are identical.

The name is turned into a spawn key with CRC-32, which is stable across
Python versions and platforms (Python's ``hash()`` is not).
"""

from __future__ import annotations

import zlib

import numpy as np


class RandomStreams:
    """Factory and cache of the named streams of one run."""

    def __init__(self, seed: int):
        if not 0 <= seed < 2**63:
            raise ValueError("seed must be a non-negative 63-bit integer")
        self.seed = seed
        self._streams: dict[str, np.random.Generator] = {}

    def __call__(self, name: str) -> np.random.Generator:
        """Return the stream called ``name``, creating it on first use."""
        if name not in self._streams:
            key = zlib.crc32(name.encode("utf-8"))
            seq = np.random.SeedSequence(self.seed, spawn_key=(key,))
            self._streams[name] = np.random.Generator(np.random.PCG64(seq))
        return self._streams[name]

    @property
    def names(self) -> list[str]:
        return sorted(self._streams)
