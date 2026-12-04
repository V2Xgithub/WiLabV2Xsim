[Models](Models) › [NR sidelink Mode 2](NR-Mode-2) › **Resource pool and packet size**

# Resource pool and packet size

![The resource pool, slots by subchannels, with one resource of 3 subchannels, and its slot symbol by symbol](images/nr_resource_pool.png)

The channel at its subcarrier spacing has a number of PRBs given by
TS 38.101-1 Table 5.3.2-1: 51 at 20 MHz and 30 kHz, the defaults of the
Python version. It is divided into as many subchannels of a given number of
PRBs as fit, which form the resource pool; the PRBs left over are unused, as
TS 38.331 prescribes (sl-RB-Number: "The remaining RB cannot be used") and as
in the MATLAB version: with 10 PRBs per subchannel, 51 PRBs give 5
subchannels. The default subchannel follows EN 303 798 V2.1.1 (Table A.2.1,
rows 31 and 33): 10 PRBs, and 12 PRBs at 10 MHz with 30 kHz, where the 24 PRBs
make 2 subchannels of 12 (`technology.sl_subchannel_size`). Time is divided
into slots of 1, 0.5 or 0.25 ms at 15, 30 or 60 kHz. With subchannels of 10
PRBs:

| Channel | 15 kHz (1 ms slots) | 30 kHz (0.5 ms) | 60 kHz (0.25 ms) |
|---|---|---|---|
| 10 MHz | 52 PRBs, 5 subchannels | 24 PRBs, 2 | 11 PRBs, 1 |
| 20 MHz | 106 PRBs, 10 | 51 PRBs, 5 | 24 PRBs, 2 |
| 40 MHz | 216 PRBs, 21 | 106 PRBs, 10 | 51 PRBs, 5 |

A **resource** is one slot and a group of adjacent subchannels. The control
channel (PSCCH), which carries the first-stage SCI, takes 3 symbols on 10
PRBs from the start of the first subchannel (12 at 10 MHz with 30 kHz;
`technology.sl_freq_resource_pscch`): EN 303 798 sets 3 symbols, and 12
PRBs at 10 MHz, 10 at 20 MHz (rows 15 and 16); TS 38.213 Sec. 16.4 sets the
position. The rest of the resource carries the data, the second-stage SCI
and the reference signals (DMRS).

Inside the slot (TS 38.211 Sec. 8.2.1, 8.3.1.5 and Table 8.4.1.1.2-1),
symbol 0 repeats symbol 1 for the automatic gain control, and the last
symbol is a guard. A transmission has 2, 3 or 4 DMRS symbols, among those
the pool allows (`technology.sl_pssch_dmrs_time_pattern_list`; all three by
default, as EN 303 798 sets, row 19), and its SCI says which. With a PSCCH
of 3 symbols and 13 symbols for PSCCH and PSSCH, the 4 DMRS symbols of the
figure are 1, 4, 7 and 10; each takes half the subcarriers of every PRB
outside the PSCCH, 6 REs (TS 38.211 Sec. 8.4.1.1.2, configuration type 1;
the PSCCH area by TS 38.214 Sec. 8.1.2.2). For the TBS, TS 38.214
Table 8.1.3.2-1 counts the DMRS by the list of the pool, not by the
transmission: 18 REs per PRB for {2, 3, 4}, 24 for {4} alone. The model
takes that number for every transmission, in the TBS and in the SINR
threshold. The second-stage SCI starts on the first DMRS symbol, frequency
first: in the figure, at MCS 7, its 65 REs fill what the DMRS leave of
symbol 1 in the second subchannel and one PRB of the third, since the PSCCH
takes the first. [HARQ feedback](HARQ-feedback), not modelled, would take 3
more symbols (a gap, the PSFCH and its copy for the gain control), and the
10 left hold at most 3 DMRS.

## How many subchannels a packet needs

