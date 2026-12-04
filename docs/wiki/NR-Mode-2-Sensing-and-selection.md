[Models](Models) › [NR sidelink Mode 2](NR-Mode-2) › **Sensing and selection**

# Sensing and selection

Every node keeps listening. When it decodes the SCI of another node, it
remembers which resources that SCI announces and how strong it was (the
RSRP). When it has to choose a resource, it excludes those that look taken
and picks one of the rest at random.

![Steps 1, 5 and 6 of TS 38.214 Sec. 8.1.4, from the sensing window to the candidates of the selection window, and the random choice of the MAC](images/nr_sensing_selection.png)

## The steps

The physical layer runs the steps of TS 38.214 Sec. 8.1.4, numbered here as
there, and reports the set S_A of the candidates left; the MAC then chooses
in it (TS 38.321 Sec. 5.22.1.1).

- **Step 1, candidates**: every slot of the
  [selection window](NR-Mode-2-Selection-window), with every position of the
  needed number of adjacent subchannels. Their number is M_total.
- **Steps 2 to 4**: the sensing window (1100 ms by default), the RSRP
  threshold, and S_A, which starts as all the candidates.
- **Step 5, half duplex**: a node cannot listen while it transmits, so it
  does not know what was announced in those slots. Each slot in which it
  transmitted during the sensing window is projected forward by each period
  of the pool's list (50, 100, 200, ..., 1000 ms in both versions), and the
  projected slots are excluded on every subchannel. With SB-SPS, candidates
  whose future periodic occurrences would fall on such a slot are excluded
  too.
- **Step 5a, fallback**: if fewer than X% of the M_total candidates are left
  (X = 20%), step 5 is undone. Without it a short window could be excluded
  whole. A run counts these selections (`half_duplex_undone` in the
  summary, info `RUN_HALF_DUPLEX_UNDONE`).
- **Step 6, SCI exclusion**: the resources announced by the SCIs decoded in
  the sensing window are projected into the window and excluded if their
  RSRP is above the threshold (−94 dBm per resource element by default, the
  value of EN 303 798 Table A.2.1, row 43).
- **Step 7, threshold**: if fewer than X% of the M_total candidates survive,
  the threshold rises by 3 dB and the steps from 4 are repeated (steps 5
  and 5a do not depend on the threshold, so only step 6 changes). Step 5a
  leaves at least that many candidates, so a high enough threshold always
  ends the loop, if it is finite: at −∞ the threshold cannot rise, and the
  selection chooses among what the first pass leaves.
- **The choice, by the MAC**: one resource of S_A, uniformly at random. Each
  blind retransmission is drawn the same way among the resources of S_A in
  the other slots within 31 slots of those already chosen, on any
  subchannels; if none is left, the packet gets fewer transmissions.

In the figure, the first row shows the candidates of step 1: with 5
subchannels and L = 3 there are three positions in each slot, 0–2, 1–3 and
2–4. The second shows step 5: the node sent on 3 subchannels, but it could
not listen to any of the slot, and the slot is projected by two periods of
the list. The third shows step 6 on top of step 5, with L = 1 to keep it
readable: an SCI above the threshold excludes the resource it announces,
one below is ignored, and the MAC draws one of the green candidates.

With [re-evaluation](Re-evaluation) on, steps 1 to 7 run again T3 slots
before the chosen resources are first announced, and a resource no longer
in S_A is chosen again.

<details><summary>More on steps 5 and 6 and on the choice, and the departures from TS 38.214</summary>

- **Step 5.** The list is the pool's sl-ResourceReservePeriodList. When one
  of its periods is shorter than T2 and the slot is at most one period
  before n, the slot is projected several times, one period apart. The list does
  not follow the reservation period in use: a period of 20 ms, for example,
  is not in it.
