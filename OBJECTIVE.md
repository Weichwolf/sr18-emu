# Objective

Run the original Alesis SR-18 application firmware and reproduce its observable
behavior against a physical reference unit. Use the [hardware qualification
protocol](doc/qualification.md) and record each comparison in
[ACCEPTANCE.tsv](ACCEPTANCE.tsv).

- Identify the target board revision and the processors, boot storage, sound ROM,
  clocks and devices on that board. Record the provenance and hashes of each image.
- Boot the original code and compare the startup display and controls to hardware.
- Reproduce factory kits, patterns, A/B variations, fills, song playback and drum,
  percussion and bass parts. Verify user data across power cycles.
- Compare MIDI note handling, clock, transport and SysEx behavior to hardware.
- Compare audio timing, routing and output to captures from the reference unit.
