[Models](Models) › [Planned models](Planned-models) › **Congestion control**

# Congestion control

> Not in the Python version, by choice for now: the effects of the access
> layer are studied one at a time, and congestion control will come later.
> EN 303 798 V2.1.1 makes it mandatory (clause 4.4). MATLAB 6.2 applies it;
> MATLAB 7.0 measures CBR and CR but stops if DCC is turned on.

Each node measures how busy the channel is and adapts its transmissions to
it.

- **NR and LTE sidelink**: the node measures the channel busy ratio (CBR,
  the share of subchannels whose received power is above a threshold, over
  the last 100 ms or 100 slots) and its own channel occupancy ratio (CR, the
  share of subchannels it used or has been granted, over 1 s or 1000
  slots); NR defines them in TS 38.215 Sec. 5.1.27 and 5.1.26. For each
  [priority](Priorities) k, the CR summed over the packets of priority k or
  lower must not exceed a limit set for the measured CBR (`sl-CR-Limit`,
  TS 38.214 Sec. 8.1.6; LTE: TS 36.213 Sec. 14.1.1.4B). How to meet it is up
  to the node: for example fewer retransmissions, a higher MCS or dropped
  packets.
- **802.11p**: decentralized congestion control (DCC, ETSI TS 102 687)
  adapts the packet rate or the transmission parameters to the CBR.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| CBR and CR | — | measured by default: `cbrActive`, `crActive`, `cbrSensingInterval`, `crSensingInterval` |
| Congestion control | — | `dcc_active`, `cv2xCbrFactor`. MATLAB 6.2 applies them, with `dcc_active = true` by default; in 7.0 the default is `false`, and `true` stops the run |
| Code | — | `MatCBRcalculations/` |

<details><summary>What MATLAB 6.2 does, and why 7.0 stops</summary>

In 6.2 a C-V2X node keeps its CR below the limits of ETSI TS 103 574
V1.1.1 for PPPP 3 to 5 (clause 4.4, Table 1), taking CAMs as PPPP 5,
scaled by `cv2xCbrFactor`, with fewer retransmissions and longer
intervals between packets; an 802.11p node lengthens the interval between
its packets when the CBR exceeds 0.62. In 7.0, with `dcc_active = true`,
`cbrUpdateCV2X.m` stops with `error('to be checked')` (C-V2X), and
`cbrUpdate11p.m` reads `phyParams.tPck11p`, which 7.0 moved to
`ieee11pParams` (802.11p).

</details>

---
Previous: [Priorities](Priorities) · Up: [Planned models](Planned-models) · Next: [HARQ feedback](HARQ-feedback)
