// The resource grid drawn as a waterfall: one row per 100 ms period (newest at the bottom), one column per slot,
// one thin band per subchannel. A reservation that persists is a vertical streak; a collision that persists is a
// red streak.
//
// Colour never carries a meaning alone: a collided cell is crossed by a stroke in the surface colour (a horizontal
// one when the cell is too small for a diagonal), and vehicle 1's cells carry a dot. These marks do not depend on
// the theme, so a text can name them ("the cells with a dot").
//
//   const layout = drawGrid(canvas, mac, { rows: 26, highlight: { idx, from, to } });
//   const cell = cellAt(layout, x, y);        // the cell under a point of the canvas (CSS pixels), or null
import { CELL } from "./mac.js";

// Height of one subchannel band in CSS pixels (the cell and a 1 px gap), by number of subchannels.
const BAND = { 1: 8, 2: 5, 5: 5 };
const GAP = 2;                                  // between rows

// The theme colours, read once per theme instead of on every frame.
let cache = null, cacheKey = "";
const darkQuery = typeof matchMedia === "function" ? matchMedia("(prefers-color-scheme: dark)") : null;
document.addEventListener("themechange", () => { cache = null; });
function colours(el) {
  const key = `${document.documentElement.getAttribute("data-theme") || ""}|${darkQuery && darkQuery.matches ? 1 : 0}`;
  if (!cache || key !== cacheKey) {
    const cs = getComputedStyle(el);
    const v = (name) => cs.getPropertyValue(name).trim();
    const collision = v("--cell-collision");
    cache = {
      bg: v("--surface-1"),
      [CELL.FREE]: v("--cell-free"),
      [CELL.TX]: v("--cell-tx"),
      [CELL.OWN]: v("--cell-own"),
      [CELL.COLLISION]: collision,
      [CELL.OWN_COLLISION]: collision,
      now: v("--text-muted"),
      ink: v("--text-primary"),
    };
    cacheKey = key;
  }
  return cache;
}

export function drawGrid(canvas, mac, { rows = 36, band, highlight = null } = {}) {
  const S = mac.slots, F = mac.subchannels;
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth || 600;
  const sub = band || BAND[F] || 3;
  const rowH = F * sub + GAP;
  const cssH = rows * rowH + GAP;
  if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    canvas.style.height = cssH + "px";
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const c = colours(canvas);
  ctx.fillStyle = c.bg;
  ctx.fillRect(0, 0, cssW, cssH);
  const cw = cssW / S;
  // 1 px of surface between cells keeps neighbouring reservations apart
  const w = Math.max(cw - (cw > 4 ? 1 : 0), 1), h = sub - (sub > 3 ? 1 : 0);
  const periods = mac.history.slice(-(rows - 1));
  periods.push(mac.row);
  const newest = mac.rowCount ?? 0;             // the absolute number of the newest (unfinished) row
  const first = newest - periods.length + 1;
  const top = cssH - periods.length * rowH;
  const strokes = [], dots = [];
  periods.forEach((row, p) => {
    const y0 = top + p * rowH + GAP;
    for (let f = 0; f < F; f++) {
      const y = y0 + f * sub;
      for (let s = 0; s < S; s++) {
        const v = row[f * S + s];
        ctx.fillStyle = c[v];
        const x = s * cw;
        ctx.fillRect(x, y, w, h);
        if (v >= CELL.COLLISION) strokes.push(x, y);
        if (v === CELL.OWN || v === CELL.OWN_COLLISION) dots.push(x, y, v);
      }
    }
  });
  // the marks, in the surface colour: a stroke across collided cells (a diagonal, or a horizontal stroke in cells
  // under 4 px), a dot in vehicle 1's cells (2 px, 3 px on its collisions; 1.5 px in cells of 2.5 to 4 px)
  ctx.fillStyle = c.bg;
  ctx.strokeStyle = c.bg;
  const diagonal = w >= 4 && h >= 4, dotted = w >= 2.5 && h >= 3;
  if (strokes.length) {
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    for (let k = 0; k < strokes.length; k += 2) {
      const x = strokes[k], y = strokes[k + 1];
      if (diagonal) { ctx.moveTo(x + 0.3, y + h - 0.3); ctx.lineTo(x + w - 0.3, y + 0.3); }
      else if (h >= 3) ctx.rect(x, y + Math.floor(h / 2), w, 1);
      else ctx.rect(x, y, Math.max(w / 2, 0.5), h);
    }
    if (diagonal) ctx.stroke(); else ctx.fill();
  }
  if (dotted) {
    for (let k = 0; k < dots.length; k += 3) {
      const x = dots[k], y = dots[k + 1], collided = dots[k + 2] === CELL.OWN_COLLISION;
      const d = w < 4 ? 1.5 : collided && h >= 5 ? 3 : 2, dh = Math.min(d, h - 2);
      // on a horizontal stroke the dot goes above it, so that both marks stay visible
      const yd = collided && !diagonal ? y + Math.max(0.5, (Math.floor(h / 2) - dh) / 2) : y + (h - dh) / 2;
      ctx.fillRect(x + (w - d) / 2, yd, d, dh);
    }
  }
  // the current slot on the newest row
  const pos = mac.rowPos ?? mac.t % S;
  ctx.fillStyle = c.now;
  ctx.fillRect(pos * cw, cssH - rowH, 1.5, rowH);
  // an outline around a streak of cells: { idx (sub * S + column), from, to } in absolute rows (to may be Infinity)
  if (highlight) {
    const a = Math.max(highlight.from, first), b = Math.min(highlight.to ?? highlight.from, newest);
    if (a <= b) {
      const f = Math.floor(highlight.idx / S), s = highlight.idx % S;
      const yA = top + (a - first) * rowH + GAP + f * sub, yB = top + (b - first) * rowH + GAP + f * sub + h;
      ctx.strokeStyle = c.ink;
      ctx.lineWidth = 2;
      ctx.strokeRect(s * cw - 1.5, yA - 1.5, w + 3, yB - yA + 3);
    }
  }
  const layout = { S, F, rows, sub, rowH, gap: GAP, top, cw, w, h, cssW, cssH, first, newest, diagonal, dotted };
  canvas._gridLayout = layout;
  return layout;
}

// The cell under the point (x, y) of the canvas, in CSS pixels: { row (absolute), p (0 = oldest drawn row),
// sub, col, idx }, or null between rows or outside the drawn rows. A click lands on a cell if it is within the
// cell's band, the gaps included.
export function cellAt(layout, x, y) {
  if (!layout) return null;
  const { top, rowH, gap, sub, F, S, cw, first, newest } = layout;
  const p = Math.floor((y - top - gap / 2) / rowH);
  if (p < 0 || first + p > newest) return null;
  const f = Math.min(F - 1, Math.max(0, Math.floor((y - top - p * rowH - gap) / sub)));
  const col = Math.min(S - 1, Math.max(0, Math.floor(x / cw)));
  return { row: first + p, p, sub: f, col, idx: f * S + col };
}
