#!/usr/bin/env python3
"""Draw the small explanatory figures of the WiLabV2Xsim wiki into docs/wiki/images/.

Schematic drawings, not results: they show how a mechanism works, with the
numbers of the defaults where numbers appear. Every figure follows the visual
language of the documentation site's lessons: its palette, cells with a white
gap, the same meaning for each colour, Noto Sans, 200 dpi. Figures carry
labels and formulas; the sentences that explain them are in the wiki page.
Results with real data belong to the documentation site. The one exception is
the slotted-ALOHA check of the Validation page: its eight points are the
output of ``wilabv2xsim validate aloha``, written here, so that drawing runs no
simulation. Run with the project's Python, with the font Noto Sans installed
(fonts-noto-core on Debian and Ubuntu); without it the figures would change:

    .venv/bin/python tools/wiki/figures.py
"""
from __future__ import annotations

import functools
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs" / "wiki" / "images"

plt.rcParams.update({"axes.linewidth": 0.8, "savefig.facecolor": "white", "figure.facecolor": "white"})

# ------------------------------------------------------- the site's visual language
# The palette of pages/assets/site.css (light theme), with one meaning per colour in every figure:
# the node we follow, another node, decoded SCIs and what they reserve, candidates left, collisions.
S_INK, S_INK2, S_MUTED = "#0b0b0b", "#52514e", "#6f6d68"
S_LINE, S_AXIS = "#e1e0d9", "#c3c2b7"
S_FREE = "#eceae4"                 # --cell-free
S_OWN = "#173c6e"                  # --cell-own: the node we follow
S_TX = "#5a90d6"                   # --cell-tx: another node's transmission
S_SCI = "#eb6834"                  # --series-2: a decoded SCI and the reservation it announces
S_SCI_SOFT = "#f6c3ad"             # the same, below the threshold or reserved by others
S_CAND = "#12935f"                 # --series-3: candidates left
S_COLL = "#c02222"                 # --cell-collision, always with a white mark
S_WIN, S_WIN_EDGE = "#eef3fa", "#1e6bc6"   # a selection window: accent wash and --accent
S_HATCH_BG = "#e9e8e2"             # --surface-3: slots not monitored (hatched)
S_AMBER = "#eda100"                # --cell-pending
S_GAP = 0.10                       # the white gap around a cell, in cell units
S_RC = {
    "font.family": ["Noto Sans", "DejaVu Sans"], "font.size": 9.5, "mathtext.fontset": "custom",
    "mathtext.rm": "Noto Sans", "mathtext.it": "Noto Sans:italic", "mathtext.bf": "Noto Sans:bold",
    "hatch.linewidth": 1.0,
}


def _site_style(draw):
    """Run a figure function with the fonts of the site's style, leaving the other figures as they are."""
    @functools.wraps(draw)
    def wrapper(*args, **kwargs):
        with plt.rc_context(S_RC):
            return draw(*args, **kwargs)
    return wrapper


# --------------------------------------------------------------------- NR

def _save_site(fig, name):
    """Save at 200 dpi: the figures in the site's style are denser than the older ones."""
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight", pad_inches=0.06, metadata={"Software": None})
    plt.close(fig)
    print("wrote", OUT / name)


def _canvas(w, h):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_aspect("equal")
    ax.axis("off")
    return fig, ax


def _cell(ax, x, y, fc=S_FREE, w=1.0, h=1.0, hatch=None, ec="none", lw=0.0, ls="-", z=2, alpha=1.0, gap=S_GAP):
    r = Rectangle((x + gap / 2, y + gap / 2), w - gap, h - gap, facecolor=fc, edgecolor=ec, lw=lw, ls=ls,
                  hatch=hatch, zorder=z, alpha=alpha)
    ax.add_patch(r)
    return r


def _hatched(ax, x, y, w=1.0, h=1.0, z=3):
    _cell(ax, x, y, S_HATCH_BG, w, h, z=z)
    _cell(ax, x, y, "none", w, h, hatch="////", ec=S_MUTED, z=z + 0.1)


def _collision(ax, x, y, w=1.0, h=1.0, z=4):
    _cell(ax, x, y, S_COLL, w, h, z=z)
    ax.plot([x + 0.18, x + w - 0.18], [y + 0.18, y + h - 0.18], color="white", lw=1.6, zorder=z + 0.1,
            solid_capstyle="round")


def _outline(ax, x, y, w=1.0, h=1.0, color=S_OWN, lw=1.4, ls="-", z=5, gap=S_GAP):
    _cell(ax, x, y, "none", w, h, ec=color, lw=lw, ls=ls, z=z, gap=gap)


def _cells(ax, x0, y0, ncol, nrow, fc=S_FREE):
    for i in range(ncol):
        for j in range(nrow):
            _cell(ax, x0 + i, y0 + j, fc)


def _band(ax, x0, x1, y0, y1, fc=S_WIN, ec=S_WIN_EDGE, lw=0.9, z=0.5):
    ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=fc, edgecolor=ec, lw=lw, zorder=z))


def _arrival(ax, x, ytop, ybot, label=None, color=S_INK, fs=8, side="right"):
    ax.add_patch(FancyArrowPatch((x, ytop), (x, ybot), arrowstyle="-|>", mutation_scale=11, lw=1.5,
                                 color=color, zorder=6, shrinkA=0, shrinkB=0))
    if label:
        ax.text(x + (0.15 if side == "right" else -0.15), ytop - 0.05, label, ha="left" if side == "right" else "right",
                va="top", fontsize=fs, color=color)


def _arc(ax, x0, y0, x1, y1, color=S_OWN, rad=-0.35, lw=1.1, ls="-", z=6):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=z,
                arrowprops=dict(arrowstyle="-|>", lw=lw, color=color, ls=ls, mutation_scale=9,
                                shrinkA=1, shrinkB=1, connectionstyle=f"arc3,rad={rad}"))


def _span(ax, x0, x1, y, text, color=S_INK2, fs=8, above=True, mask=False):
    ax.annotate("", xy=(x0, y), xytext=(x1, y), arrowprops=dict(arrowstyle="<->", lw=0.8, color=color,
                                                                 shrinkA=0, shrinkB=0, mutation_scale=7))
    ax.text((x0 + x1) / 2, y + (0.12 if above else -0.12), text, ha="center", va="bottom" if above else "top",
            fontsize=fs, color=color, zorder=8,
            bbox=dict(facecolor="white", edgecolor="none", pad=0.4) if mask else None)


def _swatch(ax, kind, x, y, s=0.55):
    if kind == "free":
        _cell(ax, x, y, S_FREE, s, s, gap=0)
    elif kind == "own":
        _cell(ax, x, y, S_OWN, s, s, gap=0)
    elif kind == "own_unused":
        _cell(ax, x, y, "white", s, s, ec=S_OWN, lw=1.2, ls=(0, (2, 1.5)), gap=0)
    elif kind == "dashed":
        _cell(ax, x, y, "white", s, s, ec=S_INK2, lw=1.0, ls=(0, (2, 1.5)), gap=0)
    elif kind == "pscch":
        _cell(ax, x, y, S_INK, s, s, gap=0)
    elif kind == "selected":
        _cell(ax, x, y, "white", s, s, ec=S_OWN, lw=1.6, gap=0)
    elif kind == "tx":
        _cell(ax, x, y, S_TX, s, s, gap=0)
    elif kind == "sci":
        _cell(ax, x, y, S_SCI, s, s, gap=0)
    elif kind == "sci_soft":
        _cell(ax, x, y, S_SCI_SOFT, s, s, gap=0)
    elif kind == "excluded":
        _cell(ax, x, y, S_SCI, s, s, gap=0)
    elif kind == "cand":
        _cell(ax, x, y, S_FREE, s, s, gap=0)
        ax.add_patch(Rectangle((x + s * 0.3, y + s * 0.3), s * 0.4, s * 0.4, facecolor=S_CAND, zorder=3))
    elif kind == "hd":
        _cell(ax, x, y, S_HATCH_BG, s, s, gap=0)
        _cell(ax, x, y, "none", s, s, hatch="////", ec=S_MUTED, gap=0, z=3)
    elif kind == "coll":
        _cell(ax, x, y, S_COLL, s, s, gap=0)
        ax.plot([x + 0.1, x + s - 0.1], [y + 0.1, y + s - 0.1], color="white", lw=1.3, zorder=4)
    elif kind == "pad":
        _cell(ax, x, y, "white", s, s, hatch="////", ec=S_OWN, lw=0.8, gap=0)
    elif kind == "window":
        ax.add_patch(Rectangle((x, y), s, s, facecolor=S_WIN, edgecolor=S_WIN_EDGE, lw=0.9))
    elif kind == "arrival":
        ax.add_patch(FancyArrowPatch((x + s / 2, y + s + 0.15), (x + s / 2, y - 0.05), arrowstyle="-|>",
                                     mutation_scale=9, lw=1.3, color=S_INK))
    elif kind == "announce":
        ax.annotate("", xy=(x + s + 0.15, y + s * 0.3), xytext=(x - 0.15, y + s * 0.3),
                    arrowprops=dict(arrowstyle="-|>", lw=1.0, color=S_OWN, mutation_scale=8,
                                    connectionstyle="arc3,rad=-0.6"))


def _legend(ax, items, x, y, gap=0.9, fs=8, width=None, row=0.95):
    """A legend in one or more rows; items are (kind, label). The text widths are measured, so the
    axis limits must be final before the call; width wraps into rows (data units)."""
    ax.apply_aspect()
    r = ax.figure.canvas.get_renderer()
    inv = ax.transData.inverted()
    cx, cy = x, y
    for kind, text in items:
        t = ax.text(cx + 0.8, cy + 0.27, text, va="center", fontsize=fs, color=S_INK)
        bb = t.get_window_extent(renderer=r)
        w = inv.transform((bb.x1, bb.y0))[0] - inv.transform((bb.x0, bb.y0))[0]
        if width is not None and cx > x and cx + 0.8 + w > x + width:
            cx, cy = x, cy - row
            t.set_position((cx + 0.8, cy + 0.27))
        _swatch(ax, kind, cx, cy)
        cx += 0.8 + w + gap


