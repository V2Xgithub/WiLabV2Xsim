"""Command line: ``wilabv2xsim run|config|check|presets|validate|schema``.

    wilabv2xsim run nr_sbsps_highway --set technology.mcs=12 --set simulation.seed=3
    wilabv2xsim config my_experiment.yaml          # print the effective configuration
    wilabv2xsim check my_experiment.yaml           # errors, warnings and info as JSON, without running
    wilabv2xsim presets                            # list the ready-made configurations
    wilabv2xsim validate aloha                     # SB-DS vs slotted ALOHA table
    wilabv2xsim validate sps                       # SB-SPS, co-located nodes, vs exact results
    wilabv2xsim schema                             # JSON Schema of a configuration

Exit codes: 0 done (possibly with warnings), 2 configuration errors (or
warnings with ``--strict``, or a ``run_id`` whose folder exists: nothing
runs), 4 the run finished but failed a consistency
check (``RUN_CONSERVATION``) or raised a simulation error. A command line
that cannot be parsed (an unknown command or option) also exits with 2,
with the usage on stderr and no JSON, even with ``--json``.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
import math
from pathlib import Path
import sys
import warnings

import yaml

PRESETS = Path(__file__).parent / "presets"


def _print_diagnostics(found) -> None:
    """Diagnostics on stderr, one line each, with the hint below."""
    for d in found:
        d = d if isinstance(d, dict) else d.as_dict()
        if d["accepted"]:
            continue
        where = f" ({', '.join(d['paths'])})" if d["paths"] else ""
        print(f"{d['severity']} {d['code']}{where}: {d['message']} {d['consequence']}".rstrip(), file=sys.stderr)
        if d["hint"]:
            print(f"  hint: {d['hint']}", file=sys.stderr)


def _load(args):
    """Configuration and diagnostics (accepted warnings marked); on a load or schema error, the diagnostics only."""
    from pydantic import ValidationError

    from .config import load_config
    from .diagnostics import check_config, from_load_error, from_validation_error
    try:
        cfg = load_config(args.config, args.set)
    except ValidationError as exc:
        return None, from_validation_error(exc)
    except (ValueError, OSError, yaml.YAMLError) as exc:
        return None, from_load_error(exc)
    accept = set(getattr(args, "accept", ()))
    return cfg, [replace(d, accepted=True) if d.severity == "warning" and d.code in accept else d
                 for d in check_config(cfg)]


def _blocking(args, found) -> bool:
    """Errors, or with --strict warnings that were not accepted."""
    return any(d.severity == "error" or (getattr(args, "strict", False) and d.severity == "warning"
                                         and not d.accepted) for d in found)


def _cmd_run(args) -> int:
    from .core.kernel import SimulationError
    from .diagnostics import DiagnosticWarning
    from .simulation import run
    cfg, found = _load(args)
    if cfg is None or _blocking(args, found):
        return _fail(args, found)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DiagnosticWarning)   # printed below, with the run-time ones
            result = run(cfg, write=not args.no_write, strict=args.strict, accept=args.accept)
    except FileExistsError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc), "folder": None}))
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except SimulationError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": f"the simulation failed: {exc}", "folder": None}))
        print(f"error: the simulation failed: {exc}", file=sys.stderr)
        return 4
    s = result.summary()
    prr = result.metrics.prr_table()
    at = {}
    for d in (50, 100, 200, 300, 500):
        k = int(d / result.metrics.bin_m) - 1
        if 0 <= k < len(prr["prr"]):
            p = float(prr["prr"][k])
            at[d] = p if math.isfinite(p) else None    # no sample in the bin
    failed = not result.ok
    if args.json:
        print(json.dumps({"ok": not failed, "folder": str(result.folder) if result.folder else None,
                          "summary": s, "prr_at_m": at}, indent=2, allow_nan=False))
    else:
        _print_diagnostics(result.diagnostics)
        print(yaml.safe_dump({k: v for k, v in s.items() if k != "diagnostics"}, sort_keys=False).rstrip())
        for d, p in at.items():
            print(f"PRR at {d:>4} m: {p:.4f}" if p is not None else f"PRR at {d:>4} m: no sample")
        codes = [d["code"] for d in result.diagnostics if d["severity"] != "info"]
        if codes:
            print("diagnostics: " + ", ".join(codes))
        if result.folder:
            print(f"results: {result.folder}")
    return 4 if failed else 0


def _fail(args, found) -> int:
    from .diagnostics import report
    if getattr(args, "json", False):
        print(json.dumps({**report(found), "ok": False}, indent=2))
    else:
        _print_diagnostics(found)
    return 2


def _cmd_config(args) -> int:
    from .config import to_dict
    cfg, found = _load(args)
    if cfg is not None:
        print(yaml.safe_dump(to_dict(cfg), sort_keys=False).rstrip())
    _print_diagnostics(found)
    return 2 if cfg is None or any(d.severity == "error" for d in found) else 0


def _cmd_check(args) -> int:
    """Errors, warnings and info of a configuration as JSON on stdout (for scripts and agents).

    ``ok`` is false when the run would not start: errors, or with --strict warnings not accepted.
    """
    from .diagnostics import report
    _, found = _load(args)
    blocking = _blocking(args, found)
    print(json.dumps({**report(found), "ok": not blocking}, indent=2))
    return 2 if blocking else 0


def _cmd_presets(args) -> int:
    for p in sorted(PRESETS.glob("*.yaml")):
        first = p.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        print(f"{p.stem:<28} {first}")
    return 0


def _cmd_validate(args) -> int:
    from .validation.scenarios import aloha_sweep, sps_colocated_sweep
    if args.which == "sps":
        t = sps_colocated_sweep(seeds=args.seeds, duration_s=args.duration or 50.0)
        print("SB-SPS, co-located nodes, S = 100 slots, against exact results")
        print(f"{'N':>5} {'F':>3}  {'case':<34} {'PRR sim':>9} {'+-95%':>7} {'PRR exact':>10}")
        for i in range(len(t["n_nodes"])):
            case = "sensing, simultaneous, never left" if t["frozen"][i] else "no sensing"
            print(f"{t['n_nodes'][i]:5.0f} {t['subchannels'][i]:3.0f}  {case:<34} "
                  f"{t['prr_sim'][i]:9.4f} {t['prr_ci95'][i]:7.4f} {t['prr_exact'][i]:10.4f}")
        return 0
    t = aloha_sweep(seed=args.seed, duration_s=args.duration or 20.0)
    print(f"{'N':>5} {'G':>6} {'PRR sim':>9} {'+-95%':>7} {'PRR th':>8} {'S sim':>7} {'S th':>7} {'G e^-G':>7}")
    for i in range(len(t["n_nodes"])):
        print(f"{t['n_nodes'][i]:5.0f} {t['load_G'][i]:6.3f} {t['prr_sim'][i]:9.4f} {t['prr_ci95'][i]:7.4f} "
              f"{t['prr_theory'][i]:8.4f} {t['throughput_sim'][i]:7.4f} {t['throughput_theory'][i]:7.4f} "
              f"{t['throughput_G_exp_minus_G'][i]:7.4f}")
    return 0


def _cmd_schema(args) -> int:
    from .config import json_schema
    print(json.dumps(json_schema(), indent=2))
    return 0


def _strict_options(p) -> None:
    p.add_argument("--strict", action="store_true",
                   help="treat the warnings on the configuration (CFG_) as errors; the warnings "
                        "after the run (RUN_) are only reported")
    p.add_argument("--accept", action="append", default=[], metavar="CODE",
                   help="a warning that is expected: allowed with --strict, recorded as accepted")


DOCS = "https://github.com/V2Xgithub/WiLabV2Xsim/wiki"

EPILOG = f"""\
a typical session:
  wilabv2xsim presets                                   ready-made configurations
  wilabv2xsim config nr_sbsps_highway                   every parameter with its value
  wilabv2xsim check nr_sbsps_highway --set technology.mcs=12
  wilabv2xsim run nr_sbsps_highway --set technology.mcs=12 --json