- **Step 6.** TS 38.214 Sec. 8.1.4 (step 6 c) also checks the candidate's
  own later occurrences, one period apart, against these reservations.
  Neither version does: with one period for every node, as in the
  simulator, that check would exclude nothing more, except with blind
  retransmissions and a period of 30 slots or less.
- **Step 6, announced retransmissions.** An SCI with a period counts as
  received again one period later, with every resource it indicates
  (TS 38.214 Sec. 8.1.4, step 6 c, and Sec. 8.1.5): the retransmission it
  announces repeats with it, on its own subchannels. A node so excludes the
  next occurrence of a retransmission even if it did not decode the SCI
  sent on it. The copy does not count as received again in its turn: an
  SCI that is not heard again stops excluding after one period (after
  several, as in the example below, when its period is shorter than T2).
  Each reservation counts with the RSRP of its own SCI, and a candidate is
  excluded if one of those that overlap it is above the threshold. The
  MATLAB 7.0 repeats only the resource the SCI was sent on and excludes the
  announced retransmission once, in its slot: there a node learns the later
  occurrences of a retransmission only from the SCI sent on it.
- **The choice.** A retransmission need not be on the subchannels of the first
  transmission: TS 38.321 Sec. 5.22.1.1 draws its time and its frequency
  among the resources left, as long as an earlier SCI can indicate it. The
  SCI of the transmission before it gives its slot, up to 31 slots later,
  and its first subchannel; the width is the same for all the transmissions
  of a packet (TS 38.212 Sec. 8.3.1.1, TS 38.214 Sec. 8.1.5). With 5
  subchannels the two fields take 5 and 4 bits. Each SCI announces one
  later transmission (sl-MaxNumPerReserve = 2).
- **Step 2, end of the sensing window.** TS 38.214 Sec. 8.1.4 uses the SCIs
  decoded in [n − T0, n − T_proc,0), with T_proc,0 of 1, 1 and 2 slots at
  15, 30 and 60 kHz (Table 8.1.4-1). The Python version decides at the end
  of slot n and uses every SCI decoded up to slot n included, T_proc,0 + 1
  slots more: it does not model the time the node needs to process what it
  has sensed. The same holds for [re-evaluation](Re-evaluation), whose n
  is the slot that has just ended.

</details>

**Example.** At 30 kHz, with T1 of one slot, T2 = 100 ms and a budget of
100 ms, a packet generated in slot n has the window n + 1 to n + 199. In
slot n − 60, 30 ms earlier, the node decoded an SCI that reserves
subchannels 3 and 4 every 100 ms. The reservation is projected once, to
slot n + 140, and the candidates there that overlap subchannels 3 and 4 are
excluded. Had the SCI announced 50 ms, it would be projected twice, to
n + 40 and n + 140: a period shorter than T2 repeats inside the window when
the SCI is at most one period old. If instead the node itself had
transmitted in slot n − 60, the 50 and 100 ms periods would exclude slots
n + 40 and n + 140 on every subchannel.

With a finite threshold, steps 5a and 7 make sure that some candidates
always survive. A selection fails only when the window holds no slot, for
example when the delay budget is not longer than T1 (the warning
`CFG_NR_EMPTY_WINDOW` says so before the run), or, at a threshold of −∞,
when decoded SCIs announce every candidate left. The packet is then not
sent, and the failures are counted
(`selection_failures` in the summary, warning `RUN_SELECTION_FAILURES`).

## Difference from LTE-V2X

LTE-V2X (TS 36.213 Sec. 14.1.1.6) excludes candidates in the same way in
its steps 5 to 7 (subframes not monitored, decoded SCIs, threshold raised
by 3 dB) and is left with the set S_A. Then it does two more things, which
NR does not do.

**Step 8, the metric.** It measures the S-RSSI in every subframe of the
sensing window, and gives each candidate left the metric E: the linear
average of the values measured on its subchannels 100 ms apart before it
(one period apart, for shorter periods).

![LTE-V2X gives each candidate left the average of the S-RSSI measured one period apart before it; NR measures no S-RSSI for the selection](images/nr_sensing_average.png)

