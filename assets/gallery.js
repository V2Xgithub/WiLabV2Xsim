// "Preset gallery": the presets of the package that the site shows, run with ten seeds by
// generate/make_data.py (data/presets.json). A chart compares up to three presets; a card describes each one.
//
// Address: results/presets.html#<preset> scrolls to its card; #metric=prr|delay|paoi&compare=a,b,c draws those
// presets (in slots 1, 2, 3: --series-1, -2, -3) for that metric. The page writes the second form back with
// history.replaceState whenever the reader changes the metric or the presets.
import { loadInto, num, pm, tile, LESSONS } from "./site.js";
import { lineChart } from "./chart.js";

const $ = (id) => document.getElementById(id);
const MAX = 3;                  // the three categorical colours that stay apart for every pair of lines
// slot 1 then slot 2: 802.11p in --series-1 and SB-SPS with sensing in --series-2, the colours of the lessons
const DEFAULT = ["ieee80211p_highway", "nr_sbsps_highway"];
// the order of the page: the reference first, then its variants, the validation case;
// a preset not listed here comes last, in the order of the data
const ORDER = ["nr_sbsps_highway", "ieee80211p_highway", "nr_sbds_highway", "validation_aloha"];
// the lessons that explain the mechanism of each preset (numbers of site.js LESSONS)
const LESSON_LINKS = { nr_sbsps_highway: [1, 2, 5], ieee80211p_highway: [4], nr_sbds_highway: [1, 3] };

// a value of the configuration as written: integers as they are, otherwise up to three decimals
const val = (v) => (Number.isInteger(v) ? num(v, 0) : String(+v.toFixed(3)).replace(/^-/, "−"));
const tech = (p) => p.config.technology;
const spectrum = (p) => `${val(tech(p).bandwidth_mhz)} MHz at MCS ${tech(p).mcs}`;

// What each preset is for, in words; the facts in it are read from the configurations.
const NOTES = {
  nr_sbsps_highway: (p) => `The reference scenario for NR sidelink: sensing-based semi-persistent scheduling (Mode 2,
    TS 38.214 Sec. 8.1.4) on the 3GPP highway. Each vehicle reserves a resource and uses it again every
    ${val(p.config.traffic.interval.period_s * 1000)} ms until its counter runs out, then keeps it with probability
    ${val(tech(p).sl_prob_resource_keep)} (<code>sl_prob_resource_keep</code>) and otherwise selects a new one.`,
  ieee80211p_highway: (p, by) => {
    const nr = by.get("nr_sbsps_highway");
    return `The same road, vehicles, packets and channel as <code>nr_sbsps_highway</code>, with IEEE 802.11p instead
      of NR: listen before talking (CSMA/CA).` + (nr ? ` The NR preset uses ${spectrum(nr)}, this one the
      ${val(tech(p).bandwidth_mhz)} MHz channel of 802.11p at MCS ${tech(p).mcs}: side by side they compare these two presets, not the technologies
      at equal spectrum.` : "");
  },
  nr_sbds_highway: (p, by) => {
    const s = p.config.scenario;
    const others = [...by.values()].filter((q) => q !== p && q.config.scenario.type === "highway"
                                                  && q.config.scenario.road_length_m === s.road_length_m);
    const half = others.length && others.every((q) => q.config.scenario.density_per_km === 2 * s.density_per_km);
    return `Sensing-based dynamic scheduling, a new resource for every packet, with aperiodic traffic in the style of
      TR 37.885: the gap between packets is ${val(p.config.traffic.interval.min_interval_s * 1000)} ms plus an
      exponential time of mean ${val(p.config.traffic.interval.mean_extra_s * 1000)} ms, and a packet has
      ${p.config.traffic.size.min_bytes} to ${p.config.traffic.size.max_bytes} bytes.` +
      (half ? ` Half the density of the other ${val(s.road_length_m / 1000)} km presets (${p.nodes} vehicles).` : "") +
      ` The check warns that a packet can still be waiting when the next one arrives; the older one is then replaced,
      and the run reports how many never went on air.`;
  },
  validation_aloha: (p) => {
    const t = tech(p), w = p.stats.prr_colocated && p.stats.prr_colocated.period_slots;
    return `A validation case, not a road: co-located vehicles that do not move, one subchannel, one transmission per
      packet, so that SB-DS behaves as slotted ALOHA. The packet reception ratio has a closed form,
      (1 − 1/W)<sup>N−1</sup>, with N vehicles and W slots in a period: here ${val(p.config.traffic.interval.period_s * 1000)} ms of
      ${val(15 / t.scs_khz)} ms slots (${t.scs_khz} kHz subcarrier spacing${/scs_khz/.test(p.yaml) ? "" : ", the default"}),
      W = ${w}. The
      <a href="validation.html#aloha">validation page</a> sweeps N.`;
  },
};

