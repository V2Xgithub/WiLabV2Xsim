"""Configuration of a run: one declarative file, with defaults for everything.

Precedence: built-in defaults < YAML file < overrides.
Overrides use dotted paths, on the command line (``--set technology.mcs=12``)
or from Python (``overrides={"technology.mcs": 12}``).

Every field has a default, a type, a range when meaningful, and a
description: this module *is* the reference of the parameters. Unknown keys
are errors (with their full path), so a typo never goes unnoticed. Sections
with variants (``technology.type``, ``traffic.interval.type``, ...) only
accept the fields of the chosen variant.
"""

from __future__ import annotations

import copy
from fractions import Fraction
import math
from pathlib import Path
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator
from pydantic_core import PydanticCustomError
import yaml

SCHEMA_VERSION = 1

# Fixed sets of values of TS 38.331 (Release 16) for the NR parameters; another value is an error
SL_PROB_RESOURCE_KEEP = (0.0, 0.2, 0.4, 0.6, 0.8)            # sl-ProbResourceKeep
SL_RESOURCE_RESERVE_PERIOD_MS = ((0.0,) + tuple(float(p) for p in range(1, 100))   # sl-ResourceReservePeriod1
                                 + tuple(float(p) for p in range(100, 1001, 100)))  # and 2, in ms
# the periods of the resource pool of EN 303 798 V2.1.1 (Table A.2.1, rows 49-51, sl-ResourceReservePeriodList)
SL_POOL_PERIODS_MS = (0.0, 50.0) + tuple(float(p) for p in range(100, 1001, 100))
T2_MIN_MS = 20.0                                              # sl-SelectionWindow n20 (EN 303 798 row 47)


def _not_in_set(what: str):
    """The error of a value outside a fixed set: ``literal_error``, so the diagnostic is ``CFG_ENUM``."""
    return PydanticCustomError("literal_error", "Input should be {expected}", {"expected": what})


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)


# ------------------------------------------------------------------ simulation

class SimulationCfg(_Model):
    duration_s: float = Field(10.0, gt=0, description="Simulated time")
    warmup_s: float = Field(1.0, ge=0, description="Packets generated before this time are left out of the "
                            "PRR, PAoI and delay; the other counters of the summary include them")
    seed: int = Field(1, ge=0, lt=2**63, description="Seed of all random streams")
    position_update_s: float = Field(0.1, gt=0, description="Period of mobility and channel updates")
    output_dir: str = Field("results", description="Folder where run folders are created")
    run_id: str | None = Field(None, description="Name of the run folder, without path separators (default: "
                               "start time, seed and configuration digest, with a suffix if the name is taken)")

    @field_validator("run_id")
    @classmethod
    def _plain_folder_name(cls, v):
        if v is not None and (v in ("", ".", "..") or "/" in v or "\\" in v):
            raise ValueError("must be a folder name, without path separators")
        return v


# -------------------------------------------------------------------- scenario

class HighwayCfg(_Model):
    type: Literal["highway"] = "highway"
    road_length_m: float = Field(2000.0, gt=0, description="Length of the road")
    lanes_per_direction: int = Field(3, ge=1, description="Lanes in each of the two directions")
    lane_width_m: float = Field(4.0, gt=0, description="Distance between the centres of adjacent lanes")
    density_per_km: float = Field(100.0, gt=0, description="Vehicles per km over all lanes; the number of "
                                  "vehicles is density x length, rounded")
    speed_kmh: float = Field(70.0, ge=0, description="Mean speed; each vehicle keeps its own constant speed")
    speed_std_kmh: float = Field(7.0, ge=0, description="Standard deviation of the speed across vehicles "
                                 "(Gaussian, absolute value)")
    wrap_around: bool = Field(True, description="Ring road: distances and blockage are measured along the "
                              "ring. Vehicles re-enter at the other end in both cases; without the ring the "
                              "re-entered vehicle gets new, uncorrelated shadowing")


