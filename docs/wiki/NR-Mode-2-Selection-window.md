[Models](Models) › [NR sidelink Mode 2](NR-Mode-2) › **Selection window**

# Selection window

A packet generated at time g, during slot n, can be transmitted in the slots
from n + T1 up to n + T2, as long as they end within the delay budget:

![The selection window, which ends at the last slot that ends within the delay budget, and the next packet of the same node](images/nr_selection_window.png)

- The packet reaches the MAC at the end of slot n, so the window starts at
  least one slot later. T1 is therefore at least one slot:
  0 and one slot give the same window.
- T2 bounds the slot in which a transmission **starts**: the
  last slot of the window is the last one that starts by g + T2.
- The delay budget bounds the **reception**: no transmission ends after
  g + budget. The budget is the delay from the sending to the receiving node
  (TS 23.287 Sec. 5.4.3.4), and TS 38.214 Sec. 8.1.4 (step 1) requires T2
  not to exceed the remaining budget, so the window ends at whichever comes
  first.

In the figure T2 and the budget are equal, as by default. The slot that
starts just before g + T2 ends after g + budget, so the window ends one slot
earlier, at n + T2 − 1. In the upper row the window is shorter than the
generation interval, and the packet is sent before the MAC takes the next
one; in the lower row it is longer, and the next packet can replace this one
before it is sent.

By default T1 = 0.5 ms, T2 = 100 ms and the delay budget is 100 ms. T1 and
T2 are rounded to whole slots: 0.5 ms is one slot at 30 kHz and two at
60 kHz; at 15 kHz it counts as one slot of 1 ms.

**Example.** At 30 kHz (slots of 0.5 ms), a packet generated at 10.3 ms is in
slot 20. With T1 of one slot, T2 = 100 ms and a budget of 100 ms the window is
slots 21 to 219. Slot 220 starts at 110.0 ms, before g + T2 = 110.3 ms, but it
ends at 110.5 ms, after the budget. With T2 = 50 ms the window is slots 21 to
120.

## One packet at a time

Each node holds one packet. When the next packet of the same node reaches the
MAC while the previous one is still waiting, or between its blind
retransmissions, the new one takes its place:

- a packet that never went on air counts as lost at every receiver
  (`dropped_before_tx` in the summary);
- a packet replaced between retransmissions keeps the outcome of the
  transmissions already made, and the others are dropped
  (`replaced_before_completion`).

With the rules above this cannot happen as long as min(T2, budget) is not
longer than the generation interval (the upper case of the figure): every
transmission of a packet ends before the MAC sees the next packet, at the
end of the slot in which that packet is generated. A longer window is
allowed, because studying it can be the point, and the warning
`CFG_NR_WINDOW_LONGER_THAN_INTERVAL` says what will happen. With aperiodic
traffic the interval that counts is the shortest one, `min_interval_s`.

[Examples](Examples#a-window-longer-than-the-generation-interval) shows the
effect with the preset `nr_sbds_highway`, whose packets come at least 50 ms
apart (the aperiodic traffic of TR 37.885). With the preset's 100 ms window
and budget, 18% of the packets are replaced before they are sent. With
50 ms, the latency that TR 37.885 Sec. 6.1.5 sets for this traffic, no
packet is.

## Choosing T1 and T2

TS 38.214 Sec. 8.1.4 (step 1) leaves T1 and T2 to the implementation,
within limits: T1 up to T_proc,1 (3, 5 or 9 slots at 15, 30 or 60 kHz,
Table 8.1.4-2), and T2 from T2min (1, 5, 10 or 20 ms, configured per
priority) up to the remaining budget, or equal to the budget when it is not
longer than T2min. The Python version accepts any value and reports the
unusual cases before the run ([Diagnostics](Diagnostics#nr-sidelink)). T2
below T2min, 20 ms in EN 303 798, with a budget of at least 20 ms gives the
warning `CFG_NR_T2_BELOW_T2MIN`. T1 above T_proc,1 gives a warning, and with
[re-evaluation](Re-evaluation#when) on, from T3 + 2 slots, a second one.

A longer window gives more resources to choose from, but a longer delay: the
resource is drawn at random in the window, so the mean delay is about half
of it, about 50 ms with T2 = 100 ms.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| T1, T2 | `technology.t1_ms`, `technology.t2_ms` | `T1autonomousMode`, `T2autonomousMode`, in ms (T1 0.5 by default, 1 at 15 kHz; T2 100 by default, from 20 to 100) |
| Delay budget | `traffic.delay_budget_s` | none: the last slot is the last one that **ends** by g + T2 |
| Code | `nr/mode2.py` (`selection_window`) | `Mode2ResourceAllocation.m` |

The MATLAB 7.0 window is the Python one with `traffic.delay_budget_s` equal
to T2, so the two agree with the defaults (T2 = budget = 100 ms). With T2 at
least one slot shorter than the budget, the MATLAB window ends one slot
earlier: slots 21 to 119 in the example with T2 = 50 ms.

---
Previous: [Resource pool and packet size](NR-Mode-2-Resource-pool) · Up: [NR sidelink Mode 2](NR-Mode-2) · Next: [Sensing and selection](NR-Mode-2-Sensing-and-selection)