let data, chart, metric = "prr", xNow = null;
const byName = new Map();
const slots = new Map();        // preset -> colour slot 1..3, kept while it stays on the chart

// --------------------------------------------------------------------------- facts of a card

function technology(c) {
  const t = c.technology;
  if (t.type === "ieee80211p") return `IEEE 802.11p, ${val(t.bandwidth_mhz)} MHz, MCS ${t.mcs}`;
  const sched = { sb_sps: "SB-SPS (sensing-based semi-persistent)", sb_ds: "SB-DS (sensing-based dynamic)" }[t.scheduling]
    || t.scheduling;
  let s = `NR sidelink, ${sched}, ${val(t.bandwidth_mhz)} MHz, ${t.scs_khz} kHz, MCS ${t.mcs}`;
  if (t.scheduling === "sb_sps") s += `, keep ${val(t.sl_prob_resource_keep)}`;
  return s + `, T2 ${val(t.t2_ms)} ms`;
}

function road(c, nodes) {
  const s = c.scenario;
  if (s.type === "fixed") {
    return s.spacing_m ? `${nodes} vehicles that do not move, ${val(s.spacing_m)} m apart`
      : `${nodes} co-located vehicles that do not move`;
  }
  return `highway, ${val(s.road_length_m / 1000)} km${s.wrap_around ? " ring" : ", straight"}, ` +
    `${s.lanes_per_direction} + ${s.lanes_per_direction} lanes, ${nodes} vehicles (${val(s.density_per_km)} per km), ` +
    `${val(s.speed_kmh)} ± ${val(s.speed_std_kmh)} km/h`;
}

function traffic(c) {
  const { interval: i, size: z, delay_budget_s: b } = c.traffic;
  const size = z.type === "fixed" ? `${z.bytes} bytes`
    : z.type === "uniform_steps" ? `${z.min_bytes} to ${z.max_bytes} bytes in steps of ${z.step_bytes}` : z.type;
  const when = i.type === "periodic" ? `every ${val(i.period_s * 1000)} ms`
    : i.type === "aperiodic" ? `every ${val(i.min_interval_s * 1000)} ms + exponential, mean ${val(i.mean_extra_s * 1000)} ms`
      : i.type;
  return `${size} ${when}, delay budget ${val(b * 1000)} ms`;
}

function channel(c) {
  const ch = c.channel, pl = ch.path_loss;
  const name = {
    "3gpp_highway": () => "3GPP highway path loss", winner_b1: () => "WINNER+ B1 path loss",
    single_slope: () => `single-slope path loss (${val(pl.l0_db)} dB, exponent ${val(pl.beta)})`,
    constant: () => `constant loss of ${val(pl.loss_db)} dB`,
  }[pl.model];
  const parts = [name ? name() : pl.model];
  if (ch.shadowing_std_db) parts.push(`shadowing ${val(ch.shadowing_std_db)} dB, correlated over ${val(ch.decorrelation_m)} m`);
  else parts.push("no shadowing");
  if (ch.nlosv_db_per_vehicle) parts.push(`${val(ch.nlosv_db_per_vehicle)} dB per vehicle in the way`);
  if (ch.rayleigh_fading) parts.push("Rayleigh fading");
  return parts.join(", ");
}

function yaml(v, ind = "") {
  // the effective configuration as YAML: nested mappings of plain values only
  return Object.entries(v).map(([k, x]) => (x && typeof x === "object"
    ? `${ind}${k}:\n${yaml(x, ind + "  ")}` : `${ind}${k}: ${x === null ? "null" : x}`)).join("\n");
}

function node(tag, attrs = {}, ...children) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "html") e.innerHTML = v;
    else if (k === "text") e.textContent = v;
    else e.setAttribute(k, v);
  }
  e.append(...children.filter((c) => c != null));
  return e;
}

