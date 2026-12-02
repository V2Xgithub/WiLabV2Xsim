// The lesson engine, shared by the five lessons: the stepper, the text of each step with its callouts (notice,
// predict first, check, recap), the action chips that set the lab, the glossary popovers, #step-N in the address
// and a print handout. Each lesson-*.js keeps only its lab and its drawing.
//
//   import { createLesson, slider, watchVisible } from "./lesson.js";
//   const lesson = createLesson({ steps: STEPS, apply, hasModel: () => !!mac, state, describe });

import { announce } from "./site.js";

const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const $ = (id) => document.getElementById(id);

function el(tag, cls, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html != null) e.innerHTML = html;            // lesson text written in the lesson scripts, not data
  return e;
}

// --------------------------------------------------------------------------- no reading progress
// The site does not track the reader. Earlier versions kept the steps seen under this key: clear it.
try { localStorage.removeItem("wilabv2xsim-progress"); } catch { /* no storage */ }

// --------------------------------------------------------------------------- small helpers for the labs

// A range input with its <output id="<input id>-out">: the output shows out(v), and screen readers hear text(v),
// a value with its unit, through aria-valuetext. Returns { set(v) } for syncControls.
//   const nSlider = slider($("n"), (v) => `${v} vehicles`, (v) => String(v));   nSlider.set(state.n);
export function slider(input, text, out = text) {
  const output = document.getElementById(`${input.id}-out`);
  const show = () => {
    const v = Number(input.value);
    input.setAttribute("aria-valuetext", text(v));
    if (output) output.textContent = out(v);
  };
  input.addEventListener("input", show);
  return { set(v) { input.value = v; show(); }, show };
}

// Whether at least `ratio` of an element is on screen: { visible } follows the scrolling. The animated labs
// step and draw only while their section is visible; Play/Pause keeps its state.
export function watchVisible(element, ratio = 0.1) {
  const seen = { visible: true };
  if (!element || !("IntersectionObserver" in window)) return seen;
  new IntersectionObserver((entries) => {
    for (const e of entries) seen.visible = e.isIntersecting && e.intersectionRatio >= ratio - 1e-6;
  }, { threshold: [0, ratio, 1] }).observe(element);
  return seen;
}

// Outline elements for a moment (1.2 s): a control that a step or a chip has just changed, or a tile. A selector
// is looked up again on every frame, so tiles that are redrawn keep the outline.
const flashing = new Map();
let flashFrame = 0;
export function flash(...targets) {
  const until = performance.now() + 1200;
  for (const t of targets.flat()) if (t) flashing.set(t, until);
  if (!flashFrame) flashTick();
}
function flashTick() {
  const now = performance.now();
  for (const [t, until] of flashing) {
    const on = now < until;
    const list = typeof t === "string" ? document.querySelectorAll(t) : [t];
    for (const e of list) e.classList.toggle("lab-flash", on);
    if (!on) flashing.delete(t);
  }
  flashFrame = flashing.size ? requestAnimationFrame(flashTick) : 0;
}

// --------------------------------------------------------------------------- callouts

function label(text) { return el("b", "label", text); }
function mark(button, glyph) { button.querySelector(".mark").textContent = glyph ? `${glyph} ` : ""; }
function choiceButton(text) {
  const b = el("button");
  b.type = "button";
  b.setAttribute("aria-pressed", "false");
  const m = el("span", "mark");
  m.setAttribute("aria-hidden", "true");
  const t = el("span");
  t.textContent = text;
  b.append(m, t);
  return b;
}
const choiceText = (c) => (typeof c === "string" ? c : c.text);

