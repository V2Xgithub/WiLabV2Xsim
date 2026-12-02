"""Metric definitions checked on hand-made outcomes."""

import numpy as np

from wilabv2xsim.metrics import Metrics

MS = 1_000_000


def _deliver(m, generated_ms, distance_m):
    m.outcome(0, generated_ms * MS, np.array([1]), np.array([float(distance_m)]),
              np.array([True]), (generated_ms + 1) * MS)


def test_reception_beyond_the_paoi_radius_renews_the_age():
    """Generations at 0, 100 and 200 ms, all received 1 ms later; the second one while the pair is
    beyond the radius. The peak at 201 ms is 101 ms (since generation 100), not 201 ms."""
    m = Metrics(2, paoi_max_distance_m=150)
    _deliver(m, 0, 100)
    _deliver(m, 100, 200)
    _deliver(m, 200, 100)
    assert m.paoi_count == 1
    assert m.paoi_sum_ms == 101.0


def test_no_peak_is_recorded_beyond_the_radius():
    m = Metrics(2, paoi_max_distance_m=150)
    _deliver(m, 0, 100)
    _deliver(m, 100, 200)
    assert m.paoi_count == 0


def test_receiver_at_the_maximum_distance_is_counted():
    m = Metrics(2, max_distance_m=1000, bin_m=10)
    m.outcome(0, 0, np.array([1]), np.array([1000.0]), np.array([True]), MS)
    assert m.prr_total[-1] == 1 and m.prr_rx[-1] == 1


def test_bins_with_a_step_that_is_not_an_integer():
    """0.3 m is in the fourth bin of 0.1 m, although 0.3 / 0.1 = 2.9999... in floating point."""
    m = Metrics(2, max_distance_m=1.0, bin_m=0.1)
    m.outcome(0, 0, np.array([1]), np.array([0.3]), np.array([True]), MS)
    assert m.prr_total[3] == 1
