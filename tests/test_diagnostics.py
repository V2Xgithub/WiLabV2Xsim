"""Diagnostics: errors stop the run before it starts, warnings reach the caller and the results."""

import json
import warnings

import numpy as np
import pytest

from wilabv2xsim import traffic as traffic_module
from wilabv2xsim.cli import main
from wilabv2xsim.config import effective_rri_ms, load_config, to_dict
from wilabv2xsim.diagnostics import ConfigError, ConfigWarning, RunError, check_config
from wilabv2xsim.nr import sidelink
from wilabv2xsim.simulation import Simulation, run

SHORT = {"simulation.duration_s": 0.3, "simulation.warmup_s": 0.0, "traffic.start_window_s": 0.1,
         "scenario.density_per_km": 10}


def _cfg(overrides, base=None):
    return load_config(base, {**SHORT, **overrides})


@pytest.mark.parametrize("overrides, code", [
    ({"traffic.size": {"type": "choice", "values": [100, 200], "probabilities": [0.5, 0.6]}},
     "CFG_SIZE_CHOICE_PROBABILITIES"),
    ({"traffic.size": {"type": "choice", "values": [100, 200], "probabilities": [1.0]}}, "CFG_SIZE_CHOICE_LENGTHS"),
    ({"traffic.size": {"type": "uniform_steps", "min_bytes": 900, "max_bytes": 300}}, "CFG_SIZE_STEPS_EMPTY"),
    ({"traffic.size.bytes": 100_000}, "CFG_NR_PACKET_TOO_LARGE"),
    ({"technology.implementation_loss": 0.005, "technology.mcs": 28}, "CFG_NR_IMPLEMENTATION_LOSS_TOO_SMALL"),
    ({"technology.implementation_loss": 0.0009}, "CFG_NR_IMPLEMENTATION_LOSS_TOO_SMALL"),
    ({"traffic.delay_budget_s": 0.1000000001}, "CFG_TIME_NOT_WHOLE_NS"),
    ({"technology": {"type": "ieee80211p", "bandwidth_mhz": 20}}, "CFG_P11_BANDWIDTH"),
    ({"technology.scheduling": "sb_sps", "traffic.interval.period_s": 0.15}, "CFG_NR_PERIOD_NOT_RRI"),
    ({"technology.bandwidth_mhz": 10, "technology.sl_subchannel_size": 10,
      "technology.sl_freq_resource_pscch": 12}, "CFG_NR_PSCCH_ABOVE_SUBCHANNEL"),
])
def test_errors_stop_the_run_before_it_starts(overrides, code):
    cfg = _cfg(overrides)
    with pytest.raises(ConfigError) as exc:
        Simulation(cfg)
    assert code in {d.code for d in exc.value.diagnostics}


@pytest.mark.parametrize("mcs", [0, 7, 20, 28])
def test_an_accepted_implementation_loss_never_overflows(mcs):
    """``implementation_loss`` is accepted down to the value at which 2^(eta/alpha) stops fitting a number.

    The schema allows (0, 1], and a small value overflowed at the first reception (0.005 at MCS
    28, 0.0009 at MCS 7): now it is an error of the configuration. Just above the bound every
    threshold is a finite number, in dB and linear, and a run completes; just below it is the error.
    """
    from wilabv2xsim.nr.phy import MAX_SINR_EXPONENT, SidelinkPhy
    shannon = SidelinkPhy(mcs_index=mcs, implementation_loss=1.0).sinr_threshold_db_per_allocation
    eta = float(np.log2(10 ** (shannon.max() / 10) + 1))       # the largest spectral efficiency of the pool
    accepted = _cfg({"technology.mcs": mcs, "technology.implementation_loss": eta / (MAX_SINR_EXPONENT - 1),
                     "traffic.size.bytes": 100})
    assert not [d for d in check_config(accepted) if d.severity == "error"]
    r = Simulation(accepted).run()
    assert r.metrics.counters["transmissions"] > 0 and int(r.metrics.prr_rx.sum()) == 0   # 3000 dB: none received
    rejected = _cfg({"technology.mcs": mcs, "technology.implementation_loss": eta / (MAX_SINR_EXPONENT + 1),
                     "traffic.size.bytes": 100})
    assert "CFG_NR_IMPLEMENTATION_LOSS_TOO_SMALL" in {d.code for d in check_config(rejected) if d.severity == "error"}