The transport block size (TBS) of an allocation follows TS 38.214
Sec. 8.1.3.2: the data resource elements (REs) left after the control
channel, the second-stage SCI and the DMRS, times the modulation order and
the code rate, quantised. A packet of B bytes takes the smallest number of
subchannels whose TBS carries 8B bits. With the default pool:

| MCS | TBS with 1 / 2 / 3 / 4 / 5 subchannels (bytes) | SINR threshold (1 to 5 subchannels) |
|---|---|---|
| 7 (default) | 111 / 269 / 437 / 592 / 752 | 6.3 to 6.6 dB |
| 12 | 177 / 453 / 704 / 976 / 1249 | 11.6 to 12.0 dB |
| 20 | 349 / 864 / 1409 / 1921 / 2433 | 23.1 to 23.5 dB |

With 24 DMRS REs per PRB, the pattern {4} of the MATLAB version, the TBS is
smaller: at MCS 7, 101 / 253 / 405 / 560 / 720 bytes. Some packets then
need one subchannel more: 450 bytes at MCS 12 take 3 subchannels instead of
2, and 600 bytes at MCS 11 take 4 instead of 3.

So a 300-byte packet at MCS 7 takes 3 subchannels. The TBS of an allocation
does not depend on the spacing, but a higher spacing gives fewer
subchannels: at 20 MHz and 60 kHz the same packet no longer fits. At
10 MHz and 30 kHz the channel has the same 24 PRBs, but the default
subchannel and PSCCH have 12 PRBs, and the TBS is 133 bytes on one
subchannel and 325 on two: the packet fits, and takes both subchannels,
the whole pool. Every slot then carries one transmission, and two vehicles
that choose the same slot always collide; the run starts with no
diagnostic. A packet that does not fit in the whole pool is a configuration
error (`CFG_NR_PACKET_TOO_LARGE`): use a higher MCS, a wider channel or
smaller packets.

<details><summary>Worked example: one subchannel at MCS 7</summary>

MCS 7 is QPSK with code rate 526/1024 = 0.514.

| Part of the resource | REs |
|---|---|
| 10 PRBs × 12 subcarriers × 12 symbols (14, minus the AGC and guard symbols; no PSFCH, as no feedback is configured) | 1440 |
| DMRS, 18 per PRB (patterns {2, 3, 4}) | − 180 |
| PSCCH, 3 symbols × 10 PRBs × 12 | − 360 |
| second-stage SCI, ⌈59 × 1.125 / (2 × 0.514)⌉: 35 bits (format 2-A) and 24 CRC bits, with the offset β = 1.125 | − 65 |
| data REs, N_RE | 835 |

N_info = 835 × 2 × 0.514 = 858 bits, which the quantisation of TS 38.214
Sec. 5.1.3.2 turns into a TBS of 888 bits, 111 bytes.

The second-stage SCI has the format 2-A of TS 38.212 Sec. 8.4.1.1, the only
one that signals a broadcast. The format 2-B (48 bits, for groupcast by
zone) took 79 REs here; the MATLAB code used it before its 7.0.

The second-stage SCI is always QPSK (TS 38.211 Sec. 8.3.1.2; its number of
REs is in TS 38.212 Sec. 8.4.4), so at a higher MCS it takes more REs than
the data around it would. It and the PSCCH are paid once per transmission,
so each further subchannel adds about 160 bytes at MCS 7. For the TBS, the
second-stage SCI is not padded to the end of its last resource block:
TS 38.214 Sec. 8.1.3.2 counts its REs with the padding γ of TS 38.212
Sec. 8.4.4 (at most 11 REs) set to 0.

</details>

## Packets of changing size

![What SB-SPS does when the next packet needs more or fewer subchannels than the reservation](images/nr_size_change.png)

Every packet carries its own size. With SB-DS that needs nothing special.
With SB-SPS the reservation has a width, and the next packet can need more
or fewer subchannels:

