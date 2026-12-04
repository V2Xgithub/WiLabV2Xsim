# WiLabV2Xsim

WiLabV2Xsim is an open-source system-level simulator of V2X networks:
IEEE 802.11p/ITS-G5 and 5G NR sidelink Mode 2, with sensing-based
semi-persistent (SB-SPS) and dynamic (SB-DS) scheduling, variable packet
sizes and analytical validation. It is the successor of LTEV2Vsim.

This branch holds its **Python version**, the official one from release
7.0. The original **MATLAB version** is on the branch
[`Matlab-version`](https://github.com/V2Xgithub/WiLabV2Xsim/tree/Matlab-version)
and is kept for parity and backward compatibility as long as it is useful.
The Python version is a reimplementation, not a wrapper: it neither calls
nor needs MATLAB. Porting the models found problems, now corrected, and points where
the MATLAB code departed from the 3GPP and IEEE specifications, now aligned
with them. The changes are listed in the
[changelog](https://github.com/V2Xgithub/WiLabV2Xsim/blob/Python-version/CHANGELOG.md);
the wiki page
[Versions and porting](https://github.com/V2Xgithub/WiLabV2Xsim/wiki/Versions-and-porting)
explains how the two versions relate.

> **Status: 7.0 beta.** The models listed below are implemented and tested;
> the interfaces may still change before 7.0. The package, the import and the
> command are all `wilabv2xsim`.

## Install

Python 3.11 or later.

```bash
pip install wilabv2xsim          # the latest release, from PyPI
pip install -e ".[dev]"         # from a clone, with pytest, scipy and matplotlib
```

## Run

```bash
wilabv2xsim presets                                    # ready-made configurations
wilabv2xsim run nr_sbsps_highway                       # run one, write results/<run_id>/
wilabv2xsim run nr_sbsps_highway --set technology.mcs=12 --set simulation.seed=3
wilabv2xsim config nr_sbds_highway                     # every parameter with its value
wilabv2xsim check nr_sbds_highway                      # errors, warnings and info as JSON, without running
wilabv2xsim validate aloha                             # SB-DS against slotted ALOHA
wilabv2xsim schema                                     # JSON Schema of a configuration, for tools and agents
```

From Python:

```python
import wilabv2xsim.simulation as sim

result = sim.run("nr_sbds_highway", overrides={"traffic.size.max_bytes": 600})
print(result.summary())
prr = result.prr()          # dict of numpy arrays: distance_m, prr, received, total
```

A configuration is one YAML file; anything you do not write keeps its
default. Unknown or misspelled parameters are errors, with the closest valid
names. The full list of parameters, with types, ranges and descriptions, is
[`src/wilabv2xsim/config.py`](https://github.com/V2Xgithub/WiLabV2Xsim/blob/Python-version/src/wilabv2xsim/config.py),
and the
[parameter reference](https://github.com/V2Xgithub/WiLabV2Xsim/wiki/Parameter-reference)
of the wiki.

Every run from the command line writes a folder with the effective
configuration (`config.yaml`), a manifest (`manifest.json`: version, seed,
configuration digest, diagnostics) and one CSV per metric; from Python, pass
`write=True`. Settings that are legal but probably
not what you meant (a selection window longer than the generation interval,
a reservation period outside the pool of ETSI EN 303 798, a warm-up as long
as the run) do not stop the run: they produce warnings with a code, a
consequence and a hint, in the terminal and in the manifest. `--strict` turns them into errors.

## Documentation

The [wiki](https://github.com/V2Xgithub/WiLabV2Xsim/wiki) explains how to
configure and run WiLabV2Xsim, what each model does and why, how to read the
results and how far to trust them, with examples. Its pages, except the
five under **MATLAB version**, are written in
[`docs/wiki/`](https://github.com/V2Xgithub/WiLabV2Xsim/tree/Python-version/docs/wiki).

The [site](https://v2xgithub.github.io/WiLabV2Xsim/) teaches the mechanisms in five short
lessons with small models that run in the page, shows the results of the
presets and of the validation, and runs the simulator in the browser, with
nothing to install.

## What is inside

| Module | Content |
|---|---|
| `core/` | discrete-event kernel (integer nanoseconds, phase-ordered events), named random streams, node registry |
| `mobility.py` | fixed nodes, multi-lane highway with or without wrap-around |
| `traces.py` | mobility traces (SUMO FCD output, tables): vehicles that enter, move and leave |
| `traffic.py` | periodic and aperiodic generation, fixed / stepped / categorical packet sizes |
| `channel.py` | WINNER+ B1, single slope, 3GPP highway, NLOSv blockage, correlated shadowing, Rayleigh fading |
| `nr/phy.py` | sidelink TBS (TS 38.214 Sec. 8.1.3.2), subchannels per packet, SINR threshold |
| `nr/mode2.py` | Mode 2 sensing-based selection (TS 38.214 Sec. 8.1.4) shared by SB-SPS and SB-DS |
| `nr/sidelink.py` | NR sidelink MAC (reselection counter and re-evaluation of TS 38.321), SCI and data reception |
| `ieee80211p/` | 802.11p frame duration and threshold, CSMA/CA broadcast MAC |
| `metrics.py` | PRR vs distance, peak age of information (PAoI), delay |
| `diagnostics.py` | checks of the configuration before the run and of the counters after it |
| `validation/` | closed-form oracles and validation campaigns |

## Validation

`pytest` runs the unit tests and statistical checks against closed-form
results: slotted ALOHA for SB-DS, SB-SPS without sensing, the mean PAoI,
Rayleigh-faded links for NR and 802.11p, determinism, and the conservation
of packets. Every tolerance comes from the Monte Carlo standard error: exact
where the theory gives it, and taken from the spread of several seeds for
SB-SPS, whose losses come in bursts.

The results have also been compared statistically with the MATLAB version
on matching presets, after aligning both versions with the 3GPP
specifications, the latest corrections included. The kit of that comparison
will be published, so that anyone can repeat it.

## Not yet implemented

LTE-V2X and the coexistence of technologies, congestion control (CBR and
CR), pre-emption and priorities, HARQ feedback, traffic traces, PER/BLER
curves, urban scenarios. Contributions are welcome: see
[CONTRIBUTING.md](https://github.com/V2Xgithub/WiLabV2Xsim/blob/Python-version/CONTRIBUTING.md).

## How to cite

If you use WiLabV2Xsim in published work, please cite the paper below and
name the version and the implementation you used, for example "WiLabV2Xsim
7.0 (Python)" (see
[CITATION.cff](https://github.com/V2Xgithub/WiLabV2Xsim/blob/Python-version/CITATION.cff);
GitHub shows it under "Cite this repository"):

> V. Todisco, S. Bartoletti, C. Campolo, A. Molinaro, A. O. Berthet and
> A. Bazzi, "Performance Analysis of Sidelink 5G-V2X Mode 2 Through an
> Open-Source Simulator," *IEEE Access*, vol. 9, pp. 145648–145661, 2021,
> doi: [10.1109/ACCESS.2021.3121151](https://doi.org/10.1109/ACCESS.2021.3121151).

## Licence

GPL-3.0-only (see
[LICENSE](https://github.com/V2Xgithub/WiLabV2Xsim/blob/Python-version/LICENSE)).
Models and parts of the code are ported from the MATLAB version of
WiLabV2Xsim, distributed under GPL-3.0.