class FixedCfg(_Model):
    type: Literal["fixed"] = "fixed"
    n_nodes: int = Field(20, ge=1, description="Number of nodes (with positions: their number)")
    spacing_m: float = Field(0.0, ge=0, description="Nodes on a line at this spacing (0: all co-located)")
    positions: list[tuple[float, float]] | None = Field(None, min_length=1,
                                                        description="Explicit positions (x, y) in m")
    _n_nodes_given: int | None = PrivateAttr(None)   # an n_nodes that disagreed with the positions

    @model_validator(mode="after")
    def _n_nodes_from_positions(self):
        # the positions decide, and the saved configuration says how many nodes ran
        if self.positions is not None and self.n_nodes != len(self.positions):
            if "n_nodes" in self.model_fields_set:
                self._n_nodes_given = self.n_nodes
            self.__dict__["n_nodes"] = len(self.positions)   # not through validate_assignment
        return self


class TraceCfg(_Model):
    type: Literal["trace"] = "trace"
    file: str = Field(description="Mobility trace: the FCD output of SUMO (sumo --fcd-output, XML, also .gz) "
                      "or a table of rows time, vehicle id, x, y as the MATLAB version reads; a relative path "
                      "is taken from the working directory")
    format: Literal["auto", "sumo_fcd", "table"] = Field("auto", description="auto: SUMO FCD if the file is "
                                                         "XML, a table otherwise")
    start_s: float | None = Field(None, description="Trace time at which the run starts; null: the first step "
                                  "of the trace")
    area_m: tuple[float, float, float, float] | None = Field(
        None, description="x min, y min, x max, y max: only the records inside this area are kept, so a "
        "vehicle that leaves it leaves the run (XminTrace ... YmaxTrace in the MATLAB version); null: all")

    @field_validator("area_m")
    @classmethod
    def _area_ordered(cls, v):
        if v is not None and (v[0] >= v[2] or v[1] >= v[3]):
            raise ValueError("must be x min, y min, x max, y max, with min < max")
        return v


ScenarioCfg = Annotated[Union[HighwayCfg, FixedCfg, TraceCfg], Field(discriminator="type")]


# --------------------------------------------------------------------- traffic

class PeriodicCfg(_Model):
    type: Literal["periodic"] = "periodic"
    period_s: float = Field(0.1, gt=0, description="Generation period of every node (each node has its own "
                            "offset, see traffic.start_window_s)")


class AperiodicCfg(_Model):
    type: Literal["aperiodic"] = "aperiodic"
    min_interval_s: float = Field(0.05, ge=0, description="Constant part of the inter-arrival time")
    mean_extra_s: float = Field(0.05, gt=0, description="Mean of the exponential part")


class FixedSizeCfg(_Model):
    type: Literal["fixed"] = "fixed"
    bytes: int = Field(300, gt=0, description="Size of every packet")


class UniformStepsSizeCfg(_Model):
    type: Literal["uniform_steps"] = "uniform_steps"
    min_bytes: int = Field(200, gt=0, description="Smallest size")
    max_bytes: int = Field(2000, gt=0, description="Largest size, reached if max - min is a multiple of the step")
    step_bytes: int = Field(200, gt=0, description="Step between sizes; every size is equally likely")


class ChoiceSizeCfg(_Model):
    type: Literal["choice"] = "choice"
    values: list[Annotated[int, Field(gt=0)]] = Field([190, 300], min_length=1, description="Possible sizes")
    probabilities: list[float] = Field([0.8, 0.2], description="Probability of each size: one per value, "
                                       "summing to 1")


class TrafficCfg(_Model):
    interval: Annotated[Union[PeriodicCfg, AperiodicCfg], Field(discriminator="type")] = PeriodicCfg()
    size: Annotated[Union[FixedSizeCfg, UniformStepsSizeCfg, ChoiceSizeCfg],
                    Field(discriminator="type", description="Packet size at the MAC: it enters the transport "
                          "block as it is, so it includes the layer-2 headers (SDAP, PDCP and RLC of EN 303 798 "
                          "Table A.2.1, rows 92, 106 and 108, are not modelled)")] = FixedSizeCfg()
    delay_budget_s: float = Field(0.1, gt=0, description="Packet delay budget: a packet must be received "
                                  "within it (NR: no transmission ends after generation + budget)")
    start_window_s: float = Field(1.0, gt=0, description="The first packet of each node is generated at a uniform "
                                  "time in [0, start_window_s) (MATLAB version: 1 s); in the first window the load is lower")


# --------------------------------------------------------------------- channel

