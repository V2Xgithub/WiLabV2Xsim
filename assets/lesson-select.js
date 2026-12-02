// Lesson 2, "Choosing a resource, step by step": one vehicle runs the resource selection of TS 38.214 Sec. 8.1.4
// and the random choice of TS 38.321 Sec. 5.22.1.1 on a synthetic road. The steps are those of assets/selection.js,
// which dev/checks.html compares with select_resources of the Python package. The lesson engine (lesson.js) writes
// the steps; this script draws the grid, the counts and the procedure diagram, and checks the numbers of the text.
import { selectionSteps, pick } from "./selection.js";
import { rng } from "./mac.js";
import { num, plural, announce } from "./site.js";
import { createLesson, slider } from "./lesson.js";

const F = 5;                      // subchannels
const PAST = 100;                 // slots of the sensing window drawn (the reservation period is 100 ms)
const N = 1000;                   // slot of generation, n
const OWN = N - 99;               // the vehicle's last transmission: a slot it could not monitor
const KMAX = 300;                 // neighbours at most: fewer than the 98 × 5 resources of the past they are drawn in
const DRAWN = 500;                // neighbours drawn per road (the random draws that follow them stay the same)
const HD_RRI = [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000];
const SEED = 3;                   // the road of the lab: the numbers of the text are those of this road
const NS = "http://www.w3.org/2000/svg";

