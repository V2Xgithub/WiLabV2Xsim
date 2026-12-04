[Models](Models) › [Planned models](Planned-models) › **HARQ feedback**

# HARQ feedback

> Not modelled yet.

With unicast and groupcast, a receiver can answer each transmission on the
physical sidelink feedback channel (PSFCH) with an ACK or a NACK (in
groupcast, possibly only NACKs), and the transmitter sends the packet again
only when it is needed (TS 38.213 Sec. 16.3, TS 38.321 Sec. 5.22.1.3). Both
versions model broadcast, which has no feedback: a packet can only be
repeated blindly, a fixed number of times
([SCI and reception](NR-Mode-2-SCI-and-reception#blind-retransmissions)).
With feedback configured, PSFCH occasions come every 1, 2 or 4 slots
(`sl-PSFCH-Period`) and take 3 symbols. The transport block size leaves
those symbols out, also in slots without PSFCH when the SCI says so, so that
it does not depend on the slot (TS 38.214 Sec. 8.1.3.2,
[Resource pool](NR-Mode-2-Resource-pool)).

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| PSFCH symbols in the TBS | 0 (`psfch_symbols` in `nr/phy.py`) | 0 (`nSymPSFCH` in `findTBS_5G.m`) |
| Feedback | — | — |

---
Previous: [Congestion control](Congestion-control) · Up: [Planned models](Planned-models) · Next: [LTE-V2X](LTE-V2X)
