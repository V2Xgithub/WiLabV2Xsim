# The WiLabV2Xsim site (branch `gh-pages`)

This branch holds the site published by GitHub Pages at
<https://v2xgithub.github.io/WiLabV2Xsim/>: interactive lessons on the
concepts of the simulator, and its validation results. It shares no files with
the code branches.

The site is plain files served as they are: HTML pages, a stylesheet, a few
JavaScript modules and JSON data. There is no build step and nothing to
install to look at it.

## Look at it locally

```bash
python3 -m http.server 8765        # from the root of this branch
```

then open <http://localhost:8765>. Opening the files directly (`file://`) does
not work, because the pages load their data with `fetch`.

## What is where

| Path | Content |
|---|---|
| `index.html` | home |
| `learn/` | the lessons and the background pages (`resource-grid.html`, `lte-and-nr.html`, `reselection-counter.html`); `learn/index.html` lists the lessons and the background pages, with a map of the steps |
| `learn/glossary.html` | the terms of the lessons, written by `generate/glossary.py` from `data/glossary.json` |
| `learn/misconceptions.html` | the misconceptions the lessons correct, each with the step that corrects it (check them when a lesson changes) |
| `results/presets.html` | the preset gallery: every public preset of the package, ten seeds each (`assets/gallery.js`, `data/presets.json`) |
| `results/validation.html` | the simulator against closed-form results, and how the labs are checked |
| `assets/site.css` | the main stylesheet; colours are CSS variables, light and dark |
| `assets/site.js` | shared helpers, the theme toggle and `LESSONS`, the list of lessons (written by `generate/chrome.py`) |
| `assets/lesson.js`, `assets/lesson.css` | the lesson engine: stepper, action chips, glossary popovers, print handout; `.lesson-sober` in `lesson.css` is the style of every lesson |
| `assets/mac.js` | a small model of the NR Mode 2 MAC with co-located nodes, used by the labs |
| `assets/selection.js` | the steps of the Mode 2 resource selection (TS 38.214 Sec. 8.1.4), for lesson 2 |
| `assets/p11.js` | a model of the IEEE 802.11p broadcast MAC, for lesson 4 |
| `generate/link_trace.py` | the trace of one link of a highway run, for lesson 5 (`data/highway_link.json`) |
| `assets/grid.js`, `assets/chart.js` | the resource-grid animation and the charts (no dependency) |
| `assets/lesson-*.js` | the steps and the lab of each lesson |
| `data/*.json` | results of the simulator, with its version, configuration and seeds; `data/glossary.json`, the glossary |
| `generate/make_data.py` | writes `data/` with the Python package (except the link trace and the glossary) |
| `generate/chrome.py` | writes what every page shares, between markers: the head (stored theme, icon, theme colours), the header and the footer (`generate/chrome/`), the lesson eyebrow and the previous/next lesson; at the top of each page that needs JavaScript, a `<noscript>` notice saying what is missing without it (`NOSCRIPT`); the canonical address and the Open Graph tags of each page; the `LESSONS` block of `assets/site.js`; `llms.txt` and `sitemap.xml`. Run it after adding a page |
| `generate/og_image.py` | draws `assets/og.png`, the picture a shared link shows (the logo and the name; needs Pillow). Run it only when the logo, the colours or the wording change |
| `generate/glossary.py` | checks `data/glossary.json` against the lessons and the package, and writes the list of `learn/glossary.html` |
| `generate/contrast.py` | checks the contrast of the colour tokens of `assets/site.css`, light and dark; run it after any colour change |
| `llms.txt` | one line per page and data file, for language models (written by `generate/chrome.py`) |
| `sitemap.xml` | the address of every page, for search engines (written by `generate/chrome.py`; give it to a search engine directly, since a project site has no robots.txt of its own) |
| `tools/try.html` | the simulator in the browser: `assets/pyworker.js` runs Pyodide, `assets/wilab_web.py` calls the package |
| `dev/checks.html` | compares the lab models with the simulator (the selection exactly, case by case; the MAC statistically) and checks the gallery against the package |

## Update the data

With the release the site describes installed (`pip install wilabv2xsim==X.Y`):

