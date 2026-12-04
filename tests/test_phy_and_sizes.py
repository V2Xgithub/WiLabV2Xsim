"""PHY values, and variable packet sizes end to end.

The methods are those of the MATLAB version (``findTBS_5G``,
``calculateSubchannelsAndSINR``, ``packetDuration11p``, ``autoSINRmin11p``)
with three corrections: the second-stage SCI is QPSK (TS 38.211
Sec. 8.3.1.2) and has the 35 bits of SCI format 2-A (TS 38.212
Sec. 8.4.1.1), and the 802.11p threshold counts the SERVICE and tail bits,
like the frame duration. Values that the corrections change are worked by
hand below.

The NR defaults are those of EN 303 798: DMRS patterns {2, 3, 4}, 18 REs per
PRB (TS 38.214 Table 8.1.3.2-1), and sl-Scaling 1. The MATLAB version has 24
REs, the pattern {4}: the tests of its values set it.
"""

import math

import numpy as np
import pytest

from wilabv2xsim.ieee80211p import phy as p11
from wilabv2xsim.nr.phy import SidelinkPhy, TbsOverhead, sidelink_tbs, tbs_from_ninfo
from wilabv2xsim.simulation import run

MATLAB_DMRS = TbsOverhead(sl_pssch_dmrs_time_pattern_list=(4,))     # 24 REs per PRB, as findTBS_5G


def test_nr_tbs_and_thresholds():
    phy = SidelinkPhy(bandwidth_mhz=20, scs_khz=30, sl_subchannel_size=10, mcs_index=12, overhead=MATLAB_DMRS)
    assert phy.tbs_per_allocation.tolist() == [1288, 3368, 5376, 7424, 9480]
    assert np.allclose(phy.sinr_threshold_db_per_allocation, [11.60, 11.78, 11.66, 11.67, 11.69], atol=0.01)
    phy = SidelinkPhy(bandwidth_mhz=20, scs_khz=30, sl_subchannel_size=10, mcs_index=12)
    assert phy.tbs_per_allocation.tolist() == [1416, 3624, 5632, 7808, 9992]


def test_sci2_is_qpsk():
    # MCS 12 (16QAM, R = 434/1024), 10 PRBs, DMRS {4}: 144 - 24 = 120 REs per PRB, 1200 in all.
    # SCI-2 (35 bits of format 2-A and 24 CRC bits) in QPSK: ceil(59 x 1.125 / (2 x R)) = 79 REs
    # (40 if it took the 16QAM of the data).
    # Data REs: 1200 - 360 (SCI-1) - 79 = 761; N_info = 761 x 4 x R = 1290.1 -> TBS 1288.
    assert sidelink_tbs(10, 12, MATLAB_DMRS) == (1288, 761)
    # At a QPSK MCS the modulation changes nothing: ceil(59 x 1.125 / (2 x 526/1024)) = 65 REs
    assert sidelink_tbs(10, 7, MATLAB_DMRS)[1] == 1200 - 360 - math.ceil(66.375 / (2 * 526 / 1024)) == 775
    # DMRS {2, 3, 4}: 144 - 18 = 126 REs per PRB, 1260 in all; data REs 1260 - 360 - 79 = 821;
    # N_info = 821 x 4 x R = 1391.9, quantized to 16 x floor(1391.9 / 16) = 1376 -> TBS 1416.
    assert sidelink_tbs(10, 12) == (1416, 821)


def test_sci2_has_the_size_of_format_2a():
    # MCS 7 (QPSK, R = 526/1024), 5 subchannels of 10 PRBs: 6000 REs after DMRS.
    # Format 2-A: ceil(59 x 1.125 / (2 x R)) = 65 REs; data REs 6000 - 360 - 65 = 5575,
    # N_info = 5575 x 2 x R = 5727.4 -> TBS 5760 (720 bytes).
    assert sidelink_tbs(50, 7, MATLAB_DMRS) == (5760, 5575)
    # Format 2-B (48 bits) would take ceil(72 x 1.125 / (2 x R)) = 79 REs: 5561 data REs,
    # N_info = 5713.0 -> TBS 5632 (704 bytes).
    assert sidelink_tbs(50, 7, TbsOverhead(sci2_payload_bits=48, sl_pssch_dmrs_time_pattern_list=(4,))) == (5632, 5561)


