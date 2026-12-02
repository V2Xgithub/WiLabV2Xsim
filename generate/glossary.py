#!/usr/bin/env python3
"""Check the glossary (data/glossary.json) and write its page (learn/glossary.html).

    python generate/glossary.py            # check, then write the page
    python generate/glossary.py --marks    # also list where the pages mark each term with <dfn data-term>

data/glossary.json is written by hand; this script never changes it. It checks that

- the terms are exactly the ids that the pages may mark (IDS below: the list fixed for the lessons);
- every term has a term, a topic and a short definition in plain text (the lessons show it in a popover);
- every link to a lesson step points to an existing lesson and to a step it has (the steps are counted in
  the STEPS of its lesson-*.js), and every other link to a page of the site points to a file that exists;
- every related term exists, and every parameter exists in the configuration of the installed package
  (skipped, with a note, when wilabv2xsim cannot be imported);
- every <dfn data-term> of the pages and of the lesson scripts names a known term.

Then it writes the list of terms, grouped by topic, between `<!-- glossary:start -->` and
`<!-- glossary:end -->` in learn/glossary.html, so the page works without JavaScript and search engines see it.
Run it after editing the glossary or after a lesson changes its steps; it exits with 1 if a check fails.
"""
from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True                             # no __pycache__ in the published branch
sys.path.insert(0, str(SITE / "generate"))
from chrome import LESSONS  # noqa: E402  (the lesson manifest of the site)

GLOSSARY = SITE / "data" / "glossary.json"
PAGE = SITE / "learn" / "glossary.html"
WIKI = "https://github.com/V2Xgithub/WiLabV2Xsim/wiki/"

# The ids the pages may use with <dfn data-term=ID>: fixed with the lessons (never rename one; add new ones).
IDS = """v2x sidelink mode-2 sb-sps sb-ds slot subchannel resource selection-window sensing-window sci reservation
reselection-counter p-keep rsrp rsrp-threshold x-percent-rule half-duplex collision prr aoi paoi delay csma-ca aifs
backoff contention-window cca hidden-vehicle broadcast path-loss shadowing blockage snr sinr link-budget noise-figure
dbm mcs co-located preset seed confidence-interval numerology resource-block resource-pool pscch-pssch
dmrs lte-v2x nr-v2x harq-feedback re-evaluation pre-emption""".split()

# Titles of the wiki pages the glossary links to (the link text); a page missing here shows its name.
WIKI_TITLES = {
    "Home": "Home", "NR-Mode-2": "NR sidelink Mode 2", "NR-Mode-2-SB-SPS": "SB-SPS and the reselection counter",
    "NR-Mode-2-Resource-pool": "Resource pool and packet size", "NR-Mode-2-Selection-window": "Selection window",
    "NR-Mode-2-Sensing-and-selection": "Sensing and selection", "NR-Mode-2-SCI-and-reception": "SCI and reception",
    "IEEE-802.11p": "IEEE 802.11p", "Channel": "Channel", "Metrics": "Metrics", "Validation": "Validation",
    "Configuration": "Configuration", "Results": "Results", "Scenario-and-mobility": "Scenario and mobility",
    "LTE-V2X": "LTE-V2X", "HARQ-feedback": "HARQ feedback", "Re-evaluation": "Re-evaluation",
    "Pre-emption": "Pre-emption",
}


def lesson_steps() -> dict[str, int]:
    """Number of steps of each lesson, counted in the STEPS array of the script its page loads."""
    out = {}
    for lesson in LESSONS:
        page = (SITE / lesson["href"]).read_text()
        scripts = re.findall(r'<script type="module" src="\.\./assets/(lesson-[\w-]+\.js)"', page)
        for name in scripts:
            js = (SITE / "assets" / name).read_text()
            # `const STEPS = [` at any indentation (a lesson may build it inside a function), one `title:` per step
            # two levels deeper, up to the `];` at the indentation of the declaration
            m = re.search(r"\n([ \t]*)const STEPS = \[(.*?)\n\1\];", js, flags=re.S)
            if m:
                out[lesson["id"]] = len(re.findall(rf"\n{m.group(1)} {{4}}title:", m.group(2)))
                break
    return out


