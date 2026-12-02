"""IEEE 802.11p broadcast: CSMA/CA with backoff, preamble capture, time-averaged SINR.

The channel access follows EDCA (IEEE 802.11-2020 Clause 10) outside the
context of a BSS (OCB), with the 10 MHz timing of the OFDM PHY (Clause 17):
13 us slot, 32 us SIFS, AIFS = SIFS + AIFSN slots, backoff uniform over
0..CW slots. One departure, shared with the MATLAB version: a backoff is
drawn for every new packet, even on an idle channel, where IEEE 802.11 lets
a node with no backoff pending transmit once the channel has been idle for
AIFS.

Ported from the MATLAB version (``MainFilesIEEE802.11p``). Each node is in one of
four states:

    IDLE     nothing to send, channel idle
    BACKOFF  counting down AIFS + n slots before transmitting
    TX       transmitting a frame
    RX       channel busy: locked on a frame (decoding it) or just sensing energy

Events are only the end of a backoff and the end of a frame. At each of
them the total received power at every node is updated, and nodes change
state according to WiLab's rules:

* **frame start** (end of a backoff of node t): a node that is idle or in
  backoff locks on t if it decodes the preamble (SINR above the preamble
  threshold) or senses power above the energy-detection threshold; a node in
  backoff freezes its counter, except if its backoff ends within one slot
  (then it transmits anyway: the collision window). A node already locked
  on another frame switches to t only within 4 us of the start of that
  frame (preamble capture). The MATLAB version tests the same window, but
  against an instant that ``updateSINR11p`` resets to the current time just
  before the test, so there the window never limits the switch: a locked
  node switches to any new frame whose preamble it decodes.
* **frame end** of t: the receivers locked on t decode it if the SINR,
  averaged over the frame with piecewise-constant interference, is above the
  threshold for that packet size; nodes no longer locked and below the
  energy-detection threshold leave RX and resume (or start) their backoff.

Broadcast: no acknowledgement, no retransmission, no doubling of the
contention window. A new packet that arrives while the previous one is
still waiting replaces it (the old one counts as lost for all receivers).
At the end of the backoff, a frame that could not end within the delay
budget is not sent, and the packet counts as lost: the same rule as the NR
sidelink; the MSDU lifetime of IEEE 802.11 is a similar rule.

The state of the nodes is indexed by node id; the gains of the channel by the
active state published with them (:meth:`Ieee80211p.update_nodes`). A node
that leaves loses the packets in its MAC (no outcome: censored, as at the end
of the run); a frame it has on air ends at its time, without an outcome, so
that its power stays on the channel until then. A node that enters starts
idle, and does not hear the frames already on air.
"""

from __future__ import annotations

import numpy as np

from ..channel import Channel, noise_dbm
from ..core.kernel import Phase, Simulator
from ..core.registry import ActiveState, fixed_population
from ..metrics import Metrics
from ..traffic import Packet
from . import phy

IDLE, BACKOFF, TX, RX = 1, 2, 3, 9   # same codes as the MATLAB version
SLOT_NS = 13_000
SIFS_NS = 32_000
CAPTURE_WINDOW_NS = 4_000
_NEVER = np.iinfo(np.int64).max


