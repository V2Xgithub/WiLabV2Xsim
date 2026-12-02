#!/usr/bin/env python3
"""Draw assets/og.png, the picture shown when a link to the site is shared (Open Graph, 1200 x 630 pixels).

    python generate/og_image.py        # needs Pillow; the project venv has it

The picture is the grid of the logo and the name of the simulator, in the light colours of assets/site.css, set
in Noto Sans (SIL Open Font License). generate/chrome.py points every page to it with og:image. Run this again
only when the logo, the colours or the wording change: the file is committed.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chrome import SITE, css_tokens  # noqa: E402

W, H = 1200, 630
FONTS = Path("/usr/share/fonts/truetype/noto")
TITLE = "WiLabV2Xsim"
LINES = ["A system-level simulator of V2X networks:", "IEEE 802.11p and the 5G NR sidelink"]
FOOT = "Lessons, results and the simulator in the browser"


def rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.strip().lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def main() -> None:
    light, _ = css_tokens()
    scale = 2                                                  # draw at twice the size, then reduce: smooth edges
    img = Image.new("RGB", (W * scale, H * scale), rgb(light["--page"]))
    d = ImageDraw.Draw(img)
    s = lambda v: round(v * scale)                             # noqa: E731

    # The grid of the logo, as in the header: free, other, own and collided cells.
    cells = [["free", "tx", "free"], ["own", "tx", "collision"], ["own", "free", "collision"]]
    cell, gap = 92, 12
    side = 3 * cell + 2 * gap
    gx, gy = 96, (H - side) // 2
    for i, row in enumerate(cells):
        for j, c in enumerate(row):
            x, y = gx + j * (cell + gap), gy + i * (cell + gap)
            d.rounded_rectangle([s(x), s(y), s(x + cell), s(y + cell)], radius=s(22),
                                fill=rgb(light["--cell-" + c]))

    title = ImageFont.truetype(str(FONTS / "NotoSans-SemiBold.ttf"), s(84))
    body = ImageFont.truetype(str(FONTS / "NotoSans-Regular.ttf"), s(34))
    foot = ImageFont.truetype(str(FONTS / "NotoSans-Regular.ttf"), s(26))
    tx = gx + side + 64
    right = W - 72
    for f, text in [(body, line) for line in LINES] + [(foot, FOOT)]:
        assert d.textlength(text, font=f) <= s(right - tx), f"too wide: {text}"
    ty = gy - 6
    d.text((s(tx), s(ty)), TITLE, font=title, fill=rgb(light["--text-primary"]), anchor="la")
    y = ty + 124
    for line in LINES:
        d.text((s(tx), s(y)), line, font=body, fill=rgb(light["--text-secondary"]), anchor="la")
        y += 48
    d.line([s(tx), s(y + 26), s(right), s(y + 26)], fill=rgb(light["--axis"]), width=s(1.5))
    d.text((s(tx), s(y + 46)), FOOT, font=foot, fill=rgb(light["--text-muted"]), anchor="la")

    out = SITE / "assets" / "og.png"
    img.resize((W, H), Image.LANCZOS).save(out, optimize=True)
    print(f"wrote {out.relative_to(SITE)} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
