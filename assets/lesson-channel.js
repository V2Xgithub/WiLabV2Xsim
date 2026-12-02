// Lesson 1, "Sharing the channel": the steps, the lab (grid, table of results, the collision inspector) and the curve.
import { ColocatedMac, blindPrr, CELL } from "./mac.js";
import { drawGrid, cellAt } from "./grid.js";
import { lineChart } from "./chart.js";
import { loadInto, fmt, num, pct, pm, announce, plural } from "./site.js";
import { createLesson, slider, watchVisible } from "./lesson.js";

const S = 100;
const N_MAX = { 1: 70, 2: 140, 5: 350 };
// The seed of the lab. Chosen for values close to the long run at every step after the rebuild (checked with the
// MAC of mac.js: collisions 1.9% at step 4, where seeds give 1.4 to 2.5% in the long run; half duplex 0.8% / 1.0%
// at step 6).
const SEED = 51;
const PRBS = { 1: 50, 2: 25, 5: 10 };          // technology.sl_subchannel_size for F subchannels (SPS_SUBCHANNEL_PRBS)

// The legend's marks, for the step texts (the same drawings as the legend under the grid).
const SW = {
  tx: `<svg class="swatch" viewBox="0 0 12 12" aria-hidden="true"><rect width="12" height="12" rx="3" fill="var(--cell-tx)"/></svg>`,
  own: `<svg class="swatch" viewBox="0 0 12 12" aria-hidden="true"><rect width="12" height="12" rx="3" fill="var(--cell-own)"/><rect x="4.75" y="4.75" width="2.5" height="2.5" fill="var(--surface-1)"/></svg>`,
  col: `<svg class="swatch" viewBox="0 0 12 12" aria-hidden="true"><rect width="12" height="12" rx="3" fill="var(--cell-collision)"/><path d="M1.5 10.5L10.5 1.5" stroke="var(--surface-1)" stroke-width="1.4"/></svg>`,
};

// --------------------------------------------------------------------------- the reservation figure (step 4)

const P = (k) => 96 + (k - 1) * 56;            // the centre of period k
function cellSvg(k, y, kind) {
  const x = P(k) - 17;
  const fill = { own: "--cell-own", tx: "--cell-tx", col: "--cell-collision" }[kind];
  let s = `<rect x="${x}" y="${y}" width="34" height="22" rx="3" fill="var(${fill})"/>`;
  if (kind === "col") s += `<path d="M${x + 2} ${y + 20}L${x + 32} ${y + 2}" stroke="var(--surface-1)" stroke-width="2"/>`;
  return s;
}
const dot = (k, y) => `<rect x="${P(k) - 2.5}" y="${y + 8.5}" width="5" height="5" fill="var(--surface-1)"/>`;
const arc = (k, y, dashed) => `<path d="M${P(k) + 8} ${y}Q${P(k) + 28} ${y - 18} ${P(k + 1) - 9} ${y - 2}" fill="none" stroke="var(--text-secondary)" stroke-width="1.3"${dashed ? ` stroke-dasharray="3 3"` : ""} marker-end="url(#fig-arrow)"/>`;
const txt = (x, y, s, o = "") => `<text x="${x}" y="${y}" ${o}>${s}</text>`;

function reservationFigure() {
  const X = 54, Y = 152;                       // the tops of the two lanes
  let g = "";
  for (let k = 1; k <= 10; k++) g += txt(P(k), 218, k, `text-anchor="middle" class="fig-muted"`);
  // vehicle 1 on X: counter 3, 2, 1; each SCI announces the next period, the last one nothing
  [3, 2, 1].forEach((c, j) => { g += cellSvg(j + 1, X, "own") + dot(j + 1, X) + txt(P(j + 1), X - 8, c, `text-anchor="middle"`); });
  g += arc(1, X - 2) + arc(2, X - 2);
  g += txt(P(1) - 17, 16, "SCI: “this resource again in the next period”", `class="fig-muted"`);
  g += txt(P(3) + 6, X + 38, "no SCI", `text-anchor="end" class="fig-muted"`);
  // the fork at counter 1: keep (dashed, a new counter) or reselect
  g += `<path d="M${P(3) + 18} ${X + 11}H${P(4) - 18}" stroke="var(--text-muted)" stroke-width="1.3" stroke-dasharray="3 3"/>`;
  for (const k of [4, 5]) g += `<rect x="${P(k) - 17}" y="${X}" width="34" height="22" rx="3" fill="none" stroke="var(--text-muted)" stroke-width="1.3" stroke-dasharray="3 3"/>`;
  g += txt(P(4) - 17, X - 8, "keep it, with P<tspan baseline-shift=\"sub\" font-size=\"9\">keep</tspan>: a new counter", `class="fig-muted"`);
  g += `<path d="M${P(3) + 12} ${X + 23}C${P(3) + 14} ${X + 80} ${P(4) - 44} ${Y + 11} ${P(4) - 21} ${Y + 11}" fill="none" stroke="var(--text-secondary)" stroke-width="1.3" marker-end="url(#fig-arrow)"/>`;
  g += txt(P(3) + 4, X + 70, "or reselect:", `text-anchor="end" class="fig-muted"`);
  g += txt(P(3) + 4, X + 84, "resource Y", `text-anchor="end" class="fig-muted"`);
  // on Y: vehicle 1 (counter 6) and vehicle B (a fresh counter, 5) collide for five periods, then vehicle 1 is alone
  [6, 5, 4, 3, 2, 1].forEach((c, j) => {
    const k = j + 4;
    g += cellSvg(k, Y, k <= 8 ? "col" : "own") + dot(k, Y) + txt(P(k), Y - 8, c, `text-anchor="middle"`);
  });
  [5, 4, 3, 2, 1].forEach((c, j) => { g += txt(P(j + 4), Y + 38, j ? c : `B: ${c}`, `text-anchor="middle" class="fig-muted"`); });
  for (const k of [4, 5, 6, 7, 8]) g += arc(k, Y - 2, true);
  const nx = P(6) - 14;
  g += txt(nx, Y - 56, "B picked Y while vehicle 1’s choice", `class="fig-muted"`);
  g += txt(nx, Y - 42, "was pending: no SCI had announced it.", `class="fig-muted"`);
  g += txt(nx, Y - 28, "Their SCIs collide too (dashed).", `class="fig-muted"`);
  g += txt(636, Y + 38, "B’s counter ends:", `text-anchor="end" class="fig-muted"`);
  g += txt(636, Y + 52, "the collision is over", `text-anchor="end" class="fig-muted"`);
  return `<figure class="res-figure">
    <div class="res-scroll"><svg viewBox="0 0 640 226" role="img" aria-labelledby="res-fig-title res-fig-desc">
      <title id="res-fig-title">The life of an SB-SPS reservation</title>
      <desc id="res-fig-desc">Time runs to the right, one column per period. Vehicle 1 uses resource X with its counter at
        3, 2, 1; each packet's SCI announces X for the next period, except the last. When the counter ends, vehicle 1
        either keeps X with the keep probability and draws a new counter, or reselects, here resource Y, with a counter
        of 6. Vehicle B picks Y at about the same time with a fresh counter of 5, while vehicle 1's choice is pending,
        so no SCI excludes it: the two collide for five periods, until B's counter ends; then vehicle 1 is alone on
        Y.</desc>
      <defs><marker id="fig-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L8 4L0 8z" fill="var(--text-secondary)"/></marker></defs>
      <text x="0" y="${X + 15}" class="fig-lane">resource X</text>
      <text x="0" y="${Y + 15}" class="fig-lane">resource Y</text>
      <text x="0" y="218" class="fig-muted">period</text>
      ${g}
    </svg></div>
    <figcaption>One reservation of vehicle&nbsp;1 (${SW.own} the cells with a dot), its counter above the cells and
      B’s below them. Each SCI announces the next period, except the last one. B picked Y, with a fresh counter, while
      vehicle&nbsp;1’s choice was still pending, so nothing excluded it: they collide (${SW.col}) until the first of
      the two counters ends, here B’s after five periods.</figcaption>
  </figure>`;
}

