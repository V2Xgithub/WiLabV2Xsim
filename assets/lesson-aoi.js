// Lesson 3, "The age of information": SB-DS and SB-SPS side by side on the same co-located scenario, the age of
// information of one link as a sawtooth, a table of results for the two, and the distribution of the peak age over
// every link.
import { ColocatedMac } from "./mac.js";
import { lineChart } from "./chart.js";
import { num, probs, announce } from "./site.js";
import { createLesson, slider, watchVisible, flash } from "./lesson.js";

const S = 100;          // slots (ms) per period
const WINDOW = 8000;    // ms shown in the sawtooths
const WARM = 600;       // periods run at every reset (the first 20 are a warm-up, not measured)
const MORE = 600;       // periods added by '+60 s'
const TOP = 1000;       // the sawtooths are cut at 1 s; taller peaks get a mark with their value

const STEPS = [
  {
    title: "Age",
    set: { n: 40, pKeep: 0, sensing: false },
    html: `<h3>The age of the information you have</h3>
      <p>Vehicle 2 knows where vehicle 1 was when vehicle 1 generated its last received packet. The
      <dfn data-term="aoi">age of information</dfn> (AoI) is how old that knowledge is: it grows by one millisecond
      every millisecond, and falls when a new packet arrives, to the <dfn data-term="delay">delay</dfn> of that packet
      (from its generation to its reception, at most 100&nbsp;ms here).</p>
      <p>The highest point before each fall is a <dfn data-term="paoi">peak age</dfn> (PAoI): the time from the
      generation of a received packet to the reception of the next one.</p>
      <p>Each lost packet adds one period to the next peak. With no loss a peak is 100&nbsp;ms plus the delay; after
      k losses in a row it is (k&nbsp;+&nbsp;1)·100&nbsp;ms plus the delay, so a peak above 1&nbsp;s means at least
      nine losses in a row. The dots under the zero line of the two charts are the lost packets.</p>`,
  },
  {
    title: "The mean",
    set: { n: 40, pKeep: 0, sensing: false },
    html: `<h3>The mean peak age</h3>
      <p>Every lost packet makes the next peak one period longer, so the mean peak age depends on how many packets
      get through, the <dfn data-term="prr">packet reception ratio</dfn> (PRR), and not on how the losses are
      grouped. Runs of losses make a few peaks very long, but between the runs packets arrive one after the other,
      with short peaks. On average a receiver gets one packet every 1/PRR periods, whatever the pattern of the
      losses (Kac's lemma, for a stationary process), so</p>
      <p class="formula">E[PAoI] = T / PRR + E[U]</p>
      <p>with T the period and E[U] the mean delay of the received packets. For example, PRR&nbsp;=&nbsp;0.5,
      T&nbsp;=&nbsp;100&nbsp;ms and E[U]&nbsp;=&nbsp;50&nbsp;ms give
      100&nbsp;/&nbsp;0.5&nbsp;+&nbsp;50&nbsp;=&nbsp;250&nbsp;ms.</p>
      <p>The rows <i>Mean PAoI, measured</i> and <i>T / PRR + E[U]</i> of the table compute the two sides for each
      scheduler. Now: <span data-live="formula">…</span></p>`,
  },
  {
    title: "Same PRR",
    set: { n: 40, pKeep: 0, sensing: false },
    html: `<h3>Same PRR, same mean, different blind spots</h3>
      <p>Without sensing, SB-DS and SB-SPS have the same PRR (<a href="sharing-the-channel.html#step-3">lesson&nbsp;1,
      step&nbsp;3</a>) and the same mean delay (both pick uniformly in the same 99&nbsp;ms window), so by the formula
      they have the same mean peak age. The table confirms it.</p>
      <p>The two sawtooths differ: SB-SPS leaves vehicle&nbsp;2 blind for more than one second far more often, by
      orders of magnitude. SB-DS loses packets independently: nine losses in a row, which a peak above 1&nbsp;s
      needs, have probability 0.32⁹, about 4&nbsp;×&nbsp;10⁻⁵, at 40 vehicles. SB-SPS loses them in runs: a
      <dfn data-term="collision">collision</dfn> repeats until one of the two
      <dfn data-term="reservation">reservations</dfn> ends, and the run goes on when the vehicle that reselects lands
      on another busy resource. At 40 vehicles the runs last about 7 periods on average, and one in four lasts 10 or
      more.</p>
      <p>The rows <i>P(PAoI ≥ 1 s)</i> and <i>Mean run of losses</i> of the table measure the two; the tail of the
      two curves is <a href="#tail" data-scroll>below the lab</a>.</p>`,
  },
  {
    title: "Longer",
    set: { n: 40, pKeep: 0.8, sensing: false },
    html: `<h3>Longer reservations, longer blind spots</h3>
      <p>With <dfn data-term="p-keep">P<sub>keep</sub></dfn>&nbsp;=&nbsp;0.8 a reservation lasts 50 periods on
      average instead of 10. Without sensing the PRR does not change, nor does the mean peak age, but the losses
      come in fewer and longer runs (row <i>Mean run of losses</i>). Fewer peaks pass 1&nbsp;s than with
      P<sub>keep</sub>&nbsp;0, more pass 2&nbsp;s: the tail of SB-SPS is flatter and reaches further.</p>
      <p>With runs this long the measured mean converges slowly, because a few long blind spots weigh a lot.
      <button type="button" class="act" data-more>Run 60&nbsp;s more</button> and watch the mean and the right end
      of the tail.</p>
      <p>With sensing, SB-SPS loses far fewer packets than SB-DS, and its mean peak age drops below. But the
      collisions that remain still last, so at long ages its tail stays above that of SB-DS.
      <button type="button" class="act" data-toggle="sensing" data-values="[false,true]"
      data-flash="#row-prr,#row-mean">SB-SPS sensing: on / off</button></p>`,
  },
  {
    title: "Why it matters",
    set: null,
    html: `<h3>Why the tail matters</h3>
      <p>At 30&nbsp;m/s a one-second blind spot is 30&nbsp;metres in which a vehicle must guess where its neighbour
      is. A safety application cares about how often that happens, which the mean does not tell.</p>
      <p>This is why WiLabV2Xsim reports the distribution of the peak age for every run, and why the persistence of
      SB-SPS (the <dfn data-term="reselection-counter">reselection counter</dfn> and the keep probability) is worth
      modelling exactly.</p>`,
  },
];

