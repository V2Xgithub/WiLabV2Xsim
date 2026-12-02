"""Ready-made validation campaigns, usable from Python or ``wilabv2xsim validate``.

Each campaign runs the simulator in the conditions of a closed-form result
(:mod:`wilabv2xsim.validation.analytic`) and returns a table with simulated
and theoretical values side by side.
"""

from __future__ import annotations

import numpy as np

from ..simulation import run
from . import analytic

ALOHA_BASE = {
    "simulation": {"duration_s": 20.0, "warmup_s": 1.0, "seed": 1},
    "scenario": {"type": "fixed", "n_nodes": 50},
    "traffic": {"interval": {"type": "periodic", "period_s": 0.1}, "size": {"type": "fixed", "bytes": 300}},
    "channel": {"path_loss": {"model": "constant", "loss_db": 80}, "shadowing_std_db": 0},
    "technology": {"type": "nr_sidelink", "scheduling": "sb_ds", "mcs": 7, "sl_subchannel_size": 50,
                   "t2_ms": 100},
}


# 97.5% quantiles of Student's t for 1..30 degrees of freedom: the half-width of a 95% interval
# estimated from the spread of a few seeds (1.96 would be 17% too narrow with 8 seeds)
_T975 = (12.7062, 4.3027, 3.1824, 2.7764, 2.5706, 2.4469, 2.3646, 2.3060, 2.2622, 2.2281,
         2.2010, 2.1788, 2.1604, 2.1448, 2.1314, 2.1199, 2.1098, 2.1009, 2.0930, 2.0860,
         2.0796, 2.0739, 2.0687, 2.0639, 2.0595, 2.0555, 2.0518, 2.0484, 2.0452, 2.0423)


def _t975(df: int) -> float:
    """97.5% quantile of Student's t with ``df`` degrees of freedom (Cornish-Fisher beyond 30)."""
    if df <= len(_T975):
        return _T975[df - 1]
    z = 1.959964
    return z + (z**3 + z) / (4 * df) + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * df**2)


def aloha_sweep(n_nodes=(10, 25, 50, 100, 150, 200, 300, 400), *, seed: int = 1,
                duration_s: float = 20.0) -> dict[str, np.ndarray]:
    """SB-DS, one transmission, co-located fixed nodes, one subchannel: slotted ALOHA.

    Returns the offered load G = N / W, the simulated and theoretical PRR
    and throughput per resource, and the 95% confidence half-width of the
    simulated PRR (exact standard error, see
    :func:`~wilabv2xsim.validation.analytic.sbds_prr_standard_error`).
    """
    w = 200  # slots per 100 ms at 30 kHz
    rows = []
    for n in n_nodes:
        r = run(ALOHA_BASE, {"scenario.n_nodes": n, "simulation.seed": seed,
                             "simulation.duration_s": duration_s})
        prr = r.metrics.prr_within(10)
        periods = r.metrics.prr_total[:1].sum() / (n - 1) / n
        ci = 1.96 * analytic.sbds_prr_standard_error(n, w, periods)
        rows.append((n, n / w, prr, analytic.sbds_pair_prr(n, w, 1), ci,
                     n / w * prr, analytic.sbds_throughput_per_resource(n, w, 1),
                     float(analytic.aloha_throughput(n / w))))
    cols = ["n_nodes", "load_G", "prr_sim", "prr_theory", "prr_ci95", "throughput_sim",
            "throughput_theory", "throughput_G_exp_minus_G"]
    arr = np.array(rows, dtype=float)
    return {c: arr[:, i] for i, c in enumerate(cols)}


# SB-SPS, co-located nodes: 10 MHz at 15 kHz (100 slots per 100 ms), packets of 100 bytes on one
# subchannel at MCS 12 (threshold about 11.6 dB, so any overlap is lost, SCI included). Sensing:
# the RSRP of every SCI (about -79 dBm per resource element) is above the -110 dBm threshold, so
# every decoded reservation is excluded; without it the threshold is +inf (SL-Thres-RSRP index 66
# of TS 38.331), and nothing is excluded.
SPS_SLOTS = 100
SPS_SUBCHANNEL_PRBS = {1: 50, 2: 25, 5: 10}


def sps_colocated_config(n_nodes: int, subchannels: int = 1, *, sensing: bool = True, p_keep: float = 0.0,
                         seed: int = 1, duration_s: float = 30.0, warmup_s: float = 2.0,
                         start_window_s: float = 1.0) -> dict:
    """Configuration of the co-located SB-SPS scenario of :mod:`~wilabv2xsim.validation.sps_colocated`."""
    if subchannels not in SPS_SUBCHANNEL_PRBS:
        raise ValueError(f"subchannels must be one of {sorted(SPS_SUBCHANNEL_PRBS)}")
    return {
        "simulation": {"duration_s": duration_s, "warmup_s": warmup_s, "seed": seed},
        "scenario": {"type": "fixed", "n_nodes": n_nodes},
        "traffic": {"interval": {"type": "periodic", "period_s": 0.1}, "size": {"type": "fixed", "bytes": 100},
                    "start_window_s": start_window_s},
        "channel": {"path_loss": {"model": "constant", "loss_db": 80}, "shadowing_std_db": 0},
        "technology": {"type": "nr_sidelink", "scheduling": "sb_sps", "bandwidth_mhz": 10, "scs_khz": 15,
                       "sl_subchannel_size": SPS_SUBCHANNEL_PRBS[subchannels], "mcs": 12, "t2_ms": 100,
                       "sl_prob_resource_keep": p_keep,
                       "sl_thres_rsrp_dbm": -110.0 if sensing else float("inf")},
    }


