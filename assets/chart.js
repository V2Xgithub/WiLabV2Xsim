// A small SVG chart for lines and points with error bars: axes, legend, crosshair tooltip, a table view and an
// optional zoom on x. No dependency. Colours are CSS variables, so the charts follow the light and dark theme.
// The API is described in the notes of the site (lineChart, its options, the series fields); in short:
//
//   const c = lineChart(el, { title, xLabel, yLabel, xDomain, yDomain, log, zoom, ... });
//   c.update([{ name, color: "--series-1", kind: "line" | "points" | "live", data: [{ x, y, lo, hi }] }]);
//   c.setOptions({ yLabel, log, yDomain, ... });        // the same chart, new axes: zoom, table and focus stay
//   c.redraw(); c.destroy();
//
// One chart per element: calling lineChart again on the same element replaces the chart that was there.
// The focusable part is the frame around the plot (role=group): the arrows move the cursor along x and a polite
// live region reads the values; with zoom, + and − zoom around the cursor, 0 or Escape resets, and a mouse can
// drag across the plot or click twice. A line is read at any x by linear interpolation, so lines and points
// can be compared at the x of the points; the table has one row per x of the points (or of the lines, if the
// chart has no points).

import { num, sci, pm, logTick } from "./site.js";

const NS = "http://www.w3.org/2000/svg";
let uid = 0;

function el(name, attrs = {}, parent) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

function niceTicks(lo, hi, count = 5) {
  const span = hi - lo;
  if (!(span > 0)) return [lo];
  const step0 = span / count;
  const mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= count) || 10 * mag;
  const ticks = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + 1e-9; v += step) ticks.push(+v.toFixed(10));
  return ticks;
}

// powers of ten between lo and hi; every other one when there are more than seven
function decadeTicks(lo, hi) {
  const a = Math.ceil(Math.log10(lo) - 1e-9), b = Math.floor(Math.log10(hi) + 1e-9);
  const every = b - a + 1 > 7 ? 2 : 1;
  const ticks = [];
  for (let e = b; e >= a; e -= every) ticks.push(Math.pow(10, e));
  return ticks;
}

const finite = (v) => v != null && Number.isFinite(v);

