"""Run folders: configuration, manifest and metrics of one simulation.

A run is written to ``<output_dir>/<run_id>/`` through a staging folder and
published with one atomic rename, so a folder that exists is always complete
and is never overwritten:

    config.yaml      effective configuration (defaults + file + overrides)
    manifest.json    who, when, which code, which seed, how long
    <metric>.csv     one tidy table per metric
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from typing import Any

import numpy as np
import yaml

from . import __version__


def _git_state() -> dict[str, Any]:
    """Commit and working-copy state of the source checkout this package runs from.

    An installed wheel has no commit of its own: the git repository that happens
    to contain the environment is not the simulator's, so it is not reported.
    """
    unknown = {"commit": None, "dirty": None}
    package = Path(__file__).resolve().parent
    root = package.parents[1]
    if not (root / "pyproject.toml").is_file() or package != root / "src" / "wilabv2xsim":
        return unknown
    try:
        top = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True,
                             text=True, check=True).stdout.strip()
        if Path(top).resolve() != root:
            return unknown
        sha = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True,
                             text=True, check=True).stdout.strip()
        dirty = bool(subprocess.run(["git", "-C", str(root), "status", "--porcelain"],
                                    capture_output=True, text=True, check=True).stdout.strip())
        return {"commit": sha, "dirty": dirty}
    except (OSError, subprocess.CalledProcessError):
        return unknown


def config_sha256(config: dict) -> str:
    """Digest of an effective configuration, independent of the key order."""
    return hashlib.sha256(yaml.safe_dump(config, sort_keys=True).encode()).hexdigest()


def manifest(config: dict, *, seed: int, wallclock_s: float, status: str,
             extra: dict | None = None, git: dict[str, Any] | None = None) -> dict:
    """Provenance of a run. ``git`` is the code state read when the run started;
    without it the state is read now."""
    out = {
        "simulator": "wilabv2xsim",
        "version": __version__,
        "implementation": "Python",
        "derived_from": "the MATLAB version of WiLabV2Xsim (GPL-3.0)",
        **(git if git is not None else _git_state()),
        "created_utc": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "platform": platform.platform(),
        "seed": seed,
        "config_sha256": config_sha256(config),
        "wallclock_s": round(wallclock_s, 3),
        "status": status,
    }
    if extra:
        out.update(extra)
    return out


def write_csv(path: Path, columns: dict[str, np.ndarray]) -> None:
    """Write equal-length columns as CSV; floats with 17 significant digits."""
    names = list(columns)
    arrays = [np.asarray(columns[n]) for n in names]
    with open(path, "w", encoding="utf-8") as f:
        f.write(",".join(names) + "\n")
        for row in zip(*arrays):
            f.write(",".join(_fmt(v) for v in row) + "\n")


def _fmt(v: Any) -> str:
    if isinstance(v, (float, np.floating)):
        return "" if np.isnan(v) else f"{v:.17g}"
    return str(v)


def _json_safe(value: Any) -> Any:
    """``value`` with the non-finite floats as the strings "inf", "-inf" and "nan": JSON has no such
    numbers, and Python's ``Infinity`` is not read by browsers or ``jq``."""
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if isinstance(value, float) and not np.isfinite(value):
        return "nan" if np.isnan(value) else ("inf" if value > 0 else "-inf")
    return value


def publish_run(output_dir: str | Path, run_id: str, config: dict, manifest_data: dict,
                tables: dict[str, dict[str, np.ndarray]], *, unique: bool = False) -> Path:
    """Write the run folder atomically and return its path.

    An existing folder is never overwritten. With ``unique`` (generated names) a
    taken name gets a suffix ``-2``, ``-3``, ...; otherwise it is an error.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    if not unique and (output_dir / run_id).exists():
        raise FileExistsError(f"{output_dir / run_id} already exists; runs are never overwritten")
    staging = Path(tempfile.mkdtemp(prefix=f".staging-{run_id}-", dir=output_dir))
    with open(staging / "config.yaml", "w", encoding="utf-8") as f:
        yaml.safe_dump(config, f, sort_keys=False)
    with open(staging / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(_json_safe(manifest_data), f, indent=2, allow_nan=False)
    for name, columns in tables.items():
        write_csv(staging / f"{name}.csv", columns)
    for n in range(1, 10_000 if unique else 2):
        final = output_dir / (run_id if n == 1 else f"{run_id}-{n}")
        if final.exists():
            continue
        try:
            staging.rename(final)          # fails if another process took the name meanwhile
            return final
        except OSError:
            if not final.exists():
                raise
    shutil.rmtree(staging, ignore_errors=True)
    raise FileExistsError(f"{output_dir / run_id} already exists; runs are never overwritten")
