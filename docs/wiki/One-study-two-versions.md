# One study, two versions

The same scenario written for the Python and the MATLAB version, and what
to watch when you compare them. It is the regression scenario of the MATLAB
code (`benchmark_test_runner.m`), which the Python version ships as two
presets, `wilab_benchmark_sps` and `wilab_benchmark_ds`.

## The scenario

- NR sidelink Mode 2: 20 MHz at 30 kHz, subchannels of 10 PRBs, MCS 12, one
  transmission per packet, RSRP threshold −126 dBm.
- 450-byte packets every 100 ms.
- 400 vehicles on an 8 km highway with 3 lanes per direction (50 per km),
  110 km/h on average, standard deviation 11 km/h, no wrap-around.
- Single-slope path loss (47.86 + 22 log10 d), shadowing of 3 dB with a
  decorrelation distance of 25 m.
- SB-SPS with p_keep 0.8 or 0, or SB-DS; 6 s per run, with no warm-up, as
  in the MATLAB version (`simulation.warmup_s: 0`; the default is 1 s).

## Python

The presets run seed 10 by default; for seeds 1 to 8:

```bash
for s in 1 2 3 4 5 6 7 8; do
  wilabv2xsim run wilab_benchmark_sps --set simulation.seed=$s                                        # SB-SPS, p_keep 0.8
  wilabv2xsim run wilab_benchmark_sps --set simulation.seed=$s --set technology.sl_prob_resource_keep=0  # SB-SPS, p_keep 0
  wilabv2xsim run wilab_benchmark_ds --set simulation.seed=$s                                         # SB-DS
done
```

The PRR is in `prr.csv` of each run folder ([Results](Results#prrcsv)).

## MATLAB

With WiLabV2Xsim 7.0, from its folder:

```matlab
pckGenParams = {{'generationModel', "periodic", 'generationInterval', 0.1, 'packetSizeBytes', 450}};
WiLabV2Xsim('Highway3GPP.cfg', 'outputFolder', 'Output/sbsps_seed1', 'seed', 1, ...
    'Technology', '5G-V2X', 'MCS_NR', 12, 'SCS', 30, 'BwMHz', 20, 'sizeSubchannel', 10, ...
    'simulationTime', 6, 'rho', 50, 'roadLength', 8000, 'vMean', 110, 'vStDev', 11, ...
    'numParallelProcesses', 1, 'pckType', ["CAM"], 'pckGenParams', pckGenParams, ...
    'FixedPdensity', false, 'cbrActive', true, 'CRactive', true, ...
    'probResKeep', 0.8, 'schedulingAlgorithm', 18, 'powerThresholdAutonomous', -126, ...
    'haveIBE', false, 'cv2xNumberOfReplicasMax', 1, 'packetSizeBins', -1, ...
    'channelModel', 1, 'shrinkPolicy', "pad");
```

For SB-SPS with p_keep 0 use `'probResKeep', 0`; for SB-DS use
`'schedulingAlgorithm', 19` and `'probResKeep', 0`. For another seed,
change `'seed'` and use a new output folder: the
MATLAB version numbers the runs of a folder, and `_1_` in the file name is
the first run. The PRR is in `packet_reception_ratio_1_5G.xls` of the output
folder. The 6.2 cannot run the call as written: it has no SB-DS, and some
parameters have other names
([Versions and porting](Versions-and-porting#from-matlab-62-to-70)).

## Comparing them yourself

- **Compare means over seeds**, not single runs: the two versions draw
  different random numbers, so even with the same models one run of each
  differs by more than their means do. Put a 95% interval on each mean, from
  the spread between seeds with the Student t quantile
  ([Validation](Validation#confidence-intervals-for-your-own-results)).
- **Match the bins.** Both use 10 m bins, but the MATLAB file gives the upper
  edge of each bin (300 is the bin from 290 to 300 m) and `prr.csv` its
  centre (295).
- **Use the same release.** The MATLAB 7.0 has most of the corrections of
  the Python version. Two of the differences that remain act in this
  scenario, so they show in the comparison: the shadowing of vehicles
  driving in the same direction, and the SCI SINR, which the MATLAB call
  computes over the whole allocation
  ([other differences](Versions-and-porting#other-differences-between-the-two-versions)).
  The others do not act here: one transmission per packet, no fading, the
  PRR only, NR only, and T2 equal to the delay budget
  ([Versions and porting](Versions-and-porting#what-changed-in-the-port)).
