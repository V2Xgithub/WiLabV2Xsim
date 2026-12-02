"""The outputs of every preset, fixed bit for bit: results change only on purpose.

Each preset runs for a short time with its own seed, and the integer outcomes of
the run (PRR counts per distance bin, PAoI and delay histograms, counters,
diagnostic codes) are hashed. A change of code that is meant to leave the
results as they are (a refactoring, a new contract, a speed-up) must keep every
digest. A change that alters results on purpose updates the digests and says so
in CHANGELOG.md:

    python tests/test_golden.py          # rewrites tests/golden_outputs.json

Only integers are hashed: the random streams are the same on every platform,
while sums of floating-point numbers can differ in the last bit between CPUs and
BLAS libraries. A digest that differs on one platform only points to such a
difference reaching a decision, not to a change of the model.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import warnings

import pytest

from wilabv2xsim.simulation import run

GOLDEN = Path(__file__).with_name("golden_outputs.json")
PRESETS = ("ieee80211p_highway", "nr_sbds_highway", "nr_sbsps_highway", "validation_aloha",
           "wilab_benchmark_ds", "wilab_benchmark_sps")
SHORT = {"simulation.duration_s": 2, "simulation.warmup_s": 0.5}


def outcome(preset: str) -> dict:
    """Integer outcomes of a short run of ``preset``."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        result = run(preset, SHORT)
    m = result.metrics
    return {
        "prr_received": m.prr_rx.tolist(),
        "prr_total": m.prr_total.tolist(),
        "paoi_histogram": m.paoi_hist.tolist(),
        "delay_histogram": m.delay_hist.tolist(),
        "counters": {k: int(v) for k, v in sorted(m.counters.items())},
        "diagnostics": sorted(d["code"] for d in result.diagnostics),
    }


def digest(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def summary(data: dict) -> dict:
    """A few readable numbers next to the digest, to see at a glance what moved."""
    c = data["counters"]
    return {"generated": c.get("generated", 0), "transmissions": c.get("transmissions", 0),
            "received": sum(data["prr_received"]), "intended": sum(data["prr_total"]),
            "paoi_samples": sum(data["paoi_histogram"])}


@pytest.mark.parametrize("preset", PRESETS)
def test_outputs_unchanged(preset):
    expected = json.loads(GOLDEN.read_text())[preset]
    data = outcome(preset)
    assert digest(data) == expected["digest"], (
        f"{preset}: the outputs changed ({summary(data)}, recorded {expected['summary']}). "
        "If the change is meant, run `python tests/test_golden.py` and say so in CHANGELOG.md.")


if __name__ == "__main__":
    golden = {}
    for name in PRESETS:
        data = outcome(name)
        golden[name] = {"digest": digest(data), "summary": summary(data)}
        print(name, golden[name]["summary"])
    GOLDEN.write_text(json.dumps(golden, indent=2) + "\n")
    print(f"written {GOLDEN}")
