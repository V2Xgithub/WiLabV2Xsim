#!/usr/bin/env python3
"""Trace of one link of a highway run, for the lesson "One link on the highway".

    python generate/link_trace.py            # writes data/highway_link.json

The run is an ordinary one of the Python package; this script only listens. It wraps three
functions of the run (the reception of the NR MAC, its slot processing, the record of an outcome)
to note, for every packet of one transmitter at one receiver, what the receiver got: distance,
path loss, shadowing, vehicles in the way, power, SNR, SINR, threshold, half duplex, the SCI, the
other transmissions on the same subchannels, and the outcome. The link is chosen in a first pass:
two vehicles in the same direction, 120 to 280 m apart for most of the run, whose link receives
between 55% and 92% of the packets and loses the others in runs (the score is the longest run of
losses, capped at 12, times the number of changes between received and lost). It is therefore
better than the average link at its distance: the meta records that average too.

The cause of a loss is not an output of the simulator: cause() reads it from the recorded budget
after the run (half duplex; the SNR below the threshold, with or without vehicles in the way;
otherwise interference).

The meta also records, for the distance bins that the link's packets span:
- prr_run_link_bins: the PRR of the run in those bins, pooled over every pair and over the pairs
  going the same way;
- prr_run_link_bins_no_blockage: the same from a run of the same configuration without the
  blockage loss (channel.nlosv_db_per_vehicle off, as in the preset nr_sbsps_highway);
- before_trace: the packets of the transmitter during the warm-up, which have no outcome in the
  metrics, and whether the receiver got them (for the age at the start of the trace).
The list "interference" gives, for each packet with other transmissions on its subchannels (packet:
the index in "packets"), the subchannels each interferer shared with it and its power on them at the
receiver, where it was relative to both ends of the link, and how strongly the transmitter heard it
(the channel is reciprocal: the interferer heard the transmitter as strongly).
"""
from __future__ import annotations

import json
import math
import warnings
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "data" / "highway_link.json"

CONFIG = {
    "simulation": {"duration_s": 21.0, "warmup_s": 1.0, "seed": 3},
    "scenario": {"type": "highway", "road_length_m": 2000, "lanes_per_direction": 3, "density_per_km": 100,
                 "speed_kmh": 70, "speed_std_kmh": 7},
    "traffic": {"interval": {"type": "periodic", "period_s": 0.1}, "size": {"type": "fixed", "bytes": 300},
                "delay_budget_s": 0.1},
    "channel": {"path_loss": {"model": "3gpp_highway"}, "shadowing_std_db": 3, "decorrelation_m": 25,
                "nlosv_db_per_vehicle": 6.9},
    "technology": {"type": "nr_sidelink", "scheduling": "sb_sps", "bandwidth_mhz": 20, "scs_khz": 30, "mcs": 7},
}
DIST = (120.0, 280.0)


def _ring_dx(x0, x1, ring):
    return (x1 - x0 + ring / 2) % ring - ring / 2


def blockers(pos, i, j, ring, thr=1.5):
    """Vehicles obstructing i-j, as wilabv2xsim.channel.count_blocking_vehicles counts them."""
    x, y = pos[:, 0], pos[:, 1]
    dx, dy = _ring_dx(x[i], x[j], ring), y[j] - y[i]
    seg2 = dx * dx + dy * dy
    seg = math.sqrt(seg2)
    out = []
    for k in range(len(x)):
        if k in (i, j):
            continue
        px, py = _ring_dx(x[i], x[k], ring), y[k] - y[i]
        proj = px * dx + py * dy
        if 1e-9 < proj < seg2 - 1e-9 and abs(px * dy - py * dx) < thr * seg:
            out.append(k)
    return out