def _brace(ax, x, y0, y1, color=S_INK, lw=1.2, depth=0.45):
    """A vertical curly brace opening to the left, its tip pointing right at mid-height."""
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    ym, d, q = (y0 + y1) / 2, depth, (y1 - y0) / 2
    verts = [(x, y1), (x + d * 0.5, y1), (x + d * 0.5, ym + q * 0.5), (x + d * 0.5, ym + q * 0.12),
             (x + d * 0.5, ym), (x + d, ym), (x + d * 0.5, ym), (x + d * 0.5, ym - q * 0.12),
             (x + d * 0.5, ym - q * 0.5), (x + d * 0.5, y0), (x, y0)]
    codes = [Path.MOVETO, Path.CURVE3, Path.CURVE3, Path.LINETO, Path.CURVE3, Path.CURVE3,
             Path.CURVE3, Path.CURVE3, Path.LINETO, Path.CURVE3, Path.CURVE3]
    ax.add_patch(PathPatch(Path(verts, codes), facecolor="none", edgecolor=color, lw=lw, zorder=5))


def _windows(ax, ox, oy, nsense=9, nsel=10, nsub=5, gapw=2.2, labels=True):
    """Sensing window (compressed), the slot n, selection window. Returns the x where the selection starts."""
    _cells(ax, ox, oy, 4, nsub)
    ax.text(ox + 4.5, oy + nsub / 2, "…", ha="center", va="center", fontsize=12, color=S_MUTED)
    _cells(ax, ox + 5, oy, nsense - 5, nsub)
    xn = ox + nsense + gapw / 2
    ax.plot([xn, xn], [oy - 0.15, oy + nsub + 0.15], color=S_INK, lw=0.9, ls=(0, (2, 2)))
    xs = ox + nsense + gapw
    _band(ax, xs - 0.08, xs + nsel + 0.08, oy - 0.08, oy + nsub + 0.08, z=0.4)
    _cells(ax, xs, oy, nsel, nsub)
    if labels:
        _span(ax, ox, ox + nsense, oy + nsub + 0.35, "sensing window", fs=7.8, mask=True)
        _span(ax, xs, xs + nsel, oy + nsub + 0.35, "selection window", color=S_WIN_EDGE, fs=7.8, mask=True)
        for x, t, ha in ((ox, "n − T0", "left"), (xn, "n", "center"), (xs, "n + T1", "left"),
                         (xs + nsel, "n + T2", "right")):
            ax.plot([x, x], [oy - 0.1, oy - 0.35], color=S_INK2, lw=0.8)
            ax.text(x, oy - 0.45, t, ha=ha, va="top", fontsize=7.5, color=S_INK2, zorder=8,
                    bbox=dict(facecolor="white", edgecolor="none", pad=0.4))
    return xs


def _strip(ax, oy, n, label, color):
    _cells(ax, 0, oy, n, 1)
    ax.text(-0.4, oy + 0.5, label, ha="right", va="center", fontsize=9, color=color, fontweight="bold")


def _size_panel(ax, ox, oy, kind, title, sub):
    """One case of a packet of a different size: 3 periods of 6 slots, 5 subchannels."""
    per, nsub = 6, 5
    for p in range(3):
        _cells(ax, ox + p * (per + 0.6), oy, per, nsub)
    X = lambda p, s: ox + p * (per + 0.6) + s                    # noqa: E731
    _band(ax, X(0, 1) - 0.06, X(0, per) + 0.06, oy - 0.08, oy + nsub + 0.08, z=0.4)
    for s_, a, ln in ((1, 3, 2), (4, 0, 2), (2, 0, 1)):
        for k in range(ln):
            _cell(ax, X(0, s_), oy + a + k, S_SCI_SOFT)
    for k in range(3):
        _cell(ax, X(0, 3), oy + k, S_OWN)
    sizes = {"grow": ("300 B", "600 B", "600 B"), "pad": ("300 B", "200 B", "300 B"),
             "shrink": ("300 B", "200 B", "200 B"), "mcs": ("300 B", "200 B", "300 B")}[kind]
    when = (r"$t_s$", r"$t_s + \mathrm{RRI}$", r"$t_s + 2\,\mathrm{RRI}$")
    for p, sz in enumerate(sizes):
        _arrival(ax, X(p, 0.5), oy + nsub + 1.2, oy + nsub + 0.1)
        ax.text(X(p, per / 2), oy - 0.2, f"{sz} at " + when[p], ha="center", va="top", fontsize=7.6,
                color=S_INK2)
    _arc(ax, X(0, 3.5), oy + 3.0, X(1, 3.5), oy + 3.0, rad=-0.45)
    if kind == "grow":
        _outline(ax, X(1, 3), oy, h=3, ls=(0, (2, 1.5)))
        ax.text(X(1, 3.5), oy + 1.5, "×", ha="center", va="center", fontsize=14, color=S_OWN, zorder=7)
        for k in range(5):
            _cell(ax, X(1, 5), oy + k, S_OWN)
        _arc(ax, X(1, 5.5), oy + 5.0, X(2, 5.5), oy + 5.0, rad=-0.4)
        for k in range(5):
            _cell(ax, X(2, 5), oy + k, S_OWN)
    elif kind in ("pad", "mcs"):
        if kind == "pad":
            for k in range(2):
                _cell(ax, X(1, 3), oy + k, S_OWN)
            _cell(ax, X(1, 3), oy + 2, "white", hatch="////", ec=S_OWN, lw=0.8)
        else:
            for k in range(3):
                _cell(ax, X(1, 3), oy + k, S_OWN, alpha=0.5)
            ax.text(X(1, 4.15), oy + 1.5, "lower\nMCS", ha="left", va="center", fontsize=7.4, color=S_OWN)
        _arc(ax, X(1, 3.5), oy + 3.0, X(2, 3.5), oy + 3.0, rad=-0.45)
        for k in range(3):
            _cell(ax, X(2, 3), oy + k, S_OWN)
    elif kind == "shrink":
        _outline(ax, X(1, 3), oy, h=3, ls=(0, (2, 1.5)))
        ax.text(X(1, 3.5), oy + 1.5, "×", ha="center", va="center", fontsize=14, color=S_OWN, zorder=7)
        for k in range(2):
            _cell(ax, X(1, 1), oy + 3 + k, S_OWN)
        _arc(ax, X(1, 1.5), oy + 5.0, X(2, 1.5), oy + 5.0, rad=-0.4)
        for k in range(2):
            _cell(ax, X(2, 1), oy + 3 + k, S_OWN)
    muted = kind == "mcs"
    ax.text(ox, oy + nsub + 2.25, title, fontsize=9.2, color=S_MUTED if muted else S_INK, va="bottom",
            fontweight="bold")
    ax.text(ox, oy + nsub + 1.55, sub, fontsize=7.8, color=S_MUTED if muted else S_INK2, va="bottom",
            family="DejaVu Sans Mono" if sub.startswith("technology") else None)


@_site_style
def nr_resource_pool():
    """A resource in the pool, and its slot symbol by symbol, at the Python defaults, with a transmission
    of 4 DMRS symbols (TS 38.211 V16.10.0: Table 8.4.1.1.2-1 for the DMRS, Sec. 8.3.1.5 for the SCI-2
    and the AGC copy). The second-stage SCI of format 2-A takes 65 REs at MCS 7: the REs left by the DMRS
    in symbol 1 of subchannel 1, and one PRB of subchannel 2."""
    fig, ax = _canvas(8.0, 5.4)
    px, py, ns, nsub = 1.6, 0.0, 14, 5
    _cells(ax, px, py, ns, nsub)
    rs, ra = 5, 1
    for k in range(3):
        _cell(ax, px + rs, py + ra + k, S_OWN)
    _cell(ax, px + rs + 1 / 14, py + ra, S_INK, w=3 / 14, gap=0)              # PSCCH: symbols 1-3
    ax.text(px - 0.35, py + nsub / 2, "subchannels", rotation=90, ha="center", va="center", fontsize=8.5,
            color=S_INK2)
    ax.annotate("", xy=(px + ns, py - 0.45), xytext=(px, py - 0.45),
                arrowprops=dict(arrowstyle="-|>", lw=0.9, color=S_INK2, mutation_scale=9))
    ax.text(px + ns / 2, py - 0.7, "slots (0.5 ms at 30 kHz)", ha="center", va="top", fontsize=8.5, color=S_INK2)
    ax.text(px + rs + 1.25, py + ra + 1.5, "one resource:\n1 slot, 3 subchannels", ha="left", va="center",
            fontsize=8, color=S_OWN)
    sx, sy = 0.0, 8.0
    DATA, AGC, DMRS, SCI2 = "#d6e2f2", "#d9d7cf", S_AMBER, S_SCI
    for s_ in range(14):
        for k in range(3):
            _cell(ax, sx + s_, sy + k, AGC if s_ == 0 else DATA, gap=0.06)
    for k in range(3):
        _cell(ax, sx + 13, sy + k, "white", gap=0.06, hatch="////", ec=S_AXIS)
    for s_ in (1, 2, 3):
        _cell(ax, sx + s_, sy, S_INK, gap=0.06)
    _cell(ax, sx + 1, sy + 1, SCI2, gap=0.06)
    _cell(ax, sx + 1, sy + 2, SCI2, h=0.1, gap=0.06)
    for s_ in (1, 4, 7, 10):
        for k in range(3):
            if s_ == 1 and k == 0:
                continue
            for q in range(6):
                ax.add_patch(Rectangle((sx + s_ + 0.03, sy + k + 0.03 + q * (0.94 / 6)), 0.94, 0.94 / 12,
                                       facecolor=DMRS, lw=0, zorder=4))
    for s_ in range(14):
        ax.text(sx + s_ + 0.5, sy + 3.12, str(s_), ha="center", va="bottom", fontsize=7.5, color=S_MUTED)
    ax.text(sx, sy + 3.75, "Its slot, symbol by symbol", ha="left", va="bottom", fontsize=9.2, color=S_INK,
            fontweight="bold")
    for (x0, y0), (x1, y1) in (((px + rs + S_GAP / 2, py + ra + 3), (sx, sy)),
                               ((px + rs + 1 - S_GAP / 2, py + ra + 3), (sx + 14, sy))):
        ax.plot([x0, x1], [y0, y1], color=S_INK2, lw=0.8, ls=(0, (3, 2)), zorder=6)
    kx, y = 15.4, sy + 3.0
    key = [(AGC, "AGC: a copy of symbol 1"),
           (S_INK, "PSCCH, 1st-stage SCI: symbols 1–3, 10 PRBs"),
           ("dmrs", "DMRS: here 4 symbols, 1, 4, 7, 10,\non half the subcarriers"),
           (SCI2, "2nd-stage SCI: 65 REs from the\nfirst DMRS symbol"),
           (DATA, "data (PSSCH)"),
           ("guard", "guard symbol")]
    for fc, txt in key:
        lines = txt.count("\n") + 1
        h = 0.55
        top = y
        if fc == "dmrs":
            _cell(ax, kx, top - h, DATA, h, h, gap=0)
            for q in range(3):
                ax.add_patch(Rectangle((kx, top - h + q * h / 3), h, h / 6, facecolor=DMRS, lw=0, zorder=4))
        elif fc == "guard":
            _cell(ax, kx, top - h, "white", h, h, gap=0, hatch="////", ec=S_AXIS, lw=0.6)
        else:
            _cell(ax, kx, top - h, fc, h, h, gap=0)
        ax.text(kx + 0.85, top - 0.02, txt, va="top", fontsize=7.8, color=S_INK, linespacing=1.25)
        y -= 0.45 + 0.85 * lines
    ax.set_xlim(-0.6, 29.6), ax.set_ylim(-1.4, sy + 4.6)
    _save_site(fig, "nr_resource_pool.png")