def test_all_errors_are_listed_at_once():
    cfg = _cfg({"traffic.size": {"type": "uniform_steps", "min_bytes": 900, "max_bytes": 300},
                "traffic.delay_budget_s": 0.1000000001})
    with pytest.raises(ConfigError) as exc:
        Simulation(cfg)
    assert {"CFG_SIZE_STEPS_EMPTY", "CFG_TIME_NOT_WHOLE_NS"} <= {d.code for d in exc.value.diagnostics}


@pytest.mark.parametrize("overrides, code", [
    ({"technology.t2_ms": 200, "traffic.delay_budget_s": 0.2}, "CFG_NR_WINDOW_LONGER_THAN_INTERVAL"),
    ({"technology.t2_ms": 150, "traffic.interval.period_s": 0.1}, "CFG_NR_T2_CAPPED_BY_BUDGET"),
    ({"technology.t1_ms": 5, "technology.t2_ms": 2}, "CFG_NR_EMPTY_WINDOW"),
    ({"technology.t1_ms": 3}, "CFG_NR_T1_ABOVE_TPROC1"),
    ({"technology.t1_ms": 3.5, "technology.sl_reevaluation_enable": "new_selections"},
     "CFG_NR_REEVAL_WINDOW_AFTER_RESOURCE"),
    ({"technology.t2_ms": 1, "technology.n_transmissions": 3}, "CFG_NR_WINDOW_SHORTER_THAN_TRANSMISSIONS"),
    ({"technology.scheduling": "sb_sps", "technology.rri_ms": 20, "technology.t2_ms": 20,
      "traffic.interval.period_s": 0.02, "traffic.delay_budget_s": 0.02}, "CFG_NR_RRI_NOT_IN_POOL_LIST"),
    ({"technology.scheduling": "sb_sps", "technology.rri_ms": 50}, "CFG_NR_RRI_NOT_PERIOD"),
    ({"technology.scheduling": "sb_sps", "technology.rri_ms": 50}, "CFG_NR_RRI_SHORTER_THAN_WINDOW"),
    ({"technology.scheduling": "sb_sps", "technology.rri_ms": 0}, "CFG_NR_RRI_ZERO_SPS"),
    ({"technology.scheduling": "sb_sps", "technology.sl_prob_resource_keep": 1}, "CFG_NR_KEEP_NOT_3GPP"),
    ({"technology.scheduling": "sb_ds", "technology.sl_prob_resource_keep": 0.4}, "CFG_NR_KEEP_WITH_SBDS"),
    ({"technology.scheduling": "sb_sps", "technology.reselection_counter": [15, 15]}, "CFG_NR_COUNTER_NOT_3GPP"),
    ({"technology.scheduling": "sb_ds", "technology.reselection_counter": [5, 15]}, "CFG_NR_COUNTER_WITH_SBDS"),
    ({"technology.scheduling": "sb_ds", "technology.sl_reselect_after": 1}, "CFG_NR_RESELECT_AFTER_WITH_SBDS"),
    ({"technology.scheduling": "sb_ds", "technology.sl_reevaluation_enable": "not_signalled"},
     "CFG_NR_REEVAL_AFTER_SKIP_NO_EFFECT"),
    ({"technology.t2_ms": 99.7}, "CFG_NR_NOT_SLOT_MULTIPLE"),
    ({"technology.t2_ms": 10}, "CFG_NR_T2_BELOW_T2MIN"),
    ({"simulation.warmup_s": 0.3}, "CFG_WARMUP_COVERS_RUN"),
    ({"scenario": {"type": "fixed", "positions": [[0, 0]]}}, "CFG_TOO_FEW_NODES"),
    ({"scenario": {"type": "fixed", "n_nodes": 5, "positions": [[0, 0], [10, 0]]}}, "CFG_POSITIONS_N_NODES"),
    ({"technology": {"type": "ieee80211p"}, "traffic.size.bytes": 5000}, "CFG_P11_PSDU_TOO_LONG"),
])
def test_warnings_let_the_run_go_and_are_stored_with_the_results(overrides, code):
    with pytest.warns(ConfigWarning) as caught:
        r = Simulation(_cfg(overrides)).run()
    assert code in {w.message.diagnostic.code for w in caught if isinstance(w.message, ConfigWarning)}
    assert code in {d["code"] for d in r.summary()["diagnostics"]}


