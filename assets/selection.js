// Steps 1-7 of the NR Mode 2 resource selection (TS 38.214 Sec. 8.1.4), as in
// wilabv2xsim.nr.mode2.select_resources, but returning the intermediate results that lesson 2 draws: the
// half-duplex slots, the candidates, the reservations in the window, the rounds of the threshold increase and
// the survivors. dev/checks.html compares the counts with the Python function on random cases. The parameters
// take the names of Mode2Params, which are those of TS 38.331: slThresRsrpDbm is SL-Thres-RSRP (−Infinity and
// Infinity included), slTxPercentage is X in percent (sl-TxPercentage: 20, 35 or 50).

export const DEFAULTS = {
  t1Slots: 1, slThresRsrpDbm: -94, thresholdStepDb: 3, slTxPercentage: 20,
  maxThresholdSteps: 40, halfDuplexExclusion: true, hdRriSlots: [], sensingSlots: 1100,
};

// Future slots that a hypothetical SCI in a slot where the node transmitted could reserve. A transmission older
// than the sensing window excludes nothing.
export function halfDuplexSlots(ownTx, nowSlot, t2Slots, params) {
  const blocked = new Set();
  const horizon = nowSlot - params.sensingSlots;
  for (const h of ownTx) {
    if (h < horizon) continue;
    for (const p of params.hdRriSlots) {
      const qMax = p < t2Slots && nowSlot - h < p ? Math.ceil(t2Slots / p) : 1;
      for (let q = 1; q <= qMax; q++) if (h + q * p >= nowSlot) blocked.add(h + q * p);
    }
  }
  return blocked;
}

// sensed: [{slot, start, length, rriSlots, rsrpDbm, reserved: [[slot, start], ...]}], one per decoded SCI: the
// resource it is sent on and the further ones it indicates, all `length` subchannels wide (Sci of the package)
export function selectionSteps({ nowSlot, firstSlot, lastSlot, nSubchannels, length, params: p = {}, ownTx = [],
                                 sensed = [], rriSlots = 0, reselectionCounter = 0 }) {
  const params = { ...DEFAULTS, ...p };
  const lo = firstSlot, hi = lastSlot;
  const nSlots = hi - lo + 1, nStarts = nSubchannels - length + 1;
  const out = { lo, hi, nSlots, nStarts, mTotal: nSlots * nStarts, hdSlots: new Set() };
  if (hi < lo || nStarts <= 0) return { ...out, empty: true };
  const idx = (s, a) => (s - lo) * nStarts + a;
  const available = new Uint8Array(nSlots * nStarts).fill(1);
  // steps 2-3: half duplex, and the persistent exclusion of SB-SPS (the candidate's own future occurrences)
  if (params.halfDuplexExclusion && ownTx.length) {
    const blind = halfDuplexSlots(ownTx, nowSlot, hi - nowSlot, params);
    for (const s of blind) {
      if (s >= lo && s <= hi) {
        out.hdSlots.add(s);
        for (let a = 0; a < nStarts; a++) available[idx(s, a)] = 0;
      }
    }
    if (rriSlots > 0 && blind.size && reselectionCounter > 0) {
      const horizon = nowSlot + params.sensingSlots;
      for (let s = lo; s <= hi; s++) {
        if (!available[idx(s, 0)]) continue;
        for (let i = 1; i < 10 * reselectionCounter; i++) {
          const t = s + i * rriSlots;
          if (t > horizon) break;
          if (blind.has(t)) {
            for (let a = 0; a < nStarts; a++) available[idx(s, a)] = 0;
            break;
          }
        }
      }
    }
  }
  out.afterHalfDuplexCount = count(available);
  // step 5a: too few left, the exclusion is undone
  const need = params.slTxPercentage / 100 * out.mTotal;
  out.undone = out.afterHalfDuplexCount < need;
  if (out.undone) available.fill(1);
  out.available = available.slice();
  out.candidates = count(available);
  // step 6: the resources indicated by the decoded SCIs that fall in the window. With a period, the SCI counts as
  // received again q periods later with every resource it indicates, the further ones too (step 6 c)
  const occupied = [];
  const t2 = hi - (firstSlot - Math.max(1, params.t1Slots));
  const inWindow = (s) => s >= lo && s <= hi;
  sensed.forEach((r, k) => {
    const further = r.reserved || [];
    if (r.rriSlots > 0) {
      const recent = nowSlot - r.slot <= r.rriSlots;
      const qMax = r.rriSlots < t2 && recent ? Math.ceil(t2 / r.rriSlots) : 1;
      for (let q = 1; q <= qMax; q++) {
        const shift = q * r.rriSlots;
        if (inWindow(r.slot + shift)) {
          occupied.push({ rsrp: r.rsrpDbm, slot: r.slot + shift, start: r.start, length: r.length, from: k });
        }
        for (const [s, a] of further) {
          if (inWindow(s + shift)) {
            occupied.push({ rsrp: r.rsrpDbm, slot: s + shift, start: a, length: r.length, from: k, further: true });
          }
        }
      }
    }
    for (const [s, a] of further) {
      if (inWindow(s)) occupied.push({ rsrp: r.rsrpDbm, slot: s, start: a, length: r.length, from: k, further: true });
    }
  });
  out.occupied = occupied;
  // steps 4-7: exclusion above the threshold, raised by 3 dB while fewer than X% of M_total survive. −Infinity cannot
  // rise: one pass, whatever it leaves
  out.rounds = [];
  const steps = params.slThresRsrpDbm > -Infinity ? params.maxThresholdSteps : 1;
  let survivors = available, threshold = params.slThresRsrpDbm;
  for (let step = 0; step < steps; step++) {
    threshold = params.slThresRsrpDbm + step * params.thresholdStepDb;
    survivors = available.slice();
    for (const o of occupied) {
      if (o.rsrp >= threshold) {
        const first = Math.max(0, o.start - length + 1), last = Math.min(nStarts - 1, o.start + o.length - 1);
        for (let a = first; a <= last; a++) survivors[idx(o.slot, a)] = 0;
      }
    }
    const c = count(survivors);
    out.rounds.push({ threshold, survivors: c });
    if (c >= need) break;
  }
  out.threshold = threshold;
  out.survivorsMask = survivors;
  out.survivors = count(survivors);
  return out;
}

export function pick(steps, rand) {
  const flat = [];
  steps.survivorsMask.forEach((v, i) => { if (v) flat.push(i); });
  if (!flat.length) return null;
  const i = flat[Math.floor(rand() * flat.length)];
  return { slot: steps.lo + Math.floor(i / steps.nStarts), start: i % steps.nStarts };
}

function count(a) {
  let c = 0;
  for (const v of a) c += v;
  return c;
}
