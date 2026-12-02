# Getting started

## Install

The Python version of WiLabV2Xsim needs Python 3.11 or later. It depends on numpy, pydantic 2 and
PyYAML, which `pip` installs.

```bash
pip install wilabv2xsim          # the latest release, from PyPI
```

That is enough to run the simulator. To change the code or run its tests,
install it from a clone instead:

```bash
git clone https://github.com/V2Xgithub/WiLabV2Xsim.git
cd WiLabV2Xsim
python3 -m venv .venv            # a virtual environment for the simulator
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"          # the simulator, plus pytest, scipy and matplotlib
```

From a clone, `pytest` checks the installation (a few minutes).

## A first run

A **preset** is a ready-made configuration. Listing them is also a quick
check of the installation:

```bash
wilabv2xsim presets
```

```text
ieee80211p_highway           IEEE 802.11p (10 MHz, MCS 2) on a 3GPP highway, periodic 300-byte packets
nr_sbds_highway              NR sidelink SB-DS on a 3GPP highway, aperiodic traffic with variable size 200..1000 B (TR 37.885 style)
nr_sbsps_highway             NR sidelink SB-SPS on a 3GPP highway (2 km ring, 3+3 lanes), periodic 300-byte packets
validation_aloha             Validation: SB-DS, one transmission, co-located fixed nodes, one subchannel = slotted ALOHA
wilab_benchmark_ds           MATLAB regression scenario (benchmark_test_runner): sb_ds, 450 B every 100 ms, 400 vehicles on 8 km
wilab_benchmark_sps          MATLAB regression scenario (benchmark_test_runner): sb_sps, 450 B every 100 ms, 400 vehicles on 8 km
```

Run one, shortened to 4 simulated seconds:

```bash
wilabv2xsim run nr_sbsps_highway --set simulation.duration_s=4
```

```text
generated: 7006
outcomes: 6903
transmissions: 6903
dropped_before_tx: 0
...
paoi_mean_ms: 154.6548362184328
paoi_samples: 168432
wallclock_s: 2.215
events: 23880
PRR at   50 m: 0.9798
PRR at  100 m: 0.9514
PRR at  200 m: 0.8223
PRR at  300 m: 0.6815
PRR at  500 m: 0.5169
results: results/20261130-185626-s1-627ec28a
```

200 vehicles on a 2 km ring road send a 300-byte packet every 100 ms with NR
sidelink SB-SPS. The first lines are counters (what each one means:
[Results](Results#the-summary)); then the PRR, the share of the receivers at
that distance that decoded the packet ("at 300 m" means between 290 and
300 m). The PRR, the PAoI and the delay leave out the packets generated during
the first second (the warm-up, `simulation.warmup_s`); the counters include
them.

The folder `results/<run>/` holds the effective configuration, a manifest
and three CSV files: [Results](Results) describes them.

## Change a parameter

Any parameter can be changed with `--set path=value`; the paths are those of
the [Parameter reference](Parameter-reference):

```bash
wilabv2xsim run nr_sbsps_highway --set technology.mcs=12 --set scenario.density_per_km=50
```

For more than a couple of changes, write a YAML file. It only needs what
differs from the defaults:

```yaml
# my_study.yaml
simulation: {duration_s: 20, seed: 3}
scenario: {density_per_km: 50}
technology:
  scheduling: sb_ds
  mcs: 12
```

```bash
wilabv2xsim config my_study.yaml     # every parameter, with the defaults filled in
wilabv2xsim run my_study.yaml
```

A misspelled parameter is an error, with a suggestion (`technology.mcss`:
"Did you mean technology.mcs?"). Settings that run but are probably not what
you meant produce a warning; see [Configuration](Configuration#errors-and-warnings).

## From Python

```python
import wilabv2xsim.simulation as sim

result = sim.run("nr_sbsps_highway", {"simulation.duration_s": 4, "technology.mcs": 12})
prr = result.prr()                  # numpy arrays: distance_m, received, total, prr
print(result.summary()["paoi_mean_ms"])
```

`run` accepts a preset name, a YAML path, a dict or a configuration object,
and the same overrides as `--set`. By default it writes no folder; pass
`write=True` to get one. A sweep:

```python
import numpy as np
import wilabv2xsim.simulation as sim

base = sim.load_config("nr_sbsps_highway", {"simulation.duration_s": 5})
for rho in (25, 50, 100):
    r = sim.run(base, {"scenario.density_per_km": rho})
    p = r.prr()
    k = np.searchsorted(p["distance_m"], 295)     # the bin [290, 300) m, "PRR at 300 m" above
    print(rho, round(float(p["prr"][k]), 3))
```

More in [Command line and Python](Command-line-and-Python).

## Next

- [Configuration](Configuration): how a configuration is built and checked.
- [NR sidelink Mode 2](NR-Mode-2): the selection window, SB-SPS and SB-DS,
  the SCI. Read [Selection window](NR-Mode-2-Selection-window) before changing
  `technology.t2_ms` or the traffic.
- [Validation](Validation): how many seeds you need for a confidence interval.

## How to cite

If you use WiLabV2Xsim in published work, cite the paper below and name the
version and the implementation you used, for example "WiLabV2Xsim 7.0
(Python)" (`CITATION.cff` in the repository; GitHub shows it under "Cite
this repository"):

> V. Todisco, S. Bartoletti, C. Campolo, A. Molinaro, A. O. Berthet and
> A. Bazzi, "Performance Analysis of Sidelink 5G-V2X Mode 2 Through an
> Open-Source Simulator," *IEEE Access*, vol. 9, pp. 145648–145661, 2021,
> doi: [10.1109/ACCESS.2021.3121151](https://doi.org/10.1109/ACCESS.2021.3121151).
