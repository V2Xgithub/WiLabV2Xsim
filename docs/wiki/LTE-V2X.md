[Models](Models) › [Planned models](Planned-models) › **LTE-V2X**

# LTE-V2X

> Not in the Python version. MATLAB 6.2 has it; MATLAB 7.0 does not run it.

The LTE sidelink of Release 14 (PC5, Mode 4): sensing-based semi-persistent
scheduling on subframes of 1 ms, with the selection procedure of
TS 36.213 Sec. 14.1.1.6, from which [NR Mode 2](NR-Mode-2) descends.

In MATLAB 7.0 every sensing-based C-V2X run uses the NR selection, so 7.0
has no LTE-V2X model.

## In the code

| | Python | MATLAB 7.0 |
|---|---|---|
| Technology | — | `Technology`: `"LTE-V2X"`, still the default value, stops the run at the start (`MODE_LTE` is commented out in `constants.m`) |
| Code | — | none: the 6.2 selection, `BRreassignment3GPPautonomous.m`, is removed in 7.0 (sensing-based runs use `Mode2ResourceAllocation.m`); `MatFilesUtilityLTE/` holds C-V2X utilities that NR uses too |

---
Previous: [HARQ feedback](HARQ-feedback) · Up: [Planned models](Planned-models) · Next: [Coexistence](Coexistence)
