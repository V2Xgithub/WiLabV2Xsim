// Lesson 5 "One link on the highway": a replay of one link of a simulator run (data/highway_link.json, written by
// generate/link_trace.py). The page draws the road at each packet, every packet of the link, the link budget of the
// current packet on one dBm axis, and the age of information at the receiver. Two what-ifs recompute the outcomes
// from the recorded budget (an illustration, not a new run). Every number in the texts is read from the trace.
import { lineChart } from "./chart.js";
import { loadInto, loadJson, num, pct, plural, announce } from "./site.js";
import { createLesson, slider, watchVisible } from "./lesson.js";

const CAUSES = {
  "received": { cls: "rcv", label: "received" },
  "vehicles in the way": { cls: "way", label: "lost to vehicles in the way" },
  "interference": { cls: "int", label: "lost to interference" },
  "too weak": { cls: "weak", label: "lost, too weak" },
  "half duplex": { cls: "hd", label: "lost, receiver transmitting" },
  "not sent": { cls: "ns", label: "not sent" },
};
const PER_ROW = 50;                                 // packets in a row of the strip (5 s)
const SPAN = 400;                                   // metres of road shown
const AXIS = [-120, -30];                           // dBm axis of the budget
const $ = (id) => document.getElementById(id);
const mw = (dbm) => 10 ** (dbm / 10);
const db = (x) => 10 * Math.log10(x);
const signed = (v, d = 1) => (v > 0 ? "+" : "") + num(v, d);
const range = (a, d = 0) => `${num(Math.min(...a), d)} to ${num(Math.max(...a), d)}`;
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const word = (n) => ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"][n] ?? String(n);
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

// theme colours for the canvas, read once and again on each theme change (not on every draw)
const C = {};
function readColors() {
  const cs = getComputedStyle(document.documentElement);
  for (const t of ["--surface-1", "--surface-2", "--axis", "--text-primary", "--text-secondary", "--text-muted",
                   "--series-2", "--series-3", "--cell-own", "--cell-collision"]) C[t] = cs.getPropertyValue(t).trim();
  C.font = getComputedStyle(document.body).fontFamily;
}

const data = await loadInto("../data/highway_link.json", "road-status", "The trace of the link");
if (data && !(data.meta.prr_run_link_bins && data.meta.subchannel_mhz && data.interference)) {
  // an older trace (a cached file) without the fields of generate/link_trace.py that the page reads
  const e = el("p", "load-error", "The trace of the link (highway_link.json) is older than this page. Reload the page to try again.");
  e.setAttribute("role", "alert");
  $("road-status").replaceChildren(e);
} else if (data) start(data);

