[Models](Models) › **IEEE 802.11p**

# IEEE 802.11p

IEEE 802.11p (ITS-G5) is modelled as broadcast CSMA/CA on a 10 MHz channel;
another bandwidth is an error (`CFG_P11_BANDWIDTH`). The frames follow the
OFDM PHY of IEEE 802.11-2020 Clause 17 with 10 MHz channel spacing (8 µs
symbols, 13 µs slot, 32 µs SIFS), and the access follows EDCA (Clause 10)
outside the context of a BSS (OCB).

## Frames

A packet of B bytes at a given MCS lasts

```text
duration = 40 µs (preamble and SIGNAL) + ceil((8 B + 22) / bits per symbol) × 8 µs
```

with 24, 36, 48, 72, 96, 144, 192 or 216 bits per symbol for MCS 0 to 7
(BPSK 1/2 to 64QAM 3/4); the 22 bits are the SERVICE field and the tail.

B is the whole PSDU: the simulator adds no MAC header, LLC/SNAP header or
FCS. If `traffic.size` is the application payload, add them: with a QoS
data header they take about 38 bytes, so 300 bytes become 338, which last
496 µs instead of 448 µs at MCS 2. Packets above 4095 bytes, the largest
802.11 PSDU, are simulated anyway with a warning (`CFG_P11_PSDU_TOO_LONG`).

The frame is decoded if its SINR reaches a threshold from a modified Shannon
bound (Wu et al., *Sensors* 22(23):9330, 2022), `γ = 2^(η/α) − 1`, as in
[NR](NR-Mode-2-Resource-pool#the-sinr-threshold). Here η = 8 B / (duration +
110 µs) / 10 MHz is the effective throughput in bit/s/Hz, with 110 µs of
AIFS whatever `technology.aifsn`, and α = 0.37 is the implementation loss,
fixed (in NR it is a parameter, 0.4 by default).

The threshold grows with the size, because the fixed overheads (40 µs of
preamble and SIGNAL, 110 µs of AIFS) weigh less on a longer frame: from 100
to 1000 bytes, by about 2 dB at MCS 0 and 13 dB at MCS 7. This is a property
of the abstraction, which counts the overheads in η; it gives short frames at
a high MCS a low threshold. Duration and threshold:

| MCS | 100 B | 300 B | 1000 B |
|---|---|---|---|
| 0 | 320 µs, −3.8 dB | 848 µs, −2.2 dB | 2720 µs, −1.6 dB |
| 2 (default) | 184 µs, −1.8 dB | 448 µs, 0.9 dB | 1384 µs, 2.4 dB |
| 4 | 112 µs, −0.2 dB | 248 µs, 4.0 dB | 712 µs, 7.2 dB |
| 7 | 72 µs, 1.1 dB | 136 µs, 7.2 dB | 344 µs, 14.2 dB |

**Example.** 300 bytes at MCS 2: (8 × 300 + 22) / 48 = 50.5, so 51 symbols
and 40 + 51 × 8 = 448 µs. Then η = 2400 bits / (448 + 110) µs / 10 MHz =
0.43 bit/s/Hz, and γ = 2^(0.43/0.37) − 1 = 1.24, that is 0.9 dB.

## Channel access

Each node is in one of four states:

```mermaid
stateDiagram-v2
  Idle --> Backoff: packet
  Idle --> Busy: frame or energy sensed
  Backoff --> Transmitting: backoff over
  Backoff --> Idle: frame would end after the deadline
  Backoff --> Busy: channel busy (counter frozen)
  Busy --> Backoff: channel idle, packet waiting
  Busy --> Idle: channel idle, no packet
  Transmitting --> Backoff: next packet waiting
  Transmitting --> Busy: channel busy at the end
  Transmitting --> Idle: no packet
```

![AIFS and backoff, a frozen backoff, and two backoffs ending in the same slot](images/p11_channel_access.png)

- A node with a packet waits AIFS (32 µs + AIFSN × 13 µs, 110 µs by
  default) plus a random number of 13 µs slots, uniform from 0 to CW (15),
  then transmits. It draws the backoff even on an idle channel, where
  IEEE 802.11 lets a node with no backoff pending transmit as soon as the
  channel has been idle for AIFS. This choice, shared with the MATLAB
  version, adds on average CW/2 slots (97.5 µs) on an idle channel.
- **When a frame starts**, an idle node or a node in backoff becomes busy,
  locked on that frame, if it decodes the preamble (its SINR is above the
  level set by the preamble sensitivity, −100 dBm, that is −5 dB over the
  noise of a 10 MHz receiver with a 9 dB noise figure) or if the total
  received power is above the energy-detection level (−65 dBm). A node in
  backoff freezes its counter, unless its backoff ends within one slot:
  then it transmits anyway, and the two frames collide.
- A node that is receiving a frame switches to a new one if the new
  preamble starts within 4 µs of the first and its SINR, with the first
  frame counted as interference, is above the preamble level (preamble
  capture): with the default sensitivity the new frame can be up to 5 dB
  weaker.
