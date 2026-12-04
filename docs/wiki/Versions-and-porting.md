# Versions and porting

WiLabV2Xsim exists in two versions, Python and MATLAB, on separate branches
of this repository. This page says what each one is, how the Python version
was made from the MATLAB code, what changed in the port, and where each one
is going.

## The two versions

| | Python | MATLAB |
|---|---|---|
| Role | the official version from 7.0 | the original version; its release 7.0 has the corrections made so far, and no others are planned |
| Branch | `Python-version`, the default branch | [`Matlab-version`](https://github.com/V2Xgithub/WiLabV2Xsim/tree/Matlab-version) (see its README) |
| Releases | 7.0 beta | 6.2 published (December 2022), 7.0 coming |
| Technologies | IEEE 802.11p, 5G NR sidelink Mode 2 (SB-SPS, SB-DS) | IEEE 802.11p, 5G NR sidelink Mode 2; LTE-V2X in 6.2, coexistence in the code after 6.2 |
| Needs | Python 3.11+ | MATLAB R2021b or later, with the Statistics and Machine Learning Toolbox |
| Documentation | **Models** (both versions), then the pages under **Python version** | **Models** (both versions), then the pages under **MATLAB version** |

```mermaid
flowchart LR
    L["LTEV2Vsim<br/>up to 5.4"] --> A["WiLabV2Xsim 6.1<br/>MATLAB, 5G-V2X"]
    A --> B["6.2<br/>December 2022"]
    A --> O["Octave branch<br/>2022"]
    B --> M["MATLAB after 6.2<br/>untagged, 2023-2024"]
    M --> C["7.0 MATLAB<br/>complete upgrade"]
    C -->|"ported"| P["7.0 Python<br/>official version"]
    P -.->|"corrections up to 7.0"| C
```

**Release 7.0** is a complete upgrade of 6.2. In MATLAB it brings, among
other things, a new implementation of the NR Mode 2 resource selection,
dynamic scheduling (SB-DS) besides SB-SPS, age-of-information metrics and an
802.11p threshold that depends on the packet size, with most of the
corrections listed below. In Python it is the official version from now on:
the 802.11p and NR Mode 2 models of 7.0, rewritten, with all the
corrections. It is in beta, and its interfaces may still change before 7.0
([Changelog](Changelog)).

**Octave.** The branch `Octave-version` runs the MATLAB code of 2022, before
6.2, with GNU Octave (`pkg load statistics` at the Octave prompt), for those
without a MATLAB licence.

**After 6.2.** The MATLAB code on GitHub kept changing after 6.2 without a
new release, for example with dynamic scheduling in January 2023 and
coexistence in May 2023. A result obtained with that code is reproduced with
the commit that was used, not with the tag `V6.2`.

## How the port was done

The Python version started from the development version of the MATLAB code
that becomes 7.0, model by model: traffic, mobility, channel, the 802.11p
MAC, the NR Mode 2 selection, reception, metrics. Unit tests check single
rules of the models; validation tests compare whole runs with results that
are exact under strong assumptions, such as SB-DS with co-located nodes as
slotted ALOHA ([Validation](Validation)). Then the two versions were
compared on matching scenarios
([One study, two versions](One-study-two-versions)).

Every difference found was traced to its cause, which was one of three:

- an error of the port, corrected in the Python version;
- a problem of the MATLAB code, corrected in the Python version and, for
  most of them, in the MATLAB 7.0 (the bug fixes below);
- a choice of the MATLAB code that departs from the 3GPP or IEEE
  specifications, aligned in the Python version and, for most of them, in
  the MATLAB 7.0 (the second table below).

The two versions never give bit-identical numbers, because they draw
different random numbers; the comparison is statistical.

## What changed in the port

Each row changes results with respect to the MATLAB code the Python version
was ported from. The last column says whether the MATLAB 7.0 has the same
change.

**Bug fixes**

| Topic | Python version | MATLAB 7.0 |
|---|---|---|
| Reselection counter | a kept resource lasts the drawn number of periods (the MATLAB code gave one period less: a mean lifetime of 46 periods instead of 50 with `sl_prob_resource_keep: 0.8`); TS 38.321 Sec. 5.22.1 | yes |
| SCI | decided for each transmission and receiver; data are combined only over the transmissions whose SCI was decoded; a node that transmits decodes no SCI (for the data, the MATLAB code adds up the SINR of the data and of the SCI over all the transmissions) | no |
| 802.11p threshold | computed on the symbols of the frame, SERVICE and tail bits included, like the frame duration (the MATLAB code leaves those 22 bits out, so its threshold is up to 0.3 dB higher) | yes |
| Age of information | every decoded packet renews it, at any distance; the radius only selects the peaks recorded (in the MATLAB code a reception beyond the radius does not renew it) | no |

**Aligned with the 3GPP and IEEE specifications**

| Topic | Python version | MATLAB 7.0 |
|---|---|---|
| Selection window | counted from the slot in which the packet is generated, which reaches the MAC at the end of that slot; T2 bounds the start of a transmission, the delay budget its end (TS 38.214 Sec. 8.1.4, TS 23.287 Sec. 5.4.3.4) | in part: counted from the slot of generation, but T2 bounds the end of a transmission and there is no delay budget (the same window when the budget equals T2) |
| Half duplex | if the half-duplex exclusion leaves fewer than X% of the candidates, it is undone (TS 38.214 Sec. 8.1.4, step 5a); before, it was always applied, and a short window could be excluded whole | yes |
| Threshold increase | the RSRP threshold rises while fewer than X% of all the candidates of the window survive, not X% of those left after the half-duplex exclusion (step 7) | yes |
| Second-stage SCI | mapped with QPSK at any MCS (TS 38.211 Sec. 8.3.1.2; its resource elements: TS 38.212 Sec. 8.4.4). Before, and in 6.2, it used the modulation of the data: above MCS 9 it took a half or a third of the resource elements, and the TBS could be larger | yes |
| Size of the second-stage SCI | the 35 bits of SCI format 2-A, the only format that signals a broadcast (TS 38.212 Sec. 8.4.1.1); before, the 48 bits of format 2-B, for groupcast by zone. The SCI takes 8 to 62 fewer resource elements: the TBS of an allocation can be larger, and with the default pool the SINR threshold moves by −0.4 to +0.8 dB | yes |
| Unused SB-SPS occasions | a reservation goes on across periods with nothing to send, as when sl-ReselectAfter is absent (TS 38.321 Sec. 5.22.1.2, TS 38.331), and is dropped after a second with no transmission on it; `technology.sl_reselect_after` sets n1 to n9. The MATLAB code reselects at the first packet after an unused occasion, as n1 | no (it behaves as n1) |
| Announced retransmissions | an SCI with a period counts as received again one period later with every resource it indicates, so the retransmission it announces is excluded at the next period too (TS 38.214 Sec. 8.1.4, step 6 c); before, only the resource the SCI was sent on was repeated | no (the announced retransmission is excluded once, in its slot) |
| 802.11p backoff | uniform from 0 to CW slots (1 to CW before, in 6.2 too; IEEE 802.11) | yes |
| 802.11p deadline | a frame that cannot end within the delay budget is not sent: the same rule as NR (IEEE 802.11 has a similar one, the MSDU lifetime) | no |

The port also found a few problems of the MATLAB code that the Python
version never had, for example a floating-point rounding that moved the
start of the selection window by one slot. They are corrected in the MATLAB
7.0 and described in its release notes.

## Other differences between the two versions

The two versions also differ on the points below, and the MATLAB 7.0 keeps
them. For the shadowing, which rule is right is still to be decided.

| Topic | Python | MATLAB 7.0 | Effect |
|---|---|---|---|
| Shadowing ([Channel](Channel#shadowing)) | decorrelates with the larger of the two vehicles' displacements since the last update | decorrelates with the change in the length of the link, \|d(t) − d(t − Δt)\|, as in 6.2 | in MATLAB, vehicles in the same direction keep almost the same shadowing: at 70 and 80 km/h the correlation between two updates 100 ms apart is 0.99, against 0.91 in Python |
| Rayleigh fading ([Channel](Channel#fast-fading)) | NR and 802.11p, sensed RSRP included | NR data and SCI only: the sensed power is not faded, and 802.11p has no fading | only with fading on (off by default) |
| 802.11p preamble capture ([IEEE 802.11p](IEEE-802.11p#channel-access)) | a receiving node switches to a new frame only within 4 µs of the start of the one it receives | the 4 µs limit never applies, as in 6.2: `updateSINR11p.m` resets the instant it counts from just before the test | in MATLAB a receiving node switches to any new frame whose preamble it decodes, whenever it starts |
| PAoI after a packet not sent ([Metrics](Metrics#in-the-code)) | the packet counts as lost, and the next peak is recorded | a gap of more than 1.5 generation intervals resets the link, and its next peak is not recorded | MATLAB leaves out these peaks, which are among the highest |
| SCI SINR ([SCI and reception](NR-Mode-2-SCI-and-reception#in-the-code)) | on the first subchannel of the transmission | by default with the power and interference of the whole allocation; on the first subchannel with `controlOverlap: true` | differs with allocations of more than one subchannel |

## From MATLAB 6.2 to 7.0

Besides the corrections above, some parameters of 6.2 are renamed in 7.0,
for example:

| 6.2 | 7.0 |
|---|---|
| `BRAlgorithm` 18 | `schedulingAlgorithm` 18 (SB-SPS) or 19 (SB-DS) |
| `SCS_NR` | `SCS` |
| `beaconSizeBytes` | `packetSizeBytes`, or `pckGenParams` |

An old name passed in the call stops the run ("Parameter [...] not
accepted"). In a `.cfg` file an old name is skipped without a message and
the parameter keeps its default: check the values that the run prints at the
start, one `[name] = value` per parameter.

## Only in one of them

- **Only in the MATLAB version**: [LTE-V2X](LTE-V2X) and
  [congestion control](Congestion-control) in 6.2, the
  [coexistence](Coexistence) of technologies in the code after 6.2, the
  and the measurement of CBR and CR. The MATLAB 7.0 stops if LTE-V2X,
  coexistence or congestion control is selected, and with
  [mobility traces](Mobility-traces), which 6.2 reads and the Python
  version reads too. The other models not in the Python version yet are
  in [Planned models](Planned-models).
- **Only in the Python version**: the FCD output of SUMO read as it is,
  and vehicles that leave and come back as the same node
  ([Mobility traces](Mobility-traces)); checks of the configuration before every
  run, with stable codes ([Diagnostics](Diagnostics)); the complete
  configuration and a manifest written with every run ([Results](Results));
  exact integer time and separate random streams
  ([Design choices](Design-choices)); presets, a command line and a Python
  API; closed-form validation tests; [re-evaluation](Re-evaluation), off by
  default (the MATLAB 7.0 has its parameters but does not apply them).

## Which one to use

| If you... | use |
|---|---|
| start a new study of NR Mode 2 or 802.11p | the Python version |
| need LTE-V2X, or congestion control | the MATLAB version, tag `V6.2` |
| need coexistence | the MATLAB code published after 6.2 |
| need the measurement of CBR and CR | the MATLAB version |
| need mobility traces, such as SUMO's | the Python version, or the MATLAB version, tag `V6.2` |
| have no MATLAB licence | the Python version |
| want to reproduce a result published with 6.2 | the MATLAB version, tag `V6.2`, or the commit you used if you took the code later |

## Directions

- The **Python version** gets new models and features first.
- The **MATLAB version** gets, in release 7.0, the corrections made so far,
  and no others: the rows marked "no" above stay as they are. It remains for
  the scripts and results that rely on it.