// a mean and its interval, with a unit: "18.2 ± 0.3%", "48.6 ± 0.4 ms"
const stat = (s, unit = "", scale = 1) => (s && s.mean != null ? pm(scale * s.mean, scale * s.ci95) + unit : "–");

// --------------------------------------------------------------------------- compare

const METRICS = {
  prr: {
    label: "PRR", xLabel: "distance (m)", yLabel: "PRR", log: false, yDomain: [0, 1],
    tipFormat: (v) => num(v, 3), yTickFormat: (v) => val(v),
    series: (p) => p.prr && p.prr.distance_m.map((x, i) => ({ x, y: p.prr.mean[i], ci: p.prr.ci95[i] })),
    caption: (chosen) => `Packet reception ratio by distance between transmitter and receiver, in
      ${val((chosen.find((p) => p.prr) || data.presets.find((p) => p.prr) || { prr: { bin_m: 10 } }).prr.bin_m)} m bins:
      of the packets generated for receivers at that distance, the share decoded; a packet that never went on air
      counts as lost at all of them (see “Never sent” on the card).`,
  },
  delay: {
    label: "delay", xLabel: "delay (ms)", yLabel: "P(delay < x)", log: false, yDomain: [0, 1],
    tipFormat: (v) => num(v, 3), yTickFormat: (v) => val(v),
    series: (p) => p.delay.x_ms.map((x, i) => ({ x, y: p.delay.mean[i], ci: p.delay.ci95[i] })),
    caption: (chosen) => {
      const d = [...new Set((chosen.length ? chosen : data.presets).map((p) => p.config.metrics.max_distance_m))];
      return `Delay from generation to decoding, one value per receiver that decoded the packet, at any distance up
        to <code>metrics.max_distance_m</code> (${d.map(val).join(" or ")} m${d.length === 1 ? " in these presets" : ""}):
        the share decoded in less than x. With NR the delay is spread over the selection window; with 802.11p it is a
        few milliseconds.`;
    },
  },
  paoi: {
    label: "PAoI", xLabel: "peak age (ms)", yLabel: "P(PAoI ≥ x), log scale", log: true, yDomain: [1e-6, 1],
    series: (p) => p.paoi.x_ms.map((x, i) => ({ x, y: p.paoi.mean[i], ci: p.paoi.ci95[i] })),
    caption: (chosen) => {
      const r = [...new Set((chosen.length ? chosen : data.presets).map((p) => p.paoi.max_distance_m))];
      return `Peak age of information on links up to ${r.map(val).join(" or ")} m: the age of the latest packet
        received from a vehicle, just before the next one arrives. A curve stops where fewer than
        ${data.meta.paoi_min_samples} peaks of the ${data.meta.seeds.length} runs lie beyond.`;
    },
  },
};

function xDomain(m, chosen) {
  if (m === "prr") return [0, 1000];
  const ends = chosen.map((p) => (m === "delay" ? p.delay.x_ms : p.paoi.x_ms).at(-1));
  const step = m === "delay" ? 10 : 500;
  return [0, Math.max(step, Math.ceil(Math.max(...ends, 0) / step) * step)];
}

// NR and 802.11p on the same chart: say that the presets differ in spectrum and modulation
function spectrumNote(chosen) {
  const nr = chosen.filter((p) => tech(p).type === "nr_sidelink");
  const p11 = chosen.filter((p) => tech(p).type === "ieee80211p");
  if (!nr.length || !p11.length) return "";
  const list = (ps, what, f) => {
    const d = [...new Set(ps.map(f))];
    return d.length === 1 ? `${what} ${d[0]}` : `${what} ${ps.map((p) => `${f(p)} (${p.name})`).join(" and ")}`;
  };
  const own = (p) => `its ${val(tech(p).bandwidth_mhz)} MHz channel at MCS ${tech(p).mcs}`;
  return ` ${list(nr, "NR on", spectrum)}, ${list(p11, "802.11p on", own)}: this compares the presets, not the ` +
    "technologies at equal spectrum.";
}

function chosenPresets() {
  return data.presets.filter((p) => slots.has(p.name)).sort((a, b) => slots.get(a.name) - slots.get(b.name));
}