// 'Predict first': the question, the choices, then the verdict and the explanation. `chosen` is the earlier
// pick (or undefined), `onPick(k)` records a new one. `extra` (a notice) is revealed with the answer.
function predictBox(pr, chosen, onPick, extra) {
  const box = el("div", "callout predict");
  box.append(label("Predict first"), el("div", "q", pr.q));
  const choices = el("div", "choices");
  choices.setAttribute("role", "group");
  choices.setAttribute("aria-label", "Your prediction");
  const ans = el("div", "answer");
  ans.hidden = true;
  const verdict = el("p", "verdict");
  ans.append(verdict, el("div", "explain", pr.explain));
  if (pr.set) ans.append(chip(pr.set, pr.setLabel || "Check it in the lab", pr.flash));
  if (extra) ans.append(extra);
  const buttons = pr.choices.map((c) => choiceButton(choiceText(c)));
  const show = (k, say) => {
    buttons.forEach((b, j) => {
      const right = j === pr.answer, picked = j === k;
      b.classList.toggle("right", right);
      b.classList.toggle("wrong", picked && !right);
      b.setAttribute("aria-pressed", String(picked));
      mark(b, right ? "✓" : picked ? "✗" : "");
    });
    const answer = `the answer is “${choiceText(pr.choices[pr.answer])}”.`;
    verdict.replaceChildren(el("b", null, k === pr.answer ? "Right." : "Not quite:"));
    if (k !== pr.answer) verdict.append(` ${answer}`);
    ans.hidden = false;
    if (say) announce(k === pr.answer ? "Right." : `Not quite: ${answer}`);
  };
  buttons.forEach((b, k) => b.addEventListener("click", () => { onPick(k); show(k, true); }));
  choices.append(...buttons);
  box.append(choices, ans);
  if (chosen != null && chosen >= 0 && chosen < buttons.length) show(chosen, false);
  return box;
}

// A retrieval question: every choice has its own feedback (`why`), a wrong pick can be retried, and 'Show the
// answer' appears after the first wrong pick. `saved` is { solved, tries, first, revealed }; onChange(saved).
function questionBox(q, saved, onChange, heading = "Check") {
  const box = el("div", "callout check");
  box.append(label(heading), el("div", "q", q.q));
  const choices = el("div", "choices");
  choices.setAttribute("role", "group");
  choices.setAttribute("aria-label", "Your answer");
  const feedback = el("div", "feedback");
  feedback.setAttribute("aria-live", "polite");
  const reveal = el("button", "linklike", "Show the answer");
  reveal.type = "button";
  reveal.hidden = true;
  const s = { solved: false, tries: 0, first: null, revealed: false, tried: [], ...(saved || {}) };
  const tried = new Set(s.tried || []);
  const buttons = q.choices.map((c) => choiceButton(choiceText(c)));
  const why = (k) => (typeof q.choices[k] === "string" ? "" : q.choices[k].why || "");
  const render = (k) => {
    buttons.forEach((b, j) => {
      const right = j === q.answer && (s.solved || s.revealed);
      const wrong = j !== q.answer && tried.has(j);
      b.classList.toggle("right", right);
      b.classList.toggle("wrong", wrong);
      b.setAttribute("aria-pressed", String(j === k));
      mark(b, right ? "✓" : wrong ? "✗" : "");
    });
    reveal.hidden = s.solved || s.revealed || tried.size === 0;
    if (k == null && !s.solved && !s.revealed) { feedback.replaceChildren(); return; }
    if (k === q.answer || (k == null && s.solved)) {
      feedback.innerHTML = `<p><b>Right.</b> ${why(q.answer)}</p>${q.explain ? `<p>${q.explain}</p>` : ""}`;
    } else if (k == null && s.revealed) {
      feedback.innerHTML = `<p><b>The answer is “${choiceText(q.choices[q.answer])}”.</b> ${why(q.answer)}</p>` +
        (q.explain ? `<p>${q.explain}</p>` : "");
    } else {
      feedback.innerHTML = `<p><b>Not quite.</b> ${why(k)}${s.solved || s.revealed ? "" : " Try again."}</p>`;
    }
    initGlossary(feedback);
  };
  buttons.forEach((b, k) => b.addEventListener("click", () => {
    if (!s.solved) {
      s.tries += 1;
      if (s.first == null) s.first = k === q.answer;
      if (k === q.answer) s.solved = true;
    }
    tried.add(k);
    s.tried = [...tried];
    render(k);
    onChange(s);
  }));
  reveal.addEventListener("click", () => {
    s.revealed = true;
    render(null);
    onChange(s);
    buttons[q.answer].focus();
  });
  choices.append(...buttons);
  box.append(choices, feedback, reveal);
  render(null);
  return box;
}

function recapBox(recap, heading = "What you learned") {
  const items = Array.isArray(recap) ? recap : recap.items;
  const box = el("div", "callout recap");
  box.append(label(recap.title || heading));
  const ul = el("ul");
  for (const it of items) ul.append(el("li", null, it));
  box.append(ul);
  return box;
}

// <button class="act" data-set='{"n":40}'>Set 40 vehicles</button>: the engine applies it to the lab.
function chip(set, text, flashSel) {
  const b = el("button", "act");
  b.type = "button";
  b.textContent = text;
  b.dataset.set = JSON.stringify(set);
  if (flashSel) b.dataset.flash = flashSel;
  return b;
}