class PathLossCfg(_Model):
    model: Literal["3gpp_highway", "single_slope", "winner_b1", "constant"] = Field(
        "3gpp_highway", description="3gpp_highway (TR 37.885 Table 6.2.1-1, highway LOS), single_slope "
        "(L0 + 10 beta log10 d), winner_b1 (WINNER+ B1 LOS), constant (validation)")
    carrier_ghz: float = Field(5.9, gt=0, description="Carrier frequency (3gpp_highway and winner_b1); 5.9 GHz "
                               "is in the band n47, 5855 to 5925 MHz, of EN 303 798 clause 4.2")
    l0_db: float | None = Field(None, description="Loss at 1 m, for 3gpp_highway (before the 20 log10 f term) "
                                "and single_slope; null: the model's value, 32.4 dB for 3gpp_highway and 47.86 dB "
                                "for single_slope. Not used by winner_b1 and constant")
    beta: float | None = Field(None, gt=0, description="Path-loss exponent, for 3gpp_highway and single_slope; "
                               "null: the model's value, 2.0 for 3gpp_highway and 2.2 for single_slope. Not used "
                               "by winner_b1 and constant")
    antenna_height_m: float = Field(1.5, gt=1.0, description="winner_b1 only")
    loss_db: float = Field(80.0, description="constant model only")


class ChannelCfg(_Model):
    path_loss: PathLossCfg = PathLossCfg()
    shadowing_std_db: float = Field(3.0, ge=0, description="Standard deviation of the log-normal shadowing "
                                    "(0: off)")
    decorrelation_m: float = Field(25.0, gt=0, description="Decorrelation distance of the shadowing "
                                   "(Gudmundson model)")
    nlosv_db_per_vehicle: float | None = Field(None, description="Loss per vehicle obstructing the link "
                                               "(6.9 dB in the MATLAB version); null: no blockage")
    rayleigh_fading: bool = Field(False, description="Independent Rayleigh fading per transmission and receiver")


# ------------------------------------------------------------------ technology

class RadioCfg(_Model):
    tx_power_dbm: float = Field(23.0, description="Transmit power (NR: see power_mode)")
    tx_gain_db: float = Field(3.0, description="Antenna gain of the transmitter. Default 3 dB, Gt_dB of the "
                              "MATLAB version, not from a standard")
    rx_gain_db: float = Field(3.0, description="Antenna gain of the receiver. Default 3 dB, Gr_dB of the MATLAB "
                              "version, not from a standard")
    noise_figure_db: float = Field(9.0, description="Noise figure of the receiver. Default 9 dB, F_dB of the "
                                   "MATLAB version, not from a standard")