// symbols of the text, the legend, the details and the counts; the same in words for announcements
const SA = "<i>S</i><sub>A</sub>", MT = "<i>M</i><sub>total</sub>", XM = `<i>X</i>&#8202;${MT}`;
const T1 = "<i>T</i><sub>1</sub>", T2 = "<i>T</i><sub>2</sub>", L = "<i>L</i><sub>subCH</sub>";
const NSUB = "<i>N</i><sub>subCH</sub>", NSLOT = "<i>N</i><sub>slot</sub>", K = "<i>K</i>", X = "<i>X</i>";
const spoken = (h) => h.replace(/<sub>/g, " ").replace(/<[^>]+>/g, "").replace(/&#8202;|&nbsp;/g, " ").replace(/\s+/g, " ");
const n = (d = 0) => (d ? `<i>n</i>&nbsp;${d < 0 ? "−" : "+"}&nbsp;${Math.abs(d)}` : "<i>n</i>");
// a number of the text that comes from the lab: "<lesson step>[ <json changes>]:<quantity>" (checkText below)
const ck = (spec, h) => `<span data-check='${spec}'>${h}</span>`;
// an action of the text that sets the lab, written as a link: the set of its step with one change, so that the
// numbers of the text hold whatever was changed before; `row` outlines the lines of the counts it changes
const act = (base, change, label, row) => `<button type="button" class="act" data-set='${JSON.stringify({ ...base, ...change })}'` +
  `${row ? ` data-flash="${row.split(" ").map((r) => `#sel-counts [data-row=${r}]`).join(",")}"` : ""}>${label}</button>`;
// the sets of the steps: the road with 60 neighbours (steps 1-4), and a crowded window (steps 5-6)
const BASE = { k: 60, t2: 100, th: -110, x: 0.2, length: 1 };
const STEP4 = { ...BASE, th: -100 };
const CROWD = { k: 300, t2: 20, th: -110, x: 0.5, length: 1 };

const STEPS = [
  {
    title: "The window",
    show: 0,
    set: BASE,
    html: `<h3>The selection window</h3>
      <p>The packet may be sent in any slot of the <dfn data-term="selection-window">selection window</dfn>
      [${n()}&nbsp;+&nbsp;${T1}, ${n()}&nbsp;+&nbsp;${T2}] (step 1 of the specification). ${T1} may range from 0 to the
      processing time of the vehicle; in the simulator the packet reaches the MAC at the end of slot ${n()}, so the
      window starts at ${n(1)}. ${T2} lies between <i>T</i><sub>2,min</sub>, configured per priority
      (<code>sl-SelectionWindowList</code>), and the remaining <dfn data-term="delay">delay budget</dfn>. ${T2}
      bounds the slot in which the transmission starts, the budget of 100&nbsp;ms the slot in which it ends: the
      window ends at ${n(99)} at the latest.</p>
      <p>A candidate, a <i>single-slot resource</i> in the specification, is one slot of the window and ${L}
      adjacent subchannels, those of the packet. A subchannel is a group of 10 to 100 adjacent resource blocks of
      the resource pool (<code>sl-SubchannelSize</code>; 10 in the lab), a resource block 12 subcarriers. The slot,
      14 OFDM symbols, lasts 1&nbsp;ms at a subcarrier spacing of 15&nbsp;kHz, 0.5&nbsp;ms at 30&nbsp;kHz and
      0.25&nbsp;ms at 60&nbsp;kHz: doubling the spacing halves the slot and doubles the bandwidth of a subchannel,
      and the resource keeps the same number of resource elements. The window holds
      ${MT}&nbsp;=&nbsp;${NSLOT}&#8202;(${NSUB}&nbsp;−&nbsp;${L}&nbsp;+&nbsp;1) candidates, here
      ${ck("1:nSlots", "99")}&nbsp;×&nbsp;${ck("1:nStarts", "5")}&nbsp;=&nbsp;${ck("1:mTotal", "495")} (with
      ${act(BASE, { t2: 20 }, `${T2}&nbsp;=&nbsp;20&nbsp;ms`, "total")}, ${ck('1 {"t2":20}:mTotal', "100")}; with
      ${act(BASE, { length: 2 }, "packets of 2 subchannels", "total")},
      ${ck('1 {"length":2}:nSlots', "99")}&nbsp;×&nbsp;${ck('1 {"length":2}:nStarts', "4")}&nbsp;=&nbsp;${ck('1 {"length":2}:mTotal', "396")}).
      Step 4 initialises the set ${SA} of the remaining candidates with all of them.</p>`,
  },
  {
    title: "Sensing",
    show: 1,
    set: BASE,
    html: `<h3>The sensing window</h3>
      <p>During the <dfn data-term="sensing-window">sensing window</dfn> [${n()}&nbsp;−&nbsp;<i>T</i><sub>0</sub>,
      ${n()}&nbsp;−&nbsp;<i>T</i><sub>proc,0</sub>) (step 2 of the specification; <i>T</i><sub>0</sub> is 100 or
      1100&nbsp;ms, <code>sl-SensingWindow</code>, and 1100&nbsp;ms in the simulator), the vehicle decodes the
      sidelink control information (<dfn data-term="sci">SCI</dfn>) sent by its neighbours and measures its
      <dfn data-term="rsrp">RSRP</dfn>, the reference signal received power. The first-stage SCI (format 1-A, on
      the PSCCH) gives the priority of the packet, the subchannels and slots of its transmission and of up to two
      retransmissions within 32 slots, and the reservation period. With a period, the SCI announces a
      <dfn data-term="reservation">reservation</dfn>: the same subchannels one period later, and also in the
      following periods when the period is shorter than the selection window. Here every period is 100&nbsp;ms, and
      each SCI reserves one resource in the window. The grid shows the last 100&nbsp;ms of the
      sensing window, the part whose reservations fall in the selection window: the ${ck("2:k", "60")} neighbours
      reserve ${ck("2:occupied", "60")} resources in it. Selecting a cell also marks the SCI and the reservation it
      announces.</p>`,
  },
  {
    title: "Half duplex",
    show: 2,
    set: BASE,
    html: `<h3>Slots not monitored</h3>
      <p>A vehicle cannot receive while it transmits (<dfn data-term="half-duplex">half duplex</dfn>): it missed any
      SCI sent in the slots of its own transmissions. Step 5 of the specification assumes there an SCI on every
      subchannel with every reservation period of the resource pool (in the simulator, the fixed list 50, 100,
      200, …, 1000&nbsp;ms) and excludes every slot of the window that such an SCI would reserve. The vehicle
      transmitted in slots ${n(-99)} (in the grid), ${n(-199)} and ${n(-299)}, and earlier in
      ${ck("3:oldTx", n(-356))} and ${ck("3:oldTx2", n(-456))}; projected by 100, 200, 300&nbsp;ms and by 400,
      500&nbsp;ms, they reach ${n(1)} and ${n(44)}. These ${ck("3:hdSlots", "2")} slots are excluded:
      ${ck("3:afterHd", "485")} of the ${ck("3:mTotal", "495")} candidates remain.</p>
      <p>Step 5a restores every candidate if fewer than ${XM} remain; ${X} is configured per priority to 20, 35 or 50%
      (the simulator has one priority and one ${X}, 20% by default). With
      ${act(BASE, { t2: 1 }, `${T2}&nbsp;=&nbsp;1&nbsp;ms`, "hd")} the window is the slot ${n(1)} alone: step 5 excludes it,
      ${ck('3 {"t2":1}:afterHd', "0")}&nbsp;&lt;&nbsp;0.2&nbsp;×&nbsp;${ck('3 {"t2":1}:mTotal', "5")}&nbsp;=&nbsp;${ck('3 {"t2":1}:need', "1")},
      and step 5a restores the 5 candidates, without which the packet could not be sent (the MATLAB version applies
      step 5a from release 7.0).</p>`,
  },
  {
    title: "Threshold",
    show: 3,
    set: STEP4,
    html: `<h3>Reservations above the threshold</h3>
      <p>A reservation that falls in the window excludes the candidates it overlaps if its SCI was received with an
      RSRP above the <dfn data-term="rsrp-threshold">RSRP threshold</dfn> Th (step 6 of the specification). The RSRP
      is a power per resource element, measured on the reference signals of the PSCCH or of the PSSCH
      (<code>sl-RS-ForSensing</code>); the simulator divides the received power of the transmission by its
      subcarriers, 120 per subchannel. A lower RSRP indicates, in general, a farther sender, with which a shared
      resource causes less interference: on this road, for a neighbour on one subchannel and before the spread,
      −90&nbsp;dBm is reached at ${ck('4 {"th":-90}:reach', "330 m")}, −100&nbsp;dBm at ${ck("4:reach", "1.0 km")}
      and −110&nbsp;dBm at ${ck('4 {"th":-110}:reach', "3.3 km")}, beyond the road.</p>
      <p>Step 3 sets the initial Th per pair of priorities, that of the SCI and that of the packet
      (<code>sl-Thres-RSRP-List</code>, in steps of 2&nbsp;dB from −128&nbsp;dBm); the simulator, with one priority,
      uses a single initial Th, −94&nbsp;dBm by default as in ETSI EN&nbsp;303&nbsp;798, and also excludes a
      reservation received exactly at Th. From this step the grid widens the window.</p>
      <p>At Th&nbsp;=&nbsp;−100&nbsp;<dfn data-term="dbm">dBm</dfn>, ${ck("4:above", "27")} of the ${ck("4:occupied", "60")} reservations count
      and ${ck("4:survivors", "458")} of the 495 candidates remain; at
      ${act(STEP4, { th: -90 }, "−90&nbsp;dBm", "above surv")}, ${ck('4 {"th":-90}:above', "7")} and
      ${ck('4 {"th":-90}:survivors', "477")}; at ${act(STEP4, { th: -110 }, "−110&nbsp;dBm", "above surv")},
      ${ck('4 {"th":-110}:above', "59")} and ${ck('4 {"th":-110}:survivors', "427")}.</p>`,
  },
  {
    title: "X% rule",
    show: 4,
    set: CROWD,
    html: `<h3>The <dfn data-term="x-percent-rule">X% rule</dfn></h3>
      <p>If fewer than ${XM} candidates remain after step 6, Th is raised by 3&nbsp;dB and the procedure continues
      from step 4 (step 7 of the specification); the 3&nbsp;dB apply to the threshold of every pair of priorities.
      Steps 5 and 5a do not depend on Th: the simulator keeps their result and repeats step 6 alone, which yields the
      same set. Raising Th releases first the reservations received with the lowest RSRP, in general those of the
      farthest vehicles; those of the nearest are released last. The rule keeps at least ${XM} candidates for the
      random choice of the MAC, so that two vehicles with the same ${SA} select the same resource with probability
      at most 1/(${XM}).</p>
      <p>Here ${K}&nbsp;=&nbsp;${ck("5:k", "300")} neighbours crowd a window of ${T2}&nbsp;=&nbsp;20&nbsp;ms,
      ${MT}&nbsp;=&nbsp;${ck("5:mTotal", "100")}, and ${X}&nbsp;=&nbsp;50%: at least ${ck("5:need", "50")} candidates
      must remain. At Th&nbsp;=&nbsp;${ck("5:roundTh", "−110, −107, −104 and −101")}&nbsp;dBm
      step 6 leaves ${ck("5:rounds", "38, 40, 44 and 51")} candidates: after ${ck("5:increases", "3")} increases
      ${SA} holds ${ck("5:survivors", "51")}, and ${ck("5:above", "44")} reservations still count. With
      ${act(CROWD, { x: 0.2 }, `${X}&nbsp;=&nbsp;20%`, "need inc th")} the first pass suffices:
      ${ck('5 {"x":0.2}:firstRound', "38")}&nbsp;≥&nbsp;${ck('5 {"x":0.2}:need', "20")}.</p>
      <p class="note"><b>Note.</b> Step 5a leaves at least ${XM} candidates before step 6, so a threshold above every
      RSRP satisfies the condition and the loop ends. The simulator stops it after 40 passes in any case, a limit
      that the specification does not set. The list also allows Th&nbsp;=&nbsp;−∞, which cannot rise: every
      announced resource is excluded, and the simulator chooses among what is left, fewer than ${XM} too.</p>`,
  },
  {
    title: "The choice",
    show: 5,
    set: CROWD,
    html: `<h3>The random choice</h3>
      <p>The physical layer reports ${SA} to the MAC, which selects one of its resources at random
      (TS&nbsp;38.321 Sec.&nbsp;5.22.1.1); the simulator gives each the same probability, 1/|${SA}|. The ring marked
      <i>chosen</i> shows one draw (<button type="button" class="act" data-sel="repick">draw again</button>;
      <button type="button" class="act" data-sel="many">draw 200 times</button>).</p>
      <p>Two vehicles with the same ${SA} that draw independently select the same resource with probability
      1/|${SA}|, here 1/${ck("6:survivors", "51")}&nbsp;≈&nbsp;${ck("6:invS", "2.0%")}; a fixed rule,
      such as the earliest resource, would make them coincide every time. A
      <button type="button" class="act" data-sel="twin" aria-pressed="false">second vehicle</button> with the same
      ${SA} counts the coincidences.</p>
      <p>With SB-SPS the resource is then kept for the number of periods given by the
      <dfn data-term="reselection-counter">reselection counter</dfn>, drawn uniformly between 5 and 15 for a period
      of 100&nbsp;ms or more (TS&nbsp;38.321 Sec.&nbsp;5.22.1.1; the range can be set in the simulator); when the
      counter runs out, the resource is kept with probability <code>sl-ProbResourceKeep</code>, 0.8 by default in
      the simulator, the value of ETSI EN&nbsp;303&nbsp;798. With SB-DS the next packet starts a new selection
      (<a href="sharing-the-channel.html">lesson 1</a>). Blind retransmissions, when configured, take further
      resources of ${SA}, on any subchannels, within 31 slots of those already chosen.</p>`,
  },
];

// The key results, with their formulas (lesson.js writes them under "Summary").
const RECAP = [
  `Step 1: a candidate is one slot and ${L} adjacent subchannels;
   ${MT}&nbsp;=&nbsp;${NSLOT}&#8202;(${NSUB}&nbsp;−&nbsp;${L}&nbsp;+&nbsp;1), the window running from ${n(1)} to
   the last slot within ${T2} and the delay budget.`,
  `Steps 5 and 5a: the slots that an SCI in a slot not monitored could reserve are excluded, unless fewer than
   ${XM} candidates would remain.`,
  `Steps 6 and 7: the final threshold is Th<sub>0</sub>&nbsp;+&nbsp;3<i>k</i>&nbsp;dB, Th<sub>0</sub> being the
   initial one and <i>k</i> the smallest integer for which at least ${XM} candidates overlap no reservation
   received at or above it.`,
  `MAC: a uniform choice in ${SA}; two vehicles with the same ${SA} coincide with probability 1/|${SA}|.`,
];

const state = { k: 60, t2: 100, th: -110, x: 0.2, length: 1, pickSeed: 1, twin: false };
let scenario, steps, chosen, chosenB, show = 0;
let G = null, cursor = null, hover = null, overlay = null, scrollOnDraw = true;
let sig = "", heat = null, pairs = { draws: 0, same: 0 };
const $ = (id) => document.getElementById(id);

// --------------------------------------------------------------------------- the road and the steps

// RSRP at d metres of a neighbour on `length` subchannels, before the spread: 23 dBm + 3 dB + 3 dB, highway LOS
// path loss at 5.9 GHz, per resource element (12 × 10 PRBs per subchannel); and the distance at which it equals th
const rsrpAt = (d, length) => 29 - (47.8 + 20 * Math.log10(d)) - 10 * Math.log10(120 * length);
const reachOf = (th) => 10 ** ((rsrpAt(1, 1) - th) / 20);

function makeScenario(seed = SEED) {
  const r = rng(seed * 7919);
  const neighbours = [];
  for (let i = 0; i < DRAWN; i++) {
    const d = 10 + r() * 1990;                         // metres along the road
    const shadow = (r() + r() + r() - 1.5) * 4;        // a spread of standard deviation 2 dB, within ±6 dB
    const length = r() < 0.75 ? 1 : 2;
    const rsrp = rsrpAt(d, length) + shadow;
    // SCIs in n − 98 .. n − 1: none in n − 99, where the vehicle transmitted and heard nothing
    neighbours.push({ slot: N - 98 + Math.floor(r() * 98), start: Math.floor(r() * (F - length + 1)), length,
                      rriSlots: 100, rsrpDbm: Math.round(rsrp * 10) / 10, reserved: [], distance: d });
  }
  // the vehicle's reservation that ends now (n − 299, n − 199, n − 99) and an earlier one, two periods long
  const old = N - 301 - Math.floor(r() * 99);
  return { neighbours, ownTx: [old - 100, old, OWN - 200, OWN - 100, OWN], ownStart: Math.floor(r() * F) };
}

// The steps for a set of parameters: the window [n + 1, n + min(T2, 99)] (T1 of one slot; the 100 ms budget ends
// the window at n + 99).
function run(p, sc = scenario) {
  return selectionSteps({
    nowSlot: N + 1, firstSlot: N + 1, lastSlot: N + Math.min(p.t2, 99), nSubchannels: F, length: p.length,
    params: { slThresRsrpDbm: p.th, slTxPercentage: Math.round(p.x * 100), hdRriSlots: HD_RRI, sensingSlots: 1100 },
    ownTx: sc.ownTx, sensed: sc.neighbours.slice(0, p.k), rriSlots: 100, reselectionCounter: 10,
  });
}

function compute() {
  steps = run(state);
  chosen = steps.survivors ? pick(steps, rng(state.pickSeed)) : null;
  chosenB = steps.survivors ? pick(steps, rng(state.pickSeed * 7919 + 17)) : null;
  // the repeated draws of step 6 start over when the survivors change
  const s = [state.k, state.t2, state.th, state.x, state.length].join();
  if (s !== sig) { sig = s; heat = null; resetPairs(); }
}

function resetPairs() { pairs = { draws: 1, same: sameChoice(chosen, chosenB) ? 1 : 0 }; }
const sameChoice = (a, b) => !!a && !!b && a.slot === b.slot && a.start === b.start;
const aboveAt = (st, th) => st.occupied.filter((o) => o.rsrp >= th).length;
// Step 4 of the lesson shows step 6 of the specification at the initial threshold; from step 5 the final one.
const thresholdShown = () => (show >= 4 ? steps.threshold : steps.rounds[0] ? steps.rounds[0].threshold : state.th);
const maskShown = () => (show >= 4 ? steps.survivorsMask : survivorsAt(steps.rounds[0].threshold));
const survivorsShown = () => (show >= 4 ? steps.survivors : steps.rounds[0].survivors);

function survivorsAt(threshold) {
  const m = steps.available.slice();
  for (const o of steps.occupied) {
    if (o.rsrp >= threshold) {
      const first = Math.max(0, o.start - state.length + 1), last = Math.min(steps.nStarts - 1, o.start + o.length - 1);
      for (let a = first; a <= last; a++) m[(o.slot - steps.lo) * steps.nStarts + a] = 0;
    }
  }
  return m;
}

// --------------------------------------------------------------------------- geometry
// Steps 1-3: one width for every slot, n − 99 .. n + 100. From step 4 the window gets at least 6 px per slot and
// the past (and what follows the window) is drawn narrower. On a narrow screen the grid scrolls sideways in its box.

const GEO = { left: 40, right: 10, labelY: 11, markY: 27, top: 36, bottom: 24 };

function geometry() {
  const avail = Math.max($("sel-scroll").clientWidth, 280);
  const rowH = Math.max(14, Math.min(24, avail / 40));
  const plot = avail - GEO.left - GEO.right;
  const first = N - PAST + 1, end = N + 100, lo = steps.lo, hi = steps.hi;
  const segs = [];
  if (show < 3) segs.push({ from: first, to: end, w: Math.max(2.5, plot / 200) });
  else {
    const nWin = hi - lo + 1;
    const cp = Math.min(1, Math.max(0.6, (plot - nWin * 12) / PAST));  // the past gives way first
    const cw = Math.min(24, Math.max(6, (plot - PAST * cp) / nWin));
    segs.push({ from: first, to: N, w: cp }, { from: lo, to: hi, w: cw });
    const rest = plot - PAST * cp - nWin * cw, nAfter = end - hi;
    if (nAfter > 0 && rest / nAfter >= 0.5) segs.push({ from: hi + 1, to: end, w: rest / nAfter });
  }
  let x0 = GEO.left;
  for (const g of segs) { g.x0 = x0; x0 += (g.to - g.from + 1) * g.w; }
  return { W: Math.max(avail, Math.ceil(x0 + GEO.right)), H: GEO.top + F * rowH + GEO.bottom, rowH, segs,
           first, last: segs[segs.length - 1].to, xEnd: x0 };
}
const segOf = (s) => G.segs.find((g) => s >= g.from && s <= g.to);
const xs = (s) => { const g = segOf(s); return g ? g.x0 + (s - g.from) * g.w : G.xEnd; };
const ws = (s) => (segOf(s) || G.segs[G.segs.length - 1]).w;
const ys = (sub) => GEO.top + (F - 1 - sub) * G.rowH;
function cellAt(px, py) {
  const f = F - 1 - Math.floor((py - GEO.top) / G.rowH);
  if (f < 0 || f >= F) return null;
  for (const g of G.segs) {
    const w = (g.to - g.from + 1) * g.w;
    if (px >= g.x0 && px < g.x0 + w) return { s: Math.min(g.to, g.from + Math.floor((px - g.x0) / g.w)), f };
  }
  return null;
}

// --------------------------------------------------------------------------- drawing

function el(name, attrs, parent) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}
function text(parent, x, y, txt, { anchor = "middle", color = "--text-secondary", size = 11 } = {}) {
  const t = el("text", { x, y, "text-anchor": anchor, fill: `var(${color})`, "font-size": size }, parent);
  t.textContent = txt;
  return t;
}
const strength = (rsrp) => Math.min(1, Math.max(0, (rsrp + 115) / 50));   // −115 .. −65 dBm

