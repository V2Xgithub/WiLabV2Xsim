# Validation

How far the numbers can be trusted: the tests of the Python version, a
validation you can run yourself, the comparison with the MATLAB version,
and how to put a confidence interval on your own results.

## How the Python version is checked

`pytest` runs all the tests in about eight minutes; `pytest -m "not slow"`
leaves out the four long runs, about five minutes. The tests are of three
kinds:

- **Unit tests** check single rules against their source, often with values
  worked by hand: the transport block sizes and the second-stage SCI against
  TS 38.214 Sec. 8.1.3.2 and TS 38.212 Sec. 8.4.4, the 802.11p frame
  durations and thresholds, the backoff draw, the selection window, the
  sensing steps, the reselection counter, the SCI, the configuration checks,
  the conservation of packets, the metric definitions.
- **A differential test** compares the set of candidates of the NR
  selection (steps 1 to 7 of TS 38.214 Sec. 8.1.4) with a second
  implementation written from the standard alone, by a session that could
  not see the simulator (`tests/reference/`). On random windows, sensed
  SCIs and slots not monitored (180 cases, and 4000 more in the slow
  run), the two must give the same
  set, threshold and step 5a flag, once the departures the simulator
  declares are applied by name; any other difference fails. It is a check
  of rules, not a notable case.
- **Validation tests** are notable cases: scenarios in which strong, stated
  assumptions make a result exact, compared with the simulation. Their
  tolerances come from the Monte Carlo error alone (the standard error of
  the statistic, or the spread of several seeds when losses come in bursts,
  as with SB-SPS), so a failure points to an error in the simulator or in
  the formula. No model, factor or tolerance is fitted to the simulator; two
  tests are not statistical at all, and fail on a single lost packet.

