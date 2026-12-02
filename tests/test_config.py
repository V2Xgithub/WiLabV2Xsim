"""Configuration rules that a run does not show by itself."""

import numpy as np
import pytest

from wilabv2xsim.channel import PathLoss, noise_dbm
from wilabv2xsim.config import effective_path_loss, load_config, to_dict
from wilabv2xsim.simulation import Simulation, run


# ------------------------------------------------------------------ path loss

def test_single_slope_without_parameters_uses_its_own_model():
    """single_slope is WiLab model 1: 47.86 dB at 1 m and exponent 2.2, not the 3GPP pair."""
    cfg = load_config(overrides={"channel.path_loss.model": "single_slope"})
    pl = effective_path_loss(cfg)
    assert (pl["l0_db"], pl["beta"]) == (47.86, 2.2)
    loss = PathLoss(**pl)(np.array([1.0, 100.0]))
    assert loss == pytest.approx([47.86, 47.86 + 44.0])


def test_3gpp_highway_default_is_unchanged():
    pl = effective_path_loss(load_config())
    assert (pl["model"], pl["l0_db"], pl["beta"]) == ("3gpp_highway", 32.4, 2.0)


def test_explicit_path_loss_parameters_win():
    cfg = load_config(overrides={"channel.path_loss.model": "single_slope",
                                 "channel.path_loss.l0_db": 40.0, "channel.path_loss.beta": 3.0})
    pl = effective_path_loss(cfg)
    assert (pl["l0_db"], pl["beta"]) == (40.0, 3.0)


def test_run_configuration_records_the_parameters_used():
    """config.yaml says what ran, also when the parameters were left to the model."""
    d = to_dict(load_config(overrides={"channel.path_loss.model": "single_slope"}))
    assert (d["channel"]["path_loss"]["l0_db"], d["channel"]["path_loss"]["beta"]) == (47.86, 2.2)


def test_path_loss_class_has_the_same_defaults():
    """Building the channel by hand, as in a notebook, gives the same model."""
    assert (PathLoss("single_slope").l0_db, PathLoss("single_slope").beta) == (47.86, 2.2)
    assert (PathLoss().l0_db, PathLoss().beta) == (32.4, 2.0)


# -------------------------------------------------------------------- 802.11p

def test_80211p_sensing_thresholds_reach_the_mac():
    """Both thresholds are read; before, a CCA study gave identical results for every value."""
    cfg = load_config("ieee80211p_highway", {"technology.cca_not_sync_dbm": -40.0,
                                             "technology.preamble_sensitivity_dbm": -90.0})
    mac = Simulation(cfg).tech
    noise = noise_dbm(cfg.technology.bandwidth_mhz * 1e6, cfg.technology.noise_figure_db)
    assert mac.cca_mw == pytest.approx(10 ** (-40.0 / 10))
    assert mac.preamble_thr == pytest.approx(10 ** ((-90.0 - noise) / 10))


def test_80211p_thresholds_change_the_results():
    """Energy detection matters for the frames whose preamble is not decoded: with the default
    sensitivity every frame of a 2 km highway is decoded, so the test raises it."""
    base = {"simulation.duration_s": 1.0, "simulation.warmup_s": 0.2, "scenario.density_per_km": 40}
    received = {}
    for sens, cca in ((-100.0, -65.0), (-75.0, -95.0), (-75.0, -40.0)):
        r = run("ieee80211p_highway", {**base, "technology.preamble_sensitivity_dbm": sens,
                                       "technology.cca_not_sync_dbm": cca})
        received[sens, cca] = r.metrics.prr_rx.sum()
    assert received[-75.0, -95.0] != received[-75.0, -40.0]
    assert received[-100.0, -65.0] > received[-75.0, -40.0]


# ------------------------------------------------------------------ overrides

def test_overrides_apply_to_a_config_object():
    """The campaign pattern: one base configuration, one override per point."""
    base = load_config("validation_aloha", {"simulation.duration_s": 0.3, "simulation.warmup_s": 0.1})
    r = run(base, {"simulation.seed": 7, "technology.mcs": 5})
    assert (r.config.simulation.seed, r.config.technology.mcs) == (7, 5)
    assert (base.simulation.seed, base.technology.mcs) != (7, 5)


def test_overrides_on_a_config_object_keep_the_dependent_defaults():
    """Defaults that depend on other settings are resolved again, not frozen at the base values."""
    base = load_config(overrides={"technology.scheduling": "sb_sps"})
    cfg = load_config(base.model_dump(mode="json"), {"traffic.interval.period_s": 0.05,
                                                     "channel.path_loss.model": "single_slope"})
    assert to_dict(cfg)["technology"]["rri_ms"] == 50
    assert effective_path_loss(cfg)["l0_db"] == 47.86


def test_seed_beyond_63_bits_is_a_configuration_error():
    """The random streams take 63-bit seeds; a larger one used to crash at the start of the run."""
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        load_config(overrides={"simulation.seed": 2**63})
    assert load_config(overrides={"simulation.seed": 2**63 - 1}).simulation.seed == 2**63 - 1


def test_the_re_evaluation_switch_takes_its_three_modes_and_booleans():
    """YAML reads false, off and no as False: they mean disabled, and true means new_selections."""
    import yaml
    from pydantic import ValidationError
    cases = [(False, "disabled"), (True, "new_selections"), ("new_selections", "new_selections"),
             ("not_signalled", "not_signalled"), (yaml.safe_load("off"), "disabled"),
             (yaml.safe_load("on"), "new_selections")]
    for value, mode in cases:
        cfg = load_config(overrides={"technology.sl_reevaluation_enable": value})
        assert cfg.technology.sl_reevaluation_enable == mode
    assert load_config().technology.sl_reevaluation_enable == "disabled"
    with pytest.raises(ValidationError):
        load_config(overrides={"technology.sl_reevaluation_enable": "always"})   # pre-emption, not offered
    with pytest.raises(ValidationError):
        load_config(overrides={"technology.reevaluate_after_skip": True})        # merged into the mode