// The wrap-up: one item per goal of the lesson.
const RECAP = [
  `The age of information grows by 1&nbsp;ms every millisecond and falls to the delay at each received packet. A
   peak age is (k&nbsp;+&nbsp;1)·100&nbsp;ms plus the delay after k packets lost in a row: above 1&nbsp;s means at
   least nine in a row.`,
  `The mean peak age needs only the PRR and the mean delay, whatever the pattern of the losses:
   E[PAoI]&nbsp;=&nbsp;T&nbsp;/&nbsp;PRR&nbsp;+&nbsp;E[U]. At 40 vehicles without sensing both schedulers have
   PRR&nbsp;0.676 and a mean delay of about 51&nbsp;ms: 100&nbsp;/&nbsp;0.676&nbsp;+&nbsp;51&nbsp;≈&nbsp;199&nbsp;ms.`,
  `The tail depends on how the losses are grouped. SB-DS loses packets independently, so a peak above 1&nbsp;s has
   probability 0.32⁹&nbsp;≈&nbsp;4&nbsp;×&nbsp;10⁻⁵ at 40 vehicles; SB-SPS loses them in
   runs of about 7 periods (P<sub>keep</sub>&nbsp;0) and passes 1&nbsp;s about 2% of the time, hundreds of times
   more often.`,
];


const state = { n: 40, pKeep: 0, sensing: false };
let ds, sps, playing = true;
const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------------ charts

