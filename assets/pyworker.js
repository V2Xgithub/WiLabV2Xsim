// Web worker of the page "Try it in the browser": loads Pyodide (Python compiled to WebAssembly), the
// packages the simulator needs, the simulator itself, and runs it off the main thread.
//
// The simulator comes from py/wheel.json when the site ships a wheel (the released one, or a local build
// for a preview), otherwise from PyPI, at the version given by the page.
//
// Messages in: {cmd: "init", args: {version}}, then {id, cmd: "check" | "simulate", args: {yaml}} or
// {id, cmd: "merge", args: {yaml, sets: ["path=value", ...]}}. Messages out: {type: "progress", step},
// {type: "ready", seconds, source, version, presets, withheld}, {type: "fatal", message} (init failed),
// {type: "result", id, cmd, result} and {type: "error", id, cmd, message}.

const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.27.2/full/";
importScripts(PYODIDE + "pyodide.js");

// the functions of assets/wilab_web.py, called with the arguments of the message
const CALLS = { check: "check(ARG)", simulate: "simulate(ARG)", merge: "merge(ARG, SETS)" };

let py = null;

function say(type, payload) { postMessage({ type, ...payload }); }

async function init({ version }) {
  const t0 = performance.now();
  say("progress", { step: "Loading Python (Pyodide)…" });
  py = await loadPyodide({ indexURL: PYODIDE });
  say("progress", { step: "Loading numpy, pydantic and PyYAML…" });
  await py.loadPackage(["numpy", "pydantic", "pyyaml", "micropip"]);
  let spec = `wilabv2xsim==${version}`;
  try {
    const r = await fetch(new URL("../py/wheel.json", self.location));
    if (r.ok) spec = new URL("../py/" + (await r.json()).wheel, self.location).href;
  } catch { /* no wheel shipped with the site: PyPI */ }
  say("progress", { step: "Installing WiLabV2Xsim…" });
  if (spec.startsWith("http")) {
    await py.loadPackage(spec);                       // a pure-Python wheel: loaded as it is
  } else {
    py.globals.set("SPEC", spec);                     // from PyPI; its dependencies are already loaded
    await py.runPythonAsync("import micropip\nawait micropip.install(SPEC)");
  }
  const r = await fetch(new URL("wilab_web.py", self.location));
  if (!r.ok) throw new Error(`the page's bridge to Python (assets/wilab_web.py) could not be loaded: the server answered ${r.status}`);
  py.runPython(await r.text());
  const presets = JSON.parse(py.runPython("presets()"));
  say("ready", { seconds: (performance.now() - t0) / 1000, source: spec.startsWith("http") ? "the wheel of this site" : "PyPI",
                 ...presets });
}

self.onmessage = async (e) => {
  const { id, cmd, args } = e.data;
  try {
    if (cmd === "init") return await init(args);
    if (!py) throw new Error("Python is not loaded yet");
    if (!CALLS[cmd]) throw new Error(`unknown command ${cmd}`);
    py.globals.set("ARG", args.yaml);
    py.globals.set("SETS", JSON.stringify(args.sets || []));
    const out = py.runPython(CALLS[cmd]);
    say("result", { id, cmd, result: JSON.parse(out) });
  } catch (err) {
    const message = String(err && err.message || err);
    if (cmd === "init") say("fatal", { message });          // nothing can run: the page says why
    else say("error", { id, cmd, message });
  }
};
