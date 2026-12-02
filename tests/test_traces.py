"""Mobility traces: reading the FCD output of SUMO and tables, and replaying them.

``data/sumo_road/fcd.xml.gz`` is a real output of SUMO: a straight road of 600 m
with two lanes in each direction and a flow of vehicles each way, made with
Eclipse SUMO 1.27.1 from the files beside it:

    netconvert --node-files road.nod.xml --edge-files road.edg.xml -o road.net.xml --no-turnarounds true
    sumo -n road.net.xml -r road.rou.xml --begin 0 --end 40 --step-length 1 --seed 7 --fcd-output fcd.xml
    gzip -9 -n fcd.xml
"""

import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from wilabv2xsim.config import load_config
from wilabv2xsim.diagnostics import ConfigError, check_config
from wilabv2xsim.mobility import check_provider
from wilabv2xsim.simulation import run
from wilabv2xsim.traces import TraceError, TraceMobility, load_trace

SUMO_FCD = Path(__file__).parent / "data" / "sumo_road" / "fcd.xml.gz"
S = 1_000_000_000

FCD = """<?xml version="1.0" encoding="UTF-8"?>
<fcd-export>
  <timestep time="0.00">
    <vehicle id="a" x="0" y="0" angle="90" speed="10"/>
    <vehicle id="b" x="100" y="5" angle="270" speed="5"/>
  </timestep>
  <timestep time="1.00">
    <vehicle id="a" x="10" y="0"/>
    <vehicle id="b" x="95" y="5"/>
    <vehicle id="c" x="50" y="50"/>
  </timestep>
  <timestep time="2.00">
    <vehicle id="a" x="20" y="0"/>
    <person id="p" x="1" y="1"/>
    <vehicle id="c" x="50" y="60"/>
  </timestep>
  <timestep time="3.00">
    <vehicle id="a" x="30" y="0"/>
    <vehicle id="b" x="85" y="5"/>
  </timestep>
</fcd-export>
"""
# the same records as a table of the MATLAB version: time, id, x, y, speed (not used)
TABLE = """% time id x y speed
0 7 0 0 10
0 3 100 5 5
1 7 10 0 10
1 3 95 5 5
1 9 50 50 10
2 7 20 0 10
2 9 50 60 10
3 7 30 0 10
3 3 85 5 10
"""


@pytest.fixture
def fcd(tmp_path):
    path = tmp_path / "trace.xml"
    path.write_text(FCD)
    return path


def test_fcd_is_grouped_by_step_with_vehicles_named_in_order_of_appearance(fcd):
    tr = load_trace(fcd)
    assert tr.format == "sumo_fcd" and tr.names == ("a", "b", "c")     # the person is not a vehicle
    assert tr.times_ns.tolist() == [0, S, 2 * S, 3 * S]
    assert [ids.tolist() for ids in tr.ids] == [[0, 1], [0, 1, 2], [0, 2], [0, 1]]
    assert tr.xy[1].tolist() == [[10, 0], [95, 5], [50, 50]]
    assert tr.sha256 == hashlib.sha256(fcd.read_bytes()).hexdigest()


