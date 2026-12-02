#!/usr/bin/env python3
"""Generate the generated pages of the WiLabV2Xsim wiki and check the others against the code.

Usage:
    build.py              write the generated pages, then check every page
    build.py --check      only check, also that the generated pages are up to date
                          (exit status 1 on any problem)
    build.py --examples   also run every Python example of the wiki, with shortened runs

Generated:
- Parameter-reference.md, from the pydantic models of ``wilabv2xsim.config``
  (paths as written with --set, types, defaults, ranges, descriptions);
- Changelog.md, from CHANGELOG.md of the repository.

Checked on every page:
- every diagnostic code of ``wilabv2xsim.diagnostics`` is documented in Diagnostics.md,
  and every code named in the wiki exists;
- every parameter path written in backticks (``technology.t2_ms``) exists;
- every preset and every command-line subcommand is mentioned;
- every link to another wiki page points to an existing page, and its anchor to a heading;
- every image exists and is used.

Run it with the project's Python, from the repository root. The pages are
published to the GitHub wiki by sync.py (see .github/workflows/wiki.yml).
"""
from __future__ import annotations

import argparse
import re
import sys
import types
import typing
from pathlib import Path

from pydantic import BaseModel
from pydantic_core import PydanticUndefined

REPO = Path(__file__).resolve().parents[2]
WIKI = REPO / "docs" / "wiki"
SRC = REPO / "src" / "wilabv2xsim"
sys.path.insert(0, str(SRC.parent))

from wilabv2xsim import config as C  # noqa: E402

# pages of the existing WiLabV2Xsim (MATLAB) wiki, kept as they are
MATLAB_PAGES = {"1.-Home", "2.-Tutorial", "How-To-Link-SUMO", "How-to-set-periodic-or-aperiodic-packet",
                "Output-File-Format-Description"}
# dotted names in backticks that are not parameters: files, random streams, Python attributes, and the
# misspelling shown on purpose in the examples of errors
NOT_PARAMETERS = {"simulation.py", "channel.shadowing", "channel.fading", "metrics.counters", "technology.mcss"}
FILE_SUFFIXES = (".md", ".png", ".svg", ".pdf", ".csv", ".yaml", ".yml", ".py", ".json", ".txt")

SECTION_NOTES = {
    "simulation": "Length of the run, seed and output folder.",
    "scenario": "Where the nodes are and how they move. Choose the variant with `scenario.type`.",
    "traffic": "When packets are generated, how large they are, and their delay budget.",
    "traffic.interval": "Time between two packets of a node. Choose the variant with `traffic.interval.type`.",
    "traffic.size": "Size of each packet. Choose the variant with `traffic.size.type`.",
    "channel": "Large-scale gains and fading.",
    "channel.path_loss": "Path-loss model and its parameters.",
    "technology": "Access technology and its parameters. Choose the variant with `technology.type`; "
                  "the radio parameters are common to both.",
    "metrics": "Which receivers and links are counted.",
}


# ----------------------------------------------------------------- generation

def _type_name(ann) -> str:
    origin = typing.get_origin(ann)
    args = typing.get_args(ann)
    if origin is typing.Annotated:
        return _type_name(args[0])
    if origin is typing.Literal:
        return "one of " + ", ".join(f"`{a}`" for a in args)
    if origin in (typing.Union, types.UnionType):
        parts = [_type_name(a) for a in args if a is not type(None)]
        return " or ".join(parts) + (" or null" if type(None) in args else "")
    if origin is list:
        inner = args[0] if args else None
        if typing.get_origin(inner) is tuple:
            return "list of [x, y]"
        return f"list of {_type_name(inner)}"
    return {float: "number", int: "integer", bool: "true/false", str: "text"}.get(ann, getattr(ann, "__name__", str(ann)))


def _default(field) -> str:
    d = field.default
    if d is PydanticUndefined:
        return ""
    if d is None:
        return "null"
    if isinstance(d, bool):
        return "true" if d else "false"
    if isinstance(d, (list, tuple)):
        return "[" + ", ".join(str(x) for x in d) + "]"
    if isinstance(d, BaseModel):
        return ""
    return str(d)


