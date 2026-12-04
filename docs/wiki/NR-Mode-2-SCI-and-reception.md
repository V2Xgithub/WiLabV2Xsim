[Models](Models) › [NR sidelink Mode 2](NR-Mode-2) › **SCI and reception**

# SCI and reception

Every transmission carries two things in the same slot: the first-stage
**SCI** on the control channel (PSCCH), in the first subchannel of the
resource, and the **data** on the shared channel (PSSCH). Each receiver
decides the SCI of each transmission first, and uses the data only if it can
locate them: through that SCI or, optionally, through the SCI of the
previous transmission ([below](#blind-retransmissions)).

## The SCI

- Its SINR is measured on the first subchannel of the transmission, where the
  PSCCH lies: the power of the transmission there, over the power of every
  other transmission that covers that subchannel (another PSCCH, or the data
  of a wider allocation) plus the noise.
- It is decoded if that SINR reaches a threshold (0 dB by default).
- A node that transmits in the slot decodes nothing in it (half duplex).

A decoded SCI is what [sensing](NR-Mode-2-Sensing-and-selection) learns
from, even when the data are lost.

## The data

The data SINR is the received power over the noise plus the interference:
the part of every other transmission that falls on the same subchannels. A
transmission spreads its power evenly over its subchannels, so a node B on
L_B subchannels, L_AB of them shared with A, adds P_B · L_AB / L_B to the
interference on the data of A:

`SINR_A = P_A / (N0 · L_A + Σ_B P_B · L_AB / L_B)`

with P the received powers and N0 the noise of one subchannel. Transmissions
on other subchannels of the same slot do not interfere: in-band emission is
not modelled. With Rayleigh fading on, each transmission sees an independent
fading value at each receiver.

![Two transmissions in one slot, partly overlapping, and the power that a receiver gets on each subchannel](images/nr_interference.png)

In the figure A sends on subchannels 0 to 2 and B on 1 to 4, both for the
whole slot: the two columns are the two allocations side by side, not two
halves of the slot in time. The PSCCH of each, in black, is on its first
subchannel. A receiver gets both. On the three subchannels of A the signal
is P_A and the interference is the part of P_B on subchannels 1 and 2, two
quarters of it. The SCI of B, on subchannel 1, meets the data of A there;
the SCI of A, on subchannel 0, meets only the noise.

## Blind retransmissions

![A packet with a blind retransmission on other subchannels; the SCI of the first announces its slot and first subchannel](images/nr_retransmissions.png)

With 2 or 3 transmissions per packet, each packet is sent again in other
slots, without waiting for any feedback, on the same subchannels or on
others of the same width
([Sensing and selection](NR-Mode-2-Sensing-and-selection#the-steps)).
The SCI of each transmission announces the next one: its slot and its first
subchannel.

A receiver adds up, in linear units, the SINR of the transmissions of a
packet that it can locate, and decodes the packet when the sum reaches the
SINR threshold of the packet
([Resource pool](NR-Mode-2-Resource-pool#the-sinr-threshold)):

- by default, only the transmissions whose own SCI it decoded (TS 38.214
  Sec. 8.3 decodes the PSSCH upon detection of its SCI);
- optionally, also a transmission whose SCI it missed, if the SCI of the
  previous one announced it.

The packet counts as received at the end of the slot in which the sum
reached the threshold; that is the delay recorded in the metrics.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| SCI threshold | `technology.min_sci_sinr_db` | `minSCIsinr` |
| SCI SINR | on the first subchannel | with the power and interference of the whole allocation; on the first subchannel with `controlOverlap: true` |
| Transmissions per packet | `technology.n_transmissions` | `cv2xNumberOfReplicasMax` |
| Combining | `technology.pssch_combining`: `own` or `located` | every transmission, see below |
| In-band emission | not modelled | not modelled (`haveIBE` has no effect) |
| Rayleigh fading | `channel.rayleigh_fading` | `fadingRayleigh` |
| Code | `nr/sidelink.py` | `initLastPowerCV2X.m`, `updateSINRCV2X.m`, `elaborateFateRxCV2X.m` |

In the MATLAB 7.0, sensing uses the SCI of each transmission on its own, as
here, but the data decision does not. The receiver adds up the data SINR of
every transmission of the packet, whether or not it decoded its SCI, and
also the SCI SINR; it decodes the packet when both sums reach their
thresholds. The decision per transmission is planned
([Versions and porting](Versions-and-porting#what-changed-in-the-port)).

---
Previous: [SB-SPS and the reselection counter](NR-Mode-2-SB-SPS) · Up: [NR sidelink Mode 2](NR-Mode-2) · Next: [Re-evaluation](Re-evaluation)