// --------------------------------------------------------------------------- glossary popovers
// <dfn data-term="prr">packet reception ratio</dfn>: the definition shows on hover and on focus, and opens on a
// click, a tap, Enter or Space; it closes with Escape, a click elsewhere or when the pointer and the focus leave.
// The term is a button (role, aria-expanded) whose description is the short definition. Its link "More in the
// glossary" joins the Tab order only when the definition was opened, so that the terms of a text do not double
// its Tab stops. Terms come from data/glossary.json; if the file or the term is missing, the dfn stays plain text.

let glossaryP = null, pop = null, popFor = null, pinned = false, closeTimer = 0;
const descs = new Map();

function loadGlossary() {
  glossaryP ??= fetch(new URL("../data/glossary.json", import.meta.url))
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => new Map((d && Array.isArray(d.terms) ? d.terms : []).map((t) => [t.id, t])))
    .catch(() => new Map());
  return glossaryP;
}

function describedBy(t) {
  if (!descs.has(t.id)) {
    const d = el("div");
    d.id = `gloss-desc-${t.id}`;
    d.hidden = true;
    d.textContent = t.short || "";
    document.body.appendChild(d);
    descs.set(t.id, d.id);
  }
  return descs.get(t.id);
}

function popover() {
  if (pop) return pop;
  pop = el("span", "gloss-pop");
  pop.id = "gloss-pop";
  pop.addEventListener("mouseenter", () => clearTimeout(closeTimer));
  pop.addEventListener("mouseleave", () => { if (!pinned) closeLater(); });
  pop.addEventListener("focusout", (e) => { if (!pop.contains(e.relatedTarget) && e.relatedTarget !== popFor) closePop(); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !popFor) return;
    if (pop.contains(document.activeElement)) popFor.focus();
    closePop();
  });
  document.addEventListener("pointerdown", (e) => {
    if (popFor && !pop.contains(e.target) && !popFor.contains(e.target)) closePop();
  });
  return pop;
}

function openPop(d, t, pin) {
  clearTimeout(closeTimer);
  const p = popover();
  if (popFor && popFor !== d) popFor.setAttribute("aria-expanded", "false");
  pinned = pin || (pinned && popFor === d);
  if (popFor !== d) {
    const term = el("b", "gloss-term");
    term.textContent = t.term || d.textContent;
    const short = el("span", "gloss-short");
    short.textContent = t.short || "";
    const a = el("a");
    a.href = new URL(`../learn/glossary.html#${encodeURIComponent(t.id)}`, import.meta.url).href;
    a.textContent = "More in the glossary";
    p.replaceChildren(term, short, a);
    popFor = d;
  }
  p.querySelector("a").tabIndex = pinned ? 0 : -1;  // shown by the focus alone: Tab goes on to the next term
  d.setAttribute("aria-expanded", String(pinned));
  d.after(p);                                       // right after the term: once opened, Tab reaches the link next
  p.hidden = false;
  placePop(d, p);
}

function placePop(d, p) {
  const op = p.offsetParent || document.body;
  const or = op.getBoundingClientRect();
  const r = d.getClientRects()[0] || d.getBoundingClientRect();
  const w = p.offsetWidth, h = p.offsetHeight;
  const x = Math.min(Math.max(r.left, 8), innerWidth - w - 8);
  let y = r.bottom + 6;
  if (y + h > innerHeight - 8 && r.top - h - 6 > 64) y = r.top - h - 6;
  p.style.left = `${x - or.left - op.clientLeft + op.scrollLeft}px`;
  p.style.top = `${y - or.top - op.clientTop + op.scrollTop}px`;
}

function closePop() {
  clearTimeout(closeTimer);
  if (pop) { pop.hidden = true; pop.remove(); }
  if (popFor) popFor.setAttribute("aria-expanded", "false");
  popFor = null;
  pinned = false;
}
function closeLater() { clearTimeout(closeTimer); closeTimer = setTimeout(closePop, 250); }

