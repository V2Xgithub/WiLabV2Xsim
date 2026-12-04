[Models](Models) › **Modelling choices**

# Modelling choices

The choices behind the models, the same in the Python and MATLAB versions.
The model pages give the details.

## Choices

- **One selection procedure for SB-SPS and SB-DS.** The two schemes differ only
  in when they select and what their SCI announces.
- **Variable packet sizes are normal.** Every packet carries its size; NR
  derives the subchannels and the threshold from it, 802.11p the frame
  duration and the threshold.
- **Reception by threshold.** A packet is decoded if its SINR (combined over
  blind retransmissions in NR, averaged over the frame in 802.11p) reaches a
  threshold from a modified Shannon bound.
- **A one-packet buffer.** A node holds one packet; a new one replaces it. This
  is what makes a selection window longer than the generation interval
  costly, and the Python version warns about it
  (`CFG_NR_WINDOW_LONGER_THAN_INTERVAL`).
- **Large-scale channel per update.** Path loss, blockage and shadowing are
  recomputed at every mobility update (100 ms); fast fading is drawn for every
  transmission.
- **Blockage as a fixed loss per vehicle.** Each vehicle between the two
  nodes adds the same loss (6.9 dB in the MATLAB version), while ETSI
  TR 103 257-1 gives one loss per blocked link, drawn at random or computed
  by knife-edge diffraction ([Channel](Channel#blockage-by-vehicles-nlosv)).
- **A gradual start.** Each node generates its first packet at a random time
  in the first second, so the nodes enter the channel gradually and the load
  is lower during that second ([Traffic](Traffic#when)).
- **Censoring at the end.** Packets still in flight when the run ends are left
  out of the metrics, and counted ([Metrics](Metrics#the-end-of-the-run)).

## Known simplifications

They may change in a future release (the [Changelog](Changelog) will say so):

- reusing an SB-SPS reservation only requires every reserved transmission to
  fit the window of the packet, a simplified form of the latency check of
  TS 38.321 Sec. 5.22.1.2;
- the 802.11p backoff is drawn for every new packet, in both versions, even
  on an idle channel, where IEEE 802.11 EDCA lets a node with no backoff
  pending transmit after AIFS alone; this adds on average CW/2 slots
  (97.5 µs) ([IEEE 802.11p](IEEE-802.11p#channel-access));
- reception is decided by a threshold, not by PER curves.
