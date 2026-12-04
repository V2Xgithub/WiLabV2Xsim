"""NR sidelink Mode 2 technology: MAC state per node, slot processing, reception.

How a packet flows through this module:

1. ``on_packet`` (phase PACKET_GEN, at the generation instant g, in slot
   n = g // Ts): the packet waits in ``incoming``, and a scheduling decision
   is booked at the end of slot n, also when g is exactly a slot start. The
   packet on air is not touched: as in the MATLAB version, a packet generated
   during a slot reaches the MAC only when that slot ends.
2. ``_schedule`` (phase SCHEDULER, tick (n+1) Ts, after the SLOT_END of
   slot n): a previous packet still in the buffer is closed, and its missing
   retransmissions are dropped (WiLab ``bufferOverflowLTE``); the new packet
   takes its place. SB-DS selects new resources for every packet; SB-SPS
   reuses its reservation, at its first occasion in the window of the
   packet (occasions that went by with nothing to send are skipped), unless
   a reselection is triggered (TS 38.321 Sec. 5.22.1.2: no reservation, no
   transmission on it in the second before the packet, sl-ReselectAfter
   periods in a row with nothing sent, a booked transmission outside the
   window (the delay trigger, simplified), packet larger than the
   reservation (the size trigger, without segmentation), reselection counter
   at 0 and the resource not kept). The window is :func:`~wilabv2xsim.nr.mode2.selection_window`:
   [n+T1, n+T2] of TS 38.214 Sec. 8.1.4, counted from the slot of
   generation, where T2 bounds the slot in which a transmission starts, and
   the delay budget bounds its reception (TS 23.287 Sec. 5.4.3.4). So no
   packet is ever replaced while min(T2, budget) does not exceed the
   generation interval, without making T2 one slot shorter. The
   transmission slots of the packet are booked.
2a. ``_reevaluate`` (phase REEVALUATION of slot m - T3, unless
   ``sl_reevaluation_enable`` is "disabled"): the resources of a new
   selection, not yet announced by any SCI, are checked again against the
   current sensing (TS 38.321 Sec. 5.22.1.2a) and replaced by a random
   choice in S_A if one of them is no longer there; with "not_signalled",
   also the SB-SPS occasion used after skipped ones (NOTE 6).
3. ``_slot_start`` (phase SLOT_START of a booked slot): the transmissions of
   the slot are collected, with the id of the packet on air.
4. ``_slot_end`` (phase SLOT_END, one slot later): SINR of the data and of
   the SCI of every transmission at every node, half duplex, reception
   decision with combining of blind retransmissions, sensing (decoded SCIs
   that announce reservations), and, after the last transmission, the
   packet outcome to the metrics.

The SB-SPS reselection counter follows TS 38.321 Sec. 5.22.1: it is
decremented after the last transmission of each packet (5.22.1.3.1a; a
packet replaced after at least one transmission counts as sent, a choice
that NOTE 1 leaves to the UE).
The first packet that finds it at 1 draws the keep decision once and stores
it (5.22.1.2, "when SL_RESOURCE_RESELECTION_COUNTER was equal to 1"): every
transmission of that packet announces the period if the resource will be
kept, and RRI = 0 if not (5.22.1.1, per PSSCH duration). The next packet
finds the counter at 0: kept, the counter is drawn again and the
reservation reused; not kept, the node reselects. A draw of C thus gives C
occasions; the MATLAB code before 7.0 redrew at counter 1 and gave C - 1 per kept draw
(mean lifetime 46 occasions instead of 50 with p_keep = 0.8).

The SCI (first stage, on the PSCCH) is decided per transmission: its SINR is
the power density of the transmission on its first subchannel, where the
PSCCH lies (TS 38.213 Sec. 16.4), over the density of every other
transmission covering that subchannel (another PSCCH, or the PSSCH of a
wider allocation) plus the noise. A node that transmits in the slot decodes
no SCI and no data of that slot. Data are combined over the transmissions
of a packet whose SCI the receiver decoded (``pssch_combining: own``, TS
38.214 Sec. 8.3: the PSSCH is decoded upon detection of its SCI), or also
over those announced by the decoded SCI of the previous transmission
(``located``).

Only slots with transmissions generate events, so idle slots cost nothing.

Nodes are named by node id; the gains of the channel are indexed by the active
state published with them (:meth:`NrSidelink.update_nodes`). The receivers of a
packet are those in range at its first transmission: one that leaves before a
later transmission keeps what it had decoded. A node that leaves loses the
packets in its MAC (no outcome: censored, as at the end of the run) and its
state, and a transmission it had on air is cut; a node that enters starts with
no reservation and nothing sensed.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

from ..channel import Channel, noise_dbm
from ..core.kernel import Phase, SimulationError, Simulator
from ..core.registry import ActiveState, fixed_population
from ..metrics import Metrics
from ..traffic import Packet
from .mode2 import (Mode2Params, Sci, candidate_set, choose, reselection_counter_range, select_resources,
                    selection_window)
from .phy import SidelinkPhy


@dataclass
class SidelinkConfig:
    scheduling: str = "sb_ds"          # "sb_ds" or "sb_sps"
    rri_ms: float = 100.0               # SPS reservation period (ignored by SB-DS)
    sl_prob_resource_keep: float = 0.8  # SPS keep probability (0, 0.2, ..., 0.8; 1 never reselects)
    reselection_counter: tuple[int, int] | None = None   # SPS counter range; None: TS 38.321, from the period
    sl_reselect_after: int | None = 3   # TS 38.331 sl-ReselectAfter, 1..9; None: absent (not configured)
    # re-evaluation (TS 38.321 Sec. 5.22.1.2a): "disabled", "new_selections" or "not_signalled" (new
    # selections and the SB-SPS occasion after skipped ones, NOTE 6)
    sl_reevaluation_enable: str = "disabled"
    n_transmissions: int = 1            # 1 + blind retransmissions
    tx_power_dbm: float = 23.0
    tx_gain_db: float = 3.0
    rx_gain_db: float = 3.0
    noise_figure_db: float = 9.0
    min_sci_sinr_db: float = 0.0
    pssch_combining: str = "own"        # "own" or "located"
    grow_policy: str = "reselect"       # packet larger than the reservation
    shrink_policy: str = "pad"          # packet smaller: "pad" (keep) or "reselect"
    max_range_m: float = 1000.0         # receivers counted in the outcome
    power_mode: str = "fixed_total"     # or "fixed_psd"


@dataclass
class _UeState:
    packet: Packet | None = None
    incoming: Packet | None = None          # generated, waiting for the end of its slot
    queued: Packet | None = None            # generated on the tick of the decision for ``incoming``
    received: np.ndarray | None = None      # per receiver: decoded the current packet
    cum_sinr: np.ndarray | None = None      # linear SINR summed over the combined attempts
    knows_next: np.ndarray | None = None    # per receiver: decoded the SCI announcing the next attempt
    announced_slot: int = -1                # slot of the next attempt, announced by the last SCI
    receivers: np.ndarray | None = None
    distances: np.ndarray | None = None
    rx_time: np.ndarray | None = None
    pending_slots: list[int] = field(default_factory=list)
    attempt: int = 0
    # SPS reservation
    res_starts: tuple[int, ...] = ()        # first subchannel of each transmission; empty: no reservation
    res_length: int = 0
    res_offsets: tuple[int, ...] = ()       # slots of the transmissions relative to the first
    next_occasion: int = -1                 # first slot of the next reserved occasion
    counter: int = 0
    keep: bool | None = None                # keep drawn at counter 1 (None: not drawn yet)
    unused_periods: int = 0                 # consecutive periods with no reserved resource used (sl-ReselectAfter)
    last_used_slot: int = -1                # last transmission on the reservation, or its selection
    reeval_token: int = 0                   # identifies the pending re-evaluation; a newer one cancels it
    # sensing: the SCIs this node decoded, each with the RSRP it measured (dBm per resource element)
    sensed: list[tuple[Sci, float]] = field(default_factory=list)
    sensed_limit: int = 64                  # length of ``sensed`` at which ``_receive`` prunes it
    own_tx: deque = field(default_factory=deque)
    scheduler_booked: bool = False
    scheduler_event: object = None          # handle of the booked decision, cancelled if the node leaves


class NrSidelink:
    """NR sidelink Mode 2 (SB-SPS / SB-DS) for all nodes of a run."""

    name = "nr_sidelink"

    def __init__(self, sim: Simulator, rng: np.random.Generator, phy: SidelinkPhy,
                 mode2: Mode2Params, cfg: SidelinkConfig, channel: Channel, metrics: Metrics,
                 nodes: ActiveState | int):
        if cfg.scheduling not in ("sb_ds", "sb_sps"):
            raise ValueError("scheduling must be 'sb_ds' or 'sb_sps'")
        if cfg.pssch_combining not in ("own", "located"):
            raise ValueError("pssch_combining must be 'own' or 'located'")
        self.sim, self.rng, self.phy, self.mode2, self.cfg = sim, rng, phy, mode2, cfg
        self.channel, self.metrics = channel, metrics
        self.active = nodes if isinstance(nodes, ActiveState) else fixed_population(nodes)
        self.n = len(self.active.index_by_node_id)    # node ids known so far
        self._left: dict[int, int] = {}                 # node id -> time it last left
        self.slot_ns = phy.slot_duration_ns
        self.t2_ns = mode2.t2_slots * self.slot_ns
        self.n_sub = phy.n_subchannels
        self.dynamic = cfg.scheduling == "sb_ds"
        self.rri_slots = 0 if self.dynamic else int(round(cfg.rri_ms * 2**phy.numerology))
        self.second_slots = 1000 * 2**phy.numerology
        self.ue = [_UeState() for _ in range(self.n)]
        self.booked: dict[int, dict[int, tuple[int, int, int]]] = {}  # slot -> {node: (pid, start, length)}
        self.noise_sub_mw = 10 ** (noise_dbm(phy.sl_subchannel_size * phy.prb_bandwidth_hz,
                                             cfg.noise_figure_db) / 10)
        self.res_per_subchannel_db = 10 * np.log10(phy.sl_subchannel_size * 12)
        self.min_sci = 10 ** (cfg.min_sci_sinr_db / 10)
        self.counter_range = cfg.reselection_counter or reselection_counter_range(cfg.rri_ms)

    def pending(self) -> int:
        """Packets still in the MAC (waiting or on air), which have no outcome yet."""
        return sum((ue.packet is not None) + (ue.incoming is not None) + (ue.queued is not None) for ue in self.ue)

    def finish(self) -> None:
        """End of the run. Packets still in the MAC could still be delivered within their budget:
        they get no outcome and stay out of PRR, delay and PAoI (censored, as in WiLab). Their
        number is recorded as ``in_mac_at_end``."""
        self.metrics.count("in_mac_at_end", self.pending())

    def update_nodes(self, active: ActiveState) -> None:
        """The nodes present after a mobility update, published with the gains of the channel.

        A node that left loses the packets in its MAC (no outcome; counted as ``in_mac_at_exit``)
        and its state; a node that enters starts with a fresh state.
        """
        for k in active.exited.tolist():
            ue = self.ue[k]
            lost = (ue.packet is not None) + (ue.incoming is not None) + (ue.queued is not None)
            if lost:
                self.metrics.count("in_mac_at_exit", lost)
            if ue.scheduler_booked:
                self.sim.cancel(ue.scheduler_event)
            # a fresh state: its bookings are skipped at the slot start (no packet), and a re-evaluation
            # still queued never matches the token of a node that comes back
            self.ue[k] = _UeState(reeval_token=ue.reeval_token + 1)
            self._left[k] = self.sim.now
        self.active = active
        self.n = len(active.index_by_node_id)
        self.ue.extend(_UeState() for _ in range(self.n - len(self.ue)))

    def _in_range(self, node: int) -> tuple[np.ndarray, np.ndarray]:
        """Node ids and distances of the nodes within ``max_range_m`` of ``node``, which is present."""
        a = self.active
        me = a.index_by_node_id[node]
        d = self.channel.distance_m[me]
        sel = (d <= self.cfg.max_range_m) & (np.arange(a.n_nodes) != me)
        return a.node_ids[sel], d[sel]

    def window(self, pkt: Packet) -> tuple[int, int]:
        """First and last slot of the selection window of ``pkt``."""
        return selection_window(pkt.generated_ns, pkt.deadline_ns, slot_ns=self.slot_ns,
                                t1_slots=self.mode2.t1_slots, t2_ns=self.t2_ns)

    # ----------------------------------------------------------------- traffic

    def on_packet(self, packet: Packet) -> None:
        ue = self.ue[packet.source]
        if ue.incoming is not None and ue.incoming.generated_ns // self.slot_ns < self.sim.now // self.slot_ns:
            # generated at the start of a slot, on the tick at which the packet of the previous slot is
            # decided (an interval of one slot): it waits for the end of its own slot
            if ue.queued is not None:
                self._record_unsent(packet.source, ue.queued)
            ue.queued = packet
            return
        if ue.incoming is not None:
            # two packets within one slot: the older one never reaches the MAC
            self._record_unsent(packet.source, ue.incoming)
        ue.incoming = packet
        if not ue.scheduler_booked:
            # the end of the slot of generation, also when the packet is generated at its start
            boundary = (self.sim.now // self.slot_ns + 1) * self.slot_ns
            ue.scheduler_event = self.sim.schedule(boundary, Phase.SCHEDULER, self._schedule, packet.source,
                                                   subkey=packet.source)
            ue.scheduler_booked = True

    # --------------------------------------------------------------- scheduling

    def _schedule(self, node: int) -> None:
        ue = self.ue[node]
        ue.scheduler_booked = False
        pkt, ue.incoming = ue.incoming, None
        self._decide(node, ue, pkt)
        if ue.queued is not None:
            ue.incoming, ue.queued = ue.queued, None
            ue.scheduler_event = self.sim.schedule(self.sim.now + self.slot_ns, Phase.SCHEDULER, self._schedule,
                                                   node, subkey=node)
            ue.scheduler_booked = True

    def _decide(self, node: int, ue: _UeState, pkt: Packet) -> None:
        if ue.packet is not None:
            self._finalize(node, replaced=True)
        ue.packet, ue.attempt, ue.pending_slots = pkt, 0, []
        now_slot = self.sim.now // self.slot_ns
        need = self.phy.subchannels_for(8 * pkt.size_bytes)
        first_slot, last_slot = self.window(pkt)
        reselect = self.dynamic or not ue.res_starts
        skipped = 0
        if not reselect:
            if ue.next_occasion < first_slot and self.rri_slots > 0:
                # occasions that went by with no packet to send: the reservation goes on at its first
                # occasion this packet can use, and each period skipped is one unused transmission
                # opportunity of TS 38.321 Sec. 5.22.1.2 ("none of the resources of the selected sidelink
                # grant within a resource reservation interval is used")
                skipped = -(-(first_slot - ue.next_occasion) // self.rri_slots)
                ue.next_occasion += skipped * self.rri_slots
                ue.unused_periods += skipped
            # the triggers of TS 38.321 Sec. 5.22.1.2 that the model has, and the optional shrink
            # policy of the simulator
            if pkt.generated_ns // self.slot_ns - ue.last_used_slot >= self.second_slots:
                # neither transmission nor retransmission during the second before the data arrived
                reselect = True
            elif self.cfg.sl_reselect_after is not None and ue.unused_periods >= self.cfg.sl_reselect_after:
                reselect = True   # sl-ReselectAfter consecutive unused periods ("is equal to": the count
                                  # is read only when a packet arrives, so it may have gone past)
            elif ue.next_occasion < first_slot or ue.next_occasion + ue.res_offsets[-1] > last_slot:
                # every booked transmission must fit the window (simplified latency check; WiLab checks
                # each replica); the occasion stays before the window only with a period of 0
                reselect = True
            elif need > ue.res_length and self.cfg.grow_policy == "reselect":
                reselect = True
            elif need < ue.res_length and self.cfg.shrink_policy == "reselect":
                reselect = True
            elif ue.counter <= 0:
                if ue.keep:   # 5.22.1.1: counter 0 and kept: new counter, same reservation
                    ue.counter, ue.keep = self._draw_counter(), None
                else:         # 5.22.1.2: counter 0 and the draw above p_keep
                    reselect = True
        if reselect:
            self._prune(ue, now_slot)
            counter = 0 if self.dynamic else self._draw_counter()
            sel = select_resources(
                rng=self.rng, now_slot=now_slot, first_slot=first_slot, last_slot=last_slot,
                n_subchannels=self.n_sub, length=need, n_tx=self.cfg.n_transmissions,
                params=self.mode2, own_tx_slots=ue.own_tx, sensed=ue.sensed,
                rri_slots=self.rri_slots, reselection_counter=counter)
            self.metrics.count("selections")
            if sel is None:
                self.metrics.count("selection_failures")
                return
            if sel.threshold_dbm > self.mode2.sl_thres_rsrp_dbm:
                self.metrics.count("threshold_increases")
            if sel.half_duplex_undone:
                self.metrics.count("half_duplex_undone")
            ue.res_starts, ue.res_length = tuple(sel.starts), sel.length
            ue.res_offsets = tuple(s - sel.slots[0] for s in sel.slots)
            ue.next_occasion = sel.slots[0]
            ue.counter, ue.keep = counter, None
            ue.unused_periods, ue.last_used_slot = 0, now_slot
        if not self.dynamic and ue.counter == 1 and ue.keep is None:
            # 5.22.1.2: the draw made "when SL_RESOURCE_RESELECTION_COUNTER was equal to 1", once per
            # counter; no draw at p_keep = 0, so the random stream does not change
            p = self.cfg.sl_prob_resource_keep
            ue.keep = p > 0 and bool(self.rng.random() < p)
        ue.pending_slots = [ue.next_occasion + o for o in ue.res_offsets]
        for s, first in zip(ue.pending_slots, ue.res_starts):
            self._book(s, node, pkt.pid, first, ue.res_length)
        mode = self.cfg.sl_reevaluation_enable
        if mode != "disabled" and (reselect or (skipped and mode == "not_signalled")):
            # resources that no SCI has announced: those of a new selection (TS 38.321 Sec.
            # 5.22.1.2a) and, with not_signalled, the occasion after skipped ones (NOTE 6)
            self._book_reevaluation(node, ue, now_slot)

    # ----------------------------------------------------------- re-evaluation

    def _book_reevaluation(self, node: int, ue: _UeState, now_slot: int) -> None:
        """Re-evaluate the pending resources T3 slots before the first of them, if that is after now.

        One run covers them all: the retransmissions that only the SCI of the first one announces
        are checked early, as TS 38.321 Sec. 5.22.1.2a NOTE 1 allows. A newer booking cancels this one,
        and so does a change of the first pending slot (see :meth:`_reevaluate`).
        """
        ue.reeval_token += 1
        first = ue.pending_slots[0]
        at = first - self.mode2.t3_slots
        if at > now_slot:
            self.sim.schedule(at * self.slot_ns, Phase.REEVALUATION, self._reevaluate, node, ue.reeval_token,
                              first, subkey=node)

    def _reevaluate(self, node: int, token: int, first_slot: int) -> None:
        """Re-evaluation (TS 38.214 Sec. 8.1.4, TS 38.321 Sec. 5.22.1.2a), at the start of slot m - T3.

        Steps 1-7 run again with what the node has sensed up to the slot that just ended, over the
        window from there to the end of the packet's window. If a pending resource is no longer in
        S_A, the pending resources are replaced by a new random choice in that same S_A: the
        flagged ones as 5.22.1.2a requires, the others with them as NOTE 3 allows, so that every
        retransmission stays within 31 slots of another transmission, where an SCI can indicate
        it. The reselection
        counter and the period do not change; the new resources have their own cut-off m' - T3
        (TR 37.985 Sec. 6.3.2.2) and are re-evaluated again.

        The check is for the resources that start at ``first_slot``. With T1 >= T3 + 2 slots (outside
        TS 38.214, warning CFG_NR_REEVAL_WINDOW_AFTER_RESOURCE) a later packet can replace this one
        before its first transmission and keep the reservation at a later occasion without booking a
        check (``new_selections``): that occasion, signalled in no period, is not re-evaluated, as
        NOTE 6 allows, and this check does not run on it. A later packet that keeps the same
        resources keeps their check.
        """
        ue = self.ue[node]
        if (token != ue.reeval_token or ue.packet is None or ue.attempt > 0 or not ue.pending_slots
                or ue.pending_slots[0] != first_slot):
            return
        pkt = ue.packet
        now_slot = self.sim.now // self.slot_ns
        _, last_slot = self.window(pkt)
        self._prune(ue, now_slot)
        cs = candidate_set(now_slot=now_slot, first_slot=now_slot - 1 + max(1, self.mode2.t1_slots),
                           last_slot=last_slot, n_subchannels=self.n_sub, length=ue.res_length,
                           params=self.mode2, own_tx_slots=ue.own_tx, sensed=ue.sensed,
                           rri_slots=self.rri_slots, reselection_counter=0 if self.dynamic else ue.counter)
        self.metrics.count("reevaluations")
        if cs is None or all(cs.contains(s, first) for s, first in zip(ue.pending_slots, ue.res_starts)):
            return
        sel = choose(cs, rng=self.rng, n_tx=self.cfg.n_transmissions, params=self.mode2)
        if sel is None:
            self.metrics.count("reevaluation_failures")   # S_A empty: the resources are kept
            return
        self.metrics.count("reevaluation_replacements")
        for s in ue.pending_slots:
            booked = self.booked.get(s)
            if booked is not None and booked.get(node, (None,))[0] == pkt.pid:
                del booked[node]
        ue.res_starts = tuple(sel.starts)
        ue.res_offsets = tuple(s - sel.slots[0] for s in sel.slots)
        ue.next_occasion = sel.slots[0]
        ue.pending_slots = list(sel.slots)
        for s, first in zip(ue.pending_slots, ue.res_starts):
            self._book(s, node, pkt.pid, first, ue.res_length)
        self._book_reevaluation(node, ue, now_slot)

    def _draw_counter(self) -> int:
        lo, hi = self.counter_range
        return int(self.rng.integers(lo, hi + 1))

    def _book(self, slot: int, node: int, pid: int, start: int, length: int) -> None:
        if slot not in self.booked:
            self.booked[slot] = {}
            self.sim.schedule(slot * self.slot_ns, Phase.SLOT_START, self._slot_start, slot)
        self.booked[slot][node] = (pid, start, length)

    # ------------------------------------------------------------------- slots

    def _slot_start(self, slot: int) -> None:
        # bookings of packets that left the buffer (replaced, or reselected) are skipped
        txs = [(node, pid, a, ln) for node, (pid, a, ln) in sorted(self.booked.pop(slot, {}).items())
               if self.ue[node].packet is not None and self.ue[node].packet.pid == pid]
        if txs:
            self.sim.schedule((slot + 1) * self.slot_ns, Phase.SLOT_END, self._slot_end, slot, txs)

    def _slot_end(self, slot: int, txs: list[tuple[int, int, int, int]]) -> None:
        start_ns = slot * self.slot_ns
        txs = [t for t in txs if self._left.get(t[0], -1) <= start_ns]   # cut: its node left while on air
        if not txs:
            return
        a = self.active
        n, m = a.n_nodes, self.n_sub
        for node, pid, _, _ in txs:
            pkt = self.ue[node].packet
            if pkt is None or pkt.pid != pid:
                raise SimulationError(f"node {node}: packet {pid} left the buffer while on air in slot {slot}")
        nodes = np.array([t[0] for t in txs])
        rows = a.index_by_node_id[nodes]                 # their indices in the gains of the channel
        starts = np.array([t[2] for t in txs])
        lengths = np.array([t[3] for t in txs])
        occ = np.zeros((len(txs), m))
        for i, (_, _, a, ln) in enumerate(txs):
            occ[i, a:a + ln] = 1.0
        gain = self.channel.gain_db[rows, :] + self.channel.fading_db((len(txs), n))
        ptx_dbm = np.full(len(txs), self.cfg.tx_power_dbm)
        if self.cfg.power_mode == "fixed_psd":
            ptx_dbm = ptx_dbm + 10 * np.log10(lengths / m)
        prx_dbm = (ptx_dbm + self.cfg.tx_gain_db + self.cfg.rx_gain_db)[:, None] + gain
        prx = 10 ** (prx_dbm / 10)                       # mW, total over the allocation
        dens = prx / lengths[:, None]                    # mW per subchannel (PSCCH and PSSCH: same PSD)
        per_sub = dens.T @ occ                           # (n, m): power on each subchannel at each node
        half_duplex = np.zeros(n, dtype=bool)
        half_duplex[rows] = True
        for i, node in enumerate(nodes):
            a, ln = starts[i], lengths[i]
            total = per_sub[:, a:a + ln].sum(axis=1)
            sinr = prx[i] / (total - prx[i] + self.noise_sub_mw * ln)
            # SCI on the first subchannel: interfered by every transmission that covers it
            sci = dens[i] / (per_sub[:, a] - dens[i] + self.noise_sub_mw)
            sinr[half_duplex] = 0.0
            sci_ok = (sci >= self.min_sci) & ~half_duplex   # a node that transmits decodes no SCI
            self._receive(node, slot, sinr, sci_ok, half_duplex, prx_dbm[i], a, ln)
        for node in nodes:
            ue = self.ue[node]
            ue.own_tx.append(slot)
            while ue.own_tx and ue.own_tx[0] < slot - self.mode2.sensing_slots:
                ue.own_tx.popleft()

    def _receive(self, node: int, slot: int, sinr, sci_ok, half_duplex, prx_dbm, start: int,
                 length: int) -> None:
        """One transmission of ``node`` (a node id); ``sinr``, ``sci_ok`` and ``half_duplex`` are indexed
        by the active state."""
        ue = self.ue[node]
        a = self.active
        if ue.attempt == 0:
            ue.receivers, ue.distances = self._in_range(node)
            k = len(ue.receivers)
            ue.received = np.zeros(k, dtype=bool)
            ue.cum_sinr = np.zeros(k)
            ue.knows_next = np.zeros(k, dtype=bool)
            ue.rx_time = np.zeros(k, dtype=np.int64)
            self.metrics.count("transmissions")
        ue.attempt += 1
        rx = a.lookup(ue.receivers)
        here = rx >= 0                                   # a receiver that left keeps what it decoded
        rx[~here] = 0
        ok = sci_ok[rx] & here
        # the receiver combines the transmissions it can locate: its own SCI decoded, or ("located")
        # announced by the decoded SCI of the previous transmission of the packet
        located = ok.copy()
        if self.cfg.pssch_combining == "located" and ue.announced_slot == slot:
            located |= ue.knows_next & ~half_duplex[rx] & here
        ue.cum_sinr[located] += sinr[rx][located]
        thr = 10 ** (self.phy.sinr_threshold_db(length) / 10)
        new = ~ue.received & located & (ue.cum_sinr >= thr)
        ue.received |= new
        ue.rx_time[new] = (slot + 1) * self.slot_ns
        # the SCI of this transmission announces the next one (sl-MaxNumPerReserve = 2)
        later = [s for s in ue.pending_slots if s > slot]
        ue.knows_next, ue.announced_slot = ok, (later[0] if later else -1)
        # sensing: decoded SCIs that announce future resources; 5.22.1.1: RRI = 0 if the reservation
        # is not used for the next initial occasion
        announces_period = (not self.dynamic) and (ue.counter > 1 or (ue.counter == 1 and bool(ue.keep)))
        if announces_period or later:
            decoded = np.flatnonzero(sci_ok)
            rsrp = prx_dbm - self.res_per_subchannel_db - 10 * np.log10(length)
            # one SCI for all the nodes that decode it; the resource it reserves for the next transmission
            # is the one booked for it: its slot and its first subchannel
            sci = Sci(slot=slot, start=start, length=length, rri_slots=self.rri_slots if announces_period else 0,
                      reserved=tuple((s, self.booked[s][node][1]) for s in later[:1]))
            me = a.index_by_node_id[node]
            ues, ids = self.ue, a.node_ids
            for r, measured in zip(decoded.tolist(), rsrp[decoded].tolist()):
                if r != me:
                    other = ues[ids[r]]
                    other.sensed.append((sci, measured))
                    if len(other.sensed) >= other.sensed_limit:
                        # a node that does not select for long (a kept reservation, a long counter)
                        # would store every SCI it ever decoded: drop now what its next selection
                        # would drop anyway, each time the list doubles
                        self._prune(other, slot + 1)
                        other.sensed_limit = max(64, 2 * len(other.sensed))
        if not self.dynamic:
            ue.unused_periods, ue.last_used_slot = 0, slot
            if ue.attempt == 1:
                ue.next_occasion = slot + self.rri_slots
            if not later:
                ue.counter -= 1   # after the last transmission of the packet
        if not later:
            self._finalize(node)

    def _finalize(self, node: int, replaced: bool = False) -> None:
        ue = self.ue[node]
        pkt = ue.packet
        if pkt is None:
            return
        if ue.attempt == 0:
            self._record_unsent(node, pkt)
        else:
            if replaced:
                self.metrics.count("replaced_before_completion")
                if not self.dynamic:
                    ue.counter -= 1   # 5.22.1.3.1a NOTE 1: its last transmission was the last one
            self.metrics.outcome(node, pkt.generated_ns, ue.receivers, ue.distances, ue.received, ue.rx_time)
        ue.packet = None
        ue.pending_slots = []
        ue.attempt = 0

    def _record_unsent(self, node: int, pkt: Packet) -> None:
        """Outcome of a packet that never went on air: lost at every receiver in range."""
        self.metrics.count("dropped_before_tx")
        rx, d = self._in_range(node)
        self.metrics.outcome(node, pkt.generated_ns, rx, d, np.zeros(len(rx), dtype=bool), 0)

    def _prune(self, ue: _UeState, now_slot: int) -> None:
        """Forget the SCIs older than the sensing window, and those with nothing left to
        announce: whose last reservation is before n = ``now_slot`` - 1. An SCI whose last
        reservation is slot n can still be recent (TS 38.214 Sec. 8.1.4: n' - m <= P') and repeat
        into the window. Both conditions only grow with time, so pruning early (``_receive``)
        removes nothing that the pruning before a later selection or re-evaluation would keep."""
        horizon = now_slot - 1 - self.mode2.sensing_slots   # n - T0: the sensing window starts there
        ue.sensed = [e for e in ue.sensed if e[0].slot >= horizon and e[0].last >= now_slot - 1]