function draw() {
  if (!steps) return;
  G = geometry();
  const { W, H, rowH } = G;
  const lo = steps.lo, hi = steps.hi;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, "aria-hidden": "true" });
  svg.style.display = "block";
  const defs = el("defs", {}, svg);
  const hatch = el("pattern", { id: "sel-hatch", width: 5, height: 5, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, defs);
  el("rect", { width: 5, height: 5, fill: "var(--surface-3)" }, hatch);
  el("line", { x1: 0, y1: 0, x2: 0, y2: 5, stroke: "var(--text-muted)", "stroke-width": 1.8 }, hatch);
  const below = el("pattern", { id: "sel-below", width: 4, height: 4, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, defs);
  el("line", { x1: 0, y1: 0, x2: 0, y2: 4, stroke: "var(--series-2)", "stroke-width": 1.6 }, below);

  // background: one rect per cell where the cells are wide enough, one per row where they are not
  const bg = el("g", {}, svg);
  for (const g of G.segs) {
    const fill = g.from > hi ? "var(--surface-2)" : "var(--cell-free)";
    for (let f = 0; f < F; f++) {
      if (g.w < 2) {
        el("rect", { x: g.x0, y: ys(f) + 0.5, width: (g.to - g.from + 1) * g.w, height: rowH - 1, fill }, bg);
        continue;
      }
      const gap = g.w >= 4 ? 0.5 : 0.25;
      for (let s = g.from; s <= g.to; s++) {
        el("rect", { x: xs(s) + gap, y: ys(f) + 0.5, width: g.w - 2 * gap, height: rowH - 1, fill, rx: 1 }, bg);
      }
    }
  }
  const cell = (s, sub, len, attrs, parent = svg, inset = 0.5) => {
    const w = ws(s), gap = w >= 4 ? inset : 0;
    return el("rect", { x: xs(s) + gap, y: ys(sub + len - 1) + inset, width: Math.max(w - 2 * gap, 0.6),
                        height: len * rowH - 2 * inset, ...attrs }, parent);
  };

  // the past: the SCIs decoded, shaded by RSRP; the slot of the vehicle's own transmission, not monitored
  const neigh = scenario.neighbours.slice(0, state.k);
  if (show >= 1) {
    for (const r of neigh) cell(r.slot, r.start, r.length, { fill: "var(--series-2)", "fill-opacity": 0.25 + 0.75 * strength(r.rsrpDbm), rx: 1 });
  }
  if (show >= 2) {
    for (let f = 0; f < F; f++) {
      cell(OWN, f, 1, f === scenario.ownStart ? { fill: "var(--cell-own)", rx: 1 } : { fill: "url(#sel-hatch)" });
    }
  }
  // the window: the reservations that fall in it
  if (show >= 1) {
    const th = thresholdShown();
    for (const o of steps.occupied) {
      if (show < 3) cell(o.slot, o.start, o.length, { fill: "var(--series-2)", "fill-opacity": 0.25 + 0.75 * strength(o.rsrp), rx: 1 });
      else if (o.rsrp >= th) cell(o.slot, o.start, o.length, { fill: "var(--series-2)", rx: 1 }, svg, 1);
      else cell(o.slot, o.start, o.length, { fill: "url(#sel-below)", stroke: "var(--series-2)", "stroke-width": 1, rx: 1 }, svg, 1);
    }
  }
  // labels above the grid, never on top of each other
  const taken = [];
  const markLabel = (xc, txt, { anchor = "middle", color = "--text-secondary" } = {}) => {
    const w = txt.length * 5.6 + 4;
    let a = anchor === "middle" ? xc - w / 2 : anchor === "end" ? xc - w : xc;
    if (anchor === "middle" && a < 2) { a = 2; anchor = "start"; xc = 2; }
    if (anchor === "middle" && a + w > W - 2) { a = W - 2 - w; anchor = "end"; xc = W - 2; }
    if (taken.some(([p, q]) => a < q && a + w > p)) return false;
    taken.push([a, a + w]);
    text(svg, xc, GEO.markY, txt, { anchor, color });
    return true;
  };
  const tick = (xc) => el("line", { x1: xc, x2: xc, y1: GEO.markY + 3, y2: GEO.top - 1, stroke: "var(--text-muted)", "stroke-width": 1 }, svg);
  // the choice (drawn before the labels of step 5: 'chosen' has the first place)
  const rings = [];
  if (show >= 5 && chosen) {
    if (state.twin) {
      if (sameChoice(chosen, chosenB)) rings.push([chosen, "A and B"]);
      else rings.push([chosen, "A"], [chosenB, "B"]);
    } else rings.push([chosen, "chosen"]);
  }
  // steps 5 and 5a: whole slots of the window
  if (show >= 2) {
    for (const s of [...steps.hdSlots].sort((a, b) => a - b)) {
      if (!segOf(s)) continue;
      if (steps.undone) {
        el("rect", { x: xs(s) + 0.5, y: GEO.top - 2, width: Math.max(ws(s) - 1, 1), height: F * rowH + 4, fill: "none",
                     stroke: "var(--text-muted)", "stroke-width": 1.2, "stroke-dasharray": "3 2", rx: 1 }, svg);
      } else {
        el("rect", { x: xs(s) + (ws(s) >= 4 ? 0.5 : 0), y: GEO.top + 0.5, width: Math.max(ws(s) - (ws(s) >= 4 ? 1 : 0), 1),
                     height: F * rowH - 1, fill: "var(--text-muted)", rx: 1 }, svg);
      }
    }
  }
  if (show >= 3) {
    const mask = maskShown();
    const counts = show >= 5 && heat ? heat.counts : null;
    const maxCount = counts ? Math.max(1, ...counts) : 1;
    for (let s = lo; s <= hi; s++) {
      const w = ws(s);
      for (let a = 0; a < steps.nStarts; a++) {
        const i = (s - lo) * steps.nStarts + a;
        if (!mask[i]) continue;
        // a candidate covers subchannels a .. a + L − 1; it is marked on its first subchannel
        if (counts) {
          const h = Math.max(1, (rowH - 4) * counts[i] / maxCount);
          el("rect", { x: xs(s) + w * 0.25, y: ys(a) + rowH - 2 - h, width: Math.max(w * 0.5, 0.6), height: h, fill: "var(--series-3)" }, svg);
        } else {
          el("rect", { x: xs(s) + w * 0.25, y: ys(a) + rowH * 0.3, width: Math.max(w * 0.5, 0.6), height: rowH * 0.4,
                       fill: "var(--series-3)", rx: 1.5 }, svg);
        }
      }
    }
  }
  for (const [c, label] of rings) {
    const w = ws(c.slot);
    el("rect", { x: xs(c.slot) - 3, y: ys(c.start + state.length - 1) - 3, width: w + 6, height: state.length * rowH + 6,
                 fill: "none", stroke: "var(--text-primary)", "stroke-width": 2, rx: 3 }, svg);
    markLabel(xs(c.slot) + w / 2, label, { color: "--text-primary" });
  }
  if (show >= 2) {
    for (const s of [...steps.hdSlots].sort((a, b) => a - b)) {
      if (!segOf(s)) continue;
      const xc = xs(s) + ws(s) / 2;
      tick(xc);
      markLabel(xc, steps.undone ? "step 5, undone by 5a" : "step 5");
    }
    if (show === 2) markLabel(xs(OWN), "not monitored", { anchor: "start" });
  }

  // the window frame, the line at n, the labels
  el("rect", { x: xs(lo) - 1, y: GEO.top - 4, width: xs(hi + 1) - xs(lo) + 2, height: F * rowH + 8, fill: "none",
               stroke: "var(--text-primary)", "stroke-width": 1.25, rx: 3 }, svg);
  el("line", { x1: xs(N + 1), x2: xs(N + 1), y1: GEO.top - 4, y2: GEO.top + F * rowH + 4, stroke: "var(--text-muted)", "stroke-width": 1 }, svg);
  const yAxis = H - 7;
  text(svg, xs(G.first), yAxis, "n − 99", { anchor: "start" });
  text(svg, xs(N) + ws(N) / 2, yAxis, "n");
  const endLabel = `n + ${hi - N}`;
  if (xs(hi + 1) - xs(N) < 40) text(svg, xs(hi + 1) + 3, yAxis, endLabel, { anchor: "start" });
  else text(svg, xs(hi + 1), yAxis, endLabel, { anchor: "end" });
  // the two section labels meet at slot n, so they never overlap whatever the width of the window
  text(svg, xs(N) - 4, GEO.labelY, xs(N) - GEO.left >= 170 ? "sensing window (last 100 ms) ←" : "sensing ←", { anchor: "end" });
  text(svg, xs(lo) + 4, GEO.labelY, W - xs(lo) >= 150 ? "→ selection window" : "→ selection", { anchor: "start" });
  for (let f = 0; f < F; f++) text(svg, GEO.left - 6, ys(f) + rowH / 2 + 4, `sc ${f}`, { anchor: "end", color: "--text-muted", size: 10 });

  overlay = el("g", { "pointer-events": "none" }, svg);
  $("sel-grid").replaceChildren(svg);
  if (cursor) cursor = clampCell(cursor);
  drawOverlay();
  showDetail();
  drawLegend();
  if (scrollOnDraw) { scrollOnDraw = false; initialScroll(); }
}

// --------------------------------------------------------------------------- the selected cell: outline, arc, details

function clampCell(c) {
  return { s: Math.min(G.last, Math.max(G.first, c.s)), f: Math.min(F - 1, Math.max(0, c.f)) };
}

function drawOverlay() {
  if (!overlay) return;
  overlay.replaceChildren();
  const c = hover || cursor;
  if (!c) return;
  const outline = (s, f, len, color, width) => el("rect", { x: xs(s) - 1, y: ys(f + len - 1) - 1, width: ws(s) + 2,
    height: len * G.rowH + 2, fill: "none", stroke: `var(${color})`, "stroke-width": width, rx: 2 }, overlay);
  // the link between an SCI and the slot it reserves: one arc
  if (show >= 1) {
    const link = linkOf(c);
    if (link && segOf(link.from) && segOf(link.to)) {
      const x1 = xs(link.from) + ws(link.from) / 2, x2 = xs(link.to) + ws(link.to) / 2;
      const y1 = ys(link.start + link.length - 1);
      el("path", { d: `M${x1},${y1} Q${(x1 + x2) / 2},${GEO.top - 30} ${x2},${y1}`, fill: "none",
                   stroke: "var(--text-primary)", "stroke-width": 1.5, "stroke-dasharray": "4 3" }, overlay);
      outline(link.from, link.start, link.length, "--text-primary", 1);
      outline(link.to, link.start, link.length, "--text-primary", 1);
    }
  }
  outline(c.s, c.f, 1, "--text-primary", 2);
}

// The SCI decoded in a past cell and the cell it reserves, or the other way round (first match).
function linkOf(c) {
  if (c.s <= N) {
    const r = neighboursAt(c.s, c.f)[0];
    return r ? { from: r.slot, to: r.slot + r.rriSlots, start: r.start, length: r.length } : null;
  }
  const o = occupiedAt(c.s, c.f)[0];
  return o ? { from: o.slot - 100, to: o.slot, start: o.start, length: o.length } : null;
}
const neighboursAt = (s, f) => scenario.neighbours.slice(0, state.k).filter((r) => r.slot === s && f >= r.start && f < r.start + r.length);
const occupiedAt = (s, f) => steps.occupied.filter((o) => o.slot === s && f >= o.start && f < o.start + o.length);
const slotName = (s) => (s === N ? "slot n" : s < N ? `slot n − ${N - s}` : `slot n + ${s - N}`);
const dist = (d) => (d < 995 ? `${Math.round(d / 10) * 10} m` : `${num(d / 1000, 1)} km`);
const subs = (a, len) => (len > 1 ? `subchannels ${a}–${a + len - 1}` : `subchannel ${a}`);

function detailOf(c) {
  const { s, f } = c;
  const parts = [];
  if (s <= N) {
    if (show >= 2 && s === OWN) {
      parts.push(f === scenario.ownStart ? "the vehicle's own transmission; it could not receive in this slot"
                                         : "not monitored: the vehicle was transmitting in this slot");
    } else if (show >= 1) {
      const hits = neighboursAt(s, f);
      if (!hits.length) parts.push(s === N ? "the packet is generated in this slot" : "no SCI decoded");
      for (const r of hits) {
        parts.push(`an SCI received at ${num(r.rsrpDbm, 1)} dBm, from a vehicle about ${dist(r.distance)} away; ` +
                   `it reserves ${slotName(r.slot + 100)}, ${subs(r.start, r.length)}`);
      }
    } else parts.push(s === N ? "the packet is generated in this slot" : "sensing window: step 2 shows the SCIs decoded");
  } else if (s > steps.hi) {
    parts.push(`after the selection window, which ends at n + ${steps.hi - N}`);
  } else {
    const i0 = (s - steps.lo) * steps.nStarts;
    if (show >= 2 && steps.hdSlots.has(s)) {
      parts.push(steps.undone ? "step 5 would exclude this slot, but step 5a restored every candidate"
                              : "step 5 excludes the whole slot");
    }
    const th = thresholdShown();
    if (show >= 1) {
      for (const o of occupiedAt(s, f)) {
        const r = scenario.neighbours[o.from];
        let t = `reserved by a vehicle about ${dist(r.distance)} away, received at ${num(o.rsrp, 1)} dBm`;
        if (show >= 3) t += o.rsrp >= th ? `, not below Th = ${num(th, 0)} dBm: it excludes the candidates it overlaps`
                                         : `, below Th = ${num(th, 0)} dBm: ignored`;
        parts.push(t);
      }
    }
    if (f >= steps.nStarts) parts.push(`no candidate starts here: a ${state.length}-subchannel candidate starts at subchannel ${steps.nStarts - 1} at most`);
    else if (show < 3) parts.push(`the candidate on ${subs(f, state.length)} is one of the ${MT} = ${steps.mTotal}`);
    else {
      const alive = maskShown()[i0 + f];
      const hd = steps.hdSlots.has(s) && !steps.undone;
      parts.push(`the candidate on ${subs(f, state.length)} ` + (alive ? `is in ${SA}` : hd ? "is excluded by step 5"
        : `is excluded by a reservation at or above ${num(th, 0)} dBm (step 6)`));
      if (alive && show >= 5 && heat) parts.push(`drawn ${plural(heat.counts[i0 + f], "time")} of ${heat.total}`);
    }
    if (show >= 5) {
      for (const [ch, who] of state.twin ? [[chosen, "vehicle A"], [chosenB, "vehicle B"]] : [[chosen, "the MAC"]]) {
        if (ch && ch.slot === s && ch.start === f) parts.push(`chosen by ${who}`);
      }
    }
  }
  const t = `${slotName(s)}, subchannel ${f}: ${parts.join("; ")}.`;
  return t.charAt(0).toUpperCase() + t.slice(1);
}

function showDetail(say = false) {
  const c = hover || cursor;
  const p = $("sel-detail");
  if (!c) {
    p.textContent = "Details of a cell appear here when it is selected with the pointer, or with the arrow keys once the grid has the focus.";
    p.classList.add("muted");
    return;
  }
  const t = detailOf(c);
  p.innerHTML = t;
  p.classList.remove("muted");
  if (say) announce(spoken(t));
}

function initialScroll() {
  const sc = $("sel-scroll");
  if (sc.scrollWidth <= sc.clientWidth + 1) { sc.scrollLeft = 0; return; }
  // steps 2-3 need n − 99 on screen; the others the start of the window, a quarter of the way in
  const x = xs(N + 1);
  sc.scrollLeft = (show === 0 || show >= 3) && x > sc.clientWidth / 2 ? x - sc.clientWidth / 4 : 0;
}

function keepInView(c) {
  const sc = $("sel-scroll");
  const a = xs(c.s) - 12, b = xs(c.s) + ws(c.s) + 12;
  if (a < sc.scrollLeft) sc.scrollLeft = a;
  else if (b > sc.scrollLeft + sc.clientWidth) sc.scrollLeft = b - sc.clientWidth;
}

// --------------------------------------------------------------------------- legend, counts, the reservations

function drawLegend() {
  const items = [["var(--cell-free)", "free", "inset 0 0 0 1px var(--border)"],
                 ["transparent", "selection window", "inset 0 0 0 1.5px var(--text-primary)"]];
  if (G && G.last > steps.hi) items.push(["var(--surface-2)", "after the window", "inset 0 0 0 1px var(--border)"]);
  if (show >= 1) {
    items.push(["linear-gradient(90deg, color-mix(in srgb, var(--series-2) 25%, var(--cell-free)), var(--series-2))",
                show >= 3 ? "SCI decoded (stronger colour: higher RSRP)" : "SCI decoded and its reservation (stronger colour: higher RSRP)"]);
  }
  if (show >= 2) {
    items.push(["var(--cell-own)", "the vehicle's own transmission"],
               ["repeating-linear-gradient(45deg, var(--text-muted) 0 1.5px, var(--surface-3) 1.5px 4px)", "not monitored"],
               ["var(--text-muted)", steps.undone ? "excluded by step 5 (undone by step 5a: dashed)" : "excluded by step 5"]);
  }
  if (show >= 3) {
    items.push(["var(--series-2)", "reservation with RSRP ≥ Th: excludes"],
               ["repeating-linear-gradient(45deg, var(--series-2) 0 1.5px, transparent 1.5px 4px)", "reservation with RSRP < Th: ignored", "inset 0 0 0 1px var(--series-2)"],
               ["var(--series-3)", heat && show >= 5 ? `candidate in ${SA} (bar height: times drawn)`
                 : `candidate in ${SA}${state.length > 1 ? " (marked on its lowest subchannel)" : ""}`]);
  }
  if (show >= 5) items.push(["transparent", state.twin ? "chosen by vehicle A and by vehicle B" : "resource chosen by the MAC", "inset 0 0 0 2px var(--text-primary)"]);
  $("sel-legend").replaceChildren(...items.map(([bg, label, shadow]) => {
    const li = document.createElement("li");
    const i = document.createElement("i");
    i.className = "swatch";
    i.style.background = bg;
    if (shadow) i.style.boxShadow = shadow;
    const s = document.createElement("span");
    s.innerHTML = label;
    li.append(i, s);
    return li;
  }));
}

const dbm = (v) => `${num(v, 0)} dBm`;
const plain = (v) => (Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : num(v, 2).replace(/0+$/, ""));
const pct = (v) => `${num(100 * v, 1)}%`;

// The counts of the configuration shown: [row id, label (HTML), value]; a row appears with the step that explains it.
function countRows() {
  const st = steps, th = thresholdShown(), surv = survivorsShown();
  const rows = [["total", `Candidates ${MT}`, `${st.nSlots} × ${st.nStarts} = ${st.mTotal}`]];
  if (show >= 1) rows.push(["occupied", "Reservations in the window", String(st.occupied.length)]);
  if (show >= 2) {
    rows.push(["hd", "Remaining after step 5", st.undone ? `${st.afterHalfDuplexCount} → ${st.mTotal} (5a)` : String(st.afterHalfDuplexCount)],
              ["need", XM, plain(state.x * st.mTotal)]);
  }
  if (show >= 4) {
    rows.push(["inc", "Increases of Th, step 7", String(st.rounds.length - 1)],
              ["th", "Th at the end", st.rounds.length > 1 ? `${num(state.th, 0)} → ${dbm(st.threshold)}` : dbm(st.threshold)]);
  }
  if (show >= 3) {
    rows.push(["above", "Reservations with RSRP ≥ Th", String(aboveAt(st, th))],
              ["surv", show >= 4 ? `|${SA}| reported to the MAC` : "Remaining after step 6", `${surv} (${Math.round(100 * surv / st.mTotal)}%)`]);
  }
  if (show >= 5) {
    if (state.twin) {
      rows.push(["same", "Draws with the same resource for A and B", `${pairs.same} of ${pairs.draws}`],
                ["inv", `1/|${SA}|`, st.survivors ? pct(1 / st.survivors) : "–"]);
    } else {
      rows.push(["chosen", "Resource chosen (one draw)", chosen ? `n + ${chosen.slot - N}, sc ${chosen.start}` : "–"]);
      if (heat) {
        const drawn = heat.counts.filter((_, i) => st.survivorsMask[i]);
        rows.push(["heat", `Draws per resource of ${SA} in ${heat.total}`, `${Math.min(...drawn)} to ${Math.max(...drawn)}`]);
      }
    }
  }
  return rows;
}

function renderCounts() {
  $("sel-counts-body").replaceChildren(...countRows().map(([id, k, v]) => {
    const tr = document.createElement("tr");
    tr.dataset.row = id;
    const th = document.createElement("th");
    th.scope = "row";
    th.innerHTML = k;
    const td = document.createElement("td");
    td.textContent = v;
    tr.append(th, td);
    return tr;
  }));
  const note = $("sel-rounds");
  if (show >= 4 && steps.rounds.length > 1) {
    const r = steps.rounds;
    note.textContent = `Step 6 at Th = ${r.map((q) => num(q.threshold, 0)).join(", ")} dBm leaves ` +
      `${r.map((q) => q.survivors).join(", ")} candidates.`;
    note.hidden = false;
  } else note.hidden = true;
}

// The reservations that fall in the window, as a table (written when it is open).
function renderTable() {
  const det = $("sel-table");
  $("sel-table-count").textContent = String(steps.occupied.length);
  if (!det.open) return;
  const th = thresholdShown();
  const withTh = show >= 3;
  const rows = [...steps.occupied].sort((a, b) => a.slot - b.slot || a.start - b.start);
  const t = document.createElement("table");
  t.innerHTML = `<caption class="sr-only">The reservations that fall in the selection window</caption>
    <thead><tr><th scope="col">Slot</th><th scope="col">Subchannels</th><th scope="col">RSRP (dBm)</th>
    <th scope="col">Distance</th>${withTh ? `<th scope="col">At Th = ${num(th, 0)} dBm</th>` : ""}</tr></thead>`;
  const tb = document.createElement("tbody");
  for (const o of rows) {
    const tr = document.createElement("tr");
    const cells = [`n + ${o.slot - N}`, o.length > 1 ? `${o.start}–${o.start + o.length - 1}` : String(o.start),
                   num(o.rsrp, 1), dist(scenario.neighbours[o.from].distance)];
    if (withTh) cells.push(o.rsrp >= th ? "excludes" : "ignored");
    cells.forEach((v, j) => {
      const c = document.createElement(j ? "td" : "th");
      if (!j) c.scope = "row";
      c.textContent = v;
      tr.appendChild(c);
    });
    tb.appendChild(tr);
  }
  t.appendChild(tb);
  if (!rows.length) {
    const p = document.createElement("p");
    p.textContent = "No reservation falls in the window.";
    $("sel-table-body").replaceChildren(p);
  } else {
    const wrap = document.createElement("div");
    wrap.className = "table-scroll";
    wrap.appendChild(t);
    $("sel-table-body").replaceChildren(wrap);
  }
}

// The procedure diagram: the parts that the current step explains are filled (data-step = the lesson step).
function renderFlow(i) {
  document.querySelectorAll("#sel-flow [data-step]").forEach((g) => g.classList.toggle("on", g.dataset.step === String(i + 1)));
}

function update() { compute(); draw(); renderCounts(); renderTable(); }

// --------------------------------------------------------------------------- steps and controls

$("k").max = String(KMAX);
const sliders = {
  k: slider($("k"), (v) => `${v} neighbours`, (v) => String(v)),
  t2: slider($("t2"), (v) => (v > 99 ? "100 ms: the window ends at n + 99, with the 100 ms budget" : `${v} ms`),
                      (v) => `${v} ms`),
  th: slider($("th"), (v) => `${num(v, 0)} dBm`),
};

function syncControls() {
  for (const id of ["k", "t2", "th"]) sliders[id].set(state[id]);
  document.querySelectorAll(".segmented").forEach((seg) => {
    seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(String(state[seg.dataset.key]) === b.dataset.value)));
  });
  document.querySelectorAll('[data-sel="twin"]').forEach((b) => b.setAttribute("aria-pressed", String(state.twin)));
}