@_site_style
def nr_sensing_selection():
    """Steps 1, 5 and 6 of TS 38.214 Sec. 8.1.4, from the sensing window to the candidates, and the random
    choice of the MAC (TS 38.321 Sec. 5.22.1.1). The third row shows what steps 5 and 6 leave together."""
    fig, ax = _canvas(8.2, 8.8)
    nsub, nsel = 5, 10
    rows = [16.4, 8.2, 0.0]
    hd_cols = (2, 9)                                         # the slot not monitored, projected by P and 2P
    oy = rows[0]
    xs = _windows(ax, 0, oy)
    for j, a in enumerate((0, 1, 2)):                         # the three positions of L = 3, one per slot
        _outline(ax, xs + 3 + j, oy + a, h=3, lw=1.6)
    oy = rows[1]
    xs = _windows(ax, 0, oy)
    for k in range(nsub):                                     # sent on 3 subchannels, the whole slot not heard
        if 1 <= k <= 3:
            _cell(ax, 6, oy + k, S_OWN)
        else:
            _hatched(ax, 6, oy + k)
    for s_ in hd_cols:
        for k in range(nsub):
            _hatched(ax, xs + s_, oy + k)
    for s_, rad in zip(hd_cols, (-0.22, -0.13)):
        _arc(ax, 6.5, oy + nsub, xs + s_ + 0.5, oy + nsub, color=S_MUTED, rad=rad, lw=0.9)
    oy = rows[2]
    xs = _windows(ax, 0, oy)
    for s_ in hd_cols:
        for k in range(nsub):
            _hatched(ax, xs + s_, oy + k)
    for k in (2, 3):
        _cell(ax, 7, oy + k, S_SCI)
        _cell(ax, xs + 5, oy + k, S_SCI)
    _cell(ax, 2, oy + 0, S_SCI_SOFT)
    _cell(ax, xs + 3, oy + 0, "white", ec=S_SCI, lw=1.0, hatch="////")
    _arc(ax, 7.5, oy + 4, xs + 5.5, oy + 4, color=S_SCI, rad=-0.35)
    _arc(ax, 2.5, oy + 1, xs + 3.5, oy + 1, color=S_SCI_SOFT, rad=-0.3)
    for s_ in range(nsel):
        for k in range(nsub):
            if s_ in hd_cols or (s_ == 5 and k in (2, 3)) or (s_, k) == (7, 1):
                continue
            ax.add_patch(Rectangle((xs + s_ + 0.33, oy + k + 0.33), 0.34, 0.34, facecolor=S_CAND, zorder=4))
    _cell(ax, xs + 7, oy + 1, S_OWN, z=4)                        # the MAC draws one at random
    tx = 23.6
    for y, title in ((rows[0], "1  Candidates"), (rows[1], "5  Half duplex"), (rows[2], "6  SCI exclusion")):
        ax.text(tx, y + nsub - 0.2, title, fontsize=9.2, fontweight="bold", va="top", color=S_INK)
    ax.set_xlim(-0.6, 32.0), ax.set_ylim(-5.4, rows[0] + nsub + 1.3)
    _legend(ax, [("own", "the node's transmission, the resource drawn"),
                 ("hd", "not monitored, and its projections"),
                 ("sci", "SCI, RSRP above Th"), ("sci_soft", "SCI, RSRP below Th"), ("cand", "candidate left")],
            0, -3.6, fs=7.8, width=31, row=1.1)
    _save_site(fig, "nr_sensing_selection.png")


@_site_style
def nr_size_change():
    """SB-SPS with a packet that needs more or fewer subchannels than the reservation (MCS 7)."""
    fig, ax = _canvas(8.4, 6.6)
    pw = 3 * 6 + 2 * 0.6
    top = 10.2
    _size_panel(ax, 0, top, "grow", "Larger: a new selection", "technology.grow_policy: reselect")
    _size_panel(ax, pw + 2.4, top, "pad", "Smaller: padding (default)", "technology.shrink_policy: pad")
    _size_panel(ax, 0, 0, "shrink", "Smaller: a new selection", "technology.shrink_policy: reselect")
    _size_panel(ax, pw + 2.4, 0, "mcs", "Smaller: a lower MCS", "not modelled")
    ax.set_xlim(-0.5, 2 * pw + 2.9), ax.set_ylim(-3.6, top + 5 + 3.1)
    _legend(ax, [("arrival", "packet"), ("window", "selection window"), ("sci_soft", "reserved by others"),
                ("own", "the node's resource"), ("own_unused", "reservation left"), ("pad", "padding"),
                ("announce", "announced in the SCI")], 0, -2.0, fs=7.8, width=2 * pw + 2.4)
    _save_site(fig, "nr_size_change.png")


@_site_style
def nr_interference():
    """Two transmissions in one slot, partly overlapping, and what a receiver gets on each subchannel:
    A's power, B's power and the noise. The SINRs are computed as nr/sidelink.py does."""
    fig, ax = _canvas(7.4, 5.6)
    nsub = 5
    # --- left: the slot, A on 0-2 and B on 1-4, each for the whole slot, drawn side by side
    for k in range(nsub):
        _cell(ax, 0, k, S_FREE, w=2.2)
    for k in range(0, 3):
        _cell(ax, 0, k, S_OWN, w=1.1)
    for k in range(1, 5):
        _cell(ax, 1.1, k, S_TX, w=1.1)
    _cell(ax, 0, 0, S_INK, w=0.28, gap=0.1)                    # PSCCH of A, subchannel 0
    _cell(ax, 1.1, 1, S_INK, w=0.28, gap=0.1)                  # PSCCH of B, subchannel 1
    for k in range(nsub):
        ax.text(-0.3, k + 0.5, str(k), ha="right", va="center", fontsize=7.8, color=S_MUTED)
    ax.text(-1.1, nsub / 2, "subchannels", rotation=90, ha="center", va="center", fontsize=8, color=S_INK2)
    ax.text(0.55, -0.2, "A", ha="center", va="top", fontsize=9.5, color=S_OWN, fontweight="bold")
    ax.text(1.65, -0.2, "B", ha="center", va="top", fontsize=9.5, color=S_TX, fontweight="bold")
    ax.text(1.1, nsub + 0.25, "one slot", ha="center", va="bottom", fontsize=8.2, color=S_INK2)
    # --- middle: received power per subchannel at a receiver, which receives both (stacked)
    x0, nz, pa, pb = 4.2, 0.35, 2.4, 1.8                     # noise, A per subchannel, B per subchannel
    ax.plot([x0, x0], [-0.1, nsub + 0.1], color=S_AXIS, lw=0.9)
    for k in range(nsub):
        y0, h = k + S_GAP / 2, 1 - S_GAP
        ax.add_patch(Rectangle((x0, y0), nz, h, facecolor="#d9d7cf", lw=0, zorder=2))
        x = x0 + nz
        if k <= 2:
            ax.add_patch(Rectangle((x, y0), pa, h, facecolor=S_OWN, lw=0, zorder=2))
            ax.text(x + pa / 2, k + 0.5, r"$P_A/3$", ha="center", va="center", fontsize=8, color="white", zorder=4)
            x += pa
        if k >= 1:
            interf = k <= 2
            ax.add_patch(Rectangle((x, y0), pb, h, facecolor=S_TX, lw=0, zorder=2))
            if interf:
                ax.add_patch(Rectangle((x, y0), pb, h, facecolor="none", edgecolor=S_COLL, hatch="////", lw=1.2,
                                       zorder=3))
            ax.text(x + pb / 2, k + 0.5, r"$P_B/4$", ha="center", va="center", fontsize=8,
                    color="white", zorder=4, bbox=dict(facecolor=S_TX, edgecolor="none", pad=0.6) if interf else None)
    ax.annotate("", xy=(x0 + 5.0, nsub + 0.35), xytext=(x0, nsub + 0.35),
                arrowprops=dict(arrowstyle="-|>", lw=0.8, color=S_INK2, mutation_scale=8))
    ax.text(x0, nsub + 0.5, "received power per subchannel at a receiver, which receives both", ha="left",
            va="bottom", fontsize=8.2, color=S_INK2)
    ax.text(x0 + nz / 2, -0.2, r"$N_0$", ha="center", va="top", fontsize=8.5, color=S_MUTED)
    # brace-like markers on the right of the bars
    bx = x0 + nz + pa + pb + 0.35
    ax.plot([bx, bx + 0.2, bx + 0.2, bx], [0.08, 0.08, 2.92, 2.92], color=S_OWN, lw=1.0)
    ax.text(bx + 0.35, 1.5, "A's 3 subchannels:\nsignal  $P_A$,\ninterference  $P_B\\cdot 2/4$\n(hatched)",
            va="center", fontsize=7.8, color=S_INK, linespacing=1.35)
    # --- formulas
    # formulas, under the drawing
    fy = -1.25
    ax.text(-1.4, fy, "Data of A", fontsize=9, fontweight="bold", va="top")
    ax.text(-1.4, fy - 0.85, r"$\mathrm{SINR}_A = \dfrac{P_A}{3\,N_0 + P_B\cdot 2/4}$", fontsize=11, va="top")
    ax.text(7.2, fy, "SCI of B (subchannel 1)", fontsize=9, fontweight="bold", va="top")
    ax.text(7.2, fy - 0.85, r"$\mathrm{SINR}_{\mathrm{SCI},B} = \dfrac{P_B/4}{N_0 + P_A/3}$", fontsize=11,
            va="top")
    ax.set_xlim(-1.6, 15.4), ax.set_ylim(fy - 2.5, nsub + 1.2)
    _save_site(fig, "nr_interference.png")


