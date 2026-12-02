// "Try it in the browser": the page side. The simulator runs in assets/pyworker.js, through assets/wilab_web.py.
//
// Links:
//   try.html#preset=<name>                       a preset, its duration set to 3 s for the browser (802.11p: 2 s)
//   try.html#preset=<name>&set=<path>=<value>…   the same, then each override applied as `--set` applies it
//   try.html#set=<path>=<value>…                 the overrides on the empty configuration (every default)
//   try.html#config=<base64url of the YAML>      a configuration as it is (what "Share" writes after an edit)
// The duration is 3 s (2 s for 802.11p) unless a set gives simulation.duration_s. A preset that the site does not show falls
// back to the default preset, with a note.
import { lineChart } from "./chart.js";
import { loadJson, num, plural, sci, tile, announce } from "./site.js";

const VERSION = "7.0.0b1";               // the release the site describes; a shipped wheel takes precedence
const $ = (id) => document.getElementById(id);
const DEFAULT = "nr_sbsps_highway";
// the order of the preset gallery (assets/gallery.js); a preset not listed comes last
const ORDER = ["nr_sbsps_highway", "ieee80211p_highway", "nr_sbds_highway", "validation_aloha"];
const TRY_DURATION_S = 3;                // a preset runs this long here, so that a first try takes seconds
// 802.11p runs are kept to 2 s: in the browser, longer ones currently stop with a simulation error.
const TRY_DURATION_80211P_S = 2;
const LONG_S = 40;                       // a run estimated longer than this asks for a second press of Run
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

let worker, presets = [], pending = new Map(), seq = 0;
let ready = false, running = false, confirmLong = false, edited = false;
let version = VERSION, lastCheck = null, lastResult = null, kept = null, runs = 0;
let current = "";            // the preset in the editor, untouched since it was loaded ("" otherwise)
let origin = null;           // {hash, yaml, preset}: the link that gives the editor's text, for Share
let gallery;                 // data/presets.json (a promise), for the note under the editor
let speed = 1;               // measured / estimated run time on this device, after a run of a few seconds
let linkNote = "";           // what the page did with a link it could not follow as it is

// --------------------------------------------------------------------------- status

let clock = null;
function status(text, busy = true, since = null) {
  $("status").firstElementChild.style.display = busy ? "" : "none";
  $("status-text").textContent = text;
  clearInterval(clock);
  $("status-clock").textContent = "";
  if (since != null) {      // the seconds are aria-hidden: the reader hears the message once, not every second
    const show = () => { $("status-clock").textContent = `${Math.round((performance.now() - since) / 1000)} s`; };
    show();
    clock = setInterval(show, 1000);
  }
}

// Check, Run and the preset need Python; during a run the editor is read-only too.
function sync() {
  for (const id of ["check", "run", "preset"]) $(id).disabled = !ready || running;
  $("yaml").readOnly = running;
}

// --------------------------------------------------------------------------- worker

function startWorker(restart = false) {
  ready = false;
  sync();
  status(restart ? "Restarting Python…" : "Starting…");
  worker = new Worker(new URL("pyworker.js", import.meta.url));
  worker.onmessage = (e) => {
    const m = e.data;
    if (m.type === "progress") status(restart ? `Restarting: ${m.step}` : m.step);
    else if (m.type === "ready") onReady(m, restart);
    else if (m.type === "fatal") {
      status(`The simulator could not start: ${lastLine(m.message)} Reload the page to try again.`, false);
    } else if (m.type === "result" || m.type === "error") {
      const p = pending.get(m.id);
      pending.delete(m.id);
      if (p) (m.type === "result" ? p.resolve(m.result) : p.reject(new Error(lastLine(m.message))));
    }
  };
  worker.onerror = (e) => {
    e.preventDefault();
    failAll(e.message || "error in the worker");
    ready = false;
    sync();
    status(`The simulator stopped: ${e.message || "error in the worker"}. Reload the page to try again.`, false);
  };
  worker.postMessage({ cmd: "init", args: { version: VERSION } });
}

// a Python traceback ends with the line that says what went wrong
function lastLine(text) {
  const lines = String(text).trim().split("\n").filter((l) => l.trim());
  return (lines.at(-1) || "").trim();
}

function failAll(message) {
  for (const p of pending.values()) p.reject(new Error(message));
  pending.clear();
}

function call(cmd, yamlText, sets) {
  const id = ++seq;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, cmd, args: { yaml: yamlText, sets } });
  });
}