function apply(changes) {
  Object.assign(state, changes);
  syncControls();
  update();
}

// The step sets in a sentence, for the line above the controls and the announcements of lesson.js.
function describe(s) {
  return `${s.k} neighbours, T2 = ${s.t2} ms, initial threshold ${num(s.th, 0)} dBm, X = ${Math.round(s.x * 100)}%, ` +
    `${s.length}-subchannel packets`;
}

for (const id of ["k", "t2", "th"]) {
  $(id).addEventListener("input", (e) => {
    state[id] = Number(e.target.value);
    update();
  });
}
document.querySelectorAll(".segmented").forEach((seg) => {
  seg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    apply({ [seg.dataset.key]: Number(b.dataset.value) });
  });
});

// step 6: draw again, draw 200 times, a second vehicle with the same view
function choose(kind) {
  if (show < 5) return;
  if (kind === "repick") {
    state.pickSeed++;
    heat = null;
    compute();
    if (state.twin) { pairs.draws++; if (sameChoice(chosen, chosenB)) pairs.same++; }
  } else if (kind === "many") {
    if (!steps.survivors) return;
    const r = rng(state.pickSeed * 104729 + (heat ? heat.total : 0) + pairs.draws);
    if (state.twin) {
      for (let k = 0; k < 200; k++) { pairs.draws++; if (sameChoice(pick(steps, r), pick(steps, r))) pairs.same++; }
    } else {
      heat ??= { total: 0, counts: new Array(steps.mTotal).fill(0) };
      for (let k = 0; k < 200; k++) {
        const c = pick(steps, r);
        heat.counts[(c.slot - steps.lo) * steps.nStarts + c.start]++;
      }
      heat.total += 200;
    }
  } else if (kind === "twin") {
    state.twin = !state.twin;
    heat = null;
    resetPairs();
    syncControls();
  }
  draw();
  renderCounts();
  const say = state.twin
    ? `Vehicles A and B chose the same resource in ${pairs.same} of ${pairs.draws} draws; 1 in ${steps.survivors} is ${pct(1 / steps.survivors)}.`
    : kind === "many" && heat ? `${heat.total} draws: each of the ${steps.survivors} resources was drawn between ${Math.min(...heat.counts.filter((_, i) => steps.survivorsMask[i]))} and ${Math.max(...heat.counts)} times.`
    : chosen ? `Chosen: slot n + ${chosen.slot - N}, ${subs(chosen.start, state.length)}.` : "No candidate remains.";
  announce(say);
}
document.querySelector("main").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-sel]");
  if (b) choose(b.dataset.sel);
});