export function lineChart(root, opts = {}) {
  const old = root._chart;
  const wasOpen = !!root.querySelector(":scope > details.table-view[open]");
  if (old) old.destroy();

  const o = { xLabel: "", yLabel: "", height: 300, log: false, showLegend: true, showTable: true, zoom: false,
              zoomFitY: true, ...opts };
  const id = `chart${++uid}`;
  root.classList.add("chart");
  root.replaceChildren();

  // ------------------------------------------------------------------ the parts that live as long as the chart
  const bar = document.createElement("div");
  bar.className = "chart-bar";
  const hint = document.createElement("span");
  hint.className = "hint";
  const reset = document.createElement("button");
  reset.type = "button";
  reset.className = "button chart-reset";
  reset.textContent = "Reset zoom";
  reset.hidden = true;
  bar.append(hint, reset);
  if (o.zoom) root.appendChild(bar);

  const frame = document.createElement("div");
  frame.className = "chart-frame";
  frame.tabIndex = 0;
  frame.setAttribute("role", "group");
  root.appendChild(frame);
  const svg = el("svg", { "aria-hidden": "true", focusable: "false" }, frame);
  const clip = el("rect", {}, el("clipPath", { id: `${id}-clip` }, el("defs", {}, svg)));
  const gAxes = el("g", {}, svg);
  const gPlot = el("g", { "clip-path": `url(#${id}-clip)` }, svg);
  const gMarks = el("g", {}, svg);
  const anchorLine = el("line", { class: "anchor", visibility: "hidden" }, svg);
  const cross = el("line", { class: "crosshair", visibility: "hidden" }, svg);
  const band = el("rect", { class: "zoom-band", width: 0, visibility: "hidden" }, svg);
  const hit = el("rect", { fill: "transparent" }, svg);
  if (o.zoom) hit.style.touchAction = "pan-y";
  const tip = document.createElement("div");
  tip.className = "chart-tooltip";
  tip.setAttribute("aria-hidden", "true");                 // the live region below says the same, once
  frame.appendChild(tip);
  const live = document.createElement("div");
  live.className = "sr-only";
  live.setAttribute("aria-live", "polite");
  root.appendChild(live);

  const legend = document.createElement("ul");
  legend.className = "legend";
  const table = document.createElement("details");
  table.className = "table-view";
  const summary = document.createElement("summary");
  const tableBox = document.createElement("div");
  tableBox.className = "table-scroll";
  tableBox.tabIndex = 0;                                   // a wide table scrolls with the keyboard too
  tableBox.setAttribute("role", "region");
  table.append(summary, tableBox);
  function placeExtras() {
    legend.remove();
    table.remove();
    if (o.showLegend) root.appendChild(legend);
    if (o.showTable) root.appendChild(table);
  }
  placeExtras();
  if (wasOpen) table.open = true;

  // ------------------------------------------------------------------ state
  let series = [];
  let baseX = o.xDomain, xDomain = o.xDomain, baseY = o.yDomain, yDomain = o.yDomain;
  let G = null;                 // the geometry of the last render
  let cursor = -1;              // index in G.xs of the cursor
  let tipOn = false;
  let anchor = null;            // x of the first click of a click-click zoom
  let drag = null;              // start of a drag, in svg pixels
  let lastPointer = 0;
  let index = new WeakMap();    // per series: points by x, sorted points

  const fmt = {
    x: () => o.xFormat || ((v) => String(+v.toFixed(6)).replace(/^-/, "\u2212")),
    xTip: () => o.xTipFormat || fmt.x(),
    y: () => o.yFormat || (o.log ? (v) => sci(v, 2) : (v) => num(v, 2)),
    yTick: () => o.yTickFormat || (o.log ? logTick : fmt.y()),
    tip: () => o.tipFormat || fmt.y(),
    pm: () => o.pmFormat || pm,
  };

  function label() {
    const name = o.title || `${o.yLabel} against ${o.xLabel}`;
    const keys = o.zoom ? "; plus and minus zoom in and out, 0 resets the zoom" : "";
    frame.setAttribute("aria-label", `${name}. Left and right arrows read the values${keys}.`);
    summary.textContent = "Show the values as a table";
    const s = document.createElement("span");
    s.className = "sr-only";
    s.textContent = `: ${name}`;
    summary.appendChild(s);
    tableBox.setAttribute("aria-label", `Values of ${name}`);
  }
  label();

  // ------------------------------------------------------------------ reading the series
  function idx(s) {
    let i = index.get(s);
    if (i) return i;
    const ok = s.data.filter((d) => finite(d.y) && (!o.log || d.y > 0));
    const sorted = ok.every((d, k) => k === 0 || ok[k - 1].x <= d.x) ? ok : ok.slice().sort((a, b) => a.x - b.x);
    const byX = new Map();
    for (const d of sorted) (byX.get(d.x) || byX.set(d.x, []).get(d.x)).push(d);
    i = { sorted, byX };
    index.set(s, i);
    return i;
  }

  function interp(s, x) {
    const pts = idx(s).sorted;
    let lo = 0, hi = pts.length;                           // first point with d.x > x
    while (lo < hi) { const m = (lo + hi) >> 1; if (pts[m].x > x) hi = m; else lo = m + 1; }
    const a = pts[lo - 1], b = pts[lo];
    if (!a || !b) return null;
    const t = (x - a.x) / (b.x - a.x);
    const mix = (u, v) => {
      if (!finite(u) || !finite(v)) return null;
      return o.log && u > 0 && v > 0 ? Math.pow(10, Math.log10(u) + t * (Math.log10(v) - Math.log10(u)))
        : u + t * (v - u);
    };
    return { x, y: mix(a.y, b.y), lo: mix(a.lo, b.lo), hi: mix(a.hi, b.hi) };
  }

  // the values of a series at x: every point at that x, or the line read between its points
  function valuesAt(s, x) {
    const exact = idx(s).byX.get(x);
    if (exact) return exact;
    if (s.kind === "line") { const v = interp(s, x); return v && finite(v.y) ? [v] : []; }
    return [];
  }

  function text(s, d) {
    if (s.tipLabel != null) return typeof s.tipLabel === "function" ? s.tipLabel(d) : s.tipLabel;
    if (finite(d.lo) && finite(d.hi) && d.hi > d.lo) return fmt.pm()(d.y, (d.hi - d.lo) / 2);
    return fmt.tip()(d.y);
  }
  const textAll = (s, ds) => ds.map((d) => text(s, d)).join(" → ");

  // ------------------------------------------------------------------ drawing
  function fitY(a, b) {
    // the y range of what is visible between x = a and x = b, bands included, within the full range
    const v = [];
    for (const s of series) {
      for (const d of s.data) {
        if (d.x < a || d.x > b) continue;
        for (const y of [d.y, s.band ? d.lo : null, s.band ? d.hi : null]) {
          if (finite(y) && (!o.log || y > 0)) v.push(y);
        }
      }
    }
    if (!v.length || !baseY) return baseY;
    let lo = Math.min(...v), hi = Math.max(...v);
    if (o.log) {
      lo = Math.pow(10, Math.floor(Math.log10(lo)));
      hi = Math.pow(10, Math.ceil(Math.log10(hi)));
    } else {
      const pad = Math.max((hi - lo) * 0.08, 1e-3);
      lo -= pad;
      hi += pad;
    }
    return [Math.max(lo, baseY[0]), Math.min(hi, baseY[1])];
  }

  function render() {
    if (!xDomain || !yDomain) return;                      // nothing to draw before the first domains
    const keep = tipOn && G && cursor >= 0 ? G.xs[cursor] : null;
    const m = { l: 52, r: 14, t: 10, b: 40 };
    const W = Math.max(frame.clientWidth || root.clientWidth, 280);
    const H = o.height;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const pw = W - m.l - m.r, ph = H - m.t - m.b;
    const [x0, x1] = xDomain, [y0, y1] = yDomain;
    const ty = (v) => (o.log ? Math.log10(v) : v);
    const sx = (v) => m.l + ((v - x0) / (x1 - x0)) * pw;
    const sy = (v) => m.t + ph - ((ty(v) - ty(y0)) / (ty(y1) - ty(y0))) * ph;

    // axes
    gAxes.replaceChildren();
    const yt = (o.yTicks || (o.log ? decadeTicks(y0, y1) : niceTicks(y0, y1, 5)))
      .filter((v) => v >= y0 * (1 - 1e-9) - 1e-12 && v <= y1 * (1 + 1e-9) + 1e-12);
    for (const v of yt) {
      el("line", { class: "gridline", x1: m.l, x2: m.l + pw, y1: sy(v), y2: sy(v) }, gAxes);
      el("text", { x: m.l - 8, y: sy(v) + 4, "text-anchor": "end", class: "tick" }, gAxes).textContent = fmt.yTick()(v);
    }
    const nx = Math.max(3, Math.min(6, Math.floor(pw / 70)));
    for (const v of (o.xTicks || niceTicks(x0, x1, nx)).filter((v) => v >= x0 - 1e-9 && v <= x1 + 1e-9)) {
      el("text", { x: sx(v), y: m.t + ph + 18, "text-anchor": "middle", class: "tick" }, gAxes).textContent = fmt.x()(v);
    }
    el("line", { class: "baseline", x1: m.l, x2: m.l + pw, y1: m.t + ph, y2: m.t + ph }, gAxes);
    el("text", { x: m.l + pw / 2, y: H - 6, "text-anchor": "middle", class: "axis-label" }, gAxes).textContent = o.xLabel;
    el("text", { x: 14, y: m.t + ph / 2, "text-anchor": "middle", class: "axis-label",
                 transform: `rotate(-90 14 ${m.t + ph / 2})` }, gAxes).textContent = o.yLabel;

    // the plot
    clip.setAttribute("x", m.l);
    clip.setAttribute("y", m.t - 6);
    clip.setAttribute("width", pw);
    clip.setAttribute("height", ph + 12);
    gPlot.replaceChildren();
    const yMin = o.log ? y0 : -Infinity;
    for (const s of series) {
      if (!s.band || s.kind !== "line") continue;
      const pts = s.data.filter((d) => finite(d.lo) && finite(d.hi) && (!o.log || d.hi > 0));
      if (pts.length < 2) continue;
      const up = pts.map((d, i) => `${i ? "L" : "M"}${sx(d.x).toFixed(1)},${sy(d.hi).toFixed(1)}`).join("");
      const down = pts.slice().reverse().map((d) => `L${sx(d.x).toFixed(1)},${sy(Math.max(d.lo, yMin)).toFixed(1)}`).join("");
      el("path", { d: up + down + "Z", fill: `var(${s.color})`, "fill-opacity": 0.16, stroke: "none" }, gPlot);
    }
    for (const s of series) {
      const pts = s.data.filter((d) => finite(d.y) && (!o.log || d.y > 0));
      if (s.kind === "line" && pts.length > 1) {
        el("path", {
          d: pts.map((d, i) => `${i ? "L" : "M"}${sx(d.x).toFixed(1)},${sy(d.y).toFixed(1)}`).join(""),
          fill: "none", stroke: `var(${s.color})`, "stroke-width": 2, "stroke-linejoin": "round",
          "stroke-linecap": "round", "stroke-dasharray": s.dashed ? "6 4" : "none",
        }, gPlot);
      }
      if (s.kind === "points" || s.kind === "live") {
        for (const d of pts) {
          if (finite(d.lo) && finite(d.hi)) {
            el("line", { x1: sx(d.x), x2: sx(d.x), y1: sy(Math.max(d.lo, yMin)), y2: sy(d.hi), stroke: `var(${s.color})`,
                         "stroke-width": 1.5 }, gPlot);
          }
          el("circle", { cx: sx(d.x), cy: sy(d.y), r: s.kind === "live" ? 6 : 4.5,
                         fill: s.kind === "live" ? "var(--surface-1)" : `var(${s.color})`,
                         stroke: s.kind === "live" ? `var(${s.color})` : "var(--surface-1)",
                         "stroke-width": s.kind === "live" ? 2.5 : 2 }, gPlot);
        }
      }
    }

    // vertical marks (option marks)
    gMarks.replaceChildren();
    for (const k of o.marks || []) {
      if (!(k.x >= x0 && k.x <= x1)) continue;
      el("line", { x1: sx(k.x), x2: sx(k.x), y1: m.t, y2: m.t + ph, stroke: `var(${k.color || "--text-muted"})`,
                   "stroke-width": 1.5, "stroke-dasharray": k.dashed === false ? "none" : "4 3" }, gMarks);
      if (k.label) {
        const right = sx(k.x) > m.l + pw * 0.75;
        el("text", { x: sx(k.x) + (right ? -4 : 4), y: m.t + 10, "text-anchor": right ? "end" : "start",
                     class: "tick" }, gMarks).textContent = k.label;
      }
    }

    // the layer that reads the pointer
    for (const [e, a] of [[hit, { x: m.l, y: m.t, width: pw, height: ph }], [band, { y: m.t, height: ph }],
                          [cross, { y1: m.t, y2: m.t + ph }], [anchorLine, { y1: m.t, y2: m.t + ph }]]) {
      for (const [k, v] of Object.entries(a)) e.setAttribute(k, v);
    }
    const tipped = series.filter((s) => s.tip !== false);
    const inX = (v) => v >= x0 && v <= x1;
    const xs = [...new Set(tipped.flatMap((s) => idx(s).sorted.map((d) => d.x)))].filter(inX).sort((a, b) => a - b);
    const pointXs = [...new Set(tipped.filter((s) => s.kind !== "line").flatMap((s) => idx(s).sorted.map((d) => d.x)))]
      .filter(inX).sort((a, b) => a - b);
    G = { W, H, m, pw, ph, x0, x1, sx, xs, pointXs };

    if (anchor != null && !inX(anchor)) cancelAnchor();
    else if (anchor != null) { anchorLine.setAttribute("x1", sx(anchor)); anchorLine.setAttribute("x2", sx(anchor)); }
    if (keep != null && inX(keep) && xs.length) showAt(nearest(xs, keep), false);
    else hide();
  }

  function nearest(arr, v) {
    let k = 0;
    for (let i = 1; i < arr.length; i++) if (Math.abs(arr[i] - v) < Math.abs(arr[k] - v)) k = i;
    return k;
  }

  // ------------------------------------------------------------------ cursor and tooltip
  const toX = (px) => G.x0 + ((px - G.m.l) / G.pw) * (G.x1 - G.x0);

  function show(px) {
    if (!G || !G.xs.length) return;
    const xv = toX(px);
    let k = nearest(G.xs, xv);
    if (G.pointXs.length) {                                // the points win when the pointer is close to one
      const p = G.pointXs[nearest(G.pointXs, xv)];
      if (Math.abs(G.sx(p) - px) <= 12) k = G.xs.indexOf(p);
    }
    showAt(k, false);
  }

  function showAt(k, say) {
    cursor = k;
    const x = G.xs[k];
    cross.setAttribute("x1", G.sx(x));
    cross.setAttribute("x2", G.sx(x));
    cross.setAttribute("visibility", "visible");
    tip.replaceChildren();
    const head = document.createElement("div");
    head.className = "head";
    head.textContent = `${o.xLabel}: ${fmt.xTip()(x)}`;
    tip.appendChild(head);
    const spoken = [];
    for (const s of series) {
      if (s.tip === false) continue;
      const ds = valuesAt(s, x);
      if (!ds.length) continue;
      const row = document.createElement("div");
      row.className = "row";
      const key = document.createElement("i");
      key.className = s.kind === "line" ? "linekey" + (s.dashed ? " dashed" : "") : "dotkey";
      if (s.kind === "line") key.style.borderTopColor = `var(${s.color})`;
      else if (s.kind === "live") { key.style.background = "transparent"; key.style.border = `2px solid var(${s.color})`; }
      else key.style.background = `var(${s.color})`;
      const b = document.createElement("b");
      b.textContent = textAll(s, ds);
      const sp = document.createElement("span");
      sp.textContent = s.name;
      row.append(key, b, sp);
      tip.appendChild(row);
      spoken.push(`${s.name} ${b.textContent}`);
    }
    tip.style.display = "block";
    tipOn = true;
    const cw = frame.clientWidth, w = tip.offsetWidth;
    const at = (G.sx(x) / G.W) * cw;
    let left = at + 12;
    if (left + w > cw - 4) left = at - 12 - w;             // on the other side of the cursor
    tip.style.left = Math.max(0, Math.min(left, cw - w - 4)) + "px";
    tip.style.top = "8px";
    if (say) live.textContent = `${o.xLabel} ${fmt.xTip()(x)}: ${spoken.join("; ") || "no value"}`;
  }

  function hide() {
    tip.style.display = "none";
    cross.setAttribute("visibility", "hidden");
    tipOn = false;
  }

  // ------------------------------------------------------------------ zoom
  const zoomed = () => !!(baseX && xDomain && (xDomain[0] !== baseX[0] || xDomain[1] !== baseX[1]));

  function zoomTo(a, b, say) {
    if (!baseX) return;
    a = Math.max(a, baseX[0]);
    b = Math.min(b, baseX[1]);
    if (!(b > a)) return;
    if (b - a >= (baseX[1] - baseX[0]) * (1 - 1e-9)) return resetZoom(say);
    xDomain = [a, b];
    if (o.zoomFitY !== false) yDomain = fitY(a, b);
    reset.hidden = false;
    render();
    if (say) live.textContent = `Zoomed in: ${o.xLabel} from ${fmt.x()(a)} to ${fmt.x()(b)}.`;
  }

  function resetZoom(say) {
    const was = zoomed();
    xDomain = baseX;
    yDomain = baseY;
    reset.hidden = true;
    cancelAnchor();
    render();
    if (say && was) live.textContent = "Zoom reset.";
  }

  // halve or double the range of x around the cursor (or the middle)
  function zoomBy(f) {
    if (!G || !baseX) return;
    const c = tipOn && cursor >= 0 ? G.xs[cursor] : (G.x0 + G.x1) / 2;
    const full = baseX[1] - baseX[0];
    const span = Math.max(Math.min((G.x1 - G.x0) * f, full), full / 1000);
    let a = c - span / 2, b = c + span / 2;
    if (a < baseX[0]) { b += baseX[0] - a; a = baseX[0]; }
    if (b > baseX[1]) { a -= b - baseX[1]; b = baseX[1]; }
    zoomTo(a, b, true);
  }

  function cancelAnchor() {
    anchor = null;
    anchorLine.setAttribute("visibility", "hidden");
    band.setAttribute("visibility", "hidden");
    hint.textContent = "";
  }

  function showBand(a, b) {
    band.setAttribute("x", Math.min(a, b));
    band.setAttribute("width", Math.abs(b - a));
    band.setAttribute("visibility", "visible");
  }

  reset.addEventListener("click", () => resetZoom(true));

  // ------------------------------------------------------------------ pointer
  const px = (e) => { const r = svg.getBoundingClientRect(); return ((e.clientX - r.left) / r.width) * G.W; };
  const clampPx = (v) => Math.min(G.m.l + G.pw, Math.max(G.m.l, v));

  hit.addEventListener("pointerdown", (e) => {
    if (!G) return;
    lastPointer = performance.now();
    show(px(e));
    if (!o.zoom || e.button !== 0) return;
    drag = clampPx(px(e));
    hit.setPointerCapture(e.pointerId);
  });
  hit.addEventListener("pointermove", (e) => {
    if (!G) return;
    const p = px(e);
    if (drag != null && Math.abs(clampPx(p) - drag) >= 8) showBand(drag, clampPx(p));
    else if (anchor != null) showBand(G.sx(anchor), clampPx(p));
    show(p);
  });
  hit.addEventListener("pointerup", (e) => {
    if (drag == null || !G) return;
    const p = clampPx(px(e)), start = drag;
    drag = null;
    band.setAttribute("visibility", "hidden");
    if (Math.abs(p - start) >= 8) {                        // a drag: zoom on what it covered
      cancelAnchor();
      zoomTo(toX(Math.min(start, p)), toX(Math.max(start, p)), false);
    } else if (e.pointerType !== "touch") {                // a click: the first or the second end of the range
      if (anchor == null) {
        anchor = toX(p);
        anchorLine.setAttribute("x1", G.sx(anchor));
        anchorLine.setAttribute("x2", G.sx(anchor));
        anchorLine.setAttribute("visibility", "visible");
        hint.textContent = "Click again to zoom between the two points; Esc cancels.";
      } else {
        const a = anchor, b = toX(p);
        cancelAnchor();
        if (Math.abs(G.sx(a) - p) >= 8) zoomTo(Math.min(a, b), Math.max(a, b), false);
      }
    }
  });
  hit.addEventListener("pointerup", () => {              // onPick: a click on a chart without zoom picks an x
    if (o.zoom || !o.onPick || !G || cursor < 0) return;
    o.onPick(G.xs[cursor]);
  });
  hit.addEventListener("pointercancel", () => { drag = null; band.setAttribute("visibility", "hidden"); });
  hit.addEventListener("pointerleave", () => {
    if (drag != null) return;
    if (anchor == null) band.setAttribute("visibility", "hidden");
    if (!frame.matches(":focus-visible")) hide();          // the keyboard cursor stays until blur
  });

  // ------------------------------------------------------------------ keyboard
  frame.addEventListener("focus", () => {
    if (!G || !G.xs.length || performance.now() - lastPointer < 400) return;
    showAt(cursor >= 0 && cursor < G.xs.length ? cursor : nearest(G.xs, (G.x0 + G.x1) / 2), false);
  });
  frame.addEventListener("blur", () => { hide(); if (anchor != null) cancelAnchor(); });
  frame.addEventListener("keydown", (e) => {
    if (!G || e.altKey || e.ctrlKey || e.metaKey) return;
    const n = G.xs.length;
    const k = cursor >= 0 && cursor < n ? cursor : nearest(G.xs, (G.x0 + G.x1) / 2);
    let to = null;
    switch (e.key) {
      case "ArrowRight": to = Math.min(n - 1, tipOn ? k + 1 : k); break;
      case "ArrowLeft": to = Math.max(0, tipOn ? k - 1 : k); break;
      case "Home": to = 0; break;
      case "End": to = n - 1; break;
      case "PageUp": to = Math.min(n - 1, k + Math.max(1, Math.round(n / 10))); break;
      case "PageDown": to = Math.max(0, k - Math.max(1, Math.round(n / 10))); break;
      case "+": case "=": if (!o.zoom) return; zoomBy(0.5); break;
      case "-": case "_": case "−": if (!o.zoom) return; zoomBy(2); break;
      case "0": if (!o.zoom) return; resetZoom(true); break;
      case "Enter": if (!o.onPick || !tipOn) return; o.onPick(G.xs[k]); break;
      case "Escape":
        if (anchor != null) cancelAnchor();
        else if (o.zoom && zoomed()) resetZoom(true);
        else if (tipOn) hide();
        else return;
        break;
      default: return;
    }
    e.preventDefault();
    if (to != null && n) showAt(to, true);
  });

  // ------------------------------------------------------------------ legend and table
  function renderLegend() {
    legend.replaceChildren();
    for (const s of series) {
      if (s.legend === false) continue;
      const li = document.createElement("li");
      const key = document.createElement("i");
      if (s.kind === "line") {
        key.className = "linekey" + (s.dashed ? " dashed" : "");
        key.style.borderTopColor = `var(${s.color})`;
      } else {
        key.className = "dotkey";
        key.style.background = s.kind === "live" ? "transparent" : `var(${s.color})`;
        if (s.kind === "live") key.style.border = `2px solid var(${s.color})`;
      }
      const t = document.createElement("span");
      t.textContent = s.name;
      li.append(key, t);
      legend.appendChild(li);
    }
  }

  // rows on the x of the points (the lines read there); on every x if the chart has only lines
  function tableShape() {
    const cols = series.filter((s) => s.table !== false);
    const pts = cols.filter((s) => s.kind !== "line" && idx(s).sorted.length);
    const from = pts.length ? pts : cols;
    const xs = [...new Set(from.flatMap((s) => idx(s).sorted.map((d) => d.x)))].sort((a, b) => a - b);
    return { cols, xs };
  }

  let shapeKey = "";
  function renderTable() {
    const { cols, xs } = tableShape();
    tableRows = xs.length;
    const key = cols.map((s) => s.name).join("\u0001") + "\u0002" + xs.join(",");
    const cells = xs.map((x) => [fmt.xTip()(x), ...cols.map((s) => { const ds = valuesAt(s, x); return ds.length ? textAll(s, ds) : ""; })]);
    const tbl = tableBox.querySelector("table");
    if (tbl && key === shapeKey) {                         // the same rows and columns: change the text only
      const rows = tbl.tBodies[0].rows;
      cells.forEach((r, i) => r.forEach((v, j) => { const c = rows[i].cells[j]; if (c.textContent !== v) c.textContent = v; }));
      tbl.caption.textContent = o.title || `${o.yLabel} against ${o.xLabel}`;
      return;
    }
    shapeKey = key;
    const t = document.createElement("table");
    const cap = t.createCaption();
    cap.className = "sr-only";
    cap.textContent = o.title || `${o.yLabel} against ${o.xLabel}`;
    const hr = t.createTHead().insertRow();
    for (const name of [o.xLabel, ...cols.map((s) => s.name)]) {
      const th = document.createElement("th");
      th.scope = "col";
      th.textContent = name;
      hr.appendChild(th);
    }
    const body = t.createTBody();
    for (const r of cells) {
      const tr = body.insertRow();
      const th = document.createElement("th");
      th.scope = "row";
      th.textContent = r[0];
      tr.appendChild(th);
      for (const v of r.slice(1)) tr.insertCell().textContent = v;
    }
    tableBox.replaceChildren(t);
  }

  // The table is written when it is opened, then again at most every 2 s while open, never while the keyboard
  // focus or the pointer is inside it (a reader would lose its place); it catches up when they leave.
  let tableAt = -Infinity, tableTimer = 0, tableDirty = true, tableRows = 0;
  function refreshTable(now) {
    if (!o.showTable || !table.open) { tableDirty = true; return; }
    const busy = tableBox.contains(document.activeElement) || tableBox.matches(":hover");
    if (!now && busy) { tableDirty = true; return; }
    const wait = tableAt + 2000 - performance.now();
    if (!now && wait > 0 && tableRows > 0) {             // an empty table fills at once
      tableDirty = true;
      if (!tableTimer) tableTimer = setTimeout(() => { tableTimer = 0; if (tableDirty) refreshTable(); }, wait);
      return;
    }
    tableDirty = false;
    tableAt = performance.now();
    renderTable();
  }
  table.addEventListener("toggle", () => { if (table.open) refreshTable(true); });
  tableBox.addEventListener("focusout", (e) => { if (tableDirty && !tableBox.contains(e.relatedTarget)) refreshTable(); });
  tableBox.addEventListener("pointerleave", () => { if (tableDirty) refreshTable(); });

  // ------------------------------------------------------------------ life
  const ro = new ResizeObserver(() => render());
  ro.observe(root);

  const api = {
    // new data; domains: { xDomain, yDomain } replace the full ranges (a new xDomain resets the zoom)
    update(newSeries, domains = {}) {
      series = newSeries || [];
      index = new WeakMap();                               // the lookups are rebuilt from the new data
      if (domains.xDomain) { baseX = xDomain = domains.xDomain; reset.hidden = true; cancelAnchor(); }
      if (domains.yDomain) baseY = yDomain = domains.yDomain;
      if (domains.xDomain && !domains.yDomain) yDomain = baseY;
      render();
      renderLegend();
      refreshTable(false);
    },
    // change options of the same chart; xDomain or yDomain reset the zoom
    setOptions(changes = {}) {
      Object.assign(o, changes);
      if ("log" in changes || "yDomain" in changes) index = new WeakMap();
      if (changes.xDomain) { baseX = xDomain = changes.xDomain; reset.hidden = true; cancelAnchor(); }
      if (changes.yDomain) { baseY = changes.yDomain; yDomain = zoomed() && o.zoomFitY !== false ? fitY(...xDomain) : baseY; }
      if ("zoom" in changes) {
        if (o.zoom) root.insertBefore(bar, frame); else { bar.remove(); resetZoom(false); }
        hit.style.touchAction = o.zoom ? "pan-y" : "";
      }
      if ("showLegend" in changes || "showTable" in changes) placeExtras();
      label();
      shapeKey = "";
      render();
      renderLegend();
      refreshTable(false);
    },
    redraw: render,
    resetZoom: () => resetZoom(false),
    destroy() {
      ro.disconnect();
      clearTimeout(tableTimer);
      if (root._chart === api) root._chart = null;
    },
    get table() { return table; },
  };
  root._chart = api;
  return api;
}
