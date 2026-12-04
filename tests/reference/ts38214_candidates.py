"""Full-sensing Mode 2 candidate selection from TS 38.214 V16.17.0, §8.1.4.

One pool contains every slot. Each candidate uses L_subCH contiguous
subchannels and every UE has the same priority.

Written from the specification alone, without reading the simulator (see the
package docstring and README.md). Do not align it with the simulator: it is the
side of the comparison that follows the standard.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from math import ceil

Candidate = tuple[int, int]  # (slot y, first subchannel x)
Resource = tuple[int, int, int]  # (slot, first subchannel, width)


@dataclass(frozen=True)
class SCI:
    """Decoded SCI format 1-A with its measured RSRP in dBm.

    P_rsvp_RX is in milliseconds (0 for no periodic reservation).
    further_resource is (slot offset from this SCI, first subchannel),
    with an offset of 1 to 31 slots and the same L_subCH as this SCI.
    """

    slot: int
    first_subchannel: int
    L_subCH: int
    RSRP: float
    P_rsvp_RX: int = 0
    further_resource: tuple[int, int] | None = None


def select_candidates(
    *,
    n: int,
    T1: int,
    T2: int,
    T0: int,
    mu_SL: int,
    N_subCH: int,
    L_subCH: int,
    X: float,
    Th: float,
    P_rsvp_TX: int = 0,
    SL_RESOURCE_RESELECTION_COUNTER: int | None = None,
    sl_ResourceReservePeriodList: Iterable[int] = (),
    non_monitored_slots: Iterable[int] = (),
    decoded_SCIs: Iterable[SCI] = (),
) -> tuple[set[Candidate], float, bool]:
    """Return (S_A, final Th in dBm, whether step 5a restored S_A).

    Use absolute slot indices, zero-based subchannels, and offsets T1, T2,
    and T0 in slots. mu_SL is the sidelink SCS configuration (0 through 3).
    X is a ratio in [0, 1]. Reservation periods are in milliseconds. Use
    P_rsvp_TX=0 for no periodic reservation and None for an unconfigured
    SL_RESOURCE_RESELECTION_COUNTER. T1 and T2 are chosen by the caller.

    Raise RuntimeError if step 7 requires a retry but adding 3 dB leaves Th
    unchanged (for example, starting from minus infinity).
    """
    # Step 1. Enumerate R_x,y over the inclusive selection window.
    all_candidates = {
        (y, x)
        for y in range(n + T1, n + T2 + 1)
        for x in range(N_subCH - L_subCH + 1)
    }
    M_total = len(all_candidates)
    if not 0 <= X <= 1:
        raise ValueError("X must be a ratio in [0, 1]")
    minimum_candidates = Fraction(str(X)) * M_total

    # Step 2. Use measurements from monitored slots in the sensing window.
    T_proc_0 = {0: 1, 1: 1, 2: 2, 3: 4}[mu_SL]  # Table 8.1.4-1
    sensing_window = range(n - T0, n - T_proc_0)
    unmonitored = set(non_monitored_slots).intersection(sensing_window)
    sensed_SCIs = [
        sci
        for sci in decoded_SCIs
        if sci.slot in sensing_window and sci.slot not in unmonitored
    ]

    # Step 3. The single priority pair's initial threshold is the input Th.

    # §8.1.7 conversion for a pool containing every physical slot.
    slots_per_ms = 2 ** mu_SL
    P_rsvp_TX_prime = P_rsvp_TX * slots_per_ms
    # §8.1.5 supplies C_resel. The full-sensing n' equals n in this pool.
    if SL_RESOURCE_RESELECTION_COUNTER is None:
        C_resel = 1
    else:
        C_resel = 10 * SL_RESOURCE_RESELECTION_COUNTER
    n_prime = n
    T_scal = Fraction(T2, slots_per_ms)
    allowed_periods = tuple(sl_ResourceReservePeriodList)
    step_5a_reinitialised = False

    while True:
        # Step 4. Start with every candidate single-slot resource.
        S_A = all_candidates.copy()

        # Step 5. Try each allowed period for each unmonitored slot, using
        # a hypothetical SCI that covers the whole pool in slot m.
        for m in unmonitored:
            for P_rsvp_RX in allowed_periods:
                indicated_resources = _resources_for_step_6c(
                    [(m, 0, N_subCH)], P_rsvp_RX, n_prime, T_scal, slots_per_ms
                )
                S_A = {
                    candidate
                    for candidate in S_A
                    if not _overlaps(
                        candidate, L_subCH, P_rsvp_TX_prime, C_resel, indicated_resources
                    )
                }

        # Step 5a. Restore all candidates if step 5 left too few.
        if len(S_A) < minimum_candidates:
            S_A = all_candidates.copy()
            step_5a_reinitialised = True

        # Step 6, conditions a and b. Use each received SCI whose measured
        # RSRP is strictly higher than Th.
        for sci in sensed_SCIs:
            if not (sci.RSRP > Th):
                continue

            # Step 6c. Decode the §8.1.5 resources and exclude overlaps
            # with the candidate or any of its C_resel - 1 repetitions.
            m = sci.slot
            resources = [(m, sci.first_subchannel, sci.L_subCH)]
            if sci.further_resource is not None:
                slot_offset, first_subchannel = sci.further_resource
                resources.append((m + slot_offset, first_subchannel, sci.L_subCH))
            indicated_resources = _resources_for_step_6c(
                resources, sci.P_rsvp_RX, n_prime, T_scal, slots_per_ms
            )
            S_A = {
                candidate
                for candidate in S_A
                if not _overlaps(
                    candidate, L_subCH, P_rsvp_TX_prime, C_resel, indicated_resources
                )
            }

        # Step 7. Raise Th by 3 dB and go back to step 4 if too few remain.
        if len(S_A) >= minimum_candidates:
            return S_A, Th, step_5a_reinitialised
        if Th + 3 == Th:
            raise RuntimeError("Step 7 cannot increase Th by 3 dB")
        Th += 3


def _resources_for_step_6c(
    resources: list[Resource],
    P_rsvp_RX: int,
    n_prime: int,
    T_scal: Fraction,
    slots_per_ms: int,
) -> list[Resource]:
    """Include the original SCI's resources and those of each assumed SCI."""
    if P_rsvp_RX == 0:
        return resources

    m = resources[0][0]
    P_rsvp_RX_prime = P_rsvp_RX * slots_per_ms  # §8.1.7, all slots in pool
    if P_rsvp_RX < T_scal and n_prime - m <= P_rsvp_RX_prime:
        Q = ceil(T_scal / P_rsvp_RX)
    else:
        Q = 1

    return [
        (slot + q * P_rsvp_RX_prime, first_subchannel, width)
        for q in range(Q + 1)  # q = 0 is the received SCI
        for slot, first_subchannel, width in resources
    ]


def _overlaps(
    candidate: Candidate,
    L_subCH: int,
    P_rsvp_TX_prime: int,
    C_resel: int,
    indicated_resources: list[Resource],
) -> bool:
    """Check time and frequency overlap in condition c of step 6."""
    y, x = candidate
    for j in range(C_resel):
        for slot, first_subchannel, width in indicated_resources:
            if (
                slot == y + j * P_rsvp_TX_prime
                and x < first_subchannel + width
                and first_subchannel < x + L_subCH
            ):
                return True
    return False