- **When a frame ends**, each node locked on it decodes it if its SINR,
  with the interference power averaged over the frame, reaches the
  threshold. Busy nodes now locked on no frame, whose total received power
  is below the energy-detection level, sense the channel idle: those with a
  packet resume their frozen backoff (AIFS plus the remaining slots) or
  start a new one, the others become idle. The transmitter, if it has
  another packet, always draws a new backoff.

In the figure, drawn to scale with 300-byte frames at MCS 2, B transmits
first. A, in its backoff, freezes during the frame of B and resumes after
AIFS. The packet of C arrives while the channel is busy, so C waits and,
after AIFS, draws a backoff. The backoffs of A and C end in the same slot:
both transmit, and both frames are lost.

Broadcast has no acknowledgement, no retransmission and no doubling of the
contention window.

<details>
<summary>Frames that start together, and busy nodes locked on no frame</summary>

Frames that start at the same instant are handled one after the other, by
node index, so a receiver ends on the last one whose preamble it decodes. A
busy node locked on no frame, because the channel stayed busy after the
frame it was receiving or sending ended, locks on any new frame whose
preamble it decodes.

</details>

**Example.** A node that draws 4 slots on an idle channel transmits
110 + 4 × 13 = 162 µs later. If a frame it detects starts at 140 µs, two
slots have ended and the third has begun: it keeps 2 slots, since a slot
counts only once it has ended. After the busy period it waits
110 + 2 × 13 = 136 µs. A frame that starts during the AIFS leaves all 4
slots; one that starts after 149 µs is within one slot of the end, and the
node transmits anyway.

Backoffs that resume or start at the end of the same frame count their
slots from the same instant, so they end either together, and the frames
collide (A and C in the figure), or at least one slot apart, and the later
node freezes if it senses the first.

With the default sensitivity a 300-byte frame is decodable anywhere on a 2 km
highway, so energy detection rarely decides anything there; it matters when
the preamble cannot be decoded, for example with a higher preamble
sensitivity.

The defaults, AIFSN 6 and CW 15, are those of the best-effort access
category of IEEE 802.11 outside a BSS (OCB). To model another category,
set both; all the nodes use the same one.

| Access category | `aifsn` | `cw` | AIFS |
|---|---|---|---|
| Voice (AC_VO) | 2 | 3 | 58 µs |
| Video (AC_VI) | 3 | 7 | 71 µs |
| Best effort (AC_BE, default) | 6 | 15 | 110 µs |
| Background (AC_BK) | 9 | 15 | 149 µs |

## Packets and deadline

- A new packet replaces the one still waiting, which counts as lost at every
  receiver. A packet that arrives while the node is transmitting waits for
  the end of the frame.
- At the end of the backoff, a frame that could not end within the delay
  budget is not sent: the packet counts as lost. This is the same rule as
  NR; IEEE 802.11 has a similar one, the MSDU lifetime, which discards a
  packet that waited too long. With the default budget, equal to the 100 ms
  period, it acts only when the channel is overloaded: on a packet whose
  backoff ends less than one frame duration before the next packet
  arrives.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Technology | `technology.type: ieee80211p` | `Technology`: `"80211p"` |
| MCS | `technology.mcs` | `MCS_11p` |
| AIFSN, CW | `technology.aifsn`, `technology.cw` | `AifsN`, `CW` |
| Preamble sensitivity, energy detection | `technology.preamble_sensitivity_dbm`, `technology.cca_not_sync_dbm` | `sensitivity11p_dBm`, `CCAthr11p_notsync` |
| Delay budget | `traffic.delay_budget_s` | — |
| Packets not sent | `dropped_before_tx` (replaced in the buffer or expired), `RUN_PACKETS_NOT_SENT` | `Nblocked11p` (replaced only), counted per receiver in range |
| Packets expired | `expired_before_tx`, `RUN_PACKETS_EXPIRED` | — |
| Code | `ieee80211p/mac.py`, `ieee80211p/phy.py` | `MainFilesIEEE802.11p/`, `autoSINRmin11p.m`, `packetDuration11p.m` |

Not in the Python version yet: [congestion control](Congestion-control)
(DCC, CBR), EDCA access categories other than the one configured, multiple
channels, and PER curves (reception is decided by a threshold); see
[Planned models](Planned-models).

<details>
<summary>Differences of the MATLAB version</summary>

- MATLAB 7.0 does not apply the deadline yet: it sends a frame even if it
  would end after the delay budget. The change is planned
  ([Versions and porting](Versions-and-porting#what-changed-in-the-port)).
- It accepts only CW 3, 7, 15, 31 or 63; the Python version accepts any CW
  from 1.
- Its 4 µs capture window is always open, because the SINR update that runs
  just before the test (`updateSINR11p.m`) resets the instant the window
  counts from: a receiving node switches to any new frame whose preamble it
  decodes, whenever that frame starts.
- It has options that the Python version does not, for example a fixed SINR
  threshold (`sinrThreshold11p_LOS`; the default, −1000, computes it as
  above), a model that loses a frame when the interference exceeds its power
  for more than a few microseconds (`rilModel11p`, off by default), and
  back-to-back repetitions of a packet (`ITSNumberOfReplicasMax`, 1 by
  default).

</details>
