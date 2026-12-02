"""Mobility traces: vehicles that enter, move and leave as recorded in a file.

Two formats are read:

* ``sumo_fcd``: the floating car data of SUMO (``sumo --fcd-output trace.xml``),
  an XML file with one ``<timestep time="...">`` per step and in it one
  ``<vehicle id="..." x="..." y="..."/>`` per vehicle present. Positions are the
  network coordinates of SUMO, in metres (not ``--fcd-output.geo``); persons and
  containers are ignored. A file ending in ``.gz`` is decompressed.
* ``table``: one row per vehicle and step, with the columns time (s), vehicle
  id, x and y (m), and optionally a fifth one, the speed, which is not used;
  separated by spaces, tabs or commas, with comment lines starting with ``#`` or
  ``%``. It is the format of the traces of the MATLAB version
  (``loadTrafficTrace.m``).

Between two steps of the trace, a vehicle present at both moves along the
straight line between its two positions at constant velocity (linear
interpolation), so the position update of the simulation can be finer than the
step of the trace, by any factor. At the exact time of a step, the vehicles
present are those recorded at that step. A vehicle is present from its first
record to its last; one that misses a step leaves after the step before and
enters again at the step after, keeping its node id. Its velocity is its
displacement over the step (zero for a vehicle recorded at one step only); the
simulation uses it for the decorrelation of the shadowing.

The MATLAB version interpolates with a spline, only when the step of the trace
is a whole multiple of the position update, neglects a vehicle recorded at one
instant only, and gives a vehicle that comes back a new identity; these
differences are stated in the wiki page *Mobility traces*.

``area_m`` = (x min, y min, x max, y max) keeps only the records inside the
area, as ``XminTrace`` ... ``YmaxTrace`` of the MATLAB version: a vehicle that
leaves the area leaves the run. The run starts at the trace time ``start_s``
(by default the first step of the file); after the last step no vehicle is
present.
"""

from __future__ import annotations

from dataclasses import dataclass
import functools
import gzip
import hashlib
import io
from pathlib import Path
import xml.etree.ElementTree as ET

import numpy as np

from .mobility import MobilityProvider

FORMATS = ("auto", "sumo_fcd", "table")


class TraceError(ValueError):
    """A trace file that cannot be read."""


def _frozen(a, dtype) -> np.ndarray:
    a = np.array(a, dtype=dtype)
    a.setflags(write=False)
    return a


@dataclass(frozen=True)
class Trace:
    """The records of a trace, grouped by step. Arrays are read-only."""

    path: str
    sha256: str                      # of the file as stored (compressed if it is)
    format: str                      # "sumo_fcd" or "table"
    names: tuple[str, ...]           # vehicle name of each source id, in order of first appearance
    times_ns: np.ndarray             # (T,) time of each step, increasing
    ids: tuple[np.ndarray, ...]      # per step: source ids of the vehicles present, increasing
    xy: tuple[np.ndarray, ...]       # per step: (n, 2) their positions, m

    @property
    def n_vehicles(self) -> int:
        return len(self.names)

    def max_present(self, from_ns: int, to_ns: int) -> int:
        """Largest number of vehicles recorded at one step within [from_ns, to_ns] of trace time."""
        lo = int(np.searchsorted(self.times_ns, from_ns, side="left"))
        hi = int(np.searchsorted(self.times_ns, to_ns, side="right"))
        return max((len(self.ids[k]) for k in range(lo, hi)), default=0)


def load_trace(path: str | Path, fmt: str = "auto",
               area_m: tuple[float, float, float, float] | None = None) -> Trace:
    """Read a trace; ``FileNotFoundError`` if it does not exist, :class:`TraceError` if it cannot be read.

    The result is cached for the same file (path, size and modification time), format and area, so
    the checks before a run and the run read the file once.
    """
    if fmt not in FORMATS:
        raise ValueError(f"unknown trace format {fmt!r}; one of {FORMATS}")
    p = Path(path).resolve()
    st = p.stat()
    return _load(str(p), st.st_size, st.st_mtime_ns, fmt, None if area_m is None else tuple(area_m))


