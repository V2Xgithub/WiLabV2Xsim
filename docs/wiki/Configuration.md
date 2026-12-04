# Configuration

A run is described by one YAML file with up to six sections. Anything you do
not write keeps its default, so a file only needs what differs. To see the
complete configuration that would run:

```bash
wilabv2xsim config my_study.yaml
```

## The sections

| Section | What it holds |
|---|---|
| `simulation` | duration, warm-up, seed, output folder |
| `scenario` | where the nodes are and how they move: a `highway`, `fixed` nodes, or a `trace` ([Mobility traces](Mobility-traces)) |
| `traffic` | when packets are generated, their size, their delay budget |
| `channel` | path loss, shadowing, blockage by vehicles, fading |
| `technology` | `nr_sidelink` or `ieee80211p`, with their parameters |
| `metrics` | which receivers and links are counted |

Every parameter, with type, default and range, is in the
[Parameter reference](Parameter-reference).

Besides the sections, a file can carry `schema_version: 1`. It is the version
of the configuration format, not of the simulator: `wilabv2xsim config` and
the `config.yaml` of a run folder write it, and any other value is an error
(`CFG_ENUM`).

## An example

```yaml
# NR SB-SPS, 50 vehicles/km, CAM-like packet sizes
simulation:
  duration_s: 20
  warmup_s: 2
  seed: 1
scenario:
  type: highway
  road_length_m: 2000
  density_per_km: 50
traffic:
  interval: {type: periodic, period_s: 0.1}
  size: {type: choice, values: [190, 300], probabilities: [0.8, 0.2]}
  delay_budget_s: 0.1
channel:
  path_loss: {model: 3gpp_highway}
  shadowing_std_db: 3
technology:
  type: nr_sidelink
  scheduling: sb_sps
  mcs: 12
  sl_prob_resource_keep: 0.4
```

Units are part of the names: `_s` seconds, `_ms` milliseconds, `_m` metres,
`_db`, `_dbm`, `_mhz`, `_khz`, `_kmh`.

## Variants

Four sections come in variants, chosen by their `type`:

| Section | Variants (default first) |
|---|---|
| `scenario` | `highway`, `fixed`, `trace` |
| `traffic.interval` | `periodic`, `aperiodic` |
| `traffic.size` | `fixed`, `uniform_steps`, `choice` |
| `technology` | `nr_sidelink`, `ieee80211p` |

A section accepts only the parameters of its variant: `technology.rri_ms` with
`type: ieee80211p` is an error (`CFG_VARIANT_MISMATCH`). If `type` is not
written, the default variant is used, so `--set technology.mcs=12` works on a
file without a `technology` section.

To change the technology, replace the whole `technology` section, for example
`--set 'technology={type: ieee80211p}'`. Overriding only its `type` would
leave the parameters of the old variant, and they would be rejected.

Fixed nodes, for example three nodes 100 m apart, or explicit positions:

```yaml
scenario: {type: fixed, n_nodes: 3, spacing_m: 100}
# or
scenario: {type: fixed, positions: [[0, 0], [100, 0], [100, 4]]}
```

## Presets

A preset is a configuration shipped with the package; use its name instead of
a file (`wilabv2xsim run nr_sbsps_highway`). `wilabv2xsim presets` lists them,
`wilabv2xsim config <preset>` shows one.

| Preset | Use |
|---|---|
| `nr_sbsps_highway` | NR SB-SPS, MCS 7, periodic 300-byte packets, 100 vehicles/km on a 2 km ring |
| `nr_sbds_highway` | NR SB-DS, MCS 11, TR 37.885-style aperiodic traffic (50 ms + exponential), sizes 200–1000 B, 100 ms budget, 50 vehicles/km on a 2 km ring |
| `ieee80211p_highway` | 802.11p, same scenario and traffic as `nr_sbsps_highway` |
| `validation_aloha` | co-located nodes and one subchannel: SB-DS behaves as slotted ALOHA ([Validation](Validation)) |
| `wilab_benchmark_sps`, `wilab_benchmark_ds` | the regression scenario of the MATLAB version, to compare the two versions |

