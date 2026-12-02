[Models](Models) › [Planned models](Planned-models) › **Coexistence**

# Coexistence

> Not in the Python version. The MATLAB code published after 6.2 has it (the
> tag `V6.2` lacks the coexistence methods); MATLAB 7.0 does not run it.

LTE-V2X or NR sidelink and 802.11p sharing the same channel, with or without
interference between them, and with methods to make them coexist. The
methods are those that ETSI studied for ITS-G5 (802.11p) and LTE-V2X in the
same channel, named by letters (ETSI TR 103 766 Sec. 6.3). In method A, for
example, a superframe gives one part of the time to C-V2X and the rest to
802.11p. The MATLAB 7.0 code also lists `NRgapReEval`, a method not from
that study: a C-V2X node that senses an 802.11p transmission just before
its resource selects the resource again.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Technology | — | `Technology`: `"COEX-NO-INTERF"`, `"COEX-STD-INTERF"`, `"COEX-STD-INTERF-5G"`; `coexMethod`: `"0"` (none, the standard protocols), `"A"`, `"B"`, `"C"`, `"F"`, `"NRgapReEval"` |
| Status | — | these `Technology` values stop the run at the start (`MODE_LTE` and `MODE_5G` are commented out in `constants.m`) |
| Code | — | `MatFilesCoexistence/` |

<details><summary>What else 7.0 would need</summary>

Past the start, the methods read `phyParams.tPck11p` and `phyParams.Tsf`,
which 7.0 moved to `ieee11pParams` and `CV2XParams`, and the check of
`NRgapReEval` is commented out in `Mode2ResourceAllocation.m`.
`COEX-NO-INTERF` and `COEX-STD-INTERF` use LTE-V2X, so they would also
need an LTE-V2X model, which 7.0 no longer has ([LTE-V2X](LTE-V2X)).

</details>

---
Previous: [LTE-V2X](LTE-V2X) · Up: [Planned models](Planned-models)
