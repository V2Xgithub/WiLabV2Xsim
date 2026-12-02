[Models](Models) › **Planned models**

# Planned models

Models that the Python version does not have yet. Each one has a short page
that says what the model is and where it stands in the two versions; the
page will describe the model when it is added.

| Model | What it does | Python | MATLAB 7.0 |
|---|---|---|---|
| [Pre-emption](Pre-emption) | replaces a reserved resource that a higher-priority node needs | not yet | not modelled |
| [Priorities](Priorities) | a priority for every packet, carried in the SCI | not yet | not modelled |
| [Congestion control](Congestion-control) | measures the channel load and limits the transmissions | not yet | CBR and CR measured; DCC stops the run (6.2 applies it) |
| [HARQ feedback](HARQ-feedback) | sends a packet again on request, in unicast and groupcast | not yet | not modelled |
| [LTE-V2X](LTE-V2X) | the LTE sidelink, Mode 4 | not yet | no (6.2 has it) |
| [Coexistence](Coexistence) | LTE-V2X or NR and 802.11p in the same channel | not yet | does not start (the code published after 6.2 has it) |

Some of them need others first:

```mermaid
flowchart LR
  P[Priorities] --> PE[Pre-emption]
  P --> CC[Congestion control]
  U[Unicast and groupcast] --> H[HARQ feedback]
```

Pre-emption will reuse the check of [re-evaluation](Re-evaluation), which is
modelled (off by default).

Smaller items, without a page: the decoding of the second-stage SCI, capture
between two SCIs on the same resource, EDCA access categories other than
the one configured, multiple channels, and PER curves instead of a
[threshold](Modelling-choices#known-simplifications).
