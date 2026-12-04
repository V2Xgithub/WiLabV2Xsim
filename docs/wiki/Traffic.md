[Models](Models) › **Traffic**

# Traffic

Every packet has its own generation time, size and deadline. Interval and size
are chosen independently, so any interval model works with any size model.

![Periodic and aperiodic generation, with the first packet in the start window](images/traffic_timeline.png)

## When

- **Periodic** (default): every 100 ms.
- **Aperiodic**: a minimum interval plus an exponential time, 50 ms + 50 ms
  on average, as in TR 37.885 Sec. 6.1.5 (aperiodic Model 1).

The first packet of each node is generated at a random time in [0, 1 s), as
in the MATLAB version. The nodes thus enter the channel gradually, and each
one sees the reservations of those already in; if they all started together,
their first SB-SPS selections would be almost blind. During that first second
the load is lower, so the warm-up, whose packets are not counted, should last
at least as long as this start window (both are 1 s by default). The figure
is to scale, with the default intervals.

## How large

- **Fixed** (default): 300 bytes.
- **Uniform steps**: uniform over a range, in steps; TR 37.885 Sec. 6.1.5
  uses 200 to 2000 bytes in steps of 200 (aperiodic Model 1).
- **Choice**: one of a few sizes with given probabilities, drawn
  independently for each packet; for example 190 bytes without the
  low-frequency container (probability 0.8) or 300 bytes with it (0.2), as
  for CAMs that carry it in one packet out of five.

The size is that of the packet at the MAC: it enters the transport block as
it is, so it includes the headers of layer 2. EN 303 798 configures SDAP,
PDCP and RLC (Table A.2.1, rows 92, 106 and 108); they are not modelled.

The TR 37.885 traffic needs room. Its largest packets do not fit the default
NR carrier of the Python version: at 20 MHz and MCS 7, about 750 bytes at
most (error `CFG_NR_PACKET_TOO_LARGE`). Its packets can come 50 ms apart,
before the end of a 100 ms selection window, and a packet not yet sent is
then replaced by the next one (warning `CFG_NR_WINDOW_LONGER_THAN_INTERVAL`).
The preset `nr_sbds_highway` uses this traffic with sizes up to 1000 bytes at
MCS 11 ([Examples](Examples#a-window-longer-than-the-generation-interval)).

## Deadline

The delay budget (100 ms by default): a packet must be received within it. In
NR no transmission ends after it ([Selection window](NR-Mode-2-Selection-window));
in 802.11p a frame that would end after it is not sent
([IEEE 802.11p](IEEE-802.11p#packets-and-deadline)).

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Interval | `traffic.interval`: `periodic` (`period_s`) or `aperiodic` (`min_interval_s`, `mean_extra_s`) | `pckGenParams`: `generationModel` `periodic` (`generationInterval`) or `aperiodic_3GPP` (`generationIntervalDeterministic`, `generationIntervalRandom`) |
| Size | `traffic.size`: `fixed` (`bytes`), `uniform_steps` (`min_bytes`, `step_bytes`, `max_bytes`) or `choice` (`values`, `probabilities`) | `pckGenParams`: `pckSizeGenerationModel` `fixed` (`packetSizeBytes`), `random` (`minPacketSizeBytes`, `maxPacketSizeBytes`), or sizes from a trace of CPMs, `CPMtraces` or `CPMinterpolated` (`CPMFileName`; no trace file comes with the code); no `choice` |
| Start window | `traffic.start_window_s` | fixed at 1 s (`mainInit.m`) |
| Warm-up | `simulation.warmup_s` | — |
| Delay budget | `traffic.delay_budget_s` | — |
| Code | `traffic.py` | `initiatePacketGenerationParameters.m`, `handlePacketGeneration.m`, `mainInit.m` |

The MATLAB `random` size draws whole bytes from the minimum to the maximum
minus one: in the Python version, `uniform_steps` with `step_bytes: 1` and
`max_bytes` one less. Steps of 200 bytes have no MATLAB setting.
