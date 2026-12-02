#!/usr/bin/env python3
"""Generate the data files of the site (data/*.json) with the WiLabV2Xsim Python package.

    python generate/make_data.py                 # everything, in parallel
    python generate/make_data.py --only aloha    # one data set
    python generate/make_data.py --no-model      # leave the SB-SPS sensing model out of colocated.json

Run it with the version of the package the site describes (the latest
release); every file records that version, the configuration and the seeds,
so a number on the site can be reproduced with ``pip install wilabv2xsim==<version>``.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import warnings
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"


def _site_module():
    """assets/wilab_web.py, the bridge of the page "Try it": its presets() and NOT_ON_SITE are the site's list."""
    import sys
    if str(HERE.parent / "assets") not in sys.path:
        sys.path.insert(0, str(HERE.parent / "assets"))
    import wilab_web
    return wilab_web


# 97.5% quantile of Student's t, by degrees of freedom: every 95% interval over seeds on the site uses it
T975 = {1: 12.7062, 2: 4.3027, 3: 3.1824, 4: 2.7764, 5: 2.5706, 6: 2.4469, 7: 2.3646, 8: 2.3060, 9: 2.2622,
        10: 2.2281, 11: 2.2010, 12: 2.1788, 13: 2.1604, 14: 2.1448, 15: 2.1314, 16: 2.1199, 17: 2.1098,
        18: 2.1009, 19: 2.0930, 20: 2.0860, 21: 2.0796, 22: 2.0739, 23: 2.0687, 24: 2.0639, 25: 2.0595,
        26: 2.0555, 27: 2.0518, 28: 2.0484, 29: 2.0452, 30: 2.0423}


def t975(dof: int) -> float:
    """The 97.5% quantile of Student's t with ``dof`` degrees of freedom (NaN below 1).

    From the table up to 30; beyond, the Cornish-Fisher expansion around the normal quantile, within
    1e-4 of the exact value."""
    if dof < 1:
        return float("nan")
    if dof in T975:
        return T975[dof]
    z = 1.959964
    return z + (z ** 3 + z) / (4 * dof) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * dof ** 2)