@functools.lru_cache(maxsize=4)
def _load(path: str, size: int, mtime_ns: int, fmt: str, area) -> Trace:
    raw = Path(path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    if fmt == "auto":
        fmt = "sumo_fcd" if data.lstrip()[:1] == b"<" else "table"
    try:
        steps, t, names_idx, x, y, names = (_read_fcd if fmt == "sumo_fcd" else _read_table)(data)
    except TraceError:
        raise
    except (ET.ParseError, ValueError, TypeError, UnicodeDecodeError) as exc:
        raise TraceError(f"{path}: not a {fmt} trace ({exc})") from None
    if not len(steps):
        raise TraceError(f"{path}: no step found")
    if area is not None:
        x0, y0, x1, y1 = area
        inside = (x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)
        t, names_idx, x, y = t[inside], names_idx[inside], x[inside], y[inside]
    order = np.lexsort((names_idx, t))
    t, sid, xy = t[order], names_idx[order], np.column_stack([x, y])[order]
    twice = (np.diff(t) == 0) & (np.diff(sid) == 0)
    if twice.any():
        k = int(np.flatnonzero(twice)[0])
        raise TraceError(f"{path}: vehicle {names[sid[k]]} is recorded twice at {t[k] / 1e9:g} s")
    bounds = np.searchsorted(t, steps, side="left").tolist() + [len(t)]
    ids = tuple(_frozen(sid[bounds[k]:bounds[k + 1]], np.int64) for k in range(len(steps)))
    pos = tuple(_frozen(xy[bounds[k]:bounds[k + 1]], float) for k in range(len(steps)))
    return Trace(path=path, sha256=sha, format=fmt, names=tuple(names), times_ns=_frozen(steps, np.int64),
                 ids=ids, xy=pos)


def _ns(seconds) -> np.ndarray:
    return np.rint(np.asarray(seconds, dtype=float) * 1e9).astype(np.int64)


def _read_fcd(data: bytes):
    """Steps, and one row per record: time, source id, x, y; and the names of the source ids."""
    names: dict[str, int] = {}
    steps, t, sid, x, y = [], [], [], [], []
    for _, el in ET.iterparse(io.BytesIO(data), events=("end",)):
        if el.tag != "timestep":
            continue
        time = float(el.get("time"))
        steps.append(time)
        for v in el.iter("vehicle"):
            t.append(time)
            sid.append(names.setdefault(v.get("id"), len(names)))
            x.append(float(v.get("x")))
            y.append(float(v.get("y")))
        el.clear()
    steps = _ns(steps)
    if np.any(np.diff(steps) <= 0):
        raise TraceError("the steps are not in increasing time order")
    return steps, _ns(t), np.array(sid, dtype=np.int64), np.array(x, float), np.array(y, float), list(names)


def _read_table(data: bytes):
    text = data.decode("utf-8").replace(",", " ")
    rows = np.loadtxt(io.StringIO(text), comments=("#", "%"), ndmin=2)
    if rows.size == 0:
        raise TraceError("no record found")
    if rows.shape[1] not in (4, 5):
        raise TraceError(f"{rows.shape[1]} columns; expected time, id, x, y and optionally speed")
    labels, sid = np.unique(rows[:, 1], return_inverse=True)
    first = np.full(len(labels), len(rows))
    np.minimum.at(first, sid, np.arange(len(rows)))
    rank = np.empty(len(labels), dtype=np.int64)
    rank[np.argsort(first, kind="stable")] = np.arange(len(labels))   # source ids by first appearance
    by_rank = labels[np.argsort(rank)]
    names = [str(int(v)) if float(v).is_integer() else repr(float(v)) for v in by_rank]
    t = _ns(rows[:, 0])
    return np.unique(t), t, rank[sid], rows[:, 2].copy(), rows[:, 3].copy(), names


class TraceMobility(MobilityProvider):
    """Replays a :class:`Trace`; the identities of the snapshots are its source ids."""

    def __init__(self, trace: Trace, *, start_s: float | None = None):
        self.trace = trace
        self.start_ns = int(trace.times_ns[0]) if start_s is None else int(round(start_s * 1e9))
        self._set(0)

    @property
    def end_ns(self) -> int:
        """Time of the run of the last step of the trace."""
        return int(self.trace.times_ns[-1]) - self.start_ns

    def _move_to(self, time_ns: int) -> np.ndarray:
        self._set(time_ns)
        return np.array([], dtype=np.int64)

    def _set(self, time_ns: int) -> None:
        tr = self.trace
        times = tr.times_ns
        tau = self.start_ns + int(time_ns)
        j = int(np.searchsorted(times, tau, side="right")) - 1
        if j < 0 or (j == len(times) - 1 and tau > times[j]):
            self.ids = np.array([], dtype=np.int64)
            self.positions = np.zeros((0, 2))
            self.velocities = np.zeros((0, 2))
        elif tau == times[j]:
            self.ids, self.positions = tr.ids[j], np.array(tr.xy[j])
            self.velocities = self._step_velocities(j)
        else:
            both, a, b = np.intersect1d(tr.ids[j], tr.ids[j + 1], assume_unique=True, return_indices=True)
            p0, p1 = tr.xy[j][a], tr.xy[j + 1][b]
            w = (tau - times[j]) / (times[j + 1] - times[j])
            self.ids = both
            self.positions = p0 + w * (p1 - p0)
            self.velocities = (p1 - p0) / ((times[j + 1] - times[j]) / 1e9)

    def _step_velocities(self, j: int) -> np.ndarray:
        """Velocities at step ``j``: over the step after, or else the step before, or zero."""
        tr = self.trace
        v = np.zeros((len(tr.ids[j]), 2))
        done = np.zeros(len(tr.ids[j]), dtype=bool)
        for k in (j + 1, j - 1):
            if 0 <= k < len(tr.times_ns):
                _, a, b = np.intersect1d(tr.ids[j], tr.ids[k], assume_unique=True, return_indices=True)
                a, b = a[~done[a]], b[~done[a]]
                dt = (int(tr.times_ns[max(j, k)]) - int(tr.times_ns[min(j, k)])) / 1e9
                sign = 1.0 if k > j else -1.0
                v[a] = sign * (tr.xy[k][b] - tr.xy[j][a]) / dt
                done[a] = True
        return v