const ageLabel = (d) => {
  const ms = `${Math.round(d.y)} ms`;
  if (d.peak) return `peak ${ms}${d.lost ? ` (${d.lost} lost)` : ""}`;
  if (d.now) return `${ms} now`;
  return ms;
};
const sawOpts = {
  xLabel: "time (s)", yLabel: "age (ms)", height: 220, yTicks: [0, 250, 500, 750, 1000],
  xFormat: (v) => num(v / 1000, 0), xTipFormat: (v) => num(v / 1000, 3), yFormat: (v) => num(v, 0),
};
const sawDs = lineChart($("saw-ds"), { ...sawOpts, title: "Age of information at vehicle 2 with SB-DS, last 8 s" });
const sawSps = lineChart($("saw-sps"), { ...sawOpts, title: "Age of information at vehicle 2 with SB-SPS, last 8 s" });
const ccdf = lineChart($("ccdf"), {
  title: "Distribution of the peak age with SB-DS and SB-SPS",
  xLabel: "peak age x (ms)", yLabel: "P(PAoI ≥ x), log scale", height: 300, xDomain: [0, 3000], yDomain: [1e-5, 1],
  log: true, xFormat: (v) => String(Math.round(v)),
});

function newMacs() {
  ds = new ColocatedMac({ n: state.n, scheduling: "ds", seed: 21, warmup: 20, trackAoi: true });
  sps = new ColocatedMac({ n: state.n, scheduling: "sps", sensing: state.sensing, pKeep: state.pKeep, seed: 22,
                           warmup: 20, trackAoi: true });
  ds.runPeriods(WARM);
  sps.runPeriods(WARM);
}

// The age at vehicle 2 over the last WINDOW ms: a line that starts at x = 0 with the age carried over, rises by
// 1 ms per ms and drops at each reception (two points at the same x: the peak, then the delay), and the lost
// packets at their generation time. Also the losses in the window and the longest run among them.
function sawtooth(mac) {
  const t = mac.t, from = t - WINDOW;
  const age = [], lost = [];
  let lastGen = null, pending = 0, run = 0, longest = 0;
  for (const r of mac.link) {
    if (r.rx == null) {
      pending++;
      if (r.gen >= from) {
        lost.push({ x: r.gen - from });
        run++;
        longest = Math.max(longest, run);
      }
      continue;
    }
    if (r.rx <= from) { lastGen = r.gen; pending = 0; continue; }      // received before the window
    if (!age.length && lastGen != null) age.push({ x: 0, y: from - lastGen });
    if (lastGen != null) age.push({ x: r.rx - from, y: r.rx - lastGen, peak: true, lost: pending });
    age.push({ x: r.rx - from, y: r.rx - r.gen });
    lastGen = r.gen;
    pending = 0;
    run = 0;
  }
  if (lastGen != null) {
    if (!age.length) age.push({ x: 0, y: from - lastGen });
    age.push({ x: WINDOW, y: t - lastGen, now: true, lost: pending });
  }
  return { age, lost, losses: lost.length, longest };
}

let sawInfo = { ds: null, sps: null };
function renderCharts() {
  const a = sawtooth(ds), b = sawtooth(sps);
  sawInfo = { ds: a, sps: b };
  // one scale for both, so that the two links compare at a glance; cut at 1 s
  const peak = Math.max(0, ...a.age.map((d) => d.y), ...b.age.map((d) => d.y));
  const top = Math.min(TOP, Math.max(500, Math.ceil(peak / 250) * 250));
  const strip = top * 0.1;                                  // the band under the zero line holds the lost packets
  const yDomain = [-strip, top];
  for (const [chart, info, color] of [[sawDs, a, "--series-1"], [sawSps, b, "--series-2"]]) {
    const marks = info.age.filter((d) => (d.peak || d.now) && d.y > top)
      .map((d) => ({ x: d.x, label: `↑ ${Math.round(d.y)} ms` }));
    chart.setOptions({ marks });
    chart.update([
      { name: "age", color, kind: "line", data: info.age, tipLabel: ageLabel },
      { name: "packet lost", color: "--critical", kind: "points", data: info.lost.map((d) => ({ x: d.x, y: -strip / 2 })),
        tipLabel: "lost", table: false },
    ], { xDomain: [0, WINDOW], yDomain });
  }
  ccdf.update([
    { name: "SB-DS", color: "--series-1", kind: "line", data: ds.paoiCcdf().filter((d) => d.y > 0 && d.x <= 3000) },
    { name: `SB-SPS, keep probability ${state.pKeep}, sensing ${state.sensing ? "on" : "off"}`, color: "--series-2", kind: "line",
      data: sps.paoiCcdf().filter((d) => d.y > 0 && d.x <= 3000) },
  ]);
}

// ------------------------------------------------------------------ the table of the lab