// --------------------------------------------------------------------------- the steps

const STEPS = [
  {
    title: "The grid",
    set: { scheduling: "ds", sensing: false, n: 20, subchannels: 1, pKeep: 0 },
    html: `<h3>The resource grid</h3>
      <p>The lab draws the channel as a grid. Each row is one period of 100&nbsp;ms, the newest at the bottom; each
      column is a 1&nbsp;ms slot. A row starts just after vehicle&nbsp;1 generates its packet, so it is vehicle&nbsp;1's
      <dfn data-term="selection-window">selection window</dfn>, and vehicle&nbsp;1 appears exactly once in it. The
      other vehicles generate at other moments, so a row does not always hold exactly one packet of each.</p>
      <p>${SW.tx}&nbsp;A packet that every other vehicle received. ${SW.col}&nbsp;Red, crossed by a stroke: a
      <dfn data-term="collision">collision</dfn>, a resource that two or more vehicles used in the same period. With
      equal powers neither packet can be decoded, by anyone. ${SW.own}&nbsp;The cells with a dot are vehicle&nbsp;1,
      so that you can follow one of them; a red cell with a dot is vehicle&nbsp;1 in a collision.</p>
      <p>The table under the controls gives the <dfn data-term="prr">packet reception ratio</dfn> (PRR) measured in
      the lab, the share of packets that reach another vehicle, next to the closed form.</p>
      <p class="note"><b>Note.</b> A vehicle also misses every packet sent in the slot where it transmits itself:
      radios cannot transmit and receive at once (half duplex). With one subchannel this is the same event as a
      collision; with more subchannels it is not, as <a href="#step-6">step&nbsp;6</a> shows.</p>`,
  },
  {
    title: "SB-DS",
    set: { scheduling: "ds", sensing: false, n: 20, subchannels: 1, pKeep: 0 },
    html: `<h3>SB-DS: a fresh resource for every packet</h3>
      <p>With dynamic scheduling a vehicle picks a new resource for every packet, at random among the slots of the
      next 99&nbsp;ms. Vehicle&nbsp;1's dot jumps from column to column, and collisions are scattered: they never
      repeat on purpose.</p>
      <p>SB-DS vehicles sense too, but here nobody announces a future resource (each packet is sent once, on a fresh
      choice), so there is nothing to exclude: that is why Sensing is greyed out.</p>
      <p>Every choice is uniform and independent of the others, so the probability that a packet of one vehicle
      reaches another has a closed form:</p>
      <p class="formula">PRR = (1 − 1/S) · (1 − 1/M)<sup>N−2</sup></p>
      <p class="live-line" data-live="formula"></p>
      <p>The first factor is half duplex (the receiver must not transmit in the sender's slot), the second that none
      of the other N&nbsp;−&nbsp;2 vehicles chose the sender's resource. With 20 vehicles and one subchannel it gives
      0.826.</p>
      <p>Each further vehicle multiplies the PRR by 1&nbsp;−&nbsp;1/M&nbsp;=&nbsp;0.99: with 40 vehicles it falls to
      0.826&nbsp;×&nbsp;0.99<sup>20</sup>&nbsp;≈&nbsp;0.68. <button type="button" class="act" data-set='{"n":40}'
      data-flash="#row-prr,#row-theory">Set 40 vehicles</button></p>`,
  },
  {
    title: "SB-SPS",
    set: { scheduling: "sps", sensing: false, n: 20, subchannels: 1, pKeep: 0 },
    html: `<h3>SB-SPS: keep the resource</h3>
      <p>With semi-persistent scheduling a vehicle keeps its resource for several periods: it draws a
      <dfn data-term="reselection-counter">reselection counter</dfn> between 5 and 15, uses the same resource for
      that many packets, then picks a new one (TS&nbsp;38.321;
      <a href="reselection-counter.html">The reselection counter, packet by packet</a>). Vehicle&nbsp;1's dot now stays in one column for a
      while: a vertical streak.</p>
      <p>Sensing is still off: vehicles pick at random, as in SB-DS, but they keep what they picked. Look at the red
      cells: a collision repeats, period after period, until the first of the two vehicles reaches the end of its
      counter. The row <i>Collision repeats</i> of the table counts how often a collided packet followed a collided
      one.</p>
      <p>Without sensing SB-SPS loses the same share of packets as SB-DS: in every period each vehicle's resource is
      still uniform and independent of the others, so the closed form holds for any counter. What changes is the
      pattern. SB-DS loses packets independently: each extra loss in a row has probability 1&nbsp;−&nbsp;PRR, so long
      runs are rare. SB-SPS loses packets in runs: a collision lasts until the first of the two reservations ends,
      and the run goes on when the vehicle that reselects lands on another busy resource. The runs last about
      6 periods on average in this lab, and one in six lasts 10 or more; <a href="age-of-information.html">lesson&nbsp;3</a>
      shows why that matters. <button type="button" class="act" data-toggle="scheduling" data-values='["sps","ds"]'
      data-flash="#row-prr,#row-repeats">Switch SB-SPS / SB-DS</button></p>
      <p>Click or tap a red cell to follow that collision (or focus the grid and use the arrow keys): the lab pauses
      and names the two vehicles with their counters.</p>`,
  },
  {
    title: "Sensing",
    set: { scheduling: "sps", sensing: true, n: 20, subchannels: 1, pKeep: 0 },
    html: `<h3>Sensing: avoid what the others announced</h3>
      <p>Every packet carries a control message, the <dfn data-term="sci">SCI</dfn>, which announces that its
      resource will be used again in the next period: a <dfn data-term="reservation">reservation</dfn>. A vehicle that
      must pick a new resource first senses: it excludes the resources announced in the SCIs of its
      <dfn data-term="sensing-window">sensing window</dfn> (1100&nbsp;ms by default; with one packet every
      100&nbsp;ms, only the last 100&nbsp;ms matter here) and picks among the rest.</p>
      <p>With 20 vehicles the collision probability falls from about 17% to about 2%, and most red streaks
      disappear. <button type="button" class="act" data-toggle="sensing" data-values="[true,false]"
      data-flash="#row-collision">Sensing: on / off</button></p>
      <p>Sensing cannot see two kinds of collision. <i>Pending</i> reservations: a vehicle has just chosen its new
      resource and has not used it yet, so nobody has heard an SCI for it (vehicle&nbsp;B in the figure).
      <i>Collided</i> resources: two packets on the same resource destroy their SCIs too, so the resource looks free
      and can attract a third vehicle. The last packet of a reservation announces nothing either, but on purpose: its
      resource is about to be free.</p>
      <p>The few collisions left tend to last longer: they are mostly two vehicles that chose at about the same
      time, so both start with a fresh counter.</p>
      ${reservationFigure()}`,
  },
  {
    title: "Keep",
    set: { scheduling: "sps", sensing: true, n: 40, subchannels: 1, pKeep: 0.8 },
    html: `<h3>Keep it longer: the keep probability</h3>
      <p>When the counter runs out, the vehicle keeps the same resource with probability
      <dfn data-term="p-keep">P<sub>keep</sub></dfn> and draws a new counter: the dashed branch of the figure in
      <a href="#step-4">step&nbsp;4</a>. With P<sub>keep</sub>&nbsp;=&nbsp;0.8 a reservation lasts on average
      10&nbsp;/&nbsp;(1&nbsp;−&nbsp;0.8) = 50 periods instead of 10. The streaks get much longer.</p>
      <p>Collisions become rarer, because vehicles reselect five times less often and most collisions start at a
      reselection, but longer, because a collision lasts until one of the two reservations ends. Compare the rows
      <i>Collision probability</i> and <i>Collision repeats</i>: <button type="button" class="act" data-toggle="pKeep"
      data-values="[0.8,0]" data-flash="#row-collision,#row-repeats">P<sub>keep</sub>: 0.8 / 0</button></p>`,
  },
  {
    title: "Subchannels",
    set: { scheduling: "sps", sensing: true, n: 100, subchannels: 5, pKeep: 0 },
    html: `<h3>More subchannels: half duplex on its own</h3>
      <p>With F&nbsp;=&nbsp;5 subchannels a slot holds five packets, one per band of the row. Two packets in the same
      slot on different subchannels do not collide, but a vehicle that transmits in a slot still misses the other
      packets of that slot.</p>
      <p>Without sensing this happens with probability 1/S&nbsp;=&nbsp;1%. With sensing a little less, about
      (F&nbsp;−&nbsp;1)/(M&nbsp;−&nbsp;1)&nbsp;=&nbsp;0.8%: sensing excludes the sender's resource but not its slot, so
      the receiver lands in that slot a little less often than at random.</p>
      <p>The row <i>Lost to half duplex</i> of the table counts these receptions. Switch sensing and watch it go from
      about 0.8% to 1.0%: <button type="button" class="act" data-toggle="sensing" data-values="[true,false]"
      data-flash="#row-hd">Sensing: on / off</button></p>`,
  },
  {
    title: "The curve",
    set: null,
    html: `<h3>The whole curve</h3>
      <p>Below the grid, the PRR against the number of vehicles for the subchannels and keep probability of the lab.
      The line is the closed form, exact for SB-DS and for SB-SPS without sensing<span data-model hidden>; the dashed
      line is a model of SB-SPS with sensing, which adds the pending and collided reservations of
      <a href="#step-4">step&nbsp;4</a></span>. The dots are the simulator, with 95%
      <dfn data-term="confidence-interval">confidence intervals</dfn>; the ring is what your browser is measuring
      now.</p>
      <p data-model hidden><span data-model-error></span></p>
      <p>Set <button type="button" class="act" data-set='{"subchannels":1}'>1 subchannel</button> or
      <button type="button" class="act" data-set='{"subchannels":5}'>5 subchannels</button>, and
      <button type="button" class="act" data-set='{"scheduling":"sps","pKeep":0}'>P<sub>keep</sub> 0</button> or
      <button type="button" class="act" data-set='{"scheduling":"sps","pKeep":0.8}'>P<sub>keep</sub> 0.8</button>.</p>
      <p><a href="#load" data-scroll>Go to the curve ↓</a></p>`,
  },
];

