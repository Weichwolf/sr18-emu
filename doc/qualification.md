# Hardware qualification

The SR-18 comparison follows MyWS's `test/qualification` workflow. Freeze a
stimulus, calibrate separately, then run isolated probes, an independent holdout
and a live stress test. [ACCEPTANCE.tsv](../ACCEPTANCE.tsv) tracks the gates.

## Reference and repeatability

- Capture the physical SR-18 via OCTA-CAPTURE MIDI and both main outputs on
  inputs 5 and 6. Use 44,100 Hz throughout capture, offline comparison and live
  qualification. Save raw stereo PCM, the MIDI events, frame positions, hardware
  revision and firmware versions, settings, selected kit, routing, gain, sample
  rate and JACK period. Also record overruns, dropped MIDI events and scheduling
  status. Keep the captures and machine-readable reports in `build/local/`.
- Use a single timebase for JACK MIDI and PCM. Measure fixed interface and MIDI
  transport delay using a separate loopback calibration. Include the DIN
  serialization time when the fixture is defined at the start of the packet.
  Preserve the calibrated gain, polarity and alignment for the full batch.
- Keep the capture used to build a replacement sample library separate from
  qualification captures. Freeze the library before running a holdout with
  different velocities, repeated hits, note lengths, pitches, kits and patterns.
  Record hashes of the waveform, events, configuration and emulator revision in
  each result. Missing stimuli or unidentified sounds leave the case pending.

## Sample capture

Sample one labeled pad at a time, with repeat takes at each velocity and enough
space for its natural decay. Capture sustained and released bass separately at
multiple pitches. Preserve leading silence and exact velocity, note, layer, kit
and routing labels in the manifest. Use the Alesis sound list to track actual
coverage by sound ID. A kit name and pad number identify a capture but leave its
sound ID unresolved until the unit's assignment is known.

Cover all 571 documented drum and percussion IDs `001`–`571` and all 50 bass
IDs `000`–`049`. Reconcile this inventory with the displayed sound ROM revision
and include any additional playable IDs on the unit. Use velocity sweeps to
identify layer transitions. Preserve the full audible decay and capture bass
with multiple held-note durations to distinguish a sustained loop from release.
Record the evidence for reconstructed layers and loop points with the
[ROM format](sound-rom.md). [Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

For raw sampling, use a dry, centered reference configuration with the intended
output routing. Keep stock-kit captures to qualify the panning, level, tuning
and effects of real presets. The SR-18 can select preset kits over MIDI with
Bank Select and Program Change when `PRG CHNG` is enabled. The front panel can
assign individual drum and percussion sounds to a pad or change the bass sound
for the kit. [Alesis reference manual, pp. 23–24 and 48](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf)

Verify each of the 100 factory kits selected by preset MIDI programs `00`–`99`
using independent hardware takes. Compare drum and percussion pad mappings and
bass across quiet, midrange and hard velocities, with extra probes when a layer
or choke transition requires them. Keep the stock panning, levels, tuning and
effects enabled for this pass. Qualify factory patterns `00`–`99` separately.

## Observable behavior

- Compare startup version, display, LEDs and responses to the same panel and
  footswitch actions. Exercise reset, user data retention and backup round trips
  with separately identified test data.
- Compare ordered MIDI events for drum, percussion and bass, including Note On,
  Note Off, velocity, channel, Program Change, clock and pattern playback. Cover
  A/B transitions, fills, song changes, swing, mute, note-off/gating and choke
  groups. Apply the audio onset tolerance to comparable event and gate timings.

## Audio limits

Use matched dry and stock-effect passes. Measure stereo level and channel routing
before alignment. For each intended hit, use a 1 ms RMS envelope and a threshold
relative to its pre-note floor. Measure 10–90% rise with a 10 ms RMS envelope. At
comparison gain, score tail windows of 0–100, 100–250, 250–450 and 450–750 ms
past Note Off if either capture is at least −80 dBFS in the window. Apply the
same causal second-order 20 Hz high-pass for rise and tail measurements and
retain the unfiltered results.

| Measurement | Initial limit, derived from MyWS |
| --- | --- |
| Onset and gate error | At most 1 ms after independent calibration |
| 10–90% rise error | At most 5 ms |
| Per-channel note-window RMS difference | At most 0.5 dB |
| Audible tail-window RMS difference | At most 1 dB |
| Dominant partial or dominant octave-band difference | At most 1.5 dB in the early and late windows |
| Pitch of a stable tonal passage | At most 0.5 cent |

For short, unpitched drums, compare octave-band spectra in two audible transient
windows. For bass and other stable tonal sounds, compare the corresponding
partials and measured fundamental. Repeat the physical capture to establish the
hardware's velocity-layer, modulation and round-robin variability. A case with
unresolved repeatability remains pending. Analog captures are compared using the
limits above. The emulator's own offline and live digital PCM must agree bit for
bit under equivalent inputs and a measured fixed transport offset.

## Live qualification

Use a 64-frame JACK period at 44,100 Hz for live qualification.
Run isolated notes across all frame offsets, then a dense sequence with all three
layers, fill transitions and overlapping drum tails. Require zero xruns, zero
lost MIDI events and a 99th-percentile MIDI-to-PCM latency of at most 5 ms.
Record the worst timing and callback deadline alongside the p99.
