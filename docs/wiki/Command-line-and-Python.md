# Command line and Python

## Command line

```text
wilabv2xsim run CONFIG [--set PATH=VALUE ...] [--no-write] [--json] [--strict] [--accept CODE ...]
wilabv2xsim config [CONFIG] [--set PATH=VALUE ...]
wilabv2xsim check [CONFIG] [--set PATH=VALUE ...] [--strict] [--accept CODE ...]
wilabv2xsim presets
wilabv2xsim validate aloha [--seed N] [--duration SECONDS]
wilabv2xsim validate sps [--seeds N] [--duration SECONDS]
wilabv2xsim schema
wilabv2xsim --version
```

`CONFIG` is a YAML file or a preset name; for `config` and `check` it can be
omitted, and the defaults are used.

| Command | What it does |
|---|---|
| `wilabv2xsim run` | runs a simulation, prints the summary and the PRR at 50, 100, 200, 300 and 500 m, and writes the run folder ([Results](Results)) |
| `wilabv2xsim config` | prints the effective configuration, defaults included, as YAML |
| `wilabv2xsim check` | prints errors, warnings and info as JSON, without running |
| `wilabv2xsim presets` | lists the presets with their description |
| `wilabv2xsim validate aloha` | runs the slotted-ALOHA validation sweep and prints simulation against theory ([Validation](Validation)) |
| `wilabv2xsim validate sps` | runs two exact SB-SPS cases with co-located nodes (no sensing; simultaneous first selections) and prints simulation against theory |
| `wilabv2xsim schema` | prints the JSON Schema of a configuration: every parameter with its type, default, range and description ([AI agents](AI-agents)) |
| `wilabv2xsim --version` | prints the version of the package, the one a run records in its manifest |

| Option | Meaning |
|---|---|
| `--set PATH=VALUE` | override one parameter; repeat it for more. The value is read as YAML |
| `--no-write` | do not write the run folder |
| `--json` | print the summary, the PRR at the five distances and the diagnostics as JSON |
| `--strict` | treat the warnings on the configuration as errors (warnings after the run are only reported) |
| `--accept CODE` | a warning you expect: allowed with `--strict`, recorded as accepted |

| Exit status | Meaning |
|---|---|
| 0 | done, possibly with warnings |
| 2 | nothing ran: configuration errors, warnings with `--strict`, a `run_id` whose folder exists, or a command line that cannot be read, such as an unknown option (the usage is printed, without JSON) |
| 4 | the run finished but failed its consistency check, or the simulation raised an error |
| any other, such as 1 with a Python traceback | a bug: please report it |

For AI assistants and agents driving these commands, see [AI agents](AI-agents).

## Python

The entry points are in `wilabv2xsim.simulation`:

```python
import wilabv2xsim.simulation as sim

result = sim.run("nr_sbsps_highway", {"technology.mcs": 12}, write=False)
```

### `run(config=None, overrides=None, *, write=False, strict=False, accept=())`

Runs one simulation and returns a `Result`.

- `config`: a preset name, a YAML path, a dict with the sections, a
  `Config`, or `None` for the defaults.
- `overrides`: a dict of dotted paths (`{"traffic.size.bytes": 500}`), or a
  list of `"path=value"` strings as on the command line. They apply to every
  kind of `config`; a `Config` passed in is not modified.
- `write=True`: also write the run folder; `result.folder` is its path.
- `strict` and `accept`: as `--strict` and `--accept`.

### `load_config(source=None, overrides=None)` and `to_dict(config)`

`load_config` builds a `Config` without running it, from a preset name, a
YAML path, a dict or `None` (not from a `Config`: to vary one, pass it to
`run` with overrides). Use it to build a base configuration once and vary it:

```python
import wilabv2xsim.simulation as sim

base = sim.load_config("nr_sbsps_highway", {"simulation.duration_s": 20})
results = {seed: sim.run(base, {"simulation.seed": seed}) for seed in range(1, 11)}
```

`to_dict(config)` (in `wilabv2xsim.config`) gives the effective configuration
as a dict, as written to `config.yaml`. The configuration object can also be
read directly: `base.technology.t2_ms`, `base.scenario.density_per_km`.

### `Result`

| Attribute or method | Content |
|---|---|
| `prr()` | dict of numpy arrays `distance_m` (the centre of each bin: 5, 15, 25 ... m with the default 10 m bins), `received`, `total`, `prr` ([prr.csv](Results#prrcsv)) |
| `metrics.paoi_table()`, `metrics.delay_table()` | the histograms of `paoi.csv` and `delay.csv` |
| `metrics.prr_within(d)` | PRR over all receivers closer than `d` metres, with `d` rounded up to a whole bin |
| `metrics.counters` | the counters of the [summary](Results#the-summary) |
| `summary()` | counters, mean PAoI, computing time and diagnostics, as in `manifest.json` |
| `diagnostics` | list of the diagnostics of the configuration and of the run (dicts) |
| `ok` | `False` if the run failed its consistency check |
| `config` | the `Config` that ran |
| `folder` | the run folder, or `None` |

### Errors and warnings in Python

- A file or preset that does not exist raises `FileNotFoundError`; a file
  that is not YAML, or an override that is not `path=value`, raises
  `ValueError` (`ConfigFileError` for the file).
- A parameter that does not exist, or a value of the wrong type or out of
  range, raises pydantic's `ValidationError` when the configuration is
  loaded.
- The errors that depend on combinations of parameters raise
  `wilabv2xsim.diagnostics.ConfigError` when the run starts; its
  `diagnostics` attribute lists them all.
- Warnings are Python warnings of class `ConfigWarning` (before the run) and
  `RunWarning` (after it), both subclasses of `DiagnosticWarning`, from
  `wilabv2xsim.diagnostics`; a failed consistency check is a `RunError`, a
  subclass of `RunWarning`. They are also in `result.diagnostics`, which is
  the record to rely on in a loop, since Python shows a given warning only
  once per place.

```python
import warnings
import wilabv2xsim.simulation as sim
from wilabv2xsim.diagnostics import ConfigError, DiagnosticWarning, RunError

warnings.simplefilter("ignore", DiagnosticWarning)   # quiet in a sweep; r.diagnostics keeps them
warnings.simplefilter("always", RunError)            # but always show a failed consistency check
try:
    r = sim.run("my_study.yaml", strict=True, accept=["CFG_NR_RRI_NOT_PERIOD"])
except ConfigError as exc:
    for d in exc.diagnostics:
        print(d.code, d.message)
```

### Lower level

`Simulation(config)` takes a `Config` (from `load_config`) and builds a run
without executing it: `.tech` is the MAC of the chosen technology,
`.mobility` and `.channel` the models, `.active` the nodes present and their
geometry, `.sim` the event kernel; `.run()` executes it and returns the
`Result`, whose `.kernel` holds the statistics of the event kernel (events
executed, cancelled and pending, largest queue). This is the place to start
when writing a test or inspecting a model. `Simulation(config,
trace_events=True)` records every executed event in `.sim.trace`.
`Simulation(config, mobility=provider)` runs with a mobility model of your
own, a `MobilityProvider` (`wilabv2xsim.mobility`) not yet started, in place
of `scenario`; the saved configuration then does not say how the nodes
moved.

The package logs the start and the end of every run through Python's
`logging`; `logging.basicConfig(level=logging.INFO)` shows them.
