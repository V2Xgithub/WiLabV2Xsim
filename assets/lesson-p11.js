// Lesson 4, "Listen before talking: IEEE 802.11p": the steps, the lab (a timeline, a road and a table of results)
// and the curve.
import { P11Mac, BACKOFF, RX, TX, PATH_LOSS } from "./p11.js";
import { lineChart } from "./chart.js";
import { loadInto, fmt, pct, plural, announce } from "./site.js";
import { createLesson, slider, watchVisible } from "./lesson.js";

const AIFS = 110000, SLOT = 13000;                    // ns
const SPACING = 25;                                   // m, road
const PAIR = 12;                                      // road rows: 12 × 25 m = 300 m behind and ahead
const ROAD_MIN = 2 * PAIR + 1;                        // 25 vehicles: the fewest with both rows on the road
const FAST = { window: 60e6, speed: 25e6 };           // 'Faster': 60 ms shown, 25 ms of channel time per second
const RECORD_NS = FAST.window;                        // timelines are kept for the widest window only
const SEED = 5;

// The marks of the timeline, as swatches for the legend and the step text (the canvas draws the same).
const SW = {
  aifs: "background:var(--cell-aifs);box-shadow:inset 0 0 0 1px var(--cell-aifs-line)",
  backoff: "background:var(--cell-tx)",
  frozen: "background:repeating-linear-gradient(135deg,var(--text-muted) 0 1px,var(--cell-aifs) 1px 4px);" +
    "box-shadow:inset 0 0 0 1px var(--cell-aifs-line)",
  tx: "background:var(--cell-own)",
  rx: "height:6px;background:var(--surface-1);box-shadow:inset 0 0 0 1px var(--cell-own)",
  overlap: "background:repeating-linear-gradient(45deg,var(--surface-1) 0 1px,transparent 1px 4px)," +
    "repeating-linear-gradient(135deg,var(--surface-1) 0 1px,transparent 1px 4px),var(--cell-collision)",
};
const sw = (k) => `<i class="swatch" style="${SW[k]};vertical-align:${k === "rx" ? "2px" : "-1px"}" aria-hidden="true"></i>`;

// One access in microseconds (frames not to scale): A sends; B and C freeze with 5 slots left, wait AIFS,
// count the same 5 slots and send in the same slot. Drawn with the tokens; the caption says it in words.
const ANATOMY = `<figure class="anatomy" style="margin:12px 0">
  <svg viewBox="0 0 400 138" style="display:block;width:100%;max-width:520px;height:auto" aria-hidden="true" font-size="12">
    <defs>
      <pattern id="anat-hatch" patternUnits="userSpaceOnUse" width="4" height="4">
        <rect width="4" height="4" fill="var(--cell-aifs)"/>
        <path d="M-1,1 l2,-2 M0,4 l4,-4 M3,5 l2,-2" stroke="var(--text-muted)" stroke-width="1"/>
      </pattern>
      <pattern id="anat-cross" patternUnits="userSpaceOnUse" width="5" height="5">
        <rect width="5" height="5" fill="var(--cell-collision)"/>
        <path d="M0,0 l5,5 M5,0 l-5,5" stroke="var(--surface-1)" stroke-width="1"/>
      </pattern>
    </defs>
    <g fill="var(--text-secondary)">
      <text x="6" y="27">A</text><text x="6" y="71">B</text><text x="6" y="101">C</text>
    </g>
    <rect x="22" y="15" width="90" height="16" rx="2" fill="var(--cell-own)"/>
    <text x="62" y="27" text-anchor="middle" fill="var(--surface-1)">frame, 448 µs</text>
    <g stroke="var(--surface-1)" stroke-width="1.5"><path d="M106,13 l-4,20 M110,13 l-4,20"/></g>
    <text x="167" y="51" text-anchor="middle" fill="var(--text-secondary)">AIFS, 110 µs</text>
    <text x="254" y="51" text-anchor="middle" fill="var(--text-secondary)">5 slots, 65 µs</text>
    <g>
      <rect x="22" y="60" width="90" height="14" fill="url(#anat-hatch)" stroke="var(--cell-aifs-line)"/>
      <rect x="26" y="62" width="12" height="10" rx="2" fill="var(--surface-1)"/>
      <text x="32" y="71" text-anchor="middle" fill="var(--text-primary)" font-weight="600" font-size="10">5</text>
      <rect x="112.5" y="60.5" width="109" height="13" fill="var(--cell-aifs)" stroke="var(--cell-aifs-line)"/>
      <rect x="222" y="60" width="65" height="14" fill="var(--cell-tx)"/>
      <rect x="287" y="58" width="90" height="18" rx="2" fill="url(#anat-cross)"/>
    </g>
    <g>
      <rect x="22" y="90" width="90" height="14" fill="url(#anat-hatch)" stroke="var(--cell-aifs-line)"/>
      <rect x="26" y="92" width="12" height="10" rx="2" fill="var(--surface-1)"/>
      <text x="32" y="101" text-anchor="middle" fill="var(--text-primary)" font-weight="600" font-size="10">5</text>
      <rect x="112.5" y="90.5" width="109" height="13" fill="var(--cell-aifs)" stroke="var(--cell-aifs-line)"/>
      <rect x="222" y="90" width="65" height="14" fill="var(--cell-tx)"/>
      <rect x="287" y="88" width="90" height="18" rx="2" fill="url(#anat-cross)"/>
    </g>
    <g fill="var(--text-primary)" font-size="10" text-anchor="middle">
      <text x="228.5" y="71">5</text><text x="241.5" y="71">4</text><text x="254.5" y="71">3</text><text x="267.5" y="71">2</text><text x="280.5" y="71">1</text>
      <text x="228.5" y="101">5</text><text x="241.5" y="101">4</text><text x="254.5" y="101">3</text><text x="267.5" y="101">2</text><text x="280.5" y="101">1</text>
    </g>
    <g stroke="var(--surface-1)" stroke-width="1">
      <path d="M235,60 v14 M248,60 v14 M261,60 v14 M274,60 v14 M235,90 v14 M248,90 v14 M261,90 v14 M274,90 v14"/>
    </g>
    <g stroke="var(--surface-1)" stroke-width="1.5"><path d="M358,56 l-4,22 M362,56 l-4,22 M358,86 l-4,22 M362,86 l-4,22"/></g>
    <g stroke="var(--text-muted)" stroke-width="1">
      <path d="M22,116 H380 M112,112 v8 M222,112 v8 M287,112 v8"/>
    </g>
    <g fill="var(--text-secondary)" text-anchor="middle">
      <text x="112" y="133">0</text><text x="222" y="133">110</text><text x="287" y="133">175 µs</text>
    </g>
  </svg>
  <figcaption>One access in microseconds (frames not to scale). A transmits; B and C, counting down, detect its
    frame and freeze with 5 slots left. When it ends, both wait AIFS, count their 5 slots and transmit 175 µs after
    it, in the same slot: their frames overlap, and neither is decoded.</figcaption>
</figure>`;