def config_paths() -> set[str] | None:
    """Every dotted parameter path of the configuration, from the JSON Schema of the package."""
    try:
        from wilabv2xsim.config import json_schema
    except ImportError:
        return None
    schema = json_schema()
    defs = schema.get("$defs", {})
    paths: set[str] = set()

    def walk(node: dict, prefix: str) -> None:
        if "$ref" in node:
            node = defs[node["$ref"].split("/")[-1]]
        for key in ("anyOf", "oneOf", "allOf"):
            for sub in node.get(key, []):
                walk(sub, prefix)
        for name, sub in node.get("properties", {}).items():
            path = f"{prefix}.{name}" if prefix else name
            paths.add(path)
            walk(sub, path)

    walk(schema, "")
    return paths


def marks() -> dict[str, list[str]]:
    """Where the pages and the lesson scripts mark each term: {id: ["learn/x.html", ...]}."""
    found: dict[str, list[str]] = {}
    files = [p for p in sorted(SITE.rglob("*.html")) if p.relative_to(SITE).parts[0] not in ("generate", "py")]
    files += sorted((SITE / "assets").glob("*.js"))
    for p in files:
        for term in re.findall(r"""data-term=["']([^"']+)["']""", p.read_text()):
            found.setdefault(term, []).append(p.relative_to(SITE).as_posix())
    return found


def check(data: dict) -> list[str]:
    errors = []
    terms = data.get("terms", [])
    topics = {t["id"] for t in data.get("topics", [])}
    ids = [t.get("id") for t in terms]
    for i in sorted(set(IDS) - set(ids)):
        errors.append(f"missing term: {i}")
    for i in sorted(set(ids) - set(IDS)):
        errors.append(f"term not in the fixed list (IDS): {i}")
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f"term defined twice: {i}")
    steps = lesson_steps()
    lesson_ids = {l["id"] for l in LESSONS}
    for i in sorted(lesson_ids - set(steps)):
        errors.append(f"could not count the steps of lesson {i} (no `const STEPS = [` in its script)")
    params = config_paths()
    if params is None:
        print("note: wilabv2xsim is not importable here, so the parameters were not checked")
    for t in terms:
        tid = t.get("id")
        for field in ("term", "topic", "short"):
            if not t.get(field):
                errors.append(f"{tid}: no {field}")
        if t.get("topic") and t["topic"] not in topics:
            errors.append(f"{tid}: unknown topic {t['topic']}")
        for field in ("term", "short", "long"):
            if "<" in t.get(field, "") or ">" in t.get(field, ""):
                errors.append(f"{tid}: {field} must be plain text")
        for link in t.get("lessons", []):
            m = re.fullmatch(r"([\w-]+)\.html(?:#step-(\d+))?", link.get("href", ""))
            if not m or m.group(1) not in lesson_ids:
                errors.append(f"{tid}: not a lesson: {link.get('href')}")
            elif m.group(2) and m.group(1) in steps and not 1 <= int(m.group(2)) <= steps[m.group(1)]:
                errors.append(f"{tid}: {link['href']}: lesson {m.group(1)} has {steps[m.group(1)]} steps")
            if not link.get("label"):
                errors.append(f"{tid}: a lesson link without a label")
        for link in t.get("links", []):
            target = (SITE / "learn" / link.get("href", "").split("#")[0]).resolve()
            if target.is_dir():
                target = target / "index.html"
            if not target.exists():
                errors.append(f"{tid}: no such page: {link.get('href')}")
        for other in t.get("see", []):
            if other not in IDS:
                errors.append(f"{tid}: see also an unknown term: {other}")
        for p in t.get("param", []):
            if params is not None and p not in params:
                errors.append(f"{tid}: no such parameter in the package: {p}")
    for term, where in sorted(marks().items()):
        if term not in IDS:
            errors.append(f"<dfn data-term=\"{term}\"> is not a term of the glossary ({', '.join(sorted(set(where)))})")
    return errors


# ------------------------------------------------------------------------------------------------- the page

def esc(s: str) -> str:
    return html.escape(s, quote=True)


