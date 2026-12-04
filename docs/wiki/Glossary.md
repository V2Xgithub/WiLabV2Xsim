[Models](Models) › **Glossary**

# Glossary

| Term | Meaning |
|---|---|
| agent | an AI assistant or program that runs commands or scripts on its own to reach a goal ([AI agents](AI-agents)) |
| AIFS | arbitration inter-frame space: the time an 802.11p node waits before its backoff (SIFS + `technology.aifsn` slots) |
| blind retransmission | NR: a copy of a packet sent in another slot without waiting for feedback (`technology.n_transmissions`, up to 3 transmissions; [SCI and reception](NR-Mode-2-SCI-and-reception#blind-retransmissions)) |
| candidate | a resource of the selection window that a node may choose; sensing excludes some of them before the random choice ([Sensing and selection](NR-Mode-2-Sensing-and-selection)) |
| CBR, CR | channel busy ratio and channel occupancy ratio, used by [congestion control](Congestion-control) (not in the Python version yet) |
| CCA | clear channel assessment: how an 802.11p node decides that the channel is busy |
| CSMA/CA | carrier-sense multiple access with collision avoidance: the channel access of 802.11p, listen before talk with a random backoff ([IEEE 802.11p](IEEE-802.11p#channel-access)) |
| CW | contention window: the backoff is drawn from 0 to CW slots |
| DCC | decentralized congestion control of 802.11p (ETSI TS 102 687); available in MATLAB 6.2, while MATLAB 7.0 stops if it is selected and the Python version does not have it yet ([congestion control](Congestion-control)) |
| delay budget | the time within which a packet must be received (`traffic.delay_budget_s`) |
| half duplex | a node cannot receive while it transmits |
| HARQ | hybrid automatic repeat request: a retransmission on request, used by NR sidelink in unicast and groupcast ([HARQ feedback](HARQ-feedback), not modelled) |
| keep probability | SB-SPS: probability of keeping a resource when the reselection counter runs out (`technology.sl_prob_resource_keep`) |
| LTE-V2X | the LTE sidelink for vehicles (Mode 4), from which NR Mode 2 descends; available in MATLAB 6.2, while MATLAB 7.0 stops if it is selected and the Python version does not have it yet ([LTE-V2X](LTE-V2X)) |
| manifest | `manifest.json` in each run folder of the Python version: version, seed, configuration digest, diagnostics ([Results](Results#manifestjson)) |
| MCP | Model Context Protocol: a standard way for AI clients to call the tools of a program; a server for WiLabV2Xsim is planned ([AI agents](AI-agents)) |
| MCS | modulation and coding scheme, given as an index (`technology.mcs`): 0 to 28 in NR (MCS index table 1, TS 38.214 Table 5.1.3.1-1), 0 to 7 in 802.11p (BPSK 1/2 to 64QAM 3/4) |
| Mode 2 | NR sidelink mode in which vehicles choose their own resources, without the base station |
| NLOSv | non-line-of-sight caused by vehicles: extra loss for each vehicle between transmitter and receiver |
| outcome | for each packet, its intended receivers and which of them decoded it; the metrics are built from outcomes ([Metrics](Metrics)) |
| PAoI | peak age of information: the age of the latest information at a receiver just before it is updated |
| PRB | physical resource block: 12 subcarriers |
| pre-emption | NR: a node replaces a resource it has already reserved when a node with a higher priority has reserved an overlapping one ([Pre-emption](Pre-emption), not modelled) |
| preset | a ready-made configuration of the Python version, run by its name; `wilabv2xsim presets` lists them |
| PRR | packet reception ratio: received over intended receivers, per distance bin (`metrics.prr_bin_m`, 10 m by default). The printed "PRR at 300 m" is the bin from 290 to 300 m; in Python, `result.metrics.prr_within(d)` is the PRR over all the receivers within d |
| PSCCH, PSSCH | physical sidelink control and shared channels: they carry the SCI and the data |
| PSFCH | physical sidelink feedback channel, for [HARQ feedback](HARQ-feedback) (not modelled) |
| re-evaluation | NR: a new check of a selected resource just before it is used ([Re-evaluation](Re-evaluation), off by default) |
| reselection counter | SB-SPS: how many more packets use the current resource before a new selection |
| resource | in NR, one slot and a group of adjacent subchannels |
| resource pool | the slots and subchannels a node may use for the sidelink ([Resource pool](NR-Mode-2-Resource-pool)) |
| RRI | resource reservation interval: the SB-SPS reservation period (`technology.rri_ms`) |
| RSRP | reference signal received power, per resource element; compared with the threshold to exclude reserved resources |
| SB-DS | sensing-based dynamic scheduling: a new resource for every packet |
| SB-SPS | sensing-based semi-persistent scheduling: a resource reused every RRI |
| SCI | sidelink control information. The first stage, on the PSCCH, announces the resources of the next transmission and the reservation |
| SCS | subcarrier spacing: 15, 30 or 60 kHz, slots of 1, 0.5 or 0.25 ms |
| second-stage SCI | the part of the SCI carried on the PSSCH with the data; always QPSK, it takes resource elements from the data |
| selection window | the slots in which a packet can be transmitted, from n + T1 to n + T2 |
| sensing window | the past interval whose decoded SCIs are used in the selection (1100 ms) |
| shadowing | slow log-normal variation of the received power around the path loss, correlated over distance (`channel.shadowing_std_db`, `channel.decorrelation_m`) |
| sidelink | the direct radio link between vehicles, without the base station in between |
| SINR | signal to interference plus noise ratio; a reception succeeds when it reaches a threshold ([Modelling choices](Modelling-choices)) |
| slot | the NR time unit; one transmission occupies one slot |
| start window | the interval, [0, 1 s) by default, in which each node generates its first packet (`traffic.start_window_s`; [Traffic](Traffic#when)) |
| subchannel | a group of `technology.sl_subchannel_size` adjacent PRBs; the NR frequency unit |
| T1, T2 | start and end of the selection window, from the slot in which the packet is generated |
| TBS | transport block size: the bits an allocation carries |
| warm-up | the first part of a run, whose packets are left out of the metrics (`simulation.warmup_s`) |
| WiLabV2Xsim | the simulator of this wiki, in two versions: Python, the official one from 7.0, and MATLAB, on another branch of the same repository ([Versions and porting](Versions-and-porting)) |
| X% | the share of candidate resources that must survive the exclusions (`technology.sl_tx_percentage`, 20%) |