def _range(field) -> str:
    out = []
    for m in field.metadata:
        for attr, sym in (("gt", ">"), ("ge", "≥"), ("lt", "<"), ("le", "≤")):
            v = getattr(m, attr, None)
            if v is not None:
                out.append(f"{sym} {v:g}" if isinstance(v, float) else f"{sym} {v}")
        if getattr(m, "min_length", None):
            out.append(f"at least {m.min_length} item(s)")
    return ", ".join(out)


def _escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _models(ann) -> list[type[BaseModel]]:
    """The pydantic models a field can hold (one, or the variants of a union)."""
    if typing.get_origin(ann) is typing.Annotated:
        ann = typing.get_args(ann)[0]
    if isinstance(ann, type) and issubclass(ann, BaseModel):
        return [ann]
    return [a for a in typing.get_args(ann) if isinstance(a, type) and issubclass(a, BaseModel)]


def _table(model: type[BaseModel], prefix: str) -> list[str]:
    rows = ["| Parameter | Type | Default | Range | Description |", "|---|---|---|---|---|"]
    for name, field in model.model_fields.items():
        if _models(field.annotation) or name in ("schema_version", "type"):
            continue
        desc = _escape(field.description or "")
        rows.append(f"| `{prefix}{name}` | {_escape(_type_name(field.annotation))} | {_escape(_default(field))} | "
                    f"{_escape(_range(field))} | {desc} |")
    return rows if len(rows) > 2 else []


def _section(model: type[BaseModel], path: str, level: int, out: list[str]) -> None:
    """Write the table of ``model`` at ``path``, then its sub-sections, depth first."""
    rows = _table(model, path + ".")
    if rows:
        out.extend(rows)
        out.append("")
    for name, field in model.model_fields.items():
        variants = _models(field.annotation)
        if not variants:
            continue
        sub = f"{path}.{name}"
        out.append(f"{'#' * level} `{sub}`")
        out.append("")
        if sub in SECTION_NOTES:
            out.append(SECTION_NOTES[sub])
            out.append("")
        if len(variants) == 1:
            _section(variants[0], sub, level + 1, out)
        else:
            for v in variants:
                tag = v.model_fields["type"].default
                out.append(f"{'#' * (level + 1)} `{sub}.type: {tag}`")
                out.append("")
                if v.__doc__ and v.__doc__.strip() and not v.__doc__.startswith(("Usage docs", "!!!")):
                    out.append(v.__doc__.strip().splitlines()[0])
                    out.append("")
                _section(v, sub, level + 2, out)


def parameter_reference() -> str:
    out = [
        "# Parameter reference",
        "",
        "<!-- Generated by tools/wiki/build.py from src/wilabv2xsim/config.py. Do not edit by hand. -->",
        "",
        "Every parameter of a run, with the path you write in a YAML file or after `--set`, its type, "
        "default and allowed range. Anything you do not write keeps its default. The source of this page "
        "is [`src/wilabv2xsim/config.py`](https://github.com/V2Xgithub/WiLabV2Xsim/blob/HEAD/src/wilabv2xsim/config.py); "
        "`wilabv2xsim config` prints the values of a given configuration.",
        "",
        "Sections with variants (`scenario`, `traffic.interval`, `traffic.size`, `technology`) accept only "
        "the parameters of the chosen `type`; if `type` is not written, the default variant is used.",
        "",
        "Two defaults depend on other settings while they are left unset (`null`): `technology.rri_ms` "
        "(SB-SPS) follows the generation period, and `channel.path_loss.l0_db` and `beta` follow the "
        "path-loss model. The `config.yaml` of every run writes the values used as numbers "
        "([Configuration](Configuration#defaults-that-depend-on-other-settings)).",
        "",
    ]
    for name, field in C.Config.model_fields.items():
        variants = _models(field.annotation)
        if not variants:
            continue
        out.append(f"## `{name}`")
        out.append("")
        if name in SECTION_NOTES:
            out.append(SECTION_NOTES[name])
            out.append("")
        if len(variants) == 1:
            _section(variants[0], name, 3, out)
        else:
            for v in variants:
                tag = v.model_fields["type"].default
                default = " (default)" if field.default.__class__ is v else ""
                out.append(f"### `{name}.type: {tag}`{default}")
                out.append("")
                _section(v, name, 4, out)
    text = "\n".join(out).rstrip() + "\n"
    # mark the default variant of nested sections too
    for path, tag in C.VARIANT_DEFAULTS.items():
        dotted = ".".join(path)
        text = text.replace(f"`{dotted}.type: {tag}`\n", f"`{dotted}.type: {tag}` (default)\n")
    return text


