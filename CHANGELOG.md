# Changelog

All notable changes to the Python version of WiLabV2Xsim are listed here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and the project uses [semantic versioning](https://semver.org/); the beta
releases before 7.0 may still change the interfaces.

## [Unreleased]

### Added

- `wilabv2xsim --version` prints the version of the package.

### Fixed

- The NR Mode 2 selection follows TS 38.214 Sec. 8.1.4 in six cases at its
  edges, which the differential test of the selection against an
  implementation written from the standard alone found: an RSRP equal to
  the threshold no longer excludes (step 6 b, "higher than"); the sensing
  window starts at n − T0, not one slot later (step 2); step 5 projects the
  slots not monitored with the T2 of step 6, counted from n; with SB-SPS
  every repetition of a candidate is checked against them, not only those
  within T0 of the decision; step 7 raises the threshold as far as it takes,
  not 40 times at most (`Mode2Params.max_threshold_steps` is gone); the age
  of a sensed reservation, and of a slot not monitored, is counted from n,
  not from n + 1 as in WiLab. The results of the presets do not change: the
  cases need an RSRP exactly on the 3 dB grid, the sensing window of 100 ms,
  an unusual T2, an RSRP above −11 dBm per resource element, or an SCI
  exactly one period old whose next reservation its node announces again
  in slot n, an SCI that the simulator also uses.

## [7.0.0b1] - 2026-12-02

### Added

- First public release of the Python version, which becomes the official
  version of WiLabV2Xsim with 7.0: event kernel with integer time, IEEE
  802.11p broadcast MAC, 5G NR sidelink Mode 2 with SB-SPS and SB-DS,
  channel models (3GPP highway, single slope, WINNER+ B1, NLOSv, correlated
  shadowing, Rayleigh fading), periodic and aperiodic traffic with variable
  packet sizes, metrics (PRR, PAoI, delay), presets, command line,
  configuration diagnostics, closed-form validation tests.
- `technology.reselection_counter`: the range of the SB-SPS reselection
  counter, by default that of TS 38.321 (as `minRandValueMode4` and
  `maxRandValueMode4` in the MATLAB version). A constant counter gives three
  more exact validation cases. No preset changes.
- `technology.sl_reselect_after`: sl-ReselectAfter of TS 38.331, the number
  of SB-SPS periods in a row with nothing sent after which a node reselects
  (1 to 9; 3 by default, the value of ETSI EN 303 798, and `null` leaves
  it absent, as TS 38.331 allows). A new warning,
  `CFG_NR_RESELECT_AFTER_WITH_SBDS`, says it has no effect with SB-DS. A
  first step towards re-evaluation.
- Re-evaluation (TS 38.214 Sec. 8.1.4, TS 38.321 Sec. 5.22.1.2a), off by
  default: `technology.sl_reevaluation_enable` (not a field of TS 38.331,
  where re-evaluation always applies), `disabled`, `new_selections` or
  `not_signalled` (`false` and `true` stand for the first two). T3 slots
  before the SCI that first announces the resources of a new selection, the
  selection steps run again with the current sensing; if a resource is no
  longer available, the resources not yet announced are chosen again among
  those that are, with the same counter and period, and checked again in
  turn. `not_signalled` also re-evaluates the SB-SPS occasion used after
  skipped ones (NOTE 6), which is then always moved by the half-duplex
  exclusion of the node's own last transmission. Runs count
  `reevaluations`, `reevaluation_replacements` and `reevaluation_failures`;
  two new warnings: `CFG_NR_REEVAL_AFTER_SKIP_NO_EFFECT`, and
  `CFG_NR_REEVAL_WINDOW_AFTER_RESOURCE` for T1 of T3 + 2 slots or more,
  where the window of each check begins after the resource, which is moved
  at every check. T1 above T_proc,1, the limit of TS 38.214, is now a
  warning, `CFG_NR_T1_ABOVE_TPROC1` (it was an info). No preset changes.
- The selection steps are split from the random choice (`candidate_set` and
  `choose` in `nr/mode2.py`) and vectorized: the same results, bit for bit,
  with an SB-SPS selection 1.7 times faster (5 times at 300 vehicles/km).
- A node forgets the decoded SCIs it can no longer use also while it does
  not select. Before, a node that kept its reservation stored every SCI it
  decoded, and memory grew with the length of the run (`wilab_benchmark_sps`,
  6 s: 90 MB instead of 433 MB, and 20% less time). The same results, bit
  for bit.
- A decoded SCI is stored once. What an SCI announces (the resource it is
  sent on, its period, and the next transmission of the packet with its slot
  and its first subchannel, the two things the 'Time resource assignment'
  and 'Frequency resource assignment' fields signal) is one `Sci` object,
  shared by the nodes that decode it; each node keeps it with the RSRP it
  measured. Before, every node made its own copy of the whole record. The
  same results, bit for bit; SB-SPS runs are 1.5 to 1.7 times faster
  (`wilab_benchmark_sps`, 6 s: 7.5 s instead of 11.7 s), SB-DS with two
  transmissions 1.3 times, SB-DS with one unchanged.
- A new error, `CFG_NR_IMPLEMENTATION_LOSS_TOO_SMALL`, when
  `technology.implementation_loss` is so small that the SINR threshold
  2^(η/α) − 1 cannot be computed (η/α above 1000). Before, it was a Python
  `OverflowError` that did not name the parameter.
- For tools and AI agents: JSON output of `check` and `run --json`, the JSON
  Schema of a configuration (`wilabv2xsim schema`), and `AGENTS.md` for coding
  agents.
- Contracts between the models, with no change of results. A mobility model
  is a `MobilityProvider` (created, started, stopped) that reports read-only
  `MobilitySnapshot`s, and `mobility.check_provider` checks a new one; a node
  registry gives every node one id for the whole run (`core/registry.py`);
  the channel publishes the gains of every link at once, as a read-only
  `LinkGains`.
- The event kernel runs once and reports its state and statistics
  (`Simulator.statistics()`, also in `Result.kernel`); `Simulation(...,
  trace_events=True)` records every event. Runs log their start and end
  through `logging`.
- `tests/test_golden.py` fixes the outputs of every preset bit for bit.
- Mobility traces (`scenario.type: trace`): the FCD output of SUMO, read as
  it is (also compressed), or a table time, id, x, y as the MATLAB version
  reads, with positions interpolated between the steps of the trace. Nodes
  enter and leave during a run: a node that enters gets fresh MAC state and
  shadowing and its first packet within one mean interval; the packets in
  the MAC of a node that leaves are censored (`in_mac_at_exit`); a node that
  comes back keeps its node id. New diagnostics `CFG_TRACE_UNREADABLE` and
  `CFG_TRACE_SHORTER_THAN_RUN`; the manifest names the trace file and its
  SHA-256. `Simulation(config, mobility=...)` runs a mobility provider of
  your own. No preset changes.

### Changed: NR defaults and names from ETSI EN 303 798

The NR parameters follow the preconfiguration of ETSI EN 303 798 V2.1.1
(2024-08), Table A.2.1: its values are the defaults where it gives them, the
names are those of the TS 38.331 fields, and the description of each
parameter cites its row.

- New defaults: `sl_thres_rsrp_dbm` −94 dBm (row 43; it was −126 dBm, the
  value of the MATLAB regression scripts), `sl_prob_resource_keep` 0.8
  (row 141; it was 0), `sl_reselect_after` 3 (row 142; it was absent, now
  `null`), DMRS patterns {2, 3, 4}, 18 resource elements per PRB in the
  transport block (row 19, TS 38.214 Table 8.1.3.2-1; it was 24, the pattern
  {4}), sl-Scaling 1 (row 21; it was 0.5, and no transport block changes),
  and at 10 MHz with 30 kHz a subchannel and a PSCCH of 12 PRBs (rows 16, 31
  and 33; they were 10). With 18 DMRS resource elements some packets need one
  subchannel less (450 bytes at MCS 12 take 2 instead of 3).
- New parameters: `technology.sl_pssch_dmrs_time_pattern_list` and
  `technology.sl_freq_resource_pscch`. The subchannel and the PSCCH used are
  written to `config.yaml`.
- Renamed, without the old names (they are now `CFG_UNKNOWN_KEY`):
  `prob_resource_keep` → `sl_prob_resource_keep`, `rsrp_threshold_dbm` →
  `sl_thres_rsrp_dbm`, `sensing_window_ms` → `sl_sensing_window_ms`,
  `subchannel_prbs` → `sl_subchannel_size`, and `min_available_fraction`
  (a fraction) → `sl_tx_percentage` (in percent: 20, 35 or 50). The fields
  of `nr.mode2.Mode2Params` take the same names, and its threshold
  defaults to −94 dBm too (it was −110).
- A parameter that TS 38.331 draws from a fixed set takes only its values,
  and another one is `CFG_ENUM`: the keep probability, the reservation
  period, the RSRP threshold (−128 to 0 dBm in steps of 2, `-.inf`, `.inf`),
  X, the sensing window (100 or 1100 ms), the DMRS patterns, the PSCCH.
  Before, a reservation period or a keep probability outside the standard
  ran with a warning, and a sensing window shorter than half a slot switched
  sensing off; sensing off is now `sl_thres_rsrp_dbm: .inf` with
  `half_duplex_exclusion: false`. At `-.inf` every resource announced by a
  decoded SCI is excluded and the threshold cannot rise: the selection
  chooses among what is left, fewer than X% of the candidates too, and
  fails if nothing is left. Three exceptions useful in parametric
  studies run with a warning: keep 1 (`CFG_NR_KEEP_NOT_3GPP`), a reservation
  period outside the pool of EN 303 798, 0, 50 and 100 to 1000 ms
  (`CFG_NR_RRI_NOT_IN_POOL_LIST`, new), and T2 below T2min = 20 ms
  (`CFG_NR_T2_BELOW_T2MIN`, new). A reservation period taken from a
  generation period that is not an allowed value is the error
  `CFG_NR_PERIOD_NOT_RRI`, and a PSCCH wider than the subchannel
  `CFG_NR_PSCCH_ABOVE_SUBCHANNEL`. The NR transmit power is limited to −30
  to 33 dBm (sl-MaxTransPower).
- With SB-DS, `CFG_NR_KEEP_WITH_SBDS` and `CFG_NR_RESELECT_AFTER_WITH_SBDS`
  warn only about a value other than the default.
- `manifest.json` writes infinite values as the strings `"inf"` and `"-inf"`,
  which JSON readers accept.
- Results: `nr_sbsps_highway` and `nr_sbds_highway` change. In
  `nr_sbsps_highway` the threshold of −94 dBm lowers the PRR at 300 m from
  0.83 to 0.69 and at 500 m from 0.76 to 0.53 over 10 seeds
  ([Examples](https://github.com/V2Xgithub/WiLabV2Xsim/wiki/Examples)).
  `wilab_benchmark_ds` and `wilab_benchmark_sps` write the MATLAB values
  (threshold, DMRS, no sl-ReselectAfter) and do not change, nor do
  `ieee80211p_highway` and `validation_aloha`, whose SINR threshold moves
  from 6.35 to 6.27 dB without changing an outcome of its test run.

### Bug fixes

The Python version was ported from the development version of the MATLAB
code that becomes its 7.0. Porting and testing it found the problems below;
each correction changes results with respect to that code. The wiki page
[Versions and porting](https://github.com/V2Xgithub/WiLabV2Xsim/wiki/Versions-and-porting)
says which ones the MATLAB 7.0 has too.

- Reselection counter: a kept resource lasts the drawn number of periods; it
  lasted one period less (a mean lifetime of 46 periods instead of 50 with a
  keep probability of 0.8).
- SCI: decided for each transmission and each receiver, and data are
  combined only over the transmissions whose SCI was decoded; the SINR of the
  SCI was added up over the retransmissions. A node that transmits in a slot
  decodes no SCI in it.
- 802.11p: the SINR threshold counts the SERVICE and tail bits, as the frame
  duration does (up to 0.3 dB lower).
- Age of information: renewed by every successful reception, at any
  distance; the PAoI radius only selects which peaks are recorded. Before,
  a reception beyond the radius did not renew it.

Two more problems came from the port itself, not from the MATLAB code:

- Half duplex: the transmissions of a node older than its sensing window no
  longer exclude candidates (step 5 of TS 38.214 Sec. 8.1.4 is about the
  slots not monitored in that window). With the default window of 1100 ms
  nothing changes; with a window of 100 ms (`sl_sensing_window_ms`), every
  older transmission excluded a slot. With a window of 100 ms, in three runs of
  10 s of `nr_sbds_highway`, the selections with a half-duplex exclusion go
  from 98% to 70% and the PRR within 300 m rises by 0.002 to 0.003;
  `nr_sbsps_highway` does not change. No preset changes.
- 802.11p: when a frame freezes the backoff, a slot with 1 ns left has not
  ended. It counted as ended: the MATLAB code subtracts 1 ns as a tolerance
  for its floating-point times, which the integer times of the Python
  version do not need. No frame meets the case in 20 s of
  `ieee80211p_highway` (118 909 freezes). No preset changes.

### Aligned with the 3GPP and IEEE specifications

Choices of the same code that departed from the specifications. Each changes
results too.

- Selection window `[n+T1, n+T2]` counted from the slot in which the packet
  is generated; T2 bounds the start of a transmission and the delay budget
  its reception (TS 38.214 Sec. 8.1.4, TS 23.287 Sec. 5.4.3.4).
- Half-duplex exclusion undone when it leaves fewer than X% of the
  candidates (TS 38.214 Sec. 8.1.4 step 5a), so a short window is never lost
  whole.
- The RSRP threshold rises while fewer than X% of all the candidates of the
  window survive (step 7), not X% of those left after the half-duplex
  exclusion.
- The second-stage SCI is mapped with QPSK at any MCS (TS 38.211
  Sec. 8.3.1.2); above MCS 9 the TBS of an allocation can be smaller.
  WiLabV2Xsim 6.2 used the modulation of the data too.
- The second-stage SCI has the 35 bits of SCI format 2-A, the only format
  that signals a broadcast (TS 38.212 Sec. 8.4.1.1), not the 48 bits of
  format 2-B, which is for groupcast by zone. It takes 8 to 62 fewer
  resource elements, so the TBS of an allocation can be larger (720 bytes
  instead of 704 on five 10-PRB subchannels at MCS 7), and the SINR
  threshold of every allocation moves, by −0.4 to +0.8 dB with the default
  pool. No preset changes the number of subchannels of its packets; the
  thresholds of all the NR presets move (`nr_sbsps_highway` from 6.28 to
  6.24 dB, `wilab_benchmark_ds` and `_sps` from 11.42 to 11.66 dB).
- SB-SPS: a reservation goes on across occasions with nothing to send, and
  the next packet takes its first occasion in the packet's window (TS 38.321
  Sec. 5.22.1.2 with sl-ReselectAfter absent). A reservation on which
  nothing was sent for a second is dropped. Before, as in the MATLAB code,
  the first packet after an unused occasion reselected, which
  `sl_reselect_after: 1` reproduces. Results change with aperiodic traffic,
  or with a reservation period different from the generation period: in one
  run of `nr_sbsps_highway` with aperiodic traffic, 0.09 selections per
  packet instead of 0.21, and a PRR at 100 m of 0.76 instead of 0.79. No
  preset changes.
- 802.11p: the backoff is drawn from 0 to CW slots, as in IEEE 802.11.
  WiLabV2Xsim 6.2 drew from 1 to CW too.
- 802.11p: a frame that cannot end within the delay budget is not sent, and
  the packet counts as lost: the same rule as NR. The MSDU lifetime of IEEE
  802.11 is a similar rule.
- Blind retransmissions are drawn among all the resources the selection
  leaves, on any subchannels, as TS 38.321 Sec. 5.22.1.1 says and the MATLAB
  7.0 does: each one uniformly among the surviving resources of the other
  slots within 31 slots of those already chosen. Before, they kept the
  subchannels of the first transmission. The SCI of each transmission
  announces the slot and the first subchannel of the next one ('Time
  resource assignment' and 'Frequency resource assignment' of TS 38.212
  Sec. 8.3.1.1), and an SB-SPS reservation keeps the subchannels of each of
  its transmissions. Results change only with `technology.n_transmissions`
  above 1: in `wilab_benchmark_sps` and `wilab_benchmark_ds` with two
  transmissions the PRR moves by 0.4 percentage points at most (8 paired
  seeds). No preset changes.
- An SCI with a period counts as received again one period later with
  every resource it indicates (TS 38.214 Sec. 8.1.4 step 6 c, with the set
  of resources of Sec. 8.1.5): the retransmission it announces is excluded
  at the next period too, on its own subchannels, also by a node that did
  not decode the SCI sent on it. Before, as in the MATLAB code, only the
  resource the SCI was sent on was repeated. Results change only with SB-SPS
  and `technology.n_transmissions` above 1. Measured with two transmissions
  and a threshold of −126 dBm in `wilab_benchmark_sps` (keep probability
  0.8) and in `nr_sbsps_highway` (keep probability 0), and in the latter
  also with −94 dBm and 0.8, the values of ETSI EN 303 798: the set of
  candidates changes in 27% to 91% of the selections, by 1 to 6 candidates
  out of 600 to 1000, and the PRR within 100, 300 and 500 m moves by 0.2
  percentage points at most, never beyond the 95% interval of 8 paired
  seeds. No preset changes.
