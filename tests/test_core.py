import pytest

from wilabv2xsim.core.kernel import Phase, SimulationError, Simulator
from wilabv2xsim.core.rng import RandomStreams
from wilabv2xsim.core.time import quantize, seconds_to_ticks


def test_seconds_to_ticks_is_exact():
    assert seconds_to_ticks(0.1) == 100_000_000
    assert seconds_to_ticks("13e-6") == 13_000
    with pytest.raises(ValueError):
        seconds_to_ticks(1.5e-9)
    with pytest.raises(ValueError):  # 0.30000000000000004 s is not whole nanoseconds
        seconds_to_ticks(0.1 + 0.2)


def test_quantize_rounds_down():
    assert quantize(1.9e-9) == 1
    assert quantize(0.0) == 0


def test_same_tick_order_is_phase_then_subkey_then_fifo():
    sim = Simulator(end_tick=10)
    order = []
    sim.schedule(5, Phase.SLOT_START, order.append, "start")
    sim.schedule(5, Phase.PACKET_GEN, order.append, "gen-node2", subkey=2)
    sim.schedule(5, Phase.PACKET_GEN, order.append, "gen-node1", subkey=1)
    sim.schedule(5, Phase.SLOT_END, order.append, "end")
    sim.schedule(5, Phase.PACKET_GEN, order.append, "gen-node1-bis", subkey=1)
    sim.run()
    assert order == ["end", "gen-node1", "gen-node1-bis", "gen-node2", "start"]


def test_cannot_schedule_into_an_earlier_phase_of_the_same_tick():
    sim = Simulator(end_tick=10)

    def late():
        sim.schedule(sim.now, Phase.PACKET_GEN, lambda: None)

    sim.schedule(3, Phase.SLOT_START, late)
    with pytest.raises(SimulationError):
        sim.run()


def test_end_tick_is_inclusive_and_cancel_works():
    sim = Simulator(end_tick=10)
    ran = []
    sim.schedule(10, Phase.METRICS, ran.append, 10)
    sim.schedule(11, Phase.METRICS, ran.append, 11)
    ev = sim.schedule(4, Phase.METRICS, ran.append, 4)
    sim.cancel(ev)
    sim.cancel(ev)
    sim.run()
    assert ran == [10]


def test_named_streams_are_independent_and_reproducible():
    a, b = RandomStreams(7), RandomStreams(7)
    x = a("traffic").random(3)
    a("mac").random(100)  # draws in another stream do not shift "traffic"
    y = a("traffic").random(3)
    assert (b("traffic").random(6) == [*x, *y]).all()
    assert not (RandomStreams(7)("mac").random(3) == RandomStreams(7)("traffic").random(3)).all()


def test_phase_order_holds_across_two_runs():
    """The phase already dispatched at a tick stays done after run() returns."""
    sim = Simulator(10)
    sim.schedule(10, Phase.MAC_11P, lambda: None)
    sim.run()
    with pytest.raises(SimulationError):
        sim.schedule(10, Phase.PACKET_GEN, lambda: None)


def test_guard_message_names_an_unknown_phase():
    sim = Simulator(10)
    sim.schedule(5, Phase.MAC_11P, lambda: None)
    sim.run()
    with pytest.raises(SimulationError, match="phase 0"):
        sim.schedule(5, 0, lambda: None)


def test_a_simulator_runs_once_and_reports_its_state():
    sim = Simulator(10)
    assert sim.state == "created"
    sim.schedule(3, Phase.METRICS, lambda: None)
    sim.run()
    assert sim.state == "completed"
    with pytest.raises(SimulationError, match="runs once"):
        sim.run()

    def boom():
        raise ValueError("model error")

    failing = Simulator(10)
    failing.schedule(2, Phase.METRICS, boom)
    with pytest.raises(ValueError):
        failing.run()
    assert failing.state == "failed" and failing.statistics()["final_tick"] == 2


def test_statistics_count_cancelled_pending_and_the_largest_queue():
    sim = Simulator(10)
    events = [sim.schedule(t, Phase.METRICS, lambda: None) for t in (1, 2, 3, 20)]
    sim.cancel(events[1])
    sim.cancel(events[1])          # twice: counted once
    sim.cancel(None)
    sim.run()
    s = sim.statistics()
    assert (s["events_executed"], s["events_cancelled"], s["events_pending_at_end"], s["max_queue_size"]) == (2, 1, 1, 4)
    assert s["state"] == "completed" and s["final_tick"] == 3 and s["end_tick"] == 10


def test_the_event_trace_is_optional_and_only_observes():
    plain, traced = Simulator(10), Simulator(10, trace=True)
    out = {id(plain): [], id(traced): []}
    for sim in (plain, traced):
        sim.schedule(4, Phase.SLOT_START, out[id(sim)].append, "b", subkey=1)
        sim.schedule(4, Phase.SLOT_END, out[id(sim)].append, "a")
        sim.run()
    assert plain.trace is None and out[id(plain)] == out[id(traced)] == ["a", "b"]
    assert [(t, p, k) for t, p, k, _, _ in traced.trace] == [(4, Phase.SLOT_END, 0), (4, Phase.SLOT_START, 1)]