- more: a new selection (`technology.grow_policy: reselect`, the only
  choice);
- fewer: the reservation as it is, the rest padded
  (`technology.shrink_policy: pad`, the default), or a new selection
  (`reselect`). A padded packet occupies the whole reservation, so its power
  is spread over all the reserved subchannels.

Keeping the subchannels and lowering the MCS, instead of padding, is not
modelled. In the figure the sizes are those of the default pool at MCS 7:
200, 300 and 600 bytes take 2, 3 and 5 subchannels.

## The SINR threshold

A transmission is decoded if its SINR reaches a threshold computed for its
allocation from a modified Shannon bound:

`γ = 2^(η/α) − 1`, with `η = (TBS / N_RE) × 168 / 180`

- N_RE is the number of data REs of the allocation, so TBS / N_RE is the
  number of bits carried by each of them;
- 168 = 12 × 14 is the number of REs of a PRB in a slot, and 180 is the PRB
  bandwidth times the slot duration (360 kHz × 0.5 ms at 30 kHz, the same at
  every spacing);
- α = 0.4 is the implementation loss.

The threshold changes little with the number of subchannels, because the
code rate stays about the same, and not at all with the spacing (values in
the table above).

<details><summary>What η is, and a worked example</summary>

η is the spectral efficiency the data would have if every RE of the slot
carried them; it is not the TBS divided by the bandwidth and the duration of
the allocation.

One subchannel at MCS 7 (TBS 888 bits, N_RE = 835): η = 888 / 835 × 168 / 180
= 0.993 bit/s/Hz, so γ = 2^(0.993 / 0.4) − 1 = 4.58, or 6.6 dB.

</details>

## Transmit power

With a fixed power, a node transmits P whatever its allocation, spread over
it: each doubling of the subchannels costs 3 dB of power density. With a
fixed density, the density is that of P spread over the whole pool, so an
allocation of L of the N subchannels transmits P + 10 log10(L/N): 16 dBm for
one subchannel of 5 at P = 23 dBm.

The Python version uses the fixed power by default and MATLAB 7.0 the fixed
density; set the same mode in both to compare them
([One study, two versions](One-study-two-versions)).

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Channel, spacing, subchannel | `technology.bandwidth_mhz`, `technology.scs_khz`, `technology.sl_subchannel_size` (default 20 MHz, 30 kHz, 10 PRBs; 12 at 10 MHz with 30 kHz) | `BwMHz`, `SCS`, `sizeSubchannel` (default 10 MHz, 15 kHz, 10 PRBs; `BwMHz` only 5, 10, 20 or 100) |
| MCS | `technology.mcs` | `MCS_NR` |
| PSCCH and DMRS | PSCCH of 3 symbols × `technology.sl_freq_resource_pscch` PRBs (10; 12 at 10 MHz with 30 kHz); `technology.sl_pssch_dmrs_time_pattern_list` (default [2, 3, 4], 18 DMRS REs per PRB) | `SCIsymbols`, `nRB_SCI`, `nDMRS_NR` (3, 10 and 24 by default) |
| Larger or smaller packets | `technology.grow_policy` (`reselect`), `technology.shrink_policy` (`pad` or `reselect`) | `growPolicy`, `shrinkPolicy`; also `decreaseMCS` for a smaller packet |
| Implementation loss α | `technology.implementation_loss` | fixed at 0.4 |
| Power | `technology.tx_power_dbm`, `technology.power_mode`: `fixed_total` (default) or `fixed_psd` | `Ptx_dBm`, `FixedPdensity` false or true (default true) |
| Code | `nr/phy.py`; power in `nr/sidelink.py` | `findTBS_5G.m`, `RBtable_5G.m`, `calculateSubchannelsAndSINR_Vector.m`, `deriveCV2XResourceParams.m` |

---
Up: [NR sidelink Mode 2](NR-Mode-2) · Next: [Selection window](NR-Mode-2-Selection-window)