parameters: `wilabv2xsim schema` prints each one with its type, default, range
and description; --set takes the dotted path shown by `config`.
documentation: {DOCS}
for AI agents (exit codes, JSON, diagnostics): {DOCS}/AI-agents
"""

SET_HELP = "override a parameter by its dotted path, e.g. technology.mcs=12 (repeatable)"


def main(argv: list[str] | None = None) -> int:
    from . import __version__
    parser = argparse.ArgumentParser(prog="wilabv2xsim", description="WiLabV2Xsim V2X network simulator",
                                     epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="version", version=f"wilabv2xsim {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run", help="run a simulation", epilog=f"documentation: {DOCS}")
    p.add_argument("config", help="YAML file or preset name")
    p.add_argument("--set", action="append", default=[], metavar="PATH=VALUE", help=SET_HELP)
    p.add_argument("--no-write", action="store_true", help="do not write the run folder")
    p.add_argument("--json", action="store_true",
                   help="print one JSON object: the summary with its diagnostics, and the PRR "
                        "at 50, 100, 200, 300 and 500 m (the distance bin that ends there)")
    _strict_options(p)
    p.set_defaults(func=_cmd_run)
    p = sub.add_parser("config", help="print the effective configuration")
    p.add_argument("config", nargs="?", default=None)
    p.add_argument("--set", action="append", default=[], metavar="PATH=VALUE", help=SET_HELP)
    p.set_defaults(func=_cmd_config)
    p = sub.add_parser("check", help="check a configuration without running it (JSON)")
    p.add_argument("config", nargs="?", default=None)
    p.add_argument("--set", action="append", default=[], metavar="PATH=VALUE", help=SET_HELP)
    _strict_options(p)
    p.set_defaults(func=_cmd_check)
    p = sub.add_parser("presets", help="list the ready-made configurations")
    p.set_defaults(func=_cmd_presets)
    p = sub.add_parser("validate", help="run a validation campaign")
    p.add_argument("which", choices=["aloha", "sps"],
                   help="aloha: SB-DS against slotted ALOHA; sps: SB-SPS with co-located nodes")
    p.add_argument("--seed", type=int, default=1, help="aloha: the seed")
    p.add_argument("--seeds", type=int, default=8, help="sps: independent seeds per point")
    p.add_argument("--duration", type=float, default=None, help="seconds per run (aloha 20, sps 50)")
    p.set_defaults(func=_cmd_validate)
    p = sub.add_parser("schema", help="print the JSON Schema of a configuration: every parameter "
                                      "with its type, default, range and description")
    p.set_defaults(func=_cmd_schema)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