const STEPS = [
  {
    title: "Listen, wait, talk", set: { scenario: "point", n: 2, speed: "slow" },
    html: `<h3>Listen, wait, talk</h3>
      <p>Two vehicles at the same point. A vehicle with a packet first listens: <dfn data-term="cca">clear channel
      assessment</dfn>. Once the channel is idle it waits an <dfn data-term="aifs">AIFS</dfn> ${sw("aifs")}
      (32&nbsp;µs&nbsp;+&nbsp;6&nbsp;×&nbsp;13&nbsp;µs&nbsp;=&nbsp;110&nbsp;µs), then counts down a random
      <dfn data-term="backoff">backoff</dfn> ${sw("backoff")} of 0 to 15 slots of 13&nbsp;µs: the number on the bar
      is the slots left. At zero it transmits ${sw("tx")} the packet as one frame: 32&nbsp;µs of preamble, an
      8&nbsp;µs SIGNAL field and 51 OFDM symbols of 8&nbsp;µs for 300 bytes, 448&nbsp;µs in all.</p>
      <p>AIFSN&nbsp;=&nbsp;6 and a window of 15 are the parameters of the best-effort access category (AC_BE). The other
      vehicle detects the preamble, locks on the frame and decodes it ${sw("rx")}. The lab skips the long idle times
      between packets, so you only see the action.</p>
      <p class="note"><b>A simplification.</b> The standard draws a backoff only when the packet finds the channel
      busy, or after the vehicle's own frame (post-backoff); on an idle channel it transmits as soon as the channel
      has been idle for AIFS. The simulator, like its MATLAB origin, always draws one, and so does the lab. A packet
      that finds the channel busy draws a backoff in both.</p>`,
  },
  {
    title: "Wait your turn", set: { scenario: "point", n: 80, speed: "slow" },
    html: `<h3>Wait your turn: frozen counters</h3>
      <p>Eighty vehicles; the rows follow those that have a packet to send. When a frame starts, every vehicle that is
      counting down detects it and <i>freezes</i> its counter ${sw("frozen")}: the number is the slots it has left.
      When the channel is idle again, it waits a new AIFS and resumes from where it stopped: whoever has the fewest
      slots left goes next.</p>
      <p>A vehicle with 5 slots left when another frame starts transmits AIFS&nbsp;+&nbsp;5 slots
      =&nbsp;110&nbsp;+&nbsp;65&nbsp;=&nbsp;175&nbsp;µs after that frame ends, if no other frame starts in the
      meantime. The counter is not drawn again: a vehicle that has waited longer keeps its advantage.
      <a href="#step-3">Step&nbsp;3</a> draws it in microseconds.</p>`,
  },
  {
    title: "Same slot", set: { scenario: "point", n: 150, speed: "slow" },
    html: `<h3>Same slot: collisions</h3>
      <p>150 vehicles, all at the same point: everybody hears everybody, yet frames still overlap ${sw("overlap")}.
      Two vehicles whose counters reach zero in the same 13&nbsp;µs slot cannot hear each other in time, and both
      transmit. With equal powers neither frame is decoded: a <dfn data-term="collision">collision</dfn>.</p>
      ${ANATOMY}
      <p>In broadcast nobody acknowledges a frame, so the senders never learn about
      it: no retransmission, and the <dfn data-term="contention-window">contention window</dfn> stays at 15 instead of
      doubling as in unicast Wi-Fi.</p>
      <p>Two vehicles that draw a new backoff at the end of the same frame collide with probability 1/16, about 6%:
      each draws one of 16 values (0 to 15). With more vehicles waiting, the chance that some pair collides grows
      quickly: the row <i>Frames that overlap</i> of the table reads about 14% with 150 vehicles, under 2% with 40.
      <button type="button" class="act" data-toggle="n" data-values="[40,150]"
      data-flash="#row-overlap">Vehicles: 40 / 150</button></p>`,
  },
  {
    title: "Hidden vehicles", set: { scenario: "road", n: 80, speed: "slow" },
    html: `<h3>Hidden vehicles</h3>
      <p>Now 80 vehicles stand 25&nbsp;m apart on a 2&nbsp;km road. To make hidden vehicles appear on such a short
      road, this lab uses WINNER+&nbsp;B1, the urban street model of TR&nbsp;36.885, where the signal weakens with the
      fourth power of distance beyond about 20&nbsp;m. With the 3GPP highway model of
      <a href="one-link.html">lesson 5</a> a frame carries several kilometres.</p>
      <p>Here a frame is detected up to about 530&nbsp;m away and decoded up to about 380&nbsp;m (the two shaded bands
      on the road). In between, frames are heard but not understood: they freeze counters and cost waiting time, and
      bring no information.</p>
      <p>Two vehicles farther apart than 530&nbsp;m cannot hear each other: each may transmit while the other does,
      and a vehicle between them receives both frames on top of each other. They are
      <dfn data-term="hidden-vehicle">hidden vehicles</dfn>. The lab has run on to such a collision at the followed
      vehicle and paused: the two senders are ringed on the road, their frames outlined in the channel row. Press Play
      to go on, or run to the next one: the same two vehicles often collide again a few periods later, since nothing
      moves them apart.</p>
      <p><button type="button" class="act" data-hidden>Run to the next hidden collision</button></p>
      <p>The rows of the timeline show the vehicles 300&nbsp;m behind and 300&nbsp;m ahead of the followed vehicle.
      They are 600&nbsp;m apart, beyond the 530&nbsp;m at which a frame is detected, so neither freezes for the
      other: each counts down while the other transmits. The followed vehicle, between them, receives each at
      −90&nbsp;dBm, 4.9&nbsp;dB above the noise, enough to decode it alone (0.9&nbsp;dB is needed); when their frames
      overlap for more than about half of their length, it decodes neither. When one of them transmits, the followed
      vehicle's row shows a reception and the other's shows none: if it is counting down, it keeps counting.</p>`,
  },
  {
    title: "Too much traffic", set: { scenario: "point", n: 300, speed: "slow" },
    html: `<h3>Too much traffic: collisions, not queues</h3>
      <p>300 vehicles at one point. Every one wants 448&nbsp;µs every 100&nbsp;ms: 134&nbsp;ms of frames in every
      100&nbsp;ms.</p>
      <p>The channel cannot carry them, yet the packets do not queue: almost every one goes on air within a few
      milliseconds, but many go on air together. The waiting vehicles freeze counters drawn from only 16 values;
      after each frame, those with the lowest counter reach zero in the same slot and transmit together, and since
      broadcast has no acknowledgement, the window never doubles to spread them out.</p>
      <p>The table shows it: about 69% of the frames overlap, none is dropped, and the mean
      <dfn data-term="delay">delay</dfn> is about 3.4&nbsp;ms. The <dfn data-term="prr">packet reception ratio</dfn>
      collapses to 0.31, in the lab as in the simulator (the curve below). A packet is dropped only if it cannot go on
      air within its 100&nbsp;ms delay budget, which does not happen here.</p>`,
  },
  {
    title: "The curve", set: null,
    html: `<h3>The whole curve</h3>
      <p>Below the lab, the results of the simulator on the same scenarios: the packet reception ratio against the number
      of vehicles at one point, or against the distance on the road. The ring is what your browser measured.</p>
      <p>Set <button type="button" class="act" data-set='{"scenario":"point","n":150}'>one point, 150 vehicles</button>
      or <button type="button" class="act" data-set='{"scenario":"road","n":80}'>the road, 80 vehicles</button>.</p>
      <p>Compare with <a href="sharing-the-channel.html">lesson 1</a>: 802.11p avoids collisions by listening just
      before talking, NR Mode&nbsp;2 by announcing reservations ahead. The first reacts to what is on air now, the second
      plans, and loses when the plan is not seen by everyone.</p>
      <p><a href="#curve-title" data-scroll>Go to the curve ↓</a></p>`,
  },
];