`nr_sbds_highway` warns `CFG_NR_WINDOW_LONGER_THAN_INTERVAL` on purpose: its
100 ms window and delay budget are longer than the shortest interval of the
aperiodic traffic (50 ms), so a packet can be replaced by the next one before
it is sent (18% of them in the preset). TR 37.885 Sec. 6.1.5 gives this
traffic a 50 ms latency requirement:
`--set technology.t2_ms=50 --set traffic.delay_budget_s=0.05` follows it
and avoids the warning
([Examples](Examples#a-window-longer-than-the-generation-interval)).

## Overrides

Values are taken, in increasing priority, from the defaults, the file and the
overrides. On the command line an override is `--set path=value`, where the
value is read as YAML:

```bash
wilabv2xsim run my_study.yaml --set technology.mcs=12 --set channel.rayleigh_fading=true
wilabv2xsim run my_study.yaml --set channel.nlosv_db_per_vehicle=null
wilabv2xsim run my_study.yaml --set 'traffic.size={type: fixed, bytes: 500}'
```

A mapping replaces the whole section, as in the last line. Since the value is
YAML, text that looks like a number needs quotes:
`--set "simulation.run_id='2024'"` (unquoted, 2024 is a number and the check
fails with `CFG_TYPE`).

From Python the overrides are a dict of the same paths:

```python
import wilabv2xsim.simulation as sim

sim.run("my_study.yaml", {"technology.mcs": 12, "simulation.seed": 7})
```

## Defaults that depend on other settings

Two defaults are not fixed numbers, as long as they are left unset:

- `technology.rri_ms` (SB-SPS reservation period) is the generation period
  with periodic traffic, and 100 ms with aperiodic traffic. Change
  `traffic.interval.period_s` and the reservation follows. The window does
  not: `technology.t2_ms` and `traffic.delay_budget_s` keep their values
  (100 ms by default), so with a shorter period lower them too, or the run
  warns `CFG_NR_WINDOW_LONGER_THAN_INTERVAL` and
  `CFG_NR_RRI_SHORTER_THAN_WINDOW`
  ([Selection window](NR-Mode-2-Selection-window)).
- `channel.path_loss.l0_db` and `beta` are those of the chosen model: 32.4 dB
  (before the 20 log10 f term) and 2 for `3gpp_highway`, 47.86 dB and 2.2 for
  `single_slope`.

The `config.yaml` written with each run, and `wilabv2xsim config`, show the
values actually used, as numbers. So when you start from such a file, or from
a file that writes them, they no longer follow: set them again, or to `null`
(`--set technology.rri_ms=null`), when you change the period or the model.

## Times, slots and nanoseconds

Time inside the simulator is an integer number of nanoseconds, so every time
must be a whole number of nanoseconds (otherwise `CFG_TIME_NOT_WHOLE_NS`).
NR times in milliseconds (`t1_ms`, `t2_ms`, `rri_ms`) are
used in slots of 1, 0.5 or 0.25 ms (15, 30, 60 kHz); a value that is not a
whole number of slots is rounded, and `CFG_NR_NOT_SLOT_MULTIPLE` says to what.

## Errors and warnings

Before a run the configuration is checked, and after it the counters are.
Each finding has a stable code, a severity, the parameters involved, and
usually a consequence and a hint ([Diagnostics](Diagnostics) lists them all).

```mermaid
flowchart LR
  D[defaults] --> M[configuration]
  F[YAML file or preset] --> M
  O["--set or overrides"] --> M
  M --> S1{"names, types,<br/>ranges"}
  S1 -->|error| X["nothing runs<br/>(exit 2)"]
  S1 --> S2{combinations}
  S2 -->|"error, or warning<br/>with --strict"| X
  S2 --> R[run]
  R --> S3{"RUN_ checks"}
  S3 -->|"warnings, if any,<br/>reported"| W["results<br/>(exit 0)"]
  S3 -->|"consistency<br/>check failed"| I["results marked<br/>inconsistent (exit 4)"]
```

- An **error** means the configuration cannot run (an unknown parameter,
  probabilities that do not sum to 1, a packet that does not fit the
  channel). Nothing runs. The checks come in two stages, names, types and
  ranges first, then the combinations; the errors of a stage are listed
  together.
- A **warning** means it runs, but probably not as you meant, or it departs
  from the standard (T2 longer than the generation interval, a reservation
  period outside the pool of ETSI EN 303 798). The run goes on; the warning
  is printed and stored in the `manifest.json` of the run.
- An **info** is a fact worth knowing, stored with the results.

Warnings do not block, because studying an unusual setting can be the point.
To make the warnings on the configuration block, use `--strict` (Python:
`strict=True`); to allow one you expect, add `--accept CODE`
(`accept=["CODE"]`), and it is recorded as accepted. Warnings found after the
run (`RUN_` codes) never block: read them in the output or in the manifest.

`wilabv2xsim check` prints the findings as JSON without running, which is
convenient for scripts:

```bash
wilabv2xsim check nr_sbsps_highway --set technology.mcss=12
```

<details><summary>What it prints</summary>

```json
{
  "ok": false,
  "errors": [
    {
      "code": "CFG_UNKNOWN_KEY",
      "severity": "error",
      "paths": [
        "technology.mcss"
      ],
      "message": "technology.mcss: Extra inputs are not permitted (got 12).",
      "consequence": "",
      "hint": "Did you mean technology.mcs?",
      "did_you_mean": [
        "technology.mcs"
      ],
      "accepted": false
    }
  ],
  "warnings": [],
  "info": []
}
```

</details>

The exit status is 0 if the configuration would run and 2 if not. `check`
looks at the configuration only, not at the output folder: a `run_id` whose
folder already exists is found by `run`, before it starts.