// --------------------------------------------------------------------------- the wrap-up

const RECAP = [
  `A resource is one subchannel of one slot: a period of S&nbsp;=&nbsp;100 slots with F subchannels has
   M&nbsp;=&nbsp;S·F resources, 100 to 500 in the lab.`,
  `Without sensing, SB-DS and SB-SPS lose the same share of packets:
   PRR&nbsp;=&nbsp;(1&nbsp;−&nbsp;1/S)&nbsp;·&nbsp;(1&nbsp;−&nbsp;1/M)<sup>N−2</sup>, 0.826 with 20 vehicles and one
   subchannel. SB-DS loses them independently; SB-SPS in runs of about 6 periods on average here: a collision lasts
   until the first of the two reservations ends, and the run goes on when the vehicle that reselects lands on
   another busy resource.`,
  `Sensing excludes the reservations announced in the SCIs of the sensing window: with 20 vehicles the collisions fall from
   about 17% to about 2%. It cannot see pending reservations, nor resources whose SCIs collided.`,
  `P<sub>keep</sub>&nbsp;=&nbsp;0.8 makes reservations last 50 periods instead of 10: collisions become rarer but
   longer. More subchannels leave half duplex on its own: about 1% of the receptions without sensing, 0.8% with it.`,
];

// --------------------------------------------------------------------------- the lab

