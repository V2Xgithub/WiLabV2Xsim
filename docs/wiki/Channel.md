[Models](Models) › **Channel**

# Channel

The channel gives one large-scale gain for every pair of nodes: minus the path
loss, minus the blockage, plus the shadowing. It is recomputed at every
position update (100 ms) and is constant in between. Fast fading, if enabled,
is added for each transmission.

## Path loss

With d in metres and f the carrier frequency in GHz (5.9 by default):

| Model | Loss (dB) | Notes |
|---|---|---|
| 3GPP highway (default) | 32.4 + 20 log10 f + 20 log10 d | TR 37.885 Table 6.2.1-1, highway, line of sight |
| single slope | 47.86 + 22 log10 d | model 1 of the MATLAB version, used by its regression tests |
| WINNER+ B1 | two slopes, 22.7 log10 d then 40 log10 d beyond a breakpoint (19.7 m with 1.5 m antennas) | line of sight |
| constant | the same loss for every link | validation scenarios |

The loss in dB at 5.9 GHz, with the default parameters:

| Model | 10 m | 100 m | 300 m | 500 m |
|---|---|---|---|---|
| 3GPP highway | 67.8 | 87.8 | 97.4 | 101.8 |
| single slope | 69.9 | 91.9 | 102.4 | 107.2 |
| WINNER+ B1 | 65.1 | 100.1 | 119.1 | 128.0 |

Distances below 1 m count as 1 m, and path loss, blockage and shadowing
together never give a gain above 0 dB (antenna gains and fast fading come on
top).

<details><summary>The parameters of each model, and the WINNER+ B1 formula</summary>

Single slope is L0 + 10 β log10 d, with L0 the loss at 1 m. 3GPP highway is
L0 + 20 log10 f + 10 β log10 d, with L0 = 32.4 dB before the frequency term,
so its loss at 1 m is 47.8 dB at 5.9 GHz. In both, L0 and the exponent β can
be changed.

WINNER+ B1, line of sight, with h' = antenna height − 1 m:

```text
L = 27 + 20 log10 f + 22.7 log10 d                        for d ≤ d_BP
L = 7.56 − 34.6 log10 h' + 2.7 log10 f + 40 log10 d       for d > d_BP
```

with f in GHz, and the breakpoint d_BP = 4 h'² f / c with f in Hz: 19.7 m
with 1.5 m antennas at 5.9 GHz.

</details>

## Shadowing

Log-normal, with standard deviation σ (3 dB; 0 turns it off), the same in
both directions of a link. Between two updates it evolves with the
Gudmundson model:

```text
S_new = a · S_old + sqrt(1 − a²) · N(0, σ²),   a = exp(−Δd / d_corr)
```