// Turn the <dfn data-term> inside `root` into glossary terms (called by the engine on every step it writes).
export async function initGlossary(root = document) {
  const found = [...root.querySelectorAll("dfn[data-term]:not(.gloss)")];
  if (!found.length) return;
  const terms = await loadGlossary();
  for (const d of found) {
    const t = terms.get(d.dataset.term);
    if (!t || !d.isConnected || d.classList.contains("gloss")) continue;
    d.classList.add("gloss");
    d.tabIndex = 0;
    d.setAttribute("role", "button");
    d.setAttribute("aria-expanded", "false");
    d.setAttribute("aria-describedby", describedBy(t));
    d.addEventListener("mouseenter", () => openPop(d, t, false));
    d.addEventListener("mouseleave", () => { if (!pinned) closeLater(); });
    d.addEventListener("focus", () => openPop(d, t, false));
    d.addEventListener("blur", (e) => { if (!pop || !pop.contains(e.relatedTarget)) closePop(); });
    const toggle = () => { if (popFor === d && pinned) closePop(); else openPop(d, t, true); };
    d.addEventListener("click", toggle);
    d.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      e.preventDefault();
      toggle();
    });
  }
}

// --------------------------------------------------------------------------- the lesson

// The control of a key of the lab state: opts.controls[key] (an element or a selector), else the .segmented
// with data-key=key, else the element with id=key; outlined as its whole .control block.
function controlFor(key, map) {
  let e = map && map[key];
  if (typeof e === "string") e = document.querySelector(e);
  if (!e) e = document.querySelector(`.segmented[data-key="${CSS.escape(key)}"]`) || document.getElementById(key);
  return e ? e.closest(".control") || e : null;
}