class NrSidelinkCfg(RadioCfg):
    """NR sidelink, Mode 2. Defaults come from the preconfiguration of ETSI EN 303 798 V2.1.1 (2024-08),
    Table A.2.1, where it gives the value; the description of each parameter cites its row ("M":
    mandatory, "R": recommended) or says what the value is based on."""

    type: Literal["nr_sidelink"] = "nr_sidelink"
    scheduling: Literal["sb_ds", "sb_sps"] = Field("sb_sps", description="SB-DS (dynamic) or SB-SPS (semi-persistent)")
    tx_power_dbm: float = Field(23.0, ge=-30, le=33, description="Transmit power, -30 to 33 dBm, the range of "
                                "sl-MaxTransPower (TS 38.331); see power_mode. Default 23 dBm, the maximum of "
                                "EN 303 798 (sl-MaxTransPower, row 69, R): with no power control configured "
                                "(rows 72 and 73), a node transmits at its maximum (TS 38.213 Sec. 16.2.1)")
    bandwidth_mhz: float = Field(20.0, description="Channel bandwidth: 5, 10, 15, 20, 25, 30, 40, 50, 60, 70, "
                                 "80, 90 or 100 MHz (not above 50 MHz at 15 kHz, not 5 MHz at 60 kHz); with "
                                 "scs_khz it gives the number of PRBs (TS 38.101-1 Table 5.3.2-1; 20 MHz at "
                                 "30 kHz: 51). Default 20 MHz, whose 50 PRBs form the pool of EN 303 798 "
                                 "(rows 3 and 65, M)")
    scs_khz: Literal[15, 30, 60] = Field(30, description="Subcarrier spacing: slots of 1, 0.5 or 0.25 ms. "
                                         "Default 30 kHz (EN 303 798 row 2, M)")
    sl_subchannel_size: Literal[10, 12, 15, 20, 25, 50, 75, 100] | None = Field(
        None, description="PRBs per subchannel (sl-SubchannelSize); PRBs left over by the division are unused, "
        "as TS 38.331 prescribes (sl-RB-Number). Default (null): 12 at 10 MHz with 30 kHz, 10 otherwise. "
        "EN 303 798 gives 2 subchannels of 12 PRBs at 10 MHz and 5 of 10 at 20 MHz (rows 31 and 33, M); "
        "other channels keep 10, not from the standard. The value used is written to config.yaml")
    sl_freq_resource_pscch: Literal[10, 12, 15, 20, 25] | None = Field(
        None, description="PRBs of the PSCCH, which carries the first-stage SCI (sl-FreqResourcePSCCH), within "
        "the first subchannel of the allocation: it enters the overhead of the transport block. Default "
        "(null): 12 at 10 MHz with 30 kHz if the subchannel has at least 12 PRBs, 10 otherwise. EN 303 798 "
        "gives 12 at 10 MHz and 10 at 20 MHz, within the subchannel (row 16, M); with a subchannel of 10 PRBs "
        "only 10 fits, and other channels keep 10, not from the standard. The value used is written to "
        "config.yaml. Larger than the subchannel: an error")
    sl_pssch_dmrs_time_pattern_list: list[Literal[2, 3, 4]] = Field(
        [2, 3, 4], description="Numbers of PSSCH DMRS symbols per slot allowed in the pool "
        "(sl-PSSCH-DMRS-TimePatternList): a non-empty set of 2, 3 and 4, written in increasing order. The "
        "transport block uses the DMRS resource elements per PRB that TS 38.214 Table 8.1.3.2-1 gives for "
        "the list (12, 15, 18, 21 or 24), and the SINR threshold assumes them in every transmission. Default "
        "[2, 3, 4], 18 per PRB (EN 303 798 row 19, M); [4] gives the 24 of the MATLAB version")
    mcs: int = Field(7, ge=0, le=28, description="MCS index of the 64QAM table of TS 38.214 (Table "
                     "5.1.3.1-1), the default one. EN 303 798 recommends MCS 0 to 31 (rows 135 and 136, R) and "
                     "makes the 256QAM table available (sl-Additional-MCS-Table, row 34, M), which is not "
                     "modelled; 7 is not from the standard")
    n_transmissions: int = Field(1, ge=1, le=3, description="1 + blind retransmissions, 1 to 3. EN 303 798 "
                                 "allows up to 32 transmissions of a packet (sl-MaxTxTransNumPSSCH, row 139 and "
                                 "Table A.2.3, R). Default 1, cv2xNumberOfReplicasMax of the MATLAB version")
    rri_ms: float | None = Field(None, description="SB-SPS reservation period: 0, 1 to 99, or 100 to 1000 ms in "
                                 "steps of 100 (sl-ResourceReservePeriod1 and 2, TS 38.331). The pool of "
                                 "EN 303 798 lists 0, 50 and 100 to 1000 ms (rows 49 to 51, M): another value "
                                 "runs, with a warning. Default: the generation period with periodic traffic "
                                 "(as the MATLAB version; an error if it is not an allowed value), otherwise "
                                 "100 ms. Unused by SB-DS, but checked with it too: a sweep that switches to "
                                 "SB-DS with a value outside the allowed ones stops with CFG_ENUM")
    sl_prob_resource_keep: float = Field(
        0.8, description="SB-SPS: probability of keeping the resources when the reselection counter runs out "
        "(TS 38.331 sl-ProbResourceKeep: 0, 0.2, 0.4, 0.6 or 0.8; used as in TS 38.321 Sec. 5.22.1.1). "
        "Default 0.8 (EN 303 798 row 141, R). 1, never reselecting when the counter runs out, is outside the "
        "standard and runs with a warning; the other triggers still apply, sl_reselect_after among them, so "
        "with aperiodic traffic never reselecting also needs sl_reselect_after: null")
    reselection_counter: tuple[Annotated[int, Field(ge=1)], Annotated[int, Field(ge=1)]] | None = Field(
        None, description="SB-SPS: smallest and largest value of the reselection counter, drawn uniformly "
        "between them and used as given; equal values give a constant counter. Default: the range of "
        "TS 38.321 Sec. 5.22.1.1 (5 to 15 with a reservation period of 100 ms or more, scaled up below)")
    sl_reselect_after: int | None = Field(
        3, ge=1, le=9, description="SB-SPS: sl-ReselectAfter of TS 38.331 (n1 to n9), the number of "
        "consecutive reservation periods in which no reserved resource is used (no packet to send) after "
        "which the node reselects (TS 38.321 Sec. 5.22.1.2). Default 3 (EN 303 798 row 142, R). null: absent, "
        "as TS 38.331 allows; the reservation then goes on at its first occasion in the window of the next "
        "packet, unless the node has not transmitted on it for a second")
    sl_reevaluation_enable: Literal["disabled", "new_selections", "not_signalled"] = Field(
        "disabled", description="Re-evaluation (TS 38.214 Sec. 8.1.4, TS 38.321 Sec. 5.22.1.2a): T3 slots "
        "before the SCI that first announces resources, the node runs the selection steps again and replaces "
        "the resources no longer available with random ones among those that are. new_selections: the "
        "resources of every new selection, as TS 38.321 requires. not_signalled: also the SB-SPS occasion "
        "used after occasions with nothing to send, which no SCI announced (left to the UE by NOTE 6); that "
        "occasion is then moved, unless step 5a undoes the exclusion, because the half-duplex step of "
        "TS 38.214 Sec. 8.1.4 (step 5) projects the node's own last transmission on the reservation onto it. "
        "true stands for new_selections, false for disabled. Not a field of TS 38.331: in the standard re-evaluation always "
        "applies, except the check that NOTE 6 leaves to the UE; disabled by default, as in the MATLAB version")
    t1_ms: float = Field(0.5, ge=0, description="Start of the selection window, n + T1 (TS 38.214 Sec. 8.1.4, "
                         "step 1), with n the slot in which the packet is generated; at least one slot, since slot "
                         "n has begun: 0 and one slot give the same window. TS 38.214 allows up to T_proc,1 (3, 5 "
                         "or 9 slots at 15, 30 or 60 kHz): a larger T1 runs, with a warning, and with re-evaluation "
                         "on, from T3 + 2 slots, the check of each resource cannot see it and moves it every time")
    t2_ms: float = Field(100.0, gt=0, description="End of the selection window, n + T2: the last slot that starts "
                         "by the generation instant plus T2. The window also ends at the delay budget; with "
                         "min(T2, budget) within the generation interval no packet is replaced. EN 303 798 fixes "
                         "only the minimum, T2min = 20 ms (sl-SelectionWindow n20, row 47, M): below it, with a "
                         "budget of at least 20 ms, a warning. 100 ms is the default delay budget")
    sl_sensing_window_ms: Literal[100, 1100] = Field(
        1100, description="Sensing window (sl-SensingWindow: 100 or 1100 ms): the SCIs decoded in this past "
        "window are used to exclude resources. Default 1100 ms (EN 303 798 row 46, M). To switch sensing off, "
        "set sl_thres_rsrp_dbm to .inf and half_duplex_exclusion to false")
    sl_thres_rsrp_dbm: float = Field(
        -94.0, allow_inf_nan=True, description="Initial SL-RSRP threshold of the selection, per resource element "
        "(SL-Thres-RSRP of TS 38.331: index n is -128 + (n - 1) x 2 dBm, so -128 to 0 dBm in steps of 2, with "
        "-.inf for index 0 and .inf for index 66; set per pair of priorities in sl-Thres-RSRP-List, here one "
        "value for all). Default -94 dBm, index 18 (EN 303 798 row 43, M). .inf: no sensed SCI excludes a "
        "resource; -.inf: every resource that a decoded SCI announces is excluded")
    sl_tx_percentage: Literal[20, 35, 50] = Field(
        20, description="X of TS 38.214 Sec. 8.1.4 (sl-TxPercentage: 20, 35 or 50 percent; set per priority in "
        "sl-TxPercentageList, here one value for all), in percent of all the candidates of the window: if the "
        "half-duplex exclusion leaves fewer, it is undone; while the SCI exclusion leaves fewer, the RSRP "
        "threshold is raised by 3 dB. Default 20 (EN 303 798 row 76, R)")
    half_duplex_exclusion: bool = Field(True, description="Exclude the slots a node could not sense while "
                                        "transmitting, projected by every allowed period")
    min_sci_sinr_db: float = Field(0.0, allow_inf_nan=True, le=100, description="SINR threshold of the SCI on "
                                   "the first subchannel (-inf: always decoded, except in half duplex). Default "
                                   "0 dB, minSCIsinr of the MATLAB version, not from a standard")
    pssch_combining: Literal["own", "located"] = Field(
        "own", description="Blind retransmissions combined at a receiver: those whose SCI it decoded (own, "
        "TS 38.214 Sec. 8.3), or also those announced by the decoded SCI of the previous one (located)")
    grow_policy: Literal["reselect"] = Field("reselect", description="SB-SPS, packet larger than the "
                                             "reservation: reselect")
    shrink_policy: Literal["pad", "reselect"] = Field("pad", description="SB-SPS, packet smaller than the "
                                                      "reservation: keep it (pad) or reselect")
    implementation_loss: float = Field(0.4, gt=0, le=1, description="alpha of the modified Shannon formula: "
                                       "the SINR threshold of an allocation is 2^(eta / alpha) - 1, with eta "
                                       "its spectral efficiency (1: the Shannon bound). Default 0.4, alfa of the "
                                       "MATLAB version, not from a standard")
    power_mode: Literal["fixed_total", "fixed_psd"] = Field(
        "fixed_total", description="fixed_total: tx_power over the allocation (FixedPdensity=false in the MATLAB version); "
        "fixed_psd: tx_power over the whole pool, scaled by the allocated share (FixedPdensity=true)")

    @field_validator("rri_ms")
    @classmethod
    def _rri_allowed(cls, v):
        if v is None:
            return v
        p = next((p for p in SL_RESOURCE_RESERVE_PERIOD_MS if math.isclose(v, p, abs_tol=1e-9)), None)
        if p is None:
            raise _not_in_set("0, 1 to 99, or 100 to 1000 in steps of 100 (TS 38.331 sl-ResourceReservePeriod)")
        return p

    @field_validator("sl_prob_resource_keep")
    @classmethod
    def _keep_allowed(cls, v):
        # a sweep may compute 0.6000000000000001: the value of the standard is stored
        p = next((p for p in SL_PROB_RESOURCE_KEEP + (1.0,) if math.isclose(v, p, abs_tol=1e-9)), None)
        if p is None:
            raise _not_in_set("0, 0.2, 0.4, 0.6 or 0.8 (TS 38.331 sl-ProbResourceKeep), or 1 (with a warning)")
        return p

    @field_validator("sl_thres_rsrp_dbm")
    @classmethod
    def _threshold_allowed(cls, v):
        if math.isinf(v):
            return v
        n = 1 if math.isnan(v) else round(v)
        if not math.isclose(v, n, abs_tol=1e-9) or n % 2 or not -128 <= n <= 0:
            raise _not_in_set("-.inf, -128 to 0 in steps of 2, or .inf (TS 38.331 SL-Thres-RSRP)")
        return float(n)

    @field_validator("sl_pssch_dmrs_time_pattern_list")
    @classmethod
    def _dmrs_set(cls, v):
        if not v or len(set(v)) != len(v):
            raise _not_in_set("a non-empty list of 2, 3 and 4 without repetitions "
                              "(TS 38.331 sl-PSSCH-DMRS-TimePatternList)")
        return sorted(v)

    @field_validator("reselection_counter")
    @classmethod
    def _counter_ordered(cls, v):
        if v is not None and v[0] > v[1]:
            raise ValueError(f"the smallest value ({v[0]}) is above the largest ({v[1]})")
        return v

    @field_validator("sl_reevaluation_enable", mode="before")
    @classmethod
    def _reevaluation_from_bool(cls, v):
        # YAML reads false, off and no as False, true, on and yes as True
        if isinstance(v, bool):
            return "new_selections" if v else "disabled"
        return v


