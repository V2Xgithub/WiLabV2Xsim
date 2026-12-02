#!/usr/bin/env python3
"""Write the parts that every page shares, between markers, and the files made from the list of pages.

    python generate/chrome.py

The pages stay complete HTML files, served as they are: this only keeps their common parts identical. It writes

- `<!-- head:start/end -->` in <head>: the theme stored by the toggle, applied before the first paint; the icon
  (the grid of the logo, as a data: URI, so it works at any depth); theme-color for the light and the dark theme;
- `<!-- header:start/end -->` and `<!-- footer:start/end -->`: generate/chrome/header.html and footer.html;
- in each lesson of LESSONS, `<!-- lesson-head:start/end -->` (the eyebrow, 'Lesson 2 of 5') and
  `<!-- lesson-nav:start/end -->` (the previous and the next lesson, at the end of <main>);
- in each page of NOSCRIPT, `<!-- noscript:start/end -->` at the top of <main>: what a reader whose browser runs no
  JavaScript does not get there, and where to find it;
- the `// lessons:start/end` block of assets/site.js, so that the scripts read the same list (`LESSONS`);
- llms.txt at the root: one line per page and per data file, for language models and other readers;
- sitemap.xml at the root: the address of every page, for search engines (GitHub Pages serves a project site under
  /WiLabV2Xsim/, where a robots.txt would not be read, so the sitemap is given to a search engine directly);
- in the head block of every page but 404.html, its canonical address and the Open Graph tags that a shared link
  shows (title, description, assets/og.png, drawn by generate/og_image.py).

A page that lacks the head markers gets them after its viewport <meta>, and its <main> gets id="main", the target
of the skip link of the header; a lesson page that lacks the lesson markers gets them around its eyebrow and before
</main>. Running the script twice changes nothing.

Links are relative to each page, so the site works at the root of a local server and under /WiLabV2Xsim/ on GitHub
Pages. 404.html is the exception: GitHub serves it at the depth of the missing address, so it sets a <base> to the
root of the site with a small script, and its links are written relative to that root.
"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path
from urllib.parse import quote

SITE = Path(__file__).resolve().parents[1]
CHROME = Path(__file__).resolve().parent / "chrome"
SECTIONS = {"learn": "CUR_LEARN", "results": "CUR_RESULTS", "tools": "CUR_TOOLS"}
# The page each link of the navigation opens: aria-current="page" there, "true" on the other pages of its section.
SECTION_PAGES = {"learn": "learn/index.html", "results": "results/presets.html", "tools": "tools/try.html"}
BASE_URL = "https://v2xgithub.github.io/WiLabV2Xsim/"     # where GitHub Pages publishes the site
SKIP = ("generate", "dev", "py")                           # folders whose pages are not part of the site

# The lessons, in order. `short` is the title in navigation; `builds_on` lists ids of earlier lessons.
LESSONS = [
    {"id": "sharing-the-channel", "title": "Sharing the channel: SB-DS, SB-SPS and sensing",
     "short": "Sharing the channel", "minutes": 15, "builds_on": []},
    {"id": "choosing-a-resource", "title": "Choosing a resource, step by step",
     "short": "Choosing a resource", "minutes": 15, "builds_on": ["sharing-the-channel"]},
    {"id": "age-of-information", "title": "The age of information",
     "short": "The age of information", "minutes": 10, "builds_on": ["sharing-the-channel"]},
    {"id": "listen-before-talking", "title": "Listen before talking: IEEE 802.11p",
     "short": "Listen before talking", "minutes": 15, "builds_on": []},
    {"id": "one-link", "title": "One link on the highway",
     "short": "One link on the highway", "minutes": 15, "builds_on": ["sharing-the-channel", "age-of-information"]},
]
for _n, _l in enumerate(LESSONS, 1):
    _l["number"] = _n
    _l["href"] = f"learn/{_l['id']}.html"                  # from the root of the site

# What a page loses without JavaScript, shown at the top of its <main> in a <noscript>. A page that reads the same
# without it (the glossary, the misconceptions, the list of lessons, the 404) has no entry.
_LESSON_NOSCRIPT = ("JavaScript is turned off in this browser. The steps of this lesson, its lab and its figures are "
                    "written by scripts, so the page shows only its introduction and its notes. The "
                    '<a href="glossary.html">glossary</a> and the background pages read without JavaScript.')
NOSCRIPT = {
    "index.html": "JavaScript is turned off in this browser: the animation at the top is not drawn, and the lessons "
                  "need JavaScript. The rest of this page reads without it.",
    **{l["href"]: _LESSON_NOSCRIPT for l in LESSONS},
    "learn/resource-grid.html": "JavaScript is turned off in this browser: the buttons above the figures do not change "
                                "them, and the terms do not open their definitions. The text and the figures read "
                                "without it.",
    "learn/lte-and-nr.html": "JavaScript is turned off in this browser: the buttons of the figure do not change it, and "
                             "the terms do not open their definitions. The text reads without it.",
    "learn/reselection-counter.html": "JavaScript is turned off in this browser: Figures 2 and 4 are drawn by a "
                                      "script and stay empty, and the terms do not open their definitions. The "
                                      "text, Figures 1 and 3 and the tables read without it.",
    "results/presets.html": "JavaScript is turned off in this browser, so the comparison and the cards of the presets "
                            'are not drawn. Their numbers are in <a href="../data/presets.json">data/presets.json</a>, '
                            "with the configuration and the seeds of every run.",
    "results/validation.html": "JavaScript is turned off in this browser, so the figures and the tables of this page are "
                               "not drawn; the text reads without it. The points are in "
                               '<a href="../data/aloha.json">data/aloha.json</a> and '
                               '<a href="../data/colocated.json">data/colocated.json</a>.',
    "tools/try.html": "This page runs the simulator in the browser and needs JavaScript, which is turned off. The same "
                      "runs work on your own computer with the command line: see "
                      '<a href="https://github.com/V2Xgithub/WiLabV2Xsim/wiki/Getting-started">Getting started</a>.',
}

# One line for each data file in llms.txt. A file missing here is listed with a warning.
DATA = {
    "aloha.json": "SB-DS with co-located vehicles against slotted ALOHA: PRR and successes per slot by the number "
                  "of vehicles, simulator and closed form (results/validation.html).",
    "colocated.json": "SB-SPS with co-located vehicles: the exact PRR without sensing and the simulator with 95% "
                      "confidence intervals, by vehicles, subchannels, sensing and keep probability "
                      "(lesson 1 and results/validation.html).",
    "highway_link.json": "One link of an NR SB-SPS highway run, packet by packet: positions, path loss, shadowing, "
                         "vehicles in the way, interference and the outcome (lesson 5).",
    "p11.json": "IEEE 802.11p broadcast: PRR by the number of co-located vehicles and by distance on a road, from "
                "the simulator (lesson 4).",
    "presets.json": "The public presets of the package, ten seeds each: configuration, diagnostics, PRR by distance, "
                    "delay and peak age of information with confidence intervals (results/presets.html).",
    "selection_vectors.json": "Random cases of the Mode 2 resource selection of TS 38.214 Sec. 8.1.4 with the result "
                              "of the Python package, which the model of lesson 2 must match.",
    "try_reference.json": "Runs of the Python package that the simulator in the browser (tools/try.html) must "
                          "repeat bit for bit.",
    "glossary.json": "The terms of the lessons, with short definitions and where each is taught "
                     "(learn/glossary.html).",
}

HEAD_SCRIPT = ('<script>try{var t=localStorage.getItem("wilabv2xsim-theme");'
               'if(t==="light"||t==="dark")document.documentElement.setAttribute("data-theme",t)}catch(e){}</script>')


def css_tokens() -> tuple[dict[str, str], dict[str, str]]:
    """The light and the dark colour tokens of assets/site.css."""
    css = (SITE / "assets" / "site.css").read_text()

    def block(sel: str) -> dict[str, str]:
        body = re.search(sel + r"\s*\{(.*?)\}", css, flags=re.S).group(1)
        body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
        return {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", body)}

    light = block(r"(?<![\w\]\)])\:root")
    return light, {**light, **block(r':root\[data-theme="dark"\]')}


def head_block() -> str:
    light, dark = css_tokens()
    cells = [["free", "tx", "free"], ["own", "tx", "collision"], ["own", "free", "collision"]]
    rects = "".join(f'<rect class="{c[0]}" x="{1 + 7 * j}" y="{1 + 7 * i}" width="6" height="6" rx="1.5"/>'
                    for i, row in enumerate(cells) for j, c in enumerate(row))
    style = lambda t: "".join(f".{c[0]}{{fill:{t['--cell-' + c]}}}" for c in ("free", "tx", "own", "collision"))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 22 22"><style>{style(light)}'
           f'@media (prefers-color-scheme:dark){{{style(dark)}}}</style>{rects}</svg>')
    icon = "data:image/svg+xml," + quote(svg, safe=" =:/;,'(){}.-")
    return "\n".join([
        HEAD_SCRIPT,
        f'<link rel="icon" href="{icon}">',
        f'<meta name="theme-color" content="{light["--page"]}" media="(prefers-color-scheme: light)">',
        f'<meta name="theme-color" content="{dark["--page"]}" media="(prefers-color-scheme: dark)">',
    ])


def page_url(rel: str) -> str:
    """The published address of a page, given its path from the root of the site."""
    return BASE_URL + (rel[: -len("index.html")] if rel.endswith("index.html") else rel)


def page_title(text: str, rel: str) -> str:
    title = re.search(r"<title>(.*?)</title>", text, flags=re.S)
    return html.unescape(title.group(1)).replace(" · WiLabV2Xsim", "").strip() if title else rel


def social(rel: str, text: str) -> str:
    """The canonical address and the Open Graph tags of a page: what a shared link to it shows."""
    if rel == "404.html":
        return ""
    attr = lambda v: html.escape(v, quote=True)                                   # noqa: E731
    url = page_url(rel)
    return "\n".join([
        f'<link rel="canonical" href="{attr(url)}">',
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="WiLabV2Xsim">',
        f'<meta property="og:title" content="{attr(page_title(text, rel))}">',
        f'<meta property="og:description" content="{attr(meta(text, "description"))}">',
        f'<meta property="og:url" content="{attr(url)}">',
        f'<meta property="og:image" content="{BASE_URL}assets/og.png">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:image:alt" content="The grid logo of WiLabV2Xsim and its name">',
        '<meta name="twitter:card" content="summary_large_image">',
    ])


def lesson_head(lesson: dict) -> str:
    return (f'<div class="eyebrow"><a href="./">Learn</a> · Lesson {lesson["number"]} of {len(LESSONS)}</div>')


def lesson_nav(lesson: dict) -> str:
    k = lesson["number"] - 1
    prev = LESSONS[k - 1] if k > 0 else None
    nxt = LESSONS[k + 1] if k + 1 < len(LESSONS) else None

    def link(cls: str, rel: str, target: dict | None, direction: str) -> str:
        if target:
            href, title = f"{target['id']}.html", f"Lesson {target['number']}: {target['short']}"
            rel_attr = f' rel="{rel}"'
        else:
            href, title, rel_attr = "./", "All the lessons", ""
        arrow_l = '<span aria-hidden="true">← </span>' if cls == "prev" else ""
        arrow_r = '<span aria-hidden="true"> →</span>' if cls == "next" else ""
        return (f'  <a class="{cls}" href="{href}"{rel_attr}><span class="dir">{arrow_l}{direction}{arrow_r}</span>'
                f'<span class="title">{html.escape(title)}</span></a>')

    return "\n".join([
        '<nav class="lesson-pager" aria-label="Previous and next lesson">',
        link("prev", "prev", prev, "Previous lesson" if prev else "Back to"),
        link("next", "next", nxt, "Next lesson" if nxt else "Back to"),
        "</nav>",
    ])


def replace(text: str, name: str, content: str) -> str:
    """Put content between the markers `name`, indented as the start marker is."""
    def fill(m: re.Match) -> str:
        pad = m.group(1)
        body = "\n".join(pad + line if line else line for line in content.split("\n"))
        return f"{pad}<!-- {name}:start -->\n{body}\n{pad}<!-- {name}:end -->"
    return re.sub(rf"^([ \t]*)<!-- {name}:start -->.*?<!-- {name}:end -->", fill, text, flags=re.S | re.M)


def ensure_markers(text: str, lesson: dict | None, noscript: bool = False) -> str:
    """Insert the markers a page lacks (once), and give its <main> the id of the skip link."""
    if "<!-- head:start -->" not in text:
        text = re.sub(r'(<meta name="viewport"[^>]*>\n)', r"\1<!-- head:start -->\n<!-- head:end -->\n", text, count=1)
    if not re.search(r"<main\b[^>]*\bid=", text):
        text = re.sub(r"<main\b", '<main id="main"', text, count=1)
    if noscript and "<!-- noscript:start -->" not in text:
        text = re.sub(r"(<main\b[^>]*>\n)", r"\1  <!-- noscript:start -->\n  <!-- noscript:end -->\n", text, count=1)
    if lesson:
        if "<!-- lesson-head:start -->" not in text:
            text = re.sub(r'(\n[ \t]*)(<div class="eyebrow">.*?</div>)',
                          r"\1<!-- lesson-head:start -->\1\2\1<!-- lesson-head:end -->", text, count=1)
        if "<!-- lesson-nav:start -->" not in text:
            text = text.replace("</main>", "<!-- lesson-nav:start -->\n<!-- lesson-nav:end -->\n</main>", 1)
    return text


def pages() -> list[Path]:
    return [p for p in sorted(SITE.rglob("*.html")) if p.relative_to(SITE).parts[0] not in SKIP]


def write_site_js() -> None:
    path = SITE / "assets" / "site.js"
    text = path.read_text()
    rows = ",\n".join("  " + json.dumps({k: l[k] for k in ("id", "number", "title", "short", "minutes", "builds_on",
                                                            "href")}, ensure_ascii=False) for l in LESSONS)
    block = ("// lessons:start (written by generate/chrome.py from its LESSONS; edit it there)\n"
             f"export const LESSONS = [\n{rows},\n];\n// lessons:end")
    new = re.sub(r"// lessons:start.*?// lessons:end", lambda m: block, text, flags=re.S)
    if new != text:
        path.write_text(new)
        print("updated assets/site.js")


def meta(text: str, name: str) -> str:
    m = re.search(rf'<meta name="{name}" content="([^"]*)"', text)
    return html.unescape(m.group(1)) if m else ""


def write_llms() -> None:
    lines = [
        "# WiLabV2Xsim",
        "",
        "> Interactive lessons and results of WiLabV2Xsim, an open-source system-level simulator of V2X networks:",
        "> IEEE 802.11p/ITS-G5 and 5G NR sidelink Mode 2 (SB-SPS and SB-DS). The Python package is `wilabv2xsim`.",
        "",
        "The source, the issues and the documentation are on GitHub: https://github.com/V2Xgithub/WiLabV2Xsim and",
        "its wiki, https://github.com/V2Xgithub/WiLabV2Xsim/wiki (for AI agents that run studies with the simulator:",
        "https://github.com/V2Xgithub/WiLabV2Xsim/wiki/AI-agents). Every data file below records the package",
        "version, the configuration and the seeds that produced it.",
        "",
        "## Pages",
        "",
    ]
    order = {"index.html": 0, "learn/index.html": 1}
    order.update({l["href"]: 2 + l["number"] for l in LESSONS})
    found = [p for p in pages() if p.name != "404.html"]
    for p in sorted(found, key=lambda p: (order.get(p.relative_to(SITE).as_posix(), 99), p.as_posix())):
        rel = p.relative_to(SITE).as_posix()
        text = p.read_text()
        title, url = page_title(text, rel), page_url(rel)
        desc = meta(text, "description")
        lines.append(f"- [{title}]({url})" + (f": {desc}" if desc else ""))
    lines += ["", "## Data", ""]
    for p in sorted((SITE / "data").glob("*.json")):
        desc = DATA.get(p.name)
        if not desc:
            print(f"llms.txt: no description for data/{p.name}; add one to DATA in generate/chrome.py")
        lines.append(f"- [data/{p.name}]({BASE_URL}data/{p.name})" + (f": {desc}" if desc else ""))
    text = "\n".join(lines) + "\n"
    path = SITE / "llms.txt"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
        print("updated llms.txt")


def write_sitemap() -> None:
    urls = [page_url(p.relative_to(SITE).as_posix()) for p in pages() if p.name != "404.html"]
    urls.sort(key=lambda u: (u != BASE_URL, u))
    text = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"  <url><loc>{html.escape(u)}</loc></url>\n" for u in urls)
            + "</urlset>\n")
    path = SITE / "sitemap.xml"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)
        print("updated sitemap.xml")


def main() -> None:
    header = (CHROME / "header.html").read_text().rstrip("\n")
    footer = (CHROME / "footer.html").read_text().rstrip("\n")
    head = head_block()
    lessons = {l["href"]: l for l in LESSONS}
    for page in pages():
        rel = page.relative_to(SITE)
        lesson = lessons.get(rel.as_posix())
        root = "../" * (len(rel.parts) - 1) or "./"
        h = header.replace("{ROOT}", root)
        for section, key in SECTIONS.items():
            current = "" if rel.parts[0] != section else "page" if rel.as_posix() == SECTION_PAGES[section] else "true"
            h = h.replace("{" + key + "}", f' aria-current="{current}"' if current else "")
        f = footer.replace("{ROOT}#", "#" if rel.as_posix() == "index.html" else root + "#").replace("{ROOT}", root)
        text = page.read_text()
        notice = NOSCRIPT.get(rel.as_posix())
        new = ensure_markers(text, lesson, bool(notice))
        tags = social(rel.as_posix(), new)
        new = replace(new, "head", head + ("\n" + tags if tags else ""))
        new = replace(new, "header", h)
        new = replace(new, "footer", f)
        if notice:
            new = replace(new, "noscript", f'<noscript><p class="callout notice">{notice}</p></noscript>')
        if lesson:
            new = replace(new, "lesson-head", lesson_head(lesson))
            new = replace(new, "lesson-nav", lesson_nav(lesson))
        if new != text:
            page.write_text(new)
            print(f"updated {rel}")
    write_site_js()
    write_llms()
    write_sitemap()


if __name__ == "__main__":
    main()
