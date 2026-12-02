"""IEEE 802.11p physical layer (10 MHz channel): frame duration and SINR threshold.

The frame follows the OFDM PHY of IEEE 802.11-2020 Clause 17 with 10 MHz channel
spacing: 8 us symbols, 32 us of preamble and 8 us of SIGNAL, 16 SERVICE bits before
the PSDU and 6 tail bits after it. The SINR threshold is not from the standard: it is
a modified Shannon bound, as in the MATLAB version.

Ported from the MATLAB version: ``packetDuration11p`` and ``autoSINRmin11p``. Both
depend on the packet size, which is what makes variable-size packets work in
802.11p: a larger packet lasts longer (more OFDM symbols) and, at the same
MCS, needs a slightly different SINR.
"""

from __future__ import annotations

import math

DATA_BITS_PER_SYMBOL = (24, 36, 48, 72, 96, 144, 192, 216)
"""N_DBPS for MCS 0..7 (BPSK 1/2 ... 64QAM 3/4) at 10 MHz."""

SYMBOL_S = 8e-6
PREAMBLE_S = 40e-6        # PLCP preamble (32 us) + SIGNAL field (8 us)
MAC_OVERHEAD_BITS = 22    # SERVICE (16) + tail (6) bits of the IEEE 802.11 OFDM PHY
AIFS_FOR_THRESHOLD_S = 110e-6
IMPLEMENTATION_LOSS = 0.37  # WiLab constants.IMPLEMENTLOSS_11P


def n_symbols(packet_bytes: int, mcs_index: int) -> int:
    return math.ceil((8 * packet_bytes + MAC_OVERHEAD_BITS) / DATA_BITS_PER_SYMBOL[mcs_index])


def frame_duration_s(packet_bytes: int, mcs_index: int) -> float:
    """Duration of a frame carrying ``packet_bytes`` bytes."""
    return PREAMBLE_S + n_symbols(packet_bytes, mcs_index) * SYMBOL_S


def frame_duration_ns(packet_bytes: int, mcs_index: int) -> int:
    return 40_000 + 8_000 * n_symbols(packet_bytes, mcs_index)


def sinr_threshold_db(packet_bytes: int, mcs_index: int, bandwidth_mhz: float = 10.0,
                      implementation_loss: float = IMPLEMENTATION_LOSS) -> float:
    """Minimum SINR from the modified Shannon bound (WiLab ``autoSINRmin11p``).

    The effective throughput includes preamble, data symbols and an AIFS of
    110 us; the threshold is 2^(eta / loss) - 1 with eta in bit/s/Hz. The
    data symbols are those of the frame, SERVICE and tail bits included, as
    in :func:`frame_duration_s` (the MATLAB code before 7.0 left those 22 bits out here).
    """
    if bandwidth_mhz != 10:
        raise ValueError("the automatic 802.11p threshold is defined for 10 MHz only")
    duration = PREAMBLE_S + AIFS_FOR_THRESHOLD_S + n_symbols(packet_bytes, mcs_index) * SYMBOL_S
    eta = 8 * packet_bytes / duration / (bandwidth_mhz * 1e6)
    return 10 * math.log10(2 ** (eta / implementation_loss) - 1)