@pytest.mark.parametrize("scs, t1_ms, mode, above, window_after", [
    (30, 2.5, "new_selections", False, False),   # T1 = T_proc,1 = T3 = 5 slots: the largest of TS 38.214
    (30, 3.0, "new_selections", True, False),    # T3 + 1: outside the standard, the check still sees m
    (30, 3.5, "new_selections", True, True),     # T3 + 2: the window of the check begins after m
    (30, 3.5, "not_signalled", True, True),
    (30, 3.5, "disabled", True, False),
    (15, 3.0, "new_selections", False, False),
    (15, 4.0, "new_selections", True, False),
    (15, 5.0, "new_selections", True, True),
    (60, 2.25, "new_selections", False, False),
    (60, 2.5, "new_selections", True, False),
    (60, 2.75, "new_selections", True, True),    # T_proc,0 + T_proc,1, the largest T1 of WiLab
])
def test_t1_above_the_standard_is_a_warning_and_another_with_re_evaluation(scs, t1_ms, mode, above, window_after):
    """TS 38.214 Sec. 8.1.4: T1 <= T_proc,1 = T3. A larger T1 runs, with a warning. With re-evaluation, from
    T3 + 2 slots the check at m - T3 searches a window that begins after m: a second warning."""
    over = {"technology.scs_khz": scs, "technology.t1_ms": t1_ms, "technology.sl_reevaluation_enable": mode}
    if scs == 60:
        over["technology.bandwidth_mhz"] = 40
    codes = {d.code: d.severity for d in check_config(_cfg(over))}
    assert codes.get("CFG_NR_T1_ABOVE_TPROC1") == ("warning" if above else None)
    assert codes.get("CFG_NR_REEVAL_WINDOW_AFTER_RESOURCE") == ("warning" if window_after else None)


@pytest.mark.parametrize("scs", [15, 30, 60])
def test_the_default_t1_is_within_the_standard_at_every_spacing(scs):
    over = {"technology.scs_khz": scs, "technology.sl_reevaluation_enable": "not_signalled"}
    if scs == 60:
        over["technology.bandwidth_mhz"] = 40
    codes = {d.code for d in check_config(_cfg(over))}
    assert not codes & {"CFG_NR_T1_ABOVE_TPROC1", "CFG_NR_REEVAL_WINDOW_AFTER_RESOURCE"}


def test_a_clean_configuration_has_no_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        r = run(_cfg({}))
    assert [d for d in r.summary()["diagnostics"] if d["severity"] != "info"] == []


def test_the_window_rule_of_the_mac_decides_the_window_checks():
    # T2 equal to the interval (here with a longer budget) is fine: the MAC sees the next packet only
    # when the last slot of the window has ended; one slot more is not
    ok = {d.code for d in check_config(_cfg({"traffic.delay_budget_s": 0.2}))}
    assert "CFG_NR_WINDOW_LONGER_THAN_INTERVAL" not in ok
    late = {d.code for d in check_config(_cfg({"traffic.delay_budget_s": 0.2, "technology.t2_ms": 100.5}))}
    assert "CFG_NR_WINDOW_LONGER_THAN_INTERVAL" in late
    # T1 = T2: one slot, not empty; T2 below T1: empty
    assert "CFG_NR_EMPTY_WINDOW" not in {d.code for d in check_config(_cfg({"technology.t2_ms": 0.5}))}


def test_strict_mode_refuses_warnings_unless_accepted():
    cfg = _cfg({"technology.scheduling": "sb_ds", "technology.t2_ms": 200, "traffic.delay_budget_s": 0.2})
    with pytest.raises(ConfigError):
        Simulation(cfg, strict=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConfigWarning)
        r = run(cfg, strict=True, accept=["CFG_NR_WINDOW_LONGER_THAN_INTERVAL"])
    d = next(d for d in r.diagnostics if d["code"] == "CFG_NR_WINDOW_LONGER_THAN_INTERVAL")
    assert d["accepted"]