function drawChart() {
  const M = METRICS[metric];
  const chosen = chosenPresets();
  const shown = chosen.filter((p) => M.series(p));
  const series = shown.map((p) => ({
    name: p.name, color: `--series-${slots.get(p.name)}`, kind: "line", band: true,
    data: M.series(p).map((d) => ({ x: d.x, y: d.y, lo: d.y - d.ci, hi: d.y + d.ci })),
  }));
  const xd = xDomain(metric, chosen);
  const opts = {
    xLabel: M.xLabel, yLabel: M.yLabel, log: M.log, yDomain: M.yDomain, tipFormat: M.tipFormat,
    yTickFormat: M.yTickFormat,
    title: `${M.yLabel} against ${M.xLabel}: ${series.map((s) => s.name).join(", ") || "no preset chosen"}`,
  };
  if (!chart) {
    chart = lineChart($("chart"), { ...opts, xDomain: xd, height: 320, zoom: true,
                                    xFormat: (v) => val(v), xTipFormat: (v) => val(v) });
  } else {
    if (!xNow || xNow[0] !== xd[0] || xNow[1] !== xd[1]) opts.xDomain = xd;   // a new range resets the zoom
    chart.setOptions(opts);
  }
  xNow = xd;
  chart.update(series);

  const missing = chosen.filter((p) => !M.series(p)).map((p) => p.name);
  const notes = [];
  if (!chosen.length) notes.push("Choose a preset to draw it.");
  if (missing.length) notes.push(`${missing.join(", ")}: co-located vehicles, so no distances to draw; the PRR is on its card.`);
  notes.push(slots.size >= MAX ? `Up to ${MAX} at once: remove one to add another.` : `Up to ${MAX} presets at once.`);
  $("chip-note").textContent = notes.join(" ");
  $("chart-caption").innerHTML = `${M.caption(chosen).replace(/\s+/g, " ")} Lines: mean of the ` +
    `${data.meta.seeds.length} runs; bands: 95% confidence interval of the mean.${spectrumNote(shown)} ` +
    // a touch only zooms by dragging (chart.js takes two clicks from a mouse or a pen only)
    `Drag across the chart${matchMedia("(any-pointer: fine)").matches ? ", or click twice," : ""} to zoom; with the ` +
    "keyboard, the arrows move along the curves, + and − zoom, 0 resets.";
}

function writeHash() {
  const names = chosenPresets().map((p) => p.name);
  history.replaceState(null, "", `#metric=${metric}&compare=${names.join(",")}`);
}

function toggle(name) {
  if (slots.has(name)) slots.delete(name);
  else if (slots.size < MAX) {
    const used = new Set(slots.values());
    slots.set(name, [1, 2, 3].find((k) => !used.has(k)));
  }
  syncControls();
  drawChart();
  writeHash();
}

function syncControls() {
  for (const o of $("metric").querySelectorAll("button")) o.setAttribute("aria-pressed", String(o.dataset.metric === metric));
  for (const b of $("chips").children) {
    const on = slots.has(b.dataset.name);
    b.setAttribute("aria-pressed", String(on));
    b.disabled = !on && slots.size >= MAX;
    b.firstElementChild.style.background = on ? `var(--series-${slots.get(b.dataset.name)})` : "transparent";
  }
  for (const b of document.querySelectorAll("[data-compare]")) {
    const on = slots.has(b.dataset.compare);
    b.setAttribute("aria-pressed", String(on));
    b.textContent = on ? "On the chart" : "Compare";
    b.disabled = !on && slots.size >= MAX;
  }
}

// The address after '#', decoded; one that cannot be decoded (a stray '%') is read as it is.
function hashText() {
  const raw = location.hash.slice(1);
  try { return decodeURIComponent(raw); } catch { return raw; }
}

// #metric=paoi&compare=a,b: the chart to draw; null when the address names a card (or nothing)
function readHash() {
  const h = hashText();
  if (!/(^|&)(metric|compare)=/.test(h)) return null;
  const q = new URLSearchParams(h);
  return { metric: q.get("metric"), compare: q.has("compare") ? q.get("compare").split(",").filter(Boolean) : null };
}

function applyHash(q) {
  if (q.metric && q.metric in METRICS) metric = q.metric;
  if (q.compare) {
    slots.clear();
    q.compare.filter((n) => byName.has(n) && !slots.has(n)).slice(0, MAX).forEach((n, i) => slots.set(n, i + 1));
  }
}

// --------------------------------------------------------------------------- table and cards

