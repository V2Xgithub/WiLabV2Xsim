"""Performance metrics, accumulated during the run.

The technologies report one *outcome* per packet: the set of receivers that
were in range when the packet was first transmitted and which of them
decoded it. From these outcomes the collector builds:

* **PRR vs distance**: received / intended receivers, per distance bin
  (average PRR of 3GPP TR 37.885 Sec. 6.1.6);
* **PAoI** per link: for every ordered pair (tx, rx) within the PAoI range,
  the peak age of information t_k - g_(k-1), where t_k is the reception time
  of an update and g_(k-1) the generation time of the previous received one;
* **delay**: reception time minus generation time of decoded packets;
* counters (packets generated, transmitted, dropped).

Everything is a histogram or a counter, so memory does not grow with the
length of the run.
"""

from __future__ import annotations

import numpy as np


class Metrics:
    def __init__(self, n_nodes: int, *, max_distance_m: float = 1000.0, bin_m: float = 10.0,
                 paoi_max_distance_m: float = 150.0, paoi_bin_ms: float = 1.0,
                 paoi_max_ms: float = 10_000.0, delay_bin_ms: float = 0.125,
                 delay_max_ms: float = 1000.0, warmup_ns: int = 0):
        self.n = n_nodes
        self.bin_m = bin_m
        self.max_distance_m = max_distance_m
        nb = int(np.ceil(max_distance_m / bin_m))
        self.prr_rx = np.zeros(nb, dtype=np.int64)
        self.prr_total = np.zeros(nb, dtype=np.int64)
        self.paoi_max_distance_m = paoi_max_distance_m
        self.paoi_bin_ms = paoi_bin_ms
        self.paoi_hist = np.zeros(int(paoi_max_ms / paoi_bin_ms) + 1, dtype=np.int64)
        self.paoi_sum_ms = 0.0
        self.paoi_count = 0
        # last received generation per link: one row per transmitter, indexed by the node id of the
        # receiver, -1 if none; rows grow with the node ids, and go when their node leaves
        self.last_gen: dict[int, np.ndarray] = {}
        self.delay_bin_ms = delay_bin_ms
        self.delay_hist = np.zeros(int(delay_max_ms / delay_bin_ms) + 1, dtype=np.int64)
        self.warmup_ns = warmup_ns
        self.counters = {"generated": 0, "outcomes": 0, "transmissions": 0, "dropped_before_tx": 0,
                         "expired_before_tx": 0, "in_mac_at_end": 0,
                         "replaced_before_completion": 0, "selections": 0, "threshold_increases": 0,
                         "selection_failures": 0}

    def count(self, name: str, k: int = 1) -> None:
        self.counters[name] = self.counters.get(name, 0) + k

    def outcome(self, source: int, generated_ns: int, receivers: np.ndarray, distances: np.ndarray,
                success: np.ndarray, rx_time_ns: np.ndarray | int) -> None:
        """Record the fate of one packet at its intended receivers."""
        self.counters["outcomes"] += 1
        if generated_ns < self.warmup_ns:
            # still update the PAoI state, so that the first post-warmup peaks are right
            self._paoi(source, generated_ns, receivers, distances, success, rx_time_ns, record=False)
            return
        # bins [k b, (k+1) b); a receiver at exactly max_distance_m belongs to the last one, and the
        # relative tolerance keeps 0.3 m in bin 3 of 0.1 m (0.3 / 0.1 = 2.9999...)
        bins = np.floor(distances / self.bin_m * (1 + 1e-12)).astype(int)
        bins[distances == self.max_distance_m] = len(self.prr_total) - 1
        keep = bins < len(self.prr_total)
        np.add.at(self.prr_total, bins[keep], 1)
        np.add.at(self.prr_rx, bins[keep & success], 1)
        if np.any(success):
            delay_ms = (np.broadcast_to(rx_time_ns, success.shape)[success] - generated_ns) / 1e6
            idx = np.minimum((delay_ms / self.delay_bin_ms).astype(int), len(self.delay_hist) - 1)
            np.add.at(self.delay_hist, idx, 1)
        self._paoi(source, generated_ns, receivers, distances, success, rx_time_ns, record=True)

    def _paoi(self, source, generated_ns, receivers, distances, success, rx_time_ns, record):
        """Peak age at each receiver that decodes the packet.

        Every successful reception renews the age of the link, at any distance; a peak is
        recorded only for receivers within ``paoi_max_distance_m``. (Until 19 November 2026 a
        reception beyond that radius did not renew it, so the first peak after the pair came
        back in range was measured from an older generation.)
        """
        if not np.any(success):
            return
        rx = receivers[success]
        row = self.last_gen.get(source)
        if row is None or len(row) <= rx.max():
            grown = np.full(max(self.n, int(rx.max()) + 1), -1, dtype=np.int64)
            if row is not None:
                grown[:len(row)] = row
            self.last_gen[source] = row = grown
        prev = row[rx]
        t = np.broadcast_to(rx_time_ns, success.shape)[success]
        valid = (prev >= 0) & (distances[success] <= self.paoi_max_distance_m)
        if record and np.any(valid):
            paoi_ms = (t[valid] - prev[valid]) / 1e6
            idx = np.minimum((paoi_ms / self.paoi_bin_ms).astype(int), len(self.paoi_hist) - 1)
            np.add.at(self.paoi_hist, idx, 1)
            self.paoi_sum_ms += float(paoi_ms.sum())
            self.paoi_count += int(valid.sum())
        row[rx] = generated_ns

    def forget(self, node_ids) -> None:
        """Nodes that left: the age of their links starts again if they come back."""
        ids = np.asarray(node_ids, dtype=np.int64)
        for k in ids.tolist():
            self.last_gen.pop(k, None)
        for row in self.last_gen.values():
            row[ids[ids < len(row)]] = -1

    # ------------------------------------------------------------------ results

    def prr_table(self) -> dict[str, np.ndarray]:
        d = (np.arange(len(self.prr_total)) + 0.5) * self.bin_m
        with np.errstate(invalid="ignore", divide="ignore"):
            prr = self.prr_rx / self.prr_total
        return {"distance_m": d, "received": self.prr_rx, "total": self.prr_total, "prr": prr}

    def prr_within(self, max_distance_m: float) -> float:
        k = int(np.ceil(max_distance_m / self.bin_m))
        tot = self.prr_total[:k].sum()
        return float(self.prr_rx[:k].sum() / tot) if tot else float("nan")

    def paoi_table(self) -> dict[str, np.ndarray]:
        lo = np.arange(len(self.paoi_hist)) * self.paoi_bin_ms
        total = self.paoi_hist.sum()
        ccdf = 1.0 - np.cumsum(self.paoi_hist) / total if total else np.full(len(lo), np.nan)
        return {"paoi_ms_lower": lo, "count": self.paoi_hist, "ccdf_above_upper": ccdf}

    def delay_table(self) -> dict[str, np.ndarray]:
        lo = np.arange(len(self.delay_hist)) * self.delay_bin_ms
        return {"delay_ms_lower": lo, "count": self.delay_hist}

    def summary(self) -> dict:
        out = dict(self.counters)
        out["paoi_mean_ms"] = self.paoi_sum_ms / self.paoi_count if self.paoi_count else None
        out["paoi_samples"] = self.paoi_count
        return out