def test_run_time_diagnostics_report_what_the_run_did(tmp_path):
    # empty window: every selection fails, and no packet goes on air
    cfg = _cfg({"technology.t1_ms": 5, "technology.t2_ms": 2,
                "simulation.output_dir": str(tmp_path), "simulation.run_id": "x"})
    with pytest.warns(UserWarning):
        r = run(cfg, write=True)
    codes = {d["code"] for d in r.summary()["diagnostics"]}
    assert {"CFG_NR_EMPTY_WINDOW", "RUN_SELECTION_FAILURES", "RUN_PACKETS_NOT_SENT"} <= codes
    manifest = json.loads((tmp_path / "x" / "manifest.json").read_text())
    assert codes == {d["code"] for d in manifest["summary"]["diagnostics"]}
    assert manifest["status"] == "completed"


def test_every_packet_is_accounted_for():
    """generated = outcomes + packets left in the MAC, for both technologies (no RUN_CONSERVATION)."""
    for tech in ({"type": "nr_sidelink", "scheduling": "sb_sps"}, {"type": "nr_sidelink", "scheduling": "sb_ds"},
                 {"type": "ieee80211p"}):
        r = run(_cfg({"technology": tech, "simulation.duration_s": 1.0}))
        assert "RUN_CONSERVATION" not in {d["code"] for d in r.diagnostics}
        c = r.metrics.counters
        assert c["outcomes"] > 0 and c["generated"] >= c["outcomes"]


def test_80211p_drops_packets_at_the_delay_budget():
    """No reception after the budget, as in NR: a frame that cannot end in time is not sent.
    Before 19 November 2026, with 60 co-located nodes and 1 ms, 15.5% of receptions were late."""
    r = run(_cfg({"technology": {"type": "ieee80211p"}, "traffic.delay_budget_s": 0.001,
                  "simulation.duration_s": 1.0, "scenario": {"type": "fixed", "positions": [[0, 0]] * 60}}))
    codes = {d["code"] for d in r.diagnostics}
    assert "RUN_PACKETS_EXPIRED" in codes and "RUN_DELAY_ABOVE_BUDGET" not in codes
    assert "RUN_CONSERVATION" not in codes
    hist, bin_ms = r.metrics.delay_hist, r.metrics.delay_bin_ms
    assert hist[int(1.0 / bin_ms) + 1:].sum() == 0


def test_80211p_budget_shorter_than_a_frame_sends_nothing():
    r = run(_cfg({"technology": {"type": "ieee80211p"}, "traffic.delay_budget_s": 0.0002,
                  "scenario.density_per_km": 60, "simulation.duration_s": 1.0}))
    assert r.metrics.counters["transmissions"] == 0
    assert r.metrics.counters["expired_before_tx"] > 0


def test_numpy_values_and_overrides_without_type_load():
    assert load_config({"simulation": {"seed": np.int64(3)}}).simulation.seed == 3
    assert load_config(None, {"technology.mcs": 12}).technology.mcs == 12
    assert load_config(None, {"traffic.size.bytes": 700}).traffic.size.bytes == 700


def test_rri_follows_the_generation_period_by_default():
    cfg = load_config(None, {"technology.scheduling": "sb_sps", "traffic.interval.period_s": 0.05})
    assert cfg.technology.rri_ms is None and effective_rri_ms(cfg) == 50
    assert to_dict(cfg)["technology"]["rri_ms"] == 50                    # config.yaml says what ran
    assert load_config(None, {"technology.scheduling": "sb_sps", "technology.rri_ms": 100,
                              "traffic.interval.period_s": 0.05}).technology.rri_ms == 100
    # also after an assignment: the default is resolved where it is used
    cfg = load_config(None, {**SHORT, "technology.scheduling": "sb_ds", "traffic.interval.period_s": 0.05})
    cfg.technology.scheduling = "sb_sps"
    assert "CFG_NR_RRI_NOT_PERIOD" not in {d.code for d in check_config(cfg)}
    assert Simulation(cfg).tech.rri_slots == 100                       # 50 ms at 30 kHz


