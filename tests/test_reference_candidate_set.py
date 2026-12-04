"""The candidate set S_A of the simulator against an implementation written from TS 38.214 alone.

``tests/reference/ts38214_candidates.py`` was written by an OpenAI Codex session on 2 December 2026
from TS 38.214 V16.17.0, without access to the simulator; a second session wrote this comparison
and the layer of declared departures (``tests/reference/departures.py``). On random cases the
simulator (``candidate_set``, after the pruning of the sensed SCIs of ``NrSidelink._prune``) must
give exactly what the standard gives with the departures that the simulator declares: the same
set, the same final threshold and the same step 5a flag. A difference that no departure explains
fails the test.

The comparison first found six such differences, aligned with the standard on 4 December 2026;
their smallest cases stay below, with what the standard gives. Rule checks, not notable cases:
see the wiki page Validation.
"""

from collections import Counter
from dataclasses import dataclass, replace
import logging
from math import inf
from random import Random
from types import SimpleNamespace

import pytest

from reference.departures import (
    DOCUMENTED_DEPARTURES,
    ReferenceInputs,
    Rules,
    evaluate,
    with_departures,
)
from reference.ts38214_candidates import SCI, select_candidates
from wilabv2xsim.nr.mode2 import Mode2Params, Sci, candidate_set
from wilabv2xsim.nr.sidelink import NrSidelink


LOGGER = logging.getLogger(__name__)
# TS 38.331 V16.22.0, SL-ResourceReservePeriod, and the simulator's usual pool.
PERIODS_MS = (*range(100), *range(100, 1001, 100))
DEFAULT_POOL_MS = (50, *range(100, 1001, 100))


@dataclass(frozen=True)
class Scenario:
    now_slot: int = 101
    first_slot: int = 101
    last_slot: int = 102
    mu: int = 0
    n_subchannels: int = 1
    length: int = 1
    params: Mode2Params = Mode2Params(sensing_slots=100, sl_thres_rsrp_dbm=-90.0,
                                      sl_tx_percentage=50)
    rri_slots: int = 0
    reselection_counter: int = 0
    own_tx_slots: tuple[int, ...] = ()
    # History just before the caller prunes it. Sensed and own TX slots are disjoint.
    sensed: tuple[tuple[Sci, float], ...] = ()


