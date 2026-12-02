"""Build a run from a :class:`~wilabv2xsim.config.Config` and execute it.

This module is the only place where the pieces are wired together. Reading
:meth:`Simulation.__init__` from top to bottom tells what a run is made of:

    kernel -> random streams -> mobility -> channel -> metrics
           -> technology (NR sidelink or 802.11p) -> traffic generation

To add a model, write it in its own module and add one branch here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import datetime as _dt
import logging
from pathlib import Path
from typing import Any
import numpy as np

from . import io
from .channel import Channel, PathLoss
from .config import (Config, effective_path_loss, effective_rri_ms, effective_subchannel_size, load_config,
                     nr_tbs_overhead, to_dict)
from .diagnostics import ConfigWarning, RunWarning, check_config, check_run, emit
from .core.kernel import Phase, Simulator
from .core.registry import NodeRegistry, active_state
from .core.rng import RandomStreams
from .core.time import seconds_to_ticks
from .metrics import Metrics
from .mobility import FixedNodes, Highway, MobilityProvider
from .traffic import (Aperiodic, ChoiceSize, FixedSize, Packet, Periodic, Traffic,
                      UniformStepsSize)

log = logging.getLogger(__name__)


def _build_mobility(cfg: Config, rng: np.random.Generator) -> MobilityProvider:
    sc = cfg.scenario
    if sc.type == "highway":
        return Highway(rng, road_length_m=sc.road_length_m, lanes_per_direction=sc.lanes_per_direction,
                       lane_width_m=sc.lane_width_m, density_per_km=sc.density_per_km,
                       speed_kmh=sc.speed_kmh, speed_std_kmh=sc.speed_std_kmh,
                       wrap_around=sc.wrap_around)
    if sc.type == "fixed":
        return FixedNodes(np.array(sc.positions) if sc.positions else None,
                          n_nodes=sc.n_nodes, spacing_m=sc.spacing_m)
    if sc.type == "trace":
        from .traces import TraceMobility, load_trace
        return TraceMobility(load_trace(sc.file, sc.format, sc.area_m), start_s=sc.start_s)
    raise ValueError(sc.type)


def _build_traffic(cfg: Config) -> Traffic:
    t = cfg.traffic
    if t.interval.type == "periodic":
        interval = Periodic(seconds_to_ticks(t.interval.period_s))
    else:
        interval = Aperiodic(seconds_to_ticks(t.interval.min_interval_s),
                             seconds_to_ticks(t.interval.mean_extra_s))
    s = t.size
    if s.type == "fixed":
        size = FixedSize(s.bytes)
    elif s.type == "uniform_steps":
        size = UniformStepsSize(s.min_bytes, s.max_bytes, s.step_bytes)
    else:
        size = ChoiceSize(tuple(s.values), tuple(s.probabilities))
    return Traffic(interval, size, seconds_to_ticks(t.delay_budget_s), seconds_to_ticks(t.start_window_s))


def _build_technology(cfg: Config, sim, streams, channel, metrics, nodes, traffic):
    tc = cfg.technology
    if tc.type == "nr_sidelink":
        from .nr.mode2 import Mode2Params
        from .nr.phy import SidelinkPhy
        from .nr.sidelink import NrSidelink, SidelinkConfig
        phy = SidelinkPhy(bandwidth_mhz=tc.bandwidth_mhz, scs_khz=tc.scs_khz,
                          sl_subchannel_size=effective_subchannel_size(tc), mcs_index=tc.mcs,
                          overhead=nr_tbs_overhead(tc), implementation_loss=tc.implementation_loss)
        per_ms = 2**phy.numerology
        mode2 = Mode2Params(
            t1_slots=max(1, int(round(tc.t1_ms * per_ms))),   # from the slot of generation, at least 1
            t2_slots=int(round(tc.t2_ms * per_ms)),
            sensing_slots=int(tc.sl_sensing_window_ms) * per_ms,
            sl_thres_rsrp_dbm=tc.sl_thres_rsrp_dbm, sl_tx_percentage=tc.sl_tx_percentage,
            half_duplex_exclusion=tc.half_duplex_exclusion,
            hd_rri_slots=tuple(p * per_ms for p in (50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 1000)),
            t3_slots={1: 3, 2: 5, 4: 9}[per_ms])          # T_proc,1, TS 38.214 Table 8.1.4-2
        sl = SidelinkConfig(scheduling=tc.scheduling, rri_ms=effective_rri_ms(cfg),
                            sl_prob_resource_keep=tc.sl_prob_resource_keep, n_transmissions=tc.n_transmissions,
                            reselection_counter=tc.reselection_counter,
                            sl_reselect_after=tc.sl_reselect_after,
                            sl_reevaluation_enable=tc.sl_reevaluation_enable,
                            tx_power_dbm=tc.tx_power_dbm, tx_gain_db=tc.tx_gain_db, rx_gain_db=tc.rx_gain_db,
                            noise_figure_db=tc.noise_figure_db, min_sci_sinr_db=tc.min_sci_sinr_db,
                            pssch_combining=tc.pssch_combining,
                            grow_policy=tc.grow_policy, shrink_policy=tc.shrink_policy,
                            max_range_m=cfg.metrics.max_distance_m, power_mode=tc.power_mode)
        return NrSidelink(sim, streams("mac.nr"), phy, mode2, sl, channel, metrics, nodes)
    if tc.type == "ieee80211p":
        from .ieee80211p.mac import Ieee80211p
        return Ieee80211p(sim, streams("mac.11p"), tc, channel, metrics, nodes,
                          max_range_m=cfg.metrics.max_distance_m,
                          cca_not_sync_dbm=tc.cca_not_sync_dbm,
                          preamble_sensitivity_dbm=tc.preamble_sensitivity_dbm)
    raise ValueError(tc.type)


@dataclass
class Result:
    config: Config
    metrics: Metrics
    wallclock_s: float
    events: int
    folder: Path | None = None
    diagnostics: list[dict] = field(default_factory=list)   # of the configuration and of the run
    kernel: dict = field(default_factory=dict)               # Simulator.statistics() of the run

    def prr(self) -> dict[str, np.ndarray]:
        return self.metrics.prr_table()

    @property
    def ok(self) -> bool:
        """False if the run failed a consistency check (a diagnostic of severity error)."""
        return not any(d["severity"] == "error" for d in self.diagnostics)

    def summary(self) -> dict[str, Any]:
        return {**self.metrics.summary(), "wallclock_s": round(self.wallclock_s, 3), "events": self.events,
                "diagnostics": self.diagnostics}


class Simulation:
    def __init__(self, cfg: Config, *, strict: bool = False, accept=(), trace_events: bool = False,
                 mobility: MobilityProvider | None = None):
        """Build a run; :class:`~wilabv2xsim.diagnostics.ConfigError` if the configuration has errors.

        Warnings are emitted as ``ConfigWarning``; with ``strict`` they are errors too, except
        the codes in ``accept`` (warnings the caller expects, recorded as accepted). With
        ``trace_events`` the kernel records every executed event in ``self.sim.trace``. A
        ``mobility`` provider, not yet started, replaces the one of ``cfg.scenario``; the
        configuration is then not a complete record of the run.
        """
        self.cfg = cfg
        self.accept = tuple(accept)
        self.diagnostics = emit(check_config(cfg), ConfigWarning, strict=strict, accept=self.accept)
        self.streams = RandomStreams(cfg.simulation.seed)
        self.end_ns = seconds_to_ticks(cfg.simulation.duration_s)
        self.sim = Simulator(self.end_ns, trace=trace_events)
        self.mobility = mobility if mobility is not None else _build_mobility(cfg, self.streams("mobility"))
        self.registry = NodeRegistry()
        # the nodes present and their geometry, renewed at each mobility update; models index nodes by it
        self.active = active_state(self.registry, "mobility", self.mobility.start(), None)
        n = self.active.n_nodes
        ch = cfg.channel
        self.channel = Channel(self.streams("channel.shadowing"), PathLoss(**effective_path_loss(cfg)),
                               shadowing_std_db=ch.shadowing_std_db, decorrelation_m=ch.decorrelation_m,
                               nlosv_db_per_vehicle=ch.nlosv_db_per_vehicle,
                               rayleigh_fading=ch.rayleigh_fading,
                               fading_rng=self.streams("channel.fading"))
        self.channel.update(self.active.positions, self.active.distances(), 0.0,
                            self.active.ring_length_m)
        self._linked = self.active        # the active state the gains of the channel are indexed by
        m = cfg.metrics
        self.metrics = Metrics(n, max_distance_m=m.max_distance_m, bin_m=m.prr_bin_m,
                               paoi_max_distance_m=m.paoi_max_distance_m,
                               warmup_ns=seconds_to_ticks(cfg.simulation.warmup_s))
        self.traffic = _build_traffic(cfg)
        self.tech = _build_technology(cfg, self.sim, self.streams, self.channel, self.metrics, self.active,
                                      self.traffic)
        self._traffic_rng = self.streams("traffic")
        self._pid = 0
        self.update_ns = seconds_to_ticks(cfg.simulation.position_update_s)
        self.first_packet_ns = np.zeros(n, dtype=np.int64)   # first packet of each node present at the start
        self._next_packet: dict[int, Any] = {}                # node id -> its next generation event
        for k, node in enumerate(self.active.node_ids.tolist()):
            first = self.traffic.first_ns(self._traffic_rng, node)
            self.first_packet_ns[k] = first
            self._next_packet[node] = self.sim.schedule(first, Phase.PACKET_GEN, self._generate, node, subkey=node)
        if not self.mobility.static:
            self.sim.schedule(self.update_ns, Phase.MOBILITY, self._move)

    def _generate(self, node: int) -> None:
        now = self.sim.now
        size = self.traffic.size.draw(self._traffic_rng, node)
        pkt = Packet(self._pid, node, size, now, now + self.traffic.delay_budget_ns)
        self._pid += 1
        self.metrics.count("generated")
        self.tech.on_packet(pkt)
        nxt = now + self.traffic.interval.next_ns(self._traffic_rng, node)
        self._next_packet[node] = self.sim.schedule(nxt, Phase.PACKET_GEN, self._generate, node, subkey=node)

    def _move(self) -> None:
        self.active = active_state(self.registry, "mobility", self.mobility.update(self.sim.now), self.active)
        self.sim.schedule(self.sim.now, Phase.CHANNEL, self._refresh_channel)
        self.sim.schedule_after(self.update_ns, Phase.MOBILITY, self._move)

    def _refresh_channel(self) -> None:
        a, before = self.active, self._linked
        moved = a.speeds() * self.update_ns / 1e9    # distance travelled since the last update
        moved = np.maximum.outer(moved, moved)
        if a.reset.size:
            # a node that jumped (a vehicle that re-entered an open road): new, uncorrelated shadowing
            reset = a.indices(a.reset)
            moved[reset, :] = np.inf
            moved[:, reset] = np.inf
        changed = not np.array_equal(a.node_ids, before.node_ids)
        self.channel.update(a.positions, a.distances(), moved, a.ring_length_m,
                            previous_index=before.lookup(a.node_ids) if changed else None)
        self._linked = a
        self.tech.update_nodes(a)
        if changed:
            self._change_population(a)

    def _change_population(self, a) -> None:
        """Nodes that left stop generating, and the age of their links is forgotten; nodes that
        entered generate their first packet within one mean interval."""
        for k in a.exited.tolist():
            self.sim.cancel(self._next_packet.pop(k, None))
        self.metrics.forget(a.exited)
        for k in a.entered.tolist():
            first = self.sim.now + self.traffic.entry_ns(self._traffic_rng, k)
            self._next_packet[k] = self.sim.schedule(first, Phase.PACKET_GEN, self._generate, k, subkey=k)

    def run(self) -> Result:
        sc = self.cfg.simulation
        log.info("run: %s, %d nodes, %s s, seed %d", self.tech.name, self.active.n_nodes,
                 sc.duration_s, sc.seed)
        try:
            self.sim.run()
        except Exception:
            log.exception("run failed at tick %d", self.sim.now)
            raise
        finally:
            self.mobility.stop()
        if hasattr(self.tech, "finish"):
            self.tech.finish()
        after = emit(check_run(self.cfg, self.metrics, pending=self.tech.pending()), RunWarning,
                     accept=self.accept)
        stats = self.sim.statistics()
        log.info("run completed: %d events in %.2f s", stats["events_executed"], stats["wallclock_s"])
        return Result(self.cfg, self.metrics, self.sim.wallclock_s, self.sim.events_executed,
                      diagnostics=[d.as_dict() for d in self.diagnostics + after], kernel=stats)


def run(config: str | Path | dict | Config | None = None, overrides: dict | list | None = None,
        *, write: bool = False, strict: bool = False, accept=()) -> Result:
    """Run one simulation; with ``write=True`` also publish the run folder.

    ``config`` is a YAML path, a preset name (see ``wilabv2xsim presets``), a
    dict, or a :class:`Config`; ``overrides`` apply to all of them, and a
    :class:`Config` passed in is not modified. ``strict`` and ``accept``: see
    :class:`Simulation`.
    """
    if isinstance(config, Config):
        cfg = load_config(config.model_dump(mode="json"), overrides) if overrides else config
    else:
        cfg = load_config(config, overrides)
    sc = cfg.simulation
    if write and sc.run_id and (Path(sc.output_dir) / sc.run_id).exists():
        raise FileExistsError(f"{Path(sc.output_dir) / sc.run_id} already exists; runs are never "
                              "overwritten, and nothing was run")
    git = io._git_state() if write else None   # the code that runs, not the code at the end of the run
    started = _dt.datetime.now()
    result = Simulation(cfg, strict=strict, accept=accept).run()
    if write:
        effective = to_dict(cfg)
        # generated name: start time, seed and configuration digest, with a suffix if taken
        run_id = sc.run_id or f"{started:%Y%m%d-%H%M%S}-s{sc.seed}-{io.config_sha256(effective)[:8]}"
        status = "completed" if result.ok else "inconsistent"
        extra = {"summary": result.summary()}
        if cfg.scenario.type == "trace":   # the file is an input of the run: say which one ran
            from .traces import load_trace
            trace = load_trace(cfg.scenario.file, cfg.scenario.format, cfg.scenario.area_m)
            extra["inputs"] = {"trace": {"path": trace.path, "sha256": trace.sha256}}
        man = io.manifest(effective, seed=sc.seed, wallclock_s=result.wallclock_s,
                          status=status, extra=extra, git=git)
        tables = {"prr": result.metrics.prr_table(), "paoi": result.metrics.paoi_table(),
                  "delay": result.metrics.delay_table()}
        result.folder = io.publish_run(sc.output_dir, run_id, effective, man, tables,
                                       unique=sc.run_id is None)
    return result
