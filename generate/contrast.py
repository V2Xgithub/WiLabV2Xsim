#!/usr/bin/env python3
"""Check the contrast of the colour tokens of assets/site.css, in the light and the dark theme.

    python generate/contrast.py            # prints every pair; exits with 1 if a required pair is below its target

The tokens are read from the stylesheet itself: the light values from the first `:root` block, the dark values
from `:root[data-theme="dark"]`. The dark block inside `@media (prefers-color-scheme: dark)` must repeat them
exactly; the script checks that too. Ratios follow WCAG 2.2 (relative luminance); a token with transparency is
laid over the background named in the pair.

Targets: 4.5:1 for text, 3:1 for marks and focus rings (WCAG 1.4.11). The marks of the resource grid cannot all
be 3:1 apart from each other (three marks and a background would need four luminance levels, each three times
the next): `--cell-tx` is 3:1 against the surface, `--cell-own` 3:1 against `--cell-tx`, and a collision, which
sits between them, is told apart by its hue and by a mark drawn in `--surface-1` inside the cell (about 6:1).
In lesson 4 the AIFS block is `--cell-aifs` with a 1 px `--cell-aifs-line` outline.

Run it after changing a colour token; the colours were tuned with it, never by eye alone.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

CSS = Path(__file__).resolve().parents[1] / "assets" / "site.css"

TEXT, MARK = 4.5, 3.0

# (foreground, background, target, what it is). A token name without "--" is a literal colour.
REQUIRED = [
    ("--text-primary", "--page", TEXT, "body text"),
    ("--text-secondary", "--surface-1", TEXT, "secondary text in panels"),
    ("--text-secondary", "--surface-2", TEXT, "secondary text in tiles"),
    ("--text-muted", "--page", TEXT, "muted text (eyebrows, captions)"),
    ("--text-muted", "--surface-1", TEXT, "muted text in panels"),
    ("--text-muted", "--surface-2", TEXT, "muted text in tiles"),
    ("--accent", "--page", TEXT, "links"),
    ("--accent", "--surface-1", TEXT, "links in panels"),
    ("--accent", "--surface-2", TEXT, "links inside tiles"),
    ("--accent", "--accent-wash", TEXT, "accent text on the accent wash (over surface-1)"),
    ("#ffffff", "--accent-fill", TEXT, "white on filled buttons, current step, ready tags"),
    ("--accent", "--surface-1", MARK, "focus ring, selected segment"),
    ("--series-1", "--surface-1", MARK, "chart line 1"),
    ("--series-2", "--surface-1", MARK, "chart line 2"),
    ("--series-3", "--surface-1", MARK, "chart line 3, survivors, receiver"),
    ("--cell-tx", "--surface-1", MARK, "grid: other vehicles' packets against the surface"),
    ("--cell-own", "--cell-tx", MARK, "grid: the followed vehicle against the others"),
    ("--cell-collision", "--cell-free", MARK, "grid: a collision against a free cell"),
    ("--surface-1", "--cell-collision", MARK, "grid: the collision mark inside a collided cell"),
    ("--cell-aifs-line", "--cell-aifs", MARK, "lesson 4: AIFS outline against its fill"),
    ("--cell-aifs-line", "--surface-1", MARK, "lesson 4: AIFS outline against the surface"),
]

# pairs between marks that rely on hue and on a second cue: printed with their own target
BETWEEN_MARKS = [
    ("--cell-tx", "--cell-free", 2.5, "grid: packet against a free cell (cells are 1 px apart on the surface)"),
    ("--cell-collision", "--cell-own", 1.7, "grid: collision against the followed vehicle (hue, and the mark)"),
    ("--cell-collision", "--cell-tx", 1.7, "grid: collision against the others (hue, and the mark)"),
]

# printed for information only
INFO = [
    ("--good", "--surface-1", MARK, "status: good"),
    ("--warning", "--surface-1", MARK, "status: warning"),
    ("--critical", "--surface-1", MARK, "status: critical"),
    ("--axis", "--surface-1", MARK, "chart baseline"),
]


def block(css: str, selector_re: str) -> str:
    m = re.search(selector_re + r"\s*\{(.*?)\}", css, flags=re.S)
    if not m:
        raise SystemExit(f"site.css: no block matching {selector_re}")
    return m.group(1)


def tokens(body: str) -> dict[str, str]:
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    return {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", body)}


def rgba(value: str, toks: dict[str, str], depth: int = 0) -> tuple[float, float, float, float]:
    value = value.strip()
    m = re.fullmatch(r"var\((--[\w-]+)\)", value)
    if m:
        if depth > 8 or m.group(1) not in toks:
            raise ValueError(f"cannot resolve {value}")
        return rgba(toks[m.group(1)], toks, depth + 1)
    if value.startswith("--"):
        return rgba(toks[value], toks, depth + 1)
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", value)
    if m:
        h = m.group(1)
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
    m = re.fullmatch(r"#([0-9a-fA-F]{3})", value)
    if m:
        return tuple(int(c * 2, 16) for c in m.group(1)) + (1.0,)
    m = re.fullmatch(r"rgba?\(([^)]*)\)", value)
    if m:
        parts = [p.strip() for p in m.group(1).split(",")]
        r, g, b = (float(p) for p in parts[:3])
        return (r, g, b, float(parts[3]) if len(parts) > 3 else 1.0)
    raise ValueError(f"not a colour: {value}")


def over(fg, bg):
    a = fg[3]
    return tuple(fg[i] * a + bg[i] * (1 - a) for i in range(3)) + (1.0,)


def luminance(c) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def ratio(fg: str, bg: str, toks: dict[str, str]) -> float:
    base = rgba("--surface-1", toks)
    b = over(rgba(bg, toks), base)
    f = over(rgba(fg, toks), b)
    hi, lo = sorted((luminance(f), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def main() -> int:
    css = CSS.read_text()
    light = tokens(block(css, r"(?<![\w\]\)])\:root"))
    dark_explicit = tokens(block(css, r':root\[data-theme="dark"\]'))
    dark_media = tokens(block(css, r':root:where\(:not\(\[data-theme="light"\]\)\)'))
    failures = 0
    if dark_media != dark_explicit:
        diff = sorted(set(dark_media.items()) ^ set(dark_explicit.items()))
        print("The two dark blocks differ:", ", ".join(f"{k}: {v}" for k, v in diff))
        failures += 1
    for theme, toks in (("light", light), ("dark", {**light, **dark_explicit})):
        print(f"\n{theme}")
        for title, pairs, counts in (("required", REQUIRED, True), ("between marks", BETWEEN_MARKS, True),
                                     ("for information", INFO, False)):
            print(f"  {title}")
            for fg, bg, target, what in pairs:
                r = ratio(fg, bg, toks)
                ok = r >= target
                if counts and not ok:
                    failures += 1
                flag = "ok " if ok else ("LOW" if counts else " - ")
                print(f"    {flag} {r:5.2f} (≥ {target}) {fg} on {bg}: {what}")
    print("\nall required pairs pass" if not failures else f"\n{failures} problem(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