// What a learner should take away, one item per goal.
const RECAP = [
  `To get the channel a vehicle senses it, waits AIFS&nbsp;=&nbsp;32&nbsp;+&nbsp;6&nbsp;×&nbsp;13&nbsp;=&nbsp;110&nbsp;µs,
   counts down a backoff of 0 to 15 slots of 13&nbsp;µs and sends its frame: 448&nbsp;µs for 300 bytes at MCS&nbsp;2.
   The standard skips the backoff on a channel that has been idle; the simulator and the lab always draw one.`,
  `A frame on air freezes every counter; after it each vehicle waits a new AIFS and resumes, so the one with the
   fewest slots left goes first. Counters that reach zero in the same slot collide: 1/16 for two fresh draws, and
   with no acknowledgement the window stays at 15.`,
  `Two vehicles farther apart than the detection range (about 530&nbsp;m on the lesson's road) cannot hear each
   other, and a vehicle between them receives both frames at once. Between about 380 and 530&nbsp;m frames are
   detected but not decoded.`,
  `Overload makes frames overlap, not queue: with 300 vehicles at one point (134&nbsp;ms of frames per 100&nbsp;ms)
   about 69% of the frames overlap, none is dropped, and the PRR falls to 0.31.`,
];

const state = { scenario: "point", n: 2, speed: "slow" };
let mac = null, followed = 0, lanes = [], positions = [], playing = true, data = null, chart = null;
let rows = [], rowSeen = [];                          // at one point: the vehicles in the rows
let ranges = { detect: 0, decode: 0 };                // m, on the road: where a frame is detected, decoded
let hidden = null;                                    // the hidden collision the lab paused at: {frames, note}
let note = null;                                      // a message for the status line: {text, until}
let autoPaused = false;                               // the lab, not the learner, paused (at a hidden collision)
let labelW = 74;
const $ = (id) => document.getElementById(id);

// --------------------------------------------------------------------------- the model

function build() {
  const n = state.n;
  hidden = null;
  note = null;
  if (state.scenario === "point") {
    positions = new Array(n).fill(0);
    followed = 0;
    lanes = Array.from({ length: n }, (_, i) => i);   // recorded; the rows show the active ones
    rows = n <= 8 ? lanes.slice() : new Array(8).fill(-1);
    rowSeen = new Array(rows.length).fill(-Infinity);
  } else {
    positions = Array.from({ length: n }, (_, i) => i * SPACING);
    followed = Math.floor(n / 2);
    lanes = [followed - PAIR, followed, followed + PAIR].filter((i) => i >= 0 && i < n);
  }
  mac = new P11Mac({ positions, pathLoss: state.scenario === "point" ? "constant" : "winner_b1", seed: SEED,
                     followed, record: [], warmupMs: 1000 });
  // 5 s: past the first second, when vehicles join, and 4 s of statistics. Only the end is recorded.
  const T = 5000e6;
  mac.runUntil(T - RECORD_NS);
  mac.startRecording(lanes);
  mac.runUntil(T);
  toBusyInstant();
  ranges = state.scenario === "road" ? rangesOf(mac) : { detect: 0, decode: 0 };
  measureLabels();
  createRoad();
  renderLegend();
}

// The distances at which a frame is detected (preamble above -100 dBm) and decoded (SNR above the threshold).
function rangesOf(m) {
  const pl = PATH_LOSS.winner_b1, rx = (d) => 29 - pl(d);           // dBm: 23 dBm + 6 dB of antenna gains
  const noiseDbm = 10 * Math.log10(m.noise), thrDb = 10 * Math.log10(m.thr), heardDbm = 10 * Math.log10(m.heardMw);
  const last = (ok) => { let lo = 1, hi = 10000; while (hi - lo > 0.5) { const mid = (lo + hi) / 2; if (ok(mid)) lo = mid; else hi = mid; } return lo; };
  return { detect: last((d) => rx(d) >= heardDbm), decode: last((d) => rx(d) - noiseDbm >= thrDb) };
}

// Step 1 opens with two vehicles and 100 ms between packets: if nothing is in view, run to the end of the next
// frame, so the window shows a whole access.
function toBusyInstant() {
  const last = mac.frames[mac.frames.length - 1];
  if (last && last.end > mac.now - 0.8 * span()) return;
  const limit = mac.now + 1e9;
  while (mac.now < limit && mac.heap.size && mac.frames[mac.frames.length - 1] === last) mac.runUntil(mac.heap.peek().t);
  const f = mac.frames[mac.frames.length - 1];
  if (f && f !== last) mac.runUntil(f.end + 0.5e6);
}

