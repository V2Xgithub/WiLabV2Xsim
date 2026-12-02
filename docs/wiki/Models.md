**Models**

# Models

A run puts together a scenario, a traffic model, a channel and one access
technology, and measures what arrives:

```mermaid
flowchart LR
  S[Scenario and mobility<br/>positions every 100 ms] --> C[Channel<br/>gain of every link]
  T[Traffic<br/>packets, sizes, deadlines] --> M{Technology}
  M -- NR sidelink --> N[Mode 2<br/>sense, select, reserve, transmit]
  M -- 802.11p --> P[CSMA/CA<br/>carrier sense, backoff, transmit]
  C -. sensed power .-> N
  C -. sensed power .-> P
  C --> R[Reception<br/>SINR against a threshold]
  N --> R
  P --> R
  R --> X[Metrics<br/>PRR, PAoI, delay]
```

| Page | Model |
|---|---|
| [Scenario and mobility](Scenario-and-mobility) | highway, fixed nodes or a [trace](Mobility-traces) such as SUMO's; how vehicles move |
| [Traffic](Traffic) | when packets are generated, their size and deadline |
| [Channel](Channel) | path loss, shadowing, blockage by vehicles, fast fading |
| [NR sidelink Mode 2](NR-Mode-2) | SB-SPS and SB-DS, in six short pages |
| [IEEE 802.11p](IEEE-802.11p) | broadcast CSMA/CA |
| [Metrics](Metrics) | packet reception ratio, peak age of information, delay |
| [Planned models](Planned-models) | what is not modelled yet: pre-emption, congestion control, HARQ feedback, ... |

These pages describe the models, which are the same in the Python and MATLAB
versions from 7.0. Each page ends with **In the code**: the parameters and
files of the two versions, and the few points where the MATLAB 7.0 still
differs. The choices behind the models, and their known simplifications, are
in [Modelling choices](Modelling-choices); the acronyms (SCI, RRI, PRB, RSRP,
...) are in the [Glossary](Glossary). Section numbers of the 3GPP NR
specifications (TS 38.211 to TS 38.331) and of TS 23.287 are those of
Release 16; some clauses move in later releases.

The models are the same; the defaults are not. `Highway3GPP.cfg` sets no
technology, and the MATLAB default, `LTE-V2X`, stops the 7.0 at the start
([LTE-V2X](LTE-V2X)). With that file and `Technology` set to `NR-V2X`, both
versions simulate NR SB-SPS on a 2 km highway, but with other values, for
example:

| | Python defaults | MATLAB 7.0, `Highway3GPP.cfg` |
|---|---|---|
| Carrier | 20 MHz, 30 kHz subcarriers | 10 MHz, 15 kHz subcarriers |
| Path loss | 3GPP highway | WINNER+ B1 |
| Vehicles | 100 per km, on a ring | 35.5 per km, no wrap-around |
| Packet size | 300 bytes | 190 bytes |
| Probability of keeping a resource | 0 | 0.4 |

To compare the two versions, set every parameter, as in
[One study, two versions](One-study-two-versions).