WIKI_URL = "https://github.com/V2Xgithub/WiLabV2Xsim/wiki/"


def changelog_page() -> str:
    """CHANGELOG.md as a wiki page: its links to wiki pages become relative, so they are checked."""
    lines = (REPO / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "# Changelog":
        raise SystemExit("CHANGELOG.md must start with '# Changelog'")
    head = [
        "# Changelog",
        "",
        "<!-- Generated by tools/wiki/build.py from CHANGELOG.md. Do not edit by hand. -->",
        "",
        "The changes of each release of the Python version of WiLabV2Xsim. This page is "
        "[`CHANGELOG.md`](https://github.com/V2Xgithub/WiLabV2Xsim/blob/HEAD/CHANGELOG.md) of the "
        "repository, copied here at each release. How the Python version relates to the MATLAB "
        "version: [Versions and porting](Versions-and-porting).",
    ]
    body = "\n".join(lines[1:]).replace(WIKI_URL, "")
    return "\n".join(head) + "\n" + body.rstrip() + "\n"


# generated page -> (its source, the function that writes it)
GENERATED = {"Parameter-reference.md": ("config.py", parameter_reference),
             "Changelog.md": ("CHANGELOG.md", changelog_page)}


# ----------------------------------------------------------------------- checks

def _all_paths() -> set[str]:
    paths: set[str] = set()

    def walk(model, prefix):
        for name, field in model.model_fields.items():
            p = f"{prefix}{name}"
            variants = _models(field.annotation)
            paths.add(p)
            for v in variants:
                walk(v, p + ".")
    walk(C.Config, "")
    return paths


def _codes_in_source() -> set[str]:
    text = (SRC / "diagnostics.py").read_text(encoding="utf-8")
    return set(re.findall(r'"((?:CFG|RUN)_[A-Z0-9_]+)"', text))


def check() -> list[str]:
    problems: list[str] = []
    pages = {p.stem: p.read_text(encoding="utf-8") for p in WIKI.glob("*.md")}
    every = "\n".join(pages.values())
    known = set(pages) | MATLAB_PAGES
    # links between pages, their anchors, and images
    def slug(heading: str) -> str:
        return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")
    anchors = {n: {slug(h) for h in re.findall(r"^#+ (.+)$", t, re.M)} for n, t in pages.items()}
    for name, text in pages.items():
        for target, anchor in re.findall(r"\]\(([^)#\s]*)(?:#([^)]*))?\)", text):
            if "://" in target or target.startswith(("mailto:", "/")):
                continue
            if target.endswith(FILE_SUFFIXES):
                if not (WIKI / target).exists():
                    problems.append(f"{name}: missing file {target!r}")
                continue
            page = target or name
            if page not in known:
                problems.append(f"{name}: link to a missing page {target!r}")
            elif anchor and page in anchors and anchor not in anchors[page]:
                problems.append(f"{name}: link to a missing heading {page}#{anchor}")
    for img in sorted((WIKI / "images").glob("*")) if (WIKI / "images").is_dir() else []:
        if f"images/{img.name}" not in every:
            problems.append(f"image {img.name} is not used by any page")
    # parameter paths in backticks
    paths = _all_paths()
    roots = tuple(f"{s}." for s in C.Config.model_fields)
    for name, text in pages.items():
        for token in re.findall(r"`([a-z_]+(?:\.[a-z0-9_]+)+)(?:=[^`]*)?`", text):
            if (token.startswith(roots) and token not in paths and token not in NOT_PARAMETERS
                    and not token.endswith(".py")):   # module files, as in the In the code tables
                problems.append(f"{name}: unknown parameter `{token}`")
    # diagnostic codes
    codes = _codes_in_source()
    diag = pages.get("Diagnostics", "")
    for code in sorted(codes):
        if code not in diag:
            problems.append(f"Diagnostics: code {code} is not documented")
    for code in sorted(set(re.findall(r"\b((?:CFG|RUN)_[A-Z0-9_]+)\b", every)) - codes):
        if not code.endswith("_"):
            problems.append(f"the wiki names {code}, which the code does not have")
    # presets and commands
    for preset in sorted(p.stem for p in (SRC / "presets").glob("*.yaml")):
        if preset not in every:
            problems.append(f"preset {preset} is not mentioned")
    for cmd in ("run", "config", "check", "presets", "validate", "schema"):
        if f"wilabv2xsim {cmd}" not in every:
            problems.append(f"command `wilabv2xsim {cmd}` is not mentioned")
    return problems


# ------------------------------------------------------------------ examples

PRELUDE = """
import os, warnings
os.environ.setdefault("MPLBACKEND", "Agg")
warnings.simplefilter("ignore")
import wilabv2xsim.simulation as _sim
_run = _sim.run
def _short(config=None, overrides=None, **kw):
    # the examples run as written, only shorter
    if isinstance(overrides, list):
        overrides = dict(o.split("=", 1) for o in overrides)
    overrides = {**(overrides or {}), "simulation.duration_s": 1.5, "simulation.warmup_s": 0.5}
    return _run(config, overrides, **kw)
_sim.run = _short
"""


def run_examples() -> list[str]:
    """Run every Python block of the wiki, with runs shortened to 1.5 s, in a scratch folder that holds
    the files the examples name (my_study.yaml, a run folder)."""
    import subprocess
    import tempfile
    problems = []
    with tempfile.TemporaryDirectory(prefix="wiki-examples-") as tmp:
        tmp = Path(tmp)
        started = (WIKI / "Getting-started.md").read_text(encoding="utf-8")
        study = re.search(r"```yaml\n# my_study.yaml\n(.*?)```", started, re.S)
        (tmp / "my_study.yaml").write_text(study.group(1) if study else "{}\n", encoding="utf-8")
        from wilabv2xsim.simulation import run
        folder = run("nr_sbsps_highway", {"simulation.duration_s": 1.5, "simulation.warmup_s": 0.5,
                                          "simulation.output_dir": str(tmp / "results")}, write=True).folder
        for page in sorted(WIKI.glob("*.md")):
            blocks = re.findall(r"```python\n(.*?)```", page.read_text(encoding="utf-8"), re.S)
            for i, code in enumerate(blocks, 1):
                code = re.sub(r'results/\d{8}-\d{6}-s\d+-[0-9a-f]{8}', f"results/{folder.name}", code)
                script = tmp / f"{page.stem}_{i}.py"
                script.write_text(PRELUDE + code, encoding="utf-8")
                out = subprocess.run([sys.executable, str(script)], cwd=tmp, capture_output=True, text=True,
                                     timeout=600)
                status = "ok" if out.returncode == 0 else "FAILED"
                print(f"  example {page.stem} #{i}: {status}")
                if out.returncode:
                    problems.append(f"{page.stem}: Python example {i} failed:\n{out.stderr[-1500:]}")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only check, do not write")
    ap.add_argument("--examples", action="store_true", help="also run every Python example (a few minutes)")
    args = ap.parse_args(argv)
    problems = []
    for name, (source, make) in GENERATED.items():
        page = WIKI / name
        if not args.check:
            page.write_text(make(), encoding="utf-8")
            print(f"wrote docs/wiki/{name}")
        elif not page.exists() or page.read_text(encoding="utf-8") != make():
            problems.append(f"{name} does not match {source}: run tools/wiki/build.py")
    problems += check()
    if args.examples:
        problems += run_examples()
    for p in problems:
        print("  " + p)
    print(f"wiki check: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