// Run on to the next hidden collision at the followed vehicle: a frame it could decode alone and lost, because
// a vehicle that the sender cannot detect transmitted at the same time. Pause just after both frames end.
function runToHidden(limitNs = 3e9) {
  if (state.scenario !== "road" || !mac) return;
  const len = positions[positions.length - 1];
  const g = mac.gain, F = followed;
  if (len <= ranges.detect) {
    showNote(`On a road of ${len} m every vehicle detects every other: none is hidden. Hidden vehicles need a ` +
      `road longer than about ${round10(ranges.detect)} m.`);
    drawLab();
    return;
  }
  const decodable = (s) => s !== F && g[s][F] / mac.noise >= mac.thr;
  const seen = new WeakSet(mac.frames);
  const end = mac.now + limitNs;
  let found = null;
  while (!found && mac.now < end) {
    mac.runUntil(mac.now + 0.25e6);
    for (const f of mac.frames) {
      if (seen.has(f) || f.end > mac.now) continue;
      seen.add(f);
      if (!f.heard || f.okF || !decodable(f.t)) continue;
      // exactly one other frame that the followed vehicle detects overlaps it (not its own), from a hidden sender
      const others = mac.frames.filter((o) => o !== f && o.heard && o.start < f.end && f.start < o.end);
      const h = others.length === 1 ? others[0] : null;
      if (h && h.t !== F && g[f.t][h.t] < mac.heardMw) { found = [f, h]; break; }
    }
  }
  if (!found) {
    showNote("No hidden collision at the followed vehicle in the next 3 s of channel time.");
    drawLab();
    return;
  }
  const [f, h] = found;
  mac.runUntil(Math.max(f.end, h.end, mac.now) + 0.5e6);
  autoPaused = playing || autoPaused;
  hidden = {
    frames: found,
    note: `Paused at a hidden collision: the followed vehicle lost a frame from ${where(f.t, F)}, which it could ` +
      `decode alone, because the vehicle ${where(h.t, F)} transmitted at the same time. The two senders are ` +
      `${Math.abs(positions[h.t] - positions[f.t])} m apart, beyond the ${round10(ranges.detect)} m at which they ` +
      `detect each other.`,
  };
  const was = autoPaused;
  setPlaying(false, false);
  autoPaused = was;
  drawLab();
  renderStats();
  announce(hidden.note);
}

const round10 = (m) => Math.round(m / 10) * 10;
// where vehicle s is, seen from vehicle r: '125 m ahead'
function where(s, r) {
  const d = positions[s] - positions[r];
  return `${Math.abs(d)} m ${d < 0 ? "behind" : "ahead"}`;
}

// --------------------------------------------------------------------------- the timeline

// theme colours, read once and again after a theme change
let C = null;
function colors() {
  if (C) return C;
  const cs = getComputedStyle(document.documentElement);
  const v = (name) => cs.getPropertyValue(name).trim();
  C = { bg: v("--surface-1"), grid: v("--grid"), aifs: v("--cell-aifs"), aifsLine: v("--cell-aifs-line"),
        bo: v("--cell-tx"), tx: v("--cell-own"), col: v("--cell-collision"), hatch: v("--text-muted"),
        text: v("--text-secondary"), strong: v("--text-primary"), font: getComputedStyle(document.body).fontFamily };
  return C;
}

// the plot width of the timeline, and the window it shows: 4 ms in slow motion (2 ms on narrow screens)
function plotWidth() { return Math.max(($("timeline").clientWidth || 600) - labelW - 4, 50); }
function span() { return state.speed === "fast" ? FAST.window : plotWidth() < 480 ? 2e6 : 4e6; }
function speed() { return state.speed === "fast" ? FAST.speed : span() / 2.5; }   // slow: the window in 2.5 s

function rowLabel(node) {
  if (state.scenario === "point") return `vehicle ${node + 1}`;
  return node === followed ? "followed" : where(node, followed);
}

function measureLabels() {
  const ctx = $("timeline").getContext("2d");
  ctx.font = `11px ${colors().font}`;
  const sample = state.scenario === "point" ? [`vehicle ${state.n}`] : lanes.map(rowLabel);
  labelW = Math.ceil(Math.max(...["channel", ...sample].map((s) => ctx.measureText(s).width))) + 14;
}

function drawTimeline() {
  const canvas = $("timeline"), c = colors();
  const dpr = window.devicePixelRatio || 1;
  const W = canvas.clientWidth || 600, rowH = 20;
  const point = state.scenario === "point";
  const { list: shown, active } = point ? assignRows() : { list: lanes, active: null };
  const H = (shown.length + 1) * rowH + 6;
  if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    canvas.style.height = H + "px";
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.fillStyle = c.bg;
  ctx.fillRect(0, 0, W, H);
  const sp = span(), t1 = mac.now, t0 = t1 - sp, plotW = W - labelW - 4;
  const x = (t) => labelW + ((t - t0) / sp) * plotW;
  const pxPerSlot = (SLOT / sp) * plotW;
  ctx.textBaseline = "middle";
  // quarters of the window, under everything
  ctx.fillStyle = c.grid;
  for (let k = 0; k <= 4; k++) ctx.fillRect(Math.round(labelW + (k * plotW) / 4) - (k === 4 ? 1 : 0), 0, 1, H);
  const marked = new Set(hidden ? hidden.frames : []);
  // the channel as the followed vehicle hears it
  const y0 = 3;
  ctx.font = `11px ${c.font}`;
  ctx.fillStyle = c.text;
  ctx.fillText("channel", 6, y0 + rowH / 2);
  ctx.fillStyle = c.grid;
  ctx.fillRect(labelW, y0 + rowH / 2 - 0.5, plotW, 1);
  for (const f of mac.frames) {
    if (f.end <= t0 || !f.heard) continue;
    const a = x(Math.max(f.start, t0)), b = x(Math.min(f.end, t1));
    if (b > a) frameBar(ctx, a, y0 + 3, b - a, rowH - 6, f.overlapHere, marked.has(f), c);
  }
  // the vehicles
  shown.forEach((node, k) => {
    const y = y0 + (k + 1) * rowH;
    ctx.fillStyle = c.grid;
    ctx.fillRect(labelW, y + rowH / 2 - 0.5, plotW, 1);
    if (node < 0 || (active && !active.has(node))) return;          // an empty row: no label
    ctx.font = `${node === followed && !point ? "600 " : ""}11px ${c.font}`;
    ctx.fillStyle = node === followed && !point ? c.strong : c.text;
    ctx.fillText(rowLabel(node), 6, y + rowH / 2);
    const tl = mac.timeline.get(node) || [];
    for (let i = 0; i < tl.length; i++) {
      const e = tl[i], tNext = i + 1 < tl.length ? tl[i + 1].t : t1;
      if (tNext <= t0) continue;
      const a = Math.max(e.t, t0), b = Math.min(tNext, t1);
      if (b <= a) continue;
      if (e.state === BACKOFF) {
        const aifsEnd = Math.min(e.t + AIFS, b);
        if (aifsEnd > a) outlined(ctx, x(a), y + 4, x(aifsEnd) - x(a), rowH - 8, c.aifs, c.aifsLine);
        if (b > e.t + AIFS) {
          const s0 = Math.max(e.t + AIFS, a), w = x(b) - x(s0);
          ctx.fillStyle = c.bo;
          ctx.fillRect(x(s0), y + 4, w, rowH - 8);
          if (pxPerSlot >= 3) {
            ctx.fillStyle = c.bg;
            for (let s = e.t + AIFS + SLOT; s < b; s += SLOT) if (s > s0) ctx.fillRect(x(s), y + 4, 1, rowH - 8);
          }
          count(ctx, Math.ceil((e.end - s0) / SLOT - 1e-6), x(s0), y, w, rowH, null, c);
        }
      } else if (e.state === RX && (e.frozen ?? -1) >= 0) {           // waiting, its counter frozen
        hatch(ctx, x(a), y + 4, x(b) - x(a), rowH - 8, c.hatch, c.aifs, [1]);
        ctx.strokeStyle = c.aifsLine;
        ctx.lineWidth = 1;
        ctx.strokeRect(x(a) + 0.5, y + 4.5, Math.max(x(b) - x(a) - 1, 0), rowH - 9);
        count(ctx, e.frozen, x(a), y, x(b) - x(a), rowH, c.bg, c);
      } else if (e.state === RX && e.lock >= 0) {                     // receiving: a thin outlined bar
        const fr = mac.frames.find((f) => f.t === e.lock && f.start === e.t);
        const bb = fr ? Math.min(b, fr.end) : b;
        if (bb > a) {
          ctx.fillStyle = c.bg;
          ctx.fillRect(x(a), y + rowH / 2 - 3, x(bb) - x(a), 6);
          ctx.strokeStyle = c.tx;
          ctx.lineWidth = 1;
          ctx.strokeRect(x(a) + 0.5, y + rowH / 2 - 2.5, Math.max(x(bb) - x(a) - 1, 0), 5);
        }
      } else if (e.state === TX) {
        const fr = mac.frames.find((f) => f.t === node && f.start === e.t);
        frameBar(ctx, x(a), y + 2, x(b) - x(a), rowH - 4, !!(fr && fr.overlapHere), marked.has(fr), c);
      }
    }
  });
  drawAxis(W, sp);
}

