[Models](Models) › [NR sidelink Mode 2](NR-Mode-2) › **Re-evaluation**

# Re-evaluation

A node selects its resources some time before it uses them. Re-evaluation
checks them again just before the SCI that first announces them, with what
the node has sensed in the meantime, and moves them if they are no longer
available (TS 38.214 Sec. 8.1.4, TS 38.321 Sec. 5.22.1.2a). It catches the
reservations announced after the selection. It cannot see a node that chose
the same resource in the same slot, whose SCI comes too late.

`technology.sl_reevaluation_enable` chooses what is re-evaluated:

- `disabled`, the default: nothing;
- `new_selections`: the resources of every new selection, as TS 38.321
  requires;
- `not_signalled`: also the SB-SPS occasion used after occasions with
  nothing to send, which no SCI announced ([below](#when)).

`false` stands for `disabled` and `true` for `new_selections`. The name
follows sl-PreemptionEnable, but it is not a field of TS 38.331: in the
standard re-evaluation always applies, except the check that NOTE 6
leaves to the UE.

## When

![Resources selected in slot n are checked again at m − T3; a reservation announced in the meantime moves the resource to m′, checked again at m′ − T3](images/nr_reevaluation.png)

The resources selected in slot n are checked again at slot m − T3, before
the SCI of slot m that first announces them. In the figure the SCI of
another node, decoded after the selection, announces a transmission in
slot m on subchannels that overlap the chosen resource: at m − T3 the
resource is no longer in S_A, so the node chooses m′, which is checked again
at m′ − T3 ([How](#how)).

T3 is the processing time T_proc,1 (TS 38.214 Table 8.1.4-2): 3, 5 or 9
slots at 15, 30 or 60 kHz, that is 3, 2.5 and 2.25 ms.

The check searches a window that begins T1 slots after it, so it relies on
T1 ≤ T_proc,1 = T3, the limit of TS 38.214 Sec. 8.1.4. A larger
`technology.t1_ms` runs, with the warning `CFG_NR_T1_ABOVE_TPROC1` (WiLab
allows up to T_proc,0 + T_proc,1). With re-evaluation on and T1 of T3 + 2
slots or more, the window of each check begins after the resource it
checks: the resource is moved at every check, until it falls within T3
slots of the check or the window ends, and the second warning
`CFG_NR_REEVAL_WINDOW_AFTER_RESOURCE` says so. In `nr_sbds_highway` with
T1 = 5 ms the packets never sent go from 19% to 61%, and the PRR at 300 m
from 0.69 to 0.35. With `--strict` both warnings stop the run unless
accepted.

- Every new selection whose first resource is more than T3 slots after the
  decision is re-evaluated: with SB-DS every packet, with SB-SPS the packets
  that reselect. A resource closer than that is not.
- One check covers the blind retransmissions too, which no SCI announces
  before the first transmission; a third is first announced by the SCI of
  the second, and TS 38.321 (NOTE 1) allows checking it early.
- The occasions of an SB-SPS reservation that an SCI has already announced
  are not re-evaluated: checking them is pre-emption.
- The first occasion used after occasions with nothing to send
  ([SB-SPS](NR-Mode-2-SB-SPS#occasions-with-nothing-to-send)) was announced
  by no SCI. TS 38.321 (NOTE 6) leaves it to the UE whether to re-evaluate
  it; `not_signalled` does, and the occasion is then moved, unless step 5a
  undoes the half-duplex exclusion ([below](#what-it-changes)).

## How

At the start of slot m − T3 the node runs the steps of
[sensing and selection](NR-Mode-2-Sensing-and-selection) again: with the
SCIs decoded up to the slot that has just ended, over the window from that
slot plus T1 to the end of the packet's window. TS 38.214 Sec. 8.1.4 (step 2,
Table 8.1.4-1) would stop the sensing T_proc,0 + 1 slots earlier, as in a
selection (see the departures in
[sensing and selection](NR-Mode-2-Sensing-and-selection#the-steps)). If one of
its resources is no longer among the candidates that survive (S_A):

- the resources not yet announced are chosen again, at random among those of
  that same S_A. TS 38.321 requires it for the resource no longer in S_A,
  and allows it for the others (NOTE 3), so that every retransmission stays
  within 31 slots of another transmission, where an SCI can announce it;
- the reselection counter and the period do not change: re-evaluation
  replaces resources of the selected grant and draws no new counter
  (TS 38.321 Sec. 5.22.1.2a, whose NOTE 3 calls this a reselection);
- the new resources have their own cut-off m′ − T3, and are re-evaluated
  again (TR 37.985 Sec. 6.3.2.2).

A run counts `reevaluations` and `reevaluation_replacements`; if S_A is
empty, the resources are kept and `reevaluation_failures` counts it.

## What it changes

It moves resources for three reasons.

- **A reservation announced after the selection falls on them**, the case
  re-evaluation is meant for. With SB-SPS and a period at least as long as
  the window this cannot happen: an SCI sent after the selection announces
  the next period, beyond the window. With blind retransmissions the SCI of
  each first transmission announces the next one, and it happens often.
- **The window left needs a lower threshold.** The steps start again from
  the configured threshold, over the window that is left. If the 20% rule
  had raised the threshold at the selection, the shorter window may not
  need it, and a reservation already known, with an RSRP between the two
  thresholds, then excludes the resource. TS 38.214 Sec. 8.1.4 prescribes
  this (step 3 starts again from the configured threshold): the resource is
  no longer in S_A. In SB-SPS with one transmission and a period at least
  as long as the window, every resource moved is moved this way.
- **The node's own transmission excludes the occasion after skipped ones**,
  with `not_signalled`. The node last used its reservation in slot
  t, then skipped k occasions, so the occasion it re-evaluates is
  t + (k + 1) RRI. It did not listen in slot t, and
  [half duplex](NR-Mode-2-Sensing-and-selection#the-steps) projects that
  slot by every period of the pool's list (TS 38.214 Sec. 8.1.4, step 5).
  (k + 1) RRI is in the list (200, 300, ... ms with a period of 100 ms), so
  the slot of the occasion is excluded on every subchannel, and the
  occasion is moved unless step 5a undoes the half-duplex exclusion.
  TS 38.214 prescribes this too: while it transmitted in slot t, the node
  could not hear another node that transmitted in the same slot and
  reserved with that period. In two runs of `nr_sbsps_highway` with
  aperiodic traffic, all 5294 re-evaluations after skipped occasions moved
  the occasion; in a shorter run without the half-duplex exclusion, 76% of
  the occasions would have stayed. Re-evaluating after skips therefore
  moves the reservation after every skip, and keeps the reselection
  counter.

Five seeds of each case, off and on (difference ± standard error over the
seeds). The runs predate the switch to the defaults of EN 303 798 on 30
November 2026: they used an RSRP threshold of −126 dBm, a keep probability
of 0, no `sl_reselect_after` and 24 DMRS resource elements per PRB. The
effect of the threshold is below, under *With a higher threshold*.

| Case | Selections moved | PRR at 100 m | PRR at 300 m |
|---|---|---|---|
| `nr_sbsps_highway` (periodic) | 0.16% | +0.002 ± 0.005 | −0.000 ± 0.002 |
| the same, aperiodic traffic | none | unchanged | unchanged |
| the same, aperiodic, `not_signalled` | 13.5% of the packets | −0.015 ± 0.003 | +0.006 ± 0.003 |
| the same, 300 vehicles/km | 4.8% | −0.006 ± 0.002 | +0.003 ± 0.002 |
| `nr_sbds_highway` (one transmission) | none | unchanged | unchanged |
| the same, two transmissions | 29% | −0.041 ± 0.003 | +0.014 ± 0.002 |
| the same, two transmissions, 300 vehicles/km | 60% | +0.053 ± 0.001 | +0.028 ± 0.001 |

In `nr_sbds_highway` with two transmissions the PRR at 100 m falls because
of the buffer, not of the channel. The window of the preset (100 ms) is
longer than its shortest generation interval (50 ms), and a packet still
waiting when the next one arrives is replaced
([Selection window](NR-Mode-2-Selection-window)). The resources chosen
again lie in the part of the window that is left, so the transmissions
start 5 ms later on average, and the packets never sent go from 15.9% to
21.4%. Without that overlap, re-evaluation raises the PRR at every
distance:

| `nr_sbds_highway`, two transmissions | Selections moved | PRR at 100 m | PRR at 300 m |
|---|---|---|---|
| periodic traffic, 100 ms | 44% | +0.028 ± 0.002 | +0.082 ± 0.004 |
| aperiodic traffic, window and budget of 50 ms | 36% | +0.021 ± 0.002 | +0.075 ± 0.003 |

Re-evaluating after skips lowers the PRR at 100 m of `nr_sbsps_highway`
with aperiodic traffic in the same way: its window is also 100 ms and its
shortest interval 50 ms, the occasions moved lie later in the window, and
the packets never sent go from 17.7% to 20.3%.

**Near the end of the window.** A resource chosen late in the window is
checked over the little window that is left, so the replacement has few
candidates. In `nr_sbds_highway` with two transmissions, the window left at
a check is 108 slots in the median, but 35 slots or fewer in one check out
of ten, with about 50 candidates or fewer (36 at 300 vehicles/km). In two
runs of each case S_A was never empty and no replacement lost a
transmission; a moved transmission goes about 20 ms later.

**With a higher threshold.** The numbers above depend on the initial RSRP
threshold. At −126 dBm, the threshold of the tables, every decoded SCI
excludes. At −94 dBm, the value of ETSI EN 303 798 V2.1.1 (SL-Thres-RSRP 18)
and the default since 30 November 2026, 63% of the
reservations sensed in `nr_sbds_highway` are below the threshold and
exclude nothing:

- up to 300 vehicles/km no selection needs a higher threshold, so the
  threshold restart moves nothing (at −126 dBm it moves 0.16% of the
  selections of `nr_sbsps_highway`, 4.8% at 300 vehicles/km). At 600 and
  1000 vehicles/km the threshold rises again in most selections, and the
  restart moves 3–4% of the checks at either threshold;
- in `nr_sbds_highway` with two transmissions re-evaluation moves 9.8% of
  the selections instead of 29%, the PRR at 100 m no longer falls
  (−0.001 ± 0.006 over five seeds) and at 300 m it rises by
  0.021 ± 0.003;
- the occasion after skipped ones is moved every time at either threshold:
  the half-duplex exclusion does not depend on the RSRP.

A check costs about as much as a selection. With it on, a run takes 16–18%
longer with SB-DS and 5–6% longer with SB-SPS.

## Try it

```bash
wilabv2xsim run nr_sbds_highway --set technology.n_transmissions=2 --set technology.sl_reevaluation_enable=new_selections
```

In Python, with and without it:

```python
import wilabv2xsim.simulation as sim

for mode in ("disabled", "new_selections"):
    r = sim.run("nr_sbds_highway", {"technology.n_transmissions": 2,
                                    "technology.sl_reevaluation_enable": mode})
    c = r.metrics.counters
    print(f"{mode:15s} checks {c.get('reevaluations', 0):5d}  moved {c.get('reevaluation_replacements', 0):5d}  "
          f"PRR within 300 m {r.metrics.prr_within(300):.3f}")
```

It prints, in a few seconds:

```text
disabled        checks     0  moved     0  PRR within 300 m 0.749
new_selections  checks  9678  moved  2768  PRR within 300 m 0.739
```

The run also warns that the window of the preset is longer than its
shortest generation interval: that overlap is what makes the PRR fall
[above](#what-it-changes).

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Switch | `technology.sl_reevaluation_enable`: `disabled` (default), `new_selections`, `not_signalled` | `resourceReEvaluation` (default `false`), with `reEvaluationMode`: `standard` (default; the new data indicator, set at a selection), `afterEmpty`, `always`, `retransmissions` |
| Occasions after skipped ones | `not_signalled` | `afterEmpty`; `always` and `retransmissions` also check resources already announced, which is pre-emption, and have no counterpart |
| T3 | T_proc,1, from the subcarrier spacing | `T3autonomousMode`, in ms (default 3) |
| Status | modelled | not applied: the condition that starts a re-evaluation is commented out in `Mode2ResourceAllocation.m`, so `resourceReEvaluation = true` changes nothing in the results; with it, `reEvaluationMode = "retransmissions"` or `cv2xNumberOfReplicasMax` above 2 stops the run with an error |
| Code | `nr/sidelink.py` (`_reevaluate`), `nr/mode2.py` (`candidate_set` for steps 1 to 7, `choose` for the random choice) | — |

---
Previous: [SCI and reception](NR-Mode-2-SCI-and-reception) · Up: [NR sidelink Mode 2](NR-Mode-2) · Next: [Pre-emption](Pre-emption)
