# Examples

Two small studies, with the numbers WiLabV2Xsim gives at the defaults of
30 November 2026, which follow ETSI EN 303 798 (Table A.2.1) where it
gives a value. Each value is the mean over 10 seeds of 10 simulated
seconds (1 s of warm-up), with its 95% confidence interval. "PRR at 300 m"
is the bin from 290 to 300 m; the mean PAoI is over the links within
150 m.

## Semi-persistent or dynamic scheduling?

The scenario of `nr_sbsps_highway`: 200 vehicles on a 2 km ring road, a
300-byte packet every 100 ms, NR at MCS 7 with a 100 ms selection window. The
same scenario with dynamic scheduling, and with 802.11p for reference
(`ieee80211p_highway`).

```bash
wilabv2xsim run nr_sbsps_highway
wilabv2xsim run nr_sbsps_highway --set technology.sl_prob_resource_keep=0
wilabv2xsim run nr_sbsps_highway --set technology.sl_thres_rsrp_dbm=-126
wilabv2xsim run nr_sbsps_highway --set technology.sl_thres_rsrp_dbm=-126 --set technology.sl_prob_resource_keep=0
wilabv2xsim run nr_sbsps_highway --set technology.scheduling=sb_ds
wilabv2xsim run ieee80211p_highway
```

| | PRR at 100 m | at 300 m | at 500 m | Mean PAoI |
|---|---|---|---|---|
| SB-SPS | 0.958 ± 0.004 | 0.685 ± 0.008 | 0.528 ± 0.011 | 154 ms |
| SB-SPS, keep probability 0 | 0.955 ± 0.003 | 0.682 ± 0.005 | 0.531 ± 0.005 | 155 ms |
| SB-SPS, RSRP threshold −126 dBm | 0.982 ± 0.003 | 0.879 ± 0.005 | 0.750 ± 0.008 | 151 ms |
| SB-SPS, −126 dBm and keep probability 0 | 0.938 ± 0.004 | 0.824 ± 0.006 | 0.761 ± 0.004 | 155 ms |
| SB-DS | 0.820 ± 0.003 | 0.566 ± 0.005 | 0.454 ± 0.005 | 167 ms |
| 802.11p | 0.926 ± 0.006 | 0.809 ± 0.015 | 0.737 ± 0.015 | 109 ms |

What the numbers say:

- With periodic traffic, **SB-SPS** announces its reservations, and the
  neighbours that decode the SCI avoid them. **SB-DS** announces nothing
  beyond the current packet, so its choices are blind to the others' next
  packets, and collisions are much more frequent.
- The RSRP threshold decides which decoded reservations exclude a resource.
  At −94 dBm, the default of EN 303 798, only those of transmitters within
  about 300 m do (for an allocation of 3 subchannels); the resources
  reserved by farther nodes stay candidates, and a receiver between the two
  transmitters gets both. The PRR at 300 and 500 m is then well below that
  at −126 dBm, the value of the MATLAB regression scripts, at which every
  decoded reservation excludes; beyond 100 m it is below that of 802.11p.
- Keeping the resource with probability 0.8 makes reservations last longer
  (50 periods on average instead of 10). Resources change less often, and
  each change is a new choice that can collide with reservations the node did
  not see. At −126 dBm the gain is clear at short distance (0.98 against
  0.94 at 100 m); at −94 dBm the keep probability changes little.
- The mean PAoI is close to the 100 ms period plus the delay, plus one period
  for each lost packet. An NR packet waits for its selected slot, which can
  be anywhere in the 100 ms window; an 802.11p frame leaves within a
  millisecond when the channel is free. That is why 802.11p has the lowest
  PAoI here. A shorter window lowers the
  NR delay, at the price of fewer resources to choose from.

## A window longer than the generation interval

The preset `nr_sbds_highway` takes the arrivals of the aperiodic traffic of
TR 37.885 (Sec. 6.1.5): a packet every 50 ms plus an exponential time of mean
50 ms. Its scenario is not the one above (100 vehicles on the 2 km ring, 50
per km, NR at MCS 11 with SB-DS), so compare its rows with each other only.
It departs from the TR in two settings:

- the sizes go from 200 to 1000 bytes in steps of 200 (the TR goes up to
  2000, but at MCS 11 the 20 MHz channel carries at most 1024 bytes);
- the window and the delay budget are 100 ms, where the TR sets a latency
  requirement of 50 ms.

The window can therefore reach past the next packet, and the run warns
`CFG_NR_WINDOW_LONGER_THAN_INTERVAL`. The same with a 50 ms window and
budget:

```bash
wilabv2xsim run nr_sbds_highway
wilabv2xsim run nr_sbds_highway --set technology.t2_ms=50 --set traffic.delay_budget_s=0.05
```

| Window and budget | Packets never sent | PRR at 100 m | at 300 m | at 500 m | Mean PAoI |
|---|---|---|---|---|---|
| 100 ms | 18.2% | 0.723 ± 0.007 | 0.606 ± 0.005 | 0.569 ± 0.004 | 178 ms |
| 50 ms | 0% | 0.862 ± 0.007 | 0.695 ± 0.006 | 0.642 ± 0.006 | 138 ms |

With the 100 ms window, a packet whose slot was selected late can be
replaced by the next packet before it is sent (each node holds one packet),
and almost one packet in five is lost that way. With 50 ms, as in TR 37.885,
no transmission can be pending when the next packet arrives. The preset keeps
100 ms, and the warning makes sure such a setting is a choice.

## Reproduce with several seeds

```python
import numpy as np
from scipy import stats
import wilabv2xsim.simulation as sim

def prr_at(result, d):
    p = result.prr()
    return p["prr"][np.searchsorted(p["distance_m"], d - 5)]   # the bin [d - 10, d)

base = sim.load_config("nr_sbsps_highway", {"technology.scheduling": "sb_ds"})
values = np.array([prr_at(sim.run(base, {"simulation.seed": s}), 300) for s in range(1, 11)])
half = stats.t.ppf(0.975, len(values) - 1) * values.std(ddof=1) / np.sqrt(len(values))
print(f"{values.mean():.3f} ± {half:.3f}")
```

It needs scipy (in the `dev` and `validation` extras) and, after about half a
minute of computing, prints `0.566 ± 0.005`: the SB-DS value at 300 m of the
first table. [Validation](Validation#confidence-intervals-for-your-own-results)
explains why the interval comes from the spread between seeds.