def lesson_label(link: dict) -> str:
    """'Lesson 2, step 5' plus the lesson's short title, from the manifest."""
    name = link["href"].split("#")[0][: -len(".html")]
    lesson = next((l for l in LESSONS if l["id"] == name), None)
    return f'{link["label"]} ({lesson["short"]})' if lesson else link["label"]


def entry(t: dict, names: dict[str, str]) -> str:
    facts = []
    if t.get("lessons"):
        facts.append(("Taught in", ", ".join(f'<a href="{esc(l["href"])}">{esc(lesson_label(l))}</a>'
                                            for l in t["lessons"])))
    if t.get("links"):
        facts.append(("On this site", ", ".join(f'<a href="{esc(l["href"])}">{esc(l["label"])}</a>'
                                               for l in t["links"])))
    if t.get("param"):
        facts.append(("Parameters" if len(t["param"]) > 1 else "Parameter",
                      ", ".join(f"<code>{esc(p)}</code>" for p in t["param"])))
    if t.get("standard"):
        facts.append(("Standard", esc(t["standard"])))
    if t.get("wiki"):
        page = t["wiki"].split("#")[0]
        facts.append(("Wiki", f'<a href="{esc(WIKI + t["wiki"])}">{esc(WIKI_TITLES.get(page, page))}</a>'))
    if t.get("see"):
        facts.append(("See also", ", ".join(f'<a href="#{esc(s)}">{esc(names[s])}</a>' for s in t["see"])))
    lines = [f'  <div class="gloss-entry" id="{esc(t["id"])}">',
             f'    <dt><dfn>{esc(t["term"])}</dfn></dt>',
             "    <dd>",
             f'      <p>{esc(t["short"])}</p>']
    if t.get("long"):
        lines.append(f'      <p class="gloss-long">{esc(t["long"])}</p>')
    if facts:
        lines.append('      <ul class="gloss-facts">')
        lines += [f'        <li><span class="k">{k}:</span> {v}</li>' for k, v in facts]
        lines.append("      </ul>")
    lines += ["    </dd>", "  </div>"]
    return "\n".join(lines)


def page_block(data: dict) -> str:
    terms = data["terms"]
    names = {t["id"]: t["term"] for t in terms}
    az = sorted(terms, key=lambda t: t["term"].lower())
    out = ['<nav class="gloss-index" aria-labelledby="gloss-index-title">',
           '  <h2 id="gloss-index-title">All the terms, A to Z</h2>',
           '  <ul>']
    out += [f'    <li><a href="#{esc(t["id"])}">{esc(t["term"])}</a></li>' for t in az]
    out += ["  </ul>", "</nav>"]
    for topic in data["topics"]:
        inside = [t for t in terms if t["topic"] == topic["id"]]
        if not inside:
            continue
        out += ["", f'<section class="gloss-topic" aria-labelledby="topic-{esc(topic["id"])}">',
                f'<h2 id="topic-{esc(topic["id"])}">{esc(topic["title"])}</h2>',
                '<dl class="gloss-list">']
        out += [entry(t, names) for t in inside]
        out += ["</dl>", "</section>"]
    return "\n".join(out)


def write_page(data: dict) -> None:
    text = PAGE.read_text()
    block = page_block(data)
    new, n = re.subn(r"<!-- glossary:start -->.*?<!-- glossary:end -->",
                     lambda m: f"<!-- glossary:start -->\n{block}\n<!-- glossary:end -->", text, flags=re.S)
    if not n:
        sys.exit(f"{PAGE.relative_to(SITE)} has no <!-- glossary:start/end --> markers")
    if new != text:
        PAGE.write_text(new)
        print(f"updated {PAGE.relative_to(SITE)}")


def main() -> int:
    data = json.loads(GLOSSARY.read_text())
    errors = check(data)
    if "--marks" in sys.argv:
        found = marks()
        for term in IDS:
            where = found.get(term, [])
            print(f"{term:20} {', '.join(sorted(set(where))) if where else '(not marked on any page)'}")
    if errors:
        print("\n".join(f"error: {e}" for e in errors))
        return 1
    write_page(data)
    print(f"glossary: {len(data['terms'])} terms, checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