const state = { scheduling: "ds", sensing: false, n: 20, subchannels: 1, pKeep: 0 };
let mac, playing = true, data = null, dataFailed = false, chart = null;
let sel = null;                                 // the collision being inspected
let until = null;                               // 'Play until it ends': { idx, pair }

const $ = (id) => document.getElementById(id);
const canvas = $("grid");
const nSlider = slider($("n"), (v) => `${v} vehicles`, (v) => String(v));
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

// Reservations of SB-SPS last 10 / (1 − P_keep) periods on average, and their losses are correlated over that
// time: the lab measures 20 of them after a warm-up of one (150 periods at least), in 10 batches of at least two,
// before it shows a standard error. SB-DS periods are independent.
function plan(s) {
  const life = s.scheduling === "ds" ? 0 : Math.round(10 / (1 - s.pKeep));
  return { warmup: 20 + life, measure: Math.max(150, 20 * life), minBatch: Math.max(1, 2 * life) };
}

function newMac() {
  const p = plan(state);
  mac = new ColocatedMac({ n: state.n, subchannels: state.subchannels, scheduling: state.scheduling,
                           sensing: state.sensing, pKeep: state.pKeep, seed: SEED, warmup: p.warmup, history: 40,
                           rowOrigin: "window", rowDetail: true, trackSeries: true });
  mac.runPeriods(p.warmup + p.measure);
}

const DS_NOTE = "SB-DS vehicles sense too, but here nobody announces a future resource (each packet is sent once, " +
  "on a fresh choice), so there is nothing to exclude, and nothing to keep.";
function syncControls() {
  const ds = state.scheduling === "ds";
  document.querySelectorAll(".lab-side .segmented").forEach((seg) => {
    const key = seg.dataset.key;
    const off = ds && (key === "sensing" || key === "pKeep");
    seg.querySelectorAll("button").forEach((b) => {
      b.setAttribute("aria-pressed", String(String(state[key]) === b.dataset.value));
      b.disabled = off;
      if (off) b.title = DS_NOTE; else b.removeAttribute("title");
    });
    if (key === "sensing" || key === "pKeep") {
      if (off) seg.setAttribute("aria-describedby", "ds-note"); else seg.removeAttribute("aria-describedby");
    }
  });
  $("ds-note").hidden = !ds;
  $("n").max = N_MAX[state.subchannels];
  nSlider.set(state.n);
}

function apply(changes) {
  Object.assign(state, changes);
  if (state.scheduling === "ds") Object.assign(state, { sensing: false, pKeep: 0 });
  state.n = Math.min(state.n, N_MAX[state.subchannels]);
  syncControls();
  newMac();
  closeInspector(false);
  draw();
  buildRows();
  renderStatus();
  renderCurve();
  renderLive();
}

// The step sets in a sentence, for the line above the controls and the announcements of the chips.
function describe(s) {
  const scheduling = s.scheduling === "ds" ? "SB-DS"
    : `SB-SPS ${s.sensing ? "with" : "without"} sensing, keep probability ${s.pKeep}`;
  return `${s.n} vehicles, ${plural(s.subchannels, "subchannel")}, ${scheduling}`;
}

// Fewer rows on short desktop screens, so that the grid and the step text fit together more often.
function rowsFor() {
  const rows = state.subchannels === 1 ? 26 : state.subchannels === 2 ? 20 : 10;
  return innerHeight < 900 && innerWidth > 980 ? Math.round(rows * 0.7) : rows;
}

function draw() {
  if (!mac) return;
  // while 'Play until it ends' runs, the outline reaches the newest row
  drawGrid(canvas, mac, { rows: rowsFor(), highlight: sel ? { idx: sel.idx, from: sel.from, to: until ? Infinity : sel.to } : null });
}

// --------------------------------------------------------------------------- the table of results

const withModel = () => !!data && data.meta.model_included !== false && data.curves.some((c) => c.model);

function curveFor(f, pKeep) {
  return data && data.curves.find((c) => c.subchannels === f && Math.abs(c.p_keep - pKeep) < 1e-9);
}