// a frame: transmitting colour, or the collision colour crossed with --surface-1 lines; ringed when marked
function frameBar(ctx, x0, y0, w, h, overlap, mark, c) {
  if (overlap) hatch(ctx, x0, y0, w, h, c.bg, c.col, [1, -1]);
  else { ctx.fillStyle = c.tx; ctx.fillRect(x0, y0, w, h); }
  if (mark) {
    ctx.strokeStyle = c.strong;
    ctx.lineWidth = 2;
    ctx.strokeRect(x0 - 1, y0 - 1, w + 2, h + 2);
  }
}

function outlined(ctx, x0, y0, w, h, fill, line) {
  ctx.fillStyle = fill;
  ctx.fillRect(x0, y0, w, h);
  if (w < 1.5) return;
  ctx.strokeStyle = line;
  ctx.lineWidth = 1;
  ctx.strokeRect(x0 + 0.5, y0 + 0.5, w - 1, h - 1);
}

// lines at 45° (dir 1: '/', -1: '\') every 5 px, of `ink` over `bg`
function hatch(ctx, x0, y0, w, h, ink, bg, dirs) {
  if (w <= 0) return;
  ctx.save();
  ctx.beginPath();
  ctx.rect(x0, y0, w, h);
  ctx.clip();
  ctx.fillStyle = bg;
  ctx.fillRect(x0, y0, w, h);
  ctx.strokeStyle = ink;
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (const d of dirs) {
    for (let k = -h; k < w + h; k += 5) {
      if (d > 0) { ctx.moveTo(x0 + k, y0 + h); ctx.lineTo(x0 + k + h, y0); }
      else { ctx.moveTo(x0 + k, y0); ctx.lineTo(x0 + k + h, y0 + h); }
    }
  }
  ctx.stroke();
  ctx.restore();
}

// the number of slots left, at the left of a bar, if it fits (on a pill when the bar is hatched)
function count(ctx, slots, x0, y, w, rowH, pill, c) {
  if (!(slots >= 0)) return;
  ctx.font = `600 10px ${c.font}`;
  const s = String(slots), tw = ctx.measureText(s).width;
  if (w < tw + 6) return;
  if (pill) { ctx.fillStyle = pill; ctx.fillRect(x0 + 2, y + 5, tw + 4, rowH - 10); }
  ctx.fillStyle = c.strong;
  ctx.fillText(s, x0 + 4, y + rowH / 2 + 0.5);
}

// the time axis: labels under the quarters of the window, written again only when the layout changes
let axisKey = "";
function drawAxis(W, sp) {
  const key = `${W}|${labelW}|${sp}`;
  if (key === axisKey) return;
  axisKey = key;
  const axis = $("time-axis"), plotW = W - labelW - 4;
  axis.style.position = "relative";
  axis.style.height = "1.4em";
  const spans = [];
  for (let k = 0; k <= 4; k++) {
    const s = document.createElement("span");
    const ms = ((4 - k) * sp) / 4 / 1e6;
    s.textContent = k === 4 ? "now" : `−${+ms.toFixed(1)} ms`;
    s.style.position = "absolute";
    s.style.left = `${labelW + (k * plotW) / 4}px`;
    s.style.transform = k === 4 ? "translateX(-100%)" : "translateX(-50%)";
    s.style.whiteSpace = "nowrap";
    spans.push(s);
  }
  axis.replaceChildren(...spans);
}

// At one point all vehicles are alike: with more than eight, the rows show those that have a packet in the
// window. A vehicle keeps its row while it is active; a newly active one takes the row idle for longest.
function assignRows() {
  const t1 = mac.now, t0 = t1 - span();
  const active = new Set();
  for (const node of lanes) {
    const tl = mac.timeline.get(node);
    if (!tl || !tl.length) continue;
    for (let i = tl.length - 1; i >= 0; i--) {
      const e = tl[i], tNext = i + 1 < tl.length ? tl[i + 1].t : t1;
      if (tNext < t0) break;
      if (e.state === BACKOFF || e.state === TX || (e.state === RX && (e.frozen ?? -1) >= 0)) { active.add(node); break; }
    }
  }
  if (state.n <= 8) return { list: rows, active: null };
  rows.forEach((node, k) => { if (active.has(node)) rowSeen[k] = t1; });
  for (const node of active) {
    if (rows.includes(node)) continue;
    let best = -1;
    rows.forEach((r, k) => { if (!active.has(r) && (best < 0 || rowSeen[k] < rowSeen[best])) best = k; });
    if (best < 0) break;
    rows[best] = node;
    rowSeen[best] = t1;
  }
  return { list: rows, active };
}

