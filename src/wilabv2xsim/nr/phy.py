"""NR sidelink physical layer: numerology, transport block size, subchannels per packet.

Ported from the MATLAB version (``MatFilesUtility5G``): ``RBtable_5G``, ``getMCS``,
``findTBS_5G``, ``fTBS_5G``, ``calculateSubchannelsAndSINR``. The TBS follows
3GPP TS 38.214 Sec. 8.1.3.2 (sidelink) and 5.1.3.2 (quantization); the SCI-2
overhead follows TS 38.212 Sec. 8.4.4, with the choices listed in
:class:`TbsOverhead`.

Variable packet sizes are handled by :meth:`SidelinkPhy.subchannels_for`: a
packet of B bits needs the smallest number of adjacent subchannels whose TBS
is at least B, and its SINR threshold is the one of that allocation.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import math

import numpy as np

# 3GPP TS 38.214 Table 5.1.3.1-1 (MCS index table 1, up to 64QAM): (Qm, R x 1024)
MCS_TABLE_64QAM = (
    (2, 120), (2, 157), (2, 193), (2, 251), (2, 308), (2, 379), (2, 449), (2, 526), (2, 602), (2, 679),
    (4, 340), (4, 378), (4, 434), (4, 490), (4, 553), (4, 616), (4, 658),
    (6, 438), (6, 466), (6, 517), (6, 567), (6, 616), (6, 666), (6, 719), (6, 772), (6, 822),
    (6, 873), (6, 910), (6, 948),
)

# 3GPP TS 38.214 Table 5.1.3.2-1: TBS for N_info <= 3824
TBS_TABLE = (
    24, 32, 40, 48, 56, 64, 72, 80, 88, 96, 104, 112, 120, 128, 136, 144, 152, 160, 168, 176, 184,
    192, 208, 224, 240, 256, 272, 288, 304, 320, 336, 352, 368, 384, 408, 432, 456, 480, 504, 528,
    552, 576, 608, 640, 672, 704, 736, 768, 808, 848, 888, 928, 984, 1032, 1064, 1128, 1160, 1192,
    1224, 1256, 1288, 1320, 1352, 1416, 1480, 1544, 1608, 1672, 1736, 1800, 1864, 1928, 2024, 2088,
    2152, 2216, 2280, 2408, 2472, 2536, 2600, 2664, 2728, 2792, 2856, 2976, 3104, 3240, 3368, 3496,
    3624, 3752, 3824,
)

# 3GPP TS 38.101-1 Table 5.3.2-1: PRBs per channel bandwidth (MHz) and SCS (kHz)
_BANDWIDTHS_MHZ = (5, 10, 15, 20, 25, 30, 40, 50, 60, 70, 80, 90, 100)
_PRB_TABLE = {
    15: (25, 52, 79, 106, 133, 160, 216, 270, 0, 0, 0, 0, 0),
    30: (11, 24, 38, 51, 65, 78, 106, 133, 162, 189, 217, 245, 273),
    60: (0, 11, 18, 24, 31, 38, 51, 65, 79, 93, 107, 121, 135),
}


MAX_SINR_EXPONENT = 1000
"""Largest eta / alpha of the SINR threshold 2^(eta / alpha) - 1: a double holds up to 2^1024, and
2^1000 is already a threshold of 3010 dB."""


def prbs_per_channel(bandwidth_mhz: float, scs_khz: int) -> int:
    """Number of PRBs in a channel (TS 38.101-1)."""
    try:
        n = _PRB_TABLE[scs_khz][_BANDWIDTHS_MHZ.index(bandwidth_mhz)]
    except (KeyError, ValueError):
        raise ValueError(f"no PRB value for {bandwidth_mhz} MHz at {scs_khz} kHz") from None
    if n == 0:
        raise ValueError(f"{bandwidth_mhz} MHz is not defined at {scs_khz} kHz")
    return n


def mcs(index: int) -> tuple[int, float]:
    """Modulation order Qm and code rate R of an MCS index (table 1, 64QAM)."""
    if not 0 <= index < len(MCS_TABLE_64QAM):
        raise ValueError(f"MCS index must be in 0..{len(MCS_TABLE_64QAM) - 1}")
    qm, r1024 = MCS_TABLE_64QAM[index]
    return qm, r1024 / 1024


def tbs_from_ninfo(n_info: float, code_rate: float) -> int:
    """TS 38.214 Sec. 5.1.3.2, steps 3 and 4: quantize N_info to a TBS."""
    if n_info <= 3824:
        n = max(3, math.floor(math.log2(n_info)) - 6)
        n_info_q = max(24, 2**n * math.floor(n_info / 2**n))
        return next(t for t in TBS_TABLE if t >= n_info_q)
    n = math.floor(math.log2(n_info - 24)) - 5
    # round() with ties to the larger integer, as the specification requires
    n_info_q = max(3840, 2**n * math.floor((n_info - 24) / 2**n + 0.5))
    if code_rate <= 0.25:
        c = math.ceil((n_info_q + 24) / 3816)
        return 8 * c * math.ceil((n_info_q + 24) / (8 * c)) - 24
    if n_info_q > 8424:
        c = math.ceil((n_info_q + 24) / 8424)
        return 8 * c * math.ceil((n_info_q + 24) / (8 * c)) - 24
    return 8 * math.ceil((n_info_q + 24) / 8) - 24


# N_RE^DMRS per PRB for each sl-PSSCH-DMRS-TimePatternList, TS 38.214 Table 8.1.3.2-1
DMRS_RES_PER_PRB = {(2,): 12, (3,): 18, (4,): 24, (2, 3): 15, (2, 4): 18, (3, 4): 21, (2, 3, 4): 18}


@dataclass(frozen=True)
class TbsOverhead:
    """Overheads entering the sidelink TBS (TS 38.214 Sec. 8.1.3.2).

    The second-stage SCI is mapped with QPSK (TS 38.211 Sec. 8.3.1.2); its
    number of resource elements follows TS 38.212 Sec. 8.4.4.
    Choices within the specification: no PSFCH symbols (``psfch_symbols =
    0``, no feedback is configured) and no PT-RS. The second-stage SCI has
    the 35 bits of SCI format 2-A, the only format that signals a broadcast
    (TS 38.212 Sec. 8.4.1.1, cast type 00); the 48 bits of format 2-B, used
    before and in the MATLAB code, belong to zone-based groupcast
    (Sec. 8.4.1.2). The padding gamma of TS 38.212 Sec. 8.4.4 (the vacant REs of the
    last resource block of the SCI-2, at most 11) is taken as 0, as TS 38.214
    Sec. 8.1.3.2 prescribes for the TBS ("with the assumption of gamma = 0");
    ``findTBS_5G`` of the MATLAB version does the same.

    The PSSCH DMRS: TS 38.214 Table 8.1.3.2-1 gives N_RE^DMRS for the list of
    patterns of the pool (sl-PSSCH-DMRS-TimePatternList), not for the pattern
    of one transmission, which the SCI indicates and which has 12, 18 or 24
    REs per PRB. The model takes the value of the list for every transmission,
    for the TBS and for the SINR threshold. The defaults are those of EN 303 798
    V2.1.1, Table A.2.1: patterns {2, 3, 4}, 18 REs (row 19); a PSCCH of 3
    symbols (row 15) and 10 PRBs (row 16: 10 at 20 MHz, 12 at 10 MHz);
    sl-Scaling f1 (row 21), a bound that no allocation of the model reaches.
    """

    sidelink_symbols: int = 14          # sl-LengthSymbols
    psfch_symbols: int = 0              # N_symb^PSFCH
    overhead_per_prb: int = 0           # sl-X-Overhead
    sl_pssch_dmrs_time_pattern_list: tuple[int, ...] = (2, 3, 4)   # DMRS symbols per slot allowed in the pool
    sl_time_resource_pscch: int = 3     # PSCCH symbols, 2 or 3
    sl_freq_resource_pscch: int = 10    # PSCCH PRBs, 10, 12, 15, 20 or 25
    sci2_payload_bits: int = 35         # O_SCI2: SCI format 2-A, broadcast (2-B has 48 bits)
    sci2_crc_bits: int = 24             # L_SCI2
    sci2_beta_offset: float = 1.125
    sl_scaling: float = 1.0             # alpha of TS 38.212 Sec. 8.4.4, sl-Scaling of TS 38.331: 0.5, 0.65, 0.8 or 1

    def __post_init__(self):
        if tuple(sorted(set(self.sl_pssch_dmrs_time_pattern_list))) not in DMRS_RES_PER_PRB:
            raise ValueError("sl_pssch_dmrs_time_pattern_list must be a non-empty set of 2, 3 and 4")
        if self.sl_time_resource_pscch not in (2, 3):
            raise ValueError("sl_time_resource_pscch must be 2 or 3")
        if self.sl_freq_resource_pscch not in (10, 12, 15, 20, 25):
            raise ValueError("sl_freq_resource_pscch must be one of 10, 12, 15, 20, 25")
        if self.sl_scaling not in (0.5, 0.65, 0.8, 1.0):
            raise ValueError("sl_scaling must be one of 0.5, 0.65, 0.8, 1")

    @property
    def dmrs_res_per_prb(self) -> int:
        """N_RE^DMRS of TS 38.214 Table 8.1.3.2-1 for the list of DMRS patterns."""
        return DMRS_RES_PER_PRB[tuple(sorted(set(self.sl_pssch_dmrs_time_pattern_list)))]


def sidelink_tbs(n_prb: int, mcs_index: int, oh: TbsOverhead = TbsOverhead()) -> tuple[int, int]:
    """TBS (bits) and number of PSSCH data REs for ``n_prb`` PRBs (one layer)."""
    qm, r = mcs(mcs_index)
    shared_symbols = oh.sidelink_symbols - 2            # minus AGC and guard symbols
    re_per_prb = 12 * (shared_symbols - oh.psfch_symbols) - oh.overhead_per_prb - oh.dmrs_res_per_prb
    re_pssch = re_per_prb * n_prb
    re_sci1 = oh.sl_time_resource_pscch * oh.sl_freq_resource_pscch * 12   # PSCCH and its DMRS
    qm_sci2 = 2                                         # SCI-2 is QPSK, TS 38.211 Sec. 8.3.1.2
    # TS 38.212 Sec. 8.4.4: the alpha bound sums M_sc^PSSCH(l) - M_sc^PSCCH(l) over the
    # N_symb^sh - N_symb^PSFCH PSSCH symbols, the scheduled subcarriers minus those of the
    # PSCCH and its DMRS; the PSSCH DMRS and sl-X-Overhead are not subtracted.
    sci2_bound_res = 12 * n_prb * (shared_symbols - oh.psfch_symbols) - re_sci1
    q_sci2 = min(math.ceil((oh.sci2_payload_bits + oh.sci2_crc_bits) * oh.sci2_beta_offset / (qm_sci2 * r)),
                 math.ceil(oh.sl_scaling * sci2_bound_res))
    n_re = re_pssch - re_sci1 - q_sci2
    return tbs_from_ninfo(n_re * qm * r, r), n_re


@dataclass(frozen=True)
class SidelinkPhy:
    """Numerology and resource grid of one NR sidelink resource pool.

    The pool is ``n_subchannels`` subchannels of ``sl_subchannel_size`` PRBs,
    as many as fit in the channel (as EN 303 798 row 65); the PRBs left over
    are unused, as TS 38.331 prescribes (sl-RB-Number: "The remaining RB
    cannot be used") and as in the MATLAB version.
    """

    bandwidth_mhz: float = 20.0
    scs_khz: int = 30
    sl_subchannel_size: int = 10
    mcs_index: int = 11
    overhead: TbsOverhead = TbsOverhead()
    implementation_loss: float = 0.4   # alpha of the modified Shannon bound (WiLab ``alfa``)

    @property
    def numerology(self) -> int:
        return {15: 0, 30: 1, 60: 2, 120: 3}[self.scs_khz]

    @property
    def slot_duration_s(self) -> float:
        return 1e-3 / 2**self.numerology

    @property
    def slot_duration_ns(self) -> int:
        return 1_000_000 // 2**self.numerology

    @property
    def n_prb(self) -> int:
        return prbs_per_channel(self.bandwidth_mhz, self.scs_khz)

    @property
    def n_subchannels(self) -> int:
        return self.n_prb // self.sl_subchannel_size

    @property
    def prb_bandwidth_hz(self) -> float:
        return 12 * self.scs_khz * 1e3

    @cached_property
    def tbs_per_allocation(self) -> np.ndarray:
        """TBS in bits for 1..n_subchannels adjacent subchannels."""
        return np.array([sidelink_tbs(k * self.sl_subchannel_size, self.mcs_index, self.overhead)[0]
                         for k in range(1, self.n_subchannels + 1)])

    @cached_property
    def sinr_threshold_db_per_allocation(self) -> np.ndarray:
        """SINR threshold for 1..n_subchannels subchannels (WiLab modified Shannon bound).

        The spectral efficiency of the allocation is computed on the whole
        12 x 14 grid of the slot, eta = 12 * 14 * Qm * CR / (T_slot * B_PRB),
        with CR = TBS / (N_RE Qm), and the threshold is 2^(eta / alpha) - 1.
        ``ValueError`` if alpha is so small that eta / alpha is above
        :data:`MAX_SINR_EXPONENT`; ``check_config`` reports it before the run.
        """
        qm, _ = mcs(self.mcs_index)
        out = []
        for k in range(1, self.n_subchannels + 1):
            tbs, n_re = sidelink_tbs(k * self.sl_subchannel_size, self.mcs_index, self.overhead)
            cr = tbs / (n_re * qm)
            eta = 12 * 14 * qm * cr / (self.slot_duration_s * self.prb_bandwidth_hz)
            if eta / self.implementation_loss > MAX_SINR_EXPONENT:
                raise ValueError(
                    f"implementation_loss = {self.implementation_loss:g} is too small at MCS {self.mcs_index}: "
                    f"with a spectral efficiency of {eta:.2f} bit/s/Hz ({k} subchannel(s)) the SINR threshold "
                    f"2^(eta/alpha) - 1 is 2^{eta / self.implementation_loss:.0f}, above 2^{MAX_SINR_EXPONENT}")
            out.append(10 * math.log10(2 ** (eta / self.implementation_loss) - 1))
        return np.array(out)

    def subchannels_for(self, packet_bits: int) -> int:
        """Smallest number of adjacent subchannels whose TBS carries the packet."""
        idx = int(np.searchsorted(self.tbs_per_allocation, packet_bits, side="left"))
        if idx >= self.n_subchannels:
            raise ValueError(f"a packet of {packet_bits} bits does not fit in "
                             f"{self.n_subchannels} subchannels at MCS {self.mcs_index}")
        return idx + 1

    def sinr_threshold_db(self, n_subchannels: int) -> float:
        return float(self.sinr_threshold_db_per_allocation[n_subchannels - 1])
