"""Simulation time.

Time is an integer number of ticks; one tick is one nanosecond. Every timing
of IEEE 802.11p (8 us symbols, 13 us slots, 32 us SIFS) and of NR sidelink
(slots of 1/2^mu ms) is a whole number of nanoseconds, so integer ticks give
exact slot boundaries and exact comparisons, with no floating-point drift.

Configured times are converted once, here, and rejected when they are not a
whole number of ticks. Random times (exponential inter-arrivals, uniform
offsets) are quantized with :func:`quantize`, which always rounds down.
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import math

TICKS_PER_SECOND = 1_000_000_000
"""One tick is 1 ns."""


def seconds_to_ticks(seconds: float | int | str | Decimal | Fraction) -> int:
    """Convert a configured time to ticks, exactly.

    The value goes through its decimal text, so ``0.1`` becomes exactly
    100 000 000 ticks. A value that is not a whole number of nanoseconds raises
    ``ValueError`` instead of being rounded silently.
    """
    if isinstance(seconds, Fraction):
        exact = seconds * TICKS_PER_SECOND
    else:
        exact = Fraction(Decimal(str(seconds))) * TICKS_PER_SECOND
    if exact.denominator != 1:
        raise ValueError(f"{seconds} s is not a whole number of ticks (1 tick = 1 ns)")
    return int(exact)


def ticks_to_seconds(ticks: int) -> float:
    return ticks / TICKS_PER_SECOND


def quantize(seconds: float) -> int:
    """Quantize a random time to ticks, rounding down (the documented rule)."""
    return math.floor(seconds * TICKS_PER_SECOND)