function onReady(m, restart) {
  ready = true;
  version = m.version;
  const rank = (p) => (ORDER.includes(p.name) ? ORDER.indexOf(p.name) : ORDER.length);
  presets = [...m.presets].sort((a, b) => rank(a) - rank(b));
  const sel = $("preset");
  const own = new Option("Your own configuration", "");
  own.disabled = true;
  sel.replaceChildren(...presets.map((p) => new Option(`${p.name}: ${p.title}`, p.name)), own);
  sel.value = current;
  $("install").textContent = `pip install wilabv2xsim==${version}\nwilabv2xsim run my_configuration.yaml`;
  sync();
  const loaded = `WiLabV2Xsim ${m.version}, from ${m.source}, loaded in ${num(m.seconds, 1)} s.`;
  if (restart) {
    status(`Ready again: ${loaded} The editor is as you left it.`, false);
    if (document.activeElement === document.body) $("run").focus();
    return;
  }
  if (readLink()) applyLink(`Ready: ${loaded} `);
  else if (!edited) choose(DEFAULT, `Ready: ${loaded} `);
  else checkNow(`Ready: ${loaded} `);
}

// --------------------------------------------------------------------------- the editor, presets and links

function setEditor(text, from, note = "") {
  $("yaml").value = text;
  linkNote = note;
  edited = false;
  confirmLong = false;
  current = from.preset && !from.sets?.length ? from.preset : "";
  $("preset").value = current;
  origin = { ...from, yaml: text };
  $("share-out").hidden = true;
  markStale();
}

function shorten(yamlText) {
  const d = /\btype:\s*ieee80211p\b/.test(yamlText) ? TRY_DURATION_80211P_S : TRY_DURATION_S;
  return yamlText.replace(/duration_s:\s*[\d.]+/, `duration_s: ${d}`);
}

function choose(name, prefix = "", note = "") {
  if (running) return;
  const p = presets.find((x) => x.name === name);
  if (!p) return;
  setEditor(shorten(p.yaml), { preset: name, hash: `preset=${encodeURIComponent(name)}` }, note);
  checkNow(prefix);
}

function readLink() {
  const h = new URLSearchParams(location.hash.slice(1));
  const link = { preset: h.get("preset"), sets: h.getAll("set"), config: h.get("config") };
  return link.preset != null || link.sets.length || link.config != null ? link : null;
}

