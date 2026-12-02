[Models](Models) › **Scenario and mobility**

# Scenario and mobility

![240 m of a highway with three lanes in each direction](images/scenario_highway.png)

The nodes drive on a highway, stand still, or follow a trace read from a
file, such as the output of SUMO, in which vehicles enter and leave
([Mobility traces](Mobility-traces)).

## Highway

The default scenario is a straight road, 2000 m long, with 3 lanes in each
direction, 4 m apart.

- The number of vehicles is the density times the length, rounded: 200 with
  the default 100 vehicles per km over all lanes, 33 or 34 per lane, one
  every 60 m on average in each lane. They are spread evenly over the lanes
  and uniformly along the road.
- Each vehicle keeps a constant speed, drawn once from a Gaussian of mean
  70 km/h and standard deviation 7 km/h, taken in absolute value.
- A vehicle that leaves the road re-enters at the other end, so the number of
  vehicles is constant.

The figure shows 240 m of the default road, with one vehicle every 60 m
on average in each lane; the lanes are stretched across.

By default the road is a ring (wrap-around): distances and blockage are
measured the shorter way round, and there is no border effect. Without it
the road has two ends, and a vehicle that re-enters gets new, uncorrelated
shadowing.

## Fixed nodes

Nodes can also stand still: on a line at a given spacing (0: all in the same
point), or at given positions. Fixed nodes are used for validation and for
static layouts; they keep the same shadowing for the whole run.

## Updates

Positions are updated every 100 ms and are constant in between; the
[channel](Channel) is recomputed at each update.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Highway | `scenario.type: highway`, `scenario.road_length_m`, `scenario.lanes_per_direction`, `scenario.lane_width_m`, `scenario.density_per_km`, `scenario.speed_kmh`, `scenario.speed_std_kmh`, `scenario.wrap_around` | `TypeOfScenario` `ETSI-Highway` (the default, `PPP`, is another scenario), `roadLength`, `NLanes`, `roadWidth`, `rho`, `vMean`, `vStDev`, `wrapAround` |
| Fixed nodes | `scenario.type: fixed`, `scenario.n_nodes`, `scenario.spacing_m`, `scenario.positions` | only all in one point: `ETSI-Highway` with `roadLength` 0, and `rho` the number of nodes |
| Trace | `scenario.type: trace` ([Mobility traces](Mobility-traces)) | `TypeOfScenario` `"Traces"` (stops at the start in 7.0) |
| Position updates | `simulation.position_update_s` | `positionTimeResolution` |
| Code | `mobility.py`, `traces.py` | `initVehiclePositions.m`, `updatePosition.m` |

Three fixed nodes at given positions, in the Python version:

```yaml
scenario: {type: fixed, positions: [[0, 0], [100, 0], [100, 4]]}
```