# LTE-V2X against NR (TS 36.213 Sec. 14.1.1.6, TS 38.214 Sec. 8.1.4). One scene for both figures: a window
# of 5 slots by 4 subchannels (M_total = 20, L = 1), three candidates excluded by decoded SCIs (S_A = 17),
# S_B = 4. The candidate followed is free, but one transmission that is not repeated raised its E: the
# average of step 8 is linear, so one strong value decides it, and the candidate ranks last in S_A.
LTE_NSUB, LTE_PER, LTE_NPER = 4, 5, 4
LTE_EXCL = [(1, 2), (1, 3), (3, 0)]              # (slot, subchannel) reserved by decoded SCIs
LTE_CAND = (2, 1)                                 # the candidate followed
LTE_ONE_SHOT = 1                                  # the past period with a transmission not repeated
S_AMBER_TXT = "#9a6a00"                           # text that goes with the amber of the candidate followed


def _lte_scene():
    """S-RSSI of every cell in each past period, and E per candidate, both as a level from 0 to 1.

    A level stands for a power in dBm (0 for -100 dBm, 1 for -60 dBm), and E is the linear average of
    step 8, the average of the powers, brought back to a level.
    """
    import numpy as np
    rng = np.random.default_rng(5)
    base = rng.uniform(0.03, 0.5, size=(LTE_PER, LTE_NSUB))       # what each resource carries every period
    base[0, 3], base[4, 1] = 0.72, 0.58                          # steady energy with no SCI decoded
    base[LTE_CAND] = 0.06
    past = np.clip(base[None] + rng.uniform(-0.03, 0.03, size=(LTE_NPER, LTE_PER, LTE_NSUB)), 0.0, 1.0)
    past[LTE_ONE_SHOT, LTE_CAND[0], LTE_CAND[1]] = 1.0            # one transmission, not repeated
    mw = 10 ** ((-100 + 40 * past) / 10)
    return past, (10 * np.log10(mw.mean(axis=0)) + 100) / 40


def _level_grey(level):
    g = 0.95 - 0.62 * float(level)
    return (g, g * 0.985, g * 0.96)


def _level_ramp(ax, x, y, text, n=5, w=0.62, fs=7.8):
    for i in range(n):
        ax.add_patch(Rectangle((x + i * w, y), w, 0.55, facecolor=_level_grey(i / (n - 1)), lw=0, zorder=2))
    ax.text(x + n * w + 0.3, y + 0.27, text, va="center", fontsize=fs, color=S_INK)
    return x + n * w


@_site_style
def nr_sensing_average():
    """Step 8 of TS 36.213 Sec. 14.1.1.6: LTE-V2X gives each candidate left the metric E, the linear average
    of the S-RSSI measured one period apart before it. NR measures no S-RSSI for the selection."""
    fig, ax = _canvas(8.2, 6.0)
    oy_lte, oy_nr = 10.6, 0.0
    past, E = _lte_scene()
    X = lambda p, s: p * (LTE_PER + 0.4) + s                    # noqa: E731
    xs0 = X(LTE_NPER, 0) + 1.6
    xn = xs0 - 0.8
    for oy, tech in ((oy_lte, "LTE"), (oy_nr, "NR")):
        for p in range(LTE_NPER):
            for s_ in range(LTE_PER):
                for k in range(LTE_NSUB):
                    fc = _level_grey(past[p, s_, k]) if tech == "LTE" else S_FREE
                    _cell(ax, X(p, s_), oy + k, S_SCI if (s_, k) in LTE_EXCL else fc)
        ax.plot([xn, xn], [oy - 0.15, oy + LTE_NSUB + 0.15], color=S_INK, lw=0.9, ls=(0, (2, 2)))
        ax.text(xn, oy - 0.2, "n", ha="center", va="top", fontsize=7.5)
        _band(ax, xs0 - 0.08, xs0 + LTE_PER + 0.08, oy - 0.08, oy + LTE_NSUB + 0.08, z=0.4)
        _span(ax, 0, X(LTE_NPER - 1, LTE_PER), oy + LTE_NSUB + 1.65, "sensing window: the last periods", fs=7.8)
        _span(ax, xs0, xs0 + LTE_PER, oy + LTE_NSUB + 1.65, "selection window", color=S_WIN_EDGE, fs=7.8)
        for s_, up in ((1, True), (3, False)):                    # each reservation, projected one period on
            y = oy + (LTE_NSUB if up else 0)
            _arc(ax, X(LTE_NPER - 1, s_ + 0.5), y, xs0 + s_ + 0.5, y, color=S_SCI, rad=-0.38 if up else 0.38)
        for s_ in range(LTE_PER):
            for k in range(LTE_NSUB):
                if (s_, k) in LTE_EXCL:
                    _cell(ax, xs0 + s_, oy + k, S_SCI)
                elif tech == "LTE":
                    _cell(ax, xs0 + s_, oy + k, _level_grey(E[s_, k]))
                else:
                    _cell(ax, xs0 + s_, oy + k, S_FREE)
                    ax.add_patch(Rectangle((xs0 + s_ + 0.33, oy + k + 0.33), 0.34, 0.34, facecolor=S_CAND, zorder=4))
        tx = xs0 + LTE_PER + 1.2
        if tech == "LTE":
            ys = oy + LTE_CAND[1] + 0.5
            ax.add_patch(Rectangle((X(0, LTE_CAND[0]) + 0.5, ys - 0.1), X(LTE_NPER - 1, LTE_CAND[0]) - X(0, LTE_CAND[0]),
                                   0.2, facecolor=S_AMBER, alpha=0.45, lw=0, zorder=3))
            for p in range(LTE_NPER):
                _outline(ax, X(p, LTE_CAND[0]), oy + LTE_CAND[1], color=S_AMBER, lw=1.7, z=5)
            _outline(ax, xs0 + LTE_CAND[0], oy + LTE_CAND[1], color=S_AMBER, lw=1.7, z=5)
            ax.add_patch(FancyArrowPatch((X(LTE_NPER - 1, LTE_CAND[0]) + 1.0, ys), (xs0 + LTE_CAND[0], ys),
                                         arrowstyle="-|>", mutation_scale=10, lw=1.3, color=S_AMBER, zorder=6,
                                         shrinkA=1, shrinkB=1))
            ax.annotate("one transmission,\nnot repeated",
                        xy=(X(LTE_ONE_SHOT, LTE_CAND[0]) + 0.5, oy + LTE_CAND[1] + 0.1),
                        xytext=(X(LTE_ONE_SHOT, LTE_CAND[0]) + 0.5, oy - 0.75), ha="center", va="top", fontsize=7.4,
                        color=S_INK2, linespacing=1.2,
                        arrowprops=dict(arrowstyle="-", lw=0.8, color=S_INK2, shrinkA=1, shrinkB=1))
            ax.text(tx, oy + LTE_NSUB - 0.4, "LTE-V2X", fontsize=9.4, fontweight="bold", va="top")
            ax.text(tx, oy + LTE_NSUB - 1.75, "E: the average of the\nS-RSSI, one period apart", fontsize=7.8,
                    va="top", color=S_AMBER_TXT, linespacing=1.35)
        else:
            ax.text(tx, oy + LTE_NSUB - 0.4, "NR", fontsize=9.4, fontweight="bold", va="top")
            ax.text(tx, oy + LTE_NSUB - 1.75, "no metric", fontsize=7.8, va="top", color=S_INK2)
    ax.set_xlim(-0.4, xs0 + LTE_PER + 8.9), ax.set_ylim(-4.0, oy_lte + LTE_NSUB + 2.6)
    _legend(ax, [("sci", "decoded SCI and what it reserves"), ("cand", "candidate left")], 0, -2.4, fs=7.8, gap=1.6)
    xe = _level_ramp(ax, 0, -3.6, "S-RSSI and E: low to high")
    _cell(ax, xe + 10.6, -3.6, "white", 0.55, 0.55, ec=S_AMBER, lw=1.7, gap=0)
    ax.text(xe + 11.4, -3.33, "the candidate followed", va="center", fontsize=7.8, color=S_INK)
    _save_site(fig, "nr_sensing_average.png")