function renderLegend() {
  const items = [
    ["aifs", "AIFS"],
    ["backoff", "backoff, counting down (the number: slots left)"],
    ["frozen", "counter frozen: the channel is busy"],
    ["tx", "transmitting"],
    ["rx", "receiving"],
    ["overlap", state.scenario === "road" ? "frames that overlap where the followed vehicle hears them" : "frames that overlap"],
  ];
  $("timeline-legend").innerHTML = items.map(([k, t]) => `<li>${sw(k)}${t}</li>`).join("");
  $("timeline").setAttribute("aria-label", state.scenario === "road"
    ? "Timeline of the channel as the followed vehicle hears it, and of the followed vehicle and the vehicles 300 m behind and ahead. The line under the legend says what each one is doing."
    : "Timeline of the channel and of the vehicles that have a packet to send: AIFS, backoff, frozen counters, transmissions and receptions. The line under the legend says what they are doing.");
}

// --------------------------------------------------------------------------- the road

let road = null;                                      // { dots, onAir: Set, rings }
const NS = "http://www.w3.org/2000/svg";
function svgEl(parent, name, attrs) {
  const e = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  parent.appendChild(e);
  return e;
}

function createRoad() {
  const svg = $("road"), note = $("road-note");
  road = null;
  if (state.scenario === "point") {
    svg.setAttribute("hidden", "");             // an SVG element has no .hidden property
    svg.replaceChildren();
    note.textContent = `All ${state.n} vehicles are at the same point: each one receives every other at the same ` +
      `power, −51 dBm, far above the noise.`;
    return;
  }
  svg.removeAttribute("hidden");
  const W = $("road-box").clientWidth || 600, H = 58, narrow = W < 500;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.style.width = "100%";
  svg.style.height = H + "px";
  svg.replaceChildren();
  const len = positions[positions.length - 1] || 1;
  const sx = (m) => 10 + (m / len) * (W - 20);
  const xf = positions[followed];
  for (const r of [ranges.detect, ranges.decode]) {                     // the inner band gets two washes
    const a = sx(Math.max(0, xf - r)), b = sx(Math.min(len, xf + r));
    svgEl(svg, "rect", { x: a, y: 8, width: b - a, height: 28, fill: "var(--accent-wash)", rx: 4 });
  }
  svgEl(svg, "line", { x1: 10, x2: W - 10, y1: 22, y2: 22, stroke: "var(--axis)", "stroke-width": 2 });
  // ticks under the vehicles of the rows, with their labels where there is room
  const marks = lanes.map((i) => ({ i, x: sx(positions[i]) }));
  for (const m of marks) svgEl(svg, "line", { x1: m.x, x2: m.x, y1: 30, y2: 37, stroke: "var(--text-secondary)", "stroke-width": 1 });
  // the longest labels that fit without touching: '300 m behind', then '−300 m', then only 'followed'
  const labellers = [
    (i) => (i === followed ? "followed" : where(i, followed)),
    (i) => (i === followed ? "followed" : `${positions[i] < xf ? "−" : "+"}${Math.abs(positions[i] - xf)} m`),
    (i) => (i === followed ? "followed" : ""),
  ];
  for (const [k, lab] of labellers.entries()) {
    const g = svgEl(svg, "g", { "font-size": narrow ? 10 : 11, fill: "var(--text-secondary)", "text-anchor": "middle" });
    const boxes = [];
    for (const m of marks) {
      const text = lab(m.i);
      if (!text) continue;
      const t = svgEl(g, "text", { x: m.x, y: 50 });
      t.textContent = text;
      const w = t.getComputedTextLength();
      boxes.push([m.x - w / 2, m.x + w / 2]);
    }
    const fits = boxes.every(([a, b], j) => a >= 0 && b <= W && (j === 0 || boxes[j - 1][1] + 6 <= a));
    if (fits || k === labellers.length - 1) break;
    g.remove();
  }
  const base = narrow ? 1.6 : 2.6;
  const dots = positions.map((p, i) => svgEl(svg, "circle", i === followed
    ? { cx: sx(p), cy: 22, r: 5, fill: "var(--cell-own)", stroke: "var(--surface-1)", "stroke-width": 1.5 }
    : { cx: sx(p), cy: 22, r: base, fill: "var(--text-muted)" }));
  const rings = svgEl(svg, "g", { fill: "none", stroke: "var(--text-primary)", "stroke-width": 1.5 });
  road = { dots, onAir: new Set(), rings, ringed: "", sx, base };
  svg.setAttribute("aria-label", `The road: ${state.n} vehicles 25 m apart over ${len} m. The followed vehicle is in ` +
    `the middle; its frames are decoded up to about ${round10(ranges.decode)} m and detected up to about ` +
    `${round10(ranges.detect)} m (the shaded bands).`);
  note.textContent = `The followed vehicle is the large dot; the ticks mark it and the vehicles of the rows, 300 m ` +
    `behind and 300 m ahead. Its frames are decoded up to about ${round10(ranges.decode)} m (the inner band) and ` +
    `only detected up to about ${round10(ranges.detect)} m (the outer band). Vehicles on air are drawn larger, ` +
    `in orange; a ring marks the two senders of a hidden collision.`;
  updateRoad();
}

// on air: larger and orange (the followed vehicle: an orange ring); only the dots that change are touched
function updateRoad() {
  if (!road) return;
  const now = new Set(mac.onAir.keys());
  for (const i of new Set([...road.onAir, ...now])) {
    const on = now.has(i), dot = road.dots[i];
    if (on === road.onAir.has(i)) continue;
    if (i === followed) {
      dot.setAttribute("r", on ? 6.5 : 5);
      dot.setAttribute("stroke", on ? "var(--series-2)" : "var(--surface-1)");
      dot.setAttribute("stroke-width", on ? 2.5 : 1.5);
    } else {
      dot.setAttribute("r", on ? road.base + 2 : road.base);
      dot.setAttribute("fill", on ? "var(--series-2)" : "var(--text-muted)");
    }
  }
  road.onAir = now;
  const key = hidden ? hidden.frames.map((f) => f.t).join(",") : "";
  if (key !== road.ringed) {
    road.ringed = key;
    road.rings.replaceChildren();
    if (hidden) for (const f of hidden.frames) svgEl(road.rings, "circle", { cx: road.sx(positions[f.t]), cy: 22, r: 8 });
  }
}

function drawLab() {
  if (hidden && Math.max(...hidden.frames.map((f) => f.end)) < mac.now - span()) hidden = null;   // out of view
  drawTimeline();
  updateRoad();
}

