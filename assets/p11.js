// A model of the IEEE 802.11p broadcast MAC for the lesson on 802.11p.
//
// It follows wilabv2xsim.ieee80211p.mac of the Python version: four states (IDLE, BACKOFF, TX, RX),
// events at the end of a backoff and at the end of a frame, preamble detection and energy detection
// at the start of a frame, frozen backoffs, the one-slot collision window, a 4 us preamble capture,
// the SINR averaged over the frame, the delay budget. Positions are on a line; the channel is a
// path-loss model without fading. dev/checks.html compares it with the simulator.
//
// Like the simulator, it draws a backoff for every packet; the standard (EDCA, IEEE 802.11-2020 Clause 10)
// draws one only when the packet finds the channel busy, or after the station's own frame.
//
// For the lesson it also keeps what the followed vehicle hears: each frame says whether that vehicle
// detects it (heard), whether it overlaps another frame it detects (overlapHere) and, once it ended,
// whether that vehicle decoded it (okF); none of this changes the model.
import { rng } from "./mac.js";

export const IDLE = 1, BACKOFF = 2, TX = 3, RX = 9;
const SLOT = 13000, SIFS = 32000, CAPTURE = 4000;                  // ns
const NDBPS = [24, 36, 48, 72, 96, 144, 192, 216];

export function frameDurationNs(bytes, mcs) {
  return 40000 + 8000 * Math.ceil((8 * bytes + 22) / NDBPS[mcs]);
}

export function sinrThresholdDb(bytes, mcs) {
  const symbols = Math.ceil((8 * bytes + 22) / NDBPS[mcs]);
  const duration = 40e-6 + 110e-6 + symbols * 8e-6;
  const eta = 8 * bytes / duration / 10e6;
  return 10 * Math.log10(Math.pow(2, eta / 0.37) - 1);
}

export const PATH_LOSS = {
  // dB at distance d (m), d >= 1; carrier 5.9 GHz
  constant: () => 80,
  "3gpp_highway": (d) => 32.4 + 20 * Math.log10(5.9) + 20 * Math.log10(Math.max(d, 1)),
  winner_b1: (d) => {
    d = Math.max(d, 1);
    const hEff = 0.5, f = 5.9, dBp = 4 * hEff * hEff * f * 1e9 / 299792458;
    return d <= dBp ? 27 + 20 * Math.log10(f) + 22.7 * Math.log10(d)
      : 7.56 - 34.6 * Math.log10(hEff) + 2.7 * Math.log10(f) + 40 * Math.log10(d);
  },
};

class Heap {
  constructor() { this.a = []; }
  push(e) {
    const a = this.a;
    a.push(e);
    let i = a.length - 1;
    while (i > 0) {
      const p = (i - 1) >> 1;
      if (less(a[p], a[i])) break;
      [a[p], a[i]] = [a[i], a[p]];
      i = p;
    }
  }
  pop() {
    const a = this.a, top = a[0], last = a.pop();
    if (a.length) {
      a[0] = last;
      let i = 0;
      for (;;) {
        const l = 2 * i + 1, r = l + 1;
        let m = i;
        if (l < a.length && less(a[l], a[m])) m = l;
        if (r < a.length && less(a[r], a[m])) m = r;
        if (m === i) break;
        [a[m], a[i]] = [a[i], a[m]];
        i = m;
      }
    }
    return top;
  }
  peek() { return this.a[0]; }
  get size() { return this.a.length; }
}
function less(x, y) { return x.t < y.t || (x.t === y.t && x.seq < y.seq); }