def test_positions_are_interpolated_and_a_missed_step_is_an_exit_and_a_new_entry(fcd):
    p = TraceMobility(load_trace(fcd))
    s = p.start()
    assert s.ids.tolist() == [0, 1] and s.entered.tolist() == [0, 1]
    assert s.velocities.tolist() == [[10, 0], [-5, 0]]                 # over the step after
    s = p.update(S // 2)
    assert s.positions.tolist() == [[5, 0], [97.5, 5]] and s.entered.size == s.exited.size == 0
    s = p.update(S)
    assert s.ids.tolist() == [0, 1, 2] and s.entered.tolist() == [2]
    assert s.velocities[2].tolist() == [0, 10]
    s = p.update(3 * S // 2)                       # b is not at step 2: it left after step 1
    assert s.ids.tolist() == [0, 2] and s.exited.tolist() == [1]
    assert s.positions.tolist() == [[15, 0], [50, 55]]
    s = p.update(5 * S // 2)                       # c is not at step 3
    assert s.ids.tolist() == [0] and s.exited.tolist() == [2]
    s = p.update(3 * S)                            # b is back, recorded at one step only
    assert s.ids.tolist() == [0, 1] and s.entered.tolist() == [1]
    assert s.velocities.tolist() == [[10, 0], [0, 0]]                  # a: over the step before
    s = p.update(3 * S + 1)                        # after the last step nobody is present
    assert s.n_nodes == 0 and s.exited.tolist() == [0, 1]


def test_the_trace_follows_the_mobility_contract(fcd):
    check_provider(lambda: TraceMobility(load_trace(fcd)), step_ns=S // 4, steps=16)
    check_provider(lambda: TraceMobility(load_trace(SUMO_FCD)), step_ns=S // 10, steps=420)


def test_a_table_gives_the_same_snapshots_as_the_fcd(fcd, tmp_path):
    table = tmp_path / "trace.txt"
    table.write_text(TABLE.replace(" 9 ", ", 9, "))      # commas are separators too
    tr = load_trace(table)
    assert tr.format == "table" and tr.names == ("7", "3", "9")
    a, b = TraceMobility(load_trace(fcd)), TraceMobility(tr)
    for t in (0, S // 3, S, 3 * S // 2, 2 * S, 5 * S // 2, 3 * S, 4 * S):
        sa, sb = (a.update(t), b.update(t)) if t else (a.start(), b.start())
        for name in ("ids", "positions", "velocities", "entered", "exited"):
            assert np.array_equal(getattr(sa, name), getattr(sb, name)), (t, name)


def test_start_time_area_and_compression(fcd, tmp_path):
    assert TraceMobility(load_trace(fcd), start_s=1.0).start().ids.tolist() == [0, 1, 2]
    assert TraceMobility(load_trace(fcd), start_s=-1.0).start().n_nodes == 0   # before the first step
    only_a = load_trace(fcd, area_m=(0, -1, 60, 1))
    assert [ids.tolist() for ids in only_a.ids] == [[0], [0], [0], [0]] and len(only_a.times_ns) == 4
    gz = tmp_path / "trace.xml.gz"
    gz.write_bytes(gzip.compress(FCD.encode()))
    tr = load_trace(gz)
    assert tr.format == "sumo_fcd" and tr.xy[2].tolist() == load_trace(fcd).xy[2].tolist()


@pytest.mark.parametrize("text, match", [
    (FCD.replace('<vehicle id="b" x="95"', '<vehicle id="a" x="95"'), "recorded twice"),
    ("<fcd-export><timestep time='0'><vehicle id='a' x='1'/></timestep></fcd-export>", "not a sumo_fcd"),
    ("<fcd-export><timestep time='0'>", "not a sumo_fcd"),
    ("0 1 2\n1 1 3\n", "3 columns"),
    ("0 1 x y\n", "not a table"),
])
def test_a_file_that_is_not_a_trace_is_refused(tmp_path, text, match):
    path = tmp_path / "bad.txt"
    path.write_text(text)
    with pytest.raises(TraceError, match=match):
        load_trace(path)


def test_the_sumo_output_is_read_as_sumo_wrote_it():
    tr = load_trace(SUMO_FCD)
    assert tr.format == "sumo_fcd" and len(tr.times_ns) == 40
    assert all(n.startswith(("toEast.", "toWest.")) for n in tr.names) and tr.n_vehicles > 20
    p = TraceMobility(tr)
    p.start()
    speeds = np.concatenate([p.update(t * S // 10).speeds() for t in range(1, 390)])
    assert 25 < np.median(speeds) < 37                     # 33.3 m/s, with speedDev 0.1
    xs = np.concatenate(tr.xy)[:, 0]
    assert xs.min() >= 0 and xs.max() <= 600


def _trace_config(file, **sim):
    return load_config({"simulation": {"duration_s": 30, "warmup_s": 0, **sim},
                        "scenario": {"type": "trace", "file": str(file)}})


def test_checks_of_a_trace_scenario(tmp_path):
    with pytest.raises(ConfigError, match="CFG_TRACE_UNREADABLE"):
        run(_trace_config(tmp_path / "missing.xml"))
    codes = [d.code for d in check_config(_trace_config(SUMO_FCD, duration_s=60))]
    assert "CFG_TRACE_SHORTER_THAN_RUN" in codes and "CFG_TOO_FEW_NODES" not in codes
    assert not [d for d in check_config(_trace_config(SUMO_FCD)) if d.code.startswith("CFG_TRACE")]


@pytest.mark.parametrize("technology", [
    {"type": "nr_sidelink", "scheduling": "sb_sps", "n_transmissions": 2},
    {"type": "nr_sidelink", "scheduling": "sb_ds"},
    {"type": "ieee80211p"},
])
def test_a_run_on_the_sumo_trace_accounts_for_every_packet(technology):
    cfg = load_config({"simulation": {"duration_s": 39, "warmup_s": 0},
                       "scenario": {"type": "trace", "file": str(SUMO_FCD)},
                       "technology": technology})
    r = run(cfg)
    c = r.metrics.counters
    assert r.ok and c["generated"] > 500
    assert c["generated"] == c["outcomes"] + c["in_mac_at_end"] + c.get("in_mac_at_exit", 0)
    assert r.metrics.prr_total.sum() > 0 and 0.5 < r.metrics.prr_within(100) <= 1


def test_the_manifest_names_the_trace_that_ran(tmp_path):
    cfg = load_config({"simulation": {"duration_s": 2, "warmup_s": 0, "output_dir": str(tmp_path)},
                       "scenario": {"type": "trace", "file": str(SUMO_FCD)}})
    r = run(cfg, write=True)
    man = json.loads((r.folder / "manifest.json").read_text())
    assert man["inputs"]["trace"] == {"path": str(SUMO_FCD.resolve()),
                                      "sha256": hashlib.sha256(SUMO_FCD.read_bytes()).hexdigest()}