class Ieee80211p:
    name = "ieee80211p"

    def __init__(self, sim: Simulator, rng: np.random.Generator, cfg, channel: Channel,
                 metrics: Metrics, nodes: ActiveState | int, *, max_range_m: float = 1000.0,
                 cca_not_sync_dbm: float = -65.0, preamble_sensitivity_dbm: float = -100.0):
        self.sim, self.rng, self.cfg, self.channel, self.metrics = sim, rng, cfg, channel, metrics
        self.active = nodes if isinstance(nodes, ActiveState) else fixed_population(nodes)
        n_nodes = self.n = len(self.active.index_by_node_id)    # node ids known so far
        self.max_range_m = max_range_m
        self.aifs_ns = SIFS_NS + cfg.aifsn * SLOT_NS
        noise = noise_dbm(cfg.bandwidth_mhz * 1e6, cfg.noise_figure_db)
        self.noise_mw = 10 ** (noise / 10)
        self.preamble_thr = 10 ** ((preamble_sensitivity_dbm - noise) / 10)
        self.cca_mw = 10 ** (cca_not_sync_dbm / 10)
        self.state = np.full(n_nodes, IDLE)
        self.lock = np.full(n_nodes, -1)            # transmitter the node is locked on
        self.lock_start = np.zeros(n_nodes, dtype=np.int64)
        # frozen remaining slots, -1 if none; int64 also where numpy's default integer is 32-bit
        # (numpy 1.x on Windows, Pyodide), or the backoff end in ns overflows after about 2.1 s
        self.backoff_slots = np.full(n_nodes, -1, dtype=np.int64)
        self.backoff_end = np.full(n_nodes, _NEVER)
        self.event = [None] * n_nodes
        self.packet: list[Packet | None] = [None] * n_nodes
        self.next_packet: list[Packet | None] = [None] * n_nodes   # arrived during own TX
        self.p_tot = np.zeros(n_nodes)              # total received power now, mW
        self.prx: dict[int, np.ndarray] = {}        # per transmitting node: power at every node
        self.interf_int = np.zeros(n_nodes)         # integral of interference (mW * ns)
        self.last_change = 0
        self.tx_end: dict[int, int] = {}
        self.present = np.zeros(n_nodes, dtype=bool)
        self.present[self.active.node_ids] = True
        self.orphans: set[int] = set()              # nodes that left with a frame on air

    def update_nodes(self, active: ActiveState) -> None:
        """The nodes present after a mobility update, published with the gains of the channel."""
        if active.exited.size:
            self._accumulate()          # interference up to now, before the states change
        for k in active.exited.tolist():
            lost = 0
            if self.next_packet[k] is not None:
                self.next_packet[k], lost = None, lost + 1
            if self.state[k] == TX:
                if k not in self.orphans:   # not counted yet (it may have come back and left again)
                    self.orphans.add(k)     # the frame ends at its time, without an outcome
                    lost += 1
            else:
                if self.packet[k] is not None:
                    self.packet[k], lost = None, lost + 1
                if self.state[k] == BACKOFF:
                    self.sim.cancel(self.event[k])
                self._reset(k)
            self.p_tot[k] = 0.0
            self.interf_int[k] = 0.0
            self.present[k] = False
            if lost:
                self.metrics.count("in_mac_at_exit", lost)
        self.active = active
        grow = len(active.index_by_node_id) - self.n
        if grow > 0:
            self._grow(grow)
        for k in active.entered.tolist():
            if self.state[k] != TX:     # a node back while its last frame is still on air keeps it
                self._reset(k)
            self.present[k] = True

    def _reset(self, k: int) -> None:
        self.state[k], self.lock[k], self.event[k] = IDLE, -1, None
        self.backoff_slots[k], self.backoff_end[k] = -1, _NEVER

    def _grow(self, k: int) -> None:
        """Room for ``k`` more node ids."""
        def ext(a, value):
            return np.concatenate([a, np.full(k, value, dtype=a.dtype)])
        self.state, self.lock, self.lock_start = ext(self.state, IDLE), ext(self.lock, -1), ext(self.lock_start, 0)
        self.backoff_slots, self.backoff_end = ext(self.backoff_slots, -1), ext(self.backoff_end, _NEVER)
        self.p_tot, self.interf_int = ext(self.p_tot, 0.0), ext(self.interf_int, 0.0)
        self.present = ext(self.present, False)
        self.prx = {t: ext(p, 0.0) for t, p in self.prx.items()}
        self.event += [None] * k
        self.packet += [None] * k
        self.next_packet += [None] * k
        self.n += k

    def pending(self) -> int:
        """Packets still in the MAC (waiting or on air), which have no outcome yet."""
        return sum(p is not None for p in self.packet) + sum(p is not None for p in self.next_packet)

    def finish(self) -> None:
        """End of the run. A packet waiting past its deadline could no longer be sent in time: it is
        lost, as at the end of its backoff. The others get no outcome and stay out of the metrics
        (censored, as in WiLab); their number is recorded as ``in_mac_at_end``."""
        now = self.sim.now
        for node in range(self.n):
            pkt = self.packet[node]
            if pkt is not None and self.state[node] != TX and pkt.deadline_ns <= now:
                self.packet[node] = None
                self._drop(pkt, expired=True)
        self.metrics.count("in_mac_at_end", self.pending())

    # ----------------------------------------------------------------- helpers

    def _rx_power(self, t: int) -> np.ndarray:
        """Power of a frame of ``t`` at every node id, mW (0 at absent nodes)."""
        c, a = self.cfg, self.active
        gain = self.channel.gain_db[a.index_by_node_id[t]] + self.channel.fading_db(a.n_nodes)
        p = np.zeros(self.n)
        p[a.node_ids] = 10 ** ((c.tx_power_dbm + c.tx_gain_db + c.rx_gain_db + gain) / 10)
        p[t] = 0.0
        return p

    def _accumulate(self) -> None:
        """Integrate the interference seen by locked receivers up to now."""
        now = self.sim.now
        dt = now - self.last_change
        if dt > 0:
            locked = np.flatnonzero((self.state == RX) & (self.lock >= 0))
            if len(locked):
                own = np.array([self.prx[self.lock[r]][r] if self.lock[r] in self.prx else 0.0
                                for r in locked])
                self.interf_int[locked] += (self.p_tot[locked] - own) * dt
        self.last_change = now

    def _start_backoff(self, node: int, new: bool) -> None:
        if new or self.backoff_slots[node] < 0:
            self.backoff_slots[node] = int(self.rng.integers(0, self.cfg.cw + 1))   # uniform over 0..CW, as IEEE 802.11 draws it
        end = self.sim.now + self.aifs_ns + self.backoff_slots[node] * SLOT_NS
        self.state[node] = BACKOFF
        self.backoff_end[node] = end
        self.event[node] = self.sim.schedule(end, Phase.MAC_11P, self._end_backoff, node, subkey=node)

    def _in_range(self, node: int):
        """Node ids and distances of the nodes within ``max_range_m`` of ``node``, which is present."""
        a = self.active
        me = a.index_by_node_id[node]
        d = self.channel.distance_m[me]
        sel = (d <= self.max_range_m) & (np.arange(a.n_nodes) != me)
        return a.node_ids[sel], d[sel]

    # ----------------------------------------------------------------- traffic

    def on_packet(self, packet: Packet) -> None:
        node = packet.source
        if self.state[node] == TX:
            if self.next_packet[node] is not None:
                self._drop(self.next_packet[node])
            self.next_packet[node] = packet
            return
        if self.packet[node] is not None:
            self._drop(self.packet[node])
        self.packet[node] = packet
        if self.state[node] == IDLE:
            self._start_backoff(node, new=True)
        # BACKOFF: keep counting; RX: the backoff starts when the channel is idle

    def _drop(self, pkt: Packet, *, expired: bool = False) -> None:
        self.metrics.count("dropped_before_tx")
        if expired:
            self.metrics.count("expired_before_tx")
        rx, d = self._in_range(pkt.source)
        self.metrics.outcome(pkt.source, pkt.generated_ns, rx, d, np.zeros(len(rx), dtype=bool), 0)

    # ------------------------------------------------------------------ frames

    def _end_backoff(self, t: int) -> None:
        now = self.sim.now
        self._accumulate()
        pkt = self.packet[t]
        self.backoff_slots[t] = -1
        self.backoff_end[t] = _NEVER
        duration = phy.frame_duration_ns(pkt.size_bytes, self.cfg.mcs)
        if now + duration > pkt.deadline_ns:
            # The frame would end after the delay budget: the packet is dropped instead, the same
            # rule as the NR sidelink (no transmission ends after generation + budget); the MSDU
            # lifetime of IEEE 802.11, which discards an MSDU that waited too long, is similar.
            self.packet[t] = None
            self._drop(pkt, expired=True)
            self.state[t] = IDLE
            return
        self.state[t] = TX
        self.tx_end[t] = now + duration
        p = self._rx_power(t)
        old = self.p_tot
        st = self.state
        decoding = p / (self.noise_mw + old) > self.preamble_thr
        high = old + p >= self.cca_mw
        already = (st == RX) & ((now - self.lock_start < CAPTURE_WINDOW_NS) | (self.lock < 0))
        idle_or_bo = (st == IDLE) | (st == BACKOFF)
        not_ending = self.backoff_end >= now + SLOT_NS
        start = ((already & decoding) | (idle_or_bo & not_ending & (decoding | high))) & self.present
        start[t] = False
        for r in np.flatnonzero(start & (st == BACKOFF)):
            # the slots that have not ended, the one in progress included: a slot counts only once
            # it has ended. The MATLAB version subtracts 1 ns before rounding up, against the
            # rounding of its floating-point times; with integer times that would count as ended
            # a slot with 1 ns left.
            remaining = -(-(int(self.backoff_end[r]) - now) // SLOT_NS)
            self.backoff_slots[r] = max(min(remaining, self.backoff_slots[r]), 0)
            self.backoff_end[r] = _NEVER
            self.sim.cancel(self.event[r])
        self.state[start] = RX
        self.lock[start] = t
        self.lock_start[start] = now
        self.interf_int[start] = 0.0
        self.prx[t] = p
        self.p_tot = old + p
        self.metrics.count("transmissions")
        self.event[t] = self.sim.schedule(now + duration, Phase.MAC_11P, self._end_frame, t, subkey=t)

    def _end_frame(self, t: int) -> None:
        now = self.sim.now
        self._accumulate()
        pkt = self.packet[t]
        p = self.prx.pop(t)
        duration = phy.frame_duration_ns(pkt.size_bytes, self.cfg.mcs)
        if t in self.orphans:
            self.orphans.discard(t)     # its node left during the frame: no outcome
        else:
            # outcome at the receivers in range
            rx, d = self._in_range(t)
            locked = (self.state[rx] == RX) & (self.lock[rx] == t)
            avg_interf = self.interf_int[rx] / duration
            sinr = p[rx] / (self.noise_mw + avg_interf)
            thr = 10 ** (phy.sinr_threshold_db(pkt.size_bytes, self.cfg.mcs, self.cfg.bandwidth_mhz) / 10)
            success = locked & (sinr >= thr)
            self.metrics.outcome(t, pkt.generated_ns, rx, d, success, now)
        self.p_tot = np.maximum(self.p_tot - p, 0.0)
        self.packet[t] = None
        del self.tx_end[t]
        # the transmitter itself
        if self.next_packet[t] is not None:
            self.packet[t], self.next_packet[t] = self.next_packet[t], None
        if self.p_tot[t] > self.cca_mw:
            self.state[t], self.lock[t] = RX, -1
            self.lock_start[t] = now
        elif self.packet[t] is not None:
            self._start_backoff(t, new=True)
        else:
            self.state[t] = IDLE
        # receivers that were locked on t, and busy nodes whose channel became idle
        self.lock[(self.state == RX) & (self.lock == t)] = -1
        stop = (self.state == RX) & (self.lock < 0) & (self.p_tot < self.cca_mw)
        for r in np.flatnonzero(stop):
            if self.packet[r] is not None:
                self._start_backoff(r, new=False)
            else:
                self.state[r] = IDLE
