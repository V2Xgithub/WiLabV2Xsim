"""NR sidelink Mode 2: sensing-based resource selection (TS 38.214 Sec. 8.1.4).

:func:`select_resources` implements the selection for both schemes, as in
``Mode2ResourceAllocation`` of the MATLAB version. It is :func:`candidate_set`
(steps 1-7 of the specification: the set S_A) followed by :func:`choose` (the
random choice of the MAC), so that re-evaluation can run the first without the
second.

* **SB-SPS** (semi-persistent): the selected resource is reserved every RRI
  for a random number of transmissions (reselection counter); the SCI
  announces the reservation, so other nodes exclude it.
* **SB-DS** (dynamic): RRI = 0; a new selection for every packet; the SCI
  announces nothing beyond the current packet (and its blind
  retransmissions, if any), so other nodes can exclude nothing periodic.

The procedure, with the step numbers of TS 38.214 Sec. 8.1.4:

1. candidate resources: every slot of the selection window
   [n + T1, n + T2] (:func:`selection_window`) times every position of L
   adjacent subchannels; their number is M_total;
2-4. the sensing window (``sensing_slots``), the RSRP threshold
   (``sl_thres_rsrp_dbm``) and S_A, all the candidates to begin with;
5. half-duplex exclusion: slots of the sensing window the node could not
   monitor because it was transmitting, projected forward by every period of
   the fixed list 50, 100, 200, ..., 1000 ms (``hd_rri_slots``, set by
   ``simulation.py``); with SB-SPS also the candidates whose future periodic
   occurrences would hit such a slot (the occurrences of condition 6 c that
   step 5 refers to);
5a. if fewer than X% (20% by default) of the M_total candidates are left,
   step 5 is undone;
6. SCI exclusion: resources reserved by SCIs decoded in the sensing window
   with RSRP above the threshold (``sensed``: for each decoded SCI, its
   content, a :class:`Sci`, and the RSRP the node measured on it).
   Departure: condition 6 c also checks the candidate's own later
   occurrences, j >= 1, one period apart; they are not checked here;
7. if fewer than X% of the M_total candidates survive, raise the threshold
   by 3 dB and repeat step 6. The specification goes back to step 4; steps 5
   and 5a do not depend on the threshold, so their result is kept.

Then the MAC (TS 38.321 Sec. 5.22.1.1) picks one surviving resource
uniformly at random; each blind retransmission is picked the same way among
the surviving resources of the other slots within 31 slots of those already
selected, on any subchannels.

Steps 6-7 are computed at once when the sensed resources are many (SB-SPS):
the largest RSRP among the resources that overlap a candidate decides at which
thresholds it survives, so the survivors of every threshold are counted
without repeating the exclusion. With few resources the loop of step 7 costs
less and is kept. Both give the same set, bit for bit.

Re-evaluation (TS 38.214 Sec. 8.1.4, TS 38.321 Sec. 5.22.1.2a) runs
:func:`candidate_set` again at slot m - T3 and checks whether the selected
resources are still in S_A (:meth:`CandidateSet.contains`);
``nr/sidelink.py`` replaces them with :func:`choose`. Pre-emption is not
implemented yet.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math

import numpy as np

RRI_LIST_MS = (20, 50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000)
"""Reservation periods that the MATLAB version accepts for the RRI besides 0, all allowed by TS 38.331
(sl-ResourceReservePeriodList). The selection does not use this list: the half-duplex projection
uses ``Mode2Params.hd_rri_slots``, which ``simulation.py`` sets to 50, 100, 200, ..., 1000 ms (no
20 ms, as ``resourceExclusion.m`` of the MATLAB version)."""


@dataclass(frozen=True)
class Mode2Params:
    """Parameters of the selection procedure: times in slots, powers in dBm, X in percent."""

    t1_slots: int = 1                  # T1, from the slot of generation n (at least 1: slot n has begun)
    t2_slots: int = 200                # T2, from n: the last slot of the window is n + T2
    sensing_slots: int = 2200          # T0: sensing window (1100 ms at 30 kHz)
    sl_thres_rsrp_dbm: float = -94.0   # initial SL-RSRP threshold per RE (SL-Thres-RSRP index 18, EN 303 798 row 43)
    threshold_step_db: float = 3.0
    sl_tx_percentage: float = 20.0     # X of TS 38.214 Sec. 8.1.4 in percent (TS 38.331 sl-TxPercentage: 20, 35, 50)
    half_duplex_exclusion: bool = True
    hd_rri_slots: tuple[int, ...] = ()  # RRIs used to project half-duplex slots (in slots)
    retx_max_gap_slots: int = 31        # blind retransmissions within 32 slots
    t3_slots: int = 5                   # T3 = T_proc,1 of TS 38.214 Table 8.1.4-2: 3, 5, 9 slots at 15, 30, 60 kHz


@dataclass(frozen=True, slots=True)
class Sci:
    """What an SCI format 1-A tells sensing: the resources it indicates and its period.

    The content is the same for every node that decodes the SCI, so one object is made per
    transmission and shared; what differs from node to node is the RSRP each one measured, and
    a node remembers the pair (``Sci``, RSRP in dBm per resource element). In step 6 of TS 38.214
    Sec. 8.1.4 the content is what conditions (a) and (c) use, the RSRP what condition (b) uses.

    The resources follow TS 38.214 Sec. 8.1.5. The first one is where the SCI is sent: its slot,
    and the subchannels from the one of the PSCCH. The others, ``reserved``, are those of
    'Time resource assignment' and 'Frequency resource assignment' (TS 38.212 Sec. 8.3.1.1):
    each in its own slot, 1 to 31 slots later, and from its own first subchannel. All are
    ``length`` subchannels wide: the fields signal one width per SCI. The simulator announces
    one further resource at most, the next transmission of the packet (sl-MaxNumPerReserve = 2).

    With a period, sensing takes the SCI as received again one period later, with every resource
    it indicates (step 6 c) of TS 38.214 Sec. 8.1.4; :func:`candidate_set`).
    """

    slot: int              # slot in which it is sent: its first resource
    start: int             # first subchannel of that resource
    length: int            # L_subCH, the same for every resource it indicates
    rri_slots: int         # 'Resource reservation period' in slots, 0 if none
    reserved: tuple[tuple[int, int], ...] = ()   # (slot, first subchannel) of the further resources
    last: int = field(init=False)                # last slot in which it reserves anything

    def __post_init__(self):
        object.__setattr__(self, "last", max([self.slot] + [s for s, _ in self.reserved]) + self.rri_slots)


@dataclass
class CandidateSet:
    """Steps 1-7 of TS 38.214 Sec. 8.1.4: the set S_A of a window, before the random choice."""

    lo: int                  # first slot of the window
    length: int              # L_subCH, adjacent subchannels per candidate
    survivors: np.ndarray    # (slots of the window, first subchannels) -> in S_A
    threshold_dbm: float     # final SL-RSRP threshold, after the increases of step 7
    candidates: int          # after half-duplex/persistent exclusion
    undone: bool             # step 5a: the half-duplex exclusion left too few candidates

    def contains(self, slot: int, start: int) -> bool:
        """Whether the single-slot resource (``slot``, subchannels from ``start``) is in S_A."""
        row = slot - self.lo
        return (0 <= row < self.survivors.shape[0] and 0 <= start < self.survivors.shape[1]
                and bool(self.survivors[row, start]))


@dataclass
class Selection:
    """Result of a selection: the resources of the transmissions of a packet, in order of time."""

    slots: list[int]       # slot of each transmission (absolute)
    starts: list[int]      # first subchannel of each transmission
    length: int            # L_subCH, the same for all
    threshold_dbm: float
    candidates: int        # after half-duplex/persistent exclusion
    survivors: int         # after SCI exclusion
    half_duplex_undone: bool = False   # step 5a: the half-duplex exclusion left too few candidates


def _half_duplex_slots(own_tx_slots, now_slot: int, t2_slots: int, params: Mode2Params) -> set[int]:
    """Future slots that a hypothetical SCI in a non-monitored slot could reserve.

    For every slot h of the sensing window [n - T0, n] (n = ``now_slot`` - 1) in which
    the node transmitted, and every allowed period P, the slots h + q P (q = 1, or up
    to ceil(T2/P) when P < T2 and h is at most one period before n: n - h <= P, the
    recency of condition 6 c), as in WiLab ``resourceExclusion``.
    A transmission older than the sensing window excludes nothing: step 5 of
    TS 38.214 Sec. 8.1.4 is about the slots not monitored "in Step 2", the
    sensing window, and WiLab reads them from its sensing matrix, which is that
    long. It matters with a window shorter than the longest period (1000 ms).
    """
    blocked = set()
    horizon = now_slot - 1 - params.sensing_slots     # n - T0, the first slot of the sensing window
    for h in own_tx_slots:
        if h < horizon:
            continue
        for p in params.hd_rri_slots:
            q_max = math.ceil(t2_slots / p) if (0 < p < t2_slots and now_slot - 1 - h <= p) else 1
            for q in range(1, q_max + 1):
                if h + q * p >= now_slot:   # the window can start at now_slot
                    blocked.add(h + q * p)
    return blocked


def selection_window(generated_ns: int, deadline_ns: int, *, slot_ns: int, t1_slots: int,
                     t2_ns: int) -> tuple[int, int]:
    """First and last slot of the selection window [n + T1, n + T2] of a packet (TS 38.214 Sec. 8.1.4).

    n = ``generated_ns // slot_ns`` is the slot in which the packet is generated, the slot n
    in which the higher layer triggers the selection. Slot n has begun, so the window starts
    at least one slot later; the MAC decides at the end of slot n. T2 bounds the slot in which
    a transmission *starts*: the last slot is the last one that starts by the generation
    instant plus T2, i.e. n + T2 when T2 is a whole number of slots. The delay budget bounds
    the *reception* (TS 23.287 Sec. 5.4.3.4: the delay "between sending UE and receiving
    UE(s)"), so the last slot also ends by the deadline; TS 38.214 requires T2 <= remaining
    budget. If min(T2, budget) does not exceed the generation interval, every transmission of
    a packet ends before the MAC sees the next packet of the same node.
    """
    n = generated_ns // slot_ns
    first = n + max(1, t1_slots)
    last = min((generated_ns + t2_ns) // slot_ns, deadline_ns // slot_ns - 1)
    return first, last


def select_resources(*, rng: np.random.Generator, now_slot: int, first_slot: int, last_slot: int,
                     n_subchannels: int, length: int, n_tx: int, params: Mode2Params,
                     own_tx_slots=(), sensed: list[tuple[Sci, float]] = (),
                     rri_slots: int = 0, reselection_counter: int = 0) -> Selection | None:
    """Select resources for one packet in [first_slot, last_slot]; return ``None`` if no resource is left.

    ``now_slot`` is the slot at whose start the decision is taken (``first_slot`` is not
    earlier), n + 1 with n the slot of the request: the half-duplex projection starts from it.
    The recency of the sensed reservations and of the slots not monitored is counted from n, as
    in TS 38.214 Sec. 8.1.4 (n' - m <= P'), and so is the number of their future periods, over
    the window from n = first_slot - T1 (T_scal = T2); until 4 December 2026 the recency was
    counted from now_slot, as in WiLab. The MAC passes the window of :func:`selection_window`.
    """
    cs = candidate_set(now_slot=now_slot, first_slot=first_slot, last_slot=last_slot,
                       n_subchannels=n_subchannels, length=length, params=params, own_tx_slots=own_tx_slots,
                       sensed=sensed, rri_slots=rri_slots, reselection_counter=reselection_counter)
    if cs is None or not cs.survivors.any():
        return None
    return choose(cs, rng=rng, n_tx=n_tx, params=params)


def candidate_set(*, now_slot: int, first_slot: int, last_slot: int, n_subchannels: int, length: int,
                  params: Mode2Params, own_tx_slots=(), sensed: list[tuple[Sci, float]] = (),
                  rri_slots: int = 0, reselection_counter: int = 0) -> CandidateSet | None:
    """Steps 1-7 of TS 38.214 Sec. 8.1.4: the set S_A of the window [first_slot, last_slot].

    ``None`` if the window is empty or narrower than ``length`` subchannels. The selection
    (:func:`select_resources`) chooses in it; re-evaluation checks whether resources already
    selected are still in it (:meth:`CandidateSet.contains`) and chooses replacements in it.

    The threshold may be infinite, as the first and the last value of SL-Thres-RSRP are (TS 38.331).
    At plus infinity no announced resource is excluded. At minus infinity every one is, whatever
    its RSRP, and a candidate that none overlaps is kept. Minus infinity cannot rise by 3 dB, and
    step 7 of TS 38.214 Sec. 8.1.4 has no other way out: here the set is then returned as the first
    pass leaves it, with fewer than X% of the candidates too, and empty if every one is announced.

    Departure: step 6 c of TS 38.214 Sec. 8.1.4 checks the candidate R_x,y and its later
    occurrences R_x,y+j P'_rsvp_TX, j = 1, ..., C_resel - 1, against the sensed reservations; only
    the candidate (j = 0) is checked here. With one period for every node, as in the simulator, the
    later occurrences would exclude nothing more, except with blind retransmissions and a period of
    30 slots or less (the wiki page NR-Mode-2-Sensing-and-selection says the same). Step 5 does
    check them against the slots not monitored.

    Departure: TS 38.214 Sec. 8.1.4 senses over [n - T0, n - T_proc,0), with n the slot of the
    request and T_proc,0 of 1, 1 and 2 slots at 15, 30 and 60 kHz (Table 8.1.4-1). The MAC
    decides at the end of slot n (``now_slot`` = n + 1) and passes every SCI decoded up to slot n
    included, T_proc,0 + 1 slots more: the time to process the sensing results is not modelled.
    The same holds for a re-evaluation, whose n is the slot that has just ended.

    An SCI with a period is taken as received again q periods later, q = 1, ..., Q, each time with
    every resource it indicates (step 6 c) of TS 38.214 Sec. 8.1.4, whose set of resources is that
    of Sec. 8.1.5): the one it was sent on and the further ones (``Sci.reserved``), which so repeat
    with the period too. Q is 1, or ceil(T2 / period) if the period is shorter than T2 and the SCI
    at most one period older than n (n - m <= P). The copies are not taken as received again in
    their turn. Each resource excludes with the RSRP of the SCI that indicates it, on its own: a
    candidate goes if one of the resources that overlap it is above the threshold.
    """
    if first_slot < now_slot:
        raise ValueError(f"the window starts at slot {first_slot}, before the decision at slot {now_slot}")
    lo = first_slot
    hi = last_slot
    if hi < lo:
        return None
    n_slots = hi - lo + 1
    n_starts = n_subchannels - length + 1
    if n_starts <= 0:
        return None
    available = np.ones((n_slots, n_starts), dtype=bool)
    # T2 of step 1, counted from the slot of the request n: T_scal of condition 6 c, which step 5
    # uses too (in a re-evaluation, what is left of the window from the slot that has just ended)
    t2 = hi - (first_slot - max(1, params.t1_slots))

    # Step 5: half-duplex and persistent exclusion. A half-duplex slot excludes its whole row.
    if params.half_duplex_exclusion and len(own_tx_slots):
        blind = _half_duplex_slots(own_tx_slots, now_slot, t2, params)
        for s in blind:
            if lo <= s <= hi:
                available[s - lo, :] = False
        if rri_slots > 0 and blind and reselection_counter > 0:
            # condition 6 c for the candidate itself: one whose future occurrences y + i RRI,
            # i = 1 .. 10 C - 1, hit a half-duplex slot is excluded, however far ahead (WiLab's
            # resourceExclusionPersistent looked no further than now_slot + T0)
            b = np.fromiter(blind, dtype=np.int64)
            rows = np.flatnonzero(available[:, 0])
            if b.size and rows.size:
                d = b[None, :] - (lo + rows)[:, None]
                hit = (d > 0) & (d % rri_slots == 0) & (d // rri_slots <= 10 * reselection_counter - 1)
                available[rows[hit.any(axis=1)], :] = False
    # Step 5a: if fewer than X% of the M_total candidates of the
    # window are left, the half-duplex exclusion is undone. Without it a short window (T2 <= 5 ms
    # with 100 ms traffic) could be excluded whole and the packet was abandoned.
    m_total = n_slots * n_starts
    candidates = int(available.sum())
    undone = candidates < params.sl_tx_percentage / 100 * m_total
    if undone:
        available[:] = True
        candidates = m_total

    # Step 6: the resources announced by the sensed SCIs that fall in the window. The further resources
    # an SCI indicates, each on its own subchannels; and with a period, the one it was sent on and those
    # further ones again, q periods later
    rsrp_l, slot_l, start_l, len_l = [], [], [], []
    for r, rsrp_dbm in sensed:
        if r.rri_slots > 0:
            recent = now_slot - 1 - r.slot <= r.rri_slots     # n' - m <= P', n = now_slot - 1
            q_max = math.ceil(t2 / r.rri_slots) if (r.rri_slots < t2 and recent) else 1
            for q in range(1, q_max + 1):
                shift = q * r.rri_slots
                s = r.slot + shift
                if lo <= s <= hi:
                    rsrp_l.append(rsrp_dbm); slot_l.append(s); start_l.append(r.start); len_l.append(r.length)
                for s, a in r.reserved:
                    if lo <= s + shift <= hi:
                        rsrp_l.append(rsrp_dbm); slot_l.append(s + shift); start_l.append(a); len_l.append(r.length)
        for s, a in r.reserved:
            if lo <= s <= hi:
                rsrp_l.append(rsrp_dbm); slot_l.append(s); start_l.append(a); len_l.append(r.length)
    # Step 7: the threshold rises by 3 dB while fewer than X% of M_total, all the candidates of
    # the window, survive. Step 5a guarantees that ``available`` holds at least that many, so a high
    # enough threshold ends the search (the MATLAB code before 7.0 compared with the candidates left
    # after half duplex). There is no limit on the passes: as many as it takes for the last
    # threshold to reach the strongest RSRP, where step 6 excludes nothing (before 4 December 2026,
    # 40 at most, as in WiLab). A threshold of plus or minus infinity cannot rise: one pass, whatever
    # it leaves.
    need = params.sl_tx_percentage / 100 * m_total
    steps = 1
    if math.isfinite(params.sl_thres_rsrp_dbm) and rsrp_l:
        steps = max(1, math.ceil((max(rsrp_l) - params.sl_thres_rsrp_dbm) / params.threshold_step_db) + 2)
    if len(rsrp_l) <= 32:
        # few resources (SB-DS above all): threshold by threshold, a loop costs less than numpy
        for step in range(steps):
            threshold = params.sl_thres_rsrp_dbm + step * params.threshold_step_db
            survivors = available.copy()
            for r, s, a, ln in zip(rsrp_l, slot_l, start_l, len_l):
                if r > threshold:   # step 6 b: "higher than" the threshold
                    survivors[s - lo, max(0, a - length + 1):min(n_starts - 1, a + ln - 1) + 1] = False
            if survivors.sum() >= need:
                break
    else:
        # many resources: a candidate is excluded at threshold th if a resource overlapping it has
        # RSRP > th, that is if the largest RSRP among them (its "blocking" RSRP) is > th, so the
        # survivors of every threshold are counted at once. A candidate that no resource overlaps
        # ("clear") survives every threshold, minus infinity included
        a = np.asarray(start_l)
        first = np.maximum(0, a - length + 1)
        count = np.maximum(0, np.minimum(n_starts - 1, a + np.asarray(len_l) - 1) - first + 1)
        rows = np.repeat(np.asarray(slot_l) - lo, count)
        cols = np.repeat(first, count) + np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
        blocking = np.full((n_slots, n_starts), -np.inf)
        np.fmax.at(blocking, (rows, cols), np.repeat(np.asarray(rsrp_l, dtype=float), count))
        clear = np.ones((n_slots, n_starts), dtype=bool)
        clear[rows, cols] = False
        overlapped = available & ~clear
        thresholds = params.sl_thres_rsrp_dbm + np.arange(steps) * params.threshold_step_db
        counts = (candidates - int(overlapped.sum())
                  + np.searchsorted(np.sort(blocking[overlapped]), thresholds, side="right"))
        enough = np.flatnonzero(counts >= need)
        threshold = float(thresholds[enough[0] if enough.size else steps - 1])
        survivors = available & (clear | (blocking <= threshold))
    return CandidateSet(lo=lo, length=length, survivors=survivors, threshold_dbm=threshold,
                        candidates=candidates, undone=undone)


def choose(cs: CandidateSet, *, rng: np.random.Generator, n_tx: int, params: Mode2Params) -> Selection | None:
    """The random choice of the MAC (TS 38.321 Sec. 5.22.1.1): the resources of a packet, in S_A.

    The first one uniformly among the resources of S_A. Then each blind retransmission, uniformly
    among the resources of S_A in the slots not yet taken and within ``retx_max_gap_slots`` of a
    slot already chosen: any of them, on whatever subchannels. That gap is what lets the SCI of
    each transmission indicate the next one ('Time resource assignment', up to 31 slots), and the
    SCI indicates its first subchannel too ('Frequency resource assignment'; :class:`Sci`), so a
    retransmission need not be on the subchannels of the first transmission. All have the same
    width. ``None`` if S_A is empty; fewer transmissions than ``n_tx`` if no resource is left for
    one.
    """
    survivors = cs.survivors
    n_slots, n_starts = survivors.shape
    flat = np.flatnonzero(survivors)
    if flat.size == 0:
        return None
    row, start = divmod(int(flat[rng.integers(len(flat))]), n_starts)
    lo = cs.lo
    picked = [(lo + row, start)]
    if n_tx > 1:
        left = survivors.copy()
        left[row, :] = False            # one transmission of the packet per slot
        idx = np.arange(n_slots)
        for _ in range(1, n_tx):
            near = np.zeros(n_slots, dtype=bool)
            for s, _a in picked:
                near |= np.abs(idx - (s - lo)) <= params.retx_max_gap_slots
            options = np.flatnonzero(left & near[:, None])
            if len(options) == 0:
                break
            row, start = divmod(int(options[rng.integers(len(options))]), n_starts)
            picked.append((lo + row, start))
            left[row, :] = False
        picked.sort()
    return Selection(slots=[s for s, _a in picked], starts=[a for _s, a in picked], length=cs.length,
                     threshold_dbm=cs.threshold_dbm, candidates=cs.candidates, survivors=int(flat.size),
                     half_duplex_undone=cs.undone)


def reselection_counter_range(rri_ms: float) -> tuple[int, int]:
    """Range of the reselection counter (TS 38.321 Sec. 5.22.1.1).

    [5, 15] for a period of 100 ms or more, otherwise [5 k, 15 k] with
    k = ceil(100 / max(20, P)): the brackets of the specification are ceilings.
    """
    if rri_ms >= 100:
        return 5, 15
    k = math.ceil(100 / max(20.0, rri_ms))
    return 5 * k, 15 * k