@pytest.mark.parametrize("path, value", [
    ("sl_prob_resource_keep", "0.5"), ("sl_prob_resource_keep", "1.2"),
    ("rri_ms", "150"), ("rri_ms", "33.3"), ("rri_ms", "-1"),
    ("sl_thres_rsrp_dbm", "-95"), ("sl_thres_rsrp_dbm", "2"), ("sl_thres_rsrp_dbm", "-130"),
    ("sl_thres_rsrp_dbm", ".nan"),
    ("sl_tx_percentage", "0.2"), ("sl_sensing_window_ms", "0.1"), ("sl_subchannel_size", "11"),
    ("sl_freq_resource_pscch", "11"), ("sl_pssch_dmrs_time_pattern_list", "[1]"),
    ("sl_pssch_dmrs_time_pattern_list", "[]"), ("sl_pssch_dmrs_time_pattern_list", "[2, 2]"),
])
def test_a_value_outside_a_fixed_set_of_the_standard_is_an_error(path, value, capsys):
    assert main(["check", "--set", f"technology.{path}={value}"]) == 2
    assert [e["code"] for e in json.loads(capsys.readouterr().out)["errors"]] == ["CFG_ENUM"]


@pytest.mark.parametrize("path, value, stored", [
    ("sl_prob_resource_keep", 3 * 0.2, 0.6), ("sl_prob_resource_keep", np.linspace(0, 0.8, 5)[3], 0.6),
    ("sl_prob_resource_keep", 1, 1.0), ("rri_ms", 20, 20.0), ("rri_ms", 300.0, 300.0),
    ("sl_thres_rsrp_dbm", np.inf, np.inf), ("sl_thres_rsrp_dbm", -np.inf, -np.inf), ("sl_thres_rsrp_dbm", 0, 0.0),
    ("sl_thres_rsrp_dbm", -128, -128.0), ("sl_pssch_dmrs_time_pattern_list", [4, 2], [2, 4]),
])
def test_values_of_the_standard_are_stored_as_the_standard_writes_them(path, value, stored):
    assert getattr(load_config(None, {f"technology.{path}": value}).technology, path) == stored


def test_the_defaults_of_the_subchannel_and_pscch_follow_the_band():
    def used(**over):
        t = to_dict(load_config(None, {f"technology.{k}": v for k, v in over.items()}))["technology"]
        return t["sl_subchannel_size"], t["sl_freq_resource_pscch"]
    assert used() == (10, 10)                                        # 20 MHz: 5 subchannels of 10
    assert used(bandwidth_mhz=10) == (12, 12)                        # 10 MHz at 30 kHz: 2 of 12
    assert used(bandwidth_mhz=10, scs_khz=15) == (10, 10)            # ETSI gives only 30 kHz
    assert used(bandwidth_mhz=10, sl_subchannel_size=10) == (10, 10)  # the PSCCH follows the subchannel
    assert used(bandwidth_mhz=10, sl_subchannel_size=15) == (15, 12)
    # a Config reloaded with another band keeps no value resolved for the first one
    again = load_config(load_config(None).model_dump(mode="json"), {"technology.bandwidth_mhz": 10})
    assert again.technology.sl_subchannel_size is None
    assert to_dict(again)["technology"]["sl_subchannel_size"] == 12


def test_sbds_does_not_warn_about_the_sbsps_defaults_even_from_its_saved_configuration():
    cfg = _cfg({"technology.scheduling": "sb_ds"})
    assert not {d.code for d in check_config(cfg)} & {"CFG_NR_KEEP_WITH_SBDS", "CFG_NR_RESELECT_AFTER_WITH_SBDS"}
    again = load_config(to_dict(cfg))                                # a config.yaml read back
    assert not {d.code for d in check_config(again)} & {"CFG_NR_KEEP_WITH_SBDS", "CFG_NR_RESELECT_AFTER_WITH_SBDS"}


def test_infinite_values_are_strings_in_the_manifest(tmp_path):
    r = run(None, {**SHORT, "technology.sl_thres_rsrp_dbm": float("inf"), "technology.half_duplex_exclusion": False,
                   "technology.min_sci_sinr_db": float("-inf"), "simulation.output_dir": str(tmp_path)}, write=True)
    text = (r.folder / "manifest.json").read_text()
    assert "Infinity" not in text and "NaN" not in text
    json.loads(text)
    assert load_config(r.folder / "config.yaml").technology.sl_thres_rsrp_dbm == np.inf