function glance() {
  const t = $("glance");
  const head = t.createTHead().insertRow();
  for (const h of ["Preset", "Technology", "Vehicles", "PRR at 100 m", "PRR at 300 m", "Mean delay", "Mean PAoI"]) {
    head.appendChild(node("th", { scope: "col", text: h }));
  }
  const body = t.createTBody();
  for (const p of data.presets) {
    const tr = body.insertRow();
    tr.appendChild(node("th", { scope: "row" }, node("a", { href: `#${p.name}` }, node("code", { text: p.name }))));
    const tc = tech(p);
    tr.insertCell().textContent = tc.type === "ieee80211p" ? "802.11p"
      : `NR ${{ sb_sps: "SB-SPS", sb_ds: "SB-DS" }[tc.scheduling] || tc.scheduling}`;
    tr.insertCell().textContent = String(p.nodes);
    const s = p.stats;
    if (s.prr_colocated) {
      const td = tr.insertCell();
      td.colSpan = 2;
      td.style.textAlign = "center";
      td.textContent = `co-located: ${stat(s.prr_colocated)}`;
    } else {
      tr.insertCell().textContent = stat(s.prr_100);
      tr.insertCell().textContent = stat(s.prr_300);
    }
    tr.insertCell().textContent = stat(s.delay_mean_ms, " ms");
    tr.insertCell().textContent = stat(s.paoi_mean_ms, " ms");
  }
}

function diagnostic(d, where, text) {
  return node("div", { class: `diag ${d.severity}` },
    node("div", {}, node("b", { text: `${d.severity} ` }), node("code", { text: d.code }), ` · ${where}`),
    node("div", { text }),
    d.hint ? node("div", { class: "hint", text: `Hint: ${d.hint}` }) : null);
}

function diagnostics(p) {
  const out = [];
  for (const d of p.check) out.push(diagnostic(d, "before the run", `${d.message} ${d.consequence || ""}`.trim()));
  for (const d of p.run) {
    out.push(diagnostic(d, `after ${d.runs} of ${p.seeds.length} runs`,
                        `Seed ${d.seed}: ${d.message} ${d.consequence || ""}`.trim()));
  }
  if (!out.length) out.push(node("p", { class: "small muted", style: "margin:6px 0", text: "No warnings, before or after the runs." }));
  return out;
}

function lessonLinks(p) {
  // validation_aloha: its note links the validation page, which sweeps it
  const ls = (LESSON_LINKS[p.name] || []).map((n) => LESSONS.find((l) => l.number === n)).filter(Boolean);
  if (!ls.length) return null;
  const out = node("p", { class: "small mechanism" }, "Learn the mechanism: ");
  ls.forEach((l, i) => {
    if (i) out.append(i === ls.length - 1 ? " and " : ", ");
    out.append(node("a", { href: `../${l.href}`, text: `lesson ${l.number} (${l.short})` }));
  });
  out.append(".");
  return out;
}

