[Models](Models) › [Planned models](Planned-models) › **Priorities**

# Priorities

> Not modelled yet.

In NR sidelink every packet has a priority, from 1 (the highest) to 8,
carried by the first-stage SCI (TS 38.212 Sec. 8.3.1.1; the levels are
those of TS 23.287 Sec. 5.4.3.3). The priority enters the
[selection](NR-Mode-2-Sensing-and-selection) in three ways (TS 38.214
Sec. 8.1.4):

- the RSRP threshold depends on the priority of the packet being sent and
  on that of the sensed reservation: the resource pool lists 64 thresholds,
  one per pair (`sl-Thres-RSRP-List`);
- the share X of candidates that must survive is set per priority
  (`sl-TxPercentageList`);
- so is T2min, the smallest T2 allowed when the remaining budget is
  longer, which bounds how early the
  [selection window](NR-Mode-2-Selection-window) may end
  (`sl-SelectionWindowList`).

[Pre-emption](Pre-emption) and [congestion control](Congestion-control)
rely on it too. Today both versions give every packet the same priority, so
one RSRP threshold and one X apply to every packet.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Status | not yet | not modelled |
| RSRP threshold | one, `technology.sl_thres_rsrp_dbm` | one, `powerThresholdAutonomous` |
| X | one, `technology.sl_tx_percentage` (20% by default) | fixed at 20% in `Mode2ResourceAllocation.m` |

---
Previous: [Pre-emption](Pre-emption) · Up: [Planned models](Planned-models) · Next: [Congestion control](Congestion-control)
