# Diagnostics

WiLabV2Xsim checks the configuration before a run and the counters after it.
Each finding is a **diagnostic** with:

| Field | Content |
|---|---|
| `code` | stable identifier; scripts and agents should match on it, never on the message |
| `severity` | `error`: before the run, nothing runs; after it (`RUN_CONSERVATION`), the run is marked `inconsistent`. `warning`: it runs, probably not as meant. `info`: a fact worth knowing, never blocking |
| `paths` | the parameters involved, as written with `--set` |
| `message`, `consequence`, `hint` | what is wrong, what the run does about it, how to change it |
| `did_you_mean` | for an unknown parameter, the closest valid ones |
| `accepted` | a warning declared expected with `--accept` |

Diagnostics are printed by `wilabv2xsim run`, returned as JSON by
`wilabv2xsim check`, raised or warned in Python, and stored in the
`manifest.json` of every run. How to make warnings blocking, or accept one:
[Configuration](Configuration#errors-and-warnings).

`CFG_` codes come from the configuration, `RUN_` codes from the run.

## Loading the configuration (errors)

| Code | When |
|---|---|
| `CFG_FILE_NOT_FOUND` | the file or preset does not exist |
| `CFG_FILE_UNREADABLE` | the file is not YAML with one mapping per section |
| `CFG_BAD_OVERRIDE` | an override is not `path=value` |
| `CFG_UNKNOWN_KEY` | a parameter that does not exist; `did_you_mean` lists the closest |
| `CFG_VARIANT_MISMATCH` | a parameter of another variant, such as `technology.rri_ms` with 802.11p |
| `CFG_UNKNOWN_VARIANT` | a `type` that does not exist |
| `CFG_ENUM` | a value outside the allowed list (for example `technology.scs_khz: 20`); for the NR parameters, the values of TS 38.331 Sec. 6.3.5, such as `technology.sl_prob_resource_keep: 0.5` or `technology.sl_thres_rsrp_dbm: -95` |
| `CFG_RANGE` | a value outside its range (for example a negative duration) |
| `CFG_TYPE` | a value of the wrong type |
| `CFG_NOT_FINITE` | infinity or NaN where a number is needed |
| `CFG_INVALID_VALUE` | any other invalid value, such as a `run_id` with a path separator |
| `CFG_TIME_NOT_WHOLE_NS` | a time that is not a whole number of nanoseconds |

## The configuration

| Code | Severity | When |
|---|---|---|
| `CFG_WARMUP_COVERS_RUN` | warning | the warm-up is not shorter than the run: no metric |
| `CFG_START_WINDOW_LONGER_THAN_RUN` | warning | some nodes generate no packet before the end |
| `CFG_TOO_FEW_NODES` | warning | fewer than two nodes (with a trace: present at once during the run): nobody can receive |
| `CFG_TRACE_UNREADABLE` | error | the trace file does not exist or is not a SUMO FCD file or a table ([Mobility traces](Mobility-traces)) |
| `CFG_TRACE_SHORTER_THAN_RUN` | warning | the trace ends before the run: no vehicle is present after its last step |
| `CFG_POSITIONS_N_NODES` | warning | `scenario.positions` and `scenario.n_nodes` disagree; the positions win |
| `CFG_SIZE_CHOICE_LENGTHS` | error | `values` and `probabilities` have different lengths |
| `CFG_SIZE_CHOICE_PROBABILITIES` | error | the probabilities are negative or do not sum to 1 |
| `CFG_SIZE_STEPS_EMPTY` | error | `min_bytes` above `max_bytes` |

## NR sidelink

A parameter that TS 38.331 draws from a fixed set of values takes only those
values; another one is `CFG_ENUM`. Three exceptions, useful in parametric
studies, run with a warning: `sl_prob_resource_keep: 1`
(`CFG_NR_KEEP_NOT_3GPP`), a reservation period outside the pool of EN 303 798
(`CFG_NR_RRI_NOT_IN_POOL_LIST`), and T2 below T2min (`CFG_NR_T2_BELOW_T2MIN`).

| Code | Severity | When |
|---|---|---|
| `CFG_NR_BANDWIDTH_UNDEFINED` | error | the bandwidth has no PRB count at this subcarrier spacing (TS 38.101-1 Table 5.3.2-1) |
| `CFG_NR_NO_SUBCHANNEL` | error | a subchannel is wider than the channel |
| `CFG_NR_PSCCH_ABOVE_SUBCHANNEL` | error | `sl_freq_resource_pscch` is wider than the subchannel (the default never is) |
| `CFG_NR_PERIOD_NOT_RRI` | error | SB-SPS without `rri_ms`, whose generation period is not an allowed reservation period of TS 38.331 Sec. 6.3.5 (SL-ResourceReservePeriod: 0, 1–99 ms, or 100–1000 in steps of 100); the hint gives the closest |
| `CFG_NR_PACKET_TOO_LARGE` | error | the largest packet does not fit the whole pool at this MCS |
| `CFG_NR_IMPLEMENTATION_LOSS_TOO_SMALL` | error | `implementation_loss` is so small that the SINR threshold 2^(η/α) − 1 cannot be computed (η/α above 1000: with the default pool, α below 0.0052 at MCS 28 and below 0.001 at MCS 7) |
| `CFG_NR_NOT_SLOT_MULTIPLE` | warning (info for a default) | a time in ms is not a whole number of slots; the message says what the MAC uses |
| `CFG_NR_T2_BELOW_T2MIN` | warning | T2 is below T2min = 20 ms (`sl-SelectionWindow` n20, EN 303 798 Table A.2.1, row 47) with a delay budget of at least 20 ms |
| `CFG_NR_T1_ABOVE_TPROC1` | warning | T1 is above T_proc,1, the largest value of TS 38.214 Sec. 8.1.4 (Table 8.1.4-2); WiLab allows up to T_proc,0 + T_proc,1 |
| `CFG_NR_REEVAL_WINDOW_AFTER_RESOURCE` | warning | re-evaluation with T1 of T3 + 2 slots or more: the window of each check begins after the resource it checks, so every resource is moved at every check ([Re-evaluation](Re-evaluation#when)) |
| `CFG_NR_EMPTY_WINDOW` | warning | the selection window holds no slot (always, or for some generation instants) |
| `CFG_NR_WINDOW_SHORTER_THAN_TRANSMISSIONS` | warning | the window holds fewer slots than the transmissions of a packet |
| `CFG_NR_WINDOW_LONGER_THAN_INTERVAL` | warning | the window can reach past the next packet: packets can be replaced ([why](NR-Mode-2-Selection-window#one-packet-at-a-time)) |
| `CFG_NR_T2_CAPPED_BY_BUDGET` | info, or warning | T2 is longer than the delay budget, so the budget ends the window; a warning when it cancels a T2 longer than the interval |
| `CFG_NR_RRI_ZERO_SPS` | warning | SB-SPS with a reservation period of 0: every packet reselects |
| `CFG_NR_RRI_NOT_IN_POOL_LIST` | warning | the reservation period is allowed by TS 38.331 (SL-ResourceReservePeriod) but is not among the periods of the EN 303 798 pool (0, 50, 100–1000 ms; Table A.2.1, rows 49 to 51): the other nodes do not project it in the half-duplex step |
| `CFG_NR_RRI_NOT_PERIOD` | warning | the reservation period differs from the generation period |
| `CFG_NR_RRI_SHORTER_THAN_WINDOW` | warning | the reservation period is shorter than the window |
| `CFG_NR_SPS_APERIODIC` | info | SB-SPS with aperiodic traffic: reuse at the first occasion in the window; occasions with nothing to send are skipped, up to `sl_reselect_after` |
| `CFG_NR_KEEP_NOT_3GPP` | warning | `sl_prob_resource_keep` is 1, outside sl-ProbResourceKeep: the node never reselects when the counter runs out (other values outside the set are `CFG_ENUM`) |
| `CFG_NR_KEEP_WITH_SBDS` | warning | `sl_prob_resource_keep` other than its default with SB-DS has no effect |
| `CFG_NR_COUNTER_NOT_3GPP` | warning | `reselection_counter` is not the range of TS 38.321 Sec. 5.22.1.1 for the reservation period |
| `CFG_NR_COUNTER_WITH_SBDS` | warning | `reselection_counter` with SB-DS has no effect |
| `CFG_NR_RESELECT_AFTER_WITH_SBDS` | warning | `sl_reselect_after` other than its default with SB-DS has no effect |
| `CFG_NR_REEVAL_AFTER_SKIP_NO_EFFECT` | warning | `sl_reevaluation_enable: not_signalled` re-evaluates the same as `new_selections` with SB-DS, which has no occasion after skipped ones |
| `CFG_NR_RRI_IGNORED_BY_SBDS` | info | `rri_ms` with SB-DS has no effect |
| `CFG_NR_SCI_BELOW_0DB` | info | with an SCI threshold below 0 dB two SCIs on the same resource can both be decoded |

## IEEE 802.11p

| Code | Severity | When |
|---|---|---|
| `CFG_P11_BANDWIDTH` | error | a bandwidth other than 10 MHz |
| `CFG_P11_PSDU_TOO_LONG` | warning | packets above 4095 bytes, the largest 802.11 PSDU; simulated anyway |

## After the run

Shares of 1% or more are warnings, smaller ones info.

| Code | Severity | When |
|---|---|---|
| `RUN_SELECTION_FAILURES` | warning | NR selections found no resource; those packets were not sent |
| `RUN_HALF_DUPLEX_UNDONE` | info | NR selections in which excluding the slots a node could not sense left fewer than `technology.sl_tx_percentage` percent of the candidates, so the exclusion was undone (TS 38.214 Sec. 8.1.4, step 5a) |
| `RUN_PACKETS_NOT_SENT` | warning or info | packets never went on air: replaced, expired, or no resource |
| `RUN_PACKETS_EXPIRED` | warning or info | 802.11p packets whose frame could not end within the delay budget |
| `RUN_RETRANSMISSIONS_DROPPED` | warning or info | NR packets replaced before their last blind retransmission |
| `RUN_NO_SAMPLES` | warning | no receiver was counted in the PRR after the warm-up (no packet generated after `simulation.warmup_s` had an outcome with a node within `metrics.max_distance_m`): PRR, delay and PAoI are empty, even if `outcomes` is above 0 |
| `RUN_HISTOGRAM_CLIPPED` | warning | values beyond the delay or PAoI histogram were put in its last bin |
| `RUN_DELAY_ABOVE_BUDGET` | warning | receptions after the delay budget; both technologies prevent them, so this would point to a bug |
| `RUN_CONSERVATION` | error | packets generated ≠ outcomes + packets left in the MAC, at the end or when their node left: the run is marked `inconsistent` and its numbers should not be used |

These diagnostics come when the run is over, so `--strict` does not stop
them: the exit status is 0, or 4 for `RUN_CONSERVATION`. What they mean for
the numbers:

- `RUN_PACKETS_NOT_SENT`, `RUN_PACKETS_EXPIRED`, `RUN_RETRANSMISSIONS_DROPPED`,
  `RUN_SELECTION_FAILURES`: the numbers are valid and already include these
  losses; the warning says where the losses come from. Selection failures
  usually come with `CFG_NR_EMPTY_WINDOW`, or with
  `technology.sl_thres_rsrp_dbm: -.inf`.
- `RUN_HISTOGRAM_CLIPPED`: only the last row of `paoi.csv` or `delay.csv` is
  affected; `paoi_mean_ms` uses the exact values.
- `RUN_NO_SAMPLES`: there is nothing to read.
- `RUN_DELAY_ABOVE_BUDGET` and `RUN_CONSERVATION` should never appear: please
  report them, with the `config.yaml` of the run.
