[Models](Models) › [Planned models](Planned-models) › **Pre-emption**

# Pre-emption

> Not modelled yet.

Pre-emption extends the check of [re-evaluation](Re-evaluation) to
resources already announced. T3 slots before such a resource, if a node with
a higher [priority](Priorities) has reserved an overlapping resource and is
received above the RSRP threshold (the final one of the steps run for this
check, after their 3 dB increases), the node replaces that resource with
another one (TS 38.214 Sec. 8.1.4, TS 38.321 Sec. 5.22.1.2a). The resource pool turns it
on with `sl-PreemptionEnable`, either for every higher priority or only for
those above a configured level. It needs priorities, which neither version
models yet.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Status | not yet | not modelled |

---
Previous: [Re-evaluation](Re-evaluation) · Up: [Planned models](Planned-models) · Next: [Priorities](Priorities)