export function createLesson(opts) {
  const steps = opts.steps;
  const last = steps.length - 1;
  const apply = opts.apply || null;
  const hasModel = opts.hasModel || (() => true);
  const getState = typeof opts.state === "function" ? opts.state : () => opts.state;
  const describe = opts.describe || null;
  const main = document.querySelector("main") || document.body;

  const stepper = $("stepper"), body = $("step-body"), prevBtn = $("prev"), nextBtn = $("next");
  const panel = stepper.closest(".panel") || stepper.parentElement;
  panel.classList.add("step-panel");
  body.removeAttribute("aria-live");
  let count = $("step-count");
  if (!count) {
    count = el("span", "step-count");
    count.id = "step-count";
    prevBtn.after(count);
  }

  // the answers given on this page, while it stays open; nothing is stored
  const record = { predictions: {}, checks: {} };

  // the stepper, built once
  const pills = steps.map((s, k) => {
    const li = el("li");
    const b = el("button");
    b.type = "button";
    b.append(`${k + 1}. ${s.title}`);
    b.addEventListener("click", () => go(k, { focus: true }));
    li.appendChild(b);
    stepper.appendChild(li);
    return b;
  });
  stepper.addEventListener("keydown", (e) => {
    const k = pills.indexOf(document.activeElement);
    if (k < 0) return;
    const to = { ArrowRight: k + 1, ArrowLeft: k - 1, Home: 0, End: last }[e.key];
    if (to == null || to < 0 || to > last) return;
    e.preventDefault();
    pills[to].focus();
  });

  // the line above the controls: what this step set, and the way back to it
  const side = document.querySelector(".lab-side");
  const setup = el("p", "step-setup");
  setup.hidden = true;
  const setupText = el("span");
  const back = el("button", "act", "Back to this step’s setup");
  back.type = "button";
  back.hidden = true;
  setup.append(setupText, " ", back);
  if (describe && side) (side.querySelector(".controls") || side.firstElementChild)?.before(setup);
  back.addEventListener("click", () => {
    const st = steps[index];
    if (!st || !st.set) return;
    setLab(st.set, "back");
    setup.tabIndex = -1;                            // the button hides itself: keep the focus nearby
    setup.focus({ preventScroll: true });
  });

  let index = -1;

  const deviated = (set) => {
    const s = getState();
    return !!s && Object.keys(set).some((k) => String(s[k]) !== String(set[k]));
  };
  function syncSetup() {
    const st = steps[index];
    if (!st || !st.set || !describe || !side) { setup.hidden = true; return; }
    setup.hidden = false;
    setupText.textContent = `This step set: ${describe(st.set)}.`;
    back.hidden = !deviated(st.set);
  }
  if (side) for (const type of ["click", "change", "input"]) side.addEventListener(type, () => setTimeout(syncSetup, 0));

  // apply a set to the lab, outline the controls whose value changed, and tell screen readers
  function setLab(set, reason, extra) {
    if (!apply) { console.warn("lesson.js: this lesson has no apply()"); return; }
    const s = getState();
    const before = s ? { ...s } : null;
    apply(set, { reason, step: index });
    const after = getState();
    if (before && after && reason !== "load") {
      const changed = Object.keys(after).filter((k) => String(before[k]) !== String(after[k]));
      flash(...changed.map((k) => controlFor(k, opts.controls)), ...(extra ? extra.split(",") : []));
      if (reason !== "step" && describe) announce(`The lab now has ${describe(after)}.`);
    } else if (extra && reason !== "load") flash(...extra.split(","));
    syncSetup();
  }

  function renderStep(i) {
    const st = steps[i];
    if (popFor && body.contains(popFor)) closePop();
    body.innerHTML = st.html;
    const h = body.querySelector("h2, h3");
    if (h) h.tabIndex = -1;
    const notice = st.notice ? el("div", "callout notice") : null;
    if (notice) { notice.append(label("Notice")); notice.insertAdjacentHTML("beforeend", st.notice); }
    if (st.predict) {
      const prev = record.predictions[i + 1];
      body.appendChild(predictBox(st.predict, prev ? prev.choice : undefined, (k) => {
        record.predictions[i + 1] = { choice: k, right: k === st.predict.answer };
      }, st.noticeWithAnswer ? notice : null));
    }
    if (notice && !(st.predict && st.noticeWithAnswer)) body.appendChild(notice);
    [].concat(st.check || []).forEach((q, n) => {
      const key = q.id || `s${i + 1}-q${n + 1}`;
      body.appendChild(questionBox(q, record.checks[key], (s) => { record.checks[key] = s; }));
    });
    if (st.recap) body.appendChild(recapBox(st.recap));
    initGlossary(body);
  }

  function keepPillInView(k) {
    if (stepper.scrollWidth <= stepper.clientWidth + 1) return;
    const b = pills[k];
    stepper.scrollLeft = b.offsetLeft - (stepper.clientWidth - b.offsetWidth) / 2;
  }

  // bring the stepper, the buttons and the step's heading on screen, if they are not
  function reveal() {
    const r = panel.getBoundingClientRect();
    const h = (body.querySelector("h2, h3") || body).getBoundingClientRect();
    if (r.top < 56 || h.bottom > innerHeight) panel.scrollIntoView({ block: "start", behavior: reduceMotion() ? "auto" : "smooth" });
  }

  function go(i, { focus = false, say = true, initial = false } = {}) {
    i = Math.min(Math.max(i, 0), last);
    index = i;
    const st = steps[i];
    pills.forEach((b, k) => {
      if (k === i) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    });
    renderStep(i);
    // the first step has no previous one and the last no next one: the lesson pager under the page leads on
    const prevHadFocus = document.activeElement === prevBtn, nextHadFocus = document.activeElement === nextBtn;
    prevBtn.disabled = i === 0;
    nextBtn.disabled = i === last;
    if (prevHadFocus && prevBtn.disabled) nextBtn.focus();
    if (nextHadFocus && nextBtn.disabled) prevBtn.focus();
    count.textContent = `Step ${i + 1} of ${steps.length}`;
    if (opts.onStep) opts.onStep(i, st, { initial });
    if (apply) {
      if (st.set) setLab(st.set, initial ? "load" : "step");
      else if (!hasModel()) {                      // a deep link to a step without a set: the closest earlier one
        for (let k = i - 1; k >= 0; k--) if (steps[k].set) { setLab(steps[k].set, "load"); break; }
      }
    }
    syncSetup();
    try { history.replaceState(history.state, "", `#step-${i + 1}`); } catch { /* a document that cannot change its URL */ }
    keepPillInView(i);
    if (focus) {
      reveal();
      const h = body.querySelector("h2, h3");
      if (h) h.focus({ preventScroll: true });
    }
    if (say) announce(`Step ${i + 1} of ${steps.length}: ${st.title}`);
  }

  prevBtn.addEventListener("click", () => { if (index > 0) go(index - 1, { focus: true }); });
  nextBtn.addEventListener("click", () => {
    if (index < last) go(index + 1, { focus: true });
  });

  const stepFromHash = (hash) => {
    const m = /^#step-(\d+)$/.exec(hash || "");
    return m ? Math.min(Math.max(Number(m[1]) - 1, 0), last) : null;
  };
  addEventListener("hashchange", () => {
    const k = stepFromHash(location.hash);
    if (k != null && k !== index) { go(k); reveal(); }
  });

  // links inside the page: #step-N changes the step; data-scroll scrolls to its target without changing the URL;
  // action chips set the lab
  main.addEventListener("click", (e) => {
    const a = e.target.closest("a[href]");
    if (a && !e.defaultPrevented && !e.ctrlKey && !e.metaKey && !e.shiftKey && e.button === 0) {
      const href = a.getAttribute("href");
      const k = stepFromHash(href);
      if (k != null) { e.preventDefault(); go(k, { focus: true }); return; }
      if (a.hasAttribute("data-scroll")) {
        const target = $(a.dataset.scroll || href.replace(/^#/, ""));
        if (target) {
          e.preventDefault();
          target.scrollIntoView({ block: "start", behavior: reduceMotion() ? "auto" : "smooth" });
          if (!target.hasAttribute("tabindex") && !/^(A|BUTTON|INPUT|SELECT|TEXTAREA)$/.test(target.tagName)) target.tabIndex = -1;
          target.focus({ preventScroll: true });
        }
        return;
      }
    }
    const b = e.target.closest("button.act");
    if (!b || b === back) return;
    try {
      if (b.dataset.set) setLab(JSON.parse(b.dataset.set), "chip", b.dataset.flash);
      else if (b.dataset.toggle) {
        const key = b.dataset.toggle, values = JSON.parse(b.dataset.values || "[false, true]");
        const s = getState() || {};
        const k = values.findIndex((v) => String(v) === String(s[key]));
        setLab({ [key]: values[(k + 1) % values.length] }, "chip", b.dataset.flash);
      }
    } catch (err) { console.warn("lesson.js: an action chip with invalid data", b, err); }
  });

  // the wrap-up below the lab: 'What you learned' and the retrieval questions
  const wrap = $(opts.wrapUp || "wrap-up");
  if (wrap && (opts.recap || opts.questions)) {
    wrap.replaceChildren();
    if (opts.recap) {
      const h = el("h2", null, opts.recapTitle || "What you learned");
      h.id = `${wrap.id}-recap`;
      const items = Array.isArray(opts.recap) ? opts.recap : opts.recap.items;
      const box = el("div", "callout recap");
      const ul = el("ul");
      for (const it of items) ul.append(el("li", null, it));
      box.append(ul);
      wrap.append(h, box);
    }
    if (opts.questions && opts.questions.length) {
      const h = el(opts.recap ? "h3" : "h2", null, opts.questionsTitle || "Check your understanding");
      h.id = `${wrap.id}-questions`;
      const ol = el("ol", "questions");
      opts.questions.forEach((q, n) => {
        const key = q.id || `q${n + 1}`;
        const li = el("li");
        li.append(questionBox(q, record.checks[key], (s) => { record.checks[key] = s; }, `Question ${n + 1}`));
        ol.append(li);
      });
      wrap.append(h, ol);
    }
  }

  // print: every step in order, the labs as they are, in the light theme
  let printBox = null, printTheme = null;
  const beforePrint = () => {
    if (printBox) return;
    printBox = el("div", "print-steps");
    steps.forEach((st, i) => {
      const sec = el("section", "print-step");
      sec.append(el("p", "print-n", `Step ${i + 1} of ${steps.length}`));
      sec.insertAdjacentHTML("beforeend", st.html);
      if (st.predict) {
        const p = el("div", "callout predict");
        p.append(label("Predict first"), el("div", null, st.predict.q));
        const ol = el("ol", "print-choices");
        st.predict.choices.forEach((c) => { const li = el("li"); li.textContent = choiceText(c); ol.append(li); });
        p.append(ol, el("div", "answer", `<b>Answer:</b> ${st.predict.explain}`));
        sec.append(p);
      }
      if (st.notice) { const n = el("div", "callout notice"); n.append(label("Notice")); n.insertAdjacentHTML("beforeend", st.notice); sec.append(n); }
      printBox.append(sec);
    });
    panel.after(printBox);
    printTheme = document.documentElement.getAttribute("data-theme");
    if (printTheme !== "light") {
      document.documentElement.setAttribute("data-theme", "light");
      document.dispatchEvent(new CustomEvent("themechange"));
    }
  };
  const afterPrint = () => {
    if (!printBox) return;
    printBox.remove();
    printBox = null;
    if (printTheme !== "light") {
      if (printTheme) document.documentElement.setAttribute("data-theme", printTheme);
      else document.documentElement.removeAttribute("data-theme");
      document.dispatchEvent(new CustomEvent("themechange"));
    }
  };
  addEventListener("beforeprint", beforePrint);
  addEventListener("afterprint", afterPrint);

  initGlossary(main);
  go(stepFromHash(location.hash) ?? 0, { say: false, initial: true });

  return {
    go: (i, o) => go(i, o),
    get index() { return index; },
    steps,
    flash,
    sync: syncSetup,
    set: (set, extra) => setLab(set, "chip", extra),
  };
}