@_site_style
def nr_candidate_lists():
    """Step 9 of TS 36.213 Sec. 14.1.1.6, vertical as in the author's drawing: LTE-V2X ranks the candidates
    left (S_A, L1) by E and reports those with the smallest E until they are 20 % of M_total (S_B, L2); NR
    reports all of S_A, in no order, with at least X % of M_total (TS 38.214 Sec. 8.1.4, step 7)."""
    import numpy as np
    fig, ax = _canvas(8.2, 5.6)
    top, lx, rx, w, h = 0.0, 6.5, 27.0, 5.0, 0.9
    _, E = _lte_scene()
    left = sorted(((s_, k) for s_ in range(LTE_PER) for k in range(LTE_NSUB) if (s_, k) not in LTE_EXCL),
                  key=lambda c: E[c])
    n_a, n_tot = len(left), LTE_PER * LTE_NSUB
    n_b = int(np.ceil(0.2 * n_tot))
    ya = top - n_a * h                                       # under the last candidate left
    ye = ya - 0.8                                            # top of the excluded ones, set apart
    yb = ye - (n_tot - n_a) * h

    def bracket(x, y0, y1, d, color=S_INK2):
        ax.plot([x + d, x, x, x + d], [y1 - 0.08, y1 - 0.08, y0 + 0.08, y0 + 0.08], color=color, lw=1.0,
                solid_capstyle="butt")

    def box(x, n):                                           # what is reported to the MAC
        ax.add_patch(Rectangle((x - 0.07, top - n * h - 0.03), w + 0.14, n * h + 0.1, facecolor="none",
                               edgecolor=S_CAND, lw=2.0, zorder=6))

    for x, tech in ((lx, "LTE"), (rx, "NR")):
        order = left if tech == "LTE" else sorted(left)
        for i, c in enumerate(order):
            y = top - (i + 1) * h
            if tech == "LTE":
                _cell(ax, x, y, _level_grey(E[c]), w=w, h=h)
                if c == LTE_CAND:
                    _outline(ax, x, y, w=w, h=h, color=S_AMBER, lw=1.7, z=7)
            else:
                _cell(ax, x, y, S_FREE, w=w, h=h)
                ax.add_patch(Rectangle((x + w / 2 - 0.17, y + h / 2 - 0.17), 0.34, 0.34, facecolor=S_CAND, zorder=4))
        for i in range(n_tot - n_a):
            _cell(ax, x, ye - (i + 1) * h, S_SCI, w=w, h=h)
        ax.text(x, top + 1.5, "LTE-V2X" if tech == "LTE" else "NR", fontsize=9.4, fontweight="bold", va="bottom")
        ax.text(x, top + 0.5, f"M_total = {n_tot} candidates", fontsize=7.8, va="bottom", color=S_INK2)
        tl, tr = x - 1.0, x + w + 1.0
        if tech == "LTE":
            bracket(x - 0.6, ya, top, 0.25)
            ax.text(tl, (ya + top) / 2, f"S_A (L1): {n_a}", ha="right", va="center", fontsize=7.8, color=S_INK2)
            bracket(x - 0.6, yb, ye, 0.25)
            ax.text(tl, (yb + ye) / 2, f"excluded: {n_tot - n_a}", ha="right", va="center", fontsize=7.8,
                    color=S_INK2)
            box(x, n_b)
            ax.text(tr, top - n_b * h / 2, f"S_B (L2): {n_b},\n20 % of M_total", ha="left", va="center",
                    fontsize=7.8, color=S_CAND, linespacing=1.35)
            y0, y1 = top - n_b * h - 0.9, ya + 2.4 * h
            ax.annotate("", xy=(tr + 0.3, y1), xytext=(tr + 0.3, y0),
                        arrowprops=dict(arrowstyle="-|>", lw=0.8, color=S_INK2, mutation_scale=8))
            ax.text(tr + 0.95, (y0 + y1) / 2, "ranked by E", ha="left", va="center", fontsize=7.8, color=S_INK2)
            ax.text(tr, ya + h / 2, "one transmission,\nnot repeated", ha="left", va="center", fontsize=7.6,
                    color=S_AMBER_TXT, linespacing=1.3)
        else:
            box(x, n_a)
            bracket(x - 0.6, top - n_b * h, top, 0.25)
            ax.text(tl, top - n_b * h / 2, "at least\nX · M_total", ha="right", va="center", fontsize=7.8,
                    color=S_INK2, linespacing=1.35)
            ax.text(tr, (ya + top) / 2, f"S_A: {n_a}", ha="left", va="center", fontsize=7.8, color=S_CAND)
            bracket(x + w + 0.6, yb, ye, -0.25)
            ax.text(tr, (yb + ye) / 2, f"excluded: {n_tot - n_a}", ha="left", va="center", fontsize=7.8,
                    color=S_INK2)
    ax.set_xlim(-3.5, 42.0), ax.set_ylim(yb - 3.9, 3.0)
    _legend(ax, [("sci", "excluded: reserved by a decoded SCI"), ("cand", "candidate left")], 0.9, yb - 2.2,
            fs=7.8, gap=1.6)
    _cell(ax, 0.9, yb - 3.4, "white", 0.55, 0.55, ec=S_CAND, lw=1.8, gap=0)
    ax.text(1.7, yb - 3.13, "reported to the MAC", va="center", fontsize=7.8, color=S_INK)
    _level_ramp(ax, 10.6, yb - 3.4, "E: low to high", w=0.55)
    _save_site(fig, "nr_candidate_lists.png")


@_site_style
def nr_persistent_collision():
    """Two nodes reserve the same resource: the collision returns every period until a counter runs out.
    The counters start in [5, 15] (TS 38.321 Sec. 5.22.1.1), so two periods are left out in the middle."""
    fig, ax = _canvas(8.2, 3.4)
    per, gap = 8, 2.2
    xs = [0, per, 2 * per + gap, 3 * per + gap]           # periods 1, 2, 5 and 6
    names = ["1", "2", "5", "6"]
    rows = {"A": 3.6, "B": 0.0}
    for name, oy, color in (("A", rows["A"], S_OWN), ("B", rows["B"], S_TX)):
        for x in xs:
            _cells(ax, x, oy, per, 1)
        ax.text(-0.4, oy + 0.5, "node " + name, ha="right", va="center", fontsize=9, color=color, fontweight="bold")
        ax.text(2 * per + gap / 2, oy + 0.5, "…", ha="center", va="center", fontsize=12, color=S_MUTED)
    for name, t0, col, counters in (("A", 0, S_OWN, ["C = 5", "C = 4", "C = 1, announces 0"]),
                                    ("B", 1, S_TX, ["C = 7", "C = 6", "C = 3", "C = 2"])):
        oy = rows[name]
        _band(ax, t0 + 1 - 0.06, per + t0 + 0.06, oy - 0.08, oy + 1.08, z=0.4)      # T2 after each packet
        for x in xs:
            _arrival(ax, x + t0 + 0.5, oy + 1.9, oy + 1.1)
        for i in range(3):
            _collision(ax, xs[i] + 5, oy)
            ax.text(xs[i] + 5.5, oy - 0.15, counters[i], ha="center", va="top", fontsize=7.5, color=S_MUTED)
        _arc(ax, xs[0] + 5.5, oy + 1.0, xs[1] + 5.5, oy + 1.0, color=col, rad=-0.25, lw=0.9)
        _arc(ax, xs[1] + 5.5, oy + 1.0, xs[1] + per + 0.6, oy + 1.25, color=col, rad=-0.2, lw=0.9)
        if name == "B":
            _arc(ax, xs[2] + 5.5, oy + 1.0, xs[3] + 5.5, oy + 1.0, color=col, rad=-0.25, lw=0.9)
            _cell(ax, xs[3] + 5, oy, S_TX)
            ax.text(xs[3] + 5.5, oy - 0.15, counters[3], ha="center", va="top", fontsize=7.5, color=S_MUTED)
    oy = rows["A"]
    _band(ax, xs[3] + 1 - 0.06, xs[3] + per + 0.06, oy - 0.08, oy + 1.08, z=0.4)
    _cell(ax, xs[3] + 7, oy, S_OWN)
    ax.text(xs[3] + 7.5, oy - 0.15, "new selection", ha="center", va="top", fontsize=7.5, color=S_OWN)
    for i, x in enumerate(xs):
        if i:
            for oy in rows.values():
                ax.plot([x, x], [oy - 0.1, oy + 1.1], color=S_AXIS, lw=0.8, zorder=0)
        ax.text(x + per / 2, rows["B"] - 0.75, "period " + names[i], ha="center", va="top", fontsize=7.4,
                color=S_MUTED)
    ax.set_xlim(-2.6, 4 * per + gap + 0.4), ax.set_ylim(-2.9, rows["A"] + 2.1)
    _legend(ax, [("arrival", "packet"), ("window", "selection window"), ("coll", "collision"),
                 ("announce", "announced in the SCI")], 0, -2.6, fs=7.8)
    _save_site(fig, "nr_persistent_collision.png")




@_site_style
def nr_selection_window():
    """Generation at g in slot n; the window from n + T1 to the last slot that starts by g + T2 and ends by
    g + budget; the next packet one interval later, outside or inside the window (T2 = budget)."""
    fig, ax = _canvas(8.2, 4.6)
    n, g_off, nslots, interval = 2, 0.35, 19, 10
    for oy, t2, label in ((5.6, 8, "window shorter than the interval"), (0.0, 14, "window longer than the interval")):
        g = n + g_off
        end = g + t2                                       # g + T2 = g + budget
        last = max(s_ for s_ in range(nslots) if s_ + 1 <= end)
        _band(ax, n + 1 - 0.06, last + 1 + 0.06, oy - 0.08, oy + 1.08, z=0.4)
        for s_ in range(nslots):
            _cell(ax, s_, oy)
        _outline(ax, int(end), oy, color=S_INK2, lw=1.0, ls=(0, (2, 1.5)))
        _arrival(ax, g, oy + 2.0, oy + 1.1, "g, in slot n", side="right")
        _arrival(ax, g + interval, oy + 2.0, oy + 1.1, "next packet", side="right")
        ax.plot([end, end], [oy - 0.25, oy + 1.25], color=S_INK, lw=1.0, zorder=7)
        ax.text(end, oy - 0.3, "g + T2 = g + budget", ha="center", va="top", fontsize=7.6, color=S_INK)
        for x, t in ((n + 0.5, "n"), (n + 1.5, "n + T1")):
            ax.text(x, oy - 0.3, t, ha="center", va="top", fontsize=7.6, color=S_INK2)
        ax.text(last + 0.5, oy + 1.25, "last", ha="center", va="bottom", fontsize=7.4, color=S_WIN_EDGE)
        ax.text(-0.1, oy + 2.9, label, ha="left", va="top", fontsize=8.4, color=S_INK, fontweight="bold")
    ax.set_xlim(-0.3, nslots + 0.3), ax.set_ylim(-2.4, 5.6 + 3.0)
    _legend(ax, [("arrival", "packet"), ("window", "selection window"),
                 ("dashed", "starts by g + T2 but ends after g + budget")], 0, -1.9, fs=7.8)
    _save_site(fig, "nr_selection_window.png")




