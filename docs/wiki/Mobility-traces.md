[Models](Models) › [Scenario and mobility](Scenario-and-mobility) › **Mobility traces**

# Mobility traces

Instead of the [highway](Scenario-and-mobility), the positions of the
vehicles are read from a file, for example the output of the SUMO traffic
simulator. Vehicles enter, move and leave as the file says.

## The trace file

Two formats are read; `scenario.format: auto` tells them apart.

- **SUMO FCD**: the file that `sumo --fcd-output trace.xml` writes, with the
  position of every vehicle at every step (1 s by default; `--step-length`
  or `--device.fcd.period` change it). Positions are SUMO's network
  coordinates in metres, so do not use `--fcd-output.geo`. Persons and
  containers are ignored. A compressed file (`trace.xml.gz`) is read as it
  is.
- **Table**: the format of the MATLAB version, one row per vehicle and step
  with the columns time (s), vehicle ID, x and y (m), and optionally a
  speed, which is not used. Columns are separated by spaces, tabs or commas;
  lines starting with `#` or `%` are comments.

A trace from SUMO, on a network and routes of your own:

```bash
sumo -n road.net.xml -r road.rou.xml --end 300 --step-length 1 --fcd-output trace.xml
```

```yaml
scenario: {type: trace, file: trace.xml}
simulation: {duration_s: 300}
```

A relative path is taken from the folder where the run starts. The run
folder records the path and the SHA-256 of the file in `manifest.json`
([Results](Results)).

### Getting SUMO

WiLabV2Xsim does not need SUMO to run, and does not install it: SUMO is
needed only to make a trace. The simplest way to get it is

```bash
pip install eclipse-sumo
```

the official package of Eclipse SUMO, which provides `sumo`, `netconvert`
and `sumo-gui` without a system installation; the installers for each
operating system work as well.

Traces are tested with SUMO 1.27.1. Any version that writes the FCD output
as XML should do: only the time of each step and the id, x and y of each
vehicle are read.

## How the trace is followed

- **Between two steps** a vehicle moves along the straight line between its
  two recorded positions, at constant speed. The positions are updated every
  `simulation.position_update_s` (100 ms), whatever the step of the trace.
- **Presence.** A vehicle is present from its first record to its last. If it
  misses a step, it leaves after the step before and enters again at the step
  after. At the time of a step, the vehicles present are those recorded at
  that step.
- **Time.** The run starts at the trace time `scenario.start_s`, by default
  the first step of the file. After the last step no vehicle is present;
  `CFG_TRACE_SHORTER_THAN_RUN` warns when the run lasts longer.
- **Area.** `scenario.area_m` = [x min, y min, x max, y max] keeps only the
  records inside it, so a vehicle that leaves the area leaves the run.
- **Speed.** The velocity of a vehicle is its displacement over the step of
  the trace. The [channel](Channel) uses it for the decorrelation of the
  shadowing.
- **Front bumper.** SUMO gives the position of a vehicle at the centre of its
  front bumper, and the simulation uses it as is, as the position of the
  node: up to half a vehicle length from the centre of the vehicle, about
  2.25 m for a car. With a path loss that depends on distance, the
  difference is small.

## Vehicles that enter and leave

- **A vehicle that enters** starts with no reservation and nothing sensed.
  Its first packet comes at a random time within one mean generation
  interval, since its application was already running. The links with it get
  new, independent shadowing.
- **A vehicle that leaves** generates no more packets. The packets in its MAC
  are censored, as at the end of a run: they have no outcome, and the counter
  `in_mac_at_exit` counts them ([Metrics](Metrics#the-end-of-the-run)).
  - NR: a transmission on air when the vehicle leaves is cut.
  - 802.11p: a frame on air ends at its time, without an outcome, and
    interferes until then.
- **Receivers** of a packet are the nodes within `metrics.max_distance_m` at
  its first transmission. One that leaves before a retransmission keeps what
  it had decoded.
- **A vehicle that comes back** keeps its node id and starts again as a new
  vehicle: no reservation, and the age of its links starts again.
- **802.11p:** a vehicle that enters does not hear the frames already on air.
  It hears the next ones.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Scenario | `scenario.type: trace`, `scenario.file`, `scenario.format`, `scenario.start_s`, `scenario.area_m` | `TypeOfScenario`: `"Traces"`, `filenameTrace`; `XminTrace`, `XmaxTrace`, `YminTrace`, `YmaxTrace` |
| Formats | SUMO FCD (XML, also compressed), table | table only; SUMO output has to be converted first |
| Between steps | linear, at any position update | spline, only if the step is a whole multiple of `positionTimeResolution` |
| A vehicle that comes back | the same node id, starting again | a new ID |
| A vehicle recorded at one step only | present at that instant | left out |
| Status | works | stops at the start (`initVehiclePositions.m`); 6.2 has it |
| Code | `traces.py`; `core/registry.py` for the node ids | `loadTrafficTrace.m`, `interpolateTrace.m`, `updatePositionFile.m` |

Live coupling with a running SUMO (TraCI) is not there yet: the trace is
read from the file before the run.

---
Up: [Scenario and mobility](Scenario-and-mobility)
