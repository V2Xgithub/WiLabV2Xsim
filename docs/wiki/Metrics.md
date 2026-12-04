[Models](Models) › **Metrics**

# Metrics

Each packet gets one **outcome**: the nodes that were meant to receive it
and which of them decoded it. The metrics are built from these outcomes,
only for packets generated after the warm-up.

## Packet reception ratio (PRR)

The intended receivers of a packet are all the nodes within a maximum
distance (1000 m by default) of the transmitter when the packet is first
transmitted; with a [trace](Mobility-traces), the nodes present then. For
each distance bin (10 m):

```text
PRR(bin) = Σ_n X_n(bin) / Σ_n Y_n(bin)
```

where Y_n(bin) is the number of intended receivers of packet n in the bin and
X_n(bin) the number that decoded it: a ratio of sums over all packets, the
average PRR of 3GPP TR 37.885 Sec. 6.1.6 (PRR type 1), not the mean of the
PRR of each packet. A packet decoded by 2 of its 4 receivers in a bin and one
decoded by its only receiver give 3/5 = 0.6, not 0.75.

A packet that never went on air (replaced in the buffer, expired, or with no
resource) counts as lost at every intended receiver. Nodes beyond the maximum
distance are not counted, but their transmissions still interfere.

## Peak age of information (PAoI)

For each ordered pair (transmitter, receiver), the age of information at the
receiver grows until the receiver decodes a new packet of that transmitter.

![The age of information at a receiver: it grows, drops at each update, and a lost packet makes a higher peak](images/metrics_paoi.png)

The peak just before the update is

```text
PAoI_k = t_k − g_(k−1)
```

where t_k is when update k is decoded and g_(k−1) is when the previous
decoded update was generated: the gap between the two generations plus the
delay of update k. In the figure every delay is 30 ms: the peaks are
130 ms, and 230 ms after the packet generated at 200 ms is lost. With periodic traffic of period T, the gaps add up to T
for each packet generated, and there is one gap for each packet decoded, so
the mean peak of a link is

```text
E[PAoI] = T / PRR + E[delay]
```

with PRR the share of its packets that the receiver decodes and E[delay]
their mean delay: for example 100 / 0.9 + 50 = 161 ms with T = 100 ms,
PRR 0.9 and a mean delay of 50 ms. This holds for any pattern of losses,
independent or in bursts (such as SB-SPS collisions that last several
periods), up to the packets at the two ends of the run: bursts lengthen the
tail of the peaks, not their mean. The simulator is checked against it
([Validation](Validation#the-ends-of-a-run)).

Peaks are recorded only for receivers within a radius (150 m by default) at
the time of the update. Every decoded packet renews the age, at any distance
up to the maximum distance of the PRR, so a pair that drifts beyond the
radius and back is measured from its last real update. The first peak of
each link is not recorded (there is no previous update). The results hold
the histogram of the peaks (1 ms bins) and their mean.

## Delay

From generation to decoding, for every decoded packet and receiver: in NR,
to the end of the slot in which the packet was decoded (after combining, if
it needed more than one transmission); in 802.11p, to the end of the frame.

## The end of the run

Every generated packet ends in exactly one of three ways:

```mermaid
flowchart LR
  G[Packet generated] --> S{Transmitted?}
  S -- yes --> O[Outcome: decoded or not<br/>at each intended receiver]
  S -- "never: replaced, expired,<br/>no resource" --> L[Outcome: lost at every<br/>intended receiver]
  S -- "still waiting or on air<br/>when the run ends,<br/>or when its node leaves" --> C[No outcome: censored,<br/>only counted]
```

A packet still waiting or on air when the run ends could still be delivered
within its budget, so it is censored: left out of the metrics, as in the
MATLAB version, and only counted (`in_mac_at_end`). The exception is an
802.11p packet that has already passed its deadline: it is lost. With a
[trace](Mobility-traces), a packet still in the MAC of a vehicle when the
vehicle leaves the scenario is censored too (`in_mac_at_exit`): the
simulation no longer follows that vehicle. After each run the Python version
checks that the generated packets equal the outcomes plus the censored ones
(`RUN_CONSERVATION`).

## How much to trust one run

Within one run, packets are not independent: with periodic traffic the time
offsets of the nodes are drawn once per run, and with fixed nodes the
shadowing too. A long run therefore narrows the error less than its number
of packets suggests. Run several seeds and compute the interval from the
spread between seeds: [Validation](Validation#confidence-intervals-for-your-own-results).

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Warm-up | `simulation.warmup_s` | — (every packet counts) |
| PRR | `metrics.max_distance_m`, `metrics.prr_bin_m`; `prr.csv`; `result.metrics.prr_within(d)` gives the PRR within d metres | `printPacketReceptionRatio`, `prrResolution`; the file reaches a range derived from the link budget plus two shadowing deviations; `Raw` gives the PRR within a distance, like `prr_within(d)` |
| PAoI | `metrics.paoi_max_distance_m`; `paoi.csv`; NR and 802.11p | `printPAoI`, `paoiDistanceRanges` (default: all distances); not for 802.11p, and only with one transmission per packet |
| Delay | `delay.csv` ([Results](Results#paoicsv-and-delaycsv)) | `printPacketDelay`, `delayResolution` |
| Censored packets | counters `in_mac_at_end`, `in_mac_at_exit` | — |
| Code | `metrics.py` | `MatFilesOut/`, `PAoIRecorder.m`, `recordLinkOutcomesCV2X.m` |

In the Python version the PRR bins are [0, 10) m, [10, 20) m, ...; `prr.csv`
gives their centre, and `prr_within(d)` counts whole bins, up to d rounded up
to a bin edge.

The MATLAB 7.0 records fewer PAoI peaks. A link starts again, without
recording its next peak, when the receiver comes back within the PAoI ranges
(renewal at any distance is planned) or after a packet the transmitter never
sent. The Python version records these peaks
([Versions and porting](Versions-and-porting#what-changed-in-the-port),
[other differences](Versions-and-porting#other-differences-between-the-two-versions)).
