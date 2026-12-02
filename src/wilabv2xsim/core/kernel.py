"""Discrete-event kernel.

The kernel owns the clock and the future-event set. An event is a callback
scheduled at an integer tick with a phase; events run in the order

    (tick, phase, subkey, sequence number)

so that events at the same instant run in a fixed, documented order: the
phase decides first (see :class:`Phase`), then the subkey (usually the node
index, as in the MATLAB version, where equal-time ties go to the lowest vehicle
index), then insertion order.

There is no global time step. Each subsystem schedules its own next event:
NR sidelink schedules slot boundaries, 802.11p schedules backoff expiries and
end-of-frame events, mobility schedules its periodic update.

Two guards catch causality bugs early:

* an event may not be scheduled in the past, nor at the current tick in a
  phase that has already run at this tick;
* more than ``max_events_per_tick`` events at the same tick raise an error
  (a zero-time loop).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import IntEnum
import heapq
import itertools
import time as _wallclock
from typing import Any, Callable


class Phase(IntEnum):
    """Order of events at the same tick (lower runs first).

    The gaps between values leave room for new phases. NR slots close
    before the next one opens, on exact boundaries; within a tick the order
    of the MATLAB version of WiLabV2Xsim is kept (packet generation first,
    then 802.11p, then position update).
    """

    SLOT_END = 10       # close NR slot k-1: receptions are decided
    PACKET_GEN = 20     # new packets enter the MAC queues
    MAC_11P = 30        # 802.11p channel access, start and end of frames
    MOBILITY = 40       # positions are updated
    CHANNEL = 50        # link gains are refreshed from the new positions
    MEASUREMENT = 60    # CBR and other channel measurements
    SCHEDULER = 70      # NR resource (re)selection
    REEVALUATION = 75   # NR re-evaluation of selected resources not yet announced (T3 before them)
    SLOT_START = 80     # open NR slot k: transmissions start
    METRICS = 90        # periodic statistics, progress


class SimulationError(RuntimeError):
    """A violated kernel rule (scheduling in the past, zero-time loop, ...)."""


@dataclass(order=True)
class _Event:
    tick: int
    phase: int
    subkey: int
    seq: int
    callback: Callable[..., Any] = field(compare=False)
    args: tuple = field(compare=False)
    cancelled: bool = field(default=False, compare=False)


def _phase_name(phase: int) -> str:
    """Name of a phase for error messages; numbers outside :class:`Phase` are shown as such."""
    try:
        return Phase(phase).name
    except ValueError:
        return str(phase)


class Simulator:
    """Clock and event queue of one run.

    Parameters
    ----------
    end_tick:
        Last tick at which events may run (inclusive).
    max_events_per_tick:
        Guard against zero-time loops.
    trace:
        Record every executed event in :attr:`trace` as (tick, phase, subkey,
        sequence number, callback). Off by default; it only observes.

    A simulator runs once: its :attr:`state` goes from ``created`` to
    ``running`` and then ``completed``, or ``failed`` if an event raised.
    """

    def __init__(self, end_tick: int, *, max_events_per_tick: int = 1_000_000, trace: bool = False):
        self.end_tick = int(end_tick)
        self.max_events_per_tick = max_events_per_tick
        self._now = 0
        self._phase_done = -1  # last phase dispatched at the current tick
        self._same_tick = 0
        self._queue: list[_Event] = []
        self._seq = itertools.count()
        self._state = "created"
        self.events_executed = 0
        self.events_cancelled = 0
        self.max_queue_size = 0
        self.events_by_callback: Counter[str] = Counter()
        self.wallclock_s = 0.0
        self.trace: list[tuple[int, int, int, int, str]] | None = [] if trace else None

    @property
    def now(self) -> int:
        """Current time in ticks."""
        return self._now

    @property
    def state(self) -> str:
        """``created``, ``running``, ``completed`` or ``failed``."""
        return self._state

    def schedule(self, tick: int, phase: Phase, callback: Callable[..., Any], *args: Any,
                 subkey: int = 0) -> _Event:
        """Schedule ``callback(*args)`` at ``tick``; return a handle for :meth:`cancel`."""
        tick = int(tick)
        if tick < self._now or (tick == self._now and phase < self._phase_done):
            # also after run() returns: the phase already dispatched at this tick stays done
            raise SimulationError(
                f"cannot schedule {getattr(callback, '__qualname__', callback)} at tick {tick}, "
                f"phase {_phase_name(phase)}: the clock is at tick {self._now}, "
                f"phase {_phase_name(self._phase_done)}")
        event = _Event(tick, int(phase), int(subkey), next(self._seq), callback, args)
        heapq.heappush(self._queue, event)
        if len(self._queue) > self.max_queue_size:
            self.max_queue_size = len(self._queue)
        return event

    def schedule_after(self, delay: int, phase: Phase, callback: Callable[..., Any], *args: Any,
                       subkey: int = 0) -> _Event:
        return self.schedule(self._now + int(delay), phase, callback, *args, subkey=subkey)

    def cancel(self, event: _Event | None) -> None:
        """Cancel an event; cancelling twice, or cancelling ``None``, is harmless."""
        if event is not None and not event.cancelled:
            event.cancelled = True
            self.events_cancelled += 1

    def run(self) -> None:
        """Run events until the queue is empty or the next one is after ``end_tick``; once."""
        if self._state != "created":
            raise SimulationError(f"run() on a simulator that is {self._state}: a simulator runs once")
        self._state = "running"
        start = _wallclock.perf_counter()
        queue = self._queue
        trace = self.trace
        try:
            while queue and queue[0].tick <= self.end_tick:
                event = heapq.heappop(queue)
                if event.cancelled:
                    continue
                if event.tick != self._now:
                    self._now = event.tick
                    self._same_tick = 0
                self._phase_done = event.phase
                self._same_tick += 1
                if self._same_tick > self.max_events_per_tick:
                    raise SimulationError(f"zero-time loop at tick {self._now}")
                name = getattr(event.callback, "__qualname__", "?")
                if trace is not None:
                    trace.append((event.tick, event.phase, event.subkey, event.seq, name))
                event.callback(*event.args)
                self.events_executed += 1
                self.events_by_callback[name] += 1
        except BaseException:
            self._state = "failed"
            raise
        else:
            self._state = "completed"
        finally:
            self.wallclock_s += _wallclock.perf_counter() - start

    @property
    def pending(self) -> int:
        return sum(not e.cancelled for e in self._queue)

    def statistics(self) -> dict[str, Any]:
        """What the run did: state, ticks, events executed, cancelled and pending, largest queue."""
        return {"state": self._state, "end_tick": self.end_tick, "final_tick": self._now,
                "events_executed": self.events_executed, "events_cancelled": self.events_cancelled,
                "events_pending_at_end": self.pending, "max_queue_size": self.max_queue_size,
                "wallclock_s": round(self.wallclock_s, 6),
                "events_by_callback": dict(self.events_by_callback)}
