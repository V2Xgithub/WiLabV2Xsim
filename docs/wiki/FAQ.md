# FAQ

**My run warns `CFG_NR_WINDOW_LONGER_THAN_INTERVAL`. What should I do?**
The window of a packet runs up to min(T2, delay budget) after its
generation, and it can end after the next packet of the same node arrives.
A node holds one packet, so a packet may be replaced before it is sent. The
preset `nr_sbds_highway` shows this warning on purpose: its aperiodic
packets can come 50 ms apart, while T2 and the delay budget are 100 ms. If
the overflow is not what you want to study, keep `technology.t2_ms` and
`traffic.delay_budget_s` within the shortest generation interval. See
[Selection window](NR-Mode-2-Selection-window).

**How long should a run be, and how many seeds?**
Long enough for the warm-up to be a small part (the default warm-up is 1 s),
and several seeds rather than one very long run: within a run, packets are
correlated. Ten seeds of 10–20 s are a common start;
[Validation](Validation#confidence-intervals-for-your-own-results) shows how
to compute the interval.

**Same seed, same numbers, but a different folder. Why?**
The folder name is the start time, the seed and the first eight digits of
the configuration digest, so only the time changes. `simulation.run_id`
sets the name yourself ([Results](Results#the-run-folder)).

**A packet does not fit (`CFG_NR_PACKET_TOO_LARGE`).**
At 20 MHz and MCS 7 the whole pool carries 752 bytes. Use a higher
`technology.mcs`, a larger `technology.bandwidth_mhz`, or smaller packets.

**Will I get the same numbers as with the MATLAB version?**
It depends on its release. The MATLAB 7.0 has most of the corrections of
the Python version; a few differences remain
([Versions and porting](Versions-and-porting#other-differences-between-the-two-versions)).
Against 6.2 and earlier releases the numbers differ, because the models
changed ([Versions and porting](Versions-and-porting#what-changed-in-the-port)).
The presets `wilab_benchmark_sps` and `wilab_benchmark_ds` reproduce the
regression scenario of the MATLAB version, written for both versions in
[One study, two versions](One-study-two-versions). Even with the same
models, the comparison is statistical: the two versions draw different
random numbers ([Validation](Validation#comparison-with-the-matlab-version)).

**I have a MATLAB configuration. How do I write it for the Python version?**
The Python version reads YAML files and `--set` options, not `.cfg` files
or MATLAB names. The **In the code** table at the end of each model page
gives the MATLAB name next to the Python path, for example `rho` and
`scenario.density_per_km`, or `MCS_NR` and `technology.mcs`. Some defaults
differ: the bandwidth (20 MHz in Python, 10 MHz in MATLAB), the subcarrier
spacing (30 and 15 kHz), the DMRS overhead (18 and 24 resource elements
per PRB) and the RSRP threshold (−94 dBm in Python, from EN 303 798; −64 dBm
in the MATLAB 7.0, −110 dBm in 6.2).
The MATLAB `.cfg` files also set values of their own (`Highway3GPP.cfg`
keeps a resource with probability 0.4). So write every parameter that
matters.
[One study, two versions](One-study-two-versions) shows one scenario written
both ways.

**How do I run a sweep in parallel?**
Each run is independent. Use a process pool and give each run its own seed
or parameter; with `write=True` each one gets its own folder.

```python
from concurrent.futures import ProcessPoolExecutor
import wilabv2xsim.simulation as sim

def one(seed):
    # PRR of all the receivers within 300 m (not the 290-300 m bin printed as "PRR at 300 m")
    return sim.run("nr_sbsps_highway", {"simulation.seed": seed}).metrics.prr_within(300)

if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:
        print(list(pool.map(one, range(1, 11))))
```

**What is not in the Python version yet?**
LTE-V2X, the coexistence of technologies, congestion control,
pre-emption, priorities, HARQ feedback, live coupling with SUMO, and
built-in urban scenarios (the scenarios are a highway, fixed nodes, and
[traces](Mobility-traces), which can come from an urban map in SUMO).
[Planned models](Planned-models) says where each one stands. The MATLAB
version, on the branch `Matlab-version` of this repository, has some of them; which
release has which is in
[Versions and porting](Versions-and-porting#only-in-one-of-them).

**How fast is it?**
It depends on the machine and grows faster than linearly with the number of
nodes. As an example, the `nr_sbsps_highway` preset (200 vehicles) takes
about a second of computing per simulated second on a laptop. `events` and
`wallclock_s` in the summary tell you for your run.

**Where do I report a problem?**
In the [issues](https://github.com/V2Xgithub/WiLabV2Xsim/issues/new/choose),
with the template **Bug report (Python)**. Attach the `config.yaml` and
`manifest.json` of the run.