def test_sci2_alpha_bound_counts_the_scheduled_subcarriers():
    # TS 38.212 Sec. 8.4.4. MCS 0 (QPSK, R = 120/1024), 10 PRBs, beta = 3.125 (index 9 of
    # TS 38.213 Table 9.3-2), alpha = 0.5 (sl-Scaling f0p5), DMRS {4}. First term: ceil(59 x 3.125 / (2 x R)) = 787.
    # Bound: the 12 x 10 subcarriers of the 12 PSSCH symbols, 1440, minus the 360 of the PSCCH
    # and its DMRS (PSSCH DMRS not subtracted): ceil(0.5 x 1080) = 540, so Q'_SCI2 = 540.
    # Data REs: 1200 - 360 - 540 = 300; N_info = 300 x 2 x R = 70.3 -> TBS 64.
    oh = TbsOverhead(sci2_beta_offset=3.125, sl_scaling=0.5, sl_pssch_dmrs_time_pattern_list=(4,))
    assert sidelink_tbs(10, 0, oh) == (64, 300)
    # Three PSFCH symbols leave 9 PSSCH symbols: bound ceil(0.5 x (1080 - 360)) = 360.
    # Data REs: (12 x 9 - 24) x 10 - 360 - 360 = 120; N_info = 28.1 -> TBS 24.
    oh = TbsOverhead(sci2_beta_offset=3.125, psfch_symbols=3, sl_scaling=0.5, sl_pssch_dmrs_time_pattern_list=(4,))
    assert sidelink_tbs(10, 0, oh) == (24, 120)
    # With sl-Scaling 1, the value of EN 303 798, the bound is 1080: the first term, 787, is used.
    oh = TbsOverhead(sci2_beta_offset=3.125, sl_pssch_dmrs_time_pattern_list=(4,))
    assert sidelink_tbs(10, 0, oh)[1] == 1200 - 360 - 787


def test_default_cam_needs_two_subchannels_at_mcs7():
    phy = SidelinkPhy(bandwidth_mhz=10, scs_khz=15, sl_subchannel_size=10, mcs_index=7)
    n = phy.subchannels_for(190 * 8)
    assert n == 2
    # DMRS {2, 3, 4}. One subchannel: N_RE = 1260 - 360 - 65 = 835, N_info = 835 x 2 x 526/1024 = 857.8,
    # TBS 888 bits, less than 1520. 20 PRBs: N_RE = 2520 - 360 - 65 = 2095, N_info = 2152.3, quantized to
    # 32 x floor(2152.3 / 32) = 2144 -> TBS 2152; eta = 2152 / 2095 x 168 / 180 = 0.959,
    # threshold 2^(eta / 0.4) - 1 = 4.27, 6.30 dB (with DMRS {4}: TBS 2024 on 1975 REs, 6.28 dB)
    assert sidelink_tbs(10, 7) == (888, 835) and sidelink_tbs(20, 7) == (2152, 2095)
    assert abs(phy.sinr_threshold_db(n) - 6.30) < 0.01


@pytest.mark.parametrize("size,mcs,threshold_db", [(190, 2, -0.05), (350, 2, 1.22), (1000, 2, 2.37),
                                                   (190, 4, 2.32), (1000, 4, 7.15)])
def test_11p_threshold(size, mcs, threshold_db):
    assert abs(p11.sinr_threshold_db(size, mcs) - threshold_db) < 0.01


def test_11p_threshold_counts_service_and_tail_bits():
    # 190 bytes at MCS 2 (48 data bits per symbol): ceil((1520 + 22) / 48) = 33 symbols,
    # as many as the frame has; eta = 1520 / (40 + 110 + 33 x 8 us) / 10 MHz
    eta = 1520 / 414e-6 / 10e6
    assert p11.n_symbols(190, 2) == 33
    assert p11.sinr_threshold_db(190, 2) == pytest.approx(10 * math.log10(2 ** (eta / 0.37) - 1))


def test_11p_frame_duration_matches_wilab():
    assert p11.frame_duration_ns(190, 2) == 304_000
    assert p11.frame_duration_ns(190, 4) == 176_000


def test_tbs_quantization_large_ninfo():
    # TS 38.214 5.1.3.2 step 4, worked by hand for each branch
    assert tbs_from_ninfo(5000, 0.5) == 4992      # R > 1/4, N'info <= 8424
    assert tbs_from_ninfo(20000, 0.5) == 19968    # R > 1/4, N'info > 8424: C = 3
    assert tbs_from_ninfo(20000, 0.2) == 19992    # R <= 1/4: C = 6
    assert tbs_from_ninfo(100, 0.5) == 96         # step 3: n = 3, N'info = 96, table lookup


def test_packet_that_does_not_fit_is_rejected_before_running():
    with pytest.raises(ValueError, match="does not fit"):
        run("nr_sbds_highway", {"technology.mcs": 7, "simulation.duration_s": 0.5})


