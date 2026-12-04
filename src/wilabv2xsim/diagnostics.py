"""Diagnostics of a configuration before the run, and of a run after it.

Three severities:

* an **error** is a configuration that cannot run, or has no meaning (an
  unknown parameter, probabilities that do not sum to one, a packet larger
  than the resource pool): the run does not start, and every error is
  listed at once;
* a **warning** is a configuration that runs but is probably not what was
  meant, or departs from the standard: T2 longer than the generation
  interval (buffer overflow and reselections), a window with no slot, a
  warm-up as long as the run. Such settings stay possible, because studying
  them can be the point;
* an **info** is a fact worth knowing (T2 cut by the delay budget, SB-SPS
  with aperiodic traffic), stored with the results.

Warnings reach whoever drives the simulator, a person or an AI agent, in
three ways: a Python warning of category :class:`ConfigWarning` before the
run and :class:`RunWarning` after it (a strict caller passes ``strict=True``
or turns them into errors with ``warnings.simplefilter("error",
ConfigWarning)``; a code passed in ``accept`` is then allowed), the
``diagnostics`` list of :meth:`Result.summary`, printed by ``wilabv2xsim
run``, and the same list in ``manifest.json`` of the run folder, so that the
stored numbers carry the reasons why they may look odd. Python shows a
given warning once per place, so in a sweep the results, not the console,
are the record. ``wilabv2xsim check`` prints the diagnostics as JSON without
running.

A parameter that the standard draws from a fixed set of values (value sets
of TS 38.331 Sec. 6.3.5: sl-ProbResourceKeep, SL-Thres-RSRP,
sl-SensingWindow, ...) accepts only those values; another one is the error
``CFG_ENUM``. The exceptions useful in parametric studies run with a
warning: keep 1, an RRI outside the periods of the EN 303 798 pool, T2
below T2min.

Codes are stable: tools and agents match on the code, never on the message.
``CFG_`` codes come from the configuration, ``RUN_`` codes from the run.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from fractions import Fraction
import math
import warnings

from .config import (SL_POOL_PERIODS_MS, SL_RESOURCE_RESERVE_PERIOD_MS, T2_MIN_MS, VARIANT_DEFAULTS, Config,
                     ConfigFileError, NrSidelinkCfg, effective_freq_resource_pscch, effective_rri_ms,
                     effective_subchannel_size, nr_tbs_overhead)
from .core.time import seconds_to_ticks

ERROR, WARNING, INFO = "error", "warning", "info"
_DEFAULT = {name: f.default for name, f in NrSidelinkCfg.model_fields.items()}

T_PROC1_SLOTS = {0: 3, 1: 5, 2: 9, 3: 17}    # TS 38.214 Table 8.1.4-2, upper bound of T1
T_PROC0_SLOTS = {0: 1, 1: 1, 2: 2, 3: 4}     # Table 8.1.4-1 (WiLab's T1 is T_proc,0 + T_proc,1)


@dataclass(frozen=True)
class Diagnostic:
    """One finding about a configuration or a run."""

    code: str                   # stable identifier, e.g. "CFG_NR_WINDOW_LONGER_THAN_INTERVAL"
    severity: str               # "error", "warning" or "info"
    paths: tuple[str, ...]      # parameters involved, as written with --set
    message: str                # what is wrong
    consequence: str = ""       # what the run does about it
    hint: str = ""              # how to change it, if it was not intended
    did_you_mean: tuple[str, ...] = ()
    accepted: bool = False      # a warning the caller declared expected

    def as_dict(self) -> dict:
        d = asdict(self)
        d["paths"], d["did_you_mean"] = list(self.paths), list(self.did_you_mean)
        return d

    def __str__(self) -> str:
        where = f" ({', '.join(self.paths)})" if self.paths else ""
        return f"[{self.code}]{where} {self.message} {self.consequence}".rstrip()


class DiagnosticWarning(UserWarning):
    """Python warning carrying a :class:`Diagnostic`."""

    def __init__(self, diagnostic: Diagnostic):
        super().__init__(str(diagnostic))
        self.diagnostic = diagnostic


class ConfigWarning(DiagnosticWarning):
    """A warning about the configuration, before the run."""


class RunWarning(DiagnosticWarning):
    """A warning about what a finished run did."""


class RunError(RunWarning):
    """A finished run failed a consistency check: its numbers are not trustworthy (never accepted)."""


class ConfigError(ValueError):
    """Raised before the run when the configuration has errors; lists them all."""

    def __init__(self, diagnostics: list[Diagnostic]):
        self.diagnostics = diagnostics
        super().__init__("; ".join(str(d) for d in diagnostics))


def emit(found: list[Diagnostic], category: type[DiagnosticWarning], *, strict: bool = False,
         accept=(), stacklevel: int = 3) -> list[Diagnostic]:
    """Raise on errors (and, if ``strict``, on warnings not in ``accept``); warn on the other warnings.

    Returns the diagnostics with the accepted warnings marked, as they are stored.
    """
    accept = set(accept)
    found = [replace(d, accepted=True) if d.severity == WARNING and d.code in accept else d for d in found]
    blocking = [d for d in found if d.severity == ERROR or (strict and d.severity == WARNING and not d.accepted)]
    if blocking and category is ConfigWarning:
        raise ConfigError(blocking)
    for d in found:
        if d.severity == ERROR:       # after the run: the result is kept, but loudly
            warnings.warn(RunError(d), stacklevel=stacklevel)
        elif d.severity == WARNING and not d.accepted:
            warnings.warn(category(d), stacklevel=stacklevel)
    return found


def report(found: list[Diagnostic]) -> dict:
    """The JSON shape of ``wilabv2xsim check``."""
    by = {s: [d.as_dict() for d in found if d.severity == s] for s in (ERROR, WARNING, INFO)}
    return {"ok": not by[ERROR], "errors": by[ERROR], "warnings": by[WARNING], "info": by[INFO]}


# ---------------------------------------------------------------- before the run

def check_config(cfg: Config) -> list[Diagnostic]:
    """Every error, warning and info found in ``cfg``, in this order."""
    out: list[Diagnostic] = []
    _check_times(cfg, out)
    _check_simulation(cfg, out)
    _check_scenario(cfg, out)
    _check_traffic(cfg, out)
    if cfg.technology.type == "nr_sidelink":
        _check_nr(cfg, out)
    else:
        _check_80211p(cfg, out)
    order = {ERROR: 0, WARNING: 1, INFO: 2}
    return sorted(out, key=lambda d: order[d.severity])


def _check_times(cfg, out):
    t = cfg.traffic
    times = {"simulation.duration_s": cfg.simulation.duration_s, "simulation.warmup_s": cfg.simulation.warmup_s,
             "simulation.position_update_s": cfg.simulation.position_update_s,
             "traffic.delay_budget_s": t.delay_budget_s, "traffic.start_window_s": t.start_window_s}
    if t.interval.type == "periodic":
        times["traffic.interval.period_s"] = t.interval.period_s
    else:
        times["traffic.interval.min_interval_s"] = t.interval.min_interval_s
        times["traffic.interval.mean_extra_s"] = t.interval.mean_extra_s
    for path, value in times.items():
        try:
            seconds_to_ticks(value)
        except ValueError:
            out.append(Diagnostic("CFG_TIME_NOT_WHOLE_NS", ERROR, (path,),
                                  f"{path} = {value!r} s is not a whole number of nanoseconds.",
                                  hint="Times are exact to the nanosecond; round the value."))


def _check_simulation(cfg, out):
    s = cfg.simulation
    if s.warmup_s >= s.duration_s:
        out.append(Diagnostic(
            "CFG_WARMUP_COVERS_RUN", WARNING, ("simulation.warmup_s", "simulation.duration_s"),
            f"the warm-up ({s.warmup_s:g} s) is not shorter than the run ({s.duration_s:g} s).",
            "No packet is counted: PRR, delay and PAoI are empty.",
            "Lower simulation.warmup_s or raise simulation.duration_s."))
    if cfg.traffic.start_window_s > s.duration_s:
        out.append(Diagnostic(
            "CFG_START_WINDOW_LONGER_THAN_RUN", WARNING, ("traffic.start_window_s", "simulation.duration_s"),
            f"the first packets are spread over {cfg.traffic.start_window_s:g} s, longer than the run.",
            "Some nodes never generate a packet.", "Lower traffic.start_window_s."))


def _check_scenario(cfg, out):
    sc = cfg.scenario
    if sc.type == "trace":
        _check_trace(cfg, out)
        return
    if sc.type == "fixed":
        n = sc.n_nodes   # the number of positions, if they are given
        if sc._n_nodes_given is not None:
            out.append(Diagnostic(
                "CFG_POSITIONS_N_NODES", WARNING, ("scenario.positions", "scenario.n_nodes"),
                f"{n} positions are given and n_nodes is {sc._n_nodes_given}.",
                f"The run uses the {n} positions.", "Remove scenario.n_nodes."))
    else:
        n = int(round(sc.density_per_km * sc.road_length_m / 1000.0))
    if n < 2:
        out.append(Diagnostic(
            "CFG_TOO_FEW_NODES", WARNING, ("scenario",), f"the scenario has {n} node(s).",
            "Nobody can receive: every metric is empty."))


def _check_trace(cfg, out):
    from .traces import TraceError, TraceMobility, load_trace
    sc = cfg.scenario
    try:
        trace = load_trace(sc.file, sc.format, sc.area_m)
    except (OSError, TraceError) as exc:
        out.append(Diagnostic(
            "CFG_TRACE_UNREADABLE", ERROR, ("scenario.file",), f"the trace cannot be read: {exc}.",
            hint="Give the path of the FCD output of SUMO, or of a table with the columns time, id, x, y."))
        return
    run_ns = seconds_to_ticks(cfg.simulation.duration_s)
    start = TraceMobility(trace, start_s=sc.start_s).start_ns
    n = trace.max_present(start, start + run_ns)
    last_s = (int(trace.times_ns[-1]) - start) / 1e9
    if last_s < cfg.simulation.duration_s:
        out.append(Diagnostic(
            "CFG_TRACE_SHORTER_THAN_RUN", WARNING, ("scenario.file", "scenario.start_s", "simulation.duration_s"),
            f"the trace ends {last_s:g} s into the run, which lasts {cfg.simulation.duration_s:g} s.",
            "After the last step of the trace no vehicle is present.",
            "Shorten simulation.duration_s, or use a longer trace."))
    if n < 2:
        out.append(Diagnostic(
            "CFG_TOO_FEW_NODES", WARNING, ("scenario",),
            f"at most {n} vehicle(s) of the trace are present at once during the run.",
            "Nobody can receive: every metric is empty."))


def _check_traffic(cfg, out):
    s = cfg.traffic.size
    if s.type == "choice":
        if len(s.values) != len(s.probabilities) or not s.values:
            out.append(Diagnostic(
                "CFG_SIZE_CHOICE_LENGTHS", ERROR, ("traffic.size.values", "traffic.size.probabilities"),
                f"{len(s.values)} sizes and {len(s.probabilities)} probabilities.",
                hint="Give one probability per size."))
        elif any(p < 0 for p in s.probabilities) or not math.isclose(sum(s.probabilities), 1.0, abs_tol=1e-9):
            out.append(Diagnostic(
                "CFG_SIZE_CHOICE_PROBABILITIES", ERROR, ("traffic.size.probabilities",),
                f"the probabilities {list(s.probabilities)} are not a distribution (non-negative, sum 1).",
                hint="Make them sum to 1."))
    elif s.type == "uniform_steps" and s.min_bytes > s.max_bytes:
        out.append(Diagnostic(
            "CFG_SIZE_STEPS_EMPTY", ERROR, ("traffic.size.min_bytes", "traffic.size.max_bytes"),
            f"min_bytes ({s.min_bytes}) is above max_bytes ({s.max_bytes}).", hint="Swap them."))


def _largest_bytes(size) -> int | None:
    if size.type == "fixed":
        return size.bytes
    if size.type == "uniform_steps":
        if size.min_bytes > size.max_bytes:
            return None
        return size.min_bytes + size.step_bytes * ((size.max_bytes - size.min_bytes) // size.step_bytes)
    return max(size.values) if size.values else None


def _shortest_interval_s(cfg) -> float:
    iv = cfg.traffic.interval
    return iv.period_s if iv.type == "periodic" else iv.min_interval_s


def _slots(ms: float, per_ms: int) -> tuple[int, bool]:
    """Slots the MAC uses for ``ms`` (rounded as in simulation.py), and whether the value was exact."""
    exact = Fraction(str(ms)) * per_ms
    return int(round(float(exact))), exact.denominator == 1


def _window_lengths(cfg, slot_ns: int, t1_slots: int, t2_slots: int) -> list[tuple[int, int, int, int]]:
    """(phase, first, last, last slot before the next packet is seen) for phases of the generation in a slot.

    The phases are the ones where some floor changes value, so the extremes over every phase are covered.
    Phase 0 (generation exactly on a slot start, probability about 1e-6 per node) is left out.
    """
    from .nr.mode2 import selection_window
    budget = seconds_to_ticks(cfg.traffic.delay_budget_s)
    interval = seconds_to_ticks(_shortest_interval_s(cfg))
    t2_ns = t2_slots * slot_ns
    phases = {1, slot_ns // 2, slot_ns - 1}
    for x in (t2_ns, budget, interval):
        for d in (-1, 0, 1):
            p = (slot_ns - x % slot_ns + d) % slot_ns
            if 0 < p < slot_ns:
                phases.add(p)
    rows = []
    for g in sorted(phases):
        first, last = selection_window(g, g + budget, slot_ns=slot_ns, t1_slots=t1_slots, t2_ns=t2_ns)
        rows.append((g, first, last, (g + interval) // slot_ns))   # the next packet reaches the MAC then
    return rows


def _check_nr(cfg, out):
    from .nr.phy import SidelinkPhy, prbs_per_channel
    tc = cfg.technology
    try:
        prbs_per_channel(tc.bandwidth_mhz, tc.scs_khz)
    except ValueError as exc:
        out.append(Diagnostic("CFG_NR_BANDWIDTH_UNDEFINED", ERROR, ("technology.bandwidth_mhz", "technology.scs_khz"),
                              f"{exc} (TS 38.101-1 Table 5.3.2-1).",
                              hint="Use 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90 or 100 MHz: at most 50 MHz "
                                   "at 15 kHz, at least 10 MHz at 60 kHz."))
        return
    sub = effective_subchannel_size(tc)
    pscch = effective_freq_resource_pscch(tc)
    if pscch > sub:   # only an explicit PSCCH: the default is never above the subchannel
        out.append(Diagnostic(
            "CFG_NR_PSCCH_ABOVE_SUBCHANNEL", ERROR,
            ("technology.sl_freq_resource_pscch", "technology.sl_subchannel_size"),
            f"a PSCCH of {pscch} PRBs does not fit in a subchannel of {sub} PRBs (TS 38.331 "
            "sl-FreqResourcePSCCH: within the subchannel).",
            hint=f"Set technology.sl_freq_resource_pscch to at most {sub}, or leave it unset."))
        return
    phy = SidelinkPhy(bandwidth_mhz=tc.bandwidth_mhz, scs_khz=tc.scs_khz, sl_subchannel_size=sub,
                      mcs_index=tc.mcs, overhead=nr_tbs_overhead(tc), implementation_loss=tc.implementation_loss)
    if phy.n_subchannels < 1:
        out.append(Diagnostic("CFG_NR_NO_SUBCHANNEL", ERROR, ("technology.sl_subchannel_size", "technology.bandwidth_mhz"),
                              f"a subchannel of {sub} PRBs does not fit in the {phy.n_prb} PRBs "
                              f"of {tc.bandwidth_mhz:g} MHz at {tc.scs_khz} kHz."))
        return
    largest = _largest_bytes(cfg.traffic.size)
    if largest is not None and largest > 0:
        try:
            phy.subchannels_for(8 * largest)
        except ValueError as exc:
            out.append(Diagnostic(
                "CFG_NR_PACKET_TOO_LARGE", ERROR, ("traffic.size", "technology.mcs", "technology.bandwidth_mhz"),
                f"{exc}.", hint="Use a larger bandwidth or MCS, or smaller packets."))
    try:
        phy.sinr_threshold_db_per_allocation
    except ValueError as exc:
        out.append(Diagnostic(
            "CFG_NR_IMPLEMENTATION_LOSS_TOO_SMALL", ERROR, ("technology.implementation_loss", "technology.mcs"),
            f"{exc}.", hint="Raise technology.implementation_loss (0.4 by default; 1 is the Shannon bound)."))
    per_ms = 2**phy.numerology
    slot_ms = 1 / per_ms
    sps = tc.scheduling == "sb_sps"
    rri = effective_rri_ms(cfg)
    for name in ("t1_ms", "t2_ms") + (("rri_ms",) if sps else ()):
        value = rri if name == "rri_ms" else getattr(tc, name)
        n, exact = _slots(value, per_ms)
        if name == "t1_ms":
            n = max(1, n)   # T1 of 0 slots is one slot (simulation.py)
        if not exact:
            default = type(tc).model_fields[name].default
            out.append(Diagnostic(
                "CFG_NR_NOT_SLOT_MULTIPLE", INFO if value == default else WARNING, (f"technology.{name}",),
                f"{name} = {value:g} ms is not a whole number of slots of {slot_ms:g} ms.",
                f"The MAC uses {n} slots ({n * slot_ms:g} ms)."))
    t1, _ = _slots(tc.t1_ms, per_ms)
    t1 = max(1, t1)
    t2, _ = _slots(tc.t2_ms, per_ms)
    if tc.t2_ms < T2_MIN_MS <= cfg.traffic.delay_budget_s * 1e3:
        # T2 below T2min is right only when the remaining budget is below T2min (TS 38.214 Sec. 8.1.4)
        out.append(Diagnostic(
            "CFG_NR_T2_BELOW_T2MIN", WARNING, ("technology.t2_ms", "traffic.delay_budget_s"),
            f"T2 = {tc.t2_ms:g} ms is below T2min = {T2_MIN_MS:g} ms (sl-SelectionWindow n20 of EN 303 798, "
            f"Table A.2.1 row 47), with a delay budget of {cfg.traffic.delay_budget_s * 1e3:g} ms; TS 38.214 "
            "Sec. 8.1.4 has T2min <= T2 unless the remaining budget is shorter.",
            "The selection window is shorter than the standard allows.",
            f"Set technology.t2_ms to at least {T2_MIN_MS:g} ms, unless the short window is the study."))
    t3 = T_PROC1_SLOTS[phy.numerology]          # T_proc,1, also T3 of re-evaluation
    t3_ms = t3 / 2**phy.numerology
    if t1 > t3:
        # outside TS 38.214 Sec. 8.1.4 (T1 <= T_proc,1), but the selection runs: a warning
        out.append(Diagnostic(
            "CFG_NR_T1_ABOVE_TPROC1", WARNING, ("technology.t1_ms",),
            f"T1 = {t1} slots is above T_proc,1 = {t3} slots, the largest value of TS 38.214 Sec. 8.1.4 "
            f"(Table 8.1.4-2); WiLab allows up to T_proc,0 + T_proc,1 = {T_PROC0_SLOTS[phy.numerology] + t3}.",
            "The selection window starts later than the standard allows.",
            f"Set technology.t1_ms to at most {t3_ms:g} ms."))
    if tc.sl_reevaluation_enable != "disabled" and t1 >= t3 + 2:
        # the check runs at the start of slot m - T3, a request at the end of slot m - T3 - 1, and searches
        # from T1 slots after it: from T1 = T3 + 2 the window begins after m
        out.append(Diagnostic(
            "CFG_NR_REEVAL_WINDOW_AFTER_RESOURCE", WARNING, ("technology.t1_ms", "technology.sl_reevaluation_enable"),
            f"with re-evaluation, T1 = {t1} slots leaves each resource out of the window of its own check: the "
            f"check runs T3 = {t3} slots before the resource and searches from T1 slots after the slot that has "
            "just ended.",
            "Every resource is moved at every check, until it falls within T3 slots of the check or the window "
            "ends: transmissions drift to the end of the window, and many packets are replaced before they are "
            "sent.",
            f"Set technology.t1_ms to at most {t3_ms:g} ms (T_proc,1), or technology.sl_reevaluation_enable to "
            "disabled."))
    try:
        rows = _window_lengths(cfg, phy.slot_duration_ns, t1, t2)
    except ValueError:   # a time that is not whole nanoseconds: already an error
        return
    lengths = [last - first + 1 for _, first, last, _ in rows]
    window_paths = ("technology.t1_ms", "technology.t2_ms", "traffic.delay_budget_s")
    if max(lengths) <= 0:
        out.append(Diagnostic(
            "CFG_NR_EMPTY_WINDOW", WARNING, window_paths,
            f"the selection window [n+T1, n+T2], also ended by the delay budget, holds no slot (T1 = {t1}, "
            f"T2 = {t2} slots, budget {cfg.traffic.delay_budget_s * 1e3:g} ms).",
            "Every resource selection fails: no packet is sent.", "Raise T2 and the delay budget above T1."))
    elif min(lengths) <= 0:
        out.append(Diagnostic(
            "CFG_NR_EMPTY_WINDOW", WARNING, window_paths,
            "the selection window holds no slot for some phases of the generation within its slot.",
            "Those selections fail.", "Raise T2 and the delay budget by one slot."))
    elif min(lengths) < tc.n_transmissions:
        out.append(Diagnostic(
            "CFG_NR_WINDOW_SHORTER_THAN_TRANSMISSIONS", WARNING, window_paths + ("technology.n_transmissions",),
            f"the selection window can hold {min(lengths)} slot(s), fewer than the {tc.n_transmissions} "
            "transmissions of a packet.", "The transmissions that do not fit are not booked."))
    shortest = _shortest_interval_s(cfg)
    if any(last > seen for _, _, last, seen in rows):
        out.append(Diagnostic(
            "CFG_NR_WINDOW_LONGER_THAN_INTERVAL", WARNING,
            ("technology.t2_ms", "traffic.delay_budget_s", "traffic.interval"),
            f"the window of a packet, up to min(T2, delay budget) = "
            f"{min(t2 * slot_ms, cfg.traffic.delay_budget_s * 1e3):g} ms after its generation, can reach past "
            f"the arrival of the next packet of the node, {shortest * 1e3:g} ms later at the earliest "
            "(the shortest generation interval).",
            "With a one-packet buffer, a packet still waiting or between its transmissions when the next one "
            "arrives is replaced (counted as lost if never sent), and SB-SPS reservations can fall outside "
            "the window and be reselected.",
            "Keep T2 and the delay budget within the generation interval, unless the overflow is the study."))
    if t2 * slot_ms > cfg.traffic.delay_budget_s * 1e3:
        cancels = t2 * slot_ms > shortest * 1e3 >= cfg.traffic.delay_budget_s * 1e3
        out.append(Diagnostic(
            "CFG_NR_T2_CAPPED_BY_BUDGET", WARNING if cancels else INFO, ("technology.t2_ms", "traffic.delay_budget_s"),
            f"T2 = {tc.t2_ms:g} ms is longer than the delay budget ({cfg.traffic.delay_budget_s * 1e3:g} ms).",
            "The window ends at the budget (TS 38.214 Sec. 8.1.4: T2 <= remaining budget), so the part of T2 "
            "beyond it has no effect" + (", and T2 above the generation interval does not cause overflow."
                                         if cancels else "."),
            "Raise traffic.delay_budget_s too, to study a window longer than the interval." if cancels else ""))
    if sps:
        _check_sps(cfg, out, t2 * slot_ms, rri)
    else:
        # the defaults (EN 303 798) apply to SB-SPS: with SB-DS, only a value set on purpose is reported
        if tc.sl_prob_resource_keep != _DEFAULT["sl_prob_resource_keep"]:
            out.append(Diagnostic(
                "CFG_NR_KEEP_WITH_SBDS", WARNING, ("technology.sl_prob_resource_keep", "technology.scheduling"),
                "sl_prob_resource_keep has no effect with SB-DS, which selects new resources for every packet."))
        if tc.reselection_counter is not None:
            out.append(Diagnostic(
                "CFG_NR_COUNTER_WITH_SBDS", WARNING, ("technology.reselection_counter", "technology.scheduling"),
                "reselection_counter has no effect with SB-DS, which selects new resources for every packet."))
        if tc.rri_ms is not None:
            out.append(Diagnostic("CFG_NR_RRI_IGNORED_BY_SBDS", INFO, ("technology.rri_ms",),
                                  "rri_ms has no effect with SB-DS (no periodic reservation)."))
        if tc.sl_reselect_after != _DEFAULT["sl_reselect_after"]:
            out.append(Diagnostic(
                "CFG_NR_RESELECT_AFTER_WITH_SBDS", WARNING, ("technology.sl_reselect_after", "technology.scheduling"),
                "sl_reselect_after has no effect with SB-DS, which keeps no reservation between packets."))
    if tc.sl_reevaluation_enable == "not_signalled" and not sps:
        out.append(Diagnostic(
            "CFG_NR_REEVAL_AFTER_SKIP_NO_EFFECT", WARNING,
            ("technology.sl_reevaluation_enable", "technology.scheduling"),
            "sl_reevaluation_enable: not_signalled re-evaluates the same resources as new_selections with "
            "SB-DS, which keeps no reservation between packets and so has no occasion after skipped ones."))
    if tc.min_sci_sinr_db < 0:
        out.append(Diagnostic(
            "CFG_NR_SCI_BELOW_0DB", INFO, ("technology.min_sci_sinr_db",),
            "with an SCI threshold below 0 dB two SCIs on the same PSCCH resource can both be decoded" +
            (": here every SCI is decoded, except in half duplex." if math.isinf(tc.min_sci_sinr_db) else
             "; TS 38.214 Sec. 8.3 does not require more than one, and the model has no capture.")))


def _check_sps(cfg, out, t2_ms, rri):
    tc = cfg.technology
    if rri == 0:
        out.append(Diagnostic(
            "CFG_NR_RRI_ZERO_SPS", WARNING, ("technology.rri_ms", "technology.scheduling"),
            "SB-SPS with a reservation period of 0 ms announces no periodic reservation.",
            "Every packet reselects, as in SB-DS but with the SB-SPS exclusions.",
            "Use scheduling: sb_ds, or a positive rri_ms."))
        return
    if not any(math.isclose(rri, p) for p in SL_RESOURCE_RESERVE_PERIOD_MS):
        # an explicit rri_ms outside the set is already CFG_ENUM: this is the RRI taken from the period
        near = min(SL_RESOURCE_RESERVE_PERIOD_MS[1:], key=lambda p: (abs(p - rri), p))
        out.append(Diagnostic(
            "CFG_NR_PERIOD_NOT_RRI", ERROR, ("technology.rri_ms", "traffic.interval.period_s"),
            f"the reservation period, taken from the generation period, is {rri:g} ms: not an allowed value "
            "of TS 38.331 sl-ResourceReservePeriod (0, 1 to 99, or 100 to 1000 ms in steps of 100).",
            hint=f"Set technology.rri_ms to an allowed value, for example {near:g}."))
        return
    if not any(math.isclose(rri, p) for p in SL_POOL_PERIODS_MS):
        out.append(Diagnostic(
            "CFG_NR_RRI_NOT_IN_POOL_LIST", WARNING, ("technology.rri_ms",),
            f"the reservation period ({rri:g} ms) is allowed by TS 38.331 but is not among the periods of the "
            "resource pool of EN 303 798 (sl-ResourceReservePeriodList: 0, 50 and 100 to 1000 ms; Table A.2.1, "
            "rows 49 to 51).",
            "The other nodes do not project it in the half-duplex step of the selection (TS 38.214 Sec. 8.1.4, "
            "step 5), which uses the periods of the pool."))
    iv = cfg.traffic.interval
    if iv.type == "periodic" and not math.isclose(rri, iv.period_s * 1000):
        out.append(Diagnostic(
            "CFG_NR_RRI_NOT_PERIOD", WARNING, ("technology.rri_ms", "traffic.interval.period_s"),
            f"the reservation period ({rri:g} ms) differs from the generation period ({iv.period_s * 1e3:g} ms).",
            "Reserved occasions go unused (see technology.sl_reselect_after), or fall after the window of the "
            "next packet, which then reselects.",
            "Leave technology.rri_ms unset (it then follows the period), unless the mismatch is the study."))
    elif iv.type == "aperiodic":
        out.append(Diagnostic(
            "CFG_NR_SPS_APERIODIC", INFO, ("technology.scheduling", "traffic.interval"),
            "SB-SPS with aperiodic traffic: a packet reuses the reservation at its first occasion in the "
            "packet's window, and reselects if that occasion comes after the window. Occasions with nothing to "
            "send are skipped; " + (
                f"after technology.sl_reselect_after = {tc.sl_reselect_after} of them in a row the node reselects."
                if tc.sl_reselect_after is not None else
                "with technology.sl_reselect_after null the reservation goes on, and the node reselects only "
                "after a second without transmitting on it.")))
    window_ms = min(t2_ms, cfg.traffic.delay_budget_s * 1e3)
    if window_ms > rri:
        out.append(Diagnostic(
            "CFG_NR_RRI_SHORTER_THAN_WINDOW", WARNING, ("technology.rri_ms", "technology.t2_ms",
                                                         "traffic.delay_budget_s"),
            f"the reservation period ({rri:g} ms) is shorter than min(T2, budget) = {window_ms:g} ms; TS 38.321 "
            "Sec. 5.22.1.1 (NOTE 3A) has the MAC choose a period longer than the remaining budget.",
            "Successive occasions of the reservation fall in the window of the same packet."))
    if tc.sl_prob_resource_keep == 1:   # any other value outside the set is CFG_ENUM
        out.append(Diagnostic(
            "CFG_NR_KEEP_NOT_3GPP", WARNING, ("technology.sl_prob_resource_keep",),
            "sl_prob_resource_keep = 1 is not a value of sl-ProbResourceKeep (0, 0.2, 0.4, 0.6, 0.8; TS 38.331).",
            "The node keeps its resources every time the reselection counter runs out; the other triggers "
            "still apply" + (f", sl_reselect_after = {tc.sl_reselect_after} among them." if tc.sl_reselect_after
                             else ".")))
    if tc.reselection_counter is not None:
        from .nr.mode2 import reselection_counter_range
        lo, hi = tc.reselection_counter
        std_lo, std_hi = reselection_counter_range(rri)
        if (lo, hi) != (std_lo, std_hi):
            out.append(Diagnostic(
                "CFG_NR_COUNTER_NOT_3GPP", WARNING, ("technology.reselection_counter",),
                f"the reselection counter is {'always ' + str(lo) if lo == hi else f'drawn in [{lo}, {hi}]'}; "
                f"TS 38.321 Sec. 5.22.1.1 draws it in [{std_lo}, {std_hi}] for a reservation period of "
                f"{rri:g} ms.",
                f"Each draw gives a reservation {lo if lo == hi else f'{lo} to {hi}'} transmissions "
                f"instead of {std_lo} to {std_hi}."))


def _check_80211p(cfg, out):
    tc = cfg.technology
    if tc.bandwidth_mhz != 10:
        out.append(Diagnostic(
            "CFG_P11_BANDWIDTH", ERROR, ("technology.bandwidth_mhz",),
            f"802.11p is modelled at 10 MHz only (SINR threshold and frame timing); got {tc.bandwidth_mhz:g} MHz."))
    largest = _largest_bytes(cfg.traffic.size)
    if largest is not None and largest > 4095:
        out.append(Diagnostic(
            "CFG_P11_PSDU_TOO_LONG", WARNING, ("traffic.size",),
            f"an 802.11 PSDU carries at most 4095 bytes; the largest packet is {largest} bytes.",
            "The frame is simulated anyway, with its full duration."))


# ------------------------------------------------------------------ after the run

def check_run(cfg: Config, metrics, *, pending: int) -> list[Diagnostic]:
    """Diagnostics on what a finished run did: failed selections, lost packets, empty or clipped metrics."""
    out = []
    c = metrics.counters
    gen = c.get("generated", 0)

    def share(k):
        return f"{c.get(k, 0)} of {gen} packets ({100 * c.get(k, 0) / gen:.2f}%)" if gen else "0"

    def level(k):
        return WARNING if gen and c.get(k, 0) >= 0.01 * gen else INFO

    if c.get("selection_failures", 0):
        out.append(Diagnostic(
            "RUN_SELECTION_FAILURES", WARNING, (),
            f"{c['selection_failures']} of {c.get('selections', 0)} resource selections found no resource.",
            "Those packets were not sent."))
    if c.get("half_duplex_undone", 0):
        out.append(Diagnostic(
            "RUN_HALF_DUPLEX_UNDONE", INFO, ("technology.t2_ms",),
            f"in {c['half_duplex_undone']} of {c.get('selections', 0)} resource selections the half-duplex "
            f"exclusion left fewer than {cfg.technology.sl_tx_percentage}% "
            "(technology.sl_tx_percentage) of the candidates of the window and was undone "
            "(TS 38.214 Sec. 8.1.4 step 5a).",
            "Those selections may pick a slot that another node's past transmission was projected on."))
    if c.get("dropped_before_tx", 0):
        out.append(Diagnostic(
            "RUN_PACKETS_NOT_SENT", level("dropped_before_tx"), (),
            f"{share('dropped_before_tx')} never went on air (replaced in the buffer, expired, or no "
            "resource).",
            "They count as lost at every receiver in range."))
    if c.get("expired_before_tx", 0):
        out.append(Diagnostic(
            "RUN_PACKETS_EXPIRED", level("expired_before_tx"), ("traffic.delay_budget_s",),
            f"{share('expired_before_tx')} reached the delay budget before going on air (802.11p: the "
            "frame could not end within the budget).",
            "They are among the packets not sent, and count as lost."))
    if c.get("replaced_before_completion", 0):
        out.append(Diagnostic(
            "RUN_RETRANSMISSIONS_DROPPED", level("replaced_before_completion"), (),
            f"{share('replaced_before_completion')} were replaced before their last transmission.",
            "Their missing retransmissions were dropped."))
    if int(metrics.prr_total.sum()) == 0:
        out.append(Diagnostic(
            "RUN_NO_SAMPLES", WARNING, (),
            "no receiver was counted in the PRR after the warm-up (no packet generated after the warm-up had "
            "an outcome with a node within metrics.max_distance_m).",
            "PRR, delay and PAoI are empty."))
    budget_ms = cfg.traffic.delay_budget_s * 1e3
    late = int(metrics.delay_hist[int(budget_ms / metrics.delay_bin_ms) + 1:].sum())
    if late:
        out.append(Diagnostic(
            "RUN_DELAY_ABOVE_BUDGET", WARNING, ("traffic.delay_budget_s",),
            f"{late} receptions arrived after the delay budget of {budget_ms:g} ms (by more than one "
            f"{metrics.delay_bin_ms:g} ms bin of the delay histogram).",
            "They count as received in PRR, delay and PAoI."))
    clipped = [name for name, h in (("delay", metrics.delay_hist), ("PAoI", metrics.paoi_hist)) if h[-1]]
    if clipped:
        out.append(Diagnostic(
            "RUN_HISTOGRAM_CLIPPED", WARNING, (),
            f"the last bin of the {' and '.join(clipped)} histogram is not empty.",
            "Values beyond the histogram range were put in its last bin."))
    left = c.get("in_mac_at_exit", 0)     # in the MAC of a node when it left the scenario: censored
    if gen != c.get("outcomes", 0) + pending + left:
        also = f", {left} packets in the MAC of nodes that left" if left else ""
        out.append(Diagnostic(
            "RUN_CONSERVATION", ERROR, (),
            f"{gen} packets generated, but {c.get('outcomes', 0)} outcomes{also} and {pending} packets left in "
            "the MAC.",
            "Some packet was lost or counted twice: the numbers of this run are not trustworthy."))
    return out


# ------------------------------------------------------- errors of the schema

_TYPE_CODES = {"extra_forbidden": "CFG_UNKNOWN_KEY", "union_tag_invalid": "CFG_UNKNOWN_VARIANT",
               "union_tag_not_found": "CFG_UNKNOWN_VARIANT", "literal_error": "CFG_ENUM",
               "finite_number": "CFG_NOT_FINITE", "greater_than": "CFG_RANGE", "greater_than_equal": "CFG_RANGE",
               "less_than": "CFG_RANGE", "less_than_equal": "CFG_RANGE"}


def _variants(field) -> list:
    return [a for a in getattr(field.annotation, "__args__", ()) if hasattr(a, "model_fields")]


def from_validation_error(exc) -> list[Diagnostic]:
    """The errors of a pydantic ``ValidationError`` as diagnostics, with the path an override would use.

    The variant tag that pydantic puts in the location (``technology.nr_sidelink.mcss``) is dropped.
    An unknown key gets the closest parameters of its section, or, if it belongs to another variant of
    the section, the code ``CFG_VARIANT_MISMATCH``.
    """
    import difflib
    sections = {p[-1] for p in VARIANT_DEFAULTS}
    out = []
    for err in exc.errors():
        loc, path, model, others = list(err["loc"]), [], Config, []
        while loc:
            part = loc.pop(0)
            path.append(str(part))
            field = getattr(model, "model_fields", {}).get(part) if isinstance(part, str) else None
            if field is None:
                break
            variants = _variants(field)
            if part in sections and variants and loc:
                tag = loc.pop(0)   # the variant tag, not a parameter
                model = next((v for v in variants if v.model_fields["type"].default == tag), None)
                others = [v for v in variants if v is not model]
            else:
                model, others = (field.annotation if hasattr(field.annotation, "model_fields") else None), []
        dotted = ".".join(path)
        code = _TYPE_CODES.get(err["type"], "CFG_TYPE" if err["type"].endswith(("_type", "_parsing"))
                               else "CFG_INVALID_VALUE")
        hint, close = "", ()
        if code == "CFG_UNKNOWN_KEY" and model is not None:
            key, parent = path[-1], ".".join(path[:-1])
            owner = next((v for v in others if key in v.model_fields), None)
            if owner is not None:
                code = "CFG_VARIANT_MISMATCH"
                tag = owner.model_fields["type"].default
                hint = (f"{dotted} is a parameter of {parent}.type = {tag!r}, "
                        f"not of {model.model_fields['type'].default!r}.")
            else:
                names = sorted(n for n in model.model_fields if n != "type")
                close = tuple(f"{parent}.{c}" if parent else c for c in difflib.get_close_matches(key, names, n=3))
                hint = (f"Did you mean {', '.join(close)}?" if close else
                        f"Parameters of {parent}: {', '.join(names)}." if parent else
                        f"Sections: {', '.join(names)}.")
        out.append(Diagnostic(code, ERROR, (dotted,), f"{dotted}: {err['msg']} (got {err.get('input')!r}).",
                              hint=hint, did_you_mean=close))
    return out


def from_load_error(exc: Exception) -> list[Diagnostic]:
    """A file, preset or override that could not be read, as a diagnostic."""
    if isinstance(exc, FileNotFoundError):
        return [Diagnostic("CFG_FILE_NOT_FOUND", ERROR, (), f"{exc}.",
                           hint="Give a YAML file or a preset name (wilabv2xsim presets).")]
    if isinstance(exc, (ConfigFileError, OSError)):
        return [Diagnostic("CFG_FILE_UNREADABLE", ERROR, (), f"{exc}.",
                           hint="The file must be YAML (UTF-8) with one mapping per section.")]
    return [Diagnostic("CFG_BAD_OVERRIDE", ERROR, (), f"{exc}.",
                       hint="Overrides are path=value, e.g. technology.mcs=12.")]
