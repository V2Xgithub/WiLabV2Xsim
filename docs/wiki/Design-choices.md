# Design choices

Why the Python version of WiLabV2Xsim is built the way it is. The choices
behind the models themselves, shared with the MATLAB version, are in
[Modelling choices](Modelling-choices).

## A new version, not a copy

The Python version starts from the models of the MATLAB version and is a
new version of them. Porting and testing them showed problems, and the
Python version corrects them; it also follows the 3GPP and IEEE
specifications on points where the MATLAB code departed from them. Its
results can therefore differ from those of the MATLAB version, and where
they differ because of a correction, the Python version is the reference.
The comparison between the two versions stays useful as a check
([Validation](Validation)). Each change, and whether the MATLAB 7.0 has it
too, is listed in
[Versions and porting](Versions-and-porting#what-changed-in-the-port).

## Principles

- **Run what can be run, and say so.** Only a configuration that cannot run is
  rejected. A setting that is unusual but meaningful (a window longer than the
  generation interval, a reservation period outside the pool of EN 303 798)
  runs with a warning, because studying it can be the point. A parameter that
  the standard draws from a fixed set takes only those values, except a few
  useful in parametric studies, which run with a warning
  ([Diagnostics](Diagnostics#nr-sidelink)).
- **Defaults from the standard.** The NR defaults are those of ETSI
  EN 303 798 V2.1.1 (Table A.2.1) where it gives them; each description in
  the [Parameter reference](Parameter-reference) cites the row, or says what
  the value is based on. Warnings are stored with the
  results, so numbers that look odd carry their explanation
  ([Diagnostics](Diagnostics)).
- **One file says what ran.** Every saved run (the default of
  `wilabv2xsim run`; `write=True` in Python) writes its complete
  configuration, defaults included, and a manifest with the version, the
  seed and the code state ([Results](Results)).
- **Exact time.** Time is an integer number of nanoseconds, so slot
  boundaries are exact, and events at the same instant run in a fixed order
  ([How time works](#how-time-works)).
- **Independent random streams.** Mobility, traffic, shadowing, fading and the
  MAC draw from separate streams derived from the seed
  ([Results](Results#same-seed-same-numbers)).
- **Simple to read.** Each model is one module; `simulation.py` wires them
  together and nothing else. Adding a model means writing a module and adding
  one branch there.
- **Fixed seams.** Where models meet, there is a contract. A mobility model
  is a `MobilityProvider` that reports read-only snapshots (positions,
  velocities, the nodes that entered, left or jumped), and `check_provider`
  checks a new one. Every node keeps one id for the whole run, also when it
  leaves and comes back (`core/registry.py`): what belongs to a node (its MAC
  state, the age of its links) is kept by node id, what belongs to the
  geometry of an instant (the gains) by its index among the nodes present. A
  channel model is a `LinkGainProvider` that publishes the gains of every
  link at once, as a read-only `LinkGains`.
- **Results change only on purpose.** A test fixes the outputs of every
  preset bit for bit, so a change of code that is not meant to change the
  results is checked to leave them as they were.

## How time works

The simulator jumps from one event to the next (a packet generated, a slot
that starts or ends, a backoff that expires, a position update); nothing
happens in between, so idle slots cost nothing. Time is an integer number of
nanoseconds, so slot boundaries are exact and no rounding builds up over a long
run; a configured time that is not a whole number of nanoseconds is rejected
(`CFG_TIME_NOT_WHOLE_NS`).

Events at the same instant always run in the same order:

| Order | Phase | What happens |
|---|---|---|
| 1 | slot end | NR receptions of the slot that ends are decided |
| 2 | packet generation | new packets enter the MACs |
| 3 | 802.11p | backoffs end, frames start and end |
| 4 | mobility | positions are updated |
| 5 | channel | link gains are recomputed |
| 6 | scheduler | NR resource selections |
| 7 | re-evaluation | NR resources selected but not yet announced are checked again ([Re-evaluation](Re-evaluation), off by default) |
| 8 | slot start | NR transmissions of the new slot begin |

Within a phase, the node with the lower index goes first, as in the MATLAB
version; events of the same phase and node run in the order they were
scheduled. Two choices in this order matter most:

- **Slot end first.** The slot that ends is decided with the packets and the
  link gains it had on air, before a position update or a selection at the
  same instant can change them.
- **Scheduler before slot start.** A selection runs at the end of the slot
  in which the packet was generated, and its window can begin with the slot
  that starts at that same instant (with T1 of one slot, the default at 15
  and 30 kHz).