where Δd is the distance travelled since the last update (the larger of the
two vehicles' displacements; the MATLAB 7.0 differs, see
[In the code](#in-the-code)) and the decorrelation distance d_corr is 25 m.
Fixed nodes keep the same shadowing for the whole run.

## Blockage by vehicles (NLOSv)

![A vehicle blocks the link if its centre is within 1.5 m of the line through Tx and Rx and lies between them](images/channel_nlosv.png)

When blockage is on (it is off by default), each vehicle between transmitter
and receiver adds the same fixed loss, 6.9 dB in the MATLAB version: a choice
of the simulator, not of a standard. Vehicles are points: a vehicle blocks
the link if its centre is within 1.5 m of the line through the two nodes
and projects between them.

The loss adds up quickly: on the default highway a 300 m link along one lane
has about 5 vehicles in between (one every 60 m in each lane), so about
35 dB of blockage at 6.9 dB each.

<details><summary>What ETSI TR 103 257-1 specifies</summary>

ETSI TR 103 257-1 Sec. 5.4.2.4.1 gives one loss per blocked link, computed by
knife-edge diffraction over the blocking vehicles or drawn as
max{0 dB, a log-normal} with a mean of 5 or 9 dB up to about 540 m (the model
of TR 37.885 Sec. 6.2.1).

</details>

## Fast fading

With Rayleigh fading on, each transmission sees an independent Rayleigh
fading at each receiver (exponential power with mean 1). It is drawn again
for every transmission, also between blind retransmissions of the same
packet and also for fixed nodes.

The fading is flat: one value per transmission and receiver for the whole
band, the same for the SCI and the data. It also enters the RSRP that other
nodes sense and, in 802.11p, the preamble and carrier-sense decisions (not
in the MATLAB 7.0: [In the code](#in-the-code)).

## Received power and noise

```text
P_rx (dBm) = P_tx + G_tx + G_rx + gain + fading
```

where gain is the large-scale gain of the link in dB, P_tx = 23 dBm and the
antenna gains G_tx and G_rx are 3 dB each by default; the fading term is
there only with Rayleigh fading on. The noise is
−174 dBm/Hz + 10 log10 B + NF, with B the band of the transmission and a
noise figure NF of 9 dB: −95 dBm over the 10 MHz of 802.11p. In NR, B is the
band of the allocated subchannels; how the power is spread over them is in
[Resource pool](NR-Mode-2-Resource-pool#transmit-power).

For example, at 300 m with the 3GPP highway path loss and no shadowing:
23 + 3 + 3 − 97.4 = −68.4 dBm, 26.6 dB above the 802.11p noise. With 802.11p
at MCS 2, noise alone would stop a 300-byte packet only beyond about 5.8 km,
so on the default highway almost no packet is lost to noise.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Path loss | `channel.path_loss.model`: `3gpp_highway`, `single_slope`, `winner_b1` or `constant`; `channel.path_loss.carrier_ghz`, `channel.path_loss.l0_db`, `channel.path_loss.beta`, `channel.path_loss.antenna_height_m`, `channel.path_loss.loss_db` | `channelModel`: 0 WINNER+ B1 (the default), 1 to 3 slopes (`L0_dB`, `beta`, `d_threshold1`, `beta2`, ...), 4 3GPP highway with blockage; carrier 5.9 GHz and antenna height 1.5 m fixed in the code |
| Shadowing | `channel.shadowing_std_db`, `channel.decorrelation_m` | `stdDevShadowLOS_dB`; 25 m fixed on the highway in `computeChannelGain.m` (`stdDevShadowNLOS_dB` only for NLOS links, never on the highway) |
| Blockage by vehicles | `channel.nlosv_db_per_vehicle` (`null`: off), with any path loss | with `channelModel` 4 only, always on, 6.9 dB fixed in `computeChannelGain.m` |
| Rayleigh fading | `channel.rayleigh_fading`, NR and 802.11p, also on the sensed power | `fadingRayleigh`, NR only, not on the sensed power |
| Power and noise | `technology.tx_power_dbm`, `technology.tx_gain_db`, `technology.rx_gain_db`, `technology.noise_figure_db` | `Ptx_dBm`, `Gt_dB`, `Gr_dB`, `F_dB` |
| Code | `channel.py` | `computeChannelGain.m`, `calculateNLOSv.m`, `updateDistanceChangeForShadowing.m`, `initiateChannelModelParameters.m` |

The Python default, `3gpp_highway` without blockage, is `channelModel` 1
with `L0_dB` 47.82 (32.4 + 20 log10 5.9) and `beta` 2 in the MATLAB 7.0.

In the MATLAB 7.0, Δd in the shadowing is the change in the length of the
link since the last update, |d(t) − d(t − 100 ms)|, not the larger of the two
displacements, so vehicles driving in the same direction keep almost the
same shadowing
([Versions and porting](Versions-and-porting#other-differences-between-the-two-versions)).

Blockage of 6.9 dB per vehicle, in the Python version:

```yaml
channel: {nlosv_db_per_vehicle: 6.9}
```
