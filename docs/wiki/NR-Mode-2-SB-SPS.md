[Models](Models) › [NR sidelink Mode 2](NR-Mode-2) › **SB-SPS and the reselection counter**

# SB-SPS and the reselection counter

With SB-SPS a node selects a resource once and reuses it every reservation
period (RRI) for several packets. Each SCI announces the reservation, so the
neighbours that decode it exclude the resource from their own selections.

By default the reservation period is the generation period with periodic
traffic, and 100 ms with aperiodic traffic. A period different from the
generation period is allowed, with the warning `CFG_NR_RRI_NOT_PERIOD`.

## The reselection counter

![The reselection counter: one packet per period, the keep decision at C = 1, keep or reselect at C = 0](images/nr_reselection_counter.png)

When a resource is selected, a counter C is drawn uniformly in [5, 15]
(TS 38.321 Sec. 5.22.1.1). For reservation periods P shorter than 100 ms the
range is multiplied by ⌈100 / max(20, P)⌉: [10, 30] at 50 ms, [25, 75] at
20 ms.

`technology.reselection_counter: [min, max]` replaces this range with one of
your choice, used as given at any period; two equal values give a constant
counter. It is meant for studies of the counter and for
[validation cases](Validation); `CFG_NR_COUNTER_NOT_3GPP` warns when the
range is not that of the specification.

- After the last transmission of each packet, C decreases by one. A packet
  replaced after at least one transmission counts as sent.
- The packet that finds C = 1 draws the **keep decision**: keep the resource
  with probability p_keep. Its SCIs already announce the outcome: the period
  if the resource will be kept, 0 if it will be released, so the neighbours
  stop excluding it.
- The next packet finds C = 0. If the resource is kept, a new counter is drawn
  and the reservation goes on; otherwise a new resource is selected.

The figure has a packet at every occasion; occasions with nothing to send
are [below](#occasions-with-nothing-to-send).

A draw of C therefore serves C packets. With periods of 100 ms or more a
resource lasts on average 10 periods with p_keep = 0, and 50 with
p_keep = 0.8 (the largest value of the standard and the default, from
EN 303 798 Table A.2.1, row 141; other values outside 0, 0.2, ..., 0.8
are errors, except 1, which never reselects at the end of the counter and
runs with the warning `CFG_NR_KEEP_NOT_3GPP`). Shorter periods have
longer counters: at 50 ms the means are 20 and 100 periods, that is 1 s
and 5 s, as at 100 ms.

## Occasions with nothing to send

With aperiodic traffic, or a period different from the generation period, an
occasion of the reservation can go by with no packet to send. The
reservation goes on: the next packet takes its first occasion in the
packet's window, on the same subchannels. The counter does not change, since
it goes down only for packets sent. Each period in which no reserved
resource is used is an unused transmission opportunity (TS 38.321
Sec. 5.22.1.2).

`technology.sl_reselect_after` is sl-ReselectAfter of TS 38.331: after that
many unused periods in a row, from 1 to 9, the next packet reselects. By
default it is 3, the value of EN 303 798 (Table A.2.1, row 142). With
`sl_reselect_after: null` it is absent, as the standard allows (it is
optional in SL-UE-SelectedConfig): unused periods then end nothing by
themselves, but a reservation on which nothing was sent for a whole second
is dropped anyway.
With `sl_reselect_after: 1` a node reselects at the first packet after an
occasion with nothing to send, as the MATLAB version does. No SCI announced
the occasion used after skipped ones; with
`technology.sl_reevaluation_enable: not_signalled` it is [re-evaluated](Re-evaluation)
before it is used, and the half-duplex exclusion of the node's own last
transmission then always moves it.

The choice moves results. In one run of `nr_sbsps_highway` with aperiodic
traffic (50 ms plus an exponential time of mean 50 ms, period 100 ms,
seed 1), absent gives 0.030 selections per packet, the default n3 0.034 and
n1 0.19. Fewer selections do not mean a higher PRR: 0.78 at 100 m when
absent and 0.77 with n3, against 0.80 with n1, with 18% of the packets never
sent against 16%.

## Other reasons to reselect

A new selection also happens, whatever the counter, when (TS 38.321
Sec. 5.22.1.2; for the last two, its NOTE 1 and NOTE 2 leave the choice of
reselecting to the UE):

- nothing was sent on the reservation in the second before the packet;
- `sl_reselect_after` periods in a row went by with nothing sent (see
  above);
- the next occasion, or one of its reserved transmissions, falls after the
  window of the current packet (with aperiodic traffic, or a period
  different from the generation period);
- the packet needs more subchannels than the reservation has, or fewer when
  the policy for smaller packets is to reselect, an option of the simulator
  ([Resource pool](NR-Mode-2-Resource-pool#how-many-subchannels-a-packet-needs)).

## Why the keep probability matters

![Two nodes on the same resource: the collision returns every period until one of them reselects](images/nr_persistent_collision.png)

Two nodes that pick the same resource in the same period transmit in the
same slot and cannot decode each other's SCI (half duplex), so neither
moves, and receivers near both lose both packets. The collision returns
every period until one of them reselects: at the end of its counter, when
its keep draw says release. In the figure A's counter starts at 5 and B's at
7, and two periods are left out. A higher keep probability makes such a
collision last longer.

Each new selection is a choice the neighbours have not seen yet, and it can
fall on a resource reserved by a node whose SCI was not decoded. Fewer
reselections mean fewer such collisions: in [Examples](Examples), with the
RSRP threshold at −126 dBm, a keep probability of 0.8 raises the PRR at
100 m from 0.94 to 0.98. At the default threshold, −94 dBm, it changes
little there.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Scheme | `technology.scheduling: sb_sps` or `sb_ds` | `schedulingAlgorithm` 18 (SB-SPS) or 19 (SB-DS) |
| Reservation period | `technology.rri_ms`, in ms | `RRI`, in seconds |
| p_keep | `technology.sl_prob_resource_keep` (0, 0.2, 0.4, 0.6 or 0.8; default 0.8, EN 303 798; 1 with a warning) | `probResKeep` (default 0.8 with SB-SPS) |
| Counter range | from the period, as above; `technology.reselection_counter` overrides it | the same by default; `minRandValueMode4`, `maxRandValueMode4` override it |
| Unused periods | skipped; `technology.sl_reselect_after` (1 to 9, default 3; `null`: absent) ends the reservation after that many | the first packet after an unused occasion reselects (as n1); no parameter |
| Code | `nr/sidelink.py`, `nr/mode2.py` (`reselection_counter_range`) | `Mode2ResourceAllocation.m`, `findRCintervalAutonomous.m` |

---
Previous: [Sensing and selection](NR-Mode-2-Sensing-and-selection) · Up: [NR sidelink Mode 2](NR-Mode-2) · Next: [SCI and reception](NR-Mode-2-SCI-and-reception)