function card(p) {
  const c = p.config, s = p.stats;
  const facts = node("dl", { class: "facts" });
  for (const [k, v] of [["Technology", technology(c)], ["Road", road(c, p.nodes)], ["Traffic", traffic(c)],
                        ["Channel", channel(c)],
                        ["Run", `${val(c.simulation.duration_s)} s` + (c.simulation.warmup_s
                          ? `, the first ${val(c.simulation.warmup_s)} s not counted` : ", all of it counted")]]) {
    facts.append(node("dt", { text: k }), node("dd", { text: v }));
  }
  const tiles = node("div", { class: "stats" });
  if (s.prr_colocated) {
    tiles.append(tile("PRR, co-located", stat(s.prr_colocated),
                      `closed form ${num(s.prr_colocated.closed_form, 3)}, W = ${s.prr_colocated.period_slots}`));
  } else {
    tiles.append(tile("PRR at 100 m", stat(s.prr_100), `bin ${s.prr_100.from_m}–${s.prr_100.to_m} m`),
                 tile("PRR at 300 m", stat(s.prr_300), `bin ${s.prr_300.from_m}–${s.prr_300.to_m} m`));
  }
  tiles.append(tile("Mean delay", stat(s.delay_mean_ms, " ms"), "per receiver that decoded"),
               tile("Mean PAoI", stat(s.paoi_mean_ms, " ms"), `links up to ${val(p.paoi.max_distance_m)} m`));
  if (s.not_sent && s.not_sent.mean > 0) {
    tiles.append(tile("Never sent", stat(s.not_sent, "%", 100), "packets that never went on air"));
  }
  const cmd = `# one run, seed 1, as the preset ships\nwilabv2xsim run ${p.name}\n` +
    `# the ${p.seeds.length} runs of this page\nfor s in $(seq ${p.seeds[0]} ${p.seeds.at(-1)}); do\n` +
    `  wilabv2xsim run ${p.name} --set simulation.seed=$s\ndone`;
  const heading = `${p.name}-heading`;              // the buttons of every card share their text: the name says whose
  const compare = node("button", { class: "button", type: "button", "data-compare": p.name, "aria-pressed": "false",
                                   "aria-describedby": heading, text: "Compare" });
  compare.addEventListener("click", () => {
    toggle(p.name);
    $("chart").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
                                block: "center" });
  });
  const note = NOTES[p.name] ? NOTES[p.name](p, byName) : "";
  return node("article", { class: "panel preset", id: p.name },
    node("h3", { id: heading }, node("code", { text: p.name })),
    node("p", { class: "title", text: p.title }),
    node("div", { class: "body" },
      node("div", {},
        node("p", { style: "margin:0", html: note }),
        lessonLinks(p),
        facts,
        node("pre", {}, node("code", { text: cmd })),
        node("div", { class: "actions" }, compare,
             node("a", { class: "button", href: `../tools/try.html#preset=${p.name}`, "aria-describedby": heading,
                         text: "Try it in the browser" })),
        node("details", {}, node("summary", { text: "The preset file" }), node("pre", {}, node("code", { text: p.yaml }))),
        node("details", {}, node("summary", { text: "Every parameter, with the defaults filled in" }),
             node("pre", {}, node("code", { text: yaml(c) })))),
      node("div", {}, tiles, ...diagnostics(p))));
}

function chip(p) {
  const id = `chip-${p.name}`;
  const b = node("button", { class: "chip", type: "button", "data-name": p.name, "aria-pressed": "false",
                             "aria-label": p.name, "aria-describedby": `${id}-title` },
    node("i", { "aria-hidden": "true" }),
    node("span", {}, node("span", { class: "chip-name", text: p.name }),
         node("span", { class: "chip-title", id: `${id}-title`, text: p.title })));
  b.addEventListener("click", () => toggle(p.name));
  return b;
}

// --------------------------------------------------------------------------- start

async function main() {
  data = await loadInto("../data/presets.json", "meta", "The data of this page");
  if (!data) return;
  const rank = (p) => (ORDER.includes(p.name) ? ORDER.indexOf(p.name) : ORDER.length);
  data.presets.sort((a, b) => rank(a) - rank(b));
  for (const p of data.presets) byName.set(p.name, p);
  const m = data.meta;
  $("meta").textContent = `WiLabV2Xsim ${m.version}, ${data.presets.length} presets, seeds ${m.seeds[0]} to ` +
    `${m.seeds.at(-1)}, generated on ${m.generated}.`;
  const code = $("reproduce-code");
  if (code) {
    code.textContent = code.textContent
      .replace(/^pip install wilabv2xsim.*$/m, `pip install wilabv2xsim==${m.version}`)
      .replace(/seq \d+ \d+/, `seq ${m.seeds[0]} ${m.seeds.at(-1)}`);
  }
  $("chips").replaceChildren(...data.presets.map(chip));
  glance();
  $("presets").replaceChildren(...data.presets.map(card));
  DEFAULT.forEach((n, i) => { if (byName.has(n)) slots.set(n, i + 1); });
  const q = readHash();
  if (q) applyHash(q);
  for (const b of $("metric").querySelectorAll("button")) {
    b.addEventListener("click", () => {
      metric = b.dataset.metric;
      syncControls();
      drawChart();
      writeHash();
    });
  }
  syncControls();
  drawChart();
  if (q) $("compare").scrollIntoView();
  else if (location.hash) document.getElementById(hashText())?.scrollIntoView();
  addEventListener("hashchange", () => {
    const h = readHash();
    if (!h) return;                       // a card: the browser scrolls to it
    applyHash(h);
    syncControls();
    drawChart();
    $("compare").scrollIntoView();
  });
}

main().catch((err) => {
  console.error(err);
  $("meta").textContent = `The page could not be drawn: ${err.message}. Reload the page to try again.`;
});
