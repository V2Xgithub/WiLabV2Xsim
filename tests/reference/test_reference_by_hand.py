from math import inf

import pytest

from .ts38214_candidates import SCI, select_candidates


def test_step_1_includes_both_selection_window_bounds_and_all_starts():
    # Slots 102 and 103 each fit two adjacent subchannels at starts 0, 1, 2.
    assert select_candidates(
        n=100, T1=2, T2=3, T0=100, mu_SL=0, N_subCH=4, L_subCH=2,
        X=0.35, Th=-90,
    ) == ({(102, 0), (102, 1), (102, 2), (103, 0), (103, 1), (103, 2)},
          -90, False)


def test_sensing_window_frequency_overlap_and_strict_threshold():
    # mu_SL=2 gives T_proc_0=2, so only 94 through 97 were eligible to sense.
    # The SCI at 94 blocks subchannel 2 in slot 101, removing starts 1 and 2.
    # The SCI at 97 blocks subchannels 3 and 4 in slot 103, removing 2 and 3.
    # The SCI at 95 is at threshold and slot 96 was unmonitored.
    assert select_candidates(
        n=100, T1=1, T2=3, T0=6, mu_SL=2, N_subCH=5, L_subCH=2,
        X=0.5, Th=-90, non_monitored_slots={96},
        decoded_SCIs=[
            SCI(93, 0, 1, -80, further_resource=(8, 0)),
            SCI(94, 0, 1, -80, further_resource=(7, 2)),
            SCI(95, 0, 1, -90, further_resource=(7, 0)),
            SCI(96, 0, 1, -80, further_resource=(6, 3)),
            SCI(97, 0, 2, -80, further_resource=(6, 3)),
            SCI(98, 0, 1, -80, further_resource=(5, 0)),
        ],
    ) == ({(101, 0), (101, 3), (102, 0), (102, 1), (102, 2), (102, 3),
           (103, 0), (103, 1)}, -90, False)


def test_step_6c_repeats_both_sci_resources_with_the_specified_q():
    # T_scal=13/2 ms and P_rsvp_RX=2 ms=4 slots. At m=96, n-m=4,
    # so Q=ceil(6.5/2)=4. The SCI and its extra resource start at 96
    # and 98. Within the window, q=2,3,4 block (104,0), (106,1),
    # (108,0), (110,1), and (112,0).
    # At m=95, n-m=5, so Q=1. Only its extra resource repeated once
    # reaches the window, at (103,0).
    expected = {(y, x) for y in range(103, 114) for x in (0, 1)} - {
        (103, 0), (104, 0), (106, 1), (108, 0), (110, 1), (112, 0),
    }
    assert select_candidates(
        n=100, T1=3, T2=13, T0=200, mu_SL=1, N_subCH=2, L_subCH=1,
        X=0.5, Th=-90,
        decoded_SCIs=[
            SCI(96, 0, 1, -80, P_rsvp_RX=2, further_resource=(2, 1)),
            SCI(95, 1, 1, -80, P_rsvp_RX=2, further_resource=(4, 0)),
        ],
    ) == (expected, -90, False)


def test_step_5_uses_any_allowed_period_and_checks_candidate_repetitions():
    # Slot 96 with period 7 reserves all of slot 103. Periods 0 and 3
    # predict nothing in the future window. Candidate slot 101 also hits
    # 103 on its first 2-slot repetition. Four of eight remain, exactly X.
    assert select_candidates(
        n=100, T1=1, T2=4, T0=100, mu_SL=0, N_subCH=2, L_subCH=1,
        X=0.5, Th=inf, P_rsvp_TX=2, SL_RESOURCE_RESELECTION_COUNTER=25,
        sl_ResourceReservePeriodList=[0, 3, 7], non_monitored_slots={96},
        decoded_SCIs=[SCI(97, 0, 1, -80, further_resource=(5, 0))],
    ) == ({(102, 0), (102, 1), (104, 0), (104, 1)}, inf, False)


def test_step_7_reapplies_step_5_with_the_same_q():
    # For unmonitored slot 98 and period 2, Q=ceil(5/2)=3. It projects
    # to 100, 102, 104. Slot 99 is outside the sensing window. The SCI
    # at slot 97 blocks 101 until Th reaches -87. The exclusions from
    # slot 98 still apply after the retry, leaving three of five.
    assert select_candidates(
        n=100, T1=1, T2=5, T0=100, mu_SL=0, N_subCH=1, L_subCH=1,
        X=0.5, Th=-90, sl_ResourceReservePeriodList=[2],
        non_monitored_slots={98, 99},
        decoded_SCIs=[SCI(97, 0, 1, -87, further_resource=(4, 0))],
    ) == ({(101, 0), (103, 0), (105, 0)}, -87, False)


@pytest.mark.parametrize("counter", [None, 5])
def test_step_6c_uses_ten_times_the_configured_reselection_counter(counter):
    # The SCI at slot 2 with period 900 yields slot 902 at q=1. This is
    # outside the selection window and overlaps (102,0) only at j=8.
    # C_resel=50 includes j=8. The unconfigured case has C_resel=1.
    expected = {(101, 0), (101, 1), (102, 0), (102, 1), (103, 0), (103, 1)}
    if counter == 5:
        expected.remove((102, 0))
    assert select_candidates(
        n=100, T1=1, T2=3, T0=100, mu_SL=0, N_subCH=2, L_subCH=1,
        X=0.5, Th=-90, P_rsvp_TX=100, SL_RESOURCE_RESELECTION_COUNTER=counter,
        decoded_SCIs=[SCI(2, 0, 1, -80, P_rsvp_RX=900)],
    ) == (expected, -90, False)


def test_step_5a_restores_candidates_and_step_7_retries_at_three_db_more():
    # Step 5 excludes 101 and 102 via period 4. One is below 0.5*3, so
    # step 5a restores both. At -90 dBm the SCI readings exclude both
    # again. At -87 dBm, 101 is admitted on equality and 102 stays excluded.
    assert select_candidates(
        n=100, T1=1, T2=3, T0=100, mu_SL=0, N_subCH=1, L_subCH=1,
        X=0.5, Th=-90, sl_ResourceReservePeriodList=[4],
        non_monitored_slots={97, 98},
        decoded_SCIs=[
            SCI(96, 0, 1, -87, further_resource=(5, 0)),
            SCI(95, 0, 1, -84, further_resource=(7, 0)),
        ],
    ) == ({(101, 0), (103, 0)}, -87, True)


def test_minus_infinity_can_exclude_an_sci_when_enough_candidates_remain():
    # The finite reading exceeds -inf. Removing slot 101 leaves one of two.
    assert select_candidates(
        n=100, T1=1, T2=2, T0=100, mu_SL=0, N_subCH=1, L_subCH=1,
        X=0.5, Th=-inf, decoded_SCIs=[SCI(98, 0, 1, -130, further_resource=(3, 0))],
    ) == ({(102, 0)}, -inf, False)


def test_minus_infinity_has_no_step_7_result_if_too_few_remain():
    # The only candidate is excluded at -inf, which stays -inf after +3 dB.
    with pytest.raises(RuntimeError, match="Step 7 cannot increase Th"):
        select_candidates(
            n=100, T1=1, T2=1, T0=100, mu_SL=0, N_subCH=1, L_subCH=1,
            X=0.5, Th=-inf,
            decoded_SCIs=[SCI(98, 0, 1, -130, further_resource=(3, 0))],
        )