// the grid: tap, click or arrow keys select a cell; its details are written under the grid
const scroller = $("sel-scroll");
const eventCell = (e) => {
  const svg = $("sel-grid").firstElementChild;
  if (!svg || !G) return null;
  const r = svg.getBoundingClientRect();
  return cellAt(e.clientX - r.left, e.clientY - r.top);
};
scroller.addEventListener("pointermove", (e) => {
  if (e.pointerType !== "mouse") return;
  const c = eventCell(e);
  if ((c && hover && c.s === hover.s && c.f === hover.f) || (!c && !hover)) return;
  hover = c;
  drawOverlay();
  showDetail();
});
scroller.addEventListener("pointerleave", () => { if (!hover) return; hover = null; drawOverlay(); showDetail(); });
scroller.addEventListener("click", (e) => {
  const c = eventCell(e);
  if (!c) return;
  cursor = c;
  hover = null;
  drawOverlay();
  showDetail();
});
scroller.addEventListener("focus", () => {
  if (cursor || !G) return;
  cursor = clampCell({ s: steps.lo, f: F - 1 });
  drawOverlay();
  showDetail();
});
scroller.addEventListener("keydown", (e) => {
  if (!G || e.altKey || e.ctrlKey || e.metaKey) return;
  const moves = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1], PageDown: [-10, 0], PageUp: [10, 0] };
  const c = cursor || { s: steps.lo, f: F - 1 };
  let next;
  if (e.key in moves) next = { s: c.s + moves[e.key][0], f: c.f + moves[e.key][1] };
  else if (e.key === "Home") next = { s: G.first, f: c.f };
  else if (e.key === "End") next = { s: G.last, f: c.f };
  else if (e.key === "Escape" && cursor) { cursor = null; drawOverlay(); showDetail(); e.preventDefault(); return; }
  else return;
  e.preventDefault();
  cursor = clampCell(next);
  hover = null;
  drawOverlay();
  showDetail(true);
  keepInView(cursor);
});