def _reference_inputs(case: Scenario) -> ReferenceInputs:
    n = case.now_slot - 1
    slots_per_ms = 2 ** case.mu
    return ReferenceInputs(
        n=n,
        T1=case.first_slot - n,
        T2=case.last_slot - n,
        T0=case.params.sensing_slots,
        mu_SL=case.mu,
        N_subCH=case.n_subchannels,
        L_subCH=case.length,
        X=case.params.sl_tx_percentage / 100,
        Th=case.params.sl_thres_rsrp_dbm,
        P_rsvp_TX=case.rri_slots // slots_per_ms,
        SL_RESOURCE_RESELECTION_COUNTER=case.reselection_counter or None,
        sl_ResourceReservePeriodList=tuple(p // slots_per_ms for p in case.params.hd_rri_slots),
        non_monitored_slots=case.own_tx_slots,
        decoded_SCIs=tuple(
            SCI(
                slot=sci.slot,
                first_subchannel=sci.start,
                L_subCH=sci.length,
                RSRP=rsrp,
                P_rsvp_RX=sci.rri_slots // slots_per_ms,
                further_resource=(sci.reserved[0][0] - sci.slot, sci.reserved[0][1])
                if sci.reserved else None,
            )
            for sci, rsrp in case.sensed
        ),
    )


def _normative(inputs: ReferenceInputs):
    try:
        return select_candidates(**vars(inputs))
    except RuntimeError as error:
        if str(error) != "Step 7 cannot increase Th by 3 dB":
            raise
        return None


def _actual(case: Scenario):
    # Exercise the same history pruning as selection and re-evaluation.
    caller = SimpleNamespace(mode2=case.params)
    history = SimpleNamespace(sensed=list(case.sensed))
    NrSidelink._prune(caller, history, case.now_slot)
    result = candidate_set(
        now_slot=case.now_slot, first_slot=case.first_slot, last_slot=case.last_slot,
        n_subchannels=case.n_subchannels, length=case.length, params=case.params,
        own_tx_slots=case.own_tx_slots, sensed=history.sensed,
        rri_slots=case.rri_slots, reselection_counter=case.reselection_counter,
    )
    assert result is not None
    return (
        {(result.lo + row, start) for row, start in zip(*result.survivors.nonzero())},
        result.threshold_dbm,
        result.undone,
    )


def _documented(case: Scenario, departures=DOCUMENTED_DEPARTURES) -> Rules:
    return with_departures(departures, half_duplex_enabled=case.params.half_duplex_exclusion)


def _random_scenario(rng: Random) -> Scenario:
    mu = rng.randrange(3)
    slots_per_ms = 2 ** mu
    n = rng.randint(5000, 8000)
    T1 = rng.randint(1, (3, 5, 9)[mu])
    T2 = T1 + rng.randrange(60)
    T0 = rng.choice((100, 1100)) * slots_per_ms
    n_subchannels = rng.randint(1, 5)
    threshold = rng.choice((-inf, -128.0, -94.0, -90.0, -60.0, inf))
    tx_period = rng.choice((0, 0, 1, 2, 20, 50, 100, rng.choice(PERIODS_MS)))
    if rng.randrange(3) == 0:
        pool = DEFAULT_POOL_MS
        # The end-to-end simulator uses a single positive period.
        rx_periods = (0, tx_period)
    else:
        pool = tuple(sorted({0, 2, 50, tx_period, *rng.sample(PERIODS_MS, 8)}))
        rx_periods = pool
    ages = list(range(32)) + [T0]
    own_tx_slots = tuple(sorted({
        n - rng.choice(ages + [period * slots_per_ms - 1])
        for period in rng.choices(pool, k=rng.choice((0, 0, 1, 2, 8)))
        if 0 < period * slots_per_ms <= T0 + 1
    }))
    sensed = []
    for _ in range(rng.randint(0, 30)):
        period = rng.choice(rx_periods) * slots_per_ms
        age = rng.choice([*ages, period - 1, period, period + 1, rng.randint(0, T0)])
        if not 0 <= age <= T0:
            age = rng.randint(0, T0)
        slot = n - age
        if slot in own_tx_slots:
            continue
        width = rng.randint(1, n_subchannels)
        start = rng.randint(0, n_subchannels - width)
        reserved = ()
        if rng.randrange(2):
            reserved = ((slot + rng.randint(1, 31), rng.randint(0, n_subchannels - width)),)
        rsrp_center = threshold if threshold not in (-inf, inf) else -90.0
        rsrp = rng.choice((-10.0, rsrp_center + rng.choice((-3.0, -0.5, 0.0, 0.5, 3.0, 6.0))))
        sensed.append((Sci(slot, start, width, period, reserved), rsrp))

    return Scenario(
        now_slot=n + 1, first_slot=n + T1, last_slot=n + T2, mu=mu,
        n_subchannels=n_subchannels, length=rng.randint(1, min(3, n_subchannels)),
        params=Mode2Params(
            t1_slots=T1, t2_slots=T2, sensing_slots=T0, sl_thres_rsrp_dbm=threshold,
            sl_tx_percentage=rng.choice((20, 35, 50)), half_duplex_exclusion=rng.randrange(8) != 0,
            hd_rri_slots=tuple(p * slots_per_ms for p in pool),
        ),
        rri_slots=tx_period * slots_per_ms,
        reselection_counter=rng.choice((1, 5, 15, 25)) if tx_period else 0,
        own_tx_slots=own_tx_slots, sensed=tuple(sorted(sensed, key=lambda entry: entry[0].slot)),
    )


def _run_batch(seed: int, count: int):
    rng = Random(seed)
    differences = Counter()
    for trial in range(count):
        case = _random_scenario(rng)
        inputs = _reference_inputs(case)
        context = f"seed={seed}, trial={trial}, {case!r}"
        standard = _normative(inputs)
        assert evaluate(inputs, Rules()) == standard, context
        documented = evaluate(inputs, _documented(case))
        actual = _actual(case)
        differences["standard vs simulator"] += standard != actual
        if standard != actual:
            LOGGER.debug("%s\nstandard=%s\ndocumented=%s\nsimulator=%s", context, standard, documented, actual)
        assert actual == documented, (context, standard, documented, actual)
    # how often the declared departures matter: a test that never meets them would prove little
    print(f"seed={seed}, trials={count}, {dict(differences)}")
    assert differences["standard vs simulator"] > count // 4


def test_random_candidate_sets():
    _run_batch(seed=38214, count=180)


@pytest.mark.slow
def test_random_candidate_sets_long():
    _run_batch(seed=16170, count=4000)


def _params(**changes):
    return replace(Scenario().params, **changes)


def _outcome(*slots: int, threshold: float = -90, undone: bool = False):
    return {(slot, 0) for slot in slots}, threshold, undone


@pytest.mark.parametrize(
    ("departure", "case", "standard", "actual"),
    [
        (
            "sensing_until_n",
            Scenario(sensed=((Sci(100, 0, 1, 0, ((101, 0),)), -84),)),
            _outcome(101, 102), _outcome(102),
        ),
        (
            "first_occurrence_for_sci",
            Scenario(rri_slots=2, reselection_counter=1,
                     sensed=((Sci(98, 0, 1, 2, ((104, 0),)), -84),)),
            _outcome(101), _outcome(101, 102),
        ),
        (
            "return_first_pass_at_minus_infinity",
            Scenario(last_slot=101, params=_params(sl_thres_rsrp_dbm=-inf),
                     sensed=((Sci(98, 0, 1, 0, ((101, 0),)), -84),)),
            None, _outcome(threshold=-inf),
        ),
        (
            "disable_half_duplex",
            Scenario(params=_params(hd_rri_slots=(3,), half_duplex_exclusion=False),
                     own_tx_slots=(98,)),
            _outcome(102), _outcome(101, 102),
        ),
    ],
    ids=DOCUMENTED_DEPARTURES,
)
def test_documented_departure(departure, case, standard, actual):
    inputs = _reference_inputs(case)
    assert _normative(inputs) == standard
    assert evaluate(inputs, _documented(case)) == _actual(case) == actual
    other_departures = tuple(name for name in DOCUMENTED_DEPARTURES if name != departure)
    assert evaluate(inputs, _documented(case, other_departures)) == standard


@pytest.mark.parametrize(
    ("case", "standard", "before"),
    [
        pytest.param(
            Scenario(last_slot=101, sensed=((Sci(98, 0, 1, 0, ((101, 0),)), -90),)),
            _outcome(101), _outcome(101, threshold=-87),
            id="equal-rsrp",
        ),
        pytest.param(
            Scenario(sensed=((Sci(0, 0, 1, 100, ((1, 0),)), -84),)),
            _outcome(102), _outcome(101, 102),
            id="oldest-sci-pruned-by-caller",
        ),
        pytest.param(
            Scenario(params=_params(hd_rri_slots=(200,)), own_tx_slots=(0,),
                     rri_slots=99, reselection_counter=1),
            _outcome(102), _outcome(101, 102),
            id="oldest-own-tx",
        ),
        pytest.param(
            Scenario(last_slot=105, params=_params(hd_rri_slots=(4,)), own_tx_slots=(98,),
                     rri_slots=5, reselection_counter=1),
            _outcome(103, 104, 105), _outcome(101, 103, 104, 105),
            id="half-duplex-t2",
        ),
        pytest.param(
            Scenario(params=_params(hd_rri_slots=(200,)), own_tx_slots=(98,),
                     rri_slots=98, reselection_counter=1),
            _outcome(101), _outcome(101, 102),
            id="half-duplex-repetition-horizon",
        ),
        pytest.param(
            Scenario(last_slot=101, params=_params(sl_thres_rsrp_dbm=-128),
                     sensed=((Sci(98, 0, 1, 0, ((101, 0),)), -10),)),
            _outcome(101, threshold=-8), _outcome(threshold=-11),
            id="threshold-pass-cap",
        ),
        pytest.param(
            Scenario(first_slot=102, last_slot=104, params=_params(t1_slots=2, sl_tx_percentage=20),
                     rri_slots=2, reselection_counter=1,
                     sensed=((Sci(98, 0, 1, 2, ((99, 0),)), -84),)),
            _outcome(104), _outcome(102, 103, 104),
            id="recency-of-a-sensed-sci",
        ),
        pytest.param(
            Scenario(last_slot=105, params=_params(hd_rri_slots=(3,)), own_tx_slots=(98,)),
            _outcome(102, 103, 105), _outcome(102, 103, 104, 105),
            id="recency-of-a-slot-not-monitored",
        ),
    ],
)
def test_the_differences_found_follow_the_standard(case, standard, before):
    """The smallest case of each difference the comparison found: the simulator now gives what the
    standard gives, and no longer what it gave before 4 December 2026."""
    inputs = _reference_inputs(case)
    assert _normative(inputs) == evaluate(inputs, _documented(case)) == standard
    assert _actual(case) == standard != before


@pytest.mark.parametrize("extra_claim", [False, True], ids=["32-claims", "33-claims"])
def test_rsrp_equality_on_both_threshold_paths(extra_claim):
    # Each periodic SCI contributes two in-window claims, one to each of
    # slots 101 and 102. The extra aperiodic SCI contributes one: 33 claims
    # take the vectorized path of candidate_set, 32 the loop.
    sensed = tuple(
        (Sci(slot, 0, 1, 101 - slot, ((102, 0),)), -90)
        for slot in range(83, 99)
    )
    if extra_claim:
        sensed += ((Sci(98, 0, 1, 0, ((101, 0),)), -90),)
    case = Scenario(last_slot=103, sensed=sensed)
    inputs = _reference_inputs(case)
    assert _normative(inputs) == evaluate(inputs, _documented(case)) == _actual(case) == _outcome(101, 102, 103)


def test_step_5a_and_threshold_are_compared_together():
    case = Scenario(
        params=_params(hd_rri_slots=(5,)), own_tx_slots=(96, 97),
        sensed=((Sci(98, 0, 1, 0, ((101, 0),)), -89),
                (Sci(98, 0, 1, 0, ((102, 0),)), -86)),
    )
    # Step 5 excludes both slots. Step 5a restores them. Step 6 then excludes
    # both, and the first threshold increase admits slot 101 again.
    expected = _outcome(101, threshold=-87, undone=True)
    inputs = _reference_inputs(case)
    assert _normative(inputs) == evaluate(inputs, _documented(case)) == _actual(case) == expected
