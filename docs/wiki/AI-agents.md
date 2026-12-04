# AI agents

The Python version of WiLabV2Xsim is being designed to be configured and
operated end to end by AI agents: AI assistants that run commands, and
coding agents that write and run scripts. This page says what an agent can
rely on today, gives a loop and a set of instructions to start from, and
lists [what is planned](#what-is-planned).

## What an agent can rely on

- **Every configuration is checked before it runs.** `wilabv2xsim check`
  prints the findings as JSON, without running. Impossible settings are
  errors; settings that are legal but probably not meant are warnings, with
  their consequence and a hint ([Diagnostics](Diagnostics)).
- **Stable codes.** Each finding has a `code` that does not change between
  releases; an agent matches on it, never on the message.
- **Exit status.** 0 done, possibly with warnings. 2 nothing ran: errors in
  the configuration, a warning not accepted with `--strict`, a `run_id` whose
  folder exists, or a command line that could not be parsed (then no JSON is
  printed, only the usage on stderr). 4 the run failed: its consistency
  check, or an error during the simulation. Any other status is a bug
  ([Command line and Python](Command-line-and-Python#command-line)).
- **One JSON object per run.** `wilabv2xsim run ... --json` prints the
  summary, its counters and diagnostics, and the PRR at five distances
  (below).
- **Every run explains itself.** The run folder holds the complete
  configuration and a manifest with the version, the seed and the
  diagnostics ([Results](Results)), so an agent, or the person who checks
  its work, can reproduce and audit any number.
- **The schema of the configuration.** `wilabv2xsim schema` prints a JSON
  Schema with every parameter, its type, default, range and description;
  [Parameters](Parameter-reference) is the same for people. Unknown keys are
  rejected, with the closest valid ones in `did_you_mean`, so a misspelt
  parameter never passes silently. Most parameters that TS 38.331 draws
  from a fixed set list their values in the schema (`enum`). Two give only
  their type: `technology.sl_prob_resource_keep`, where 1 also runs, with a
  warning, and `technology.sl_thres_rsrp_dbm`, whose values are −∞, −128 to
  0 dBm in steps of 2, and +∞. Their allowed values are in the description,
  and `wilabv2xsim check` rejects the others with `CFG_ENUM`.
- **Instructions for coding agents.** `AGENTS.md` in the repository gives the
  rules for agents that change the code.

What `check` prints for a window longer than the delay budget:

```bash
wilabv2xsim check nr_sbsps_highway --set technology.t2_ms=150
```

```json
{
  "ok": true,
  "errors": [],
  "warnings": [
    {
      "code": "CFG_NR_T2_CAPPED_BY_BUDGET",
      "severity": "warning",
      "paths": ["technology.t2_ms", "traffic.delay_budget_s"],
      "message": "T2 = 150 ms is longer than the delay budget (100 ms).",
      "consequence": "The window ends at the budget (TS 38.214 Sec. 8.1.4: T2 <= remaining budget), ...",
      "hint": "Raise traffic.delay_budget_s too, to study a window longer than the interval.",
      "did_you_mean": [],
      "accepted": false
    }
  ],
  "info": []
}
```

What `run --json` prints when the run took place (exit status 0, or 4 if it
failed its consistency check):

```bash
wilabv2xsim run nr_sbsps_highway --set simulation.duration_s=2 --json
```

```json
{
  "ok": true,
  "folder": "results/20261120-084212-s1-5c20eb18",
  "summary": {
    "generated": 3006,
    "outcomes": 2909,
    "…": "…",
    "paoi_mean_ms": 151.6,
    "paoi_samples": 53584,
    "wallclock_s": 1.753,
    "events": 11211,
    "diagnostics": []
  },
  "prr_at_m": {"50": 0.9735, "100": 0.9269, "200": 0.8761, "300": 0.8329, "500": 0.7710}
}
```

- `ok` is `false` only if the run failed its consistency check; warnings
  leave it `true`.
- `folder` is `null` with `--no-write`.
- `summary` holds the [counters](Results#the-summary) and every diagnostic,
  of the configuration and of the run.
- `prr_at_m` has string keys. A bin with no receiver gives `null`; a
  distance beyond `metrics.max_distance_m` is left out.

When the run does not start or stops with an error, `ok` is `false` and
there is no summary. The object is the one of `check` if the configuration
has errors or a warning not accepted with `--strict` (exit status 2), and
`{"ok": false, "error": "…", "folder": null}` if the folder of `run_id`
exists (2) or the simulation raised an error (4).

## A loop to follow

1. **Start from a preset**: `wilabv2xsim presets` lists them,
   `wilabv2xsim config <preset>` shows every value, and
   `wilabv2xsim check <preset>` shows the warnings of the preset itself.
   `nr_sbds_highway` has `CFG_NR_WINDOW_LONGER_THAN_INTERVAL` on purpose
   ([Configuration](Configuration#presets)): with `--strict` it runs only with
   `--accept CFG_NR_WINDOW_LONGER_THAN_INTERVAL`.
2. **Write the change** as `--set` overrides or as a YAML file.
3. **Check it** with `wilabv2xsim check`, which takes the configuration,
   `--set`, `--strict` and `--accept`, and always prints JSON. Fix every
   error, using `did_you_mean` and `hint`. For each warning decide: change
   the configuration, or keep it on purpose and say so with `--accept CODE`,
   one per code (`--accept CODE1 --accept CODE2`).
4. **Run it** with `--json --strict` and the accepted codes, so that an
   unexpected warning on the configuration stops the run before it starts
   (exit status 2). Before a long run, try it with
   `--set simulation.duration_s=2 --no-write`: its `summary.wallclock_s`,
   scaled by the duration, tells roughly how long the full run takes, and so
   which timeout to give it (expect more: the first seconds are cheaper).
5. **Read the diagnostics of the run.** Warnings found after the run
   (`RUN_` codes, such as `RUN_PACKETS_NOT_SENT`) never stop it: the exit
   status is 0 and `ok` is `true`. They are in `summary.diagnostics`;
   explain each one before using the numbers
   ([Diagnostics](Diagnostics#after-the-run)).
6. **Read the results** from the run folder, and repeat over several seeds
   before drawing a conclusion
   ([Validation](Validation#confidence-intervals-for-your-own-results)).

The same steps from Python, for an agent that writes scripts:

```python
import json

import yaml
from pydantic import ValidationError

import wilabv2xsim.simulation as sim
from wilabv2xsim.config import json_schema
from wilabv2xsim.diagnostics import check_config, from_load_error, from_validation_error, report

schema = json_schema()                    # as `wilabv2xsim schema`


def check(source, overrides=None):
    """The JSON of `wilabv2xsim check`, from Python."""
    try:
        config = sim.load_config(source, overrides)
    # ValidationError first: it is a ValueError too
    except ValidationError as exc:        # unknown parameter, wrong type, out of range
        return report(from_validation_error(exc))
    except (ValueError, OSError, yaml.YAMLError) as exc:   # no such file or preset, bad override
        return report(from_load_error(exc))
    return report(check_config(config))


changes = {"technology.mcs": 12}
findings = check("nr_sbsps_highway", changes)
if findings["ok"]:
    result = sim.run("nr_sbsps_highway", changes, write=True, strict=True)
    print(result.folder, json.dumps([d["code"] for d in result.diagnostics]))
```

## Instructions for an assistant

Text to give an AI assistant, for example in the instructions of a project,
before asking it to run studies:

```text
You run WiLabV2Xsim (Python), a V2X network simulator, through its command line.
- Start from a preset; show the configuration with `wilabv2xsim config`.
- Before every run, run `wilabv2xsim check` with the same configuration, `--set`,
  `--strict` and `--accept` arguments, and read its JSON. Do not pass `--json` or
  `--no-write` to `check`: it always prints JSON, and it rejects them.
- Fix every error. For every warning, either change the configuration or tell me
  why it is intended, and pass `--accept CODE` for it (one `--accept` per code).
- Run with `--json --strict`. Match diagnostics on `code`, never on the message.
- After every run, read `summary.diagnostics`: `--strict` does not stop the `RUN_`
  warnings. Explain each one, or say why it does not matter, before using the numbers.
- Never change files inside a run folder. Report the version, the seeds and the
  run folders with every number.
- Use at least five seeds before comparing two configurations, and give the
  interval from the spread between seeds.
- If the exit status is not 0, 2 or 4, stop and report it: it is a bug.
```

## What is planned

- **An MCP server**, so that any MCP client can check, run and read the
  simulator through typed tools, without writing or executing code.
- **A public benchmark** that measures how well agents of different models
  conduct V2X studies with each interface: the command line, Python and MCP.
