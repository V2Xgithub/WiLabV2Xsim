[Models](Models) › **NR sidelink Mode 2**

# NR sidelink Mode 2

In Mode 2 every vehicle chooses its own radio resources, without the base
station. With sensing, the scheme modelled here, it senses which
resources the others have reserved and picks one that looks free
(TS 38.214 Sec. 8.1.4, TS 38.321 Sec. 5.22.1.1). WiLabV2Xsim models the
two schemes of this mode:

![SB-SPS reuses one resource every period; SB-DS picks a new one for every packet](images/nr_sps_vs_ds.png)

- **SB-SPS**, sensing-based semi-persistent scheduling: a resource is
  selected once and reused every reservation period, for a random number of
  packets. The control information (SCI) announces the reservation, so the
  neighbours avoid it.
- **SB-DS**, sensing-based dynamic scheduling: a new resource for every
  packet. The SCI announces only that packet's transmissions, so the
  neighbours cannot avoid anything periodic.

In the figure the SB-SPS reservation began before the first period drawn.
The packet of period 4 finds C = 1 and its keep draw says release, so its
SCI announces 0 and the packet of period 5 selects again. With SB-DS each
packet has its own selection window.

```yaml
technology:
  type: nr_sidelink
  scheduling: sb_sps      # or sb_ds
```

## The life of a packet

```mermaid
flowchart LR
  G[Packet generated<br/>in slot n] --> E[End of slot n:<br/>the MAC sees it]
  E --> D{SB-SPS with a<br/>valid reservation?}
  D -- yes --> B[Book the next<br/>reserved slots]
  D -- no --> S[Select a resource<br/>in the window]
  S --> B
  B --> T[Transmit:<br/>SCI + data]
  T --> R[Each receiver decides<br/>SCI and data]
  R --> O[Outcome to<br/>the metrics]
```

The details are in the pages below, in the order a packet meets them.

| Page | What it explains |
|---|---|
| [Resource pool and packet size](NR-Mode-2-Resource-pool) | slots and subchannels; how many subchannels a packet needs; the SINR threshold; the transmit power |
| [Selection window](NR-Mode-2-Selection-window) | T1, T2 and the delay budget; what happens when the window is longer than the generation interval |
| [Sensing and selection](NR-Mode-2-Sensing-and-selection) | half duplex, the SCI exclusion, the 20% rule, the random choice |
| [SB-SPS and the reselection counter](NR-Mode-2-SB-SPS) | reservations, the counter, the keep probability |
| [SCI and reception](NR-Mode-2-SCI-and-reception) | the control channel, blind retransmissions, combining |
| [Re-evaluation](Re-evaluation) | the check of selected resources T3 slots before they are announced (off by default) |

## Not in the Python version yet

[Pre-emption](Pre-emption),
[priorities](Priorities), [congestion control](Congestion-control),
[HARQ feedback](HARQ-feedback), [LTE-V2X](LTE-V2X), the decoding of the
second-stage SCI, capture between two SCIs on the same resource. MATLAB 6.2
has LTE-V2X, and MATLAB 7.0 measures CBR and CR
([Planned models](Planned-models)).

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Technology | `technology.type: nr_sidelink` | `Technology`: `'5G-V2X'` |
| Scheme | `technology.scheduling`: `sb_sps` or `sb_ds` | `schedulingAlgorithm`: 18 (SB-SPS) or 19 (SB-DS; `probResKeep` and `RRI` must then be 0, their default) |
| Code | `nr/sidelink.py` (MAC and reception), `nr/mode2.py` (selection), `nr/phy.py` (resource grid) | `Mode2ResourceAllocation.m`, `MatFilesUtility5G/` |

---
Next: [Resource pool and packet size](NR-Mode-2-Resource-pool)