$("sel-table").addEventListener("toggle", () => renderTable());
document.addEventListener("themechange", () => draw());
let lastWidth = 0;
new ResizeObserver(() => {
  const w = scroller.clientWidth;
  if (w === lastWidth || !steps) return;
  lastWidth = w;
  draw();
}).observe(scroller);

// --------------------------------------------------------------------------- the numbers of the text
// Every number of the step texts that comes from the lab carries data-check="<step>[ <json changes>]:<quantity>",
// e.g. data-check='5 {"x":0.2}:firstRound': the set of that step (1-based), with the changes, on the road of the
// lab. They are compared with the model on load and a difference is reported in the console, so that a change of
// the model or of the road cannot leave the text behind unnoticed.

const words = (list) => (list.length > 1 ? `${list.slice(0, -1).join(", ")} and ${list[list.length - 1]}` : String(list[0]));
const QUANTITIES = {
  k: (st, p) => p.k, nSlots: (st) => st.nSlots, nStarts: (st) => st.nStarts, mTotal: (st) => st.mTotal,
  afterHd: (st) => st.afterHalfDuplexCount, hdSlots: (st) => st.hdSlots.size,
  occupied: (st) => st.occupied.length, above: (st) => aboveAt(st, st.threshold), survivors: (st) => st.survivors,
  increases: (st) => st.rounds.length - 1, rounds: (st) => words(st.rounds.map((r) => r.survivors)),
  roundTh: (st) => words(st.rounds.map((r) => num(r.threshold, 0))),
  firstRound: (st) => st.rounds[0].survivors, need: (st, p) => plain(p.x * st.mTotal), invS: (st) => pct(1 / st.survivors),
  oldTx: () => `n − ${N - scenario.ownTx[1]}`, oldTx2: () => `n − ${N - scenario.ownTx[0]}`,
  reach: (st, p) => dist(reachOf(p.th)),
};