class Ieee80211pCfg(RadioCfg):
    type: Literal["ieee80211p"] = "ieee80211p"
    mcs: int = Field(2, ge=0, le=7, description="0: BPSK 1/2 ... 7: 64QAM 3/4 (10 MHz)")
    cca_not_sync_dbm: float = Field(-65.0, description="Energy detection: received power above which the "
                                    "channel is busy without a decoded preamble (CCAthr11p_notsync in the MATLAB version; "
                                    "IEEE 802.11 at 10 MHz)")
    preamble_sensitivity_dbm: float = Field(-100.0, description="Preamble sensitivity: sets the SINR above "
                                            "which a preamble is decoded (sensitivity11p_dBm in the MATLAB version)")
    cw: int = Field(15, ge=1, description="Contention window (broadcast: no doubling)")
    aifsn: int = Field(6, ge=1, description="AIFS = SIFS + aifsn slots (32 + 6 x 13 us)")
    bandwidth_mhz: float = Field(10.0, description="Channel bandwidth; only 10 MHz is modelled")


TechnologyCfg = Annotated[Union[NrSidelinkCfg, Ieee80211pCfg], Field(discriminator="type")]


# --------------------------------------------------------------------- metrics

class MetricsCfg(_Model):
    max_distance_m: float = Field(1000.0, gt=0, description="Receivers beyond this are not counted")
    prr_bin_m: float = Field(10.0, gt=0, description="Width of the distance bins of the PRR")
    paoi_max_distance_m: float = Field(150.0, gt=0, description="PAoI peaks are recorded only at receivers "
                                       "within this distance; a reception farther away still renews the age")