```bash
python generate/make_data.py --no-model # a few minutes on a multi-core machine
python generate/link_trace.py           # data/highway_link.json, the link of lesson 5
python generate/glossary.py             # checks the glossary, writes learn/glossary.html
```

Every data file records the package version; the pages print it under each
figure. `data/glossary.json` is written by hand: `generate/glossary.py` checks
that it has every term the pages may mark (`<dfn data-term="…">`), that its
links to lesson steps exist and that its parameters exist in the package, then
writes the list of `learn/glossary.html`; run it after a lesson gains or loses
a step. The preset gallery runs every preset of the installed package with
seeds 1 to 10 (`--only gallery`, about a minute on 28 cores); a preset added to
the package appears on the page with its facts and numbers, and a sentence on
what it is for can be added to `NOTES` in `assets/gallery.js`.

## The lab model

The animations run `assets/mac.js`, not the simulator: a few hundred lines that
follow the rules of the Python version in the co-located scenario. It is an
illustration, and `dev/checks.html` keeps it honest: it runs the model on the
scenarios of `data/colocated.json` and compares it with the closed form where
that is exact and with the simulator everywhere. `assets/selection.js` must
give the same counts as `select_resources` of the Python package on the random
cases of `data/selection_vectors.json` (written by `make_data.py`): the same
page checks that too, and runs `assets/p11.js` against the 802.11p points of
`data/p11.json`. Run it after any change to these files.

## The simulator in the browser

`tools/try.html` loads Pyodide (a pinned version, from jsDelivr), then numpy,
pydantic and PyYAML, then the simulator: the wheel named in `py/wheel.json` if
the site ships one, otherwise `wilabv2xsim` from PyPI at the version set in
`assets/try.js`. `py/` is ignored by git: for a local preview, build a wheel,
copy it there and write `py/wheel.json` as `{"wheel": "<file name>"}`. Only the
wheel of a release may be committed, never one built from work in progress.
`dev/checks.html` repeats the runs of `data/try_reference.json` in the browser
and expects the same numbers, bit for bit.

## Before publishing

- remove the preview banner from `generate/chrome/header.html` and run `generate/chrome.py`;
- check that every wiki page the site links to is on the published wiki, not only in `docs/wiki/`;
- check that every preset of the package is cleared for publication before
  the wheel ships. The gallery and the Try page skip those in `NOT_ON_SITE` of
  `assets/wilab_web.py`, but the wheel, `wilabv2xsim presets` and the wiki
  show every preset of the package, with its title;
- regenerate `data/` with the released package: `generate/make_data.py --no-model`,
  then `generate/link_trace.py` and `generate/glossary.py`. The SB-SPS sensing
  model is not in the package any more (removed on 20 November 2026, kept out
  on 23 November), so `--no-model` is required; lesson 1 and the validation
  page hide the model's curve and texts when `colocated.json` does not carry it;
- open `dev/checks.html` and check that no row is far from the simulator, and
  that the gallery has the same presets and version as the package;
- reread `learn/misconceptions.html` against the steps it points to;
- set the release in `assets/try.js`, and ship its wheel in `py/` or rely on PyPI.
  `py/` is ignored by git: add the release wheel and `py/wheel.json` with
  `git add -f py/<wheel> py/wheel.json`;
- reread what will be stale at launch: the "in preparation" card of the home
  page, and every "yet", "soon" or "coming" (`grep -rniE '\byet\b|soon|in preparation|coming' *.html */*.html assets/*.js`);
- look for internal material in the site and its data: from the main
  repository, run its publication check with `--section site` on a copy of
  this branch without `py/` and `__pycache__`. It must report nothing
  blocking. The wheel shipped in `py/` must be one that passed the package's
  own release check;
- after the wiki is synchronised and the package is on PyPI, check every
  external link. GitHub answers a missing wiki page by sending the reader to
  the wiki's home, so look at the final address as well as the status:

  ```bash
  grep -rhoE 'href="https://[^"#]+' *.html */*.html | sed 's/^href="//' | sort -u |
    while read -r u; do printf '%s ' "$u"; curl -s -o /dev/null -L -w '%{http_code} %{url_effective}\n' "$u"; done
  ```

GitHub Pages serves this branch from its root (Settings, Pages, Deploy from a
branch, `gh-pages`, `/`); `.nojekyll` tells it to serve the files as they are.