@_site_style
def nr_sps_vs_ds():
    """SB-SPS reuses one resource every period and announces it; SB-DS picks a new one for every packet.
    The SB-SPS reservation began before the first period drawn (its counter is at least 5)."""
    import numpy as np
    fig, ax = _canvas(8.2, 3.0)
    per, nper, nsub = 8, 5, 3
    X = lambda p: 1.0 + p * (per + 0.5)                     # noqa: E731
    rng = np.random.default_rng(4)
    for oy, name in ((4.6, "SB-SPS"), (0.0, "SB-DS")):
        ax.text(-0.2, oy + nsub / 2, name, ha="right", va="center", fontsize=9.2, fontweight="bold", color=S_INK)
        ax.text(0.45, oy + nsub / 2, "…", ha="center", va="center", fontsize=11, color=S_MUTED)
        for p in range(nper):
            _cells(ax, X(p), oy, per, nsub)
            _arrival(ax, X(p) + 0.5, oy + nsub + 0.9, oy + nsub + 0.1)
    oy = 4.6
    for p in range(nper):
        s_, k = (4, 1) if p < 4 else (6, 0)
        _cell(ax, X(p) + s_, oy + k, S_OWN)
        if p < 3:
            _arc(ax, X(p) + 4.5, oy + 2, X(p + 1) + 4.5, oy + 2, rad=-0.4, lw=1.0)
    _band(ax, X(4) + 1 - 0.06, X(4) + per + 0.06, oy - 0.08, oy + nsub + 0.08, z=0.4)
    ax.text(X(4) + 6.5, oy - 0.2, "new selection", ha="center", va="top", fontsize=7.5, color=S_OWN)
    ax.text(X(3) + 4.5, oy - 0.2, "C = 1, announces 0", ha="center", va="top", fontsize=7.5, color=S_MUTED)
    oy = 0.0
    for p in range(nper):
        _band(ax, X(p) + 1 - 0.06, X(p) + per + 0.06, oy - 0.08, oy + nsub + 0.08, z=0.4)
        _cell(ax, X(p) + int(rng.integers(1, per)), oy + int(rng.integers(0, nsub)), S_OWN)
    for p in range(nper):
        ax.text(X(p) + per / 2, oy - 0.25, f"period {p + 1}", ha="center", va="top", fontsize=7.4, color=S_MUTED)
    ax.set_xlim(-2.4, X(nper) + 0.2), ax.set_ylim(-2.6, 4.6 + nsub + 1.1)
    _legend(ax, [("arrival", "packet"), ("window", "selection window"), ("own", "the node's resource"),
                 ("announce", "announced in the SCI")], 0, -2.2, fs=7.8)
    _save_site(fig, "nr_sps_vs_ds.png")


@_site_style
def nr_reselection_counter():
    """The counter drawn at selection goes down by one per packet sent; the packet that finds C = 1 draws
    the keep decision, and its SCI announces the period or 0; the next packet finds C = 0. One packet
    at every occasion (TS 38.321 Sec. 5.22.1.1)."""
    fig, ax = _canvas(8.2, 3.9)
    per, res = 5, 2
    X = lambda p: p * (per + 0.7)                                     # noqa: E731
    oy, dn = 0.0, -5.0
    labels = ["C = 5", "C = 4", "C = 3", "C = 2", "C = 1", "C = 0"]
    for p in range(6):
        _cells(ax, X(p), oy, per, 1)
        _arrival(ax, X(p) + 0.5, oy + 1.9, oy + 1.1)
        _cell(ax, X(p) + res, oy, S_OWN)
        ax.text(X(p) + res + 0.5, oy - 0.2, labels[p], ha="center", va="top", fontsize=8,
                color=S_INK if p == 4 else S_MUTED, fontweight="bold" if p == 4 else None)
        if p < 5:
            _arc(ax, X(p) + res + 0.5, oy + 1.0, X(p + 1) + res + 0.5, oy + 1.0, rad=-0.45, lw=1.0)
    _band(ax, X(0) + 1 - 0.06, X(0) + per + 0.06, oy - 0.08, oy + 1.08, z=0.4)
    ax.text(X(0), oy - 0.85, "selection: C drawn\nin [5, 15]", ha="left", va="top", fontsize=7.6,
            color=S_INK2, linespacing=1.25)
    ax.text(X(4) + res + 0.5, oy - 0.85, "keep drawn (p_keep): its SCI\nannounces the period or 0", ha="center",
            va="top", fontsize=7.6, color=S_INK, linespacing=1.25)
    ax.text(X(5) + per + 0.4, oy + 0.5, "kept: same resource,\nnew counter", va="center", fontsize=7.8,
            color=S_INK, linespacing=1.25)
    _cells(ax, X(5), dn, per, 1)                                     # the other outcome of the draw
    _arrival(ax, X(5) + 0.5, dn + 1.9, dn + 1.1)
    _band(ax, X(5) + 1 - 0.06, X(5) + per + 0.06, dn - 0.08, dn + 1.08, z=0.4)
    _outline(ax, X(5) + res, dn, ls=(0, (2, 1.5)))
    ax.text(X(5) + res + 0.5, dn + 0.5, "×", ha="center", va="center", fontsize=12, color=S_OWN, zorder=7)
    _cell(ax, X(5) + 4, dn, S_OWN)
    ax.text(X(5) + res + 0.5, dn - 0.2, "C = 0", ha="center", va="top", fontsize=8, color=S_MUTED)
    ax.text(X(5) - 0.3, dn + 0.5, "or", ha="right", va="center", fontsize=8.5, color=S_MUTED, style="italic")
    ax.text(X(5) + per + 0.4, dn + 0.5, "released: new selection,\nnew counter", va="center", fontsize=7.8,
            color=S_INK, linespacing=1.25)
    ax.set_xlim(-0.4, X(5) + per + 6.2), ax.set_ylim(dn - 2.2, oy + 2.1)
    _legend(ax, [("arrival", "packet"), ("window", "selection window"), ("own", "the node's resource"),
                 ("own_unused", "reservation released"), ("announce", "announced in the SCI")],
            0, dn - 1.6, fs=7.8)
    _save_site(fig, "nr_reselection_counter.png")


@_site_style
def nr_retransmissions():
    """A packet with a blind retransmission, drawn among all the resources left: the SCI of the first
    announces the slot (up to 31 slots later) and the first subchannel of the second (TS 38.212 Sec.
    8.3.1.1, TS 38.214 Sec. 8.1.5)."""
    fig, ax = _canvas(8.2, 2.9)
    n_slots, n_sub = 18, 5
    _cells(ax, 0, 0, n_slots, n_sub)
    for s_, a in ((3, 0), (12, 2)):                          # the second on other subchannels, same width
        for k in range(3):
            _cell(ax, s_, a + k, S_OWN)
        _cell(ax, s_ + 1 / 14, a, S_INK, w=3 / 14, gap=0)    # PSCCH: symbols 1-3 of the first subchannel
    _arc(ax, 3.5, 3.0, 12.5, 5.0, rad=-0.35, lw=1.1)
    ax.text(3.5, -0.2, "1st", ha="center", va="top", fontsize=8, color=S_INK)
    ax.text(12.5, -0.2, "2nd (blind)", ha="center", va="top", fontsize=8, color=S_INK)
    _span(ax, 3.5, 12.5, -1.05, "up to 31 slots", fs=7.8, above=False)
    ax.text(-0.3, n_sub / 2, "subchannels", rotation=90, ha="right", va="center", fontsize=8, color=S_INK2)
    ax.set_xlim(-1.2, n_slots + 0.3), ax.set_ylim(-3.4, n_sub + 1.6)
    _legend(ax, [("own", "the node's resource"), ("pscch", "PSCCH, with the SCI"),
                 ("announce", "announced in the SCI: slot and first subchannel")], 0, -3.1, fs=7.8)
    _save_site(fig, "nr_retransmissions.png")

@_site_style
def nr_reevaluation():
    """Re-evaluation (TS 38.321 Sec. 5.22.1.2a): resources selected in slot n are checked again at m - T3;
    an SCI decoded meanwhile announces an overlapping resource in slot m, so the node chooses m' in the
    S_A of that check, and m' is checked again at m' - T3 (TR 37.985 Sec. 6.3.2.2)."""
    fig, ax = _canvas(8.2, 3.3)
    nsl, nsub = 26, 3
    n, m, t3, m2, k = 2, 12, 3, 19, 6
    _band(ax, n + 1 - 0.06, 24 + 0.06, -0.08, nsub + 0.08, z=0.4)
    _cells(ax, 0, 0, nsl, nsub)
    _arrival(ax, n + 0.5, nsub + 1.3, nsub + 0.1, "packet", side="left")
    for j in (1, 2):                    # another node's SCI in slot k, announcing slot m on subchannels 1-2
        _cell(ax, k, j, S_SCI)
        _cell(ax, m, j, S_SCI, z=3)
    _arc(ax, k + 0.5, nsub, m + 0.5, nsub, color=S_SCI, rad=-0.45)
    _outline(ax, m, 0, h=2, ls=(0, (2, 1.5)), z=6)             # the node's first choice, moved
    ax.text(m + 0.5, 0.5, "×", ha="center", va="center", fontsize=11, color=S_OWN, zorder=7)
    for j in (0, 1):
        _cell(ax, m2, j, S_OWN)
    for x, lab, col in ((n + 0.5, "n", S_INK2), (m - t3, "m − T3", S_INK), (m + 0.5, "m", S_INK2),
                        (m2 - t3, "m′ − T3", S_INK), (m2 + 0.5, "m′", S_INK2)):
        if "T3" in lab:
            ax.plot([x, x], [-0.25, nsub + 0.25], color=S_INK, lw=1.0, ls=(0, (2, 2)), zorder=7)
        ax.text(x, -0.3, lab, ha="center", va="top", fontsize=7.8, color=col)
    ax.text(n + 0.5, -0.95, "selection", ha="center", va="top", fontsize=7.4, color=S_MUTED)
    ax.text(m - t3, -0.95, "checked again:\nm no longer in S_A", ha="center", va="top", fontsize=7.4,
            color=S_MUTED, linespacing=1.25)
    ax.text(m2 - t3, -0.95, "m′ checked again", ha="center", va="top", fontsize=7.4, color=S_MUTED)
    ax.annotate("", xy=(m2 + 0.5, 2.05), xytext=(m + 0.5, 2.05),
                arrowprops=dict(arrowstyle="-|>", lw=1.0, color=S_OWN, ls=(0, (2, 1.5)),
                                connectionstyle="arc3,rad=-0.35"))
    ax.text(k + 0.5, nsub + 1.25, "another node's SCI\nannounces slot m", ha="center", va="bottom", fontsize=7.4,
            color=S_SCI, linespacing=1.25)
    ax.set_xlim(-0.5, nsl + 0.3), ax.set_ylim(-4.4, nsub + 2.4)
    _legend(ax, [("arrival", "packet"), ("window", "selection window"), ("own", "the node's resource"),
                 ("own_unused", "resource moved"), ("sci", "decoded SCI and what it reserves")],
            0, -3.6, fs=7.8, width=nsl, row=0.9)
    _save_site(fig, "nr_reevaluation.png")



