// A small model of the NR sidelink Mode 2 MAC with co-located nodes, for the animations of the site.
//
// It follows the rules of the WiLabV2Xsim Python version in the co-located scenario of
// wilabv2xsim.validation.sps_colocated: every node hears every other one with the same power,
// one packet per period on one subchannel, a selection window of the S - 1 slots after the slot
// of generation, any overlap lost for every receiver (SCI included), half duplex. It is an
// illustration, not the simulator: the page "checks.html" compares its statistics with the
// closed form and with the simulator.

export function rng(seed) {
  // mulberry32: small, fast, reproducible
  let a = (seed >>> 0) || 1;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// What a cell of the grid holds. The values are ordered: when two vehicles use one resource, the cell keeps the
// highest (a collision wins over a packet, and vehicle 1's collision over the others').
export const CELL = { FREE: 0, TX: 1, OWN: 2, COLLISION: 3, OWN_COLLISION: 4 };

export class ColocatedMac {
  // Options for the drawing and the lab (none of them changes the dynamics):
  // - rowOrigin: the slot where a row of the grid starts, modulo the period. 0 (default): fixed frames of S slots.
  //   "window": the slot after vehicle 1's generation, so that every row is vehicle 1's selection window and holds
  //   exactly one of its packets (column c is c + 1 slots after the generation).
  // - rowDetail: keep, for every row of the history, which vehicles used each resource (rowWho).
  // - trackSeries: keep the packets and receptions of every measured period, for prrSe().
  constructor({ n = 20, slots = 100, subchannels = 1, scheduling = "sps", sensing = true, pKeep = 0,
                seed = 1, warmup = 20, history = 64, counter = [5, 15], trackAoi = false,
                startWindow = 10, rowOrigin = 0, rowDetail = false, trackSeries = false } = {}) {
    Object.assign(this, { n, slots, subchannels, scheduling, sensing, pKeep, warmup, historyLength: history, counter });
    this.rand = rng(seed);
    const S = slots;
    this.t = 0;
    // the first packet of each node at a uniform slot of the first startWindow periods (traffic.start_window_s
    // = 1 s in the simulator): nodes join one by one and see the reservations of those already there
    this.start = Int32Array.from({ length: n }, () => Math.floor(this.rand() * S * Math.max(startWindow, 1)));
    this.phase = Int32Array.from(this.start, (s) => s % S);
    this.byPhase = Array.from({ length: S }, () => []);
    this.phase.forEach((g, i) => this.byPhase[g].push(i));
    this.next = new Float64Array(n).fill(Infinity);
    this.sub = new Int32Array(n);
    this.rc = new Int32Array(n);              // reselection counter (SB-SPS)
    this.keep = new Int8Array(n).fill(-1);    // keep drawn at counter 1: -1 not drawn, 0 no, 1 yes
    this.lastTx = new Float64Array(n).fill(-Infinity);
    this.lastAnn = new Uint8Array(n);
    this.lastCol = new Uint8Array(n);
    this.own = Array.from({ length: n }, () => []);   // own transmission slots, last 10 periods
    this.history = [];                        // finished rows, newest last: Uint8Array(S * F), index sub * S + column
    this.row = new Uint8Array(S * subchannels);
    this.rowOrigin = rowOrigin === "window" ? (this.phase[0] + 1) % S : ((Math.round(rowOrigin) % S) + S) % S;
    this.rowCount = 0;                        // rows finished so far: history[k] is row rowCount - history.length + k
    this.rowDetail = rowDetail;
    if (rowDetail) { this.rowWho = []; this.who = new Map(); }   // per row: resource index -> [vehicles]
    // periods: measured periods that are over; attempts: (packet, receiver) pairs; sameSlot: those lost because the
    // receiver transmitted in the sender's slot (half duplex, whatever the subchannel); selections: resource selections
    this.stats = { periods: 0, tx: 0, collided: 0, repeated: 0, attempts: 0, received: 0, sameSlot: 0, selections: 0 };
    if (trackSeries) this.series = { attempts: [], received: [], last: { attempts: 0, received: 0 } };
    this.link = [];                           // node 0 -> node 1: {gen, rx (slot, or null if lost)}
    this.linkLimit = 4000;
    // age of information on every link: generation slot of the last packet received, PAoI histogram
    this.trackAoi = trackAoi;
    if (trackAoi) {
      this.lastGen = new Float64Array(n * n).fill(-1);
      this.paoiBin = 10;                         // slots (ms) per bin
      this.paoiHist = new Float64Array(600);     // up to 6 s, the last bin collects the rest
      this.aoi = { count: 0, sum: 0, delaySum: 0, delayCount: 0 };
    }
  }

  get measuring() { return this.t >= this.warmup * this.slots; }

  drawCounter() {
    const [a, b] = this.counter;
    return a + Math.floor(this.rand() * (b - a + 1));
  }

  // The column of slot t in its row (0 .. S - 1).
  colOf(t) { return (((t - this.rowOrigin) % this.slots) + this.slots) % this.slots; }
  // The column of the slot being simulated now: the cursor of the newest row.
  get rowPos() { return this.colOf(this.t); }
  // Slots simulated since the warm-up ended.
  get measuredSlots() { return Math.max(0, this.t - this.warmup * this.slots); }

  // One slot: the transmissions of slot t, then the generations at its end.
  step() {
    const { n, slots: S, subchannels: F } = this;
    const t = this.t;
    const col = t % S;                         // the phase: generations happen at the end of their phase's slot
    const rc = this.colOf(t);                  // the column of the grid
    // 1) transmissions
    const tx = [];
    for (let i = 0; i < n; i++) if (this.next[i] === t) tx.push(i);
    if (tx.length) {
      const perSub = new Int32Array(F);
      for (const i of tx) perSub[this.sub[i]]++;
      const k = tx.length;
      for (const i of tx) {
        const collided = perSub[this.sub[i]] > 1;
        const cell = collided ? (i === 0 ? CELL.OWN_COLLISION : CELL.COLLISION) : (i === 0 ? CELL.OWN : CELL.TX);
        const idx = this.sub[i] * S + rc;
        if (cell > this.row[idx]) this.row[idx] = cell;
        if (this.rowDetail) {
          const w = this.who.get(idx);
          if (w) w.push(i); else this.who.set(idx, [i]);
        }
        if (this.measuring) {
          this.stats.tx++;
          if (collided) this.stats.collided++;
          if (collided && this.lastCol[i]) this.stats.repeated++;   // its previous packet collided too
          this.stats.attempts += n - 1;
          this.stats.sameSlot += k - 1;
          if (!collided) this.stats.received += n - 1 - (k - 1);
        }
        if (i === 0 && n > 1) {
          const gen = t - (((t - this.phase[0]) % S) + S) % S;
          const lost = collided || this.next[1] === t;
          this.link.push({ gen, rx: lost ? null : t + 1 });
          if (this.link.length > this.linkLimit) this.link.splice(0, this.link.length - this.linkLimit);
        }
        if (this.trackAoi && !collided) this.recordAoi(i, t);
        this.lastCol[i] = collided ? 1 : 0;
      }
      for (const i of tx) {
        this.lastTx[i] = t;
        const own = this.own[i];
        own.push(t);
        if (own.length > 10) own.shift();
        if (this.scheduling === "sps") {
          // TS 38.321: the period is announced unless this was the last transmission of the reservation
          this.lastAnn[i] = this.rc[i] > 1 || (this.rc[i] === 1 && this.keep[i] === 1) ? 1 : 0;
          this.rc[i] -= 1;
          this.next[i] = this.rc[i] === 0 && this.keep[i] !== 1 ? Infinity : t + S;
        } else {
          this.lastAnn[i] = 0;
          this.next[i] = Infinity;
        }
      }
    }
    // 2) generations at the end of slot t
    for (const i of this.byPhase[col]) if (t >= this.start[i]) this.generate(i, t);
    this.t = t + 1;
    if (this.colOf(this.t) === 0) {           // the row is over
      this.history.push(this.row);
      this.rowCount++;
      if (this.rowDetail) { this.rowWho.push(this.who); this.who = new Map(); }
      if (this.history.length > this.historyLength) {
        this.history.shift();
        if (this.rowDetail) this.rowWho.shift();
      }
      this.row = new Uint8Array(S * F);
    }
    if (this.t % S === 0 && this.t - S >= this.warmup * S) {   // a period that was measured from its start is over
      this.stats.periods++;
      const sr = this.series;
      if (sr) {
        sr.attempts.push(this.stats.attempts - sr.last.attempts);
        sr.received.push(this.stats.received - sr.last.received);
        sr.last = { attempts: this.stats.attempts, received: this.stats.received };
      }
    }
  }

  generate(i, t) {
    if (this.scheduling === "sps" && this.next[i] !== Infinity) {
      if (this.rc[i] === 0 && this.keep[i] === 1) {   // kept: a new counter, the same reservation
        this.rc[i] = this.drawCounter();
        this.keep[i] = -1;
      }
    } else {
      this.select(i, t);
    }
    if (this.scheduling === "sps" && this.rc[i] === 1 && this.keep[i] === -1) {
      this.keep[i] = this.pKeep > 0 && this.rand() < this.pKeep ? 1 : 0;
    }
  }

  // Mode 2 selection in the window t+1 .. t+S-1 (TS 38.214 Sec. 8.1.4, co-located form).
  select(i, t) {
    const { n, slots: S, subchannels: F } = this;
    const W = S - 1;
    const usable = new Uint8Array(W + 1).fill(1);      // window offset r = 1..W
    usable[0] = 0;
    // half duplex: own slots of the last 10 periods projected by the periods 100..1000 ms (same phase),
    // and 50 ms after the last transmission if it is within the last 50 ms
    for (const s of this.own[i]) {
      if (s > t - 10 * S) {
        const r = (((s - t) % S) + S) % S;
        if (r > 0) usable[r] = 0;
      }
    }
    if (this.lastTx[i] > t - S / 2) {
      const r = this.lastTx[i] + S / 2 - t;
      if (r >= 1 && r <= W) usable[r] = 0;
    }
    const mTotal = W * F;
    let usableSlots = 0;
    for (let r = 1; r <= W; r++) usableSlots += usable[r];
    if (usableSlots * F < 0.2 * mTotal) usable.fill(1, 1);   // step 5a: the exclusion is undone
    const cand = new Uint8Array((W + 1) * F);
    for (let r = 1; r <= W; r++) if (usable[r]) for (let f = 0; f < F; f++) cand[r * F + f] = 1;
    if (this.scheduling === "sps" && this.sensing) {
      const sensed = cand.slice();
      for (let j = 0; j < n; j++) {
        if (j === i || !this.lastAnn[j] || this.lastCol[j] || !(this.lastTx[j] > t - S)) continue;
        if (this.lastTx[i] === this.lastTx[j]) continue;   // i was transmitting: it decoded no SCI
        const r = this.lastTx[j] + S - t;
        if (r >= 1 && r <= W) sensed[r * F + this.sub[j]] = 0;
      }
      let survivors = 0;
      for (const c of sensed) survivors += c;
      // step 7: the threshold rises while fewer than 20% of M_total survive; with equal powers every
      // reservation comes back at once, so the candidates are those before the SCI exclusion
      if (survivors >= 0.2 * mTotal) cand.set(sensed);
    }
    let count = 0;
    for (const c of cand) count += c;
    let pick = Math.floor(this.rand() * count);
    let idx = 0;
    for (; idx < cand.length; idx++) if (cand[idx] && pick-- === 0) break;
    const r = Math.floor(idx / F);
    this.next[i] = t + r;
    this.sub[i] = idx % F;
    if (this.scheduling === "sps") {
      this.rc[i] = this.drawCounter();
      this.keep[i] = -1;
    }
    if (this.measuring) this.stats.selections++;
  }

  recordAoi(i, t) {
    const { n, slots: S } = this;
    const gen = t - (((t - this.phase[i]) % S) + S) % S;
    const measuring = this.measuring;
    for (let r = 0; r < n; r++) {
      if (r === i || this.next[r] === t) continue;          // itself, or transmitting in this slot
      const k = i * n + r;
      if (measuring && this.lastGen[k] >= 0) {
        const paoi = t + 1 - this.lastGen[k];
        this.paoiHist[Math.min(Math.floor(paoi / this.paoiBin), this.paoiHist.length - 1)]++;
        this.aoi.count++;
        this.aoi.sum += paoi;
      }
      if (measuring) { this.aoi.delaySum += t + 1 - gen; this.aoi.delayCount++; }
      this.lastGen[k] = gen;
    }
  }

  meanPaoi() { return this.aoi && this.aoi.count ? this.aoi.sum / this.aoi.count : NaN; }
  meanDelay() { return this.aoi && this.aoi.delayCount ? this.aoi.delaySum / this.aoi.delayCount : NaN; }
  // P(PAoI ≥ x ms) at the bin edges x = 10, 20, … ms (the bins hold floor(PAoI / 10))
  paoiCcdf() {
    const h = this.paoiHist, total = h.reduce((a, b) => a + b, 0);
    const out = [];
    let above = total;
    for (let b = 0; b < h.length; b++) { above -= h[b]; out.push({ x: (b + 1) * this.paoiBin, y: total ? above / total : NaN }); }
    return out;
  }

  runPeriods(k) {
    const end = this.t + k * this.slots;
    while (this.t < end) this.step();
  }

  prr() { return this.stats.attempts ? this.stats.received / this.stats.attempts : NaN; }
  pCollision() { return this.stats.tx ? this.stats.collided / this.stats.tx : NaN; }
  pRepeat() { return this.stats.collided ? this.stats.repeated / this.stats.collided : NaN; }
  // The mean length of a run of collided packets of one vehicle, in packets (periods): collided / runs.
  meanRun() {
    const runs = this.stats.collided - this.stats.repeated;
    return runs > 0 ? this.stats.collided / runs : NaN;
  }
  // The share of receptions lost to half duplex: the receiver transmitted in the sender's slot (1/S at random).
  pHalfDuplex() { return this.stats.attempts ? this.stats.sameSlot / this.stats.attempts : NaN; }

  // The standard error of prr() by batch means: the measured periods (trackSeries) cut into `batches` batches of
  // equal length (the oldest periods that do not fill a batch are left out). NaN with fewer than `minBatch`
  // periods per batch. SB-SPS losses are correlated over a reservation, so batches should be longer than one.
  prrSe(batches = 10, minBatch = 1) {
    const sr = this.series;
    if (!sr) return NaN;
    const k = sr.attempts.length, len = Math.floor(k / batches);
    if (len < Math.max(1, minBatch) || batches < 2) return NaN;
    const v = [];
    for (let j = 0; j < batches; j++) {
      let a = 0, r = 0;
      for (let q = k - batches * len + j * len, e = q + len; q < e; q++) { a += sr.attempts[q]; r += sr.received[q]; }
      if (a > 0) v.push(r / a);
    }
    if (v.length < 2) return NaN;
    const mean = v.reduce((x, y) => x + y, 0) / v.length;
    const variance = v.reduce((x, y) => x + (y - mean) ** 2, 0) / (v.length - 1);
    return Math.sqrt(variance / v.length);
  }

  // The resource of vehicle i's next transmission, or null if it holds none now: { t, col, sub, idx }.
  nextResource(i) {
    const t = this.next[i];
    if (!Number.isFinite(t)) return null;
    const col = this.colOf(t);
    return { t, col, sub: this.sub[i], idx: this.sub[i] * this.slots + col };
  }
}

// Closed form without sensing (exact for SB-DS and for SB-SPS without sensing, any counter and P_keep).
export function blindPrr(n, slots, subchannels) {
  const m = slots * subchannels;
  return (1 - 1 / slots) * Math.pow(1 - 1 / m, n - 2);
}