class Config(_Model):
    schema_version: Literal[1] = SCHEMA_VERSION
    simulation: SimulationCfg = SimulationCfg()
    scenario: ScenarioCfg = HighwayCfg()
    traffic: TrafficCfg = TrafficCfg()
    channel: ChannelCfg = ChannelCfg()
    technology: TechnologyCfg = NrSidelinkCfg()
    metrics: MetricsCfg = MetricsCfg()


def _etsi_10mhz(tc: NrSidelinkCfg) -> bool:
    return tc.bandwidth_mhz == 10 and tc.scs_khz == 30


def effective_subchannel_size(tc: NrSidelinkCfg) -> int:
    """PRBs per subchannel: ``sl_subchannel_size``, or by default 12 at 10 MHz with 30 kHz and 10 otherwise
    (EN 303 798 Table A.2.1, rows 31 and 33, gives 12 at 10 MHz and 10 at 20 MHz; elsewhere 10 is not from
    the standard)."""
    if tc.sl_subchannel_size is not None:
        return tc.sl_subchannel_size
    return 12 if _etsi_10mhz(tc) else 10


def effective_freq_resource_pscch(tc: NrSidelinkCfg) -> int:
    """PRBs of the PSCCH: ``sl_freq_resource_pscch``, or by default 12 at 10 MHz with 30 kHz if the
    subchannel has at least 12 PRBs, and 10 otherwise (EN 303 798 Table A.2.1, row 16, gives 12 at 10 MHz
    and 10 at 20 MHz, within the subchannel; elsewhere 10 is not from the standard)."""
    if tc.sl_freq_resource_pscch is not None:
        return tc.sl_freq_resource_pscch
    return 12 if _etsi_10mhz(tc) and effective_subchannel_size(tc) >= 12 else 10