function checkText() {
  const bad = [];
  const box = document.createElement("div");
  for (const st of STEPS) {
    box.innerHTML = st.html;
    for (const e of box.querySelectorAll("[data-check]")) {
      const m = /^(\d+)(?:\s+(\{.*\}))?:(\w+)$/.exec(e.dataset.check);
      const base = m && STEPS[Number(m[1]) - 1];
      if (!m || !base || !QUANTITIES[m[3]]) { bad.push(`${e.dataset.check}: not understood`); continue; }
      const p = { ...base.set, ...(m[2] ? JSON.parse(m[2]) : {}) };
      const want = String(QUANTITIES[m[3]](run(p), p)).replace(/-/g, "−");
      const have = e.textContent.replace(/ /g, " ").replace(/\s+/g, " ").trim();
      if (have !== want) bad.push(`${e.dataset.check}: the text says "${have}", the lab gives "${want}"`);
    }
  }
  if (bad.length) console.warn(`Lesson 2: ${bad.length} number(s) of the text differ from the lab:\n` + bad.join("\n"));
  return bad;
}

// --------------------------------------------------------------------------- start

scenario = makeScenario();
const lesson = createLesson({
  id: "choosing-a-resource", steps: STEPS, apply, state, describe, recap: RECAP, recapTitle: "Summary",
  onStep: (i, st) => {
    show = st.show;
    scrollOnDraw = true;
    hover = cursor = null;
    renderFlow(i);
    syncControls();
    if (!st.set) update();
  },
});
const bad = checkText();
// for the console and dev/ checks: the model of the lab
window.lessonSelect = { run, makeScenario, STEPS, checkText, mismatches: bad.length, lesson, steps: () => steps };