function interp(xs, ys, x) {
  if (!xs || !ys) return NaN;
  if (x <= xs[0]) return ys[0];
  for (let i = 1; i < xs.length; i++) {
    if (x <= xs[i]) return ys[i - 1] + (ys[i] - ys[i - 1]) * (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
  }
  return ys[ys.length - 1];
}

function theory() {
  if (state.scheduling === "sps" && state.sensing) {
    if (data && !withModel()) return { value: NaN, kind: "no closed form with sensing" };
    const c = curveFor(state.subchannels, state.pKeep);
    return { value: c && c.model ? interp(c.n, c.model, state.n) : NaN, kind: "model of SB-SPS with sensing" };
  }
  return { value: blindPrr(state.n, S, state.subchannels), kind: "closed form, exact" };
}

const seconds = (slots) => { const s = slots / 1000; return `${s < 10 ? num(s, 1) : num(s, 0)} s`; };

// The results of the lab, a table under the controls: [row id, label]. The rows are built when the lab is rebuilt
// and updated in place, so that the outline of a chip's flash (#row-…) stays on its row.
const rows = {};
function buildRows() {
  const list = [
    ["prr", "PRR, measured"], ["theory", "PRR, closed form"], ["collision", "Collision probability"],
    ["repeats", "Collision repeats"], ["run", "Mean run of collisions"],
  ];
  if (state.subchannels > 1) list.push(["hd", "Lost to half duplex"]);
  const els = list.map(([id, k]) => {
    const tr = document.createElement("tr");
    tr.id = `row-${id}`;
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = k;
    const td = document.createElement("td");
    td.textContent = "–";
    tr.append(th, td);
    rows[id] = { k: th, v: td };
    return tr;
  });
  for (const k of Object.keys(rows)) if (!list.some(([id]) => id === k)) delete rows[k];
  $("stats").replaceChildren(...els);
  renderStats();
}

function renderStats() {
  if (!mac || !rows.prr) return;
  const set = (id, v) => { if (rows[id]) rows[id].v.textContent = v; };
  const time = `${seconds(mac.measuredSlots)} of simulated time`;
  let note;
  if (mac.stats.tx < 500) {
    set("prr", "…");
    note = `Measuring: ${plural(mac.stats.tx, "packet")} so far, over ${time}.`;
  } else {
    // the value and its standard error as pm() writes them ("0.671 ± 0.009")
    const se = mac.prrSe(10, plan(state).minBatch);
    set("prr", Number.isFinite(se) ? pm(mac.prr(), se) : fmt(mac.prr()));
    note = `Measured over ${time}${Number.isFinite(se) ? "; ± one standard error" : ""}.`;
  }
  const th = theory();
  rows.theory.k.textContent = th.kind === "model of SB-SPS with sensing" ? "PRR, model with sensing" : "PRR, closed form";
  set("theory", th.kind === "no closed form with sensing" ? "none with sensing" : fmt(th.value));
  set("collision", Number.isFinite(mac.pCollision()) ? pct(mac.pCollision(), 1) : "–");
  set("repeats", Number.isFinite(mac.pRepeat()) ? pct(mac.pRepeat(), 0) : "–");
  const run = mac.meanRun();
  set("run", Number.isFinite(run) ? `${num(run, 1)} periods` : "–");
  set("hd", Number.isFinite(mac.pHalfDuplex()) ? pct(mac.pHalfDuplex(), 1) : "–");
  $("stats-note").textContent = note;
}

// --------------------------------------------------------------------------- the status line and the inspector

const whoAt = (abs) => {
  if (!mac) return null;
  if (abs === mac.rowCount) return mac.who;
  const k = abs - (mac.rowCount - mac.rowWho.length);
  return k >= 0 && k < mac.rowWho.length ? mac.rowWho[k] : null;
};
const slotName = (idx) => `slot ${idx % S + 1}` + (state.subchannels > 1 ? ` on subchannel ${Math.floor(idx / S) + 1}` : "");
const vehicles = (ids) => {
  const names = ids.map((i) => i + 1);
  const list = names.length === 2 ? `${names[0]} and ${names[1]}`
    : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
  return `vehicles ${list}`;
};
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// One line on the last period, written on '+1 period', pause, a rebuild, never on every frame.
function statusText() {
  if (!mac || !mac.rowWho.length) return "";
  const who = mac.rowWho.at(-1), prev = mac.rowWho.at(-2);
  let packets = 0, own = -1, ownPrev = -1;
  const collided = [];
  for (const [idx, ids] of who) {
    packets += ids.length;
    if (ids.length > 1) collided.push(idx);
    if (ids.includes(0)) own = idx;
  }
  if (prev) for (const [idx, ids] of prev) if (ids.includes(0)) ownPrev = idx;
  collided.sort((a, b) => a % S - b % S || a - b);
  const more = collided.length > 4 ? ", …" : "";
  const coll = collided.length === 0 ? "no collision"
    : state.subchannels > 1 ? `${plural(collided.length, "collision")} (${collided.slice(0, 4).map(slotName).join(", ")}${more})`
      : `${plural(collided.length, "collision")} (slot${collided.length > 1 ? "s" : ""} ${collided.slice(0, 4).map((i) => i % S + 1).join(", ")}${more})`;
  let v1 = own < 0 ? "vehicle 1 silent" : `vehicle 1 in ${slotName(own)}`;
  if (own >= 0 && who.get(own).length > 1) v1 += ", in a collision";
  if (own >= 0 && state.scheduling === "sps" && ownPrev >= 0) v1 += own === ownPrev ? ", kept from the period before" : ", a new resource";
  return `Last period: ${plural(packets, "packet")}, ${coll}, ${v1}.`;
}

function renderStatus(say = false) {
  const el = $("grid-status");
  if (playing) {
    el.textContent = "Playing at 8 periods per second. Pause, or use +1 period, to read the last period here.";
    return;
  }
  const t = statusText();
  el.textContent = t;
  if (say && t) announce(t);
}

// The collided cells of the drawn rows, in reading order, for the arrow keys: { row, idx }.
function collisions() {
  const L = canvas._gridLayout;
  if (!mac || !L) return [];
  const out = [];
  for (let row = L.first; row <= L.newest; row++) {
    const r = row === mac.rowCount ? mac.row : mac.history[row - (mac.rowCount - mac.history.length)];
    if (!r) continue;
    for (let f = 0; f < state.subchannels; f++) {
      for (let c = 0; c < S; c++) if (r[f * S + c] >= CELL.COLLISION) out.push({ row, idx: f * S + c });
    }
  }
  return out;
}

// How many of `pair` used resource idx in row abs.
const together = (abs, idx, pair) => {
  const ids = whoAt(abs)?.get(idx);
  return ids ? ids.filter((i) => pair.includes(i)).length : 0;
};
const holds = (i, idx) => { const r = mac.nextResource(i); return !!r && r.idx === idx; };

function select(row, idx) {
  const ids = whoAt(row)?.get(idx);
  if (!ids || ids.length < 2) return;
  let from = row;
  while (together(from - 1, idx, ids) >= 2) from--;
  sel = { row, idx, pair: ids.slice(), from, to: row };
  trimSelection();
  if (playing) setPlaying(false, { say: false });
  draw();
  renderInspector(true);
}

function closeInspector(redraw = true) {
  if (!sel && !until) return;
  sel = null;
  until = null;
  $("inspect").hidden = true;
  if (redraw) draw();
}

function renderInspector(say) {
  const box = $("inspect"), text = $("inspect-text"), btn = $("inspect-play");
  if (!sel) { box.hidden = true; return; }
  trimSelection();
  const { idx, pair, from, to } = sel;
  const len = to - from + 1;
  const where = slotName(idx);
  let s;
  btn.hidden = true;
  if (state.scheduling === "ds") {
    s = `${cap(vehicles(pair))} collided in ${where}. With SB-DS each of them picks a new resource for its next packet, so the collision does not repeat.`;
  } else {
    const holding = pair.filter((i) => holds(i, idx));
    const ongoing = to >= mac.rowCount - 1 && holding.length >= 2;
    const counter = (i) => {
      const rc = mac.rc[i], k = mac.keep[i];
      if (!holds(i, idx)) return `vehicle ${i + 1} has picked a new resource`;
      if (rc <= 0) return `vehicle ${i + 1} keeps the resource with a new counter`;
      const then = k === 1 || (k === -1 && state.pKeep > 0) ? (k === 1 ? ", then keeps it" : `, then keeps it with probability ${state.pKeep}`) : "";
      return `vehicle ${i + 1}: ${plural(rc, "more packet")} on it${then}`;
    };
    if (ongoing) {
      const left = holding.map((i) => mac.rc[i]).filter((v) => v > 0).sort((a, b) => a - b);
      const ends = left.length >= holding.length - 1 ? left[holding.length - 2] : NaN;
      s = `${cap(vehicles(pair))} collide in ${where}: ${plural(len, "period")} in a row so far. ` +
        `${cap(pair.map(counter).join("; "))}. ` +
        (Number.isFinite(ends) ? `The collision ends with the first of these reservations, after ${plural(ends, "more period")}` +
          (state.pKeep > 0 ? " unless that vehicle keeps its resource." : ".") : "");
      btn.hidden = false;
    } else {
      // who left: in a later row, the vehicles missing from the resource; now, those that no longer hold it
      const after = to < mac.rowCount ? whoAt(to + 1)?.get(idx) || [] : null;
      const left = to >= mac.rowCount - 1 ? pair.filter((i) => !holds(i, idx)) : pair.filter((i) => !after.includes(i));
      s = `${cap(vehicles(pair))} collided in ${where} for ${plural(len, "period")} in a row.` +
        (left.length ? ` Then the reservation${left.length > 1 ? "s" : ""} of ${left.length === 1 ? `vehicle ${left[0] + 1}` : vehicles(left)} ended.` : "");
    }
  }
  text.textContent = s;
  box.hidden = false;
  if (say) announce(s);
}

// 'Play until it ends': play (or, with reduced motion, run at once) until fewer than two of the vehicles hold the
// resource.
function playUntil() {
  if (!sel) return;
  until = { idx: sel.idx, pair: sel.pair };
  if (reduce) {
    const stop = mac.t + 5000 * S;
    while (until && mac.t < stop) stepOnce();
    if (until) finishUntil();
    draw();
    renderStats();
    return;
  }
  setPlaying(true, { clear: false });
}

// One slot. While 'Play until it ends' runs, the lab stops as soon as fewer than two of the vehicles hold the
// resource (a reservation has sent its last packet), and every finished row updates the inspector.
function stepOnce() {
  const rows = mac.rowCount;
  mac.step();
  if (!until) return;
  if (until.pair.filter((i) => holds(i, until.idx)).length < 2) finishUntil();
  else if (mac.rowCount !== rows) renderInspector(false);
}

// The last row of the inspected streak: the rows from sel.from on where the vehicles share the resource.
function trimSelection() {
  if (!sel) return;
  let to = sel.from;
  while (to < mac.rowCount && together(to + 1, sel.idx, sel.pair) >= 2) to++;
  sel.to = to;
}

function finishUntil() {
  until = null;
  trimSelection();
  setPlaying(false, { say: false });
  draw();
  renderStats();
  renderInspector(true);
}

// Play or pause. Starting to play closes the inspector (unless 'Play until it ends' started it); pausing writes the
// status line and, with `say`, reads it out.
function setPlaying(on, { clear = true, say = true } = {}) {
  playing = on;
  $("play").textContent = playing ? "Pause" : "Play";
  if (playing && clear) closeInspector(false);
  renderStatus(!playing && say);
}

// --------------------------------------------------------------------------- text that follows the lab

// "N = 40, M = 100: 0.99 × 0.99^38 = 0.676" under the formula of step 2; the model's error in step 7; the Try link
// and the Python snippet of 'Reproduce'.
function renderLive() {
  const f = state.subchannels, m = S * f, n = state.n;
  for (const el of document.querySelectorAll("[data-live=formula]")) {
    const digits = m <= 100 ? 2 : 3;
    el.innerHTML = state.scheduling === "sps" && state.sensing
      ? "The lab has sensing on now: the closed form does not apply (step&nbsp;4)."
      : `With the lab now: N&nbsp;=&nbsp;${n}, M&nbsp;=&nbsp;${m}: ${num(1 - 1 / S, 2)} × ${num(1 - 1 / m, digits)}<sup>${n - 2}</sup> = ${fmt(blindPrr(n, S, f))}`;
  }
  const model = withModel();
  for (const el of document.querySelectorAll("[data-model]")) el.hidden = !model;
  const err = model ? modelError() : "";
  for (const el of document.querySelectorAll("[data-model-error]")) el.innerHTML = err;
  // the Try page, with the lab's point (sps_colocated_config with these values, 10 s)
  const sets = [`technology.scheduling=${state.scheduling === "ds" ? "sb_ds" : "sb_sps"}`, "technology.bandwidth_mhz=10",
    "technology.scs_khz=15", "technology.mcs=12", `technology.sl_subchannel_size=${PRBS[f]}`, "traffic.size.bytes=100",
    "simulation.warmup_s=2", `scenario.n_nodes=${n}`];
  if (state.scheduling === "sps") sets.push(`technology.sl_prob_resource_keep=${state.pKeep}`,
                                             `technology.sl_thres_rsrp_dbm=${state.sensing ? -110 : ".inf"}`);
  sets.push("simulation.duration_s=10");
  $("try-point").href = "../tools/try.html#" + ["preset=validation_aloha", ...sets.map((s) => "set=" + encodeURIComponent(s))].join("&");
  // the snippet
  const ds = state.scheduling === "ds";
  const args = `${n}, subchannels=${f}, sensing=${state.sensing ? "True" : "False"}` +
    (ds ? "" : `, p_keep=${num(state.pKeep, 1)}`) + ", seed=1, duration_s=40";
  $("repro-code").textContent = [
    "from wilabv2xsim.simulation import run",
    "from wilabv2xsim.validation.scenarios import sps_colocated_config",
    "",
    `cfg = sps_colocated_config(${args})`,
    ...(ds ? ['cfg["technology"]["scheduling"] = "sb_ds"   # a fresh resource for every packet'] : []),
    "r = run(cfg)",
    "print(r.metrics.prr_within(10))     # the PRR between co-located vehicles",
  ].join("\n");
  $("repro-note").textContent = `Matches the lab now: ${describe(state)}; one seed of 40 s.`;
}

// The error of the sensing model, from the points of the curve, as the validation page computes it: only the
// points where the simulator's loss probability 1 − PRR is known to within ±25% (half-width of its interval).
function modelError() {
  const rows = data.simulation.filter((p) => p.sensing && p.ci95 <= 0.25 * (1 - p.prr));
  const err = (p) => {
    const c = curveFor(p.subchannels, p.p_keep);
    const ref = Number.isFinite(p.model) ? p.model : c && c.model ? interp(c.n, c.model, p.n) : NaN;
    return (1 - ref) / (1 - p.prr) - 1;
  };
  const errs = (keep) => rows.filter(keep).map((p) => ({ p, e: err(p) })).filter((r) => Number.isFinite(r.e));
  const at0 = errs((p) => Math.abs(p.p_keep) < 1e-9), atK = errs((p) => p.p_keep > 0);
  if (!at0.length) return "";
  const pc = (v) => num(100 * Math.abs(v), 0);
  const range = (rs) => {
    const lo = Math.min(...rs.map((r) => r.e)), hi = Math.max(...rs.map((r) => r.e));
    return lo >= 0 ? `${pc(lo)} to ${pc(hi)}% above the simulator's`
      : hi <= 0 ? `${pc(hi)} to ${pc(lo)}% below the simulator's`
        : `from ${pc(lo)}% below to ${pc(hi)}% above the simulator's`;
  };
  const top = at0.reduce((a, r) => (Math.abs(r.e) > Math.abs(a.e) ? r : a));
  const all = data.simulation.filter((p) => p.sensing).length;
  return `The model is an approximation. Where the simulator's loss probability 1&nbsp;−&nbsp;PRR is known to within
    ±25% (${rows.length} of the ${all} points with sensing), the model's is, for P<sub>keep</sub>&nbsp;=&nbsp;0,
    ${range(at0)} (a relative error, not PRR points), the largest gap at F&nbsp;=&nbsp;${top.p.subchannels},
    N&nbsp;=&nbsp;${top.p.n}.` +
    (atK.length ? ` For P<sub>keep</sub>&nbsp;&gt;&nbsp;0 it is not characterised: here it is ${range(atK)}.` : "") +
    ` <a href="../results/validation.html#sps-points">Every point</a> is on the validation page.`;
}

// --------------------------------------------------------------------------- the curve

function renderCurve() {
  if (!chart) return;
  const f = state.subchannels, pk = state.pKeep;
  const c = curveFor(f, pk);
  const series = [];
  if (c) {
    series.push({ name: "SB-DS, and SB-SPS without sensing (exact)", color: "--series-1", kind: "line",
                  data: c.n.map((x, i) => ({ x, y: c.exact[i] })) });
    if (c.model && withModel()) series.push({ name: "SB-SPS with sensing (model)", color: "--series-2", kind: "line",
                                              dashed: true, data: c.n.map((x, i) => ({ x, y: c.model[i] })) });
  }
  const pts = (data ? data.simulation : []).filter((p) => p.subchannels === f && Math.abs(p.p_keep - pk) < 1e-9);
  for (const sensing of [false, true]) {
    const d = pts.filter((p) => p.sensing === sensing)
      .map((p) => ({ x: p.n, y: p.prr, lo: p.prr - p.ci95, hi: p.prr + p.ci95 }));
    if (d.length) series.push({ name: `simulator, SB-SPS ${sensing ? "with" : "without"} sensing`,
                                color: sensing ? "--series-2" : "--series-1", kind: "points", data: d });
  }
  const live = mac ? mac.prr() : NaN;
  if (Number.isFinite(live)) series.push({ name: "measured on this page", color: "--text-primary", kind: "live",
                                           data: [{ x: state.n, y: live }] });
  chart.update(series, { xDomain: [0, N_MAX[f]] });
  if (dataFailed) return;                        // keep the message of loadInto
  const m = data ? data.meta : null;
  $("curve-caption").textContent = `F = ${f} subchannel${f > 1 ? "s" : ""}, keep probability ${pk}. ` +
    (m ? `Simulator: WiLabV2Xsim ${m.version}, ${m.seeds} seeds of ${m.duration_s} s for each point; ` +
         `bars are 95% confidence intervals (Student t over the seeds).` : "Loading the simulator's data…") +
    (m && !pts.length ? " No simulator points for this combination." : "");
}

// --------------------------------------------------------------------------- controls

document.querySelectorAll(".lab-side .segmented").forEach((seg) => {
  seg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || b.disabled) return;
    const key = seg.dataset.key;
    let v = b.dataset.value;
    if (key === "sensing") v = v === "true";
    else if (key === "subchannels" || key === "pKeep") v = Number(v);
    apply({ [key]: v });
  });
});
$("n").addEventListener("change", (e) => apply({ n: Number(e.target.value) }));
$("play").addEventListener("click", () => {
  if (until) {                 // 'Play until it ends' is armed: Pause keeps the streak, Play goes on until it ends
    if (playing) { setPlaying(false, { say: false }); draw(); renderInspector(true); }
    else setPlaying(true, { clear: false });
    return;
  }
  setPlaying(!playing);
});
$("step-period").addEventListener("click", () => {
  if (playing) setPlaying(false, { clear: false, say: false });
  const end = mac.t + S;
  while (mac.t < end) stepOnce();
  draw();
  renderStats();
  if (sel) renderInspector(false);
  renderStatus(true);
});
$("fast").addEventListener("click", () => {
  closeInspector(false);
  mac.runPeriods(500);
  draw();
  renderStats();
  renderCurve();
  renderStatus(true);
});
$("inspect-play").addEventListener("click", playUntil);
$("inspect-close").addEventListener("click", () => { closeInspector(); canvas.focus(); });