**Step 9, the ranking.** It moves the candidates with the smallest E from
S_A to a second set, S_B, until S_B holds 20% of M_total: of all the
candidates of the window, not of those left. The MAC draws in S_B. The
literature calls the two sets L1 and L2.

![LTE-V2X ranks the candidates left by E and passes on to the MAC those with the smallest E, as many as 20 % of all the candidates; NR passes on all the candidates left, in no order](images/nr_candidate_lists.png)

NR (TS 38.214 Sec. 8.1.4) has neither the metric nor the ranking: it
reports S_A, and the MAC draws among all the candidates left. Its X% is
only the least that step 7 leaves in S_A, while the 20% of LTE-V2X is both
that and the size of S_B. The ranking was meant to account for
transmissions whose SCI was not decoded (TR 37.985 Sec. 5.2.2.2). RAN1
agreed not to apply it to NR (meeting #99, November 2019). The agreement
gives no reason; one argument of that discussion was aperiodic traffic,
for which the energy of the past periods does not tell what comes next. A
transmission that is not repeated raises E of a resource that will be
free: the candidate followed in the two figures ends last in the ranking.
The [LTE-V2X](LTE-V2X) model is planned.

## What a node can and cannot know

- It learns of a reservation only if it decodes the SCI that announces it.
  An SCI lost to interference or distance is a reservation it will not
  avoid.
- With SB-DS each SCI announces only the next transmission of the same
  packet, if there is one. With one transmission per packet there is nothing
  to exclude, and the choice is random apart from half duplex: the
  [Validation](Validation) tests compare it with slotted ALOHA.
- The RSRP threshold decides how far away a reservation still counts: a
  higher threshold excludes only the strong, close ones. The default,
  −94 dBm, is above the noise per resource element (about −120 dBm at
  30 kHz with a 9 dB noise figure): on the default highway a reservation
  on 3 subchannels is excluded only if its transmitter is within about
  300 m. The value of the MATLAB regression scripts, −126 dBm, kept by the
  `wilab_benchmark` presets, is below the noise, while an SCI is decoded
  only above it (SCI threshold 0 dB): there the first pass excludes every
  decoded reservation, and distance matters only once step 7 has raised
  the threshold (`threshold_increases` in the [summary](Results#the-summary)).
- `sl_thres_rsrp_dbm` takes the values of SL-Thres-RSRP (TS 38.331):
  −128 to 0 dBm in steps of 2, `-.inf` and `.inf`. With `.inf` no sensed
  SCI excludes anything; with `half_duplex_exclusion: false` too, the
  selection is random among all the resources of the window (sensing off).
  With `-.inf` every resource a decoded SCI announces is excluded, whatever
  its RSRP; the threshold cannot rise, so the selection chooses among what
  is left, fewer than X% of the candidates too, and fails if nothing is
  left: it never goes back to the whole window.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Half-duplex exclusion | `technology.half_duplex_exclusion` | always on |
| X% | `technology.sl_tx_percentage` (20, 35 or 50; default 20) | fixed at 20% |
| Sensing window | `technology.sl_sensing_window_ms` (100 or 1100; default 1100) | fixed at 1100 ms |
| RSRP threshold | `technology.sl_thres_rsrp_dbm` (default −94 dBm, EN 303 798) | `powerThresholdAutonomous` (default −64 dBm; even values from −128 to −2) |
| Retransmissions | on any surviving resource within 31 slots of those already chosen | the same |
| Code | `nr/mode2.py` (`select_resources`) | `Mode2ResourceAllocation.m`, `resourceExclusion.m`, `resourceExclusionPersistent.m`, `SCIexclusion.m` |

---
Previous: [Selection window](NR-Mode-2-Selection-window) · Up: [NR sidelink Mode 2](NR-Mode-2) · Next: [SB-SPS and the reselection counter](NR-Mode-2-SB-SPS)