export class P11Mac {
  constructor({ positions, pathLoss = "constant", bytes = 300, mcs = 2, cw = 15, aifsn = 6, txPowerDbm = 23,
                gainsDb = 6, noiseFigureDb = 9, ccaDbm = -65, preambleDbm = -100, periodMs = 100,
                budgetMs = 100, startWindowMs = 1000, warmupMs = 1000, maxRangeM = 1000, binM = 50,
                seed = 1, followed = 0, record = [] } = {}) {
    const n = positions.length;
    Object.assign(this, { n, positions, bytes, mcs, cw, maxRangeM, binM, followed });
    this.rand = rng(seed);
    this.aifs = SIFS + aifsn * SLOT;
    this.duration = frameDurationNs(bytes, mcs);
    this.thr = Math.pow(10, sinrThresholdDb(bytes, mcs) / 10);
    const noiseDbm = -174 + 10 * Math.log10(10e6) + noiseFigureDb;
    this.noise = Math.pow(10, noiseDbm / 10);
    this.preambleThr = Math.pow(10, (preambleDbm - noiseDbm) / 10);
    this.heardMw = Math.pow(10, preambleDbm / 10);   // received power above which a preamble is detected
    this.cca = Math.pow(10, ccaDbm / 10);
    this.period = periodMs * 1e6;
    this.budget = budgetMs * 1e6;
    this.warmup = warmupMs * 1e6;
    // received power (mW) of each transmitter at each node, and distances
    const pl = PATH_LOSS[pathLoss];
    this.gain = Array.from({ length: n }, (_, t) => Float64Array.from({ length: n }, (_, r) => {
      if (r === t) return 0;
      return Math.pow(10, (txPowerDbm + gainsDb - pl(Math.abs(positions[t] - positions[r]))) / 10);
    }));
    this.dist = (a, b) => Math.abs(positions[a] - positions[b]);
    this.state = new Int32Array(n).fill(IDLE);
    this.lock = new Int32Array(n).fill(-1);
    this.lockStart = new Float64Array(n);
    this.boSlots = new Int32Array(n).fill(-1);
    this.boEnd = new Float64Array(n).fill(Infinity);
    this.token = new Int32Array(n);                 // to cancel a scheduled end of backoff
    this.packet = new Array(n).fill(null);
    this.nextPacket = new Array(n).fill(null);
    this.pTot = new Float64Array(n);
    this.onAir = new Map();                         // transmitter -> received powers
    this.interf = new Float64Array(n);
    this.lastChange = 0;
    this.now = 0;
    this.heap = new Heap();
    this.seq = 0;
    const nb = Math.ceil(maxRangeM / binM);
    this.stats = { frames: 0, attempts: 0, received: 0, dropped: 0, expired: 0, replaced: 0,
                   delaySum: 0, delayCount: 0, binRx: new Float64Array(nb), binTot: new Float64Array(nb),
                   generated: 0, heardFrames: 0, heardOverlapped: 0 };
    this.record = new Set(record);                  // nodes whose timeline is kept
    this.timeline = new Map([...this.record].map((r) => [r, []]));
    this.frames = [];                               // recent frames: {t, start, end, overlapped, heard, overlapHere, okF}
    this.currentPkt = new Map();                    // transmitter -> {pkt, frame}
    for (let i = 0; i < n; i++) {
      const first = Math.floor(this.rand() * startWindowMs * 1e6);
      this.schedule(first, () => this.onPacket(i, first));
    }
  }

  schedule(t, fn) { this.heap.push({ t, seq: this.seq++, fn }); }

  runUntil(tEnd) {
    while (this.heap.size && this.heap.peek().t <= tEnd) {
      const e = this.heap.pop();
      this.now = e.t;
      e.fn();
    }
    this.now = tEnd;
  }

  mark(node, state, extra) {
    const tl = this.timeline.get(node);
    if (!tl) return;
    tl.push({ t: this.now, state, ...extra });
    if (tl.length > 400) tl.splice(0, tl.length - 400);
  }

  // Start keeping the timeline of these nodes (and forget the others). Each list starts with the node's
  // current state, dated from when that state began, so that a window that starts now is drawn whole.
  startRecording(nodes) {
    this.record = new Set(nodes);
    this.timeline = new Map();
    for (const r of this.record) {
      const st = this.state[r];
      let e = null;
      if (st === BACKOFF) {
        e = { t: this.boEnd[r] - this.aifs - this.boSlots[r] * SLOT, state: BACKOFF, slots: this.boSlots[r], end: this.boEnd[r] };
      } else if (st === RX) {
        e = { t: this.lockStart[r], state: RX, lock: this.lock[r], frozen: this.boSlots[r] };
      } else if (st === TX) {
        const cur = this.currentPkt.get(r);
        e = { t: cur ? cur.frame.start : this.now, state: TX };
      } else {
        e = { t: this.now, state: IDLE };
      }
      this.timeline.set(r, [e]);
    }
  }