@pytest.mark.parametrize("value, ok", [(".nan", False), (".inf", False), ("1e6", False), ("-.inf", True)])
def test_sci_threshold_is_finite_or_minus_infinity(value, ok):
    from pydantic import ValidationError
    if ok:
        assert load_config(None, [f"technology.min_sci_sinr_db={value}"]).technology.min_sci_sinr_db == -np.inf
    else:
        with pytest.raises(ValidationError):
            load_config(None, [f"technology.min_sci_sinr_db={value}"])


def test_positions_decide_the_number_of_nodes():
    from pydantic import ValidationError
    cfg = load_config(None, {"scenario": {"type": "fixed", "positions": [[0, 0], [5, 0]]}})
    assert cfg.scenario.n_nodes == 2
    cfg.scenario.positions = [[0, 0], [5, 0], [10, 0]]
    assert cfg.scenario.n_nodes == 3
    for bad in (5, []):
        with pytest.raises(ValidationError):
            load_config(None, {"scenario": {"type": "fixed", "positions": bad}})


def test_choice_sizes_must_be_positive():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        load_config(None, {"traffic.size": {"type": "choice", "values": [0, 300], "probabilities": [0.5, 0.5]}})


def test_a_failed_consistency_check_is_loud(monkeypatch, tmp_path, capsys):
    """RUN_CONSERVATION: a RunError warning, the run folder marked inconsistent, CLI exit code 4."""
    monkeypatch.setattr(sidelink.NrSidelink, "pending", lambda self: 10**6)
    cfg = _cfg({"simulation.output_dir": str(tmp_path), "simulation.run_id": "x"})
    with pytest.warns(RunError):
        r = run(cfg, write=True)
    assert not r.ok
    assert json.loads((tmp_path / "x" / "manifest.json").read_text())["status"] == "inconsistent"
    overrides = sum((["--set", f"{k}={v}"] for k, v in SHORT.items()), [])
    assert main(["run", "nr_sbsps_highway", "--no-write", *overrides]) == 4


def test_packets_left_in_the_mac_are_accounted_for(monkeypatch):
    """A packet generated on the last tick (NR), and a frame on air with the next packet waiting (802.11p)."""
    end = 300_000_000
    monkeypatch.setattr(traffic_module.Traffic, "first_ns",
                        lambda self, rng, node: end if node == 0 else 10**12)
    s = Simulation(_cfg({"traffic.start_window_s": 0.3}))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = s.run()
    assert sum(u.incoming is not None for u in s.tech.ue) == 1
    assert "RUN_CONSERVATION" not in {d["code"] for d in r.diagnostics}
    assert r.metrics.counters["in_mac_at_end"] == s.tech.pending() >= 1
    monkeypatch.undo()
    s = Simulation(_cfg({"technology": {"type": "ieee80211p", "mcs": 0}, "traffic.size.bytes": 4000,
                         "traffic.interval.period_s": 0.002, "traffic.delay_budget_s": 0.05}))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = s.run()
    assert any(p is not None for p in s.tech.next_packet)
    assert "RUN_CONSERVATION" not in {d["code"] for d in r.diagnostics}
    assert r.metrics.counters["in_mac_at_end"] == s.tech.pending() >= 1


def test_cli_run_strict_and_accept(capsys):
    args = ["run", "nr_sbds_highway", "--no-write", "--set", "simulation.duration_s=0.2",
            "--set", "simulation.warmup_s=0", "--set", "traffic.start_window_s=0.1"]
    assert main(args + ["--strict", "--json"]) == 2
    out = json.loads(capsys.readouterr().out)
    assert not out["ok"] and [w["code"] for w in out["warnings"]] == ["CFG_NR_WINDOW_LONGER_THAN_INTERVAL"]
    assert main(args + ["--strict", "--accept", "CFG_NR_WINDOW_LONGER_THAN_INTERVAL",
                        "--accept", "RUN_PACKETS_NOT_SENT"]) == 0
    capsys.readouterr()
    assert main(args) == 0
    err = capsys.readouterr().err
    assert err.count("CFG_NR_WINDOW_LONGER_THAN_INTERVAL") == 1             # printed once


