// Shared by every page: the theme toggle, a Copy button on code blocks, and small helpers for the other
// scripts (loading data, number formats, stat tiles, announcements to screen readers, the list of lessons).
// The theme stored by the toggle is applied before the first paint by a small script in <head>
// (generate/chrome.py); this module keeps it up to date and tells the canvases to redraw ('themechange').

const KEY = "wilabv2xsim-theme";
const root = document.documentElement;
const systemDark = matchMedia("(prefers-color-scheme: dark)");

function stored() {
  try { const t = localStorage.getItem(KEY); return t === "light" || t === "dark" ? t : null; } catch { return null; }
}

// --------------------------------------------------------------------------- theme

// The toggle cycles through three states: the system setting, the opposite look, the same look chosen
// explicitly, and back to the system. Every click but the last changes what is on screen.
function nextTheme(t) {
  const sys = systemDark.matches ? "dark" : "light";
  const other = sys === "dark" ? "light" : "dark";
  if (!t) return other;
  return t === other ? sys : null;
}

function describe(t) {
  return t ? t : `follows the system (${systemDark.matches ? "dark" : "light"})`;
}

function syncToggle() {
  const btn = document.querySelector(".theme-toggle");
  const t = root.getAttribute("data-theme");
  if (btn) {
    const next = nextTheme(t);
    const label = `Theme: ${describe(t)}. Switch to ${next || "follow the system"}`;
    btn.setAttribute("aria-label", label);
    btn.title = label;
  }
  // the browser's own colour (address bar on phones) follows an explicit choice too
  for (const m of document.querySelectorAll('meta[name="theme-color"]')) {
    if (!m.dataset.content) m.dataset.content = m.content;
    m.content = t ? getComputedStyle(root).getPropertyValue("--page").trim() || m.dataset.content : m.dataset.content;
  }
}

function apply(theme) {
  if (theme) root.setAttribute("data-theme", theme);
  else root.removeAttribute("data-theme");
  syncToggle();
  document.dispatchEvent(new CustomEvent("themechange"));
}

apply(stored());

// With no stored choice the tokens follow the system through CSS; canvases must be told to redraw.
systemDark.addEventListener("change", () => {
  if (!root.hasAttribute("data-theme")) document.dispatchEvent(new CustomEvent("themechange"));
  syncToggle();
});

function initToggle() {
  const btn = document.querySelector(".theme-toggle");
  if (!btn) return;
  syncToggle();
  btn.addEventListener("click", () => {
    const next = nextTheme(root.getAttribute("data-theme"));
    apply(next);
    try {
      if (next) localStorage.setItem(KEY, next);
      else localStorage.removeItem(KEY);
    } catch { /* private mode: the choice lasts for this page */ }
  });
}

// --------------------------------------------------------------------------- data