const ROWS = [
  ["row-prr", "PRR"],
  ["row-mean", "Mean PAoI, measured"],
  ["row-formula", "T / PRR + E[U]"],
  ["row-tail", "P(PAoI ≥ 1 s)"],
  ["row-run", "Mean run of losses"],
  ["row-lost", "Lost in the last 8 s"],
  ["row-longest", "Longest run, last 8 s"],
];
const cells = {};
(function buildRows() {
  const rows = ROWS.map(([id, label]) => {
    const tr = document.createElement("tr");
    tr.id = id;
    const th = document.createElement("th");
    th.scope = "row";
    th.textContent = label;
    tr.appendChild(th);
    cells[id] = [tr.insertCell(), tr.insertCell()];
    return tr;
  });
  $("stats").replaceChildren(...rows);
})();

const runOf = (m) => (typeof m.meanRun === "function" ? m.meanRun()
  : m.stats.collided > m.stats.repeated ? m.stats.collided / (m.stats.collided - m.stats.repeated) : NaN);
const tailOf = (m) => { const c = m.paoiCcdf().find((d) => d.x >= 1000); return c ? c.y : NaN; };
const formulaOf = (m) => S / m.prr() + m.meanDelay();
const ms0 = (v) => (Number.isFinite(v) ? `${num(v, 0)} ms` : "–");
const set = (id, a, b) => { cells[id][0].textContent = a; cells[id][1].textContent = b; };

function renderStats() {
  set("row-prr", num(ds.prr(), 3), num(sps.prr(), 3));
  set("row-mean", ms0(ds.meanPaoi()), ms0(sps.meanPaoi()));
  set("row-formula", ms0(formulaOf(ds)), ms0(formulaOf(sps)));
  const tails = [tailOf(ds), tailOf(sps)];
  set("row-tail", ...probs(tails).map((v, k) => (tails[k] === 0 ? "0" : v)));
  set("row-run", num(runOf(ds), 1), num(runOf(sps), 1));
  const a = sawInfo.ds, b = sawInfo.sps;
  if (a && b) {
    set("row-lost", String(a.losses), String(b.losses));
    set("row-longest", String(a.longest), String(b.longest));
  }
  const secs = Math.round(Math.min(ds.stats.periods, sps.stats.periods) / 10);
  $("stats-note").textContent = `Measured over ${secs} s of simulated time on every link (after a 2 s warm-up), ` +
    "since the last change of the controls. Runs of losses are counted in packets.";
  const line = (name, m) => `${name}: 100 / ${num(m.prr(), 3)} + ${num(m.meanDelay(), 1)} = ${ms0(formulaOf(m))}, ` +
    `measured ${ms0(m.meanPaoi())}`;
  for (const e of document.querySelectorAll("[data-live=formula]")) {
    e.textContent = `${line("SB-DS", ds)}; ${line("SB-SPS", sps)}.`;
  }
  $("saw-sps-title").textContent = `SB-SPS${state.sensing ? " with sensing" : ""}: age at vehicle 2`;
}

// ------------------------------------------------------------------ the same point in the simulator

const pyBool = (b) => (b ? "True" : "False");
const pyNum = (v) => (Number.isInteger(v) ? v.toFixed(1) : String(v));
function renderSimulator() {
  const { n, pKeep, sensing } = state;
  const said = `${n} vehicles; SB-SPS with keep probability ${pKeep}, sensing ${sensing ? "on" : "off"}`;
  $("snippet").textContent = `from wilabv2xsim.simulation import run
from wilabv2xsim.validation.scenarios import sps_colocated_config

# the lab now: ${said}; SB-DS on the same scenario
sps = sps_colocated_config(${n}, subchannels=1, sensing=${pyBool(sensing)}, p_keep=${pyNum(pKeep)}, seed=1, duration_s=40)
ds = sps_colocated_config(${n}, subchannels=1, sensing=False, seed=1, duration_s=40)
ds["technology"]["scheduling"] = "sb_ds"
for name, cfg in (("SB-DS", ds), ("SB-SPS", sps)):
    m = run(cfg).metrics
    ccdf = m.paoi_table()["ccdf_above_upper"]   # 1 ms bins: ccdf[999] = P(PAoI >= 1 s)
    print(name, m.prr_within(10), m.summary()["paoi_mean_ms"], ccdf[999])`;
  $("snippet-note").textContent = `Matches the lab now: ${said}.`;
  // the Try page: the co-located configuration of sps_colocated_config, as overrides of validation_aloha
  const common = ["technology.bandwidth_mhz=10", "technology.scs_khz=15", "technology.mcs=12", "traffic.size.bytes=100",
                  "simulation.warmup_s=2", `scenario.n_nodes=${n}`];
  const href = (sets) => "../tools/try.html#" +
    ["preset=validation_aloha", ...[...sets, "simulation.duration_s=10"].map((s) => "set=" + encodeURIComponent(s))].join("&");
  $("try-ds").href = href([...common, "technology.sl_thres_rsrp_dbm=.inf"]);
  $("try-sps").href = href(["technology.scheduling=sb_sps", ...common, `technology.sl_prob_resource_keep=${pKeep}`,
                            `technology.sl_thres_rsrp_dbm=${sensing ? -110 : ".inf"}`]);
  $("try-note").textContent = `With the lab's settings: ${said}. 10 s of simulated time, a few seconds per run.`;
}