def test_variable_sizes_end_to_end_nr_and_11p():
    sizes = {"type": "uniform_steps", "min_bytes": 200, "max_bytes": 1000, "step_bytes": 200}
    for tech in ({"type": "nr_sidelink", "scheduling": "sb_ds", "mcs": 11},
                 {"type": "nr_sidelink", "scheduling": "sb_sps", "mcs": 11},
                 {"type": "ieee80211p", "mcs": 2}):
        r = run({"simulation": {"duration_s": 2.0, "warmup_s": 0.5},
                 "scenario": {"type": "highway", "density_per_km": 30},
                 "traffic": {"size": sizes},
                 "technology": tech})
        s = r.summary()
        assert s["transmissions"] > 0.9 * s["generated"]
        assert 0.0 < r.metrics.prr_within(100) <= 1.0


def test_sps_size_policies():
    """SB-SPS with variable sizes: growing packets force reselections (grow_policy: reselect);
    with shrink_policy: pad a reservation that reached the largest size is kept, with
    shrink_policy: reselect almost every size change reselects."""
    base = {"simulation": {"duration_s": 3.0, "warmup_s": 0.5},
            "scenario": {"type": "highway", "density_per_km": 30},
            "technology": {"type": "nr_sidelink", "scheduling": "sb_sps", "mcs": 11}}
    variable = {"type": "uniform_steps", "min_bytes": 200, "max_bytes": 1000, "step_bytes": 200}
    fixed = run(base, {"traffic.size": {"type": "fixed", "bytes": 600}}).summary()["selections"]
    pad = run(base, {"traffic.size": variable}).summary()["selections"]
    resel = run(base, {"traffic.size": variable,
                       "technology.shrink_policy": "reselect"}).summary()["selections"]
    assert pad > 1.3 * fixed
    assert resel > 3 * pad


# ------------------------------------------------------------------- NLOSv

@pytest.mark.parametrize("seed", range(4))
def test_fast_nlosv_count_matches_the_direct_one(seed):
    """The lane-by-lane count equals the vehicle-by-vehicle one, on a ring and on an open road."""
    import numpy as np
    from wilabv2xsim.channel import _count_blocking_direct, count_blocking_vehicles
    from wilabv2xsim.mobility import Highway
    m = Highway(np.random.default_rng(seed), road_length_m=1000, density_per_km=60 + 40 * seed)
    for ring in (1000.0, None):
        assert np.array_equal(count_blocking_vehicles(m.positions, ring),
                              _count_blocking_direct(m.positions, ring))


def test_fast_nlosv_count_edge_cases():
    """Co-located nodes, links across the lanes at the same abscissa, free positions."""
    import numpy as np
    from wilabv2xsim.channel import _count_blocking_direct, count_blocking_vehicles
    p = np.array([[0, 0], [0, 0], [10, 0], [10, 4], [10, 8], [5, 4], [5, 4.5], [20, 4], [0, 8]], float)
    assert np.array_equal(count_blocking_vehicles(p), _count_blocking_direct(p))
    free = np.random.default_rng(9).uniform(0, 50, size=(60, 2))
    assert np.array_equal(count_blocking_vehicles(free), _count_blocking_direct(free))
    assert np.array_equal(count_blocking_vehicles(free, max_lanes=100), _count_blocking_direct(free))


# ---------------------------------------------------------------- mobility

def test_open_road_reentry_is_reported_as_reset_and_positions_stay_on_the_road():
    import numpy as np
    from wilabv2xsim.mobility import Highway
    m = Highway(np.random.default_rng(0), road_length_m=1000, density_per_km=20, wrap_around=False)
    m.positions[0, 0] = 999.0 if m.direction[0] > 0 else 1.0
    m.speeds[0] = 30.0
    m.start()
    s = m.update(100_000_000)
    assert 0 in s.reset and np.isin(s.reset, s.ids).all()
    assert (s.positions[:, 0] >= 0).all() and (s.positions[:, 0] < 1000).all()
    ring = Highway(np.random.default_rng(0), road_length_m=1000, density_per_km=20)
    ring.start()
    assert ring.update(100_000_000).reset.size == 0   # on the ring nothing jumps


def test_reentered_vehicle_gets_uncorrelated_shadowing():
    import numpy as np
    from wilabv2xsim.channel import Channel, PathLoss
    pos = np.array([[0.0, 0.0], [100.0, 0.0], [200.0, 0.0]])
    d = np.abs(pos[:, None, 0] - pos[None, :, 0])
    ch = Channel(np.random.default_rng(1), PathLoss(), shadowing_std_db=3.0)
    ch.update(pos, d, 0.0)
    old = ch.shadowing_db.copy()
    moved = np.zeros((3, 3))
    moved[0, :] = moved[:, 0] = np.inf
    ch.update(pos, d, moved)
    assert np.isfinite(ch.shadowing_db).all()
    assert ch.shadowing_db[1, 2] == old[1, 2] and ch.shadowing_db[0, 1] != old[0, 1]