// the grid: click or tap a red cell; arrow keys move between the collisions shown, Escape closes
function nearestCollision(x, y) {
  const L = canvas._gridLayout;
  const hit = cellAt(L, x, y);
  if (!hit) return null;
  const value = (row, idx) => {
    const r = row === mac.rowCount ? mac.row : mac.history[row - (mac.rowCount - mac.history.length)];
    return r ? r[idx] : 0;
  };
  if (value(hit.row, hit.idx) >= CELL.COLLISION) return hit;
  const reach = Math.max(1, Math.round(6 / L.cw));        // on a phone a cell is 2 to 3 px wide
  for (let d = 1; d <= reach; d++) {
    for (const c of [hit.col - d, hit.col + d]) {
      if (c < 0 || c >= S) continue;
      const idx = hit.sub * S + c;
      if (value(hit.row, idx) >= CELL.COLLISION) return { ...hit, col: c, idx };
    }
  }
  return null;
}
canvas.addEventListener("click", (e) => {
  if (!mac) return;
  const r = canvas.getBoundingClientRect();
  const hit = nearestCollision(e.clientX - r.left, e.clientY - r.top);
  if (hit) select(hit.row, hit.idx);
  else closeInspector();
});
canvas.addEventListener("mousemove", (e) => {
  if (!mac || playing) { canvas.style.cursor = ""; return; }
  const r = canvas.getBoundingClientRect();
  canvas.style.cursor = nearestCollision(e.clientX - r.left, e.clientY - r.top) ? "pointer" : "";
});
canvas.addEventListener("keydown", (e) => {
  if (!mac) return;
  if (e.key === "Escape") { if (sel) { e.preventDefault(); closeInspector(); } return; }
  const move = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1, Home: "first", End: "last" }[e.key];
  if (move == null) return;
  e.preventDefault();
  if (playing) setPlaying(false, { say: false });
  draw();
  const list = collisions();
  if (!list.length) { announce("No collision in the rows shown. Press Play or +1 period."); return; }
  let k = sel ? list.findIndex((c) => c.row === sel.row && c.idx === sel.idx) : -1;
  if (move === "first") k = 0;
  else if (move === "last") k = list.length - 1;
  else if (k < 0) k = move > 0 ? 0 : list.length - 1;
  else k = Math.min(Math.max(k + move, 0), list.length - 1);
  select(list[k].row, list[k].idx);
});