def test_cli_json_is_valid_without_nan(capsys):
    assert main(["run", "nr_sbsps_highway", "--no-write", "--json", "--set", "simulation.duration_s=0.3",
                 "--set", "simulation.warmup_s=0", "--set", "scenario.density_per_km=2",
                 "--set", "traffic.start_window_s=0.1"]) == 0
    json.loads(capsys.readouterr().out, parse_constant=lambda c: pytest.fail(f"non-standard JSON {c}"))


def test_unreadable_files_are_diagnosed_in_json(tmp_path, capsys):
    broken = tmp_path / "broken.yaml"
    broken.write_text("simulation: {duration_s: 1\n")
    listed = tmp_path / "list.yaml"
    listed.write_text("- 1\n- 2\n")
    for path in (broken, listed, tmp_path):
        assert main(["check", str(path), "--set", "simulation.seed=2"]) == 2
        assert json.loads(capsys.readouterr().out)["errors"][0]["code"] == "CFG_FILE_UNREADABLE"
    assert main(["check", "--set", "technology.mcs=[1"]) == 2
    assert json.loads(capsys.readouterr().out)["errors"][0]["code"] == "CFG_BAD_OVERRIDE"
    assert main(["check", "--set", "simulaton.seed=3"]) == 2
    assert json.loads(capsys.readouterr().out)["errors"][0]["did_you_mean"] == ["simulation"]


def test_check_command_prints_json_for_agents(capsys):
    assert main(["check", "--set", "technology.mcss=3"]) == 2
    out = json.loads(capsys.readouterr().out)
    err = out["errors"][0]
    assert not out["ok"] and err["code"] == "CFG_UNKNOWN_KEY" and err["paths"] == ["technology.mcss"]
    assert err["did_you_mean"] == ["technology.mcs"]
    assert main(["check", "ieee80211p_highway", "--set", "technology.rri_ms=50"]) == 2
    assert json.loads(capsys.readouterr().out)["errors"][0]["code"] == "CFG_VARIANT_MISMATCH"
    assert main(["check", "no_such_preset"]) == 2
    assert json.loads(capsys.readouterr().out)["errors"][0]["code"] == "CFG_FILE_NOT_FOUND"
    assert main(["check", "nr_sbds_highway"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] and [w["code"] for w in out["warnings"]] == ["CFG_NR_WINDOW_LONGER_THAN_INTERVAL"]
    assert main(["check", "nr_sbds_highway", "--strict"]) == 2
    assert not json.loads(capsys.readouterr().out)["ok"]
    assert main(["check", "nr_sbds_highway", "--strict", "--accept", "CFG_NR_WINDOW_LONGER_THAN_INTERVAL"]) == 0


def test_80211p_packet_waiting_past_its_deadline_at_the_end_is_lost():
    """The run ends while a packet whose deadline has passed still waits: it is lost, not censored."""
    from wilabv2xsim.ieee80211p.mac import IDLE
    from wilabv2xsim.traffic import Packet
    s = Simulation(_cfg({"technology": {"type": "ieee80211p"}}))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        s.run()
    mac, before = s.tech, s.tech.metrics.counters["expired_before_tx"]
    mac.packet[0] = Packet(10**6, 0, 300, 0, s.sim.now - 1)
    mac.state[0] = IDLE
    mac.finish()
    assert mac.packet[0] is None and s.tech.metrics.counters["expired_before_tx"] == before + 1


def test_cli_schema_describes_every_section_and_parameter(capsys):
    """`wilabv2xsim schema`: the JSON Schema of the configuration, for tools and agents."""
    from wilabv2xsim.config import Config
    assert main(["schema"]) == 0
    schema = json.loads(capsys.readouterr().out)
    assert schema["$schema"].endswith("2020-12/schema") and schema["type"] == "object"
    assert set(schema["properties"]) == set(Config.model_fields)
    assert schema["additionalProperties"] is False          # unknown keys are rejected, as in load_config
    mcs = schema["$defs"]["NrSidelinkCfg"]["properties"]["mcs"]
    assert (mcs["default"], mcs["minimum"], mcs["maximum"]) == (7, 0, 28) and mcs["description"]


def test_cli_prints_its_version(capsys):
    from wilabv2xsim import __version__
    with pytest.raises(SystemExit) as stop:
        main(["--version"])
    assert stop.value.code == 0 and capsys.readouterr().out.strip() == f"wilabv2xsim {__version__}"