  // Stop keeping timelines: the model runs faster.
  stopRecording() {
    this.record = new Set();
    this.timeline = new Map();
  }

  // ------------------------------------------------------------- traffic
  onPacket(node, gen) {
    this.schedule(gen + this.period, () => this.onPacket(node, gen + this.period));
    const pkt = { gen, deadline: gen + this.budget };
    if (gen >= this.warmup) this.stats.generated++;
    if (this.state[node] === TX) {
      if (this.nextPacket[node]) this.drop(node, this.nextPacket[node], false);
      this.nextPacket[node] = pkt;
      return;
    }
    if (this.packet[node]) this.drop(node, this.packet[node], false);
    this.packet[node] = pkt;
    if (this.state[node] === IDLE) this.startBackoff(node, true);
  }

  drop(node, pkt, expired) {
    if (pkt.gen >= this.warmup) {
      this.stats.dropped++;
      if (expired) this.stats.expired++; else this.stats.replaced++;
    }
    this.outcome(node, pkt, () => false);
  }

  outcome(t, pkt, ok) {
    if (pkt.gen < this.warmup) return;
    for (let r = 0; r < this.n; r++) {
      if (r === t) continue;
      const d = this.dist(t, r);
      if (d > this.maxRangeM) continue;
      const b = Math.min(Math.floor(d / this.binM), this.stats.binTot.length - 1);
      this.stats.attempts++;
      this.stats.binTot[b]++;
      if (ok(r)) {
        this.stats.received++;
        this.stats.binRx[b]++;
        this.stats.delaySum += this.now - pkt.gen;
        this.stats.delayCount++;
      }
    }
  }

  // ------------------------------------------------------------- MAC
  accumulate() {
    const dt = this.now - this.lastChange;
    if (dt > 0) {
      for (let r = 0; r < this.n; r++) {
        if (this.state[r] === RX && this.lock[r] >= 0) {
          const p = this.onAir.get(this.lock[r]);
          this.interf[r] += (this.pTot[r] - (p ? p[r] : 0)) * dt;
        }
      }
    }
    this.lastChange = this.now;
  }

  startBackoff(node, isNew) {
    if (isNew || this.boSlots[node] < 0) this.boSlots[node] = Math.floor(this.rand() * (this.cw + 1));
    const end = this.now + this.aifs + this.boSlots[node] * SLOT;
    this.state[node] = BACKOFF;
    this.boEnd[node] = end;
    const tok = ++this.token[node];
    this.mark(node, BACKOFF, { slots: this.boSlots[node], end });
    this.schedule(end, () => { if (this.token[node] === tok) this.endBackoff(node); });
  }

