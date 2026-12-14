# Objective

Run the original Alesis SR-18 application firmware and reproduce its observable
behavior against a physical reference unit. Track the sound inventory and
verification status in the qualification tables. The measurement log records
the comparison protocol and results. [Qualification tables](doc/qualification.md),
[Hardware qualification log](doc/qualification-log.md), [Acceptance criteria](ACCEPTANCE.tsv)

- Identify the target board revision and the processors, boot storage, sound ROM,
  clocks and devices on that board. Record the provenance and hashes of each image.
- Boot the original code and compare the startup display and controls to hardware.
- Reproduce the factory drum, percussion and bass kits. Prioritize DarkKit2
  (013) for Industrial and Rock14 (067) for Hardrock. Verify user data across
  power cycles.
- Reconstruct the sound ROM format from the original firmware and the waveform
  material from stereo hardware recordings. Compare every drum, percussion and
  bass sound and each of the 100 factory kits.
- Compare MIDI note handling, clock, transport and SysEx behavior to hardware.
  Use test patterns for sequencer checks.
- Compare audio timing, routing and output to captures from the reference unit at
  44,100 Hz for the whole qualification workflow.
- Allow an earlier MIDI-to-audio response than the physical unit. Calibrate the
  two paths separately when comparing relative note and sequencer timing.