// --------------------------------------------------------------------------- table of results, status line, curve

// The results of the lab, a table under the controls, built once and updated in place so that a chip's outline
// stays on its row.
const ROWS = [
  ["row-prr", "PRR, measured"],
  ["row-overlap", "Frames that overlap"],
  ["row-dropped", "Dropped before sending"],
  ["row-delay", "Mean delay"],
];
const cells = {};
(function buildRows() {
  $("stats").replaceChildren(...ROWS.map(([id, label]) => {
    const tr = document.createElement("tr");
    tr.id = id;
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = label;
    tr.appendChild(th);
    cells[id] = { k: th, v: tr.insertCell() };
    return tr;
  }));
})();

function renderStats() {
  const s = mac.stats;
  const secs = Math.max(0, (mac.now - 1e9) / 1e9).toFixed(1);
  const road = state.scenario === "road";
  let prr;
  if (road) {                                         // receivers within 350 m, inside the decoding range
    const bins = Math.round(350 / mac.binM);
    let rx = 0, tot = 0;
    for (let b = 0; b < bins; b++) { rx += s.binRx[b]; tot += s.binTot[b]; }
    prr = tot ? rx / tot : NaN;
  } else {
    prr = mac.prr();
  }
  cells["row-prr"].k.textContent = road ? "PRR within 350 m" : "PRR, measured";
  cells["row-prr"].v.textContent = fmt(prr);
  cells["row-overlap"].v.textContent = s.heardFrames ? pct(s.heardOverlapped / s.heardFrames) : "–";
  cells["row-dropped"].v.textContent = s.generated ? pct(s.dropped / s.generated) : "–";
  cells["row-delay"].v.textContent = s.delayCount ? (s.delaySum / s.delayCount / 1e6).toFixed(2) + " ms" : "–";
  $("stats-note").textContent = `Measured over ${secs} s of simulated time. A frame overlaps when another is on air ` +
    `at the same time${road ? " and the followed vehicle hears both" : ""}; a packet is dropped when it cannot go on ` +
    "air within 100 ms, or a newer one replaces it; the delay is that of the received packets.";
  $("lab-now").textContent = hidden && !playing ? hidden.note
    : note && performance.now() < note.until ? note.text : describeNow();
}

// what the vehicles are doing now, in words (the line under the legend)
function describeNow() {
  const at = `At ${(mac.now / 1e9).toFixed(4)} s`;
  if (state.scenario === "point") {
    let tx = 0, aifs = 0, counting = 0, waiting = 0;
    for (let i = 0; i < mac.n; i++) {
      const st = mac.state[i];
      if (st === TX) tx++;
      else if (st === BACKOFF) { if (mac.now < mac.boEnd[i] - mac.boSlots[i] * SLOT) aifs++; else counting++; }
      else if (st === RX && mac.packet[i]) waiting++;
    }
    if (mac.n <= 8) return `${at}: ${rows.map((i) => `vehicle ${i + 1}: ${rowState(i)}`).join("; ")}.`;
    return `${at}: ${plural(tx, "vehicle")} transmitting, ${counting} counting down, ${aifs} waiting AIFS, ` +
      `${waiting} waiting for the busy channel to end; the others have no packet.`;
  }
  const heard = [...mac.onAir.keys()].filter((t) => t === followed || mac.gain[t][followed] >= mac.heardMw).length;
  const parts = lanes.map((i) => `${i === followed ? "followed vehicle" : `vehicle ${where(i, followed)}`}: ${rowState(i)}`);
  return `${at}: ${parts.join("; ")}. Frames on air that the followed vehicle detects: ${heard}.`;
}

function rowState(i) {
  const st = mac.state[i];
  if (st === TX) return "transmitting";
  if (st === BACKOFF) {
    const cd = mac.boEnd[i] - mac.boSlots[i] * SLOT;
    return mac.now < cd ? `waiting AIFS, then ${plural(mac.boSlots[i], "slot")}`
      : `counting down, ${plural(Math.ceil((mac.boEnd[i] - mac.now) / SLOT - 1e-6), "slot")} left`;
  }
  if (st === RX) {
    if (mac.packet[i]) return mac.boSlots[i] >= 0 ? `counter frozen at ${mac.boSlots[i]}, the channel is busy` : "waiting, the channel is busy";
    if (mac.lock[i] < 0) return "the channel is busy";
    return `receiving a frame from ${state.scenario === "point" ? `vehicle ${mac.lock[i] + 1}` : where(mac.lock[i], i)}`;
  }
  return "idle";
}

// a message in the status line, kept for 8 s or until the lab is rebuilt
function showNote(text) {
  note = { text, until: performance.now() + 8000 };
  $("lab-now").textContent = text;
  announce(text);
}

let chartScenario = null;
function renderCurve() {
  if (!data || !mac) return;
  const road = state.scenario === "road";
  if (!chart) chart = lineChart($("curve"), { yLabel: "PRR", height: 300, yDomain: [0, 1], xFormat: (v) => String(Math.round(v)) });
  if (chartScenario !== state.scenario) {             // the same chart: focus and an open table stay
    chart.setOptions(road
      ? { xLabel: "distance (m)", xDomain: [0, 1000], title: "PRR of 802.11p against distance on the road" }
      : { xLabel: "vehicles", xDomain: [0, 310], title: "PRR of 802.11p against the number of vehicles at one point" });
    $("curve-title").textContent = road ? "The whole curve: the road" : "The whole curve: vehicles at one point";
    chartScenario = state.scenario;
  }
  const ring = { name: "measured on this page", color: "--text-primary", kind: "live" };
  const m = data.meta;
  if (!road) {
    const pts = data.colocated.map((p) => ({ x: p.n, y: p.prr, lo: p.prr - p.ci95, hi: p.prr + p.ci95 }));
    const live = mac.prr();
    chart.update([
      { name: "simulator", color: "--series-1", kind: "line", data: pts.map(({ x, y }) => ({ x, y })), legend: false, tip: false, table: false },
      { name: "simulator", color: "--series-1", kind: "points", data: pts },
      ...(Number.isFinite(live) ? [{ ...ring, data: [{ x: state.n, y: live }] }] : []),
    ]);
    $("curve-caption").textContent = `PRR of all links against the number of vehicles at one point. Simulator: ` +
      `WiLabV2Xsim ${m.version}, ${m.seeds} seeds of ${m.duration_s} s; bars are 95% intervals (Student t over the ` +
      `seeds). The ring is what this page measured with ${state.n} vehicles.`;
  } else {
    const sim = data.road.filter((r) => r.prr != null).map((r) => ({ x: r.distance_m, y: r.prr }));
    const live = mac.prrByDistance().filter((d) => d.n > 0).map((d) => ({ x: d.x, y: d.y }));
    chart.update([
      { name: "simulator", color: "--series-1", kind: "line", data: sim },
      { ...ring, data: state.n === 80 ? live : [] },
    ]);
    $("curve-caption").textContent = `PRR against the distance between sender and receiver: 80 vehicles 25 m apart, ` +
      `WINNER+ B1 path loss (the urban street model of TR 36.885) without shadowing. Simulator: WiLabV2Xsim ` +
      `${m.version}, ${m.seeds} seeds of ${m.duration_s} s.` + (state.n === 80 ? " The rings are what this page measured, in 50 m bins."
        : " The rings appear with 80 vehicles, the simulated case.");
  }
}