function encodeConfig(text) {
  let bin = "";
  for (const b of new TextEncoder().encode(text)) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function decodeConfig(s) {
  const b64 = s.replace(/-/g, "+").replace(/_/g, "/");
  const bin = atob(b64 + "=".repeat((4 - (b64.length % 4)) % 4));
  return new TextDecoder("utf-8", { fatal: true }).decode(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
}

const linkHash = (preset, sets) => [preset ? `preset=${encodeURIComponent(preset)}` : "",
  ...sets.map((s) => `set=${encodeURIComponent(s).replace(/%3D/g, "=")}`)].filter(Boolean).join("&");

async function applyLink(prefix = "") {
  const link = readLink();
  if (!link || running) return;
  let note = "";
  if (link.config != null) {
    try {
      setEditor(decodeConfig(link.config), { hash: location.hash.slice(1) });
      return checkNow(`${prefix}The configuration of the link is in the editor. `);
    } catch {
      note = "The configuration in the link could not be read (it is cut or altered); the default preset is loaded instead.";
    }
  }
  let base = link.config != null ? DEFAULT : link.preset;
  if (base && !presets.some((p) => p.name === base)) {
    // a withheld or unknown preset: its name is not repeated on the page
    note = "The link names a preset that this page does not offer; the default preset is loaded instead.";
    base = DEFAULT;
  }
  const sets = link.config != null ? [] : link.sets;
  if (!sets.length) return choose(base, prefix, note);
  const p = presets.find((x) => x.name === base);
  const text = p ? shorten(p.yaml) : `simulation: {duration_s: ${TRY_DURATION_S}}\n`;
  let merged;
  try {
    merged = await call("merge", text, sets);
  } catch {
    return;                                       // stopped: Stop says so
  }
  if (!merged.ok) {
    const d = merged.diagnostics[0];
    note = `The settings of the link could not be applied (${d.code}: ${d.message.replace(/\.$/, "")}); the ${p ? "preset" : "configuration"} is loaded without them.`;
  }
  // a set that changes the technology changes the browser's duration too, unless a set gives the duration
  const own = merged.ok && sets.some((s) => s.startsWith("simulation.duration_s=") || s.startsWith("simulation="));
  setEditor(own ? merged.yaml : shorten(merged.yaml), { preset: base, sets: merged.ok ? sets : [], hash: linkHash(base, merged.ok ? sets : []) }, note);
  await checkNow(`${prefix}${merged.ok ? `${plural(sets.length, "setting")} of the link applied. ` : ""}`);
}

// Under the editor: where the configuration came from, and how it differs from the gallery's runs.
async function presetNote(rep) {
  const box = $("preset-note");
  const name = origin && origin.yaml === $("yaml").value ? origin.preset : null;
  const p = name && presets.find((x) => x.name === name);
  if (!p || !rep.cost) {
    box.textContent = linkNote;
    return;
  }
  const full = Number(/duration_s:\s*([\d.]+)/.exec(p.yaml)?.[1]);
  const d = rep.cost.duration_s;
  let g = null;
  try { g = await gallery; } catch { /* no gallery data: the note leaves it out */ }
  const card = g && g.presets.some((x) => x.name === name) ? g : null;
  const parts = [];
  if (linkNote) parts.push(linkNote);
  const sets = origin.sets?.length || 0;
  const runsText = card ? `the gallery shows ${card.meta.seeds.length} runs of ${num(full, 0)} s of ${sets ? "the preset as it ships" : "this preset"}` : "";
  if (sets) {
    // a configuration of its own, built on the preset: the gallery is a reference for the preset only
    parts.push(`${name} with ${plural(sets, "setting")} of the link` + (runsText ? `; ${runsText}` : "") + ".");
  } else if (d < full) {
    parts.push(`Duration shortened from ${num(full, 0)} s to ${num(d, d % 1 ? 1 : 0)} s for the browser` +
               (runsText ? `; ${runsText}` : "") + ".");
    parts.push(`A peak age longer than the run cannot be recorded, so the tail of the PAoI and its mean can come out lower than in ${num(full, 0)} s runs.`);
  } else {
    parts.push(`Duration ${num(d, d % 1 ? 1 : 0)} s` + (d === full ? ", as the preset ships" : `, longer than the preset's ${num(full, 0)} s`) +
               (runsText ? `; ${runsText}` : "") + ".");
  }
  box.textContent = parts.join(" ") + " ";
  if (card) {
    const a = document.createElement("a");
    a.href = `../results/presets.html#${name}`;
    a.textContent = `The ${name} card of the gallery`;
    box.append(a, ".");
  }
}

// --------------------------------------------------------------------------- diagnostics

function renderDiagnostics(rep) {
  const box = $("diagnostics");
  box.classList.remove("muted");
  box.replaceChildren();
  const items = [...(rep.errors || []), ...(rep.warnings || []), ...(rep.info || [])];
  const head = document.createElement("p");
  head.className = "diag-head";
  head.style.margin = "0";
  if (rep.failed) head.textContent = failedText(rep);
  else if (rep.ran && !rep.ok) {
    head.textContent = "The run finished but failed a consistency check: its numbers are not trustworthy " +
                       "(the command line exits with code 4).";
  } else if (rep.ran) head.textContent = items.length ? "The run finished; read the notes below." : "The run finished with no errors and no warnings.";
  else if (!rep.ok) head.textContent = "The configuration does not run:";
  else head.textContent = items.length ? "The configuration runs; read the notes below." : "No errors, no warnings.";
  box.appendChild(head);
  for (const d of items) {
    const div = document.createElement("div");
    div.className = `diag ${d.severity}`;
    const title = document.createElement("div");
    const code = document.createElement("code");
    code.textContent = d.code;
    const sev = document.createElement("b");
    sev.textContent = `${d.severity} `;
    title.append(sev, code);
    if (d.paths && d.paths.length) title.append(` · ${d.paths.join(", ")}`);
    const msg = document.createElement("div");
    msg.textContent = `${d.message} ${d.consequence || ""}`.trim();
    if (msg.textContent.includes("\n")) msg.className = "pre";        // a parser message points at a column
    div.append(title, msg);
    if (d.hint) { const h = document.createElement("div"); h.className = "hint"; h.textContent = `Hint: ${d.hint}`; div.appendChild(h); }
    if (d.did_you_mean && d.did_you_mean.length && !(d.hint || "").includes("Did you mean")) {
      const h = document.createElement("div"); h.className = "hint"; h.textContent = `Did you mean: ${d.did_you_mean.join(", ")}?`; div.appendChild(h);
    }
    box.appendChild(div);
  }
  if (rep.effective) {
    const det = document.createElement("details");
    det.className = "effective";
    const s = document.createElement("summary");
    s.textContent = "Effective configuration, every default filled in";
    const pre = document.createElement("pre");
    pre.textContent = rep.effective;
    det.append(s, pre);
    box.appendChild(det);
  }
}

// a run stopped by a simulation error: 'The simulation failed: … (the command line exits with code 4).'
function failedText(res) {
  return `${res.failed[0].toUpperCase()}${res.failed.slice(1)} (the command line exits with code 4).`;
}

// one line for the status: '2 warnings, no errors; details under Diagnostics'
function counts(rep) {
  const n = (k) => (rep[k] || []).length;
  const e = n("errors"), w = n("warnings"), i = n("info");
  const parts = [e ? plural(e, "error") : "no errors", w ? plural(w, "warning") : "no warnings"];
  if (i) parts.push(plural(i, "note"));
  return parts.join(", ");
}

// --------------------------------------------------------------------------- cost of a run

// Browser time of a run ≈ duration × N × (a + b·N) seconds, N the vehicles or nodes; a and b per technology,
// fitted on the presets run in this page (Chrome on a busy workstation, Pyodide 0.27; N from 50 to 400, 3 s runs,
// 802.11p 2 s), within 20% of every run measured. After a run of a few seconds the page rescales the estimate
// to the visitor's device (speed).
const COST = {
  sb_sps: { a: 9.8e-3, b: 7.1e-5 },
  sb_ds: { a: 6.4e-3, b: 3.0e-6 },
  ieee80211p: { a: 7.3e-3, b: 1.2e-5 },
};
const SPREAD = [0.7, 1.4];               // the range shown around the estimate

function estimate(rep) {
  const c = rep.cost;
  if (!c) return null;
  const k = COST[c.technology] || COST.sb_sps;
  const mid = c.duration_s * c.nodes * (k.a + k.b * c.nodes);
  return { raw: mid, mid: mid * speed, lo: mid * speed * SPREAD[0], hi: mid * speed * SPREAD[1] };
}

function seconds(est) {
  const lo = Math.max(1, Math.round(est.lo)), hi = Math.max(lo + 1, Math.round(est.hi));
  return est.hi < 1.5 ? "about a second" : `about ${lo} to ${hi} s`;
}

// --------------------------------------------------------------------------- check

// check() from a control: a failure goes to the status line, except Stop, which says so itself
function checkNow(prefix = "") {
  return check(prefix).catch((err) => {
    if (err.message !== "stopped") status(`The check stopped: ${err.message}`, false);
    return null;
  });
}

async function check(prefix = "") {
  if (!ready) return null;
  const rep = await call("check", $("yaml").value);
  lastCheck = rep;
  renderDiagnostics(rep);
  const est = estimate(rep);
  $("cost").textContent = est == null ? "" :
    `${plural(rep.cost.nodes, rep.cost.scenario === "fixed" ? "node" : "vehicle")}, ${num(rep.cost.duration_s, rep.cost.duration_s % 1 ? 1 : 0)} s simulated: ${seconds(est)} here`;
  presetNote(rep);
  if (!running) {
    status(`${prefix}${rep.ok ? "Checked" : "The configuration does not run"}: ${counts(rep)}; details under Diagnostics.`, false);
  }
  return rep;
}

// --------------------------------------------------------------------------- run

async function runIt() {
  if (running || !ready) return;           // a second click while the first one is still checking
  running = true;
  sync();
  const hadFocus = document.activeElement === $("run");
  let t0 = 0;
  try {
    const rep = await check();
    if (!rep || !rep.ok) {
      if (rep) status(`The configuration does not run: ${counts(rep)}; details under Diagnostics.`, false);
      return;
    }
    const est = estimate(rep);
    if (est && est.mid > LONG_S && !confirmLong) {
      confirmLong = true;
      status(`This run would take ${seconds(est)} in the browser. Press Run again to start it, or shorten simulation.duration_s.`, false);
      return;
    }
    confirmLong = false;
    $("stop").hidden = false;
    if (hadFocus || document.activeElement === document.body) $("stop").focus();
    t0 = performance.now();
    status("Running… the page stays responsive; Stop ends the run.", true, t0);
    const res = await call("simulate", $("yaml").value);
    const took = (performance.now() - t0) / 1000;
    if (res.ran) {
      if (est && took > 3) speed = Math.min(10, Math.max(0.1, took / est.raw));
      lastResult = { res, n: ++runs, yaml: $("yaml").value };
      showResult();
      renderDiagnostics({ ...res, ran: true, effective: lastCheck && lastCheck.effective,
                          errors: res.diagnostics.filter((d) => d.severity === "error"),
                          warnings: res.diagnostics.filter((d) => d.severity === "warning"),
                          info: res.diagnostics.filter((d) => d.severity === "info") });
      status(res.ok ? `Done in ${num(took, 1)} s: results below.`
        : "The run finished but failed a consistency check: its numbers are not trustworthy (the command line exits with code 4).", false);
      goToResults();
    } else {
      renderDiagnostics(res);
      status(res.failed ? failedText(res)
        : `The configuration does not run: ${counts(res)}; details under Diagnostics.`, false);
    }
  } catch (err) {
    if (err.message !== "stopped") status(`The run stopped: ${err.message}`, false);
  } finally {
    running = false;
    $("stop").hidden = true;
    sync();
    if (document.activeElement === $("stop") || document.activeElement === document.body) {
      if (ready) $("run").focus();
    }
  }
}

function goToResults() {
  const focus = document.activeElement;
  if (focus !== $("stop") && focus !== document.body && focus !== $("run")) return;   // the reader is elsewhere
  $("results").scrollIntoView({ behavior: reduceMotion.matches ? "auto" : "smooth", block: "start" });
  $("results-title").focus({ preventScroll: true });
}

// --------------------------------------------------------------------------- results

const KM = (v) => String(+v.toFixed(3));              // 90, 2.5: a distance with no trailing zeros
const signed = (v, f) => (v > 0 ? "+" : "") + f(v);   // num() writes the minus

function metrics(res) {
  const prr = res.prr, s = res.summary, bin = prr.bin_m || prr.distance_m[0] * 2;
  const colocated = res.config.scenario.type === "fixed" && prr.total.slice(1).every((t) => !t);
  const at = (d) => {                                  // the bin [d − bin, d), as `wilabv2xsim run` prints it
    const k = Math.trunc(d / bin + 1e-9) - 1;
    return k >= 0 && k < prr.prr.length ? { v: prr.prr[k], from: k * bin, to: (k + 1) * bin } : { v: null };
  };
  const k10 = Math.ceil(10 / bin - 1e-9);              // as Metrics.prr_within(10)
  const tot10 = prr.total.slice(0, k10).reduce((a, b) => a + b, 0);
  const rx10 = prr.received.slice(0, k10).reduce((a, b) => a + b, 0);
  return { colocated, p100: at(100), p300: at(300), within10: tot10 ? rx10 / tot10 : null, bin,
           paoi: s.paoi_mean_ms, tx: s.transmissions, gen: s.generated };
}

function prrSeries(res) {
  const prr = res.prr;
  return prr.distance_m.map((d, i) => ({ x: d, y: prr.prr[i], t: prr.total[i] }))
    .filter((p) => p.t > 0 && p.y != null && p.x <= 1000).map(({ x, y }) => ({ x, y }));
}

function paoiSeries(res) {
  const h = res.paoi.hist, total = h.reduce((a, b) => a + b, 0);
  let above = total;
  const ccdf = [];
  for (let b = 0; b < h.length && total; b++) {      // P(PAoI ≥ upper edge of bin b), every 5 ms
    above -= h[b];
    if (above <= 0) break;
    if (b % 5 === 4) ccdf.push({ x: (b + 1) * res.paoi.bin_ms, y: above / total });
  }
  return ccdf;
}

function tiles(m, k) {
  const delta = (v, kv, f) => (k && v != null && kv != null ? `run ${kept.n}: ${f(kv)} (${signed(v - kv, f)})` : "");
  const prr = (v) => num(v, 3);
  const ms = (v) => `${num(v, 0)} ms`;
  const line = (...parts) => parts.filter(Boolean).join("; ");
  const out = [];
  if (m.colocated) {
    const t = tile("PRR within 10 m", prr(m.within10), line("all the nodes at the same place", delta(m.within10, k && k.within10, prr)));
    t.classList.add("wide");
    out.push(t);
  } else {
    for (const [d, p, kp] of [[100, m.p100, k && k.p100], [300, m.p300, k && k.p300]]) {
      out.push(tile(`PRR at ${d} m`, prr(p.v), line(p.from != null ? `bin ${KM(p.from)}–${KM(p.to)} m` : "no such bin",
                                                     delta(p.v, kp && kp.v, prr))));
    }
  }
  out.push(tile("Mean PAoI", m.paoi == null ? "–" : ms(m.paoi), line(`links up to ${KM(lastResult.res.config.metrics.paoi_max_distance_m)} m`, delta(m.paoi, k && k.paoi, ms))),
           tile("Transmissions", String(m.tx ?? "–"), line(`${m.gen ?? "–"} packets generated`, delta(m.tx, k && k.tx, String))));
  return out;
}

let prrChart, paoiChart;
function showResult() {
  const res = lastResult.res;
  const m = metrics(res);
  const k = kept && kept !== lastResult ? metrics(kept.res) : null;
  $("summary").replaceChildren(...tiles(m, k));
  $("results").hidden = false;
  const describe = (r) => {
    const c = r.res.config, tc = c.technology;
    const tech = tc.type === "nr_sidelink" ? `NR sidelink ${tc.scheduling === "sb_sps" ? "SB-SPS" : "SB-DS"}` : "IEEE 802.11p";
    return `run ${r.n}: ${tech}, ${num(c.simulation.duration_s, c.simulation.duration_s % 1 ? 1 : 0)} s simulated, seed ${c.simulation.seed}, ` +
           `WiLabV2Xsim ${r.res.version}, computed in your browser in ${num(r.res.seconds, 1)} s`;
  };
  const meta = [describe(lastResult)];
  if (k) meta.push(`kept ${describe(kept)}`);
  $("results-meta").textContent = meta.map((s) => s[0].toUpperCase() + s.slice(1)).join(". ") + ".";
  $("keep").disabled = kept === lastResult;
  $("forget").hidden = !kept;

  // the kept run keeps its colour; the newer one takes the next
  const shown = [kept, kept === lastResult ? null : lastResult].filter(Boolean);
  const two = shown.length > 1;
  const label = (r) => `run ${r.n}${r === kept ? " (kept)" : ""}`;
  const color = (i) => (i === 0 ? "--series-1" : "--series-2");

  const prrShown = shown.filter((r) => !metrics(r.res).colocated);
  if (prrShown.length) {
    if (!prrChart) {
      prrChart = lineChart($("chart-prr"), { title: "Packet reception ratio by distance", xLabel: "distance (m)", yLabel: "PRR",
                                             height: 260, xDomain: [0, 1000], yDomain: [0, 1], xFormat: (v) => num(v, 0),
                                             tipFormat: (v) => num(v, 3) });
    }
    prrChart.setOptions({ showLegend: two });
    prrChart.update(shown.map((r, i) => (metrics(r.res).colocated ? null
      : { name: label(r), color: color(i), kind: "line", data: prrSeries(r.res) })).filter(Boolean));
  }
  $("chart-prr").hidden = !prrShown.length;
  $("prr-caption").textContent = m.colocated
    ? "All the nodes are at the same place: the PRR has one value, PRR within 10 m, in the Summary."
    : `Bins of ${KM(m.bin)} m; a bin with no packet is left out.`;

  const paoi = shown.map((r, i) => ({ name: label(r), color: color(i), kind: "line", data: paoiSeries(r.res) }));
  const ys = paoi.flatMap((s) => s.data.map((p) => p.y)).filter((y) => y > 0);
  const xs = paoi.flatMap((s) => s.data.map((p) => p.x));
  const yLo = Math.max(1e-6, 10 ** Math.floor(Math.log10(Math.min(...ys, 0.1))));
  const xHi = [500, 1000, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000, 15000, 20000, 30000, 50000].find((v) => v >= Math.max(...xs, 1)) || Math.max(...xs);
  if (!paoiChart) {
    paoiChart = lineChart($("chart-paoi"), { title: "Distribution of the peak age of information", xLabel: "peak age x (ms)",
                                             yLabel: "P(PAoI ≥ x), log scale", height: 260, log: true, xFormat: (v) => num(v, 0) });
  }
  paoiChart.setOptions({ showLegend: two, xDomain: [0, xHi], yDomain: [yLo, 1] });
  paoiChart.update(paoi, { xDomain: [0, xHi] });
  const dur = res.config.simulation.duration_s;
  $("paoi-caption").textContent = `Share of the peaks at least x, on links up to ${KM(res.config.metrics.paoi_max_distance_m)} m. ` +
    `A peak longer than the run (${num(dur, dur % 1 ? 1 : 0)} s) cannot be recorded.`;
  markStale();
}

// The results belong to the last run: dimmed, with a note, once the editor changes or when the run failed a check.
function markStale() {
  if (!lastResult) return;
  const stale = $("yaml").value !== lastResult.yaml;
  const untrusted = !lastResult.res.ok;
  $("results").classList.toggle("dim", stale || untrusted);
  $("summary").classList.toggle("dim", stale || untrusted);
  const note = $("results-note");
  note.hidden = !stale && !untrusted;
  note.classList.toggle("critical", untrusted);
  note.textContent = [
    untrusted ? "Not trustworthy: this run failed a consistency check (the command line exits with code 4)." : "",
    stale ? "From the previous configuration: the editor has changed since this run." : "",
  ].filter(Boolean).join(" ");
  const side = $("summary-note");
  side.hidden = note.hidden;
  side.classList.toggle("critical", untrusted);
  side.textContent = untrusted ? "Not trustworthy: the run failed a consistency check." : "From the previous configuration.";
}

// --------------------------------------------------------------------------- controls

$("preset").addEventListener("change", (e) => { if (!running && e.target.value) choose(e.target.value); });
$("check").addEventListener("click", () => { if (!running) checkNow(); });
$("run").addEventListener("click", () => runIt());
$("stop").addEventListener("click", () => {
  worker.terminate();
  failAll("stopped");
  $("stop").hidden = true;
  startWorker(true);                              // a fresh Python; the files are cached, so it is quick
  status("Run stopped. Restarting Python…");
});
$("yaml").addEventListener("input", () => {
  edited = true;
  confirmLong = false;
  current = "";
  $("preset").value = "";
  $("share-out").hidden = true;
  linkNote = "";
  markStale();
});
window.addEventListener("hashchange", () => { if (ready && !running && readLink()) applyLink(); });

function save(text, name, type) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
$("download").addEventListener("click", () => {
  if (lastResult) save(JSON.stringify(lastResult.res, null, 1), "wilabv2xsim-result.json", "application/json");
});
$("save-yaml").addEventListener("click", () => save($("yaml").value, "my_configuration.yaml", "application/yaml"));

$("share").addEventListener("click", async () => {
  const text = $("yaml").value;
  const hash = origin && origin.yaml === text ? origin.hash : `config=${encodeConfig(text)}`;
  const url = `${location.href.split("#")[0]}#${hash}`;
  const b = $("share");
  try {
    await navigator.clipboard.writeText(url);
    $("share-out").hidden = true;
    b.textContent = "Link copied";
    announce("The link to this configuration is copied to the clipboard");
    setTimeout(() => { b.textContent = "Share this configuration"; }, 1500);
  } catch {                                       // no clipboard access: show the link, selected
    $("share-out").hidden = false;
    $("share-url").value = url;
    $("share-url").focus();
    $("share-url").select();
  }
});

$("keep").addEventListener("click", () => {
  if (!lastResult) return;
  kept = lastResult;
  showResult();
  $("forget").focus();                              // Keep is now disabled: the focus would be lost on it
  announce(`Run ${kept.n} kept: the next run is drawn next to it`);
});
$("forget").addEventListener("click", () => {
  kept = null;
  showResult();
  $("keep").focus();
  announce("The kept run is forgotten");
});

// --------------------------------------------------------------------------- start

gallery = loadJson("../data/presets.json");
gallery.catch(() => {});                        // the note under the editor then leaves the gallery out
$("install").textContent = `pip install wilabv2xsim==${VERSION}\nwilabv2xsim run my_configuration.yaml`;

// About 10 MB to download: on a small screen or with data saving on, Python loads when the visitor asks for it.
if (navigator.connection?.saveData || matchMedia("(max-width: 640px)").matches) {
  $("gate").hidden = false;
  $("preset").replaceChildren(new Option("Load the simulator first", ""));
  status("The simulator is not loaded yet.", false);
  $("load").addEventListener("click", () => {
    $("gate").hidden = true;
    $("status").focus();
    startWorker();
  });
} else {
  startWorker();
}
