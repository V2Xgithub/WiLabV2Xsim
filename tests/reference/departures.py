"""The declared departures of the simulator from TS 38.214, each by name, on top of the reference.

``evaluate`` with ``Rules()`` gives the result of ``ts38214_candidates.select_candidates`` (the
differential test checks it); each rule switched on reproduces one departure that the simulator
states in its docstrings and in its wiki:

* ``sensing_until_n``: the sensing window ends at slot n included, not at n - T_proc,0 (the time
  to process the sensing results is not modelled);
* ``first_occurrence_for_sci``: step 6 c checks the candidate only, not its later occurrences
  j >= 1, against the sensed reservations;
* ``return_first_pass_at_minus_infinity``: at a threshold of minus infinity, which step 7 cannot
  raise, the set is returned as the first pass leaves it;
* ``disable_half_duplex``: ``half_duplex_exclusion: false`` switches step 5 off.

Written by the Codex session of 2 December 2026 that wrote the differential test. It also held
switches for the six differences that no text declared; they went on 4 December 2026, when the
simulator was aligned with the standard on all six.
"""

from dataclasses import dataclass, replace
from fractions import Fraction
from math import ceil, inf

from .ts38214_candidates import Candidate, Resource, SCI, _resources_for_step_6c


@dataclass(frozen=True)
class ReferenceInputs:
    n: int
    T1: int
    T2: int
    T0: int
    mu_SL: int
    N_subCH: int
    L_subCH: int
    X: float
    Th: float
    P_rsvp_TX: int
    SL_RESOURCE_RESELECTION_COUNTER: int | None
    sl_ResourceReservePeriodList: tuple[int, ...]
    non_monitored_slots: tuple[int, ...]
    decoded_SCIs: tuple[SCI, ...]


@dataclass(frozen=True)
class Rules:
    sensing_until_n: bool = False
    first_occurrence_for_sci: bool = False
    return_first_pass_at_minus_infinity: bool = False
    disable_half_duplex: bool = False


DOCUMENTED_DEPARTURES = (
    "sensing_until_n",
    "first_occurrence_for_sci",
    "return_first_pass_at_minus_infinity",
    "disable_half_duplex",
)


def with_departures(departures: tuple[str, ...], *, half_duplex_enabled: bool) -> Rules:
    """Enable only explicitly documented departures, by name."""
    unknown = set(departures).difference(DOCUMENTED_DEPARTURES)
    if unknown:
        raise ValueError(f"Unknown documented departure {sorted(unknown)}")
    rules = Rules(**dict.fromkeys(departures, True))
    return replace(rules, disable_half_duplex=rules.disable_half_duplex and not half_duplex_enabled)


def evaluate(inputs: ReferenceInputs, rules: Rules) -> tuple[set[Candidate], float, bool] | None:
    """Evaluate the chosen rules by projecting each claim back onto candidate starts.

    None represents a Step 7 retry with no finite result. The plain reference
    signals the same condition with RuntimeError.
    """
    n = inputs.n
    lo, hi = n + inputs.T1, n + inputs.T2
    T_proc_0 = (1, 1, 2, 4)[inputs.mu_SL]
    stop = n + 1 if rules.sensing_until_n else n - T_proc_0
    sensing = range(n - inputs.T0, stop)
    blind = set(inputs.non_monitored_slots).intersection(sensing)
    slots_per_ms = 2 ** inputs.mu_SL
    tx_period = inputs.P_rsvp_TX * slots_per_ms
    counter = inputs.SL_RESOURCE_RESELECTION_COUNTER
    repetitions = 10 * counter if counter is not None and tx_period else 1
    n_starts = inputs.N_subCH - inputs.L_subCH + 1
    candidates = {(slot, start) for slot in range(lo, hi + 1) for start in range(n_starts)}
    need = ceil(Fraction(str(inputs.X)) * len(candidates))
    t_scal = Fraction(inputs.T2, slots_per_ms)

    available = candidates.copy()
    if not rules.disable_half_duplex:
        for slot in blind:
            for period in inputs.sl_ResourceReservePeriodList:
                claims = _resources_for_step_6c([(slot, 0, inputs.N_subCH)], period, n, t_scal, slots_per_ms)
                for claim in claims:
                    available.difference_update(
                        _covered_candidates(claim, lo, hi, n_starts, inputs.L_subCH, tx_period, repetitions)
                    )
    undone = len(available) < need
    if undone:
        available = candidates

    blocking = {}
    sci_repetitions = 1 if rules.first_occurrence_for_sci else repetitions
    for sci in inputs.decoded_SCIs:
        if sci.slot not in sensing or sci.slot in blind:
            continue
        resources = [(sci.slot, sci.first_subchannel, sci.L_subCH)]
        if sci.further_resource is not None:
            offset, start = sci.further_resource
            resources.append((sci.slot + offset, start, sci.L_subCH))
        claims = _resources_for_step_6c(resources, sci.P_rsvp_RX, n, t_scal, slots_per_ms)
        for claim in claims:
            for candidate in _covered_candidates(
                claim, lo, hi, n_starts, inputs.L_subCH, tx_period, sci_repetitions,
            ):
                if candidate in available:
                    blocking[candidate] = max(blocking.get(candidate, -inf), sci.RSRP)

    threshold = inputs.Th
    # The weakest blocks among the available candidates must clear before
    # Step 7 can stop. Candidates with no overlapping claim clear immediately.
    required = need - (len(available) - len(blocking))
    if required > 0:
        limiting_rsrp = sorted(blocking.values())[required - 1]
        while threshold < limiting_rsrp:
            if threshold + 3 == threshold:
                if rules.return_first_pass_at_minus_infinity and threshold == -inf:
                    break
                return None
            threshold += 3
    excluded = {candidate for candidate, rsrp in blocking.items() if rsrp > threshold}
    return available - excluded, threshold, undone


def _covered_candidates(
    claim: Resource, lo: int, hi: int, n_starts: int, length: int, period: int, repetitions: int,
):
    """Yield the candidate starts whose indicated occurrences overlap the claim."""
    slot, start, width = claim
    if repetitions == 1:
        slots = (slot,) if lo <= slot <= hi else ()
    else:
        first_j = max(0, -((hi - slot) // period))
        last_j = min(repetitions - 1, (slot - lo) // period)
        slots = range(slot - first_j * period, slot - last_j * period - 1, -period)
    starts = range(max(0, start - length + 1), min(n_starts, start + width))
    return ((slot, start) for slot in slots for start in starts)