// --------------------------------------------------------------------------- steps and controls

// 'Run this configuration in the simulator': the Try page, with the lab's scenario as --set overrides on the
// 802.11p preset, for 2 s.
function tryHref() {
  const sets = state.scenario === "point"
    ? [`scenario={type: fixed, n_nodes: ${state.n}, spacing_m: 0}`, "channel={path_loss: {model: constant, loss_db: 80}, shadowing_std_db: 0}"]
    : [`scenario={type: fixed, n_nodes: ${state.n}, spacing_m: ${SPACING}}`, "channel={path_loss: {model: winner_b1}, shadowing_std_db: 0}"];
  sets.push("simulation.duration_s=2");
  return "../tools/try.html#" + ["preset=ieee80211p_highway", ...sets.map((s) => "set=" + encodeURIComponent(s))].join("&");
}

const nSlider = slider($("n"), (v) => `${v} vehicles`, (v) => String(v));

function syncControls() {
  const n = $("n");
  n.max = state.scenario === "point" ? 300 : 160;
  n.min = state.scenario === "point" ? 2 : ROAD_MIN;
  nSlider.set(state.n);
  document.querySelectorAll(".lab-side .segmented").forEach((seg) => {
    seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(String(state[seg.dataset.key]) === b.dataset.value)));
  });
  const a = $("try-link");
  a.href = tryHref();
  a.textContent = `Run ${state.n} vehicles ${state.scenario === "point" ? "at one point" : "on the road"} in the simulator`;
}

function apply(changes, info = {}) {
  const rebuild = !mac || ["scenario", "n"].some((k) => k in changes && changes[k] !== state[k]);
  Object.assign(state, changes);
  if (state.scenario === "road") state.n = Math.min(Math.max(state.n, ROAD_MIN), 160);
  syncControls();
  if (rebuild) {
    build();
    if (autoPaused && !reduce) setPlaying(true, false);    // a new setup plays again after a pause of the lab
  } else if ("speed" in changes) measureLabels();
  if (info.step === 3 && ["step", "load", "back"].includes(info.reason)) runToHidden();
  drawLab();
  renderStats();
  renderCurve();
}

// The step sets in a sentence, for the line above the controls.
function describe(s) {
  return `${s.n} vehicles ${s.scenario === "point" ? "at one point" : "on a road"}, ${s.speed === "slow" ? "slow motion" : "faster"}`;
}

document.querySelectorAll(".lab-side .segmented").forEach((seg) => {
  seg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const key = seg.dataset.key;
    if (String(state[key]) === b.dataset.value) return;
    const changes = { [key]: b.dataset.value };
    if (key === "scenario") changes.n = b.dataset.value === "road" ? 80 : 20;
    apply(changes);
  });
});
// a rebuild at 300 vehicles takes a few tenths of a second: wait until the arrow keys stop
let nTimer = 0;
$("n").addEventListener("change", (e) => {
  clearTimeout(nTimer);
  nTimer = setTimeout(() => { apply({ n: Number(e.target.value) }); lesson.sync(); }, 250);
});

function setPlaying(on, say = true) {
  playing = on;
  autoPaused = false;
  $("play").textContent = on ? "Pause" : "Play";
  if (!mac) return;
  renderStats();
  if (say && !on) announce($("lab-now").textContent);
}
$("play").addEventListener("click", () => setPlaying(!playing));

$("fast").addEventListener("click", () => {
  const btn = $("fast");
  if (!mac || btn.getAttribute("aria-disabled") === "true") return;
  btn.setAttribute("aria-disabled", "true");
  btn.textContent = "Running…";
  setTimeout(() => {                                  // let the label paint first
    const T = mac.now + 5e9;
    mac.stopRecording();
    mac.runUntil(T - RECORD_NS);
    mac.startRecording(lanes);
    mac.runUntil(T);
    hidden = null;
    btn.removeAttribute("aria-disabled");
    btn.textContent = "+5 s";
    drawLab();
    renderStats();
    renderCurve();
    announce(`5 more seconds simulated. ${$("lab-now").textContent}`);
  }, 30);
});

// 'Run to the next hidden collision' (step 4): switch to the road first if needed
document.querySelector("main").addEventListener("click", (e) => {
  const b = e.target.closest("button[data-hidden]");
  if (!b) return;
  if (state.scenario !== "road") lesson.set({ scenario: "road", n: 80 });
  runToHidden();
});

// --------------------------------------------------------------------------- animation

const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
if (reduce) setPlaying(false, false);
const lab = watchVisible(document.querySelector(".lab"));   // off screen: no stepping, no drawing
let lastTs = 0, lastStats = 0, lastCurve = 0;
function frame(ts) {
  const dt = Math.min(ts - lastTs, 100);
  lastTs = ts;
  if (playing && mac && lab.visible) {
    let target = mac.now + (dt / 1000) * speed();
    // skip idle stretches: nothing on air and nothing due soon
    const next = mac.heap.size ? mac.heap.peek().t : Infinity;
    if (mac.onAir.size === 0 && next > target + 0.3e6) target = Math.max(target, next - 0.3e6);
    mac.runUntil(target);
    drawLab();
    if (ts - lastStats > 400) { renderStats(); lastStats = ts; }
    if (ts - lastCurve > 2000) { renderCurve(); lastCurve = ts; }
  }
  requestAnimationFrame(frame);
}
document.addEventListener("themechange", () => { C = null; if (mac) drawLab(); });
addEventListener("resize", () => { if (mac) { measureLabels(); createRoad(); drawLab(); } });

const lesson = createLesson({ id: "listen-before-talking", steps: STEPS, apply, hasModel: () => !!mac, state, describe,
                              recap: RECAP, recapTitle: "Summary" });
requestAnimationFrame(frame);
loadInto("../data/p11.json", "curve-caption", "The simulator's data").then((d) => { if (d) { data = d; renderCurve(); } });