def count_codirectional(s):
    """Wrap s.metrics.outcome to count, per distance bin of the metrics, the outcomes after the warm-up
    at receivers going the same way as the transmitter. Returns the (received, total) arrays."""
    met, direction = s.metrics, s.mobility.direction
    nb = len(met.prr_total)
    rx_co, tot_co = np.zeros(nb, dtype=np.int64), np.zeros(nb, dtype=np.int64)
    orig = met.outcome

    def outcome(source, generated_ns, receivers, distances, success, rx_time):
        if generated_ns >= met.warmup_ns and len(receivers):
            r, d = np.asarray(receivers), np.asarray(distances, dtype=float)
            bins = np.floor(d / met.bin_m * (1 + 1e-12)).astype(int)
            bins[d == met.max_distance_m] = nb - 1
            keep = (bins < nb) & (direction[r] == direction[source])
            ok = np.asarray(success, dtype=bool)
            np.add.at(tot_co, bins[keep], 1)
            np.add.at(rx_co, bins[keep & ok], 1)
        return orig(source, generated_ns, receivers, distances, success, rx_time)

    met.outcome = outcome
    return rx_co, tot_co


def pooled(met, co, lo_m, hi_m):
    """The PRR of the run over the bins [lo_m, hi_m): all pairs and pairs going the same way."""
    a, b = int(round(lo_m / met.bin_m)), int(round(hi_m / met.bin_m))
    rx_all, tot_all = met.prr_rx[a:b], met.prr_total[a:b]
    rx_co, tot_co = co[0][a:b], co[1][a:b]

    def part(r, t):
        return {"received": int(r.sum()), "total": int(t.sum()), "prr": round(float(r.sum() / t.sum()), 4)}

    return {"from_m": lo_m, "to_m": hi_m, "all": part(rx_all, tot_all), "codirectional": part(rx_co, tot_co),
            "bins": [{"from_m": round((a + k) * met.bin_m, 1),
                      "all": round(float(rx_all[k] / tot_all[k]), 4) if tot_all[k] else None,
                      "codirectional": round(float(rx_co[k] / tot_co[k]), 4) if tot_co[k] else None}
                     for k in range(b - a)],
            "prr_within_300m": round(float(met.prr_within(300)), 4)}


def no_blockage_run(lo_m, hi_m):
    """The same configuration and seed without the blockage loss: the PRR over the same bins."""
    from wilabv2xsim.config import load_config
    from wilabv2xsim.simulation import Simulation
    cfg = json.loads(json.dumps(CONFIG))
    cfg["channel"]["nlosv_db_per_vehicle"] = None
    s = Simulation(load_config(cfg))
    co = count_codirectional(s)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        s.run()
    out = pooled(s.metrics, co, lo_m, hi_m)
    out["change"] = {"channel.nlosv_db_per_vehicle": None}
    return out


def first_pass():
    """Outcomes of every co-directional pair 120-280 m apart; the pair with the longest loss run."""
    from wilabv2xsim.config import load_config
    from wilabv2xsim.simulation import Simulation
    s = Simulation(load_config(CONFIG))
    direction = s.mobility.direction
    seen: dict = {}
    orig = s.metrics.outcome

    def outcome(source, generated_ns, receivers, distances, success, rx_time):
        if generated_ns >= s.metrics.warmup_ns:
            for r, d, ok in zip(receivers, distances, success):
                if DIST[0] <= d <= DIST[1] and direction[r] == direction[source]:
                    seen.setdefault((int(source), int(r)), []).append(bool(ok))
        return orig(source, generated_ns, receivers, distances, success, rx_time)

    s.metrics.outcome = outcome
    s.run()
    best, score = None, -1
    for pair, oks in seen.items():
        if len(oks) < 180:                 # the pair stayed in range for most of the run
            continue
        prr = sum(oks) / len(oks)
        if not 0.55 <= prr <= 0.92:        # a link that works, mostly: every kind of loss shows
            continue
        run_ = longest = switches = 0
        for k, ok in enumerate(oks):
            run_ = 0 if ok else run_ + 1
            longest = max(longest, run_)
            switches += k > 0 and ok != oks[k - 1]
        sc = min(longest, 12) * switches
        if sc > score:
            best, score = pair, sc
    return best


