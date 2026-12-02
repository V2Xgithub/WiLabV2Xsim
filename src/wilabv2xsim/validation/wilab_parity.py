"""Compare the Python version with a PRR file of the MATLAB version (``packet_reception_ratio_*.xls``).

WiLab writes one row per 10 m bin: ``distance Ncorrect Nerror Nblocked Ntot PRR``
(plus optional columns). The Python version runs the matching preset over several
seeds; for each bin the mean PRR, its spread over seeds and the WiLab value
are reported, and the bin is flagged when the gap exceeds three combined
standard errors.

    python -m wilabv2xsim.validation.wilab_parity WILAB_FILE PRESET [--seeds 5]
"""

from __future__ import annotations

import argparse
import sys

import numpy as np

from ..simulation import run


def read_wilab_prr(path: str) -> dict[str, np.ndarray]:
    data = np.loadtxt(path, ndmin=2)
    return {"distance_m": data[:, 0], "correct": data[:, 1], "total": data[:, 4], "prr": data[:, 5]}


def compare(wilab_file: str, preset: str, seeds=(1, 2, 3, 4, 5), max_distance_m: float = 600.0):
    ref = read_wilab_prr(wilab_file)
    curves = []
    for s in seeds:
        r = run(preset, {"simulation.seed": s})
        curves.append(r.metrics.prr_table()["prr"])
    sims = np.array(curves)
    mean = np.nanmean(sims, axis=0)
    se = np.nanstd(sims, axis=0, ddof=1) / np.sqrt(len(seeds))
    rows = []
    bin_m = 10.0
    for d, tot, p in zip(ref["distance_m"], ref["total"], ref["prr"]):
        if d > max_distance_m:
            break
        k = int(round(d / bin_m)) - 1   # WiLab bins are labelled by their upper edge
        if not 0 <= k < len(mean):
            continue
        se_ref = np.sqrt(max(p * (1 - p), 1e-12) / max(tot, 1)) * 1.5  # correlated outcomes
        gap = mean[k] - p
        rows.append((d, p, mean[k], se[k], gap, abs(gap) > 3 * np.hypot(se[k], se_ref)))
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wilab_file")
    ap.add_argument("preset")
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--max-distance", type=float, default=600.0)
    a = ap.parse_args(argv)
    rows = compare(a.wilab_file, a.preset, tuple(range(1, a.seeds + 1)), a.max_distance)
    print(f"{'d [m]':>6} {'MATLAB':>7} {'Python':>7} {'+-se':>6} {'gap':>7}")
    for d, p, m, s, g, flag in rows:
        print(f"{d:6.0f} {p:7.4f} {m:7.4f} {s:6.4f} {g:+7.4f} {'<-- outside 3 se' if flag else ''}")
    bad = sum(r[-1] for r in rows)
    print(f"{bad} of {len(rows)} bins outside 3 combined standard errors")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
