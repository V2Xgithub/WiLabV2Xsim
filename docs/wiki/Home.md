# WiLabV2Xsim

WiLabV2Xsim is a system-level simulator of V2X networks, the successor of
LTEV2Vsim. It places vehicles on a highway, or nodes at fixed positions,
lets them share one channel with IEEE 802.11p or 5G NR sidelink Mode 2,
decides each reception by comparing its SINR with a threshold, and measures
the packet reception ratio against distance, the peak age of information
and the delay ([Models](Models)). This repository holds it in two versions,
on separate branches:

| | Python | MATLAB |
|---|---|---|
| Role | the official version from 7.0; new development happens here | the original version; its release 7.0 has the corrections made so far, and no others are planned |
| Branch | `Python-version`, the default branch | [`Matlab-version`](https://github.com/V2Xgithub/WiLabV2Xsim/tree/Matlab-version) (see its README) |
| Releases | 7.0 beta | 6.2 published, 7.0 coming |
| Technologies | IEEE 802.11p, 5G NR sidelink Mode 2 (SB-SPS, SB-DS) | IEEE 802.11p, 5G NR sidelink Mode 2; LTE-V2X in 6.2, coexistence in the code after 6.2 |
| Needs | Python 3.11+ | MATLAB R2021b or later, with the Statistics and Machine Learning Toolbox (an older version runs on GNU Octave, branch `Octave-version`) |
| Documentation | the sidebar: **Models** for both, then **Python version** | the sidebar: **Models** for both, then **MATLAB version** |

The Python version is a new version of the models of the MATLAB code, with
the problems found while porting and testing them corrected, and the 3GPP
and IEEE specifications followed where the MATLAB code departed from them.
It does not need MATLAB. [Versions and porting](Versions-and-porting) says
how the two versions relate, what changed in the port, and where each one
is going.

## WiLabV2Xsim in one minute

```bash
pip install wilabv2xsim                  # better in a virtual environment: see Getting started
wilabv2xsim run nr_sbsps_highway         # NR SB-SPS on a 2 km highway, 10 s simulated
```

The run prints the packet reception ratio (PRR) at a few distances and
writes a folder with the configuration, a manifest and the metrics as CSV
files. [Getting started](Getting-started) goes through it step by step.

## Where to look

| I want to... | Page |
|---|---|
| learn the mechanisms with lessons that run in the browser, or try the simulator with nothing to install | the [site](https://v2xgithub.github.io/WiLabV2Xsim/) |
| install and run a first simulation | [Getting started](Getting-started) |
| see what a small study looks like | [Examples](Examples) |
| change the scenario, the traffic or the technology | [Configuration](Configuration), [Parameter reference](Parameter-reference) |
| read the output files | [Results](Results) |
| know what a model does, and why (both versions) | [Models](Models), then [NR sidelink Mode 2](NR-Mode-2), [IEEE 802.11p](IEEE-802.11p), [Channel](Channel), [Metrics](Metrics), [Modelling choices](Modelling-choices) |
| find a parameter of the MATLAB version in Python, or the other way round | the **In the code** section at the end of each model page |
| understand a warning | [Diagnostics](Diagnostics) |
| script campaigns from Python | [Command line and Python](Command-line-and-Python) |
| let an AI assistant or agent run studies | [AI agents](AI-agents) |
| know how far to trust the numbers | [Validation](Validation) |
| know how the versions differ, and what changed in the port | [Versions and porting](Versions-and-porting), [Changelog](Changelog) |
| run the same study in both versions | [One study, two versions](One-study-two-versions) |
| know what is not modelled yet (LTE-V2X, congestion control, ...) | [Planned models](Planned-models) |
| know why the Python version is built as it is | [Design choices](Design-choices) |
| find a quick answer (warnings, seeds, speed, MATLAB numbers) | [FAQ](FAQ) |
| look up a term or an acronym | [Glossary](Glossary) |
| use the MATLAB version | [Introduction](1.-Home), [Tutorial](2.-Tutorial) |

Questions and bug reports: [issues](https://github.com/V2Xgithub/WiLabV2Xsim/issues/new/choose).
Choose a Python template, or the entry **WiLabV2Xsim (MATLAB)** for the
MATLAB version.