def second_pass(tx, rx):
    from wilabv2xsim.config import load_config, to_dict
    from wilabv2xsim.nr import sidelink
    from wilabv2xsim.simulation import Simulation
    import wilabv2xsim
    cfg = load_config(CONFIG)
    s = Simulation(cfg)
    mob, ch, tech, met = s.mobility, s.channel, s.tech, s.metrics
    ring = mob.length
    vehicles = [{"x0": round(float(p[0]), 3), "y": round(float(p[1]), 2), "v": round(float(v), 4), "dir": int(d)}
                for p, v, d in zip(mob.positions, mob.speeds, mob.direction)]
    slot_ms = tech.slot_ns / 1e6
    tx_records, rx_own, packets = {}, [], []
    cur = {}
    co = count_codirectional(s)
    warm, extra, interference = [], {}, []
    noise_sub_dbm = 10 * math.log10(tech.noise_sub_mw)
    orig_slot_end, orig_receive, orig_outcome = tech._slot_end, tech._receive, met.outcome

    def slot_end(slot, txs):
        cur["txs"] = txs
        cur["slot"] = slot
        for node, _, a, ln in txs:
            if node == rx:
                rx_own.append({"t_ms": round(slot * slot_ms, 3), "start": int(a), "length": int(ln)})
        return orig_slot_end(slot, txs)

    def receive(node, slot, sinr, sci_ok, half_duplex, prx_dbm, start, length):
        if node == tx:
            ue = tech.ue[tx]
            noise = tech.noise_sub_mw * length
            p = 10 ** (prx_dbm[rx] / 10)
            thr_db = tech.phy.sinr_threshold_db(length)
            others = []
            for n2, _, a, ln in cur["txs"]:
                if n2 in (tx, rx) or a + ln <= start or start + length <= a:
                    continue
                g = ch.gain_db[n2, rx]
                p2 = tech.cfg.tx_power_dbm + tech.cfg.tx_gain_db + tech.cfg.rx_gain_db + g
                others.append({"id": int(n2), "dbm": round(float(p2), 1)})
                # the interferer seen from the transmitter (the channel is reciprocal): in the shared slot both
                # transmit; in the others, the SCI of one reaches the other with this SNR per subchannel
                p_tx = tech.cfg.tx_power_dbm + tech.cfg.tx_gain_db + tech.cfg.rx_gain_db + float(ch.gain_db[n2, tx])
                shared = min(a + ln, start + length) - max(a, start)
                extra.setdefault(ue.packet.pid, []).append({
                    "id": int(n2), "start": int(a), "length": int(ln), "shared": int(shared),
                    # what the receiver adds to the noise: the interferer's power on the shared subchannels, and on
                    # the first subchannel of the packet, which carries its SCI (None if not on it)
                    "dbm_shared": round(float(p2) + 10 * math.log10(shared / ln), 1),
                    "dbm_on_sci": round(float(p2) - 10 * math.log10(ln), 1) if a <= start < a + ln else None,
                    "d_rx_m": round(float(ch.distance_m[n2, rx]), 1),
                    "d_tx_m": round(float(ch.distance_m[n2, tx]), 1),
                    "between_tx": len(blockers(mob.positions, n2, tx, ring)),
                    "dbm_at_tx": round(p_tx, 1),
                    "sci_snr_at_tx_db": round(p_tx - 10 * math.log10(ln) - noise_sub_dbm, 1)})
            d = float(ch.distance_m[tx, rx])
            blk = blockers(mob.positions, tx, rx, ring)
            pl = float(ch.path_loss(np.array([d]))[0])
            tx_records[ue.packet.pid] = {
                "t_ms": round(slot * slot_ms, 3), "start": int(start), "length": int(length),
                "distance_m": round(d, 1), "path_loss_db": round(pl, 1),
                "nlosv_db": round(len(blk) * (ch.nlosv_db or 0), 1),
                "shadowing_db": round(float(ch.shadowing_db[tx, rx]), 1),
                "prx_dbm": round(float(prx_dbm[rx]), 1),
                "snr_db": round(10 * math.log10(p / noise), 2),
                "sinr_db": None if sinr[rx] <= 0 else round(10 * math.log10(float(sinr[rx])), 2),
                "thr_db": round(thr_db, 2), "sci": bool(sci_ok[rx]), "half_duplex": bool(half_duplex[rx]),
                "blockers": blk, "interferers": others,
                "tx_xy": [round(float(mob.positions[tx, 0]), 2), round(float(mob.positions[tx, 1]), 2)],
                "rx_xy": [round(float(mob.positions[rx, 0]), 2), round(float(mob.positions[rx, 1]), 2)],
            }
        return orig_receive(node, slot, sinr, sci_ok, half_duplex, prx_dbm, start, length)

    def outcome(source, generated_ns, receivers, distances, success, rx_time):
        if source == tx and generated_ns < met.warmup_ns:
            k = np.flatnonzero(np.asarray(receivers) == rx)
            ok = bool(success[k[0]]) if len(k) else False
            w = {"gen_ms": round(generated_ns / 1e6, 3), "received": ok}
            if ok:
                rt = rx_time[k[0]] if np.ndim(rx_time) else rx_time
                w["rx_ms"] = round(float(rt) / 1e6, 3)
            warm.append(w)
        if source == tx and generated_ns >= met.warmup_ns:
            idx = np.flatnonzero(np.asarray(receivers) == rx)
            pkt = tech.ue[tx].packet
            rec = tx_records.pop(pkt.pid, None) if pkt is not None and pkt.generated_ns == generated_ns else None
            ok = bool(success[idx[0]]) if len(idx) else None
            entry = {"gen_ms": round(generated_ns / 1e6, 3), "received": ok}
            if ok:
                rt = rx_time[idx[0]] if np.ndim(rx_time) else rx_time
                entry["rx_ms"] = round(float(rt) / 1e6, 3)
            if rec is None:
                entry["cause"] = "not sent"
            else:
                entry.update(rec)
                entry["cause"] = cause(entry)
                if pkt is not None and pkt.pid in extra:
                    interference.append({"packet": len(packets), "interferers": extra.pop(pkt.pid)})
            packets.append(entry)
        return orig_outcome(source, generated_ns, receivers, distances, success, rx_time)

    tech._slot_end, tech._receive, met.outcome = slot_end, receive, outcome
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = s.run()
    # the page puts a vehicle at x0 + dir v (k dt), k whole position updates, on the ring; tx_xy and rx_xy
    # of every packet let dev/checks.html verify it
    dt = cfg.simulation.position_update_s
    sent = [p["distance_m"] for p in packets if "distance_m" in p]
    lo_m = math.floor(min(sent) / met.bin_m) * met.bin_m
    hi_m = (math.floor(max(sent) / met.bin_m) + 1) * met.bin_m
    received_before = [w for w in warm if w["received"]]
    return {
        "meta": {"package": "wilabv2xsim", "version": wilabv2xsim.__version__, "generated": date.today().isoformat(),
                 "config": to_dict(cfg), "tx": int(tx), "rx": int(rx), "slot_ms": slot_ms,
                 "position_update_s": dt, "road_length_m": ring, "lane_width_m": 4.0,
                 "lanes_per_direction": 3, "prr_link": round(sum(p["received"] is True for p in packets) / max(1, len(packets)), 4),
                 "prr_run_300m": round(float(result.metrics.prr_within(300)), 4),
                 "noise_dbm_per_subchannel": round(noise_sub_dbm, 2),
                 "subchannel_mhz": round(tech.phy.sl_subchannel_size * tech.phy.prb_bandwidth_hz / 1e6, 3),
                 "min_sci_sinr_db": tech.cfg.min_sci_sinr_db,
                 "prr_run_link_bins": pooled(met, co, lo_m, hi_m),
                 "prr_run_link_bins_no_blockage": no_blockage_run(lo_m, hi_m),
                 "before_trace": {"packets": len(warm), "received": len(received_before),
                                  "last_received": received_before[-1] if received_before else None}},
        "vehicles": vehicles, "packets": packets, "rx_transmissions": rx_own, "interference": interference,
    }


def cause(p):
    if p["received"]:
        return "received"
    if p["half_duplex"]:
        return "half duplex"
    if p["snr_db"] < p["thr_db"]:
        return "vehicles in the way" if p["blockers"] else "too weak"
    return "interference"


def main():
    tx, rx = first_pass()
    print(f"link {tx} -> {rx}")
    trace = second_pass(tx, rx)
    OUT.write_text(json.dumps(trace) + "\n")
    causes = {}
    for p in trace["packets"]:
        causes[p["cause"]] = causes.get(p["cause"], 0) + 1
    print(f"{len(trace['packets'])} packets, causes {causes}, PRR of the link {trace['meta']['prr_link']}")


if __name__ == "__main__":
    main()