# ------------------------------------------------------------------ 802.11p

@_site_style
def p11_channel_access():
    """802.11p access to scale (10 MHz: 13 us slots, AIFS of 110 us, 300 B at MCS 2 in 448 us): A freezes its
    backoff during the frame of B; after it, A and C count down together and end in the same slot."""
    fig, ax = plt.subplots(figsize=(8.2, 3.3))
    ax.axis("off")
    SL, AIFS = 13.0, 110.0
    AIFS_C, BO_C = "#dcdad3", "#a9a69a"
    rows = {"A": 2.0, "B": 1.0, "C": 0.0}
    h = 0.5

    def box(x0, x1, y, fc, ec="none", lw=0.0, ls="-", z=2):
        ax.add_patch(Rectangle((x0, y), x1 - x0, h, facecolor=fc, edgecolor=ec, lw=lw, ls=ls, zorder=z))

    def slots(x0, k, y):
        for i in range(k):
            box(x0 + i * SL + 1.2, x0 + (i + 1) * SL - 1.2, y, BO_C)

    def frame(x0, dur, y, fc, label, lost=False):
        box(x0, x0 + dur, y, fc)
        if lost:
            box(x0, x0 + dur, y, "none", ec=S_COLL, lw=1.6, z=3)
        ax.text(x0 + dur / 2, y + h / 2, label, ha="center", va="center", fontsize=8, color="white", zorder=4)

    for name, y in rows.items():
        ax.text(-25, y + h / 2, name, ha="right", va="center", fontsize=9.5, fontweight="bold", color=S_INK)
        ax.plot([0, 1300], [y, y], color=S_LINE, lw=0.8, zorder=0)
    yb = rows["B"]                                  # B: packet at 0, AIFS, 3 slots, a frame of 448 us
    box(0, AIFS, yb, AIFS_C), slots(AIFS, 3, yb)
    b0 = AIFS + 3 * SL
    frame(b0, 448, yb, S_TX, "frame of B")
    b1 = b0 + 448
    ya, a0 = rows["A"], 10.0                        # A: 7 slots drawn, 2 counted, 5 frozen during B's frame
    box(a0, a0 + AIFS, ya, AIFS_C), slots(a0 + AIFS, 2, ya)
    box(b0 + 2, b1 - 2, ya, "white", ec=S_MUTED, lw=0.8, ls=(0, (3, 2)), z=1)
    ax.text((b0 + b1) / 2, ya + h / 2, "busy: frozen, 5 slots left", ha="center", va="center", fontsize=7.8,
            color=S_INK2)
    box(b1, b1 + AIFS, ya, AIFS_C), slots(b1 + AIFS, 5, ya)
    a2 = b1 + AIFS + 5 * SL
    frame(a2, 448, ya, S_OWN, "frame of A", lost=True)
    yc = rows["C"]                                  # C: packet during B's frame; after it AIFS and 5 slots
    ax.text(342, yc + h / 2, "busy: waits", ha="left", va="center", fontsize=7.6, color=S_INK2)
    box(b1, b1 + AIFS, yc, AIFS_C), slots(b1 + AIFS, 5, yc)
    frame(a2, 312, yc, S_TX, "frame of C", lost=True)
    for t, y in ((0, rows["B"]), (a0, rows["A"]), (330, rows["C"])):
        ax.add_patch(FancyArrowPatch((t, y + h + 0.32), (t, y + h + 0.02), arrowstyle="-|>", mutation_scale=8,
                                     lw=1.2, color=S_INK, zorder=6, shrinkA=0, shrinkB=0))
    ax.annotate("", xy=(1300, -0.45), xytext=(0, -0.45), arrowprops=dict(arrowstyle="-|>", lw=0.8, color=S_INK2))
    for t in range(0, 1301, 200):
        ax.plot([t, t], [-0.45, -0.52], color=S_INK2, lw=0.8)
        ax.text(t, -0.58, f"{t}", ha="center", va="top", fontsize=7.4, color=S_INK2)
    ax.text(1300, -0.58, "µs", ha="left", va="top", fontsize=7.4, color=S_INK2)
    ax.set_xlim(-60, 1400), ax.set_ylim(-1.6, 2.85)
    ax.apply_aspect()
    r = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    lx, ly = 0, -1.35
    ax.add_patch(FancyArrowPatch((lx + 13, ly + 0.42), (lx + 13, ly - 0.02), arrowstyle="-|>", mutation_scale=8,
                                 lw=1.2, color=S_INK, zorder=6, shrinkA=0, shrinkB=0))
    t = ax.text(lx + 36, ly + 0.16, "packet", va="center", fontsize=7.8, color=S_INK)
    lx = inv.transform((t.get_window_extent(renderer=r).x1, 0))[0] + 50
    for fc, ec, txt in ((AIFS_C, "none", "AIFS (110 µs)"), (BO_C, "none", "backoff slot (13 µs)"),
                        ("white", S_COLL, "frame lost to a collision")):
        ax.add_patch(Rectangle((lx, ly), 26, 0.32, facecolor=fc, edgecolor=ec, lw=1.4 if ec != "none" else 0))
        t = ax.text(lx + 36, ly + 0.16, txt, va="center", fontsize=7.8, color=S_INK)
        lx = inv.transform((t.get_window_extent(renderer=r).x1, 0))[0] + 50
    _save_site(fig, "p11_channel_access.png")


# ------------------------------------------------------------------ metrics

@_site_style
def metrics_paoi():
    """Age of information at a receiver: sawtooth, peaks, a lost packet (delay 30 ms, period 100 ms)."""
    fig, ax = plt.subplots(figsize=(7.4, 2.7))
    T, d = 100, 30
    gens = [0, 100, 200, 300, 400]
    received = {0: True, 100: True, 200: False, 300: True, 400: True}
    peaks = []
    events = sorted((g + d, g) for g in gens if received[g])
    age0 = 60
    xs, ys = [0], [age0]
    cur_gen = -age0
    for rx, g in events:
        xs += [rx, rx]
        ys += [rx - cur_gen, rx - g]
        peaks.append((rx, rx - cur_gen))
        cur_gen = g
    xs.append(470), ys.append(470 - cur_gen)
    ax.plot(xs, ys, color=S_OWN, lw=1.5)
    for rx, pk in peaks[1:]:
        ax.plot([rx], [pk], "o", color=S_OWN, ms=4.5)
    ax.annotate("peak = T + delay of the update", xy=peaks[1], xytext=(peaks[1][0] - 125, peaks[1][1] + 75),
                fontsize=8, color=S_INK2, arrowprops=dict(arrowstyle="-|>", lw=0.8, color=S_INK2))
    ax.annotate("a packet lost: the peak grows by T", xy=peaks[2], xytext=(peaks[2][0] - 285, peaks[2][1] + 25),
                fontsize=8, color=S_INK2, arrowprops=dict(arrowstyle="-|>", lw=0.8, color=S_INK2))
    for g in gens:
        ax.plot([g, g], [0, 18], color=S_COLL if not received[g] else S_INK, lw=1.4)
    ax.text(0, -14, "generations, every T = 100 ms (red: lost)", fontsize=8, va="top", color=S_INK2)
    ax.set_xlabel("time (ms)", color=S_INK2), ax.set_ylabel("age at the receiver (ms)", color=S_INK2)
    ax.set_xlim(-10, 480), ax.set_ylim(-48, 330)
    ax.grid(axis="y", color=S_LINE, lw=0.7), ax.set_axisbelow(True)
    ax.tick_params(colors=S_INK2, labelsize=8)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)
    for s_ in ("left", "bottom"):
        ax.spines[s_].set_color(S_AXIS)
    _save_site(fig, "metrics_paoi.png")


# --------------------------------------------------------------- validation

# Output of ``wilabv2xsim validate aloha`` (SB-DS, co-located nodes, seed 1, 20 s per point): N,
# G = N / 200, simulated throughput per resource S = G x PRR, 95% half-width of the PRR, and the exact
# throughput for finite N (S th). tests/test_wiki_aloha.py checks them against the sweep.
ALOHA_ROWS = (
    (10, 0.050, 0.0480, 0.0129, 0.0478), (25, 0.125, 0.1105, 0.0122, 0.1108), (50, 0.250, 0.1966, 0.0107, 0.1956),
    (100, 0.500, 0.3007, 0.0082, 0.3044), (150, 0.750, 0.3560, 0.0063, 0.3554),
    (200, 1.000, 0.3685, 0.0049, 0.3688), (300, 1.500, 0.3312, 0.0030, 0.3351),
    (400, 2.000, 0.2721, 0.0020, 0.2707),
)


