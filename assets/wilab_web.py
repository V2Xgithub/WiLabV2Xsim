"""The bridge between the page "Try it in the browser" and the WiLabV2Xsim package, run by Pyodide.

Four functions, each taking and returning JSON text: ``presets()``, ``check(yaml_text)``,
``simulate(yaml_text)`` and ``merge(yaml_text, sets)``. They call the same functions as the command
line (``wilabv2xsim check``, ``wilabv2xsim run --no-write`` and its ``--set`` overrides), so the page
shows exactly what the package does. The file also imports under ordinary Python:
generate/make_data.py runs the same functions to write data/try_reference.json, which
dev/checks.html compares with the browser.
"""
from __future__ import annotations

import json
import math
import time
import warnings
from pathlib import Path

import numpy as np
import yaml
from pydantic import ValidationError

import wilabv2xsim
from wilabv2xsim.config import ConfigFileError, _set_dotted, load_config, to_dict
from wilabv2xsim.core.kernel import SimulationError
from wilabv2xsim.diagnostics import check_config, from_load_error, from_validation_error, report
from wilabv2xsim.simulation import run

PRESETS = Path(wilabv2xsim.__file__).parent / "presets"

# Presets of the package that the site does not show (the Try page, the gallery, the lessons) until their
# owners clear them for publication: they come from configurations that were never released. The package
# itself is not changed; emptying this set and regenerating the data puts them back.
NOT_ON_SITE = frozenset({"wilab_benchmark_ds", "wilab_benchmark_sps"})

# what the messages call the text of the editor, where the command line names the file
SOURCE = "the configuration"


def _plain(v):
    """JSON-safe values: numpy scalars to Python, NaN and infinities to None."""
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, np.generic):
        v = v.item()
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


def presets() -> str:
    out = []
    for p in sorted(PRESETS.glob("*.yaml")):
        if p.stem in NOT_ON_SITE:
            continue
        text = p.read_text(encoding="utf-8")
        out.append({"name": p.stem, "title": text.splitlines()[0].lstrip("# ").strip(), "yaml": text})
    return json.dumps({"version": wilabv2xsim.__version__, "presets": out, "withheld": sorted(NOT_ON_SITE)})


def _tree(text: str) -> dict:
    """The sections of a configuration text; ConfigFileError, as load_config raises for a file, if the
    text is not YAML or not a mapping of sections."""
    try:
        tree = yaml.safe_load(text) or {}
    except yaml.YAMLError as exc:
        raise ConfigFileError(SOURCE, exc) from exc
    if not isinstance(tree, dict):
        raise ConfigFileError(SOURCE, "the top level is not a mapping of sections")
    return tree


def _load(text: str):
    """Configuration and diagnostics, as ``wilabv2xsim check`` finds them in a file with this text."""
    try:
        cfg = load_config(_tree(text))
    except ValidationError as exc:
        return None, from_validation_error(exc)
    except (ValueError, OSError) as exc:
        return None, from_load_error(exc)
    return cfg, check_config(cfg)


def check(text: str) -> str:
    """What ``wilabv2xsim check`` prints, plus the effective configuration and what the run costs."""
    cfg, found = _load(text)
    out = report(found)
    out["ok"] = cfg is not None and out["ok"]
    if cfg is not None:
        out["effective"] = yaml.safe_dump(to_dict(cfg), sort_keys=False)
        tc = cfg.technology
        out["cost"] = {"nodes": _nodes(cfg), "duration_s": cfg.simulation.duration_s,
                       "scenario": cfg.scenario.type,
                       "technology": tc.scheduling if tc.type == "nr_sidelink" else tc.type}
    return json.dumps(_plain(out))


def _nodes(cfg) -> int:
    sc = cfg.scenario
    if sc.type == "fixed":
        return len(sc.positions) if sc.positions else sc.n_nodes
    lanes = 2 * sc.lanes_per_direction
    return max(1, round(sc.density_per_km * sc.road_length_m / 1000)) if lanes else 0


def simulate(text: str) -> str:
    """Run without writing a folder, as ``wilabv2xsim run --no-write``; the metrics as JSON.

    ``ok`` is false, as the command line exits with code 4, when the run finished but failed a
    consistency check (an error among ``diagnostics``) or stopped on a simulation error (``failed``).
    """
    cfg, found = _load(text)
    if cfg is None or any(d.severity == "error" for d in found):
        return json.dumps(_plain({**report(found), "ok": False, "ran": False}))
    t0 = time.perf_counter()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")              # the diagnostics are returned with the result
            result = run(cfg, write=False)
    except SimulationError as exc:
        return json.dumps(_plain({**report(found), "ok": False, "ran": False,
                                  "failed": f"the simulation failed: {exc}"}))
    except Exception as exc:                             # any other error of the run: the same record, not a crash
        return json.dumps(_plain({**report(found), "ok": False, "ran": False,
                                  "failed": f"the simulation failed: {type(exc).__name__}: {exc}"}))
    m = result.metrics
    prr = m.prr_table()
    summary = {k: v for k, v in result.summary().items() if k != "diagnostics"}
    return json.dumps(_plain({
        "ran": True, "ok": bool(result.ok), "seconds": time.perf_counter() - t0,
        "version": wilabv2xsim.__version__, "config": to_dict(cfg), "summary": summary,
        "diagnostics": result.diagnostics,
        "prr": {"distance_m": prr["distance_m"], "prr": prr["prr"], "total": prr["total"],
                "received": prr["received"], "bin_m": m.bin_m},
        "delay": {"bin_ms": m.delay_bin_ms, "hist": m.delay_hist},
        "paoi": {"bin_ms": m.paoi_bin_ms, "hist": m.paoi_hist},
    }), allow_nan=False)


def merge(text: str, sets: str = "[]") -> str:
    """The configuration ``text`` with overrides applied as ``wilabv2xsim run --set`` applies them,
    written back as YAML for the editor of the page (links ``tools/try.html#preset=…&set=path=value``).

    ``sets`` is a JSON list of ``"path=value"`` strings. As in load_config, each value is read as YAML
    (``12``, ``0.8``, ``true`` and ``[1, 2]`` get their natural types) and set at its dotted path, a
    section created if missing. The result keeps the comment lines at the top of ``text`` and names
    the overrides in one more. Whether the result is a valid configuration is for :func:`check` to
    say; here only a text or an override that cannot be read is an error, with the diagnostic of the
    command line (CFG_FILE_UNREADABLE, CFG_BAD_OVERRIDE), and the text is returned unchanged.
    """
    items = [str(s) for s in json.loads(sets)]
    try:
        tree = _tree(text)
        for item in items:                          # the list branch of load_config
            if "=" not in item:
                raise ValueError(f"override {item!r} must be path=value")
            k, v = item.split("=", 1)
            _set_dotted(tree, k.strip(), yaml.safe_load(v))
    except (ValueError, OSError, yaml.YAMLError) as exc:
        return json.dumps(_plain({"ok": False, "yaml": text, "applied": [],
                                  "diagnostics": [d.as_dict() for d in from_load_error(exc)]}))
    head = []
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        head.append(line)
    if items:
        head.append("# with " + " ".join(f"--set {s}" for s in items))
    body = yaml.safe_dump(tree, sort_keys=False, default_flow_style=None, allow_unicode=True, width=88) if tree else ""
    return json.dumps(_plain({"ok": True, "yaml": "\n".join(head + [body]).rstrip() + "\n", "applied": items,
                              "diagnostics": []}))