def nr_tbs_overhead(tc: NrSidelinkCfg):
    """The :class:`~wilabv2xsim.nr.phy.TbsOverhead` of a configuration: its DMRS patterns and PSCCH."""
    from .nr.phy import TbsOverhead
    return TbsOverhead(sl_pssch_dmrs_time_pattern_list=tuple(tc.sl_pssch_dmrs_time_pattern_list),
                       sl_freq_resource_pscch=effective_freq_resource_pscch(tc))


def effective_rri_ms(cfg: Config) -> float:
    """The SB-SPS reservation period of a run: ``technology.rri_ms``, or by default the generation period
    with periodic traffic (as WiLab), otherwise 100 ms."""
    tc = cfg.technology
    if tc.rri_ms is not None:
        return tc.rri_ms
    iv = cfg.traffic.interval
    return float(Fraction(str(iv.period_s)) * 1000) if iv.type == "periodic" else 100.0


# ----------------------------------------------------------------------- load

class ConfigFileError(ValueError):
    """A configuration file that exists but cannot be read as YAML sections."""

    def __init__(self, path, reason):
        self.path = Path(path)
        super().__init__(f"cannot read {path}: {reason}")


def _set_dotted(tree: dict, path: str, value: Any) -> None:
    keys = path.split(".")
    node = tree
    for k in keys[:-1]:
        node = node.setdefault(k, {})
        if not isinstance(node, dict):
            raise ValueError(f"cannot set {path}: {k} is not a section")
    node[keys[-1]] = value