| Test | Scenario | Exact result |
|---|---|---|
| SB-DS is slotted ALOHA | N co-located nodes (10 to 200; the preset `validation_aloha` has 100), equal powers, no fading or shadowing, 20 MHz at 30 kHz with one subchannel, one transmission, a packet every 100 ms, T2 = 100 ms | `PRR = (1 − 1/W)^(N−1)`, with W = 200 slots per 100 ms period |
| SB-DS with five subchannels | as above, five subchannels of 10 PRBs, 100-byte packets on one of them, half duplex; 8 seeds | `PRR = (1 − 1/W) (1 − 1/(5W))^(N−2)` |
| Throughput | as above (one subchannel), N = 100, 200, 400 | successes per resource `S = (N/W) (1 − 1/W)^(N−1)`, which tends to `G e^(−G)`, G = N/W |
| Mean PAoI | as above, N = 100, warm-up of 3 s, 6 seeds | `E[PAoI] = T / PRR + E[delay]`, up to an [end term](#the-ends-of-a-run) of zero mean |
| SB-SPS without sensing | 40 co-located nodes, equal powers, 10 MHz at 15 kHz, one or two subchannels, one transmission, a packet every 100 ms, RSRP threshold +∞ (SL-Thres-RSRP index 66: no reservation is excluded); 8 seeds | `PRR = (1 − 1/W) (1 − 1/M)^(N−2)`, with W = 100 slots and M = W × subchannels resources per period, whatever the reselection counter and keep probability |
| SB-SPS, simultaneous first selections | as above with sensing (threshold −110 dBm), every first packet in the same slot, `sl_prob_resource_keep` 1; 150 runs | a reservation not yet transmitted cannot be seen, so the first choice is blind and never changes: `E[PRR] = (1 − 1/(W−1)) (1 − 1/((W−1) F))^(N−2)`, F subchannels, with the exact variance of the PRR of a run |
| SB-SPS, constant counter | as above with sensing, every packet generated in the same slot, `reselection_counter` [C, C] (C = 15, 5 and 1), `sl_prob_resource_keep` 0, half-duplex exclusion off; 150 to 1500 cycles of C periods | all the nodes select again in the same slot every C periods, and a reservation that has ended announces nothing: each cycle is a new blind assignment, independent of the previous one. Same mean as above, variance divided by the number of cycles; exactly one selection per node and cycle |
| SB-SPS, two nodes, counter always 1 | two nodes that generate in the same slot, `reselection_counter` [1, 1], `sl_prob_resource_keep` 0.8 and 0.4, a window of w = 2 and 5 slots, half-duplex exclusion off; 30 000 periods | every period a node stays with probability p_keep and announces it, or selects again: the collision of the two is a two-state Markov chain, `P(start) = r² q` and `P(end) = r (2 − r)(1 − q)`, with r = 1 − p_keep and q = 1/w. A reservation that was heard is always avoided, one that was not (same slot, half duplex) never: collision probability `r q / (r q + (2 − r)(1 − q))`, with the exact mean and variance of the collided periods of a run |
| SB-SPS, three nodes, counter always 1 | as above with three nodes, `sl_prob_resource_keep` 0.8 and 0.4, w = 3 and 2 slots; 30 000 periods | the state of a period is how the nodes share the slots: all apart, a pair and one apart, all together. A node of the pair decodes the third and avoids it; the third decodes neither of two overlapping SCIs, so it cannot avoid their slot. A three-state Markov chain, with the exact mean and variance of the receptions lost in a run (4 in a period with a pair, 6 with all together) |
| SB-SPS, nodes joining in sequence | 30 nodes (79 in the slow test) whose first packets are at least one period apart, sensing, `sl_prob_resource_keep` 1 | every reservation transmitted once is seen: no packet is ever lost (not statistical: one loss fails) |
| Lifetime of an SB-SPS reservation | 20 nodes, `sl_prob_resource_keep` 0 and 0.8, 6 seeds | a reservation lasts C₁ + … + C_G transmissions (TS 38.321 Sec. 5.22.1), 10 and 50 on average; the selections counted in a run against the renewal function of that lifetime |
| SB-DS slot within the window | two nodes whose windows never overlap, half-duplex exclusion off, three windows | every packet received; the slot is uniform over [n + T1, n + T2]: none outside, mean (T1 + T2)/2 |
| 802.11p collision window | two co-located nodes, period 2 ms, known offset δ between them, 10 000 periods | the frames collide if and only if the two backoffs end less than one slot σ apart: `p(δ) = Σ_d P(D = d) 1{|δ + dσ| < σ}`, D the difference of the two draws; averaged over δ, `2σ/T` |
| Shadowed link | two fixed nodes, noise only, log-normal shadowing with σ = 4 dB and a margin of 4 dB over the threshold, NR and 802.11p; 1000 seeds | the shadowing of a fixed link is drawn once per run, so a link either works or does not: it works exactly when its SNR with that shadowing reaches the threshold (checked run by run), and over the seeds with probability `Q(−margin / σ)` |
| Rayleigh link | two nodes, noise only, Rayleigh fading, NR and 802.11p | `P(success) = exp(−threshold / mean SNR)`, both linear; for NR the larger of the data and SCI thresholds, and NR also loses the slot in which the receiver transmits |
| Determinism | same configuration | same seed, same numbers; another seed, different numbers |

<details>
<summary>Why SB-DS becomes slotted ALOHA there</summary>

With one transmission per packet the SCI announces nothing, so sensing
excludes nothing. Each node picks its slot from its own random draws (and
its own past transmissions, for half duplex), so the nodes are independent
and each uses a given slot with probability 1/W. Two packets on the same
resource reach a receiver with equal power, an SINR just under 0 dB, below
the SCI threshold (0 dB) and the data threshold (above 6 dB at MCS 7): any
overlap destroys both. SB-SPS without sensing follows the same formula: a
node keeps its resource for several periods, so its losses come in bursts,
but the nodes stay independent and the mean does not change.

</details>

### The ends of a run

The mean-PAoI formula is an identity on any run, bursts of losses included
([Metrics](Metrics#peak-age-of-information-paoi)): the gaps between the
generation times of successive received packets add up to one period T per
packet counted, plus T (b − e) for each link, with b the losses just before
the first packet counted and e the losses after the last reception. That
end term has zero mean when the losses are already stationary at the end of
the warm-up, which is why this test warms up for 3 s: the nodes start
within the first second, and with a warm-up of 1 s the mean PAoI comes out
0.3% low. The tolerance is four standard errors of the end term, from its
spread over the seeds, plus half a bin of the delay histogram.

## Try it

```bash
wilabv2xsim validate aloha
```

```text
    N      G   PRR sim   +-95%   PRR th   S sim    S th  G e^-G
   10  0.050    0.9593  0.0129   0.9559  0.0480  0.0478  0.0476
   25  0.125    0.8843  0.0122   0.8867  0.1105  0.1108  0.1103
   50  0.250    0.7866  0.0107   0.7822  0.1966  0.1956  0.1947
  100  0.500    0.6015  0.0082   0.6088  0.3007  0.3044  0.3033
  150  0.750    0.4747  0.0063   0.4738  0.3560  0.3554  0.3543
  200  1.000    0.3685  0.0049   0.3688  0.3685  0.3688  0.3679
  300  1.500    0.2208  0.0030   0.2234  0.3312  0.3351  0.3347
  400  2.000    0.1360  0.0020   0.1353  0.2721  0.2707  0.2707
```

For each number of nodes N: the offered load G, the simulated PRR with its
95% interval, the theoretical PRR, and the throughput per resource S,
simulated, exact and in the limit `G e^(−G)`. Every simulated value is within
its interval of the theory. The sweep takes about a minute; `--seed` and
`--duration` set the seed and the length of each run (20 s by default).

![Simulated throughput per resource on the slotted-ALOHA curve G e^(−G), and below its difference from the exact value with the 95% interval](images/validation_aloha.png)

The figure shows the column `S sim` on the curve `G e^(−G)`, whose maximum is
1/e at G = 1. The exact values for finite N (`S th`) are within 0.002 of the
curve, too close to see at this scale, and so are the 95% intervals. The
lower panel shows the difference `S sim − S th` with its interval, G times
that of the PRR: every point is within it.

<details>
<summary>One point at a time: the preset <code>validation_aloha</code></summary>

The preset `validation_aloha` runs the row N = 100. Its nodes are all at the
same place, so every link is at 0 m: `wilabv2xsim run validation_aloha`
prints `no sample` for the PRR at 50 m and beyond, and the PRR is the first
row of `prr.csv`, or `prr_within(10)` in Python, here for the row N = 200:

```python
import wilabv2xsim.simulation as sim
from wilabv2xsim.validation import analytic

r = sim.run("validation_aloha", {"scenario.n_nodes": 200})
print(f"PRR {r.metrics.prr_within(10):.4f}, exact {analytic.sbds_pair_prr(200, 200):.4f}")
```

```text
PRR 0.3685, exact 0.3688
```

</details>

## Comparison with the MATLAB version

The Python version has also been compared with the MATLAB version, as a
check rather than a target: on matching scenarios (presets
`wilab_benchmark_sps` and `wilab_benchmark_ds`), the PRR distance bin by
distance bin over several seeds, against the MATLAB code with most of the
corrections of
[Versions and porting](Versions-and-porting#what-changed-in-the-port), as
they will be in 7.0. This wiki does not report MATLAB results;
[One study, two versions](One-study-two-versions) writes the scenario for
both versions and says what to watch when you compare them. Against MATLAB
code without these corrections, differences are expected; where they come
from a correction, the Python version is the reference.

## Confidence intervals for your own results

Within one run, packet outcomes are not independent:

- one packet reaches many receivers, and a collision can destroy it at
  many of them at once;
- with SB-SPS a node keeps its resource for several periods, so a conflict
  between two reservations lasts several periods too (without sensing and
  with a 100 ms period, about 5 periods on average with the default keep
  probability 0, about 25 with 0.8);
- with periodic traffic the time offsets of the nodes are drawn once per
  run, and with fixed nodes the shadowing too.

A long run therefore narrows the error much less than its number of packets
suggests. An example, in the co-located scenario of the SB-SPS test above
(40 nodes, one subchannel, no sensing, 25 s per run): one run has about
358 000 packet outcomes, which as independent trials would give a standard
deviation of 0.0008 on the PRR. Over 8 seeds the PRR actually has a
standard deviation of 0.006 with SB-DS and 0.016 with SB-SPS, both around
the exact 0.676.

The safe unit is the **seed**: run the same configuration with several seeds,
and compute the interval from the spread between them. Ten seeds of 10–20 s
are a common start. The half-width shrinks as one over the square root of
the number of seeds, so four times as many seeds about halve it. With few
seeds the t factor is large: 4.30 for 3 seeds, 2.78 for 5, 2.26 for 10.

In Python, with scipy, which the `validation` and `dev` extras install
(without it, use the factor above, 2.26 for 10 seeds):

```python
import numpy as np
from scipy import stats
import wilabv2xsim.simulation as sim

base = sim.load_config("nr_sbsps_highway", {"simulation.duration_s": 10})
# prr_within(300) pools every bin up to 300 m; the PRR at 300 m, the bin from 290 to 300 m
# alone, is the row of r.prr() whose distance_m is 295, as in Getting started
values = np.array([sim.run(base, {"simulation.seed": s}).metrics.prr_within(300)
                   for s in range(1, 11)])
half = stats.t.ppf(0.975, len(values) - 1) * values.std(ddof=1) / np.sqrt(len(values))
print(f"PRR within 300 m: {values.mean():.4f} ± {half:.4f} (95%, {len(values)} seeds)")
```

To run the seeds from the command line and read their run folders
together, see [Results](Results#several-runs).