  endBackoff(t) {
    const now = this.now;
    this.accumulate();
    const pkt = this.packet[t];
    this.boSlots[t] = -1;
    this.boEnd[t] = Infinity;
    if (now + this.duration > pkt.deadline) {          // the frame would end after the delay budget
      this.packet[t] = null;
      this.drop(t, pkt, true);
      this.state[t] = IDLE;
      this.mark(t, IDLE, { expired: true });
      return;
    }
    this.state[t] = TX;
    this.mark(t, TX);
    const p = this.gain[t];
    const start = [];
    for (let r = 0; r < this.n; r++) {
      if (r === t) continue;
      const st = this.state[r];
      const decoding = p[r] / (this.noise + this.pTot[r]) > this.preambleThr;
      const high = this.pTot[r] + p[r] >= this.cca;
      const already = st === RX && (now - this.lockStart[r] < CAPTURE || this.lock[r] < 0);
      const idleOrBo = st === IDLE || st === BACKOFF;
      const notEnding = this.boEnd[r] >= now + SLOT;
      if ((already && decoding) || (idleOrBo && notEnding && (decoding || high))) start.push(r);
    }
    for (const r of start) {
      if (this.state[r] === BACKOFF) {
        // the slots that have not ended, the one in progress included: a slot counts only once it has ended
        // (ieee80211p/mac.py of the package; times are integer nanoseconds, with no 1 ns tolerance)
        const remaining = Math.ceil((this.boEnd[r] - now) / SLOT);
        this.boSlots[r] = Math.max(Math.min(remaining, this.boSlots[r]), 0);
        this.boEnd[r] = Infinity;
        this.token[r]++;                                 // cancel its end of backoff
      }
      this.state[r] = RX;
      this.lock[r] = t;
      this.lockStart[r] = now;
      this.interf[r] = 0;
      this.mark(r, RX, { lock: t, frozen: this.boSlots[r] });
    }
    // a frame is "overlapped" if another one is on air at any moment of it (co-located: a collision);
    // "overlapHere" if both are detected by the followed vehicle (or one is its own)
    const F = this.followed;
    const heard = t === F || p[F] >= this.heardMw;
    const frame = { t, start: now, end: now + this.duration, overlapped: this.onAir.size > 0, heard, overlapHere: false };
    for (const f of this.frames) {
      if (f.end <= now) continue;
      f.overlapped = true;
      if (heard && f.heard) { f.overlapHere = true; frame.overlapHere = true; }
    }
    this.frames.push(frame);
    if (this.frames.length > 200) this.frames.splice(0, this.frames.length - 200);
    this.onAir.set(t, p);
    for (let r = 0; r < this.n; r++) this.pTot[r] += p[r];
    this.currentPkt.set(t, { pkt, frame });
    this.schedule(now + this.duration, () => this.endFrame(t));
  }

  endFrame(t) {
    const now = this.now;
    this.accumulate();
    const { pkt, frame } = this.currentPkt.get(t);
    this.currentPkt.delete(t);
    if (pkt.gen >= this.warmup) {
      this.stats.frames++;
      if (frame.heard) {
        this.stats.heardFrames++;
        if (frame.overlapHere) this.stats.heardOverlapped++;
      }
    }
    const p = this.onAir.get(t);
    this.onAir.delete(t);
    const F = this.followed;
    frame.okF = t !== F && this.state[F] === RX && this.lock[F] === t
      && p[F] / (this.noise + this.interf[F] / this.duration) >= this.thr;
    this.outcome(t, pkt, (r) => this.state[r] === RX && this.lock[r] === t
      && p[r] / (this.noise + this.interf[r] / this.duration) >= this.thr);
    for (let r = 0; r < this.n; r++) this.pTot[r] = Math.max(this.pTot[r] - p[r], 0);
    if (this.onAir.size === 0) this.pTot.fill(0);       // no rounding residue when the channel is idle
    this.packet[t] = null;
    if (this.nextPacket[t]) { this.packet[t] = this.nextPacket[t]; this.nextPacket[t] = null; }
    if (this.pTot[t] > this.cca) { this.state[t] = RX; this.lock[t] = -1; this.lockStart[t] = now; this.mark(t, RX, { lock: -1 }); }
    else if (this.packet[t]) this.startBackoff(t, true);
    else { this.state[t] = IDLE; this.mark(t, IDLE); }
    for (let r = 0; r < this.n; r++) if (this.state[r] === RX && this.lock[r] === t) this.lock[r] = -1;
    for (let r = 0; r < this.n; r++) {
      if (this.state[r] === RX && this.lock[r] < 0 && this.pTot[r] < this.cca) {
        if (this.packet[r]) this.startBackoff(r, false);
        else { this.state[r] = IDLE; this.mark(r, IDLE); }
      }
    }
  }

  prr() { return this.stats.attempts ? this.stats.received / this.stats.attempts : NaN; }
  prrByDistance() {
    return Array.from(this.stats.binTot, (tot, b) => ({ x: (b + 0.5) * this.binM, y: tot ? this.stats.binRx[b] / tot : NaN, n: tot }));
  }
}