// --------------------------------------------------------------------------- animation

if (reduce) playing = false;
const lab = watchVisible(document.querySelector(".lab"));   // off screen: no stepping, no drawing
let lastTs = 0, carry = 0, lastStats = 0, lastCurve = 0;
function frame(ts) {
  const dt = Math.min(ts - lastTs, 100);
  lastTs = ts;
  if (playing && mac && lab.visible) {
    carry += dt * (8 * S / 1000);              // 8 periods per second
    const k = Math.floor(carry);
    carry -= k;
    for (let j = 0; j < k && playing; j++) stepOnce();
    if (playing) {
      draw();
      if (ts - lastStats > 400) { renderStats(); lastStats = ts; }
      if (ts - lastCurve > 2000) { renderCurve(); lastCurve = ts; }
    }
  }
  requestAnimationFrame(frame);
}

document.addEventListener("themechange", () => { draw(); if (chart) chart.redraw(); });
addEventListener("resize", draw);

// --------------------------------------------------------------------------- start

$("play").textContent = playing ? "Pause" : "Play";
chart = lineChart($("curve"), {
  xLabel: "vehicles N", yLabel: "PRR", height: 320, xDomain: [0, 70], yDomain: [0.4, 1],
  yFormat: (v) => v.toFixed(2), tipFormat: (v) => num(v, 3), xFormat: (v) => String(Math.round(v)),
  title: "Packet reception ratio against the number of co-located vehicles",
});
createLesson({
  id: "sharing-the-channel", steps: STEPS, apply, hasModel: () => !!mac, state, describe,
  onStep: () => { if (mac) renderLive(); },
  recap: RECAP, recapTitle: "Summary",
});
requestAnimationFrame(frame);
loadInto("../data/colocated.json", "curve-caption", "The simulator's data").then((d) => {
  if (d) data = d; else dataFailed = true;
  if (mac) { renderStats(); renderCurve(); renderLive(); }
});