@_site_style
def validation_aloha():
    """Simulated successes per resource on the slotted-ALOHA curve G e^(-G); below, simulated minus exact
    (finite N) with the 95% interval, where the agreement can be read (the bars are smaller than the
    markers above)."""
    import numpy as np
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(6.6, 4.3), sharex=True, gridspec_kw=dict(height_ratios=(2.2, 1)))
    g = np.linspace(0, 2.2, 221)
    gs = np.array([r[1] for r in ALOHA_ROWS])
    ss = np.array([r[2] for r in ALOHA_ROWS])
    hw = gs * np.array([r[3] for r in ALOHA_ROWS])
    sth = np.array([r[4] for r in ALOHA_ROWS])
    ax.plot(g, g * np.exp(-g), color=S_INK2, lw=1.1, label="slotted ALOHA, $G\\,e^{-G}$", zorder=1)
    ax.plot(gs, ss, "o", color=S_OWN, ms=5, label="simulated", zorder=2)
    ax.annotate("maximum 1/e at G = 1", xy=(1.0, np.exp(-1)), xytext=(1.22, 0.405), fontsize=8, color=S_INK2,
                arrowprops=dict(arrowstyle="-|>", lw=0.8, color=S_INK2))
    ax.set_ylabel("successes per resource", color=S_INK2)
    ax.set_ylim(0, 0.45)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    bx.axhline(0, color=S_INK2, lw=1.0)
    bx.errorbar(gs, ss - sth, yerr=hw, fmt="o", color=S_OWN, ms=4.5, elinewidth=1.2, capsize=2.5)
    bx.set_ylabel("simulated − exact", color=S_INK2)
    bx.set_ylim(-0.008, 0.008)
    bx.text(2.18, 0.0062, "bars: 95% interval; exact: finite N", ha="right", va="center", fontsize=7.6,
            color=S_INK2)
    bx.set_xlabel("offered load G = N / W (packets per resource)", color=S_INK2)
    for a_ in (ax, bx):
        a_.set_xlim(0, 2.2)
        a_.grid(color=S_LINE, lw=0.7), a_.set_axisbelow(True)
        a_.tick_params(colors=S_INK2, labelsize=8)
        for s_ in ("top", "right"):
            a_.spines[s_].set_visible(False)
        for s_ in ("left", "bottom"):
            a_.spines[s_].set_color(S_AXIS)
    fig.align_ylabels((ax, bx))
    fig.subplots_adjust(hspace=0.12)
    _save_site(fig, "validation_aloha.png")


# ---------------------------------------------------------- scenario, channel, traffic

@_site_style
def scenario_highway():
    """A 240 m stretch of the highway, 3 lanes in each direction, one vehicle every 60 m on average in each
    lane, as by default; lanes stretched across. A vehicle that leaves at one end re-enters at the other."""
    import numpy as np
    fig, ax = plt.subplots(figsize=(8.2, 2.3))
    ax.axis("off")
    rng = np.random.default_rng(7)
    L, lanes, w = 240.0, 3, 9.0                          # lane width drawn as 9 units across
    for k in range(2 * lanes + 1):
        edge = k in (0, lanes, 2 * lanes)
        ax.plot([0, L], [k * w, k * w], color=S_INK2 if edge else S_AXIS, lw=1.1 if edge else 0.7,
                ls="-" if edge else (0, (6, 5)), zorder=1)
    for k in range(2 * lanes):
        xs = np.sort(rng.uniform(4, L - 4, size=4))
        while np.diff(xs).min() < 12:                      # no two vehicles drawn on top of each other
            xs = np.sort(rng.uniform(4, L - 4, size=4))
        y = (k + 0.5) * w
        for x in xs:
            ax.add_patch(Rectangle((x - 3.5, y - 2.0), 7.0, 4.0, facecolor=S_INK2, edgecolor="none", zorder=3))
        ax.text(L + 4, y, "→" if k < lanes else "←", va="center", ha="left", fontsize=10, color=S_INK2)
    ax.annotate("", xy=(2, -6), xytext=(L - 2, -6),
                arrowprops=dict(arrowstyle="-|>", lw=0.9, color=S_MUTED, ls=(0, (3, 2))))
    ax.text(L / 2, -8.5, "re-entry at the other end", ha="center", va="top", fontsize=7.8, color=S_MUTED)
    ax.text(-6, lanes * w / 2, "3 lanes\nper direction", ha="right", va="center", fontsize=8, color=S_INK2,
            linespacing=1.25)
    ax.text(-6, lanes * w * 1.5, "3 lanes\nper direction", ha="right", va="center", fontsize=8, color=S_INK2,
            linespacing=1.25)
    for x, t in ((0, "0"), (60, "60"), (120, "120"), (180, "180"), (240, "240 m")):
        ax.plot([x, x], [2 * lanes * w, 2 * lanes * w + 1.5], color=S_INK2, lw=0.8)
        ax.text(x, 2 * lanes * w + 2.2, t, ha="center", va="bottom", fontsize=7.4, color=S_INK2)
    ax.set_xlim(-40, L + 14), ax.set_ylim(-14, 2 * lanes * w + 9)
    _save_site(fig, "scenario_highway.png")


@_site_style
def channel_nlosv():
    """A vehicle blocks the link if its centre is within 1.5 m of the line through Tx and Rx and projects
    between them (channel.py); the vehicles are points."""
    import numpy as np
    fig, ax = plt.subplots(figsize=(8.2, 2.0))
    ax.axis("off")
    tx, rx = np.array([0.0, 2.0]), np.array([40.0, 10.0])
    u = (rx - tx) / np.linalg.norm(rx - tx)
    nrm = np.array([-u[1], u[0]])
    corridor = [tx + 1.5 * nrm, rx + 1.5 * nrm, rx - 1.5 * nrm, tx - 1.5 * nrm]
    ax.fill([p[0] for p in corridor], [p[1] for p in corridor], color=S_WIN, lw=0, zorder=1)
    for sign in (1, -1):
        ax.plot([tx[0] + sign * 1.5 * nrm[0], rx[0] + sign * 1.5 * nrm[0]],
                [tx[1] + sign * 1.5 * nrm[1], rx[1] + sign * 1.5 * nrm[1]], color=S_WIN_EDGE, lw=0.8,
                ls=(0, (3, 2)), zorder=2)
    ax.plot([tx[0], rx[0]], [tx[1], rx[1]], color=S_INK2, lw=1.0, zorder=2)
    for p, lab in ((tx, "Tx"), (rx, "Rx")):
        ax.plot(*p, "s", color=S_OWN, ms=8, zorder=4)
        ax.text(p[0], p[1] + 1.6, lab, ha="center", va="bottom", fontsize=8.4, color=S_OWN, fontweight="bold")
    for x, y, blocks in ((14, 4.8, True), (26, 7.4, True), (20, 1.0, False), (48, 11.6, False)):
        ax.plot(x, y, "o", ms=7, color=S_INK if blocks else "white", markeredgecolor=S_INK, mew=1.2, zorder=4)
    m = tx + 6.0 * u
    ax.annotate("", xy=m - 1.5 * nrm, xytext=m, arrowprops=dict(arrowstyle="<->", lw=0.8, color=S_WIN_EDGE,
                                                                 shrinkA=0, shrinkB=0), zorder=5)
    ax.text(m[0] + 0.9, m[1] - 2.3, "1.5 m", ha="left", va="center", fontsize=7.6, color=S_WIN_EDGE)
    lx, ly = 56, 9.0
    for kind, txt in (("in", "blocks: within 1.5 m, between Tx and Rx"), ("out", "does not block")):
        ax.plot(lx, ly, "o", ms=7, color=S_INK if kind == "in" else "white", markeredgecolor=S_INK, mew=1.2)
        ax.text(lx + 2.0, ly, txt, va="center", fontsize=7.8, color=S_INK)
        ly -= 3.2
    ax.set_xlim(-3, 92), ax.set_ylim(-1.5, 13.8)
    ax.set_aspect("equal")
    _save_site(fig, "channel_nlosv.png")


@_site_style
def traffic_timeline():
    """Periodic (100 ms) and aperiodic (50 ms plus an exponential time of mean 50 ms) generation, to scale,
    with the first packet at a uniform time in the start window of 1 s, as long as the warm-up."""
    import numpy as np
    fig, ax = plt.subplots(figsize=(8.2, 2.2))
    ax.axis("off")
    rng = np.random.default_rng(5)
    rows = {"periodic": 1.6, "aperiodic": 0.0}
    t_end = 2.5
    for name, y in rows.items():
        ax.add_patch(Rectangle((0, y), 1.0, 1.0, facecolor=S_WIN, edgecolor="none", zorder=0))
        ax.plot([0, t_end], [y, y], color=S_INK2, lw=0.8)
        ax.text(-0.04, y + 0.5, name, ha="right", va="center", fontsize=8.6, color=S_INK, fontweight="bold")
    t, xs = 0.37, []
    while t < t_end:
        xs.append(t)
        t += 0.1
    ax.vlines(xs, rows["periodic"], rows["periodic"] + 0.8, color=S_OWN, lw=1.4)
    t, xs = 0.21, []
    while t < t_end:
        xs.append(t)
        t += 0.05 + rng.exponential(0.05)
    ax.vlines(xs, rows["aperiodic"], rows["aperiodic"] + 0.8, color=S_OWN, lw=1.4)
    ax.annotate("", xy=(1.0, 2.85), xytext=(0, 2.85),
                arrowprops=dict(arrowstyle="<->", lw=0.8, color=S_WIN_EDGE, shrinkA=0, shrinkB=0))
    ax.text(0.5, 2.95, "start window = warm-up (1 s)", ha="center", va="bottom", fontsize=7.8, color=S_WIN_EDGE)
    for x in np.arange(0, t_end + 0.01, 0.5):
        ax.plot([x, x], [-0.12, -0.22], color=S_INK2, lw=0.8)
        ax.text(x, -0.3, f"{x:g}", ha="center", va="top", fontsize=7.4, color=S_INK2)
    ax.text(t_end + 0.04, -0.3, "s", ha="left", va="top", fontsize=7.4, color=S_INK2)
    ax.set_xlim(-0.45, t_end + 0.1), ax.set_ylim(-0.75, 3.4)
    _save_site(fig, "traffic_timeline.png")


ALL = [nr_resource_pool, nr_size_change, nr_selection_window, nr_sensing_selection, nr_sensing_average,
       nr_candidate_lists, nr_interference, nr_persistent_collision, nr_reevaluation, nr_sps_vs_ds,
       nr_reselection_counter, nr_retransmissions, p11_channel_access, metrics_paoi, validation_aloha,
       scenario_highway, channel_nlosv, traffic_timeline]

def _require_font() -> None:
    try:
        font_manager.findfont("Noto Sans", fallback_to_default=False)
    except ValueError:
        raise SystemExit("figures.py needs the font Noto Sans (fonts-noto-core on Debian and Ubuntu): "
                         "without it the figures would be drawn with another font and change")


if __name__ == "__main__":
    _require_font()
    for f in ALL:
        f()