function start(data) {
  const M = data.meta, P = data.packets, V = data.vehicles, N_PK = P.length;
  const CFG = M.config, TECH = CFG.technology;
  const EIRP = TECH.tx_power_dbm + TECH.tx_gain_db + TECH.rx_gain_db;
  const NLOSV = CFG.channel.nlosv_db_per_vehicle;
  const T0 = CFG.simulation.warmup_s * 1000, T_END = CFG.simulation.duration_s * 1000;   // ms
  const INT = new Map((data.interference || []).map((e) => [e.packet, e.interferers]));
  // thermal noise over n subchannels: −174 dBm/Hz + 10 log10(bandwidth) + noise figure
  const noiseDbm = (n) => -174 + db(n * M.subchannel_mhz * 1e6) + TECH.noise_figure_db;
  const tOf = (p) => p.t_ms ?? p.gen_ms;
  // the receiver's own transmission nearest to the transmitter's slot (ms, negative: earlier)
  const RXT = data.rx_transmissions.map((r) => r.t_ms);
  const OFFSET = P.map((p) => {
    if (p.t_ms == null || !RXT.length) return null;
    let best = RXT[0];
    for (const t of RXT) if (Math.abs(t - p.t_ms) < Math.abs(best - p.t_ms)) best = t;
    return best - p.t_ms;
  });
  const near = (i) => OFFSET[i] != null && Math.abs(OFFSET[i]) <= M.slot_ms + 1e-9;
  // the interferer with the most power at Rx on the shared subchannels
  const strongest = (ints) => (ints && ints.length ? ints.reduce((a, x) => (x.dbm_shared > a.dbm_shared ? x : a)) : null);

  // ------------------------------------------------------------------------- outcomes, recorded or what-if
  const state = { noBlockage: false, noInterference: false, packet: 1 };
  const isWhatIf = (w = state) => w.noBlockage || w.noInterference;

  // The budget of packet i: as recorded, or recomputed without the blockage of this link and/or without the
  // interference, with the rule of the simulator: SINR over the threshold and the SCI decoded (its SINR on the first
  // subchannel at least min_sci_sinr_db). Below, the page checks on load that the rule gives the recorded outcomes.
  function budget(i, w = state) {
    const p = P[i];
    if (p.t_ms == null) return { p, sent: false, received: false, cause: p.cause };
    const ints = w.noInterference ? [] : INT.get(i) || [];
    const nlosv = w.noBlockage ? 0 : p.nlosv_db;
    const snr = p.snr_db + (w.noBlockage ? p.nlosv_db : 0);
    const prx = p.prx_dbm + (w.noBlockage ? p.nlosv_db : 0);
    const nSub = mw(noiseDbm(1)), n = nSub * p.length;
    const I = ints.reduce((a, x) => a + mw(x.dbm_shared), 0);
    const Isci = ints.reduce((a, x) => a + (x.dbm_on_sci == null ? 0 : mw(x.dbm_on_sci)), 0);
    const recorded = !isWhatIf(w);
    const sinr = recorded && p.sinr_db != null ? p.sinr_db : snr - db(1 + I / n);
    const sciOk = recorded ? p.sci : !p.half_duplex && snr - db(1 + Isci / nSub) >= M.min_sci_sinr_db;
    let received, cause;
    if (recorded) { received = p.received; cause = p.cause; }
    else if (p.half_duplex) { received = false; cause = "half duplex"; }
    else {
      received = sinr >= p.thr_db && sciOk;
      cause = received ? "received" : snr < p.thr_db ? (p.blockers.length && !w.noBlockage ? "vehicles in the way" : "too weak")
        : "interference";
    }
    return { p, sent: true, recorded, snr, prx, nlosv, sinr, sciOk, received, cause, ints,
             noise: db(n), interference: I > 0 ? db(I) : null, floor: db(n + I) };
  }
  let OUT = P.map((_, i) => budget(i));
  const countOf = (outs) => outs.reduce((c, o) => ((c[o.cause] = (c[o.cause] || 0) + 1), c), {});
  const RECORDED = countOf(OUT);

  // the page's recomputation must give the simulator's outcomes: warn if it does not
  {
    const raw = P.map((p, i) => {
      if (p.t_ms == null) return p.received;
      const ints = INT.get(i) || [];
      const nSub = mw(noiseDbm(1)), n = nSub * p.length;
      const I = ints.reduce((a, x) => a + mw(x.dbm_shared), 0);
      const Isci = ints.reduce((a, x) => a + (x.dbm_on_sci == null ? 0 : mw(x.dbm_on_sci)), 0);
      return !p.half_duplex && p.snr_db - db(1 + I / n) >= p.thr_db && p.snr_db - db(1 + Isci / nSub) >= M.min_sci_sinr_db;
    });
    const bad = raw.filter((r, i) => r !== P[i].received).length;
    if (bad) console.warn(`lesson-link: the budget gives ${bad} outcomes different from the simulator's`);
  }

  // ------------------------------------------------------------------------- facts for the texts
  const F = (() => {
    const sent = P.filter((p) => p.t_ms != null);
    const f = {
      n: N_PK, c: RECORDED, received: RECORDED.received || 0,
      dist: sent.map((p) => p.distance_m), pl: sent.map((p) => p.path_loss_db),
      thr: P[0].thr_db, len: P[0].length, noise: noiseDbm(P[0].length), bw: P[0].length * M.subchannel_mhz,
      free: sent.map((p) => p.snr_db + p.nlosv_db), blk: sent.map((p) => p.blockers.length),
      bins: M.prr_run_link_bins, binsNB: M.prr_run_link_bins_no_blockage,
    };
    f.byBlk = {};
    for (const p of sent) {
      const k = p.blockers.length;
      const b = f.byBlk[k] || (f.byBlk[k] = { snr: [], n: 0, way: 0 });
      b.snr.push(p.snr_db); b.n++; b.way += p.cause === "vehicles in the way";
    }
    // the strongest interferer (power on the shared subchannels at Rx) of every loss to interference
    f.dom = P.map((p, i) => (p.cause === "interference" ? strongest(INT.get(i)) : null)).filter(Boolean);
    f.near = P.map((_, i) => i).filter(near);
    f.same = OFFSET.filter((o) => o === 0).length;
    f.firstNear = f.near.length ? f.near[0] : 0;
    const age = ageOf(P.map((p) => ({ received: p.received, gen: p.gen_ms, rx: p.rx_ms })));
    Object.assign(f, age);
    const txv = V[M.tx], rxv = V[M.rx];
    f.behind = (sent[0].tx_xy[0] - sent[0].rx_xy[0]) * txv.dir > 0;
    f.txFaster = txv.v > rxv.v;
    return f;
  })();

  // Age of information at the receiver: a sawtooth from the receptions, up to the end of the run.
  function ageOf(rows) {
    const pts = [];
    let lastGen = null, firstRx = null, lastRx = null;
    const peaks = [];
    for (const r of rows) {
      if (!r.received) continue;
      if (lastGen != null) { pts.push({ x: r.rx / 1000, y: r.rx - lastGen }); peaks.push(r.rx - lastGen); }
      else firstRx = r.rx;
      pts.push({ x: r.rx / 1000, y: r.rx - r.gen });
      lastGen = r.gen;
      lastRx = r.rx;
    }
    if (lastGen != null) pts.push({ x: T_END / 1000, y: T_END - lastGen });
    return { pts, peaks, firstRx, lastRx, maxPeak: peaks.length ? Math.max(...peaks) : null,
             meanPeak: peaks.length ? peaks.reduce((a, b) => a + b, 0) / peaks.length : null,
             startBlind: firstRx == null ? null : firstRx - T0, endBlind: lastRx == null ? null : T_END - lastRx,
             endAge: lastGen == null ? null : T_END - lastGen };
  }

  // ------------------------------------------------------------------------- steps
  const B = F.byBlk, kMin = Math.min(...F.blk), kMax = Math.max(...F.blk);
  const dRange = `${num(Math.min(...F.dist), 0)} to ${num(Math.max(...F.dist), 0)}&nbsp;m`;
  const binsTxt = `${num(F.bins.from_m, 0)}–${num(F.bins.to_m, 0)}&nbsp;m`;
  const sciBelow = F.dom.map((x) => -x.sci_snr_at_tx_db);
  const thr = F.thr, lo = (k) => Math.min(...B[k].snr), hi = (k) => Math.max(...B[k].snr);
  const blkLine = [2, 3, 4, 5].every((k) => B[k]) && lo(2) >= thr && hi(4) < thr && hi(5) < thr && lo(3) < thr && hi(3) >= thr
    ? `With two in the way the SNR stays above the threshold (${range(B[2].snr, 1)}&nbsp;dB), with four or five it
      never reaches it (at most ${num(Math.max(...B[4].snr, ...B[5].snr), 1)}&nbsp;dB); with three it sits around it
      (${range(B[3].snr, 1)}&nbsp;dB) and the slow shadowing decides: ${B[3].way} of its ${B[3].n} packets were lost
      this way.` : "";

  const STEPS = [
    {
      title: "The road", jump: 0,
      html: `<h3>The road and the link</h3>
        <p>Two hundred vehicles on a 2&nbsp;km highway, three lanes per direction, at about 70&nbsp;km/h, each at its own
        speed. The transmitter, <b>Tx</b> on the road, sends a packet every 100&nbsp;ms; the receiver, <b>Rx</b>, is
        ${dRange} ${F.behind ? "behind" : "ahead of"} it in another lane, going the same way. ${F.txFaster && F.behind
          ? "Tx is a little faster, so the distance grows slowly" : "The distance changes slowly"}, while the vehicles
        around them pass one another: in the model every vehicle keeps its lane and its speed.</p>
        <p>Under the road, every packet of the 20&nbsp;seconds: a short bar for a packet received, a full bar for one
        lost, with the pattern of its cause (see the legend). Press <i>Play</i>, step with the arrows, or move the
        <i>Packet</i> slider.</p>`,
    },
    {
      title: "The budget", jump: "received",
      html: `<h3>How much signal arrives</h3>
        <p>The panel <i>This packet</i> adds up the link budget of the current packet on one dBm axis. The transmitter
        sends ${num(TECH.tx_power_dbm, 0)}&nbsp;dBm with ${num(TECH.tx_gain_db, 0)}&nbsp;dB of antenna gain at each end;
        at ${dRange} the <dfn data-term="path-loss">path loss</dfn> of the 3GPP highway model (TR 37.885) takes
        ${range(F.pl, 1)}&nbsp;dB; <dfn data-term="shadowing">shadowing</dfn> adds or takes a few dB that change slowly
        as the vehicles move (correlated over ${num(CFG.channel.decorrelation_m, 0)}&nbsp;m).</p>
        <p>Subtract the noise, ${num(F.noise, 1)}&nbsp;<dfn data-term="dbm">dBm</dfn> over the packet's ${F.len}
        subchannels (${num(F.bw, 1)}&nbsp;MHz, <dfn data-term="noise-figure">noise figure</dfn>
        ${num(TECH.noise_figure_db, 0)}&nbsp;dB), and you get the <dfn data-term="snr">SNR</dfn>. The packet is received
        if its <dfn data-term="sinr">SINR</dfn>, the SNR with any interference added to the noise, is above the threshold
        of its <dfn data-term="mcs">MCS</dfn>, here ${num(F.thr, 1)}&nbsp;dB: the solid line marked <i>needed</i>.</p>`,
    },
    {
      title: "In the way", jump: "vehicles in the way",
      html: `<h3>Vehicles in the way</h3>
        <p>A vehicle near the straight line between Tx and Rx blocks part of the signal. This run switches on a
        <dfn data-term="blockage">blockage</dfn> loss of ${num(NLOSV, 1)}&nbsp;dB for each vehicle in the way, the value
        of the MATLAB version of WiLabV2Xsim: a choice of the simulator, not of a standard. The preset
        <code>nr_sbsps_highway</code> has it off; 3GPP TR 37.885 and ETSI TR 103 257-1 give instead one loss per blocked
        link, whatever the number of vehicles.</p>
        <p>Here ${word(kMin)} to ${word(kMax)} vehicles sit in the way; without them the SNR would be ${range(F.free, 0)}&nbsp;dB.
        Each one costs ${num(NLOSV, 1)}&nbsp;dB, so a single vehicle more or less can decide a packet. ${blkLine} The vehicles in the way move with the traffic and stay there for seconds, so these losses come in
        runs.</p>
        <p>Over the whole run, at ${binsTxt} the average pair receives ${pct(F.binsNB.all.prr, 0)} of its packets
        without the blockage loss and ${pct(F.bins.all.prr, 0)} with it.
        <button type="button" class="act" data-set='{"noBlockage":true}'>Remove the blockage on this link</button></p>`,
    },
    {
      title: "Interference", jump: "interference",
      html: `<h3>Someone else on the same resource</h3>
        <p>Sometimes the SNR is fine but another vehicle transmits in the same slot on overlapping subchannels (ringed
        on the road). Its signal adds to the noise, the SINR drops below the threshold, and the packet is lost although
        the link alone would have worked. With SB-SPS both keep their reservations, so the same interferer comes back
        period after period until one of them reselects: follow the same ringed vehicle over consecutive packets.</p>
        ${F.dom.length ? `<p>The panel lists each interferer with its distance to both ends. In all ${F.dom.length} losses
        to interference the strongest one was ${range(F.dom.map((x) => x.d_tx_m))}&nbsp;m from Tx, with
        ${range(F.dom.map((x) => x.between_tx))} vehicles between them: its control messages
        (<dfn data-term="sci">SCI</dfn>) reached Tx ${range(sciBelow, 1)}&nbsp;dB below the noise of a subchannel, too
        weak to decode. The channel works both ways, so neither could hear the other, and neither one's sensing could
        see the other's <dfn data-term="reservation">reservation</dfn>: a
        <dfn data-term="hidden-vehicle">hidden vehicle</dfn>. At Rx,
        ${range(F.dom.map((x) => x.d_rx_m))}&nbsp;m away, it was strong enough to spoil the packet. Sensing happens at
        the transmitter and the collision at the receiver: sensing protects what the transmitter can hear, not what the
        receiver hears.</p>` : ""}`,
    },
    {
      title: "Half duplex", jump: F.firstNear, slots: true,
      html: `<h3>The receiver was talking</h3>
        <p>A receiver that transmits in a slot hears nothing in it: <dfn data-term="half-duplex">half duplex</dfn>. In
        this step the panel draws the <dfn data-term="slot">slots</dfn> around the transmitter's, and the triangles under
        the strip mark the ${plural(F.near.length, "packet")} for which Rx sent its own packet one slot
        (${num(M.slot_ms, 1)}&nbsp;ms) away from Tx: close, but in another slot, so Rx was listening.</p>
        <p>${F.same ? `Rx transmitted in the slot of Tx for ${plural(F.same, "packet")}.`
          : "In the 20&nbsp;seconds Rx never transmitted in the slot of Tx, so this link has no such loss."} With SB-SPS,
        when it happens, it repeats for as long as both reservations last (lesson 1).</p>`,
    },
    {
      title: "The age", jump: 0,
      html: `<h3>What the receiver knows</h3>
        <p>Below the lab, the <a href="#aoi-title" data-scroll>age of the information</a> Rx has about Tx over the
        20&nbsp;seconds. Isolated losses barely show; the runs of losses let it climb to ${num(F.maxPeak, 0)}&nbsp;ms
        between receptions, and Rx has nothing at all for the first ${num(F.startBlind / 1000, 1)}&nbsp;s.</p>
        <p>At ${binsTxt} the average pair of the run receives about ${pct(F.bins.all.prr, 0)} of its packets; this link
        ${pct(M.prr_link)}, and it still goes blind for more than a second. A safety application lives on single
        links like this one.
        <button type="button" class="act" data-set='{"noBlockage":true}' data-flash="#aoi">Show the age without the blockage</button></p>`,
    },
  ];
  for (const s of STEPS) s.set = { noBlockage: false, noInterference: false };

  // ------------------------------------------------------------------------- the wrap-up
  const RECAP = [
    `On this link ${F.c["vehicles in the way"] || 0} of ${F.n} packets were lost to vehicles in the way and
     ${F.c.interference || 0} to interference.` + (!F.c["too weak"] && !F.c["half duplex"] ? ` None was lost because Rx
     was too far away (without the vehicles in the way the SNR would have been ${range(F.free, 0)}&nbsp;dB), nor because
     Rx transmitted in the slot of Tx${F.near.length ? ": the closest it came was one slot" : ""}.` : ""),
    `The budget, in dB: ${num(EIRP, 0)}&nbsp;dBm − the path loss (${range(F.pl, 1)}&nbsp;dB here) −
     ${num(NLOSV, 1)}&nbsp;dB for each vehicle in the way ± the shadowing gives the received power. The received power
     minus the noise (${num(F.noise, 1)}&nbsp;dBm over ${F.len} subchannels) is the SNR; adding the interference to the
     noise gives the SINR, which must clear ${num(F.thr, 1)}&nbsp;dB.`,
    `Losses come in runs because the vehicles in the way stay for seconds, and an interferer comes back period after
     period until one of the two reselects.
     The age of this link climbs to ${num(F.maxPeak, 0)}&nbsp;ms between receptions and starts
     ${num(F.startBlind / 1000, 1)}&nbsp;s blind, although the link receives more than the average pair at its
     distance (${pct(M.prr_link)} against ${pct(F.bins.all.prr)} at ${binsTxt}).`,
  ];

  // ------------------------------------------------------------------------- the road
  let idx = 0;
  function pos(v, tMs) {
    const L = M.road_length_m;
    const x = (v.x0 + v.dir * v.v * (tMs / 1000)) % L;
    return { x: x < 0 ? x + L : x, y: v.y };
  }
  const wrapDx = (dx) => { const L = M.road_length_m; return ((dx + L / 2) % L + L) % L - L / 2; };

  function drawRoad() {
    const canvas = $("road");
    const dpr = window.devicePixelRatio || 1;
    const W = canvas.clientWidth || 600, laneH = 15, lanes = 2 * M.lanes_per_direction;
    const H = lanes * laneH + 34;
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
      canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); canvas.style.height = H + "px";
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = C["--surface-1"];
    ctx.fillRect(0, 0, W, H);
    const p = P[idx], t = tOf(p), o = OUT[idx];
    // positions at the last position update before the packet, as the simulator used them (dev/checks.html)
    const dt = M.position_update_s * 1000, tPos = Math.floor(t / dt + 1e-9) * dt;
    const ptx = pos(V[M.tx], tPos), prx = pos(V[M.rx], tPos);
    const center = prx.x + wrapDx(ptx.x - prx.x) / 2;
    const sx = (x) => W / 2 + (wrapDx(x - center) / SPAN) * W;
    const top = 14;
    const sy = (y) => top + (lanes - y / M.lane_width_m) * laneH;   // the +x lanes (low y) at the bottom
    ctx.fillStyle = C["--surface-2"];
    ctx.fillRect(0, top, W, lanes * laneH);
    ctx.fillStyle = C["--axis"];
    ctx.fillRect(0, top + M.lanes_per_direction * laneH - 1, W, 2);
    for (let l = 1; l < lanes; l++) if (l !== M.lanes_per_direction) {
      for (let x = 0; x < W; x += 14) ctx.fillRect(x, top + l * laneH, 7, 1);
    }
    const blockers = new Set(p.blockers || []), inter = new Set((p.interferers || []).map((x) => x.id));
    // the link: solid if the packet got through, dashed if not
    ctx.strokeStyle = C["--text-secondary"];
    ctx.lineWidth = 1.5;
    ctx.setLineDash(o.received ? [] : [5, 4]);
    ctx.beginPath();
    ctx.moveTo(sx(ptx.x), sy(ptx.y));
    ctx.lineTo(sx(prx.x), sy(prx.y));
    ctx.stroke();
    ctx.setLineDash([]);
    const len = Math.max(4.5 / SPAN * W, 4);
    const labels = [];
    V.forEach((v, i) => {
      const q = pos(v, tPos);
      const x = sx(q.x);
      if (x < -10 || x > W + 10) return;
      let color = C["--text-muted"], h = 7;
      if (blockers.has(i)) color = C["--series-2"];
      if (inter.has(i)) color = C["--cell-collision"];
      if (i === M.tx) { color = C["--cell-own"]; h = 10; }
      if (i === M.rx) { color = C["--series-3"]; h = 10; }
      const y = sy(q.y);
      ctx.fillStyle = color;
      ctx.fillRect(x - len / 2, y - h / 2, len, h);
      if (inter.has(i)) {                            // a second cue besides the colour: a ring
        ctx.strokeStyle = C["--cell-collision"];
        ctx.lineWidth = 1.5;
        ctx.strokeRect(x - len / 2 - 3, y - h / 2 - 3, len + 6, h + 6);
        labels.push({ x, y: y - h / 2 - 5, text: String(i), bold: false });
      }
      if (i === M.tx) labels.push({ x: x + len / 2 + 3, y: y + 4, text: "Tx", bold: true, left: true });
      if (i === M.rx) labels.push({ x: x + len / 2 + 3, y: y + 4, text: "Rx", bold: true, left: true });
    });
    ctx.textBaseline = "alphabetic";
    for (const l of labels) {
      ctx.font = `${l.bold ? "600 " : ""}11px ${C.font}`;
      const w = ctx.measureText(l.text).width;
      // kept inside the canvas: a vehicle at the edge has its label moved in, not cut
      const x0 = Math.min(Math.max(l.left ? l.x : l.x - w / 2, 2), W - w - 2);
      ctx.fillStyle = C["--surface-1"];
      ctx.globalAlpha = 0.85;
      ctx.fillRect(x0 - 2, l.y - 10, w + 4, 13);
      ctx.globalAlpha = 1;
      ctx.fillStyle = C["--text-primary"];
      ctx.fillText(l.text, x0, l.y);
    }
    ctx.fillStyle = C["--text-muted"];
    ctx.font = "11px " + C.font;
    ctx.fillRect(10, H - 10, (100 / SPAN) * W, 2);
    ctx.fillText("100 m", 14 + (100 / SPAN) * W, H - 6);
    const tl = `t = ${num(t / 1000, 2)} s`;
    ctx.fillText(tl, W - ctx.measureText(tl).width - 10, H - 6);
    const ints = (INT.get(idx) || []).slice().sort((a, b) => b.dbm_shared - a.dbm_shared);
    $("road-status").textContent = `${num(t / 1000, 2)} s: Tx and Rx ${num(p.distance_m ?? 0, 0)} m apart, ` +
      `${plural(blockers.size, "vehicle")} in the way, ` +
      (ints.length ? `${plural(ints.length, "vehicle")} on overlapping subchannels (the strongest at Rx: vehicle ` +
        `${ints[0].id}, ${num(ints[0].d_rx_m, 0)} m from Rx).` : "no other vehicle on its subchannels.");
  }

  // ------------------------------------------------------------------------- the strip
  const pkButtons = [];
  function buildStrip() {
    const box = $("strip");
    const kids = [];
    P.forEach((p, i) => {
      if (i % PER_ROW === 0) kids.push(el("span", "row-t", `${Math.floor(p.gen_ms / 1000)} s`));
      const b = el("button", "pk");
      b.type = "button";
      b.tabIndex = -1;
      // the strip is hidden from screen readers and out of the Tab order (the slider below is the keyboard way):
      // a click must not leave the focus inside it
      b.addEventListener("mousedown", (e) => e.preventDefault());
      b.addEventListener("click", () => select(i, { user: true }));
      pkButtons.push(b);
      kids.push(b);
    });
    box.replaceChildren(...kids);
  }
  function paintStrip() {
    pkButtons.forEach((b, i) => {
      const o = OUT[i];
      b.className = `pk ${CAUSES[o.cause].cls}${near(i) ? " near" : ""}${isWhatIf() && o.received !== P[i].received ? " flip" : ""}`;
      b.title = packetLine(i);
      b.setAttribute("aria-current", String(i === idx));
    });
    const counts = countOf(OUT);
    const lis = Object.entries(CAUSES).filter(([k]) => counts[k] || RECORDED[k]).map(([k, c]) => {
      const li = el("li");
      const sw = el("i", `pk-key ${c.cls}`);
      sw.setAttribute("aria-hidden", "true");
      const n = counts[k] || 0, r = RECORDED[k] || 0;
      li.append(sw, `${c.label}: ${n}${isWhatIf() && n !== r ? ` (recorded ${r})` : ""}`);
      return li;
    });
    if (isWhatIf()) {
      const li = el("li");
      const k = el("i", "key-flip");
      k.setAttribute("aria-hidden", "true");
      li.append(k, `outcome changed by the what-if: ${OUT.filter((o, i) => o.received !== P[i].received).length}`);
      lis.push(li);
    }
    if (showSlots) {
      const li = el("li");
      const k = el("i", "key-near");
      k.setAttribute("aria-hidden", "true");
      li.append(k, `Rx sent its own packet one slot away: ${F.near.length}; in the same slot: ${F.same}`);
      lis.push(li);
    }
    $("cause-legend").replaceChildren(...lis);
    $("strip").classList.toggle("show-rx", showSlots);
    const jumps = $("jumps");
    jumps.replaceChildren(...Object.entries(CAUSES).filter(([k]) => counts[k] && k !== "received").map(([k]) => {
      const b = el("button", "button", `Next loss: ${k}`);
      b.type = "button";
      b.addEventListener("click", () => jumpTo(k, { user: true }));
      return b;
    }));
  }

  const packetLine = (i) => {
    const o = OUT[i];
    return `Packet ${i + 1} at ${num(tOf(P[i]) / 1000, 2)} s: ${CAUSES[o.cause].label}`;
  };

  // ------------------------------------------------------------------------- this packet
  function renderPacket() {
    const p = P[idx], o = OUT[idx];
    $("packet-head").textContent = `Packet ${idx + 1} of ${N_PK}: generated at ${num(p.gen_ms / 1000, 2)} s` +
      (p.t_ms != null ? `, sent ${num(p.t_ms - p.gen_ms, 1)} ms later on subchannel${p.length > 1 ? "s" : ""} ` +
        `${p.start + 1}${p.length > 1 ? `–${p.start + p.length}` : ""}.` : ", never sent.");
    const v = $("verdict");
    const line = el("div", "cause");
    const g = el("span", `glyph ${o.received ? "ok" : "lost"}`, o.received ? "✓" : "✗");
    g.setAttribute("aria-hidden", "true");
    const sw = el("i", `pk-key ${CAUSES[o.cause].cls}`);
    sw.setAttribute("aria-hidden", "true");
    line.append(g, sw, (o.recorded === false ? "What if: " : "") + cap(CAUSES[o.cause].label));
    const kids = [line];
    if (o.sent) {
      const m = o.sinr - p.thr_db;
      kids.push(el("div", "margin-line", `SINR ${num(o.sinr, 1)} dB, needed ${num(p.thr_db, 1)} dB: ` +
        (m >= 0 ? `${num(m, 1)} dB to spare` : `${num(-m, 1)} dB short`) +
        (o.sciOk ? "" : "; SCI not decoded")));
    }
    if (o.recorded === false) {
      kids.push(el("div", "whatif-was", `Recomputed from the budget below. Recorded: ${CAUSES[p.cause].label}.`));
    }
    v.replaceChildren(...kids);
    $("strip-verdict").textContent = `Packet ${idx + 1}, ${num(tOf(p) / 1000, 2)} s: ${CAUSES[o.cause].label}` +
      (o.sent ? `. SINR ${num(o.sinr, 1)} dB, needed ${num(p.thr_db, 1)} dB.` : ".");
    renderSlots();
    renderWaterfall(o);
    renderTable(o);
    renderInterferers();
  }

  function renderWaterfall(o) {
    const wf = $("wf");
    if (!o.sent) { wf.replaceChildren(el("p", "small muted", "The packet never went on air.")); return; }
    const p = o.p;
    const x = (dbm) => Math.min(100, Math.max(0, ((dbm - AXIS[0]) / (AXIS[1] - AXIS[0])) * 100));
    const afterPL = EIRP - p.path_loss_db, afterNl = afterPL - o.nlosv;
    const rows = [
      { k: "power + gains", v: `${num(EIRP, 0)} dBm`, a: AXIS[0], b: EIRP, cls: "tx" },
      { k: "path loss", v: `${num(-p.path_loss_db, 1)} dB`, a: afterPL, b: EIRP, cls: "loss" },
      { k: `${p.blockers.length} in the way`,
        v: state.noBlockage ? "removed" : `${num(-p.nlosv_db, 1)} dB`, a: afterPL - p.nlosv_db, b: afterPL, cls: "way",
        ghost: state.noBlockage },
      { k: "shadowing", v: `${signed(p.shadowing_db)} dB`, a: Math.min(afterNl, o.prx), b: Math.max(afterNl, o.prx), cls: "loss" },
      { k: "received", v: `${num(o.prx, 1)} dBm`, a: AXIS[0], b: o.prx, cls: "tx" },
      { k: "noise", v: `${num(o.noise, 1)} dBm`, a: AXIS[0], b: o.noise, cls: "noise" },
    ];
    const recInts = INT.get(idx) || [];
    if (recInts.length) {
      const I = db(recInts.reduce((a, q) => a + mw(q.dbm_shared), 0));
      const fl = db(mw(o.noise) + mw(I));
      rows.push({ k: recInts.length > 1 ? `${recInts.length} interferers` : "interferer", v: state.noInterference ? "removed" : `${num(I, 1)} dBm`,
                  a: o.noise, b: fl, cls: "int", ghost: state.noInterference });
    }
    const labels = el("div", "wf-labels");
    const plot = el("div", "wf-plot");
    const rowH = 32;
    plot.style.height = `${rows.length * rowH}px`;
    rows.forEach((r, k) => {
      const d = el("div");
      d.append(el("span", null, r.k), el("b", null, r.v));
      labels.append(d);
      const bar = el("i", `wf-bar ${r.cls}${r.b > AXIS[1] ? " beyond" : ""}${r.ghost ? " ghost" : ""}`);
      bar.style.top = `${k * rowH + (rowH - 10) / 2}px`;
      bar.style.left = `${x(r.a)}%`;
      bar.style.width = `${Math.max(x(r.b) - x(r.a), 0.6)}%`;
      plot.append(bar);
    });
    const floor = o.floor, need = floor + p.thr_db;
    const lf = el("i", "wf-line floor"); lf.style.left = `${x(floor)}%`;
    const ln = el("i", "wf-line need"); ln.style.left = `${x(need)}%`;
    const head = el("div", "wf-head");
    const tag = el("span", null, `needed: +${num(p.thr_db, 1)} dB`);
    if (x(need) > 62) { tag.style.right = `${100 - x(need) + 1}%`; } else { tag.style.left = `${x(need) + 1}%`; }
    head.append(tag);
    plot.append(lf, ln, head);
    const axis = el("div", "wf-axis");
    for (let t = AXIS[0]; t < AXIS[1]; t += 20) {
      const s = el("span", null, num(t, 0));
      s.style.left = `${x(t)}%`;
      axis.append(s);
    }
    wf.replaceChildren(labels, plot, axis, el("div", "wf-unit",
      `dBm; dashed: noise${recInts.length && !state.noInterference ? " + interference" : ""}, solid: needed`));
  }

  function renderTable(o) {
    const tb = $("budget").tBodies[0];
    const p = o.p;
    const rows = [];
    const add = (k, v) => rows.push([k, v]);
    if (!o.sent) add("outcome", "never sent");
    else {
      add("power + antenna gains", `${num(EIRP, 0)} dBm`);
      add(`path loss at ${num(p.distance_m, 0)} m`, `${num(-p.path_loss_db, 1)} dB`);
      add(`vehicles in the way (${p.blockers.length} × ${num(NLOSV, 1)} dB)`, state.noBlockage ? "removed (what if)" : `${num(-p.nlosv_db, 1)} dB`);
      add("shadowing", `${signed(p.shadowing_db)} dB`);
      add("received", `${num(o.prx, 1)} dBm`);
      add(`noise (${p.length} subchannels, ${num(p.length * M.subchannel_mhz, 1)} MHz, NF ${num(TECH.noise_figure_db, 0)} dB)`, `${num(o.noise, 1)} dBm`);
      add("SNR", `${num(o.snr, 1)} dB`);
      const recInts = INT.get(idx) || [];
      if (recInts.length) {
        add(`interference (${plural(recInts.length, "vehicle")}, on the shared subchannels)`,
            state.noInterference ? "removed (what if)" : `${num(db(recInts.reduce((a, q) => a + mw(q.dbm_shared), 0)), 1)} dBm`);
      }
      add("SINR", `${num(o.sinr, 1)} dB`);
      add(`threshold (MCS ${TECH.mcs})`, `${num(p.thr_db, 1)} dB`);
      add("control message (SCI)", p.half_duplex && !o.recorded ? "not heard" : o.sciOk ? "decoded" : "lost");
      if (OFFSET[idx] != null) {
        const off = OFFSET[idx];
        add("Rx's own transmission", off === 0 ? "the same slot" : `${num(Math.abs(off), 1)} ms ${off < 0 ? "earlier" : "later"}`);
      }
      add("outcome", (o.recorded === false ? "what if: " : "") + CAUSES[o.cause].label);
    }
    tb.replaceChildren(...rows.map(([k, v]) => {
      const tr = el("tr");
      const th = el("th", null, k); th.scope = "row";
      tr.append(th, el("td", null, v));
      return tr;
    }));
  }

  function renderInterferers() {
    const ul = $("interferers");
    const ints = (INT.get(idx) || []).slice().sort((a, b) => b.dbm_shared - a.dbm_shared);
    ul.hidden = !ints.length;
    ul.replaceChildren(...ints.map((q) => {
      const li = el("li");
      li.append(el("b", null, `Vehicle ${q.id}`),
        ` ${num(q.dbm_shared, 1)} dBm at Rx on ${q.shared} of the ${P[idx].length} subchannels`);
      li.append(el("span", "muted", `${num(q.d_rx_m, 0)} m from Rx; ${num(q.d_tx_m, 0)} m from Tx, ` +
        `${q.between_tx ? plural(q.between_tx, "vehicle") : "no vehicle"} between them. In a slot where Tx listens, ` +
        `its SCI reaches Tx at ${num(q.sci_snr_at_tx_db, 1)} dB SNR: ` +
        (q.sci_snr_at_tx_db >= M.min_sci_sinr_db ? "enough to decode, but in this slot both transmit, so here neither " +
          "hears the other." : "too weak to decode.")));
      return li;
    }));
  }

  let showSlots = false;
  function renderSlots() {
    const box = $("slots");
    box.hidden = !showSlots;
    if (!showSlots) return;
    const off = OFFSET[idx];
    const k = off == null ? null : Math.round(off / M.slot_ms);
    const row = el("div", "slot-row"), tags = el("div", "slot-tags");
    row.setAttribute("aria-hidden", "true"); tags.setAttribute("aria-hidden", "true");
    for (let s = -10; s <= 10; s++) {
      const c = el("i");
      let tag = "";
      if (s === 0) { c.className = "tx"; tag = "Tx"; }
      if (k === s) { c.className = s === 0 ? "tx rx" : "rx"; tag = s === 0 ? "both" : "Rx"; }
      row.append(c);
      tags.append(el("span", null, tag));
    }
    const text = k == null ? "Rx made no transmission near this packet."
      : k === 0 ? "Same slot: Rx was transmitting and heard nothing."
      : `Rx sent its own packet ${plural(Math.abs(k), "slot")} (${num(Math.abs(off), 1)} ms) ${k < 0 ? "earlier" : "later"}` +
        `${Math.abs(k) > 10 ? ", outside this view" : ""}: in the slot of Tx it was listening.`;
    box.replaceChildren(el("div", "small muted", `The slots around this packet, ${num(M.slot_ms, 1)} ms each`), row, tags,
      el("p", "small", text));
  }

  // ------------------------------------------------------------------------- age of information
  const ageRec = ageOf(P.map((p) => ({ received: p.received, gen: p.gen_ms, rx: p.rx_ms })));
  const yMax = Math.ceil(Math.max(...ageRec.pts.map((d) => d.y)) / 250) * 250;
  const aoi = lineChart($("aoi"), {
    title: "Age of information at the receiver", xLabel: "time (s)", yLabel: "age (ms)", height: 240,
    xDomain: [T0 / 1000, T_END / 1000], yDomain: [0, yMax],
    xFormat: (v) => num(v, 0), xTipFormat: (v) => `${num(v, 2)} s`, yFormat: (v) => num(v, 0),
    tipFormat: (v) => `${num(v, 0)} ms`, showLegend: false,
    onPick: (x) => {
      const ms = x * 1000;
      let k = OUT.findIndex((o, i) => o.received && Math.abs(rxOf(i) - ms) < 1e-6);
      if (k < 0) { k = 0; P.forEach((p, i) => { if (tOf(p) <= ms) k = i; }); }
      select(k, { user: true });
    },
  });
  const rxOf = (i) => P[i].rx_ms ?? P[i].t_ms + M.slot_ms;
  function whatIfName() {
    return state.noBlockage && state.noInterference ? "no blockage and no interference"
      : state.noBlockage ? "no blockage on this link" : "no interference";
  }
  let wiAge = null;
  function renderAoi() {
    const series = [];
    if (ageRec.firstRx != null && ageRec.firstRx > T0) {
      series.push({ name: "no packet received yet", color: "--text-muted", kind: "line", band: true, legend: false,
                    tip: false, table: false,
                    data: [{ x: T0 / 1000, y: null, lo: 0, hi: yMax }, { x: ageRec.firstRx / 1000, y: null, lo: 0, hi: yMax }] });
    }
    series.push({ name: "age at the receiver", color: "--series-1", kind: "line", data: ageRec.pts });
    wiAge = null;
    if (isWhatIf()) {
      wiAge = ageOf(P.map((p, i) => ({ received: OUT[i].received, gen: p.gen_ms, rx: rxOf(i) })));
      series.push({ name: `what if: ${whatIfName()}`, color: "--series-1", kind: "line", dashed: true, data: wiAge.pts });
    }
    aoi.setOptions({ showLegend: isWhatIf(), marks: aoiMarks() });
    aoi.update(series);
    const b = F.bins, nb = F.binsNB;
    let cap1 = `PRR of this link ${pct(M.prr_link)} (${F.received} of ${N_PK} packets). The run at ` +
      `${num(b.from_m, 0)}–${num(b.to_m, 0)} m: ${pct(b.all.prr)} of the packets over every pair of vehicles, ` +
      `${pct(b.codirectional.prr)} over the pairs going the same way, and ${pct(nb.all.prr)} in the same run without ` +
      `the blockage loss. Mean peak age ${num(ageRec.meanPeak, 0)} ms; the longest ${num(ageRec.maxPeak, 0)} ms between ` +
      `receptions, plus ${num(ageRec.startBlind / 1000, 1)} s without any packet at the start ` +
      (M.before_trace && M.before_trace.packets && !M.before_trace.received
        ? `(none of the ${M.before_trace.packets} packets of the warm-up arrived either) ` : "") +
      `and ${num(ageRec.endBlind / 1000, 1)} s at the end of the run.`;
    if (wiAge) {
      cap1 += ` Dashed, what if (${whatIfName()}): ${countOf(OUT).received || 0} packets received, the longest peak ` +
        `${num(wiAge.maxPeak, 0)} ms; recomputed from the recorded budget, not a new run.`;
    }
    $("aoi-caption").textContent = cap1 + ` The vertical line marks the packet shown in the lab: click the chart, or ` +
      `press Enter on it, to show the packet at that time. WiLabV2Xsim ${M.version}, seed ${CFG.simulation.seed}.`;
  }
  function aoiMarks() {
    const marks = [];
    if (ageRec.firstRx != null && ageRec.firstRx > T0) marks.push({ x: T0 / 1000, label: "no packet received yet" });
    marks.push({ x: tOf(P[idx]) / 1000, color: "--text-primary", dashed: false });
    return marks;
  }

  // ------------------------------------------------------------------------- selection and what-ifs
  const pk = slider($("packet"), (v) => packetLine(v - 1), (v) => `${v} of ${N_PK}`);
  $("packet").max = String(N_PK);
  $("packet").addEventListener("input", () => select(Number($("packet").value) - 1));

  function select(i, how = {}) {
    const prev = idx;
    idx = Math.max(0, Math.min(N_PK - 1, i));
    state.packet = idx + 1;
    if (pkButtons[prev]) pkButtons[prev].setAttribute("aria-current", "false");
    if (pkButtons[idx]) pkButtons[idx].setAttribute("aria-current", "true");
    pk.set(idx + 1);
    renderPacket();
    drawRoad();
    aoi.setOptions({ marks: aoiMarks() });
    if (how.user) announce(packetLine(idx) + (OUT[idx].sent ? `, SINR ${num(OUT[idx].sinr, 1)} dB.` : "."));
  }

  function jumpTo(cause, how = {}, outs = OUT) {
    for (let k = 1; k <= N_PK; k++) {
      const j = (idx + k) % N_PK;
      if (outs[j].cause === cause) { select(j, how); return true; }
    }
    return false;
  }

  function setWhatIf() {
    OUT = P.map((_, i) => budget(i));
    for (const [key, id] of [["noBlockage", "wi-blockage"], ["noInterference", "wi-interference"]]) {
      const b = $(id);
      b.setAttribute("aria-pressed", String(state[key]));
      b.querySelector(".check").textContent = state[key] ? "✓" : "";
    }
    paintStrip();
    pk.show();
    renderPacket();
    drawRoad();
    renderAoi();
  }
  const whatIfSummary = () => (isWhatIf()
    ? `What if, ${whatIfName()}: ${countOf(OUT).received || 0} of ${N_PK} packets received, against ${F.received} recorded.`
    : `Back to the recorded run: ${F.received} of ${N_PK} packets received.`);

  for (const [key, id] of [["noBlockage", "wi-blockage"], ["noInterference", "wi-interference"]]) {
    $(id).addEventListener("click", () => { state[key] = !state[key]; setWhatIf(); announce(whatIfSummary()); });
  }

  // the lesson engine applies a step's set (the recorded run) and the chips' sets
  function apply(changes, info = {}) {
    let changed = false;
    for (const k of ["noBlockage", "noInterference"]) {
      if (k in changes && !!changes[k] !== state[k]) { state[k] = !!changes[k]; changed = true; }
    }
    if (changed) setWhatIf();
    if ("packet" in changes) select(Number(changes.packet) - 1, { user: info.reason === "chip" });
    else if (changed && info.reason === "chip") announce(whatIfSummary());
  }

  // a step shows a packet: a given one, or the next one the recorded run lost for a given cause
  function showStep(i, st) {
    showSlots = !!st.slots;
    const recorded = P.map((p) => ({ cause: p.cause }));
    if (typeof st.jump === "string") { idx = -1; if (!jumpTo(st.jump, {}, recorded)) select(0); }
    else select(st.jump);
    paintStrip();
  }

  // ------------------------------------------------------------------------- play
  let playing = false, lastTs = 0;
  const lab = watchVisible(document.querySelector(".lab"));
  $("back").addEventListener("click", () => select(idx - 1, { user: true }));
  $("fwd").addEventListener("click", () => select(idx + 1, { user: true }));
  $("play").addEventListener("click", () => {
    playing = !playing;
    $("play").textContent = playing ? "Pause" : "Play";
    if (!playing) announce(`Paused. ${packetLine(idx)}.`);
  });
  function frame(ts) {
    if (playing && lab.visible && ts - lastTs > 400) {   // 2.5 packets per second: a quarter of real time
      select(idx + 1 < N_PK ? idx + 1 : 0);
      lastTs = ts;
    }
    requestAnimationFrame(frame);
  }

  document.addEventListener("themechange", () => { readColors(); drawRoad(); });
  addEventListener("resize", () => drawRoad());

  // ------------------------------------------------------------------------- start
  readColors();
  buildStrip();
  paintStrip();
  renderAoi();
  createLesson({
    id: "one-link", steps: STEPS, onStep: showStep, apply, state,
    controls: { noBlockage: "#wi-blockage", noInterference: "#wi-interference", packet: "#packet" },
    recap: RECAP, recapTitle: "Summary",
  });
  requestAnimationFrame(frame);

  // the preset at the same distance, for 'See it at scale' (the gallery's data; optional)
  loadJson("../data/presets.json").then((d) => {
    const pr = (d.presets || []).find((x) => x.name === "nr_sbsps_highway");
    if (!pr || !pr.prr) return;
    const ks = pr.prr.distance_m.map((x, k) => [x, k]).filter(([x]) => x > F.bins.from_m && x < F.bins.to_m).map(([, k]) => k);
    if (!ks.length) return;
    const v = ks.map((k) => pr.prr.mean[k]);
    $("at-scale-text").append(` At ${num(F.bins.from_m, 0)}–${num(F.bins.to_m, 0)} m it receives ${pct(Math.min(...v))} to ` +
      `${pct(Math.max(...v))} of the packets (${Array.isArray(pr.seeds) ? pr.seeds.length : pr.seeds} seeds of ` +
      `${num(pr.config.simulation.duration_s, 0)} s), ` +
      `close to the ${pct(F.binsNB.all.prr)} of the run of this lesson without the blockage loss, far from its ` +
      `${pct(F.bins.all.prr)} with it.`);
  }).catch(() => { /* the sentence stays without the numbers */ });
}