// ------------------------------------------------------------------ controls and the lesson

const nSlider = slider($("n"), (v) => `${v} vehicles`, (v) => String(v));

function syncControls() {
  document.querySelectorAll(".lab .segmented").forEach((seg) => {
    seg.querySelectorAll("button").forEach((b) => {
      b.setAttribute("aria-pressed", String(String(state[seg.dataset.key]) === b.dataset.value));
    });
  });
  nSlider.set(state.n);
}

function apply(changes) {
  const before = { ...state };
  Object.assign(state, changes);
  syncControls();
  if (!ds || Object.keys(state).some((k) => state[k] !== before[k])) newMacs();   // a new lab only on a change
  renderCharts();
  renderStats();
  renderSimulator();
}

// The step sets in a sentence, for the line above the controls.
function describe(s) {
  return `${s.n} vehicles; SB-SPS keep probability ${s.pKeep}, sensing ${s.sensing ? "on" : "off"}`;
}

function runMore() {
  if (!ds) return;
  ds.runPeriods(MORE);
  sps.runPeriods(MORE);
  renderCharts();
  renderStats();
  flash("#row-mean", "#row-tail");
  announce(`${MORE / 10} s more simulated. Mean peak age: SB-DS ${ms0(ds.meanPaoi())}, SB-SPS ${ms0(sps.meanPaoi())}.`);
}

document.querySelectorAll(".lab .segmented").forEach((seg) => {
  seg.addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const key = seg.dataset.key;
    apply({ [key]: key === "sensing" ? b.dataset.value === "true" : Number(b.dataset.value) });
  });
});
$("n").addEventListener("change", (e) => apply({ n: Number(e.target.value) }));
$("play").addEventListener("click", () => { playing = !playing; $("play").textContent = playing ? "Pause" : "Play"; });
$("fast").addEventListener("click", runMore);
document.querySelector("main").addEventListener("click", (e) => { if (e.target.closest("button[data-more]")) runMore(); });

const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
if (reduce) { playing = false; $("play").textContent = "Play"; }
const lab = watchVisible(document.querySelector(".lab"));   // off screen: no stepping, no drawing
let lastTs = 0, carry = 0, lastDraw = 0;
function frame(ts) {
  const dt = Math.min(ts - lastTs, 100);
  lastTs = ts;
  if (playing && ds && lab.visible) {
    carry += dt * (5 * S / 1000);                // 5 periods per second
    const k = Math.floor(carry);
    carry -= k;
    for (let j = 0; j < k; j++) { ds.step(); sps.step(); }
    if (ts - lastDraw > 250) { renderCharts(); renderStats(); lastDraw = ts; }
  }
  requestAnimationFrame(frame);
}
document.addEventListener("themechange", () => { if (ds) renderCharts(); });

createLesson({ id: "age-of-information", steps: STEPS, apply, hasModel: () => !!ds, state, describe,
               recap: RECAP, recapTitle: "Summary" });
// after the engine has written the printed steps: fill their live formula line too
addEventListener("beforeprint", () => { if (ds) renderStats(); });
requestAnimationFrame(frame);