def sps_frozen_config(n_nodes: int, subchannels: int = 1, *, seed: int = 1) -> dict:
    """Sensing, every first packet in the same slot, resources never left (``sl_prob_resource_keep`` 1).

    The scenario of :func:`~wilabv2xsim.validation.sps_colocated.frozen_prr_mean`. Only the
    17th period is measured: by then every node has kept its resource at least once (the
    first counter is at most 15), so the run also checks that nothing changes afterwards.
    """
    return sps_colocated_config(n_nodes, subchannels, sensing=True, p_keep=1.0, seed=seed,
                                duration_s=1.7, warmup_s=1.6, start_window_s=0.001)


def sps_fixed_counter_config(n_nodes: int, subchannels: int = 1, *, counter: int = 15, cycles: int = 100,
                             seed: int = 1) -> dict:
    """Sensing, every first packet in the same slot, a constant reselection counter, no resource kept.

    The scenario in which every node selects again in the same slot, every ``counter`` periods:
    :func:`~wilabv2xsim.validation.sps_colocated.frozen_prr_mean` then holds for each cycle, and
    the cycles are independent. The half-duplex exclusion is off, so that a node does not avoid
    the slot it has just left. The run holds ``cycles`` whole cycles: it ends half a slot after
    the last one, before any transmission of the next.
    """
    cfg = sps_colocated_config(n_nodes, subchannels, sensing=True, p_keep=0.0, seed=seed,
                               duration_s=cycles * counter * 0.1 + 0.0005, warmup_s=0.0, start_window_s=0.001)
    cfg["technology"].update(reselection_counter=[counter, counter], half_duplex_exclusion=False)
    return cfg


def sps_two_node_config(p_keep: float, window_slots: int, *, periods: int, seed: int = 1,
                        n_nodes: int = 2) -> dict:
    """Two simultaneous nodes (or ``n_nodes``), the counter always 1, a window of ``window_slots`` slots.

    The scenario of :func:`~wilabv2xsim.validation.sps_colocated.two_node_chain` and, with three
    nodes, of ``three_node_chain``: sensing, no half-duplex exclusion, T1 of one slot and T2 of
    ``window_slots`` slots (1 ms each). The run holds ``periods`` whole periods, from the first
    selection.
    """
    cfg = sps_colocated_config(n_nodes, 1, sensing=True, p_keep=p_keep, seed=seed,
                               duration_s=periods * 0.1 + 0.0005, warmup_s=0.0, start_window_s=0.001)
    cfg["technology"].update(reselection_counter=[1, 1], half_duplex_exclusion=False,
                             t1_ms=1, t2_ms=window_slots)
    return cfg


def sps_colocated_sweep(n_nodes: int = 40, subchannels=(1, 2), *, seeds: int = 8,
                        duration_s: float = 50.0) -> dict[str, np.ndarray]:
    """SB-SPS with co-located nodes against the exact results of :mod:`~wilabv2xsim.validation.sps_colocated`.

    Two notable cases for each number of subchannels. ``frozen`` 0: no sensing
    (threshold at -2 dBm), ``seeds`` runs of ``duration_s``; SB-SPS losses come
    in bursts, so the 95% half-width comes from the spread of the seeds
    (Student t with ``seeds`` - 1 degrees of freedom).
    ``frozen`` 1: sensing, simultaneous first selections never changed;
    25 short runs per seed, each one a single random assignment, and the
    half-width comes from the exact variance of the PRR of a run.
    """
    from . import sps_colocated as sc
    rows = []
    for f in subchannels:
        prr = np.array([run(sps_colocated_config(n_nodes, f, sensing=False, seed=seed,
                                                 duration_s=duration_s)).metrics.prr_within(10)
                        for seed in range(1, seeds + 1)])
        ci = _t975(seeds - 1) * prr.std(ddof=1) / np.sqrt(seeds) if seeds > 1 else float("nan")
        rows.append((n_nodes, f, 0.0, prr.mean(), ci, sc.blind_prr(n_nodes, SPS_SLOTS, f)))
        runs = 25 * seeds
        prr = np.array([run(sps_frozen_config(n_nodes, f, seed=seed)).metrics.prr_within(10)
                        for seed in range(1, runs + 1)])
        ci = 1.96 * np.sqrt(sc.frozen_prr_variance(n_nodes, SPS_SLOTS, f) / runs)
        rows.append((n_nodes, f, 1.0, prr.mean(), ci, sc.frozen_prr_mean(n_nodes, SPS_SLOTS, f)))
    cols = ["n_nodes", "subchannels", "frozen", "prr_sim", "prr_ci95", "prr_exact"]
    arr = np.array(rows, dtype=float)
    return {c: arr[:, i] for i, c in enumerate(cols)}