def _seed_stats(values) -> dict:
    """Mean over the seeds, its standard error and the half-width of its 95% interval (Student t)."""
    v = np.asarray(values, dtype=float)
    se = float(v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 1 else float("nan")
    return {"mean": float(v.mean()), "se": se, "ci95": t975(len(v) - 1) * se}

# Co-located SB-SPS / SB-DS (lesson "Sharing the channel", page "Validation")
COLOCATED_SIM = {          # subchannels -> numbers of vehicles simulated
    1: (10, 20, 30, 40, 50, 60),
    2: (20, 40, 60, 80, 100, 120),
    5: (25, 50, 100, 150, 200),
}
COLOCATED_SEEDS = 6
COLOCATED_DURATION_S = 40.0
P_KEEP = (0.0, 0.4, 0.8)   # the curves and the simulated points: every button of the lab of lesson 1
CURVE_F = (1, 2, 5)


def _meta(**extra) -> dict:
    import wilabv2xsim
    return {"package": "wilabv2xsim", "version": wilabv2xsim.__version__,
            "generated": date.today().isoformat(), **extra}


def _colocated_run(job):
    n, f, sensing, p_keep, seed = job
    warnings.simplefilter("ignore")
    from wilabv2xsim.simulation import run
    from wilabv2xsim.validation.scenarios import sps_colocated_config
    r = run(sps_colocated_config(n, f, sensing=sensing, p_keep=p_keep, seed=seed,
                                 duration_s=COLOCATED_DURATION_S))
    return job, r.metrics.prr_within(10)


def colocated(with_model: bool, workers: int) -> dict:
    from wilabv2xsim.validation import sps_colocated as sc
    from wilabv2xsim.validation.scenarios import SPS_SLOTS, sps_colocated_config
    s = SPS_SLOTS
    curves = []
    for f in CURVE_F:
        m = s * f
        n_max = int(0.7 * m) if f > 1 else 70
        ns = sorted(set(np.linspace(2, n_max, 40).astype(int).tolist()))
        for p_keep in P_KEEP:
            row = {"subchannels": f, "p_keep": p_keep, "n": ns,
                   "exact": [round(sc.blind_prr(n, s, f), 6) for n in ns]}
            if with_model:
                row["model"] = [round(sc.sensing(n, s, f, p_keep=p_keep).prr, 6) for n in ns]
            curves.append(row)
    seeds = list(range(1, COLOCATED_SEEDS + 1))
    # the longest runs first, so that the pool ends together
    jobs = sorted(((n, f, sensing, p_keep, seed)
                   for f, ns in COLOCATED_SIM.items() for n in ns
                   for sensing in (False, True) for p_keep in P_KEEP for seed in seeds),
                  key=lambda j: -j[0] * j[1])
    results: dict = {}
    with ProcessPoolExecutor(workers) as ex:
        for (n, f, sensing, p_keep, seed), prr in ex.map(_colocated_run, jobs, chunksize=1):
            results.setdefault((n, f, sensing, p_keep), {})[seed] = prr
    points = []
    for (n, f, sensing, p_keep), by_seed in sorted(results.items()):
        st = _seed_stats([by_seed[k] for k in seeds])
        point = {"n": n, "subchannels": f, "sensing": sensing, "p_keep": p_keep,
                 "prr": round(st["mean"], 5), "se": round(st["se"], 5), "ci95": round(st["ci95"], 5),
                 "seeds": len(by_seed)}
        # the reference at this very N: exact without sensing, the model (if published) with it
        if not sensing:
            point["exact"] = round(sc.blind_prr(n, s, f), 6)
        elif with_model:
            point["model"] = round(sc.sensing(n, s, f, p_keep=p_keep).prr, 6)
        points.append(point)
    return {"meta": _meta(slots_per_period=s, seeds=COLOCATED_SEEDS, seed_list=seeds,
                          duration_s=COLOCATED_DURATION_S, interval="95%, Student t over the seeds",
                          config_function="wilabv2xsim.validation.scenarios.sps_colocated_config(n, subchannels, "
                                          "sensing=sensing, p_keep=p_keep, seed=seed, duration_s=duration_s)",
                          config=sps_colocated_config(40, 1, sensing=True, p_keep=0.0, seed=1,
                                                      duration_s=COLOCATED_DURATION_S),
                          model_included=with_model),
            "curves": curves, "simulation": points}


def aloha() -> dict:
    from wilabv2xsim.validation.scenarios import ALOHA_BASE, aloha_sweep
    t = aloha_sweep(n_nodes=(10, 25, 50, 100, 150, 200, 300, 400), seed=1, duration_s=20.0)
    rows = [{k: round(float(t[k][i]), 6) for k in t} for i in range(len(t["n_nodes"]))]
    return {"meta": _meta(seed=1, duration_s=20.0, config=ALOHA_BASE), "rows": rows}


def _inf(x):
    """An infinite threshold as JSON can carry it, the strings "inf" and "-inf" (as manifest.json of the package)."""
    return ("inf" if x > 0 else "-inf") if math.isinf(x) else x


def selection_vectors(n_cases: int = 160, seed: int = 1) -> dict:
    """Random inputs of the Mode 2 selection and what the Python function returns, for dev/checks.html."""
    from wilabv2xsim.nr.mode2 import Mode2Params, Sci, select_resources
    g = np.random.default_rng(seed)
    cases = []
    for _ in range(n_cases):
        per_ms = int(g.choice([1, 2]))
        now = 3000
        t1 = int(g.integers(1, 5))
        first = now - 1 + t1
        short = g.random() < 0.35               # short windows, where half duplex can exclude almost all
        last = first + int(g.integers(0, 6 if short else 200 * per_ms))
        f = int(g.integers(1, 11))
        length = int(g.integers(1, min(3, f) + 1))
        # own transmissions, some older than the sensing window, which exclude nothing
        own = set(int(x) for x in g.integers(now - 1300 * per_ms, now, size=int(g.integers(0, 13))))
        if short:                               # own slots whose 100 ms projection covers the window
            own |= {s - 100 * per_ms for s in range(first, last + 1) if g.random() < 0.9}
        own = sorted(own)
        sensed = []
        dense = not short and g.random() < 0.4   # many reservations inside the window: the threshold must rise
        if dense:
            last = first + int(g.integers(5, 40))
        for _ in range(int(g.integers(20, 90)) if dense else int(g.integers(0, 31))):
            start = int(g.integers(0, f))
            ln = int(g.integers(1, f - start + 1))
            if dense:
                sensed.append({"slot": int(g.integers(first, last + 1)) - 100 * per_ms, "start": start, "length": ln,
                               "rriSlots": 100 * per_ms, "rsrpDbm": round(float(g.uniform(-125, -60)), 1),
                               "reserved": []})
                continue
            # an SCI of the last 31 slots can announce a further resource in the window without a period
            slot = int(g.integers(now - 31, now)) if g.random() < 0.2 else int(g.integers(now - 1100 * per_ms, now))
            reserved = []
            if g.random() < 0.3:                # the next transmission of the packet, 1 to 31 slots later
                reserved = [[slot + int(g.integers(1, 32)), int(g.integers(0, f - ln + 1))]]
            sensed.append({"slot": slot, "start": start, "length": ln,
                           "rriSlots": int(g.choice([0, 20, 50, 100, 200, 500, 1000])) * per_ms,
                           "rsrpDbm": round(float(g.uniform(-128, -50)), 1), "reserved": reserved})
        u = g.random()                          # the two infinite values of SL-Thres-RSRP, now and then
        threshold = -math.inf if u < 0.08 else math.inf if u < 0.12 else float(g.choice(np.arange(-128, -88, 2)))
        params = {"t1Slots": t1, "slThresRsrpDbm": threshold,
                  "slTxPercentage": int(g.choice([20, 35, 50])),
                  "halfDuplexExclusion": bool(g.random() < 0.9),
                  "hdRriSlots": [p_ * per_ms for p_ in (50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000)],
                  "sensingSlots": 1100 * per_ms}
        rri = int(g.choice([0, 100])) * per_ms
        counter = int(g.integers(0, 16))
        mp = Mode2Params(t1_slots=t1, t2_slots=last - now + 1, sensing_slots=params["sensingSlots"],
                         sl_thres_rsrp_dbm=threshold, sl_tx_percentage=params["slTxPercentage"],
                         half_duplex_exclusion=params["halfDuplexExclusion"], hd_rri_slots=tuple(params["hdRriSlots"]))
        sel = select_resources(rng=np.random.default_rng(0), now_slot=now, first_slot=first, last_slot=last,
                               n_subchannels=f, length=length, n_tx=1, params=mp, own_tx_slots=own,
                               sensed=[(Sci(slot=r["slot"], start=r["start"], length=r["length"],
                                            rri_slots=r["rriSlots"], reserved=tuple(tuple(x) for x in r["reserved"])),
                                        r["rsrpDbm"]) for r in sensed],
                               rri_slots=rri, reselection_counter=counter)
        params["slThresRsrpDbm"] = _inf(threshold)
        cases.append({"input": {"nowSlot": now, "firstSlot": first, "lastSlot": last, "nSubchannels": f,
                                "length": length, "params": params, "ownTx": own, "sensed": sensed,
                                "rriSlots": rri, "reselectionCounter": counter},
                      "python": None if sel is None else {"candidates": sel.candidates, "survivors": sel.survivors,
                                                          "threshold": _inf(sel.threshold_dbm),
                                                          "undone": sel.half_duplex_undone}})
    return {"meta": _meta(cases=n_cases, seed=seed, infinite_thresholds='the strings "inf" and "-inf"'),
            "cases": cases}


# IEEE 802.11p (lesson "Listen before talking"): co-located vehicles, and a road with WINNER+ B1
P11_COLOCATED_N = (10, 50, 100, 150, 200, 250, 300)
P11_ROAD = {"n_nodes": 80, "spacing_m": 25.0}
P11_SEEDS = 4
P11_DURATION_S = 10.0


def _p11_config(n, spacing, path_loss, seed):
    return {
        "simulation": {"duration_s": P11_DURATION_S, "warmup_s": 1.0, "seed": seed},
        "scenario": {"type": "fixed", "n_nodes": n, "spacing_m": spacing},
        "traffic": {"interval": {"type": "periodic", "period_s": 0.1}, "size": {"type": "fixed", "bytes": 300}},
        "channel": {"path_loss": path_loss, "shadowing_std_db": 0},
        "technology": {"type": "ieee80211p", "mcs": 2},
    }


def _p11_run(job):
    kind, n, seed = job
    warnings.simplefilter("ignore")
    from wilabv2xsim.simulation import run
    if kind == "colocated":
        r = run(_p11_config(n, 0.0, {"model": "constant", "loss_db": 80}, seed))
        return job, r.metrics.prr_within(10), None, None
    r = run(_p11_config(P11_ROAD["n_nodes"], P11_ROAD["spacing_m"], {"model": "winner_b1"}, seed))
    return job, r.metrics.prr_within(1000), r.metrics.prr_rx.tolist(), r.metrics.prr_total.tolist()


def p11(workers: int) -> dict:
    jobs = [("colocated", n, s) for n in P11_COLOCATED_N for s in range(1, P11_SEEDS + 1)]
    jobs += [("road", P11_ROAD["n_nodes"], s) for s in range(1, P11_SEEDS + 1)]
    colo: dict = {}
    road_rx, road_tot, road_prr = None, None, {}
    with ProcessPoolExecutor(workers) as ex:
        for (kind, n, seed), prr, rx, tot in ex.map(_p11_run, jobs, chunksize=1):
            if kind == "colocated":
                colo.setdefault(n, {})[seed] = prr
            else:
                road_prr[seed] = prr
                rx, tot = np.array(rx), np.array(tot)
                road_rx = rx if road_rx is None else road_rx + rx
                road_tot = tot if road_tot is None else road_tot + tot
    points = []
    for n, by_seed in sorted(colo.items()):
        st = _seed_stats([by_seed[k] for k in sorted(by_seed)])
        points.append({"n": n, "prr": round(st["mean"], 5), "se": round(st["se"], 5),
                       "ci95": round(st["ci95"], 5), "seeds": len(by_seed)})
    # 10 m bins of the simulator, merged into 50 m bins
    k = 5
    nb = len(road_tot) // k
    rx50 = road_rx[: nb * k].reshape(nb, k).sum(1)
    tot50 = road_tot[: nb * k].reshape(nb, k).sum(1)
    road = [{"distance_m": (b + 0.5) * 50, "prr": round(float(rx50[b] / tot50[b]), 5) if tot50[b] else None,
             "total": int(tot50[b])} for b in range(nb)]
    road_st = _seed_stats([road_prr[k] for k in sorted(road_prr)])
    return {"meta": _meta(seeds=P11_SEEDS, seed_list=list(range(1, P11_SEEDS + 1)), duration_s=P11_DURATION_S,
                          bytes=300, mcs=2, interval="95%, Student t over the seeds",
                          colocated_config=_p11_config(10, 0.0, {"model": "constant", "loss_db": 80}, 1),
                          road_config=_p11_config(P11_ROAD["n_nodes"], P11_ROAD["spacing_m"], {"model": "winner_b1"}, 1)),
            "colocated": points, "road": road,
            "road_prr": {"prr": round(road_st["mean"], 5), "se": round(road_st["se"], 5),
                         "ci95": round(road_st["ci95"], 5)}}


TRY_REFERENCE = {        # small runs that dev/checks.html repeats in the browser, to be identical
    "nr_sbsps_highway": {"simulation.duration_s": 3},
    "ieee80211p_highway": {"simulation.duration_s": 2},
}


def try_reference() -> dict:
    """The same runs as the page "Try it in the browser", with ordinary Python, through assets/wilab_web.py."""
    wilab_web = _site_module()
    presets = {p["name"]: p["yaml"] for p in json.loads(wilab_web.presets())["presets"]}
    runs = []
    for name, over in TRY_REFERENCE.items():
        text = presets[name].replace("duration_s: 10", f"duration_s: {over['simulation.duration_s']}")
        r = json.loads(wilab_web.simulate(text))
        runs.append({"name": name, "yaml": text, "prr": r["prr"]["prr"],
                     "summary": {k: v for k, v in r["summary"].items() if k != "wallclock_s"}})
    return {"meta": _meta(), "runs": runs}


# Preset gallery (page "Preset gallery"): the presets of the package shown on the site (all but
# wilab_web.NOT_ON_SITE), as they ship, with ten seeds
GALLERY_SEEDS = tuple(range(1, 11))
DELAY_STEP_MS = 0.25       # grid of the delay CDF, a multiple of the 0.125 ms bins of the simulator
PAOI_STEP_MS = 5           # grid of the PAoI CCDF, a multiple of the 1 ms bins
PAOI_MIN_SAMPLES = 20      # the CCDF stops where fewer peaks than this, pooled over the seeds, lie beyond


def _gallery_run(job):
    name, seed = job
    warnings.simplefilter("ignore")
    from wilabv2xsim.simulation import run
    r = run(name, {"simulation.seed": seed})
    m = r.metrics
    return {"name": name, "seed": seed, "n": m.n,
            "prr_rx": m.prr_rx, "prr_total": m.prr_total, "bin_m": m.bin_m,
            "delay_hist": m.delay_hist, "delay_bin_ms": m.delay_bin_ms,
            "paoi_hist": m.paoi_hist, "paoi_bin_ms": m.paoi_bin_ms, "summary": m.summary(),
            "run_diagnostics": [d for d in r.diagnostics if d["code"].startswith("RUN_")]}


def _mean_ci(rows):
    """Mean over the seeds and the half-width of its 95% interval (Student t), per column; NaN-aware."""
    a = np.asarray(rows, dtype=float)
    k = np.sum(np.isfinite(a), axis=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        mean = np.nanmean(a, axis=0)
        sd = np.nanstd(a, axis=0, ddof=1)
    t = np.array([t975(int(x) - 1) for x in np.atleast_1d(k)])
    return mean, t.reshape(np.shape(mean)) * sd / np.sqrt(np.maximum(k, 1))


def _r(v, digits=5):
    return None if v is None or not np.isfinite(v) else round(float(v), digits)


def _gallery_preset(name, runs):
    import wilabv2xsim
    import yaml
    from wilabv2xsim.config import load_config, to_dict
    from wilabv2xsim.diagnostics import check_config
    from wilabv2xsim.validation import analytic
    text = (Path(wilabv2xsim.__file__).parent / "presets" / f"{name}.yaml").read_text()
    cfg = load_config(yaml.safe_load(text))
    runs = sorted(runs, key=lambda r: r["seed"])
    k = len(runs)
    out = {"name": name, "title": text.splitlines()[0].lstrip("# ").strip(), "yaml": text,
           "config": to_dict(cfg), "nodes": runs[0]["n"], "seeds": [r["seed"] for r in runs],
           "check": [{"code": d.code, "severity": d.severity, "message": d.message, "consequence": d.consequence,
                      "hint": d.hint} for d in check_config(cfg)]}
    # run diagnostics: the codes raised in any seed, with the text of the first seed that raised each
    seen: dict = {}
    for r in runs:
        for d in r["run_diagnostics"]:
            e = seen.setdefault(d["code"], {"code": d["code"], "severity": d["severity"], "message": d["message"],
                                            "consequence": d.get("consequence", ""), "hint": d.get("hint", ""),
                                            "seed": r["seed"], "runs": 0})
            e["runs"] += 1
    out["run"] = list(seen.values())

    # PRR by distance, per seed then mean and interval
    bin_m = runs[0]["bin_m"]
    tot = np.array([r["prr_total"] for r in runs], dtype=float)
    with np.errstate(invalid="ignore", divide="ignore"):
        prr = np.array([r["prr_rx"] for r in runs], dtype=float) / tot
    prr[tot == 0] = np.nan
    colocated = cfg.scenario.type == "fixed" and not np.any(tot[:, 1:])
    mean, half = _mean_ci(prr)
    if not colocated:
        keep = np.all(tot > 0, axis=0)
        out["prr"] = {"bin_m": bin_m, "distance_m": [round((b + 0.5) * bin_m, 3) for b in np.flatnonzero(keep)],
                      "mean": [_r(v) for v in mean[keep]], "ci95": [_r(v) for v in half[keep]]}

    def at(d_m):            # the bin [d - bin, d)
        b = int(round(d_m / bin_m)) - 1
        return {"from_m": b * bin_m, "to_m": (b + 1) * bin_m, "mean": _r(mean[b]), "ci95": _r(half[b])}

    stats = {}
    if colocated:
        stats["prr_colocated"] = {"mean": _r(mean[0]), "ci95": _r(half[0])}
        tc = cfg.technology
        # W of the closed form: the slots of a period (a vehicle transmits once per period, so on the average
        # over the instants of generation it is in a given slot with probability 1/W; the window has W - 1)
        w = round(cfg.traffic.interval.period_s * 1000 * tc.scs_khz / 15)
        stats["prr_colocated"]["closed_form"] = _r(analytic.sbds_pair_prr(runs[0]["n"], w, 1))
        stats["prr_colocated"]["period_slots"] = w
    else:
        stats["prr_100"], stats["prr_300"] = at(100), at(300)

    # delay of the received packets: CDF P(delay < x) on a grid, per seed
    dbin = runs[0]["delay_bin_ms"]
    dh = np.array([r["delay_hist"] for r in runs], dtype=float)
    step = int(round(DELAY_STEP_MS / dbin))
    last = int(np.max(np.flatnonzero(dh.sum(0)))) + 1
    idx = np.arange(0, last + step, step)
    cdf = np.cumsum(dh, axis=1) / dh.sum(1, keepdims=True)
    cdf = np.concatenate([np.zeros((k, 1)), cdf], axis=1)[:, np.minimum(idx, dh.shape[1])]
    dm, dci = _mean_ci(cdf)
    out["delay"] = {"x_ms": [round(i * dbin, 4) for i in idx], "mean": [_r(v) for v in dm], "ci95": [_r(v) for v in dci]}
    centres = (np.arange(dh.shape[1]) + 0.5) * dbin
    stats["delay_mean_ms"] = dict(zip(("mean", "ci95"), (_r(v, 3) for v in _mean_ci((dh @ centres) / dh.sum(1)))))

    # peak age of information: CCDF P(PAoI >= x) on a grid, per seed
    pbin = runs[0]["paoi_bin_ms"]
    ph = np.array([r["paoi_hist"] for r in runs], dtype=float)
    above = ph[:, ::-1].cumsum(axis=1)[:, ::-1]                    # peaks in bins >= b
    pooled = above.sum(0)
    step = int(round(PAOI_STEP_MS / pbin))
    stop = int(np.max(np.flatnonzero(pooled >= PAOI_MIN_SAMPLES)))
    idx = np.arange(0, stop + 1, step)
    ccdf = above[:, idx] / ph.sum(1, keepdims=True)
    pm, pci = _mean_ci(ccdf)
    out["paoi"] = {"max_distance_m": cfg.metrics.paoi_max_distance_m, "x_ms": [round(i * pbin, 3) for i in idx],
                   "mean": [float(f"{v:.4g}") for v in pm], "ci95": [float(f"{v:.3g}") for v in pci]}
    stats["paoi_mean_ms"] = dict(zip(("mean", "ci95"), (_r(v, 2) for v in
                                                         _mean_ci([r["summary"]["paoi_mean_ms"] for r in runs]))))
    gen = np.array([r["summary"]["generated"] for r in runs], dtype=float)
    stats["not_sent"] = dict(zip(("mean", "ci95"), (_r(v) for v in
                                                    _mean_ci([r["summary"]["dropped_before_tx"] for r in runs] / gen))))
    out["stats"] = stats
    return out


def gallery(workers: int) -> dict:
    import wilabv2xsim
    hidden = _site_module().NOT_ON_SITE
    names = sorted(p.stem for p in (Path(wilabv2xsim.__file__).parent / "presets").glob("*.yaml")
                   if p.stem not in hidden)
    jobs = [(n, s) for n in names for s in GALLERY_SEEDS]
    by: dict = {}
    with ProcessPoolExecutor(workers) as ex:
        for r in ex.map(_gallery_run, jobs, chunksize=1):
            by.setdefault(r["name"], []).append(r)
    return {"meta": _meta(seeds=list(GALLERY_SEEDS), interval="95%, Student t over the seeds",
                          delay_step_ms=DELAY_STEP_MS, paoi_step_ms=PAOI_STEP_MS, paoi_min_samples=PAOI_MIN_SAMPLES),
            "presets": [_gallery_preset(n, by[n]) for n in names]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", choices=["colocated", "aloha", "selection", "p11", "try", "gallery"])
    ap.add_argument("--no-model", action="store_true", help="leave the SB-SPS sensing model out")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    args = ap.parse_args()
    DATA.mkdir(exist_ok=True)
    warnings.simplefilter("ignore")
    if args.only in (None, "aloha"):
        (DATA / "aloha.json").write_text(json.dumps(aloha(), indent=1) + "\n")
        print("data/aloha.json")
    if args.only in (None, "selection"):
        (DATA / "selection_vectors.json").write_text(json.dumps(selection_vectors(), allow_nan=False) + "\n")
        print("data/selection_vectors.json")
    if args.only in (None, "p11"):
        (DATA / "p11.json").write_text(json.dumps(p11(args.workers), indent=1) + "\n")
        print("data/p11.json")
    if args.only in (None, "try"):
        (DATA / "try_reference.json").write_text(json.dumps(try_reference()) + "\n")
        print("data/try_reference.json")
    if args.only in (None, "gallery"):
        (DATA / "presets.json").write_text(json.dumps(gallery(args.workers), allow_nan=False) + "\n")
        print("data/presets.json")
    if args.only in (None, "colocated"):
        (DATA / "colocated.json").write_text(json.dumps(colocated(not args.no_model, args.workers), indent=1) + "\n")
        print("data/colocated.json")


if __name__ == "__main__":
    main()