export async function loadJson(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

// Load a JSON file; on failure write a visible message into errorEl (an element, or its id) and return null.
//   const data = await loadInto("../data/p11.json", "curve-caption");
//   if (!data) return;
export async function loadInto(url, errorEl, what = "The data of this figure") {
  try {
    return await loadJson(url);
  } catch (e) {
    const el = typeof errorEl === "string" ? document.getElementById(errorEl) : errorEl;
    const file = url.split("/").pop();
    const why = /: (\d+)$/.exec(e.message) ? `the server answered ${/: (\d+)$/.exec(e.message)[1]}`
      : "the connection failed or the file is not valid";
    if (el) {
      const p = document.createElement("p");
      p.className = "load-error";
      p.setAttribute("role", "alert");
      p.textContent = `${what} (${file}) could not be loaded: ${why}. Reload the page to try again.`;
      el.replaceChildren(p);
    }
    console.error(`loadInto ${url}:`, e);
    return null;
  }
}

// --------------------------------------------------------------------------- numbers
// One notation across the site: U+2212 for negatives, powers of ten with superscripts, the same notation for
// every value of a row, a value ± half-width rounded to the half-width.

const MINUS = "−";
const SUP = { "-": "⁻", "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹" };

// a string from toFixed or String(): a typographic minus, and no '-0'
function signed(s) {
  if (/^-0(\.0*)?$/.test(s)) s = s.slice(1);
  return s.replace(/^-/, MINUS);
}

// fixed decimals: num(-7.62, 1) = '−7.6'; '–' when the value is missing
export function num(v, digits = 2) {
  return Number.isFinite(v) ? signed(v.toFixed(digits)) : "–";
}

// kept for the existing callers: num with 3 decimals by default
export function fmt(v, digits = 3) {
  return num(v, digits);
}

// a share as a percentage: pct(0.0171) = '1.7%'
export function pct(v, digits = 1) {
  return Number.isFinite(v) ? signed((v * 100).toFixed(digits)) + "%" : "–";
}

// an integer exponent in superscript: sup(-3) = '⁻³'
export function sup(n) {
  return String(Math.round(n)).split("").map((c) => SUP[c] || c).join("");
}

// a power of ten: pow10(-3) = '10⁻³', pow10(0) = '1', pow10(1) = '10'
export function pow10(e) {
  return e === 0 ? "1" : e === 1 ? "10" : `10${sup(e)}`;
}

// scientific notation: sci(0.000217, 1) = '2.2 × 10⁻⁴'; values from 0.001 to 1000 are written plainly
export function sci(v, digits = 1, plainFrom = 1e-3, plainTo = 1e3) {
  if (!Number.isFinite(v)) return "–";
  if (v === 0) return "0";
  const a = Math.abs(v);
  if (a >= plainFrom && a < plainTo) return num(v, Math.max(0, digits - Math.floor(Math.log10(a))));
  let e = Math.floor(Math.log10(a));
  let m = v / 10 ** e;
  if (Math.abs(+m.toFixed(digits)) >= 10) { m /= 10; e += 1; }
  return `${num(m, digits)} × ${pow10(e)}`;
}

// a tick of a log axis: '1', '10⁻¹', '10⁻²' for powers of ten, scientific notation otherwise
export function logTick(v) {
  const e = Math.round(Math.log10(v));
  return Math.abs(v / 10 ** e - 1) < 1e-9 ? pow10(e) : sci(v, 1);
}

// The same notation for every value of a row: percentages if all are at least 0.1%, else scientific notation.
//   probs([0.0171, 0.00022]) = ['1.7 × 10⁻²', '2.2 × 10⁻⁴']
export function probs(values, digits = 1) {
  const small = values.some((v) => Number.isFinite(v) && v !== 0 && Math.abs(v) < 1e-3);
  return values.map((v) => (small ? sci(v, digits, Infinity, Infinity) : pct(v, digits)));
}

// A mean and the half-width of its interval: the half-width with one significant digit (two when that digit
// is 1 or 2), the value rounded at the same place, so the interval never reads '± 0.00'.
//   pm(0.73418, 0.0037) = '0.734 ± 0.004';  pm(0.000321, 0.000112) = '(3.2 ± 1.1) × 10⁻⁴'
export function pm(v, half) {
  if (!Number.isFinite(v)) return "–";
  if (!(half > 0) || !Number.isFinite(half)) return sci(v, 3);
  const lead = Math.floor(Math.log10(half));
  const keep = half / 10 ** lead < 3 ? 2 : 1;               // significant digits of the half-width
  const place = lead - keep + 1;                            // the power of ten of its last digit
  const big = Math.max(Math.abs(v), half);
  if (big >= 1e-3 && big < 1e5) {
    const d = Math.max(0, -place);
    return `${num(v, d)} ± ${num(half, d)}`;
  }
  const e = Math.floor(Math.log10(big));
  const d = Math.max(0, e - place);
  return `(${num(v / 10 ** e, d)} ± ${num(half / 10 ** e, d)}) × ${pow10(e)}`;
}

// '1 slot', '3 slots'; plural(2, "vehicle") = '2 vehicles'
export function plural(n, one, many = one + "s") {
  return `${n} ${n === 1 ? one : many}`;
}

// --------------------------------------------------------------------------- page parts

// A stat tile: tile("PRR, measured here", "0.734", "over 4.0 s") → <div class="stat"> k, v, s </div>
export function tile(k, v, s) {
  const d = document.createElement("div");
  d.className = "stat";
  for (const [cls, txt] of [["k", k], ["v", v], ["s", s]]) {
    if (txt == null || txt === "") continue;
    const e = document.createElement("div");
    e.className = cls;
    if (txt instanceof Node) e.appendChild(txt);
    else e.textContent = txt;
    d.appendChild(e);
  }
  return d;
}

// Say something to screen readers without moving the focus (a polite live region shared by the page).
let live;
export function announce(text) {
  if (!live) {
    live = document.createElement("div");
    live.className = "sr-only";
    live.setAttribute("role", "status");
    document.body.appendChild(live);
  }
  live.textContent = "";
  setTimeout(() => { live.textContent = text; }, 50);   // a change of text is what the reader announces
}

// A Copy button on every <pre> (not inside a chart, not with data-no-copy). Code blocks added later get one
// too; addCopyButtons(el) does it at once for a block you have just written.
export function addCopyButtons(scope = document) {
  const pres = scope.matches?.("pre") ? [scope] : [...scope.querySelectorAll("pre")];
  for (const pre of pres) {
    if (pre.closest(".chart, [data-no-copy], .code-block")) continue;
    const box = document.createElement("div");
    box.className = "code-block";
    pre.replaceWith(box);
    box.appendChild(pre);
    const b = document.createElement("button");
    b.type = "button";
    b.className = "copy-button";
    b.textContent = "Copy";
    b.setAttribute("aria-label", "Copy the code");
    let timer;
    b.addEventListener("click", async () => {
      const code = box.querySelector("pre") || pre;     // the block may have been rewritten since
      const text = code.textContent.replace(/\n$/, "");
      try {
        await navigator.clipboard.writeText(text);
        b.textContent = "Copied";
        announce("Copied to the clipboard");
      } catch {
        const r = document.createRange();             // no clipboard access: select the code instead
        r.selectNodeContents(code);
        getSelection().removeAllRanges();
        getSelection().addRange(r);
        const mac = /Mac|iPhone|iPad/.test(navigator.platform);
        b.textContent = `Selected: press ${mac ? "⌘C" : "Ctrl+C"}`;
        announce(`The code is selected: press ${mac ? "Command C" : "Control C"} to copy it`);
      }
      b.classList.add("done");
      clearTimeout(timer);
      timer = setTimeout(() => { b.textContent = "Copy"; b.classList.remove("done"); }, 1500);
    });
    box.appendChild(b);
  }
}

function watchCode() {
  addCopyButtons();
  new MutationObserver((records) => {
    for (const r of records) {
      for (const n of r.addedNodes) {
        if (n instanceof HTMLElement && (n.tagName === "PRE" || n.querySelector("pre"))) addCopyButtons(n);
      }
    }
  }).observe(document.body, { childList: true, subtree: true });
}

// The skip link moves the focus to <main> without changing the address: the lessons keep #step-N there.
function initSkip() {
  const link = document.querySelector(".skip-link");
  const main = document.getElementById("main");
  if (!link || !main) return;
  link.addEventListener("click", (e) => {
    e.preventDefault();
    if (!main.hasAttribute("tabindex")) main.setAttribute("tabindex", "-1");
    main.focus();
  });
}

function init() {
  initToggle();
  initSkip();
  watchCode();
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();

// --------------------------------------------------------------------------- the lessons

// lessons:start (written by generate/chrome.py from its LESSONS; edit it there)
export const LESSONS = [
  {"id": "sharing-the-channel", "number": 1, "title": "Sharing the channel: SB-DS, SB-SPS and sensing", "short": "Sharing the channel", "minutes": 15, "builds_on": [], "href": "learn/sharing-the-channel.html"},
  {"id": "choosing-a-resource", "number": 2, "title": "Choosing a resource, step by step", "short": "Choosing a resource", "minutes": 15, "builds_on": ["sharing-the-channel"], "href": "learn/choosing-a-resource.html"},
  {"id": "age-of-information", "number": 3, "title": "The age of information", "short": "The age of information", "minutes": 10, "builds_on": ["sharing-the-channel"], "href": "learn/age-of-information.html"},
  {"id": "listen-before-talking", "number": 4, "title": "Listen before talking: IEEE 802.11p", "short": "Listen before talking", "minutes": 15, "builds_on": [], "href": "learn/listen-before-talking.html"},
  {"id": "one-link", "number": 5, "title": "One link on the highway", "short": "One link on the highway", "minutes": 15, "builds_on": ["sharing-the-channel", "age-of-information"], "href": "learn/one-link.html"},
];
// lessons:end