def load_config(source: str | Path | dict | None = None,
                overrides: dict[str, Any] | list[str] | None = None) -> Config:
    """Build a :class:`Config` from a YAML file, a preset name, or a dict, plus overrides.

    ``overrides`` is a dict of dotted paths, or a list of ``"path=value"``
    strings whose values are parsed as YAML (so ``12``, ``0.5``, ``true`` and
    ``[1, 2]`` get their natural types).
    """
    if source is None:
        tree: dict = {}
    elif isinstance(source, dict):
        tree = copy.deepcopy(source)   # numpy scalars are fine: pydantic converts them
    else:
        path = Path(source)
        if not path.exists() and not path.suffix:
            path = Path(__file__).parent / "presets" / f"{source}.yaml"
        try:
            with open(path, encoding="utf-8") as f:
                tree = yaml.safe_load(f) or {}
        except FileNotFoundError:
            raise
        except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
            raise ConfigFileError(path, exc) from exc
        if not isinstance(tree, dict):
            raise ConfigFileError(path, "the top level is not a mapping of sections")
    if isinstance(overrides, list):
        parsed = {}
        for item in overrides:
            if "=" not in item:
                raise ValueError(f"override {item!r} must be path=value")
            k, v = item.split("=", 1)
            parsed[k.strip()] = yaml.safe_load(v)
        overrides = parsed
    for k, v in (overrides or {}).items():
        _set_dotted(tree, k, v)
    _default_variants(tree)
    return Config.model_validate(tree)


# sections with variants, and the variant used when ``type`` is not given
VARIANT_DEFAULTS = {("scenario",): "highway", ("traffic", "interval"): "periodic",
                    ("traffic", "size"): "fixed", ("technology",): "nr_sidelink"}


def _default_variants(tree: dict) -> None:
    """A section with variants given without ``type`` gets the default variant, as when it is omitted.

    So ``--set technology.mcs=12`` works on the default configuration, instead of failing for the
    missing tag.
    """
    for path, tag in VARIANT_DEFAULTS.items():
        node = tree
        for k in path:
            node = node.get(k) if isinstance(node, dict) else None
        if isinstance(node, dict) and "type" not in node:
            node["type"] = tag


def effective_path_loss(cfg: Config) -> dict:
    """The path-loss parameters of a run, with the model's own L0 and exponent where they are null."""
    from .channel import PATH_LOSS_DEFAULTS
    d = cfg.channel.path_loss.model_dump()
    l0, beta = PATH_LOSS_DEFAULTS.get(d["model"], (None, None))
    if d["l0_db"] is None:
        d["l0_db"] = l0
    if d["beta"] is None:
        d["beta"] = beta
    return d


def json_schema() -> dict:
    """JSON Schema (draft 2020-12) of a configuration: every parameter with its type, default,
    allowed range and description, for the tools and agents that write configurations.

    Paths are those of :func:`load_config` overrides; ``schema_version`` is the version of the
    configuration format, not of the simulator. ``wilabv2xsim schema`` prints it.
    """
    schema = Config.model_json_schema()
    schema["title"] = "WiLabV2Xsim configuration"
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", **schema}


def to_dict(cfg: Config) -> dict:
    """Effective configuration, as written to ``config.yaml`` in the run folder.

    Defaults that depend on other settings are written out (the SB-SPS RRI,
    the NR subchannel and PSCCH, the path-loss L0 and exponent of the model),
    so that the file says what ran.
    """
    d = cfg.model_dump(mode="json")
    tc = cfg.technology
    if tc.type == "nr_sidelink":
        d["technology"]["sl_subchannel_size"] = effective_subchannel_size(tc)
        d["technology"]["sl_freq_resource_pscch"] = effective_freq_resource_pscch(tc)
        if tc.scheduling == "sb_sps":
            d["technology"]["rri_ms"] = effective_rri_ms(cfg)
    d["channel"]["path_loss"] = effective_path_loss(cfg)
    return d
