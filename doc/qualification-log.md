# Hardware qualification log

The SR-18 comparison follows MyWS's `test/qualification` workflow. Freeze a
stimulus, calibrate separately, then run isolated probes, an independent holdout
and a live stress test. [ACCEPTANCE.tsv](../ACCEPTANCE.tsv) tracks the gates.
Use the Rev E manual for the expected panel, sequencer and MIDI behavior. Use
the companion Alesis list for published sound IDs and preset names. Record
firmware multisample indices separately and verify their assignments against
the device. [Alesis reference manual](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf), [Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

## Inventory and measurement status

The published list contains 571 drum and percussion sound names and
50 bass sound names. The hardware capture also covers drum and percussion
requests 572–583. Count these as playable indices. Sounds can share
waveform data with different levels or playback settings.
[Qualification tables](qualification.md)

The tables distinguish verified hardware capture anchors, selections in
the current test ROM, and the results of matched factory-kit comparisons.
The drum and percussion anchors are velocities 48, 80 and 112. The
bass anchors combine those velocities with MIDI notes 43, 52 and 60.
The bass table displays the printed Bass IDs and the ROM request numbers
in order. The latter identify the measured recordings and their ROM
entries. Each comparison row gives the ROM build that was measured.
The three reported audio maxima are note RMS, audible tail and dominant
band in dB, with limits of 0.5, 1.0 and 1.5 dB. Acceptance stays open
when the measurements cover only part of the required test or use an
earlier bank. Exceptionally large tail errors occur when one path has
gone silent and the scorer reaches its numerical floor.

DarkKit2 (013) and Rock14 (067) are the Industrial and Hardrock priorities.
Their kit names and numbers were read from the device. The comparison
focuses on their sounds, kit settings and recorded playback.

Record the two kits with separate four-bar MIDI auditions at 123 and
138 BPM respectively. OCTA-CAPTURE receives 24 seconds of stereo audio
at 44,100 Hz and reports zero XRuns and zero dropped MIDI events at a
512-frame period. The capture keeps its MIDI schedule and uses verified
input gains. The kit-specific audio qualification uses independent
isolated hits.

## Reference and repeatability

- Capture the physical SR-18 via OCTA-CAPTURE MIDI and both main outputs on
  inputs 5 and 6. Use 44,100 Hz throughout capture, offline comparison and live
  qualification. Save raw stereo PCM, the MIDI events, frame positions, hardware
  revision and firmware versions, settings, selected kit, routing, gain, sample
  rate and JACK period. Also record overruns, dropped MIDI events and scheduling
  status. Keep the captures and machine-readable reports in `build/local/`.
- Use a single timebase for JACK MIDI and PCM. Measure fixed interface and MIDI
  transport delay using a separate loopback calibration. Include the DIN
  serialization time when the fixture is defined at the start of the packet. Use
  that same timestamp convention to measure the MIDI-to-audio offset of each
  path on a separate stimulus. Preserve the calibrated gain, polarity and
  offsets for the full batch.
- Keep the capture used to build a replacement sample library separate from
  qualification captures. Freeze the library before running a holdout with
  different velocities, repeated hits, note lengths, pitches, kits and patterns.
  Record hashes of the waveform, events, configuration and emulator revision in
  each result. Missing stimuli or unidentified sounds leave the case pending.

For bass index `621` at MIDI note 52, a 48-note probe swept four Note On
and four Note Off phases within the 512-frame JACK period, repeating each
phase pair three times. The ALSA Midi Through route echoed all 96 note
events. Its median round-trip delay was approximately 34.9 ms, with at
most 0.159 ms difference between the two edges of a note. The acoustic
difference between the attack-aligned gate and the scheduled length
ranged from −1.427 to +1.549 ms, measured at the −6 dB release crossing.
On the third repeat, the phase-based estimate left 0.465 ms RMS error
and the software-echo estimate left 0.502 ms, compared with 0.488 ms for
a fixed offset. The same 85-second probe and a repeat at 64 frames
logged 10 and 8 xruns, respectively. Use the intact 512-frame
capture for this software-echo analysis.

### Physical MIDI return at 44,100 Hz

Flag the 32-note hardware timing run from around 15:43 CET on
2026-12-13 as potentially affected by the operator's reported panel
activity. The warning did not identify the exact recording. Keep this
run out of hardware acceptance and sample-bank reconstruction until a
hands-off repeat verifies the result. Keep the original files for
diagnosis.

The v1.02 setup property directory identifies Clock In, Clock Out and
MIDI THRU as properties 57, 58 and 59. The THRU setter at `0xb508`
writes `0x42eed6`. In an emulator UART trace, the test controller
messages return only while property 59 is enabled. On the physical
unit the OCTA-CAPTURE sequencer port receives all three test values
while enabled. The same controller has no returned messages before
enabling THRU or after restoring the initial Off state.

With the physical return armed, record a separate 32-note probe of
bass index 621, MIDI note 52 and velocity 80. Use two passes of the
16 combinations of Note On and Note Off positions. Each pass uses
positions 0, 16, 32 and 48 modulo 64. The recording uses a 512-frame
period and contains 64 ordered MIDI return edges, with zero XRuns or
lost MIDI events. Signal and event checks pass on all 32 takes. The
final controller probe confirms the restored THRU state and JACK
returns to 64 frames.

From each scheduled Note On, the median return delay is 38.628 ms
and the median audio onset delay is 38.944 ms. The audio onset
minus the physical return has a median of 0.341 ms and ranges from
−0.079 to 0.446 ms. Fit a constant Gate offset on the first pass and
test it on the second. Its RMS error is 0.864 ms. Accounting for the
observed MIDI return gives 0.549 ms RMS and a worst absolute error
of 1.656 ms. The DIN timestamps include both directions of the
interface and the firmware echo. This measures the observed delay
on the shared JACK timeline. Separate one-way and audio-path
calibration remains necessary for the timing gate.

Replay the same 32 events offline through firmware 1.02 and
`74611541`. The median onset at the digital output is 2.453 ms
from the scheduled start of the MIDI packet. Fit one relative
offset from the first 16 takes, then apply it to both edges in
the other 16. The emulator is 36.489 ms earlier at the fitted
onset. On the second pass, all 16 onset errors are at most
0.544 ms. Only four release errors and four gate-length errors
are within 1 ms. The respective worst errors are 3.140 and
3.434 ms. Release uses the −6 dB crossing in both signals.
These timings cover this bass sound and offline PCM output.

Measure from the last byte of each echoed MIDI message to
its corresponding audio edge. On hardware the median is
0.341 ms for onset and 0.635 ms for release. On the offline
replay the medians are 0.212 and −0.656 ms relative to the
emulated UART completion. The audio gate relative to the
echoed MIDI gate has median residuals of +0.261 ms on hardware
and −0.911 ms offline. Preserve this difference in the timing
report when aligning the two paths by their onsets.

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
output routing. The capture disables reverb, EQ and compression and leaves
recorded ambience intrinsic to the waveform in place. An effects-bypassed
factory take retains the pad envelope, filter, level, pitch and pan.
Use those takes to check direct factory playback. The original firmware applies
the factory effects to the reconstructed sample ROM during the stock replay.
Use effects-enabled stock captures as the reference for this complete path.
The SR-18 can select preset kits over MIDI with
Bank Select and Program Change when `PRG CHNG` is enabled. The front panel can
assign individual drum and percussion sounds to a pad or change the bass sound
for the kit. [Alesis reference manual, pp. 23–24 and 48](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf)

`tools/sample_capture.py` generates a frame-timed MIDI plan for direct selection
of an absolute firmware multisample index. The v1.02 Alesis property batch
handler (`0xd2ca`) applies `PROGRAM_BNK`, `PROGRAM_PAD` and `PROGRAM_SOUND`.
Program changes load a temporary copy of a preset (`0xa8dc`). The generated
plan reselects the initial factory kit after the final capture. A hardware probe
confirmed distinct output for indices 1 and 72 on the same pad and confirmed
the Ambient kick again after reselecting Ambient.

Run `python3 tools/sample_capture.py build/local/captures/example 1 72` from
the repo root to generate `events.txt` and `capture-plan.json`. Each event row
has a JACK frame, a byte count and that many decimal MIDI octets. The runner
must deliver variable-length SysEx events with the note messages on the same
JACK timeline. The capture plan preserves the requested absolute index and pad.
Confirm the effective index against the device because the firmware clamps
requests to the valid range for the selected layer. A printed sound-list ID
requires independent mapping to that index. Keep captures with factory mix
settings for comparison, and record the dry settings used to reconstruct PCM.

Use `--profile dry` to apply the capture settings to the selected pad. Use
`--repeats` and repeated `--velocity` options for independent strikes at each
layer. Repeat `--gate-ms` to play each note length in sequence for every
repeat at a given velocity. Choose `--window-ms` to leave room for the
longest held note and its full decay. For example, use
`--gate-ms 95 --gate-ms 250 --gate-ms 1100 --window-ms 2000 --repeats 2`
to collect two strikes at each gate without changing the pad settings. The
dry plan applies level 72, pan 50, untransposed pitch, minimum attack, decay 0,
filter 99, main output routing, zero reverb send and pad EQ/compressor bypass.
It sets the reverb, compressor and EQ master enables to zero. Bass additionally
uses minimum release for measuring the held tone and its cutoff. Choose a
long held note as the reference when locating loop or release boundaries.
[Alesis reference manual, p. 26](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf)

The v1.02 property directory at `0x401a80` identifies pad properties 40–50 and
master enables 1, 20 and 26. The pad setters resolve the temporary slot through
`0x16362`. On the physical unit, comparing the same sound at maximum reverb send
to the dry signal reduced the 250–1000 ms RMS by 21.5 dB left and 23.4 dB right.
The pan endpoints isolated their respective channels. The Ambient kick before
and after the restore matched above 0.9998 waveform correlation in each channel.
These line recordings retain the SR-18 voice engine, converter and capture
chain. Keep those constraints in the provenance of a reconstructed PCM source.

For drum multisample index 6, a two-take sweep at every incoming velocity from
80 to 112 found a repeatable waveform change between 100 and 101. Repeats at
each velocity matched above 0.9999 after alignment. Use this approach around
each candidate transition and retain the reference unit's MIDI velocity curve
when measuring the boundaries.

The plan includes `restore.mid` with the alternate-kit and original-kit
selection for use if the recording stops before the scheduled restore. Send it
through the same DIN output after the recorder stops. Keep `capture.log`, the
plan and events, `preamp.json` with the two input settings, and the continuous
`octa-5-6-raw.wav`. Read both channels with `octa-state` from `~/Git/octa-capture`
before recording. For a level adjustment, set the sensitivity on each input
with `octa-control INPUT sensitivity INDEX` and read both channels back. Use
the same adjustment for the stereo pair, check peak headroom on a pilot take,
and restore and verify the two starting values after the session. Run
`python3 tools/capture_audio.py CAPTURE_DIRECTORY` to
write `extracted/manifest.json` and unmodified 24-bit stereo takes with 10 ms
pre-roll. The manifest records hashes, the capture settings, the frame offsets
and the outcome of attack, clipping and tail checks. Retake hits that are
missing, clip, or have audible energy in the last 100 ms of the window.

On the reference unit, a drum request for 584 matched an out-of-range request,
while 583 produced a different sound. On bass, 585 matched the minimum request
at MIDI notes 43 and 52. Index 586 differed at both pitches. These checks and
the firmware's clamp logic place the first bass multisample at index 585 for
this unit. At MIDI note 52 and velocities 48 and 96, requests for 633, 634, and
635 matched the out-of-range request to a waveform correlation above 0.9999.
Index 632 was distinct at both velocities. This comparison leaves the exact
sound count and the mapping to printed names open. Check the boundaries again
when testing a different sound ROM revision.

For MIDI note 60, 112 additional dry takes filled the missing combinations at
velocities 48, 80 and 112. Each held the note for 1.6 seconds in a three-second
window. The coverage audit verified the MIDI event files and WAV hashes for
all 150 combinations of requested indices `585`–`634` and the three
velocities. The three new capture sessions and a separate 15-take boundary
session had zero xruns and zero dropped MIDI events at 44.1 kHz and 512 frames.

In that boundary session, requests `633`, `634`, `635` and `1499` agreed at
note 60 across both 60 ms comparison windows with correlations above 0.9998.
Attack levels differed by less than 0.004 dB. The attack of `632` differed at
velocities 48 and 80. At velocity 112 it matched the shape of `633`, which
played 3.63 dB louder. Keep the requested indices distinct from the 50 sound
IDs in the published list.

Band-limited transposition from note 43 to 60 gave correlations of at least
0.98 in both windows for 48 of 150 index and velocity pairs. From note 52 to
60, 86 of 150 pairs reached that threshold. Use these comparisons to screen
for reusable source material and retain the separate pitch recordings when
the comparison gives insufficient evidence.

The indexed archive has WAVs with verified hashes and matching event-file
hashes for all 1,749 combinations of drum and percussion requests `1`–`583`
and velocities 48, 80 and 112. It also has all 450 combinations of bass
requests `585`–`634`, those three velocities and notes 43, 52 and 60.

A 20 Hz high-pass and −80 dBFS criterion verified a natural decay at least
50 ms before Note Off in 1,646 of the original drum and percussion probes.
The follow-up held 121 targets for 6.5 seconds in eight-second recording
windows. This covered the 103 open targets and rechecked 18 whose earlier
adaptive capture threshold suggested a possible gate limit. All 121
decayed before the gate ended. For 101, the last active bin ended at least
50 ms past the older gate. The longest reached 3.75 seconds from Note On.
The aligned attacks matched the archive above 0.99898, with zero xruns
and zero dropped MIDI events across the 11 sessions at 44.1 kHz and 1,024
frames. All 1,749 drum and percussion targets now have a measured natural
decay at the three sampled velocities. Bass loop and release comparisons
use separate held-note tests.

Six repeat strikes checked the OCTA-CAPTURE gain on inputs 5 and 6.
`octa-control` changed both sensitivity indices from 28 to 52, a nominal
12 dB increase. The aligned attacks measured 11.64–11.65 dB more gain per
channel. After compensating for the measured gain, the quiet-window noise
floor improved by 0.43–2.61 dB and every −80 dBFS decay endpoint fell in the
same 50 ms bin. Audible RMS differences stayed below 0.184 dB and the
highest boosted peak was −12.61 dBFS. All three sessions at 44.1 kHz and 1,024
frames had zero xruns and zero dropped MIDI events. Readback confirmed the
original sensitivity settings after the captures.

Verify each of the 100 factory kits selected by preset MIDI programs `00`–`99`
using independent hardware takes. Compare drum and percussion pad mappings and
bass across quiet, midrange and hard velocities, with extra probes when a layer
or choke transition requires them. Keep the stock panning, levels, tuning and
effects enabled for this pass. Qualify factory patterns `00`–`99` separately.

Generate a kit reference plan with
`python3 tools/preset_capture.py build/local/captures/preset-00-01 00 01`.
The plan uses the manual's factory MIDI note map for all 24 drum and percussion
pads in `NORMAL` mode. The reference unit responds to the bass MIDI probes at
notes 43, 52 and 60. The manual's bass column gives the panel pad assignments
starting at note 48. The plan uses velocities 48, 80 and 112 for all layers.
The default channels are 10 for drums and percussion and 1 for bass, as on
the reference unit. Set the channel options to match the device and enable
`PRG CHNG` in System Setup.
For factory kits, selection and restore follow the page 48 bank table and the
reference unit's response to it. Send Bank Select MSB 0 and LSB 0, then Program
Change 00–99 on each distinct channel in use. The last MIDI events reload
preset 00 by default. Set `--restore` to the preset to resume after the session
and use the accompanying `restore.mid` after an interrupted run.
The runner reads the same frame-timestamped `events.txt` as the dry plan.
Split longer work into batches that fit the runner's capture duration.
[Alesis reference manual, default note map, p. 46](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=46), [factory kit bank table, p. 48](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=48)

Run `tools/capture_audio.py` on each completed batch. It keeps each program,
layer, pad, MIDI note and velocity in the manifest along with the recording
hashes. Refine individual cases with `--layer`, `--pad`, `--bass-note`,
`--velocity` and `--repeats`. Increase `--window-ms` if the isolated hits
retain audible decays at the end of the recording window. A silent main
output at an expected pad remains unresolved until routing and assignment
are checked on the reference unit.

The default capture window is 2,500 ms. Use layer-specific windows when a
layer needs more time to decay, or to test shorter windows against separate
long recordings. The plan keeps at least 750 ms after each Note Off.

```sh
python3 tools/preset_capture.py build/local/captures/first-15-16 15 16 \
    --drum-window-ms 3500 --percussion-window-ms 2500 --bass-window-ms 2500
```

Truncating 372 earlier percussion takes to 1,150 ms and 93 bass takes to
1,400 ms let three takes with later above-threshold activity pass the tail
check. The late bins ended between 1,250 and 2,250 ms after Note On.

Audit the stock recordings against the 8,100 factory capture targets after
each batch. This includes 24 pad notes and three bass notes per kit at each
of the three velocities.

```sh
python3 tools/preset_coverage.py build/local/captures \
    > build/local/factory-capture-coverage.json
```

The coverage report links usable takes to their manifests and WAV hashes. It
checks the event hash and the bank-zero program selection on the channel of
each note. Its pending targets list the missing or unusable combinations for
retakes. Use `--program` or `--velocity` to restrict the report to a capture
batch. The report measures acquisition coverage. The comparison against
the emulator and the device's response to program selection have separate
evidence.

Audit the local ROM plan against the same 8,100 targets. Use the same
zero-crossing setting as the ROM build and compare the reported SHA-256
with the image used for firmware playback.

```sh
python3 tools/program_coverage.py --zero-crossings build/local/bank-plan.json \
    > build/local/factory-program-coverage.json
```

The report counts a mapping only when the plan explicitly assigns a
multisample to the active slot, the program number matches the table
position, and the layer and pad have nonzero levels. It checks resolved
PCM links and inclusive key and velocity ranges in the rebuilt image.
Drum and percussion use key 64. Bass uses the played note. Template links
can produce audio even when a factory assignment is missing. Verify the
mapped targets separately against independent hardware recordings.

Use `--mapped-from` to capture explicitly mapped combinations of program,
layer, pad, note and velocity. The plan and extracted manifest carry the
image digest. For example, generate a dry bass holdout, record and extract
it using the capture procedure, then rerun the image audit with the
session directory.

```sh
python3 tools/preset_capture.py build/local/captures/bass-29-40 {29..40} \
    --mapped-from build/local/factory-program-coverage.json \
    --profile dry --layer bass --velocity 80 --bass-gate-ms 950 --window-ms 1750
# After hardware capture and extraction
python3 tools/program_coverage.py --zero-crossings build/local/bank-plan.json \
    --capture build/local/captures/bass-29-40
```

Repeat `--capture` for additional sessions. The audit checks the ROM hash,
MIDI program selection and note events, capture plan, recording hashes,
take quality and byte equality of each clip with its raw stereo window.
An accepted session establishes recording provenance. Compare its audio
with the firmware separately.

Use `--shared-from` instead of `--mapped-from` to isolate provisional
assignments. `--pad-gate-ms` sets the time to Note Off for drum and
percussion pads, defaulting to 250 ms. It leaves bass timing unchanged.
Keep at least 750 ms after Note Off in each selected layer's window.

```sh
python3 tools/preset_capture.py build/local/captures/shared-203 45 62 63 70 73 \
    --shared-from build/local/factory-program-coverage.json \
    --profile bypass --layer drum --pad 6 --pad-gate-ms 450 --window-ms 3500
```

For `preset-indexed` sessions the audit also checks the SysEx commands
for effects bypass, pad and sound selection and dry controls before
the attack. Subsequent strikes can reuse a selection until the next
program change. These checks establish what the event list requested.
An independent hardware comparison is still needed to identify sounds.

To record just the pending targets in a batch, pass the audit report to
`--pending-from`. Select the same programs and velocities as the batch.
For takes with unfinished tails, give the retake a longer window.

```sh
python3 tools/preset_capture.py build/local/captures/retake-04-06 04 05 06 \
    --velocity 80 --window-ms 7000 \
    --pending-from build/local/factory-capture-coverage.json
```

The stock reference now includes all 27 targets at velocity 80 for each of
programs `00`–`06`. The first pass recorded all 81 attacks for programs
`01`–`03`. Nine drum pads needed 7-second retakes to preserve their tails.
Two bass notes in program `00` were retaken with explicit bank and program
selection on the bass channel. Both sessions ran at 44.1 kHz with a 512-frame
JACK period and recorded zero xruns and zero dropped MIDI events. The bass
note 52 attacks differed across the four programs, with pairwise waveform
correlation below 0.72 after timing alignment.

For programs `04`–`06`, all 81 attacks were detected and three cymbal takes
required 7-second retakes. The retake attacks aligned with the original
attacks at correlations above 0.9997, and all three tails fell below the
measurement threshold within three seconds. The three programs' snare
attacks differed at pairwise correlations below 0.32. Both new sessions
recorded zero xruns and zero dropped MIDI events at 44.1 kHz and 512 frames.

Programs `00`–`06` were also recorded at velocities 48 and 112. The windows
were 2.60 seconds for drums, 1.45 seconds for percussion and 1.60 seconds
for bass, with the original note lengths. Twelve drum hits and one percussion
hit needed longer windows. All bass recordings passed the tail check. The first
velocity-48 Brushes session had two xruns. Its replacement was clean.
The seven-second retakes matched the original attacks above 0.99943. The
last active bin ended 3.45 seconds after Note On. The accepted sessions had
zero xruns and zero dropped MIDI events. The capture audit now has all 81
stock targets for each program `00`–`20`, covering 1,701 of 8,100 targets.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `07` and `08` each have all 81 stock targets at velocities 48, 80,
and 112. Four hits on drum pad 11 needed seven-second retakes. Their attacks
matched the original takes at correlations above 0.9996, and the last active
bin ended within 2.80 seconds. The first pass and retakes recorded zero xruns
and zero dropped MIDI events at 44.1 kHz and 512 frames.

Programs `09` and `10` each have all 81 stock targets at velocities 48, 80,
and 112. Twelve hits needed seven-second retakes. Their attacks matched the
first pass at waveform correlations above 0.9993 and the last active bin
ended within 3.10 seconds. Both accepted sessions had zero xruns and zero
dropped MIDI events at 44.1 kHz and 512 frames.

Programs `11` and `12` each have all 81 stock targets at velocities 48, 80,
and 112. Ten hits needed seven-second retakes. Their attacks matched the
first pass at waveform correlations above 0.993 and the last active bin ended
at most 6.50 seconds after Note On. Both sessions had zero xruns and zero
dropped MIDI events at 44.1 kHz and 512 frames.

Programs `13` (`DarkKit2`) and `14` (`Disco02`) each have all 81 stock targets.
Seventeen hits needed seven-second retakes. Their attacks matched the first
pass at waveform correlations above 0.9994. The last active bin ended within
4.30 seconds.
Both stock sessions had zero xruns and zero dropped MIDI events at 44.1 kHz
and 512 frames.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `15` (`ElecTR08`) and `16` (`ElecTR09`) used a 2.55-second drum window.
Nine hits needed seven-second retakes. Their attacks matched the first pass at
waveform correlations above 0.9993. The last active bin ended within 3.85
seconds after Note On. Both drum sessions recorded zero xruns and zero dropped
MIDI events at 44.1 kHz and 512 frames.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Across 90 percussion and bass probes for these two kits, the short-window
pilot and the independent 2.5-second recordings had aligned attack
correlations above 0.9987. In the longer recordings, the last active bin for
each probe was within its pilot window. The longer recordings form the stock
reference. The accepted sessions recorded zero xruns and zero dropped MIDI
events. Programs `15` and `16` each have all 81 stock targets.

Programs `17` (`Ethno01`) and `18` (`EthnoTek`) each have all 81 stock targets.
The first EthnoTek run reported one xrun. Three velocity-specific passes
provided clean replacements. Six hits across both kits needed seven-second
retakes. Their attacks matched the earlier recordings above 0.9994, and the
last active bin ended within 3.15 seconds. The accepted sessions recorded
zero xruns and zero dropped MIDI events at 44.1 kHz and 512 frames. The
capture audit covers 1,161 of 8,100 stock targets.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

The stock pass for programs `19` (`Funk01`) and `20` (`Funk02`) used a
separate recording for each of the three velocities per kit. The six
recordings contained all 162 attacks at 44.1 kHz with zero xruns and zero
dropped MIDI events. At velocity 80, drum pad 2 had an aligned attack
correlation of 0.164 between the two kits, confirming a change in the
hardware output after bank-zero Program Change. Fourteen hits needed
seven-second retakes. The retakes had zero xruns and zero dropped MIDI
events, matched the earlier attacks above 0.99938, and ended within 3.95
seconds after Note On. Both kits now have all 81 stock targets. The full
capture audit covers 1,323 of 8,100 stock targets.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `21`–`24` (`Funk03` and `Fusion01`–`Fusion03`) have all 81 stock
targets per kit. Fourteen hits needed seven-second retakes. Their attacks
matched the earlier takes above 0.99835, and the last active bin ended
3.85 seconds after Note On. The first `Fusion01` velocity-80 session was
discarded after an xrun. All thirteen accepted sessions recorded zero xruns
and zero dropped MIDI events at 44.1 kHz and 512 frames. The capture audit
now covers 2,025 of 8,100 stock targets, with all targets for `00`–`24`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `25`–`28` (`GatedKit`, `HexKit`, `HipHop1` and `HipHop2`) have all
81 stock targets per kit. Seven-second retakes covered 15 drum and two
percussion tails. Their attacks matched the first recordings above 0.99953,
and the last active bin ended 4.05 seconds after Note On. All fourteen
sessions recorded zero xruns and zero dropped MIDI events at 44.1 kHz and
512 frames. For each pair of programs, 17–25 of the 25 compared attacks at
velocity 80 had a correlation below 0.95, confirming distinct hardware
responses to the program changes. The capture audit now covers 2,349 of 8,100
stock targets, with all targets for `00`–`28`. JACK returned to 44.1 kHz and
64 frames after recording. [Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `29`–`32` (`HipHop3`, `HipHop4`, `HipHop5` and `Jazz01`) have all
81 stock targets per kit. Nine-second windows captured the seven outstanding
tails through their last active bin at 3.10 seconds. The retaken attacks
matched above 0.99951. An earlier retake session was discarded after three
xruns. All thirteen accepted sessions recorded zero xruns and zero dropped
MIDI events at 44.1 kHz and 512 frames. Each pair of programs differed in
21–25 of the 25 compared attacks at velocity 80 using a correlation threshold
of 0.95. The capture audit now covers 2,673 of 8,100 stock targets, with all
targets for `00`–`32`. [Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `33`–`36` (`Jazz02`–`Jazz05`) have all 81 stock targets per kit.
Nine-second retakes covered nine drum and three percussion tails. Their
attacks matched above 0.99943 and the last active bin ended 5.15 seconds after
Note On. The first `Jazz05` velocity-48 pass and the first tail session were
discarded after xruns. All thirteen accepted sessions recorded zero xruns
and zero dropped MIDI events at 44.1 kHz and 512 frames. Each pair of programs
differed in 19–21 of 25 attack comparisons at velocity 80 using a correlation
threshold of 0.95. The capture audit now covers 2,997 of 8,100 stock targets,
with all targets for `00`–`36`. [Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `37`–`40` (`Jazz06`, `Jungle01`, `Jungle02` and `Jungle03`) have all
81 stock targets per kit. Seven-second retakes covered eleven drum, eleven
percussion and two bass tails. Their attacks matched above 0.99953 and the
last active bin ended 3.85 seconds after Note On. Five initial sessions were
discarded after xruns. All fourteen accepted sessions recorded zero xruns and
zero dropped MIDI events at 44.1 kHz and 512 frames. Each pair of programs
differed in 24–25 of 25 attack comparisons at velocity 80 using a correlation
threshold of 0.95. The capture audit now covers 3,321 of 8,100 stock targets,
with all targets for `00`–`40`. [Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `41`–`44` (`Jungle04`, `Latin01`, `Latin02` and `Latin03`) have all
81 stock targets per kit. Seven-second retakes covered five drum tails. Their
attacks matched above 0.99947 and the last active bin ended 2.85 seconds after
Note On. All thirteen sessions recorded zero xruns and zero dropped MIDI events
at 44.1 kHz and 512 frames. At velocity 80, `Latin02` and `Latin03` differed
in 11 of 25 attack comparisons. The other pairs differed in 18–24, using the
same correlation threshold of 0.95. The capture audit now covers 3,645 of
8,100 stock targets, with all targets for `00`–`44`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `45`–`48` (`LiveKit1`, `Metal`, `NuJack` and `Piccolo2`) have all
81 stock targets per kit. Seven-second retakes covered ten drum, twenty-seven
percussion and nine bass tails. Forty of these retakes were for `Metal`.
The retaken attacks matched above 0.99925 and the last active bin ended
4.10 seconds after Note On. All sixteen sessions recorded zero xruns and
zero dropped MIDI events at 44.1 kHz and 512 frames. At velocity 80, each
pair of kits differed in 21–25 of 25 attack comparisons at a correlation
threshold of 0.95. The capture audit covers 3,969 of 8,100 stock targets,
with all targets for `00`–`48`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `49`–`52` (`Power01`, `Power02`, `RegTon01` and `RegTon02`) have all
81 stock targets per kit. Five sessions for `RegTon02` were discarded after
xruns. Seven-second windows recovered its 27 velocity-48 targets and seven
unfinished drum tails. The seven repeated attacks matched above 0.99952 and
the last active bin ended 3.90 seconds after Note On. All fourteen accepted
sessions recorded zero xruns and zero dropped MIDI events at 44.1 kHz and
512 frames. At velocity 80, each pair of kits differed in 16–20 of 25 attack
comparisons at a correlation threshold of 0.95. The audit covers 4,293 of
8,100 stock targets, with all targets for `00`–`52`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `53`–`56` (`RegTon03`, `Rock01`, `Rock02` and `Rock03`) have all
81 stock targets per kit. Two velocity-112 sessions were repeated after an
xrun. Seven-second windows recovered 15 drum and three percussion tails.
The retaken attacks matched above 0.99938 and the last active bin ended
3.45 seconds after Note On. The 14 accepted sessions recorded zero xruns
and zero dropped MIDI events at 44.1 kHz and 512 frames. Each pair of kits
differed in 12–23 of 25 velocity-80 attack comparisons at a 0.95
correlation threshold. The capture audit covers 4,617 of 8,100 targets,
with all targets for `00`–`56`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `57`–`60` (`Rock04` through `Rock07`) have all 81 stock targets per
kit. Seven-second windows recovered five drum tails. Their attacks matched
above 0.99966 and the last active bin ended 2.70 seconds after Note On.
Each kit pair differed in 6–20 of 25 velocity-80 attack comparisons at a
0.95 correlation threshold. All 13 sessions had zero xruns and zero dropped
MIDI events at 44.1 kHz and 512 frames. The capture audit covers 4,941 of
8,100 stock targets, with all targets for `00`–`60`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `61`–`64` (`Rock08` through `Rock11`) have all 81 stock targets
per kit. Retakes recovered nine drum tails and one percussion tail. One
target needed a nine-second window after a seven-second retake. The
retaken attacks matched above 0.99964 and the last active bin ended 6.80
seconds after Note On. Each pair of kits differed in 11–20 of 25
velocity-80 attack comparisons at a 0.95 correlation threshold. All 14
accepted sessions had zero xruns and zero dropped MIDI events at 44.1 kHz
and 512 frames. The capture audit covers 5,265 of 8,100 stock targets,
with all targets for `00`–`64`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `65`–`68` (`Rock12` through `Rock15`) have all 81 stock targets
per kit. Four batches overlapped pattern playback and were repeated after
sending MIDI Stop. Seven-second windows recovered ten drum tails from
the clean batches. Their attacks matched above 0.99915 and the last active
50 ms bin ended 3.60 seconds after Note On. Each kit pair differed in 15–22
of 25 velocity-80 attack comparisons at a 0.95 correlation threshold. All
13 accepted sessions had zero xruns and zero dropped MIDI events at 44.1 kHz
and 512 frames. The capture audit covers 5,589 of 8,100 stock targets,
with all targets for `00`–`68`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `69`–`72` (`Rock16`, `RoomKit1`, `RoomKit2` and `Samba`) have all
81 stock targets per kit. Seven-second windows recovered fourteen drum tails
and one percussion tail. Their attacks matched above 0.99915 and the last
active 50 ms bin ended 2.95 seconds after Note On. Each kit pair differed in
21–23 of 25 velocity-80 attack comparisons at a 0.95 correlation threshold.
The 14 accepted sessions reported zero xruns and zero dropped MIDI events at
44.1 kHz and 512 frames. The capture audit covers 5,913 of 8,100 stock targets,
with all targets for `00`–`72`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `73`–`76` (`Solid1`, `Stndrd1`, `Studio01` and `Studio02`) have all
81 stock targets per kit. Seven-second windows recovered three drum tails
and four percussion tails. Their attacks matched above 0.99896 and the last
active 50 ms bin ended 2.60 seconds after Note On. Each kit pair differed in
11–19 of 25 velocity-80 attack comparisons at a 0.95 correlation threshold.
The 13 accepted sessions reported zero xruns and zero dropped MIDI events at
44.1 kHz and 512 frames. The capture audit covers 6,237 of 8,100 stock targets,
with all targets for `00`–`76`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `77`–`80` (`Studio03`, `Techno01`, `Techno02` and `Techno03`) have
all 81 stock targets per kit. Seven-second windows recovered eight drum
tails. Their attacks matched above 0.99923 and the last active 50 ms bin
ended 2.90 seconds after Note On. Each kit pair differed in 20–25 of 25
velocity-80 attack comparisons at a 0.95 correlation threshold. The 13
accepted sessions reported zero xruns and zero dropped MIDI events at
44.1 kHz and 512 frames. The capture audit covers 6,561 of 8,100 stock
targets, with all targets for `00`–`80`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `81`–`84` (`Techno04`, `Techno05`, `Techno06` and `Techno07`)
have all 81 stock targets per kit. A 27-take batch with repeated xruns
was split across the follow-up sessions. Seven-second windows also recovered two
drum tails. Their attacks matched above 0.99946 and the last active 50 ms
bin ended 2.95 seconds after Note On. Each kit pair differed in 22–25 of
25 velocity-80 attack comparisons at a 0.95 correlation threshold. The
14 accepted sessions ran at 44.1 kHz with zero xruns and zero dropped MIDI
events. Eleven used 512 frames and three used 1,024 frames. The capture
audit covers 6,885 of 8,100 stock targets, with all targets for `00`–`84`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `85`–`88` (`Techno08`, `Techno09`, `Techno11` and `Techno12`)
have all 81 stock targets per kit. Seven-second windows recovered six drum
tails and one percussion tail. Their attacks matched above 0.99891 and the
last active 50 ms bin ended 3.90 seconds after Note On. Each kit pair differed
in 21–25 of 25 velocity-80 attack comparisons at a 0.95 correlation threshold.
The velocity-48 session for `88` was repeated after one xrun. All 13
accepted sessions ran at 44.1 kHz and 1,024 frames with zero xruns and zero
dropped MIDI events. The capture audit covers 7,209 of 8,100 stock targets,
with all targets for `00`–`88`.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

Programs `89`–`99` add all 891 remaining stock targets at velocities 48,
80 and 112. Seven-second windows recovered 22 drum tails and ten percussion
tails. Their aligned attacks matched above 0.9866, and the last active
50 ms bin ended 4.45 seconds after Note On. The 36 accepted sessions at
44.1 kHz and 1,024 frames reported zero xruns and zero dropped MIDI events.
The archive audit verified the selection events, WAV hashes and complete
windows for all 8,100 targets across programs `00`–`99`.

Every pair among the 100 programs differed on at least one of five drum
pads at velocity 80. Across the 4,950 kit pairs, the distinguishing attacks
had correlations below 0.95 over the first aligned 60 ms. This checks the
hardware response to program selection. The emulator comparison still
requires the reconstructed assignments and stock processing.

Use `tools/preset_capture.py --profile dry` to help identify the sounds already
assigned to a factory program. The timeline reloads the factory program,
selects each pad through properties 37 and 38 and applies the same neutral
controls as the dry indexed corpus. The MIDI batches leave property 39
untouched, so each note still uses the temporary program's factory sound
assignment. The manifest records this as `preset-dry`, including the pad
settings by layer. Use these takes for sound matching and keep the earlier
stock passes for mix and effects comparisons.

Use the NumPy-based matcher with the parent of the indexed capture sessions
and one or more preset-dry manifests from the same reference unit.

```sh
python3 tools/match_preset_audio.py build/local/captures \
    build/local/captures/preset-00-dry/extracted/manifest.json \
    > build/local/preset-00-matches.json
```

The matcher verifies take hashes and uses indexed takes with the same
capture controls and velocity. Bass comparisons also require the same note.
It aligns the first 60 ms of the attack, then measures the following 60 ms
at the same offset. Around each best whole-frame offset, band-limited
interpolation refines the alignment to a sixteenth of a frame. It reports
the number of compared indices per probe,
the strongest candidate and every index that reaches the correlation
threshold in the audible windows. A detected, unclipped attack can be
used for identification when the capture ends during its full decay. Gates
that end within the comparison window and attacks that cannot be separated
from the pre-roll leave that attempt unscored. The pad-level result intersects
the candidates across comparable takes. A repeat can supply a missing
comparison at the same note and velocity. Any still-uncompared note and
velocity probe leaves the assignment unresolved. Use the longer stock and
dry windows for audio qualification.

Use `--layer bass` to compare only the bass probes across mixed sessions.
To hold the program gain fixed, repeat a dry preset capture with
`--profile dry --layer bass --reference-index 625`. This selects the
candidate in the temporary edit buffer and labels the result
`preset-indexed`. Run the matcher on the original dry preset manifest
with `--layer bass --same-program`. It requires the same program, pad,
channel and note in addition to the normal controls. Keep using the
kit-00 references for absolute level estimates.

With four or more distinct usable recordings on each side, the report
also compares aligned means and alternating halves. It excludes shared
hashes from the indexed set. All attacks must match the first factory
attack at the requested threshold for these averages to be reported.
The second window keeps the attack alignment. These diagnostics leave
the individual scores and the candidate intersection unchanged.

To estimate program levels relative to the calibrated bass level of kit
`00`, pass the resulting match report to the firmware gain lookup.

```sh
python3 tools/fit_kit_levels.py build/local/firmware/sr18-v1.02.ldr \
    build/local/preset-00-matches.json --bass-reference-level 84
```

The optional `bass_estimates` section lists only measured programs with
one gain-compatible index. For each, `residual_db` is the observed median
offset minus the nearest achievable header gain. Verify that difference
with firmware playback before adjusting a source.

The matcher reuses the indexed source's centered power and mean for both
windows on the sixteenth-frame grid. Across 108 dry pad and bass takes from
kits `85`–`88`, this reduced the matching run from 207 to 91 seconds on one
pinned host CPU. The compared indices, candidate ordering, aligned offsets
and final pad assignments agreed. The largest correlation difference was
below `3e-12`.

In the initial whole-frame comparison of program 00 at velocity 80, the dry
kick and snare matched indices 1 and 92 with correlation above 0.9999. Bass note 52
matched index 600 above 0.9997 after selecting the bass program explicitly
on channel 1. Additional dry captures at velocities 48 and 112 narrowed
five of nine multi-candidate pads to one index each. Drum pad 9 matched both
285 and 312 at velocity 80 and matched 312 at 112 with correlation above
0.9999. Percussion pads 3 and 12 retained multiple candidates, while pads
5 and 8 had no common candidate at the recorded velocities. The three
velocity comparisons used the available indexed corpus and the same OCTA
input settings.

The fractional-frame comparison of new dry captures for programs `01`–`03`
found one candidate for 37 of their 75 drum, percussion and bass assignments.
Another 35 had multiple candidates and three had none. Fresh indexed bass
takes at note 60 and preset retakes at velocities 48 and 112 left indices
600, 603 and 615 as the single matching bass candidates for `00`, `02` and
`03`, respectively. Both 602 and 606 matched `01`. The revised comparison
matches the program `00` snare to both 85 and 92. The dry recordings retained
kit-specific layer gain. For example, the individual percussion matches
in program `01` were 5.22 dB below the indexed reference, while the drum
matches were within 0.03 dB. Stock mix and effects comparisons remain open.

Rechecking bass note 60 at velocity 80 against all 50 requested bass indices
returned the same candidate sets for programs `00`–`03`. The gain check and
the additional notes and velocities still give `600` for `00`, `602` or `606`
for `01`, `603` for `02`, and `615` for `03`.

Programs `00`–`09` had a separate velocity-80 pass with the three master
effects bypassed. It kept the factory pad envelope and filter. The first pass
compared 270 targets at 44.1 kHz and a 2,048-frame JACK period. The dry passes
identified sounds at the same sensitivity settings. Follow-ups used
velocities 48 and 112 for open sound assignments, and longer windows for
unfinished bypassed tails. The additional dry notes were held for 700 ms.

The 1,024-frame retakes brought the effects-bypassed set to 270 usable
targets, covering all 24 pads and three bass pitches in each program. The
25 additional dry sessions supplied 178 usable targets of 188. All 48
sessions passed the 44.1 kHz capture checks with zero xruns and dropped
MIDI events. In 24 matched retakes, the recorded onset was 67.48–70.48 ms
earlier at 1,024 frames than at 2,048 frames. These comparisons measure the
change between capture settings and leave absolute calibration open.

Across the three dry velocities, 222 of 250 assignments had one
gain-compatible sound index, 13 had several and 15 had none. The
effects-bypassed recordings gave 187 unique level, pan and integer tuning
fits. In 174 of those cases, the sound index was also unique. The local
100-slot program image now contains 1,389 fitted drum and percussion
pads across 81 programs. All 997 PCM records, including the 57 looped
records, are byte-identical to the preceding image.

The independent comparison recorded one drum pad and one percussion pad
per program with 160 ms and 410 ms holds. The image was frozen after testing
Decay 0 and 99 against the previous recordings. On 20 new strikes, 15 met
the attack RMS and dominant-octave limits, 17 met the 1 dB decay limit, and
14 met all three. The program `09` percussion pad 10 replay was about
5.2 dB too loud. Applying the stored-gain correction to index `492` gave
at most 0.036 dB attack RMS error and 0.168 dB decay error across three
fresh strikes at velocities 48, 80 and 112.

Five additional dry bass strikes covered programs `00`, `02`, `03`, `04`
and `05` at pitches and velocities already present in the bank. A diagnostic
image uses the recovered assignments and estimates of the dry program level.
With all bass records loadable, the unmodified firmware played all five
notes using MIDI program selection. Four met the attack limits and three
also stayed within the decay limit. The release and the stock settings
remain open for these bass programs.

The 240 velocity-80 drum and percussion pairs from the physical unit
compare the stock mix with all master effects bypassed. Of those, 204
differed by more than 0.5 dB in first-60-ms RMS on at least one channel.
The stock effect settings still require firmware replay comparisons.

The velocity-80 dry screen for programs `10`–`12` recorded 81 usable takes
at 44.1 kHz with a 512-frame JACK period, zero xruns and zero lost MIDI
events. Both OCTA-CAPTURE inputs used sensitivity index 28. After alignment
and the layer gain fit, 44 of 75 assignments had one candidate, 25 had
multiple candidates and six had none. Bass notes 43, 52 and 60 gave index
`623` for program `10`, `624` for `11`, and `622` or `625` for `12`.
The remaining candidates need further velocities or tuning comparisons.

Six follow-up sessions recorded 66 usable takes at velocities 48 and 112
for the unresolved pads. All sessions used 44.1 kHz and a 512-frame JACK
period. Each had zero xruns and zero dropped MIDI events. Combining them
with the velocity-80 takes raised the number of single candidates from 44
to 60 of 75. Seven assignments had multiple candidates and eight had no
common candidate. The 16 additional single candidates were percussion pads.
For the bass in program `12`, index `625` matched notes 43, 52 and 60 at
velocity 112. Two velocity-48 comparisons fell below the 0.995 threshold.
At sensitivity index 52 on both OCTA inputs, 12 further takes compared
notes 52 and 60 with indexed sounds `622` and `625` at velocity 48. Index
`625` matched all four factory attacks above 0.99967. Their second 60 ms
window correlations ranged from 0.93848 to 0.99059. The assignment remains
open under the two-window threshold. These sessions had zero xruns, zero
dropped MIDI events and a peak of −25.30 dBFS. Readback confirmed sensitivity
index 28 on both inputs after the sessions.

Two new runs at sensitivity index 52 recorded 32 usable repetitions each
for indexed sound `625` and program `12` at note 52 and velocity 48. After
fractional-frame alignment, the odd and even half-averages within each
run correlated at 0.99738 or higher in the second 60 ms window. The two
full averages correlated at 0.99994 in the attack and 0.95896 in the
second window. In 10 ms bins the correlation stayed above 0.99958 through
70 ms. The 70–80 ms bin dropped to 0.79235 with RMS levels of −85.09 dBFS
for the indexed sound and −75.33 dBFS for the kit. The repeat averages
retain the difference after reducing take-to-take variation. Both
sessions ran at 44.1 kHz and 512 JACK frames with zero xruns and zero
lost MIDI events. The preamp readback and JACK period were restored.

Dry takes of drum pads 1 and 2 matched firmware multisample indices `46`
and `135` in program `13`, and `16` and `77` in program `14`. At each of
velocities 48, 80 and 112, each take had one match among 582 or 583 compared
indices. The lowest correlation across the two 60 ms windows was 0.99953.
Relative to program `00`, the measured drum layer gains fit firmware program
header levels `99` and `76` for programs `13` and `14`, respectively.

A diagnostic ROM used those assignments and separate indexed recordings to
play both pads in each kit through firmware 1.02. The ROM was frozen before
recording two additional hardware takes per pad at velocity 80. At 44.1 kHz,
the two aligned 60 ms windows differed by at most 0.101 dB RMS per channel,
with waveform correlation above 0.9989. This comparison covers the first
120 ms under dry settings. Full tails, other velocities and the stock mix
remain to be compared for these pads.

For programs `17` and `18`, the same dry procedure identified firmware
multisample indices `47` and `473` for drum pads 1 and 2 in `17`, and `33`
and `123` in `18`. Each pad had one candidate across velocities 48, 80 and
112, with correlations above 0.9988 across both comparison windows.
Relative to program `00`, the measured drum gains fit header levels `90`
for `17` and `85` for `18`.

The velocity-80 pass for `10`–`18` left the factory pad envelopes and
filters in place and bypassed all three master effects. Seventeen drum
tails needed longer takes. The six retake sessions used 4.3-second windows
and brought the set to all 243 targets with complete tails, covering
all 24 drum and percussion pads and three bass notes per program. The last
active 50 ms bin ended at 4.0 seconds. The additional dry passes supplied
162 usable velocity-80 takes and 76 usable takes at velocities 48 and 112,
with 700 ms or 1,650 ms note holds for the follow-ups. All 35 sessions ran
at 44.1 kHz and 1,024 frames with zero xruns and zero dropped MIDI events.

The dry gain fit gave one sound index for 195 of 225 assignments, several
for 13 and none for 17. Six bass programs had a unique index. Programs
`12` and `15` still have no consistent match across the recorded pitches
and velocities, and `13` has three gain-compatible indices.

The bypassed takes gave 160 unique level, pan and integer tuning fits.
Of those, 150 also had a unique sound index. The combined ROM now has
1,539 fitted drum and percussion pads across 90 programs. It retains all
997 packed PCM records byte for byte, including their 57 loop positions.

A Decay 0 and 99 comparison used earlier recordings to fit pad settings
before the ROM was frozen. Independent velocity-80 takes used 160 ms and
410 ms holds on one drum pad and one percussion pad per program. All 18
takes met the attack RMS and dominant-octave limits, with worst errors of
0.204 dB and 0.194 dB in the aligned 60 ms windows. Thirteen also met
the 1 dB decay limit. Drum pad 1 in both `13` and `14` still had audible
hardware tails after the corresponding emulator output had ended.

Six independent dry bass takes used pitches and velocities already in the
bank, with 1,250 ms holds. The original firmware played all six through
MIDI program selection. Four met the attack limits and five met the
0.5-cent dominant-partial pitch limit. The largest bass pitch error was
0.904 cent on `14`. All six exceeded the decay limit, with their largest
errors in the first 50 ms window from Note Off. Both independent sessions
recorded zero xruns and zero dropped MIDI events at 44.1 kHz and 1,024
frames. JACK returned to 64 frames with its original routes and OCTA-CAPTURE
sensitivity index 28 on inputs 5 and 6.

The six bass programs were repeated at 1,250, 850, 1,650 and 1,250 ms
per note, with velocity 80. All 24 takes passed the recording checks at
44.1 kHz and 1,024 frames. JACK returned to 64 frames with the original
routes and preamp levels. The [release comparison](../tools/release_audio.py)
uses the mean power from 250 to 50 ms before Note Off as the reference
for a centered 10 ms stereo RMS envelope. It interpolates the first
−6 dB crossing sustained for 30 consecutive 1 ms measurements.
With attack alignment, 12 of 24 crossings agreed within 1 ms. The largest
difference was 7.09 ms. These are relative diagnostics pending independent
transport calibration.

In the first 100 ms after Note Off, 16 pairs had at least one channel
at or above −80 dBFS. Their largest channel errors ranged from 1.79 to
18.01 dB. All three later windows through 750 ms were below threshold.
This screen uses the longer qualification windows, so a brief release
that registers in a 50 ms window can fall below threshold here.

The first six captures supplied gain corrections of +0.6985 dB for the
packed anchor of index 605 and +0.6884 dB for 587. With only these two
source gains changed, the original firmware met the attack RMS and
dominant-octave limits on all 24 new takes, up from 16. The eight affected
notes had at most 0.005 dB attack RMS error and 0.008 dB RMS error in
the 200 ms sustain reference. The corrected replay still exceeded 1 dB
in all 17 audible first release windows. Program 14 also differed by up
to 2.24 dB in the sustain reference.

Against the 243 stock captures at the same input sensitivity, 171 bypassed
takes differed by more than 0.5 dB in first-60-ms RMS on at least one
channel. This included all 108 drum pads and 27 bass notes, and 36 of the
108 percussion pads. The stock effects remain to be compared with firmware
playback.

For programs `19` and `20`, the velocity-80 dry screen covered every drum
and percussion pad and bass notes 43, 52 and 60. At a correlation threshold
of 0.995, the 50 assignments yielded 35 single candidates, 12 ambiguous
assignments and three without a match. Layer gain fits narrowed four more.
Against program `00` drum level 98, the inferred drum/percussion header
levels were `88/90` for `19` and `90/75` for `20`. All three bass pitches
pointed to index `590` in `19` and index `593` in `20`.

The 22 further percussion takes at velocities 48 and 112, combined with
the velocity-80 comparison and gain fit, gave 47 single candidates across
the two programs. In both programs percussion pads 2, 4, 7 and 8 narrowed
to indices `420`, `431`, `409` and `409`, respectively. Both pad-6 assignments
remain open. On four velocity-80 retakes per program, index `424` matched
their first 60 ms above 0.99926, with lower and varying late-window scores.
For percussion pad 11 in program `19`, index `422` matched at velocities
48 and 112 and in three of four velocity-80 retakes. Two velocity-80
recordings across the original screen and retakes remain unexplained.

All 88 accepted takes ran at 44.1 kHz with a 512-frame JACK period and
OCTA-CAPTURE sensitivity index 28 on inputs 5 and 6. The six sessions
reported zero xruns and zero dropped MIDI events. Two attempted follow-up
sessions at 64 frames reported five and three xruns. The comparison uses
the 512-frame retakes. Full velocity, tail and stock-mix qualification
against firmware playback remains open for both programs.

The velocity-80 dry screen for programs `21`–`24` recorded all 24 drum and
percussion pads and bass notes 43, 52 and 60 per kit. At 0.995 correlation,
the 100 assignments yielded 61 single candidates, 33 ambiguous assignments
and six without a match. Layer gains narrowed eight more to a single
candidate. Against program `00` drum level 98, the inferred drum/percussion
header levels were `94/75`, `96/85`, `96/99` and `94/84`. The bass pitches
pointed to indices `594`, `595`, `596` and `597`, respectively.

The first program `21` session reported one xrun. The retake and the
other three accepted sessions recorded all 108 takes at 44.1 kHz and
512 frames with zero xruns and zero dropped MIDI events. OCTA-CAPTURE
inputs 5 and 6 used sensitivity index 28 for each session.

Another 62 takes probed the 31 open pads at velocities 48 and 112. The
combined comparison gave 90 single candidates, four ambiguous assignments
and six without a consistent match. The remaining ambiguities are percussion
pad 7 in `21` and `23`, drum pad 6 in `23` and drum pad 11 in `24`. Two
seven-second retakes of percussion pad 12 in `21` at velocity 112 captured
the decay. Their attacks correlated with the original at 0.999 and 0.793,
so the assignment remains open. All follow-up sessions recorded zero xruns
and zero dropped MIDI events at 44.1 kHz and 512 frames.

The velocity-80 dry screen for programs `25`–`28` covered all 24 drum and
percussion pads and three bass notes per kit. At 0.995 correlation, 75 of
the 100 assignments had a single candidate, 20 were ambiguous and five
had no match. Layer gain fits narrowed seven more. Against program `00`
drum level 98, the inferred drum/percussion header levels were `80/80`,
`97/98`, `84/99` and `89/82`. Bass notes 43, 52 and 60 pointed to indices
`598`, `591`, `599` and `592`, respectively.

Follow-up takes at velocities 48 and 112 tested the 18 open assignments.
Across all three velocities and the gain fits, 90 assignments had a single
candidate. Percussion pad 7 in `25` and `26`, drum pad 11 in `27`, and drum
pads 11 and 12 in `28` remain ambiguous. Drum pads 3 and 4 and percussion
pad 6 in `25`, and drum pad 4 in `26` and `27`, remain unmatched.

The 12 sessions produced 144 usable takes at 44.1 kHz and 512 frames with
zero xruns and zero dropped MIDI events. A seven-second take replaced the
velocity-48 hit on drum pad 4 in `25` after activity reached the end of
the first window. Both OCTA-CAPTURE inputs used sensitivity index 28, with
a maximum peak of −18.08 dBFS. JACK returned to 64 frames after recording.

Across programs `19`–`28`, the combined dry screen used 405 takes.
The gain fit left one index for 227 of 250 assignments, two for nine
and none for 14. The ten bass programs each had a single index. At
note 60 and velocity 80, the aligned first 60 ms of the original
firmware playback matched the dry recordings used for the fit within
0.17 dB per channel.

The effects-bypassed pass preserved the factory pad controls at velocity
80. Fourteen drum takes needed 6.5-second windows. The ten initial sessions
and six retake sessions supplied all 270 targets with complete tails at
44.1 kHz and 1,024 frames, with zero xruns and zero dropped MIDI events.
Against the stock captures, first-60-ms RMS changed by more than 0.5 dB
on at least one channel for all 120 drum pads, all 30 bass notes and
96 of the 120 percussion pads.

The bypassed measurements resolved level, pan and integer tuning for
205 of the 240 pads. Of these, 198 also had a unique sound index. The
combined image now has 1,737 fitted drum and percussion assignments
across all 100 programs. The other 663 slots still use template data.
The stock recording audit verified all 8,100 hardware targets.

Rebuilding the aligned image gave SHA-256
`1c0686aeb78445d665c1a5f04e7804dbafbdee67f70cbfb30a19688453250965`
with 997 PCM records and 57 loops. Of the same 8,100 targets, 5,232
have explicit playable mappings (2,505 drum, 2,706 percussion and 21
bass). Another 168 bass targets lack a matching key or velocity layer.
The other 2,700 targets lack explicit assignments.

For each program in `19`–`28`, compare one drum and one percussion pad
at decay 0 and 99 against the fitting takes. The fit selected 99 for
16 pads. Freeze the image before recording independent velocity-80
hits with 160 or 410 ms gates and bass note 60 with a 1,250 ms gate.
All 30 new captures had complete tails, zero xruns and no lost MIDI.
Firmware 1.02 on Blackfin `bd41e92` used the image above for both runs.

After onset alignment, 18/20 pads and 10/10 bass notes met the 0.5 dB
RMS and 1.5 dB dominant-band limits in both initial 60 ms windows.
Drum pad 2 in `21` differed by 0.72 dB in the second window. Percussion
pad 4 in `25` played about 5.21 dB too loud in both. Requiring the
1 dB limit in every audible 50 ms window as well left 13/20 pads
and 4/10 bass notes. All ten sustained pitch estimates were within
0.02 cent. For bass in `20`, `22`, `23`, `26`, `27` and `28` the largest
error occurred in the window beginning at note-off (3.89–15.36 dB).
These aligned diagnostics leave timing and stock effects unqualified.

### Bass release against a held note

The 10 ms envelope can fall below its earlier mean during a sustained
note. To isolate the effect of Note Off, use
`release_audio.measure_paired_release(short, held, gate, held_gate)`
separately on each path. Supply stereo float arrays with the same gain,
approximate attack origin and gate positions in frames. Use a second
take at the same program, note and velocity held at least 125 ms longer
after alignment. Only the longer take moves. The 60 ms attack correlation
must reach 0.995 and the difference power from −50 to −25 ms must be at
most 1% of reference power. Search from −20 to +100 ms for a 6 dB drop
relative to the simultaneous held signal in a centered 89-frame window.
Confirm the drop in the next 10 ms. Missing crossings remain unresolved.
This diagnostic leaves the original gate and decay scores unchanged.

For the six programs tested at four durations, pair each shorter note
with the 1,650 ms take. Four of 18 paired crossings agreed within 1 ms.
For programs `19`–`28`, ten fresh 1,650 ms takes supplied the references
for the previous 1,250 ms notes. Five of ten crossings agreed within
1 ms, with firmware minus hardware ranging from −1.16 to +3.02 ms.
The maximum channel RMS error from −50 to −10 ms was 0.151 dB across
these ten notes. All ten exceeded 1 dB from 0 to 10 ms. Both paths fell
below −80 dBFS in the 10–50 and 50–100 ms windows. The short diagnostic
windows expose errors that the longer decay windows can average out.

### Bass release repeatability

Repeat the independent 1,150 ms gates in programs 01, 06, 07, 08, 09
and 15 and the 1,350 ms gates in the program 12 trial. Keep both
scheduled attacks per program. For a third pass move only the Note Off
messages 250 ms later. The four new hardware sessions yielded 28 usable
takes with zero xruns and no MIDI drops at 44.1 kHz and 1,024 frames.
JACK returned to 64 frames, the original routes and sensitivity 28 on
both inputs.

For a hardware-only control, align the two new attacks to the first
hardware capture using the 60 ms matcher. Apply the same 20 Hz high-pass
filter to all three takes. Use `release_audio.compare_gate_repeats` with
the two short takes and the held control. Exclude program 15 from the
acoustic summary because the first attack comparison reached the
six-millisecond alignment boundary and failed the 0.995 threshold.

Across the other 12 pairs, maximum channel RMS variation was 0.008 dB
from −50 to −10 ms. Three pairs differed by more than 1 ms at the
paired −6 dB crossing, with the largest difference at 2.744 ms in
program 12. Of ten audible pairs in the first 50 ms after Note Off,
six differed by more than 1 dB (median absolute error across the ten
1.983 dB, maximum 9.908 dB). No pair reached −80 dBFS at 50–100 ms.
These measurements include MIDI transport and the hardware audio path.

The repeated firmware runs reproduced both complete SPORT0 trace hashes
and both rendered WAV files exactly. Use `first_sport_difference` on
the short and extended `render_sport.decode_trace` results, with the
cycle of the last Note Off byte. All 14 pairs had identical primary
words for 5 ms before that byte. The first difference occurred in slot
zero of a native stereo frame divisible by eight, 111,972–177,252 core
cycles (0.280–0.443 ms) later. The acoustic −6 dB crossing
is measured separately.

With attacks aligned to firmware as in the original scoring, 10 of 12
original and 12 of 12 repeated hardware crossings differed from firmware
by more than 1 ms outside program 15. The observed hardware variation
does not account for every mismatch. Keep the gate and decay limits and
the original scores unchanged.

### Sustained bass in program 14

Index 608 at note 43, velocity 80, repeated from about 325 ms while
the device continued to decay. A separate 1,600 ms dry capture gave
899.212 frames per cycle at 44.1 kHz by interpolating the correlation
peak across twelve cycles. The prior stereo channels correlated at
0.999989. Average the dry channels, retain 1 ms before the detected
attack, and fit the firmware's linear interpolator with a gain of
13.621 dB (including the −0.485 dB correction from the first calibration
take). Choose a packed rate between 25,700 and 27,849 Hz minimizing the
four-cycle period error under the firmware's fixed-point playback step.
Capture and comparison stay at 44.1 kHz.

The rebuilt local image has SHA-256
`aa2e3ca9c38d3d70188b56e3cc4dca14fe692ee11b2f3d53283a1bd4ae7be5bd`.
The mono record uses 38,819 frames at 25,761 Hz with its zero-crossing
loop at frame 36,718. All 996 other PCM payloads and all 8,100 target
mappings remained unchanged. Firmware 1.02 on Blackfin `8010d52` replayed
the same four MIDI notes with both images. Maximum absolute pitch error
fell from 0.923 to 0.019 cent. In complete 50 ms windows ending at least
10 ms before Note Off, the largest RMS error fell from 2.373 to 0.103 dB.

Three independent takes at 1,050, 1,550 and 2,450 ms gave absolute pitch
errors below 0.014 cent and at most 0.248 dB error in those held windows.
The worst 50 ms errors were 4.003, 0.135 and 1.0024 dB respectively,
each at Note Off. Only the middle take met the full decay limit. Both
new hardware sessions used 1,024 frames and logged zero xruns and zero
dropped MIDI events. JACK returned to 64 frames with the original routes
and sensitivity index 28 on both inputs.

### Packed bass programs 29–99

Across 213 dry takes at velocity 80, notes 43, 52 and 60 agreed on a
single index per program. Programs `50`–`99` all matched index 600.
The diagnostic image uses program `00` level 84 as a calibration reference
and selects the closest firmware gain to each program's median offset.
These levels are estimates. In programs `44` and `46`, even level 99
left the first 60 ms about 2.167 dB low. Apply that correction to the
note-60 sources of indices 627 and 626 respectively.

To fit the 71 new program records, average the channels of index 601 at
note 52. Their correlation was 0.999997 and their RMS difference was
under 0.001 dB. The other 994 PCM records retain their original payloads.
The image SHA-256 is
`5a269176379fe0521f9b24462f67cda5135e3a8c6e641326619790a0e608d3e1`.
It has 92 assigned bass programs and 99 playable bass targets. This brings
the mapped total to 5,310 of 8,100. Another 729 targets lack a matching
key or velocity layer and 2,061 lack an explicit assignment.

After freezing this image, record every mapped bass target in programs
`29`–`99` once at velocity 80. The four sessions used gates of 950 ms
(`29`–`40`), 1,050 ms (`41`–`59`), 850 ms (`60`–`79`) and 1,250 ms
(`80`–`99`). All 78 recordings passed the session and raw window checks.
JACK initially denied RR priority 65. The launcher verified callback
priority 15. All four 44.1 kHz sessions logged zero xruns and zero lost
MIDI events at 1,024 frames. JACK returned to 64 frames with the original
routes and both preamps at sensitivity index 28.

Firmware 1.02 on Blackfin `8010d52` played the same MIDI selections. After
attack alignment, all 78 met the two 60 ms RMS and dominant-band limits,
with maximum errors of 0.245 and 0.188 dB respectively. The corrected
programs `44` and `46` stayed within 0.016 dB RMS. The dominant partial
from 250 to 800 ms agreed within 0.493 cent on every note. Of the 28
notes in `29`–`49`, six also met the 1 dB decay limit, as did 36 of 50
in `50`–`99`. All 36 failures peaked in the first 50 ms after Note Off.

For index 600 at note 60 and level 84, pair the shorter dry takes with
the longer references in `80`–`99` in program order, restarting at `80`
for each gate duration. The paired 6 dB crossings agreed within 1 ms for
18/20 notes at 850 ms and 1/10 at 1,050 ms. The largest absolute error
was 2.59 ms. These comparisons leave the stock bass mix, additional
layers, transport calibration and live performance open.

### Additional bass assignments in programs 01–15

Nine earlier bass probes at 2,048 frames had detected onsets about
147–149 ms after the scheduled note, too late for the first three
50 ms RMS bins. Repeating notes 43, 52 and 60 at velocities 48 and 112
on programs `01`, `06` and `08` at 1,024 frames gave 18 usable takes.
Across the three velocities including 80, only index 619 matched `06`.
The earlier seven probes each for `07` and `09` identified 614 and 622.

At note 52, velocities 32, 64 and 96 retained both 602 and 606 for
`01` and `08`. At velocity 127 the lower of the two window correlations
was 0.999996 for `01` against 602 and 0.999802 for `08` against 606.
The opposite pairings scored 0.530 and 0.501. On `15`, fresh measurements
at notes 43, 52 and 60 and velocities 48, 80 and 112 agreed on 632.
The unfinished indexed note 43 at velocity 112 was repeated twice in
4.2-second windows. Both retakes had complete tails.

Program `12` retained 625 at velocity 112 on notes 52 and 60 but failed
the two-window threshold at velocity 48 on both notes. On `13`, all four
additional note-52 velocities retained indices 633, 634 and 635. Both
programs remain unassigned. The 98 assigned bass programs now cover 105
bass targets. Across all layers 5,316 targets have explicit mappings,
777 lack matching layers and 2,007 lack explicit assignments.

Use the measured program gains with kit `00` level 84. After the first
firmware replay, adjust the source gains for 614 at note 60 by +0.728 dB,
606 at note 60 by −0.715 dB and 622 at note 52 by −0.718 dB. The other
994 PCM records stayed byte-identical. The new local ROM SHA-256 is
`77eb36ecfa1a53c0908135c2ecfaaf4a62f56bc5f106b225c62b5e1a58c09b29`.

Two independent 1,150 ms holds per mapped anchor used note/velocity
60/112 for `01` and `08`, 60/48 for `06`, 60/80 for `07`, 52/80 for
`09` and 43/80 for `15`. Original firmware playback met the aligned
attack and pitch limits on all 12. Maximum channel RMS, dominant band
and sustained pitch errors were 0.144 dB, 0.137 dB and 0.413 cent.
Both takes on `06` and the first on `08` also met the decay limit.
All nine other takes had their largest error at Note Off. The session
logged zero xruns and no dropped MIDI at 44.1 kHz and 1,024 frames.
JACK returned to 64 frames with the original routes and both preamps
at sensitivity index 28.

### Bass comparisons within programs 12 and 13

At notes 43, 52 and 60 in program 12, only 625 of the two candidates
622 and 625 matched at velocity 112 (minimum correlation 0.99993).
Both matched at 80. At 48 the second 60 ms window for 625 scored
0.99093, 0.96338 and 0.99531 respectively. Repeating velocity 48 with
both preamps at sensitivity 52 gave eight usable takes per note on
each path. The aligned means scored 0.99979, 0.99766 and 0.99966 in
that window. On note 52 even the two halves of the factory recordings
scored only 0.98051 against one another. The individual comparisons
remain inconclusive. Keep 625 provisional and retain the 98 assigned
programs as the baseline.

Program 13 matched both 633 and 634 at note 28 and velocities 48 and
112. Notes 76 and 84 produced no measurable attack on any of the three
paths. This leaves the two candidates unresolved.

For a private trial of 625 on program 12, set the bass level to 99 and
adjust B625N052 by −0.724 dB using a separate training recording. The
other 996 PCM records stayed unchanged. The trial ROM SHA-256 is
`b4d32d69e35ea738168a227bad7eddc51fef08527b4c873561b1f1d35ab5fb56`.
Two independent 1,350 ms holds at note 52 and velocity 80 gave maximum
aligned RMS, dominant band and sustained pitch errors of 0.005 dB,
0.0063 dB and 0.011 cent with firmware 1.02. The 50 ms window starting
at Note Off exceeded the 1 dB decay limit in both takes, with errors
of 4.681 and 1.150 dB. The 44.1 kHz recording sessions used 1,024 frames
and logged zero xruns and zero dropped MIDI events. JACK returned to
64 frames with the original routes and preamp indices 28 on inputs 5/6.

### Bass index 600 at additional velocities

Start from the 98-program bass image with SHA-256 beginning `77eb36ec`.
The [discrete velocity screen](sound-rom.md#testing-discrete-bass-velocities)
compared dry indexed takes of note 60 at velocities 48 and 112 with 80.
In both 60 ms windows the minimum stereo correlation was 0.999438.
The maximum per-channel departure from linear velocity gain was 0.017 dB.
Two additional slots in multisample 600 reuse the original loop at
these exact velocities. All 997 PCM records, 57 bass loops and program
records stayed unchanged. The trial image SHA-256 is
`b00a8b74cd4e9704eeb96224cf313237ffea310afc29f35bebd2a61bfa0b50e4`.

The stock archive audit found all 8,100 targets across 100 programs.
The trial image maps 5,418 of those targets, including 207 bass targets.
Another 675 lack a matching layer and 2,007 lack an explicit assignment.
These are structural counts. Stock settings and effects still need their
own comparison.

After freezing the image, capture both new velocities once per program
with the factory bass assignment and dry controls. Use a 950 ms gate
for program 00 and 50–65, 1,050 ms for 66–82 and 1,250 ms for 83–99.
All 102 new takes passed the MIDI, image hash, raw audio window, attack,
clipping and tail checks. The three sessions at 44.1 kHz and 1,024 frames
reported zero XRuns and dropped MIDI events. The recorder verified
callback priority 15 after JACK denied priority 65. JACK returned to
64 frames with the original connections and both inputs at sensitivity 28.

Firmware 1.02 on Blackfin `5c23521` played all 102 targets. After aligning
the attacks, the largest errors across the two 60 ms windows were 0.016 dB
RMS and 0.019 dB in the dominant octave. The minimum channel correlation
was 0.99980. The dominant partial from 250 to 800 ms agreed within 0.025
cent in all takes. The 1 dB decay limit held for 25/51 takes at velocity
48 and 11/51 at 112. All 66 failures peaked in the 50 ms window starting
at Note Off. The worst difference was 34.152 dB.

For each shorter gate, pair the notes in program order with the same
velocity in the 1,250 ms group. The dry settings, index, note and program
gain are common to all 51 programs. Use `release_audio.measure_paired_release`
on each path separately. The −6 dB crossing agreed within 1 ms for
1/34 comparisons at 950 ms and 3/34 at 1,050 ms. In all 64 other pairs
the firmware crossed earlier. The median signed difference over all 68
pairs was −1.497 ms and the maximum absolute difference was 1.883 ms.
This measures elapsed gate time from the aligned attack. No hardware
transport delay was added to the emulator.

### Bass velocities across 43 more factory programs

Starting with the index 600 trial above, screen the remaining 50 mapped
program and note combinations at velocity 80 against dry indexed takes
at 48 and 112. Four requests failed the attack or gain screen at
(program, note, velocity) triples (07, 60, 48), (10, 43, 112),
(23, 60, 112) and (25, 60, 112). The indexed take for (15, 43, 112)
was unusable. Leave those five targets open.

The 95 remaining preset targets required 93 distinct additions across
42 multisamples. The minimum two-window correlation was 0.99829 or
better and the largest channel gain error was 0.038 dB. The batch
produced the same plan as the single-key calls. Rebuilding with
`--zero-crossings` reproduced SHA-256
`ab973cd3ef9b752ab3a19bb9cd5133782c66424327eeb5ab86b7c4989eb6bd0f`.
All 997 sample records, their PCM, the 57 bass loops and program tables
remained identical. The stock archive still covers all 8,100 targets.
The trial image maps 5,513, including 302 bass targets. Another 580
lack layers and 2,007 lack explicit assignments.

After freezing the bank, capture each new target in its dry preset
with a 1,150 ms gate and 800 ms after Note Off. Program 29, note 43
at velocity 48 was still above the tail threshold. Replace that take
and the following velocity 112 take with fresh performances allowing
3,000 ms after Note Off. The original session remains flagged. Check
the retained takes individually against the MIDI, image, manifest and
raw stereo windows. The 95 accepted recordings had distinct hashes
outside the indexed screen. All four sessions ran at 44.1 kHz and
1,024 frames without XRuns or MIDI drops. JACK returned to 64 frames,
the four original connections and sensitivity 28 on both inputs.

Firmware 1.02 on Blackfin `dc26e77` played all 95 targets. Use the same
attack alignment and calibration as for index 600. Compare whole-note
RMS over the common aligned interval. Measure decay in 50 ms stereo
windows against the −80 dBFS floor. Keep Note Off fixed relative to
the aligned attack. Counts below are dry comparisons.

| Velocity | Takes | Whole RMS ≤ 0.5 dB | Dominant octave ≤ 1.5 dB | Pitch ≤ 0.5 cent | Decay ≤ 1 dB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 48 | 49 | 48 | 49 | 49 | 17 |
| 112 | 46 | 45 | 46 | 46 | 5 |

Program 05, note 60 exceeded the RMS limit at both velocities, with
errors of 0.703 and 0.706 dB. The same two takes failed the attack RMS
check. The largest pitch error from 250 to 800 ms was 0.495 cent.
Before Note Off, only program 15, note 43 at velocity 48 exceeded 1 dB
in a 50 ms window. All 73 decay failures peaked in the first 50 ms
after Note Off, reaching 21.782 dB. Only 21 takes passed all listed
audio checks together. Stock processing and onset timing remain open.

### Bass capture pre-roll

The fitted WAVs included up to 44 capture frames before the onset bin.
The [pre-roll trial](sound-rom.md#checking-the-bass-capture-pre-roll)
found quiet shared cuts in 34 of 57 looped sources and kept the remaining
23 unchanged. Repacking with zero crossings saved 3,240 bytes and left
5,513 mapped targets. The trial image SHA-256 is
`42cab91daacf6387feb50382503d580e3346726ce22d7674a5cda2c4818c9d67`.
The packed loops kept the same period and PCM. Firmware 1.02 used the
same MIDI bytes and cycle deadlines in both runs.

Use fixed hardware windows for the comparison. Detect both attacks with
`match_preset_audio.load_attack`. Obtain the fractional shift from
`ReferenceAudio([hardware]).compare(rendered, fractional=True)` using
the calibrated polarity. Start the hardware windows at the detected
hardware frame, and the firmware windows at its detected frame minus
that shift. Use the same 20 Hz high-pass filter and nominal Note Off
relative to this origin. A change in firmware onset then leaves the
hardware samples in each window unchanged. This is an attack-aligned
diagnostic. It cannot establish the absolute MIDI transport delay.

Rescore the two prior batches independently using these fixed windows.
At index 600 the 30-frame cut at 32,048 Hz advanced the matched attack by
about 0.96 ms. If windows follow the firmware detector, the apparent
50 ms decay pass count jumps from 36 to 99 of 102. With the hardware
windows fixed, exactly the same 42 takes passed in each image. Median
worst-window error fell from 7.554 to 2.767 dB. Both figures exceed 1 dB.

In the other 95 comparisons the decay pass count rose from 21 to 29.
Six previously passing attacks now missed the 0.5 dB RMS limit in
programs 42, 45 and 46 at both velocities. The worst initial error
reached 1.602 dB. Whole-note RMS still passed for 93 and the dominant
band and pitch passed for all 95. Keep these results separate from the
earlier measurements, whose window origins differ.

The earlier 5.8 and 6.7 second hardware takes of index 600 at velocity 80
also exercised the loop. With the same hardware origin and preceding
loop as release reference, the firmware −6 dB crossing led by 1.79 and
1.63 ms before trimming and 0.77 and 0.45 ms afterwards. After the
cut the maximum held error after 4.9 seconds was 0.510 dB and the
repeat-rate error was below 0.0002 cent. Both first 100 ms release
windows still failed the 1 dB check.

After freezing the trial, record notes 52, 60, 52, 60, 43, 52, 60 and
60 in programs 04, 05, 09, 19, 32, 33, 43 and 50 respectively. Play
velocities 48 and 112 using dry settings. Keep the Note On schedule
identical across the 1,350 and 1,750 ms gates. All 32 independent
hardware takes were complete at 44.1 kHz and 1,024 frames with zero
XRuns and no reported MIDI drops. JACK returned to 64 frames with all
four routes and both sensitivities at 28.

Both images passed whole-note RMS on 28/32 takes and dominant band and
pitch on 32/32. The 1 dB decay count improved from 6 to 12 of 32.
Against the longer controls, the median absolute difference in the
paired −6 dB crossing fell from 2.132 to 0.249 ms. The number within
1 ms rose from 1 to 12 of 16. Both velocities of programs 04 and 32
remained outside tolerance and the worst error was 3.265 ms.

The hardware schedules and firmware input contained the same three-byte
Note Off messages at the planned gates. Within each image the short and
held SPORT0 traces agreed for 5 ms before each short gate. Across images
all 16 first differences occurred at exactly the same native frame and
slot, 112,996–181,092 core cycles (0.282–0.453 ms) after the final byte.
The change in acoustic crossing therefore occurred without shifting
the firmware's first response to Note Off. Physical DIN arrival times
remain unmeasured. Keep the cut optional because of the attack regressions.

### Independent checks of all 34 bass cuts

Freeze both bank hashes before recording. Select each source by index
on bass pad 1 with dry settings and decay 0. Use an 850 ms gate at
velocity 80 except for index 603 on note 60 (velocity 112). The six
takes on note 43, ten on note 52 and eighteen on note 60 used 2,050 ms
windows. Replace the unfinished tail at 633 on note 43 with a separate
4,150 ms take. All sessions used 44.1 kHz and 1,024 frames with zero
XRuns and zero reported MIDI drops. Restore the 64-frame period, four
routes and both input sensitivities at 28 after acquisition.

For rise time, pass each complete normalized stereo recording to
`attack_audio.audible_capture` once. Call `measure_attack(raw, filtered,
expected)` with the scheduled hardware frame or the rendered frame
corresponding to the final UART byte. Use no fractional alignment for
these measurements. Against MyWS `230d610`, the 20 Hz high-pass differed
by less than 1.2e-13 full scale in all twelve files. Onset and both
filtered and raw rise times agreed within 0.000001 ms.

The MyWS search starts 2 ms before Note On. Its first 10 ms RMS window
can already exceed 10% of peak for a fast response. At 588 on note 60,
the uncut firmware and hardware rises were 9.69 and 15.30 ms. Starting
a full RMS window before each detected onset gave 15.43 and 15.32 ms.
Report this second measurement separately and retain the scheduled
comparison. Use the fixed hardware windows above for amplitude,
correlation and pitch.

| Checks passed out of 34 | Original | Trimmed |
| --- | ---: | ---: |
| Scheduled 10–90% rise within 5 ms | 14 | 9 |
| Onset-relative rise within 5 ms | 34 | 32 |
| Both attack windows within 0.5 dB RMS | 30 | 28 |
| Both dominant bands within 1.5 dB | 33 | 33 |
| Both waveform correlations at least 0.995 | 34 | 26 |
| Whole-note RMS within 0.5 dB | 30 | 30 |
| Sustained pitch within 0.5 cent | 34 | 34 |
| Worst audible 50 ms window within 1 dB | 9 | 12 |

Only indices 616 and 633 on note 52 cleared every row after trimming.
Both already passed before trimming. At 633 on note 43 the worst error
increased from 0.06 to 6.77 dB. The onset-relative failures were 620
on note 60 and 628 on note 43. No cut converted a failed source to a
pass across all rows. Keep the original bank as the control and leave
all 34 experimental cuts disabled by default.

### Bass velocity transitions in five programs

Repeat the five unresolved indexed probes with a 1,050 ms gate and
3,100 ms after Note Off. All 13 takes, including the new 632 reference,
had complete tails. None of the five unmatched velocities passed the
shared attack screen against velocity 80. Record a second grid in
increments of eight with a 450 ms gate, then probe every integer in
the interval containing the change with a 400 ms gate.

Use `bass_velocity.screen_transition(paths, index, note, anchors, boundary)`
on the dry indexed manifests. The low and high anchors must lie strictly
outside the two adjacent probe velocities. Require every probe to match
every recording of its expected anchor in both 60 ms windows with
correlation at least 0.995 and linear velocity gain within 0.5 dB on
both channels. Each comparison to the opposite anchor must fall below
0.995 in both windows. Reject offsets at the six-millisecond search
boundary in either direction. This tests the local change between two
adjacent velocities. It does not assign a continuous velocity range.

| Program | Index | Note | Anchors | Last lower / first upper velocity |
| --- | ---: | ---: | --- | --- |
| 07 | 614 | 60 | 48, 80 | 75 / 76 |
| 10 | 623 | 43 | 80, 112 | 110 / 111 |
| 15 | 632 | 43 | 104, 112 | 110 / 111 |
| 23 | 596 | 60 | 80, 112 | 110 / 111 |
| 25 | 598 | 60 | 80, 112 | 110 / 111 |

At 632 one velocity-80 comparison and the velocity-96 comparison
reached the alignment limit against 110. Use the separate velocity-104
probe as the lower anchor and retain both failures. Across 19 matching
comparisons the minimum correlation exceeded 0.99848 and the maximum channel
error was 0.020 dB or less. At 614, velocity 72 fell just below the
second-window threshold against 48. The 75/76 result leaves 72 open.

Record both sides again using dry factory programs and a 950 ms gate.
Compare each preset with its indexed counterpart at the same velocity.
All ten had correlations above 0.9984 in both windows. In program 07
the observed gain exceeded the program level prediction by about
0.71 dB on both sides. The existing velocity-80 source already carries
a +0.728 dB correction. The other eight comparisons agreed within
0.15 dB. The 73 indexed and ten preset recordings at 44.1 kHz and
1,024 frames had no XRuns, lost MIDI events, clipped or unfinished
takes. JACK returned to 64 frames, four connections and input
sensitivities of 28 after each batch.

For a local firmware trial, use only the second grid's velocity-80
references and the single-step indexed probes. Copy each existing
velocity-80 layer to one discrete velocity, 76 for program 07 and 110
for the other four programs. Keep the failed 632 comparison against
the first batch separate. The individual and batch builders produced
the same plan. The packed image SHA-256 was
`3f0a4eaa08e1d7aa8d0fda4b5f6d2a5c7092493116233df316a6bb7673385022`.
All 997 sample records, PCM, 57 bass loops and program tables were
unchanged. The 8,100 standard targets still had 5,513 mappings.

Replay the ten preset notes with firmware 1.02 on Blackfin `07cc9dd`.
The five unassigned velocities produced digital silence in the first
500 ms. For the five assigned velocities, use the fixed hardware
windows from the pre-roll comparison. Maximum whole-note RMS error
was 0.153 dB or less, attack RMS error below 0.158 dB, dominant octave
error below 0.150 dB and pitch error below 0.409 cent. Program 15
reached 1.037 dB in the held portion. All five exceeded 1 dB in the
first 50 ms after Note Off at 950 ms, with errors from 5.946 to
24.179 dB. The bank still needs separate sources for the other sides
of these switches.

### Firmware playback on both sides of five bass switches

The [bass source fit](sound-rom.md#adding-bass-sources-at-the-measured-velocity-switches)
starts with the discrete-layer image from the previous section. Capture
indices 596 and 598 at note 60 and 623 and 632 at note 43 with velocity
112, plus 614 at note 60 with velocity 48. Use dry kit 00, a 7,400 ms
gate and 3,500 ms for release. Store all recorded audio locally.

The first trial at 32,004 and 33,504 Hz for the two new loops used
33,431,120 bytes. The higher-rate candidate at 43,295 and 43,025 Hz
uses 33,512,806 bytes and leaves 41,626 bytes after the last record.
Both fit the 999-entry firmware playback limit. Regeneration of all
three new WAVs reproduced the higher-rate image byte for byte, SHA-256
`2382dcbac2531c948b66572173031650c404be1e5674ad3c2e33d4a9c4ccfc40`.
Of the previous 997 sample records, 995 retained identical headers
and PCM. All packed channels have zero first and last samples and
zero at each stored loop start. Both new loops cross downwards at
the join. The standard grid now has 5,518 explicit mappings including
307 bass targets, 575 missing layers and 2,007 missing assignments.

Replay the earlier ten dry switch probes on both images. All ten now
produce audio. On the higher-rate image the largest whole-note RMS
error was 0.251 dB, both attack windows stayed within 0.253 dB and
the maximum pitch error among nine sustained notes was 0.409 cent.
The one-shot at velocity 75 has no sustained pitch measurement.
Two takes met the 1 dB decay gate. Eight peaked in the window starting
at Note Off, including a 32.387 dB difference for program 25 at 111.

Freeze both hashes before the following independent dry preset checks.
Use firmware 1.02 with Blackfin `07cc9dd` on the higher-rate image.
Compare the original MIDI and raw hardware windows with the manifest
and use the fixed hardware origin for the aligned comparisons.

| Program | Note | Velocities at 3,550 ms gate | Velocities at 1,450 ms gate |
| --- | ---: | --- | --- |
| 03 | 60 | 80 | 48, 112 |
| 07 | 60 | 48, 80 | 75, 76, 112 |
| 10 | 43 | 112 | 111 |
| 15 | 43 | 112 | 111 |
| 23 | 60 | 112 | 111 |
| 25 | 60 | 112 | 111 |

All 16 fresh takes stayed within 0.368 dB whole-note RMS, 0.370 dB
attack RMS and dominant octave error, and 0.538 dB in held 50 ms
windows. Minimum channel correlation across both attack windows was
0.99963. The 14 sustained notes agreed within 0.017 cent. Ten takes
met the 1 dB decay limit. The six failures peaked in the first 50 ms
after Note Off. At the longer gate these were programs 03, 07, 10 and
15. At the shorter gate these were 15 and 23. The largest difference
was 4.319 dB. These tests cover discrete dry velocities. Stock effects,
intermediate velocities and the release errors remain open.

All five indexed and 16 preset takes had distinct hashes and complete
tails at 44.1 kHz and 1,024 frames. No XRuns or MIDI drops were reported.
JACK returned to 64 frames with four routes and both sensitivities at 28.

### Bass key transposition

The starting grid had 575 missing layers. Collapsing repeated program
assignments gave 269 distinct index, key and velocity combinations.
Index 600 accounts for 306 targets across programs 00 and 50–99.
Its old key-60 source did not explain the lower keys. Use the
[discrete key procedure](sound-rom.md#testing-discrete-bass-transpositions)
with a new root at 52. Among the other targets, 78 distinct matches
cover 81 program positions. Across all 81 source-to-key comparisons
including three from 52 to 43 at index 600, the lowest indexed attack
correlation was 0.99593 and the maximum channel error was 0.173 dB.

The first shared-source trial played B632N043 at index 608. The
4,650 ms preset-14 hold differed by up to 2.829 dB in 50 ms windows.
Keeping B608N043 for both indices reduced that error to 0.603 dB.
A 29,075 Hz trial on the new index-600 source left room for a higher
rate. The 41,307 Hz fit and all measured transpositions produced
SHA-256 `59690fff24714ef87769131bfb2f19c07ba18ccaf4dbd2239032972f34aa83a2`.
The ROM retains 998 byte-identical sample records from the five-switch
image. All 999 records fit with 2,922 bytes after the last record.
The grid now has 5,905 explicit positions including 694 bass targets,
188 missing layers and 2,007 positions without explicit assignments.

Freeze this image before capturing the 81 additional program positions
outside index 600. Use dry presets with a 1,050 ms gate and 2,650 ms
of release. Check the raw windows, planned MIDI and ROM hash. Replay
on firmware 1.02 with Blackfin `07cc9dd`. Use the fixed hardware
origin for audio comparison. All 81 produced audio.

| Metric | Within tolerance | Worst absolute difference |
| --- | ---: | ---: |
| Whole-note RMS | 71/81 | 0.754 dB |
| Dominant octave in both attack windows | 81/81 | 0.739 dB |
| Pitch at 250–800 ms | 63/81 | 0.556 cent |
| Held 50 ms windows | 78/81 | 6.634 dB |
| All audible 50 ms windows | 15/81 | 32.189 dB |

Every decay failure peaked in the first window at Note Off. The three
held failures were program 40, index 601 on key 60. All ten whole-note
level failures were on indices 617 and 632. Use this set for calibration
once those differences have been measured.

Raise B608N043 by 0.36 dB for programs 14 and 15. This reduced the
worst whole-note error on the ten earlier root-key checks (including
index 600 controls) from 0.603 to 0.243 dB. Lower B617N060 by 0.72 dB
for program 05. The resulting bank has SHA-256
`0b8c40c1a33aab50fd4ede02c782a2659741651f3cf6011d994c0c2c80ca9ff2`.
Replay the first group of 21, which includes all ten level failures.
The worst whole-note error fell to 0.321 dB. Only four met the full
decay criterion, as before.

Test the smallest slot tuning adjustment separately on key 60 at
velocity 80. Subtract one cent at 608 and 632 and add one cent at
609, 611, 612 and 621. The measured pitch errors reversed sign and
increased in magnitude on all six replays, reaching 0.573 cent.
Discard the adjustment. Keep the original tuning in the calibrated bank.

For independent verification after calibration, capture keys 43, 52
and 60 in programs 05 and 14 at 48 and 112, and in program 15 at 48
and 80. Add keys 43 and 52 at 80 in program 68. Use a 1,750 ms gate
and 2,650 ms of release. Across these 20 takes the largest whole-note
error was 0.316 dB. Both attack windows stayed within 0.359 dB RMS
and 0.375 dB dominant octave error. All held windows stayed within
0.807 dB. Sixteen pitches met the 0.5 cent limit. All four misses
were key 60 in programs 14 and 15, reaching 0.556 cent. Seven full
decays passed. The largest error was 22.433 dB at Note Off.

All 126 new indexed and preset takes had distinct hashes, complete
tails and no clipping. Capture used 44.1 kHz at 1,024 frames with zero
XRuns and zero dropped MIDI events. JACK reported a memory lock warning.
The final check confirmed 64 frames, four routes and input sensitivities
28/28. Live qualification and stock effects remain open.

### Shared bass playback rates

The [key transposition trial](#bass-key-transposition) found errors just
over 0.5 cent at note 60. One cent of slot tuning overshot on all six
probes. Test smaller steps in the sample header. The firmware uses the
same record for several keys, so include the original roots and every
transposed key in the standard grid.

Start with the calibrated image beginning `0b8c40c1`. Set
[`playback_rate_hz`](sound-rom.md#build-a-local-bank)
on the following six records. The direction follows the signed key-60
error. The smaller step at 608 limits the error increase at key 52.
These are playback corrections for the reconstructed PCM. The capture
and comparison rate stays at 44,100 Hz.

| Record | Previous Hz | Trial Hz | Programs |
| --- | ---: | ---: | --- |
| B608N043 | 25,761 | 25,758 | 14, 15 |
| B609N052 | 43,427 | 43,432 | 29 |
| B611N052 | 43,401 | 43,406 | 31 |
| B612N052 | 43,384 | 43,389 | 32 |
| B621N052 | 43,439 | 43,444 | 37 |
| B630N052 | 43,442 | 43,447 | 47 |

Rebuild with zero crossings. Exactly six bytes changed in the 32 MiB
image, each at offset four of a sample header. All PCM, loop points and
8,100 coverage rows stayed identical. The trial SHA-256 is
`ce74f37087478fd4a5698ef875ef8e1c40d2544baa3cea67c9b1b9148416bab9`.

After freezing the image, capture the 50 mapped positions referencing
those six records in program, key and velocity order. Split them into
groups of 17, 17 and 16. Play dry presets with a 1,350 ms gate and
2,650 ms of release. Verify each window against raw stereo PCM and
each event against the MIDI plan. Compare both banks with the same
UART timelines on firmware 1.02 and Blackfin `07cc9dd`. Keep hardware
windows fixed as in the pre-roll trial.

| Check | Original bank | Trial bank |
| --- | ---: | ---: |
| Sustained pitch within 0.5 cent | 31/50 | 50/50 |
| Maximum pitch error in cents | 0.556 | 0.418 |
| Maximum whole-note RMS error in dB | 0.317 | 0.318 |
| Maximum held 50 ms error in dB | 0.842 | 0.837 |
| Median worst audible window in dB | 5.064 | 4.756 |
| Full decay within 1 dB | 3/50 | 2/50 |

At program 15, key 43, velocities 48 and 80, both banks reached the
264-frame alignment boundary. Retain the readings but treat waveform
alignment there as unresolved. All 19 baseline pitch failures were
on key 60. Every decay failure on either bank peaked at Note Off.

For an independent control, repeat all 18 velocity-80 combinations
with a 1,750 ms gate and 2,650 ms release on the trial bank. All 18
pitches were within 0.417 cent and whole-note RMS within 0.317 dB.
All attack correlations reached 0.9961. The worst held-window error
was 0.810 dB. Only three full decays met the 1 dB criterion.

Compare each 1,350 ms gate against the corresponding held take with
`release_audio.measure_paired_release`. Align only the attacks and
retain the original short gate. Program 15 on note 43 was unresolved
at the search boundary. Of the other 17 comparisons, four were within
1 ms at the −6 dB crossing. Median absolute error was 1.406 ms. The
firmware crossing was 8.050 ms later than hardware at program 14 on
note 43 and 5.918 ms earlier at program 31 on the same key. A common
timing shift cannot bring both into tolerance.

The first long recording and three control renders were interrupted.
The reruns used the original event files. The four completed
hardware sessions produced 68 distinct takes with no XRuns, MIDI drops,
clipping or unfinished tails at 44.1 kHz and 1,024 frames. JACK reported
a memory lock warning. The final check confirmed 64 frames, four routes
and sensitivities 28/28. Keep live, release and stock-effects checks open.

#### Smaller step for program 47

The 43,447 Hz trial lost one decay pass at key 60, velocity 112,
where the worst error rose from 0.937 to 1.175 dB. Rebuild B630N052
with 43,443 and 43,444 Hz while keeping the other five corrections.
Replay the entire third group for both candidates. Both produced
byte-identical stereo WAVs. The affected decay passed at 0.966 dB,
restoring all three original decay passes. All 16 pitch checks in
that group passed within 0.454 cent. Retain the smaller adjustment,
43,443 Hz. The resulting bank has SHA-256
`b56429ab677a9f6a3391b0fe1b9b95225e489dc24e99a4de73693b023a376c06`.
The first two groups use none of the layers linked to B630N052 and
were measured on the initial trial image.

Capture all nine positions of program 47 again at a 1,550 ms gate
and 2,650 ms release. Bind this independent session to the 43,443 Hz
image. Replay against the original 43,442 Hz bank and the new candidate.
Pitch passed on six of nine before and nine of nine afterwards. The
largest absolute error fell from 0.5043 to 0.4544 cent. The same five
decays passed on both runs. Worst held-window error fell from 0.381
to 0.359 dB. All nine hardware takes were usable, with zero XRuns and
zero lost MIDI events. JACK returned to 44.1 kHz and 64 frames with
four connections and both input sensitivities at 28.

### Bass velocities from different anchors

Use the bank beginning `b56429ab` and the
[discrete velocity screen](sound-rom.md#testing-discrete-bass-velocities).
For each request use the archived dry indexed takes at MIDI key 60,
including repeats. In program 31 the existing key-60 layer uses a
key-52 root. Copy its original root and playback settings.

| Program | Index | Anchor | Added velocities |
| --- | ---: | ---: | --- |
| 01 | 602 | 112 | 48, 80 |
| 02 | 603 | 112 | 48, 80 |
| 06 | 619 | 48 | 80 |
| 08 | 606 | 112 | 48, 80 |
| 31 | 611 | 80 | 48 |

All eleven indexed comparisons reached 0.99932 correlation in both
60 ms windows with at most 0.018 dB channel gain error. At index 619,
velocity 112 gave correlations of 0.762 and 0.814 against 48 with
6.424 dB channel gain error. Leave that slot open.

The batch and individual requests produced identical plans and
evidence. Rebuild with zero crossings. The resulting SHA-256 is
`8bbec9e7d317bb871276aabb1dcda0189ebf9c509763f4bc20eadff007091952`.
All 999 sample records retained identical headers, offsets and PCM.
Exactly eight grid positions changed from missing layers to explicit
mappings. The grid now has 5,913 mappings including 702 bass positions,
180 missing layers and 2,007 positions without explicit assignments.

Freeze the image and play all eight added velocities and five anchors
as dry preset notes. Use gates of 1,150 and 1,850 ms with identical Note
On schedules and 4,500 ms capture windows. Replay the same events under
firmware 1.02 with Blackfin `07cc9dd`.

All 26 fresh takes produced firmware audio. Maximum whole-note RMS
error was 0.170 dB and sustained pitch error was at most 0.313 cent.
Across both attack windows the minimum channel correlation reached
0.99729. The largest RMS and dominant octave errors were 0.209 and
0.184 dB respectively. All held 50 ms windows stayed within 0.553 dB.

Nine of 26 full decays met the 1 dB limit, including eight of the
16 newly assigned notes across both gates. Every failure peaked at
Note Off. Program 06 at velocity 80 had the largest error of 10.160 dB
at the longer gate. Compare the short and long controls separately
for each path using `release_audio.measure_paired_release`. Four of
13 paired crossings agreed within 1 ms. The median absolute error was
2.404 ms and the maximum was 3.379 ms.

The hardware recordings had distinct hashes from the indexed inputs.
All 26 matched the planned MIDI and raw windows, with complete tails,
no clipping, zero XRuns and no dropped MIDI events at 44.1 kHz and
1,024 frames. JACK reported a memory lock warning. The final check
confirmed 64 frames, four routes and both sensitivities at 28.

### Shared bass source at key 60

Use the [shared stereo record](sound-rom.md#sharing-the-key-60-bass-source)
for programs 01, 06 and 08. The new image SHA-256 is
`5eb758043d80308b99cf01f08da488f41653b51ec96057c4fd7480fd9e35ae2c`.
It uses 997 records, 996 identical to the previous bank, with 190,166
bytes after the last record. Both channels of the retained loop cross
downwards at the join. All 5,913 mappings survived the change.

At velocity 80 use an 8,350 ms gate in each program. Across all three
hardware pairs and 164 complete windows per pair, the lowest channel
correlation was 0.999976 and the maximum deviation from the attack gain
was 0.008 dB. The initial gains relative to 01 were +1.843 dB in 06
and +4.033 dB in 08. At velocity 48 in all three programs and 112 in
01 and 08, use a 2,650 ms gate. The four hardware pairs stayed within
0.013 dB over 50 windows with correlation above 0.99992.

Replay all eight notes on both images with identical MIDI and Blackfin
`07cc9dd`. The first render jobs stopped early. Discard the partial
traces and use only the complete reruns. On the shared image all eight
notes stayed within 0.075 dB whole-note RMS and 0.068 cent sustained
pitch error. The previous maxima were 0.145 dB and 0.009 cent.
Two full decays passed on the shared image and one on the previous
image. The maximum error on the shared image was 10.258 dB.

At velocity 48 in programs 01 and 06 the previous image hit the
264-frame alignment boundary. On the new image 06 still hit that
boundary and 01 aligned to a different cycle with correlation as low
as 0.836. A diagnostic search extending to 9 ms found offsets of
284.9375 and 276 frames on the new image, with correlations above
0.99994. Keep the original 6 ms results in the totals.

Repeat all three programs at velocities 48 and 80 with a 1,750 ms
gate. All six comparisons on the shared bank now resolved within the
original alignment window. Maximum whole-note RMS error was 0.079 dB
and pitch error was below 0.007 cent. Two of six decays passed on
each image. The shared source preserves both level and pitch within
tolerance and frees two slots. Release accuracy remains open.

All 14 dry takes matched the planned MIDI and raw stereo windows.
They had complete tails, no clipping, zero XRuns and no MIDI drops
at 44.1 kHz and 1,024 frames. JACK reported a memory lock warning.
The final check confirmed 64 frames, four routes and sensitivities
28/28.

### Low bass comparison at keys 43 and 52

The [two new sources](sound-rom.md#low-bass-repeats-at-keys-43-and-52)
add 16 assignments to programs 01, 06 and 08. The bank maps 5,929 of
8,100 positions, including 718 bass positions. Another 164 lack a
matching layer and 2,007 lack an explicit assignment.

Compare firmware 1.02 against independent dry captures of all 16 new
positions with a 3,350 ms gate. Repeat the six velocity-80 cases at
7,750 ms. The two indexed source takes and all 22 comparison takes had
distinct hashes, complete tails, zero clips, zero XRuns and no MIDI drops.
The extracted windows matched the raw stereo recordings. Across 20
hardware pairs at equal key, velocity and gate, the weakest sustain
correlation was 0.999877 and the largest gain drift was 0.020 dB.

| Firmware comparison | Worst absolute error | Within tolerance |
| --- | ---: | ---: |
| Attack RMS | 0.131 dB | 22/22 |
| Dominant octave | 0.132 dB | 22/22 |
| Whole-note RMS | 0.127 dB | 22/22 |
| Held 50 ms windows | 0.661 dB | 22/22 |
| Sustained pitch | 0.026 cent | 22/22 |
| Release windows | 12.313 dB | 0/22 |

The long program 01 take on key 52 reached the 264-frame alignment
limit with attack correlation 0.97735. Keep its measurements in the
table and exclude it from paired release timing. The other 21 attacks
exceeded 0.99992 correlation. All three valid key-43 pairs agreed on
release timing within 1 ms. The two valid key-52 pairs missed by 4.376
and 3.764 ms. Release level and timing remain unresolved.

JACK ran at 44.1 kHz and 1,024 frames during capture and reported a
memory lock warning. The final check confirmed 64 frames, four routes
and preamp settings 28/28.

#### Offline throughput

Run the release executable on logical CPU 2 of an i5-1135G7 with this
bank, the key-52 short MIDI stream and a populated AOT cache. Stop at
4,800,000,000 cycles (12 seconds at 400 MHz). Include startup in elapsed
time and disable file and JACK audio output. Each invocation loaded
3,112 blocks and compiled zero. Elapsed times were 15.010, 13.391 and
13.681 seconds. The median throughput was 0.877 times real time.
This measures the whole firmware run, including startup. Live callback
deadlines require a separate measurement.

### Percussion pad 7 at indices 408 and 411

For the [shared percussion bank](sound-rom.md#shared-percussion-at-indices-408-and-411)
compare MIDI channel 10, key 67, velocities 48, 80 and 112. Each of two
rounds included six dry hits per index on program 89 (two repeats) and
one hit per velocity for each of 22 factory programs with only master
effects bypassed. All 156 extracted clips had distinct hashes and were
separate from the PCM source. Regenerating the plans reproduced the
event lists including the indexed SysEx writes. The capture checks also
verified the image digest, note events and raw stereo windows.

The initial 250 ms gates exposed a release problem. With the 29 kHz,
860 ms candidate and pad Decay 0 all 66 preset tails missed the 1 dB
limit. Changing only the 22 Decay bytes to 99 on replay brought 62
within tolerance. The remaining four exceeded it near 850 ms. In dry
indexed mode only five of 12 short releases passed. Even between two
hardware repeats of 408 a short release window differed by 4.44 dB.
Keep the short dry gate issue open.

Freeze the longer 24 kHz reconstruction before the second round.
Use 900 ms gates and 1,800 ms windows for dry indexed hits. For the six
pairs of 408 and 411 matched by velocity and repeat, the minimum full
clip channel correlation after alignment was 0.99978. Their largest
audible 50 ms window difference was 0.126 dB. This supports shared
playback at the three tested velocities. It cannot resolve the factory
index or prove bit identity in the original ROM.

Use 450 ms gates and 1,500 ms windows for the independent preset takes.
Replay both groups through firmware 1.02 and render SPORT at 44.1 kHz.
Apply the fixed inverted polarity and +12 dB gain, 20 Hz high pass and
fractional onset alignment. Compare two 60 ms attack windows and 50 ms
level windows audible at or above −80 dBFS on either path.

| Maximum absolute error | 12 dry indexed | 66 bypassed preset |
| --- | ---: | ---: |
| Attack RMS | 0.326 dB | 0.327 dB |
| Dominant attack octave | 0.009 dB | 0.022 dB |
| Whole note RMS | 0.273 dB | 0.281 dB |
| Audible 50 ms windows | 0.348 dB | 0.349 dB |

The maximum post-gate preset error was 0.239 dB. The long dry notes
had already faded below threshold by Note Off. Minimum preset attack
correlation was 0.96457, down from 0.98175 in the shorter reconstruction.
Stock effects, calibrated onset timing and live deadlines remain open.

Both rounds recorded at 44.1 kHz and 1,024 frames with zero XRuns,
dropped MIDI events, clipped takes or unfinished tails. JACK reported
a memory lock warning. Both restoration checks found 64 frames, four
routes and input 5/6 preamp settings 28/28.

### Five additional pad pairs

Freeze the [992-record bank](sound-rom.md#five-further-pairs-of-pad-sounds)
before comparison. Use MIDI channel 10 and velocities 48, 80 and 112.
For each pair, select both indices separately on the same temporary
pad, with dry settings and two strikes per velocity. In a separate
pass leave the preset pad controls intact, bypass the master effects
and use a 450 ms gate. Retain the same window length in both passes.
The table gives the dry reference location and gate. Compare each
pair of hardware recordings at the same velocity and repeat after
fractional onset alignment. Report the lowest full-clip channel
correlation and the largest audible 50 ms level difference.

| Indices | Program and pad | Gate ms | Window ms | Minimum correlation | Maximum dB |
| --- | --- | ---: | ---: | ---: | ---: |
| 149, 150 | 84 drum 9 | 500 | 1,400 | 0.99906 | 0.051 |
| 203, 204 | 45 drum 6 | 2,600 | 3,500 | 0.99929 | 0.063 |
| 216, 218 | 74 drum 6 | 1,350 | 2,250 | 0.99957 | 0.116 |
| 404, 406 | 47 drum 11 | 2,850 | 3,750 | 0.99916 | 0.172 |
| 437, 439 | 45 percussion 12 | 650 | 1,550 | 0.99547 | 0.103 |

Replay the MIDI byte stream through firmware 1.02 with Blackfin
`2d42bd4`. Use the same SPORT calibration, fractional alignment and
audible windows as for indices 408 and 411. Compare the dry takes and
the 21 preset pads separately.

| Maximum absolute error | 60 dry indexed | 63 bypassed preset |
| --- | ---: | ---: |
| Attack RMS | 0.175 dB | 0.174 dB |
| Dominant attack octave | 0.061 dB | 0.062 dB |
| Whole note RMS | 0.157 dB | 0.157 dB |
| Audible 50 ms windows | 0.351 dB | 0.757 dB |

No alignment reached the 264-frame limit. Minimum attack correlations
were 0.98473 for indexed playback and 0.98491 for preset playback.
The dry hits had already faded below threshold by Note Off. The largest
post-gate preset difference was 0.720 dB. All comparisons passed these
level and band checks. The measurements leave the original factory
index, untested velocities, stock effects and absolute latency open.

The 123 WAVs had distinct hashes with no overlap with the six fitted
sources. Regenerating all 16 plans reproduced their MIDI events,
including sound selection. The ROM audit checked the raw windows and
the rebuilt image digest. The takes used 44.1 kHz and 1,024 frames.
There were zero XRuns, dropped MIDI events, clipped takes or unfinished
tails. JACK reported a memory lock warning. The final check confirmed
64 frames, four routes and preamp settings 28/28.

### Tuned percussion pad 8

The [pad 8 reconstruction](sound-rom.md#tuned-percussion-pad-8) uses
27 dry references with signed tuning. A first playback test with
an 800 ms source at 14,700 Hz missed the 1 dB tail tolerance on
7 of the 81 new cases. For example, program 39 at velocity 112
fell 9.73 dB short on the left in the 750–800 ms window. Fit a full
second from the same dry source at 12,000 Hz to stay within the
32 MiB image. Freeze the resulting ROM before recording again.

Replay the four MIDI schedules through firmware 1.02, including the
master effects bypass. Use a 450 ms gate, 1,300 ms window and velocities
48, 80 and 112. Apply the existing polarity and 12 dB calibration.
Compare two 60 ms attack windows, whole-note RMS and 50 ms windows
above −80 dBFS on either side of the comparison. Alignment removes
onset delay, so these results leave absolute latency open.

All 81 newly mapped cases passed the level and band checks.
Maximum errors were 0.311 dB for attack RMS, 0.041 dB for the dominant
attack octave, 0.304 dB for whole-note RMS and 0.314 dB across audible
50 ms windows. The maximum after Note Off was 0.257 dB. The minimum
attack correlation was 0.96512. The largest alignment was 39 frames.

Program 01 supplies a separate check on a previously mapped pad
using the same sample with decay 0. It passed the attack and whole-note
level checks. After Note Off at 450 ms the hardware left channel still
reached −79.84 dBFS at 500 ms for velocity 80 and −78.42 dBFS at
550 ms for velocity 112. Firmware playback had already fallen below
−160 dBFS in both windows. Replaying the same MIDI bytes with the
preceding bank reproduced both early cutoffs. That release remains
unresolved. The other existing uses of index 409 still need retesting.

The 84 accepted recordings had distinct hashes with no overlap with
the pilot, source or fitting takes. Rebuilding the image and checking
the MIDI plans and raw PCM windows confirmed the inputs. One pilot
session had an XRun and two later sessions had four incomplete tails
between them. All three sessions were repeated in full. Accepted
sessions used 44.1 kHz and 1,024 frames, with zero XRuns, MIDI drops,
clipped takes or incomplete tails. JACK issued a memory lock warning.
The final check confirmed 64 frames, four routes and preamp settings
28/28. Stock effects and live timing remain open.

### Release of percussion index 409

To isolate the early cutoff on program 01 pad 8, repeat
`--pad-gate-ms` for each desired note length. The planner visits every
gate in the given order for each selected drum and percussion pad.
It schedules all velocities and repeats for that gate before moving
to the next. The bass gate remains independent. Use the MIDI frame
positions in each take to distinguish the gates.

```sh
python3 tools/preset_capture.py build/local/captures/pad8-gates 1 \
  --layer percussion --pad 8 --profile bypass --window-ms 1800 \
  --pad-gate-ms 150 --pad-gate-ms 450 --pad-gate-ms 950 --repeats 2
```

Capture both channels at 44,100 Hz. Replay the same serialized MIDI
stream through firmware 1.02 twice. The test image differs from the
[tuned pad image](sound-rom.md#tuned-percussion-pad-8) in one byte
at `0x1fe7758`, where slot 20 of program 01 changes decay from 0 to 99.
Keep the polarity correction and 12 dB gain fixed. Compare the two
channels after aligning the attack. Use `release_audio.pad_window_errors`
on the common interval, with the scheduled gate length in frames. It
splits the signal at Note Off and includes partial 50 ms windows at
both the gate and the end. The −80 dBFS threshold applies independently
to each channel. A window counts if either signal is audible there.

| Gate | Takes within 1 dB with decay 0 | Takes within 1 dB with decay 99 |
| ---: | ---: | ---: |
| 150 ms | 0/6 | 6/6 |
| 450 ms | 2/6 | 6/6 |
| 950 ms | 6/6 | 6/6 |

Each row covers velocities 48, 80 and 112 twice. At 450 ms only
velocity 48 passed with decay 0. At 950 ms the signal had already
faded before Note Off. With decay 99 the largest error in an audible
window was 0.301 dB, including at most 0.221 dB after Note Off.
This resolves the two early cutoffs in program 01. Decay 99 is a
playback setting supported by the measurements. The test cannot
distinguish all settings that outlast the sample.

The one-second source then failed five tail checks across the 57
untransposed assignments at a 250 ms gate. See the
[longer source](sound-rom.md#longer-source-for-index-409) for the
affected cases and replacement recipe. An exploratory comparison
used programs 01 and 16 from that batch. Keep those results separate
from the following independent checks.

After freezing the longer source, capture two more groups at 350 ms
with 1,650 ms windows. Use pad 7 for programs 33, 43 and 87 and pad 8
for programs 01, 15, 16, 23, 25, 26, 39, 42, 49, 50, 70, 75, 89, 93
and 95. At velocities 48, 80 and 112 all 54 cases passed the level
and band checks. Maximum errors were 0.334 dB for attack RMS,
0.052 dB for the dominant attack octave, 0.327 dB for whole-note RMS
and 0.336 dB for audible 50 ms windows. After Note Off the maximum
was 0.246 dB. The five previously failing cases stayed within
0.183 dB after Note Off. The lowest attack correlation was 0.96276.

Replaying the longer source against the earlier 171 untransposed and
81 transposed recordings covered all 84 assignments of index 409.
All 252 cases passed the level and band checks. The largest error
in an audible window was 0.336 dB and the minimum attack correlation
was 0.96272. The 18 gate sweep cases also passed again, with at most
0.321 dB window error. All 324 WAV hashes were distinct. Only the
54 new recordings serve as an independent check of the final fit.

The captures used bypassed effects at 44.1 kHz and 1,024 frames.
Three attempts at one 27-take group had incomplete tails. The fourth
attempt passed. Accepted captures had no XRuns, MIDI drops, clipping
or incomplete tails. The audit verified raw windows, MIDI events
and the corresponding bank hashes. JACK reported a memory lock
warning. After capture, the period was back at 64 frames with the
four original routes and preamps 28/28. These comparisons leave
stock processing, absolute latency and other velocities open.

### Upper bass keys of index 632

The [source and layer recipe](sound-rom.md#upper-bass-keys-of-index-632)
extends program 15 on keys 52 and 60. Use firmware 1.02, the existing
polarity and 12 dB gain calibration and attack alignment. For the
switch test use dry preset captures at velocities 110, 111 and 112
with a 2,350 ms gate. Also hold both keys for 8,050 ms at velocity
112. All eight takes passed the 0.5 dB attack and whole-note checks,
the 1.5 dB dominant octave check and the 0.5 cent pitch check. The
largest error before Note Off was 0.480 dB in 50 ms windows. All eight
exceeded 1 dB at release, reaching 9.389 dB in the first 50 ms after
Note Off. Keep release and absolute timing open.

The conversion of S306V080 to mono also required checking program
48 drum pad 9. The initial playback was about 5.2 dB too loud even
on the unchanged stereo velocity-112 control. Apply the diagnostic
to factory gain correction on both records. Test the resulting image
(`16303ff6f223e0fcb02e29d555f25d8bab688254191d4ae51a20a1fa8b1d52a2`)
at velocities 48, 80 and 112 twice each. Six neutral pad takes passed,
as did the four lower hits with factory pad settings and master effects
bypassed. Both harder factory hits ended early in the 1,500–1,550 ms
window, with errors of 1.525 and 1.593 dB.

Extend only S306V112 and freeze the new image. Repeat both drum
profiles with gates of 1,950 ms for dry and 2,050 ms for bypass.
All twelve passed with maximum errors of 0.112 dB in the two attack
windows, 0.032 dB over the note and 0.277 dB in audible 50 ms windows.
Also repeat both program 15 bass keys twice at velocity 112 and a
2,650 ms gate. The maximum held error was 0.331 dB and the largest
pitch difference was 0.0074 cent. Release still differed by up to
7.234 dB. These four takes reproduce the unresolved bass discrepancy.

The two verification rounds used 36 distinct WAVs. Verify the raw
windows, MIDI schedules and corresponding ROM digests with the extra
velocities 110 and 111 enabled, then count only 48, 80 and 112 on the
standard grid. Capture used 44.1 kHz at 1,024 frames with no XRuns,
MIDI drops, clipped samples or unfinished tails. JACK reported a
memory lock warning. The final check confirmed 64 frames, four routes
and preamp settings 28/28.

### Matched bass release controls for program 15

Use `release_audio.compare_gate_controls` with the hardware and firmware
short takes, then their respective held controls in the same order. Keep
the [attack alignment](#bass-capture-pre-roll) fixed across the gate.
Each short take is compared to the sustain on its own path. A negative
delta means the firmware reaches −6 dB earlier relative to its attack.
An unresolved crossing on either side leaves the delta unavailable.

On the preceding image, ten velocity-112 comparisons against 8,050 ms
controls reached that threshold 0.59–1.91 ms early. Test a source edit
without moving MIDI events. Cut 18 frames at 43,411 Hz from B633N052
and 43 at 43,893 Hz from B633N060 with `bass_preroll.py`. Both cuts
preserve the packed loop and all retained PCM after the opening zero.
The trial image SHA-256 is
`63ee603401b44fc79fa0f632b0c0bfea421caa7bf18fb68e9e891ce6b47af5fe`.
It has 55,742 bytes free and the standard grid still has 6,012 mapped
targets and 129 provisional ones.

Freeze both images before recording twelve new dry takes at 44.1 kHz.
Play keys 52 and 60 twice at velocity 112 for 1,850 ms and once each
at velocities 111 and 112 for 3,250 and 4,850 ms. Use the latter four
as controls. Replay the same byte streams and cycle deadlines on both
images. Verify raw windows, MIDI and the trial digest with velocity 111
enabled. All takes were usable at 1,024 frames with no XRuns or MIDI
loss. JACK warned about memory locking. Verify 64 frames, four routes
and preamps 28/28 after capture.

| Metric | Previous image | Shorter lead |
| --- | ---: | ---: |
| Median absolute crossing delta, eight pairs | 1.497 ms | 0.782 ms |
| Pairs within 1 ms | 3/8 | 5/8 |
| Worst absolute crossing delta | 5.805 ms | 4.535 ms |
| Maximum held window error, twelve notes | 0.534 dB | 0.409 dB |
| Maximum release window error, twelve notes | 25.313 dB | 15.793 dB |

The two hardware repeats on key 60 crossed at +4.490 and −0.295 ms
relative to the nominal gate after attack alignment. Keep both in the
results. The shorter lead improved all eight short-note release maxima.
On key 52 at 4,850 ms the errors increased from 6.905 to 15.793 dB at
111 and from 3.930 to 10.090 dB at 112. Keep the preceding bank.
Both versions stayed within 0.257 dB for attack RMS and 0.006 cent
for sustained pitch. This comparison does not measure live latency.

### Percussion pad 12 with index 457

Use firmware 1.02, Blackfin `fe21963`, percussion pad 12 on note 80,
channel 10, and velocities 48, 80 and 112. Measure with factory pad
controls and master effects bypassed. Use the same fixed analog gain,
polarity, fractional attack alignment and audible 50 ms windows as in
the preceding pad tests. The [control fit](sound-rom.md#tuned-percussion-pad-12)
used separate 550 and 700 ms gates.

With the initial assignments at a 750 ms gate, 13 of 21 comparisons
exceeded 1 dB in an audible window. One of those recordings, program 48
at 112, still exceeded the tail threshold at the end of the 1,650 ms
window. Exclude it from acceptance. Longer recordings of programs 48,
72 and 94 at 112 confirmed activity through 1,250–1,350 ms.

First try the longer PCM with the third indexed dry take at 112.
Check all nine programs with a 1,050 ms gate and 2,250 ms window.
Twenty of the 21 new assignments passed the level checks. Program 48
at 80 triggered the onset detector at frame 1,188 on low-level input
before the attack. Keep this failure. Both upper velocities on the
untuned programs 08 and 27 fell silent early. Changing only their
decay from 0 to 99 changed exactly two bytes in the image.

At a 650 ms gate all three program 48 velocities passed. In the
1,500–1,550 ms window, three of the six untuned strikes still differed
by 1.04–1.08 dB. Inspect the indexed dry takes there. Relative to
the detected attack, their high-pass filtered mono RMS levels were
−89.28, −89.30 and −88.36 dBFS. Use the first recording in place of
the third to reduce this local excess. Freeze the bank before capturing
all nine programs again with an 850 ms gate and 2,350 ms window.

All 21 tuned cases passed the level checks at 850 ms. Peak whole-note
error was 0.136 dB or less and peak window error was 0.445 dB or less.
However, the two untuned velocity-112 hits differed by 3.51 and 3.18 dB
at 1,800–1,850 ms. The same window of the first dry source had a spectral
peak at 20 Hz after the comparison high-pass. The repeat peaks were
2,580 and 2,560 Hz. The rendered right channel reached −79.5 and
−78.8 dBFS against −83.0 and −82.0 dBFS on the hardware.

Filter the upper source alone and rebuild. Keep the attack detector,
20 Hz analysis filter and −80 dBFS window threshold unchanged. Use new
takes with a 950 ms gate and a 2,450 ms window on all nine programs.

All 27 comparisons passed the level and dominant-band checks. Maximum
absolute error was 0.275 dB for attack RMS, 0.057 dB for the dominant
attack octave, 0.143 dB over the whole note and 0.345 dB across audible
50 ms windows. Minimum attack correlation was 0.96798. The checks cover
levels and bands. Sample identity remains unverified. Absolute onset timing, intermediate
velocities and the original master effects remain open.

The final 27 WAVs were distinct from the other 116 recordings in this
series. Verify extracted windows against the raw stereo recordings,
the MIDI schedules and the rebuilt final ROM digest. Across all sessions
at 44.1 kHz and 1,024 frames there were zero XRuns and dropped MIDI
events. The early unfinished tail was the only unusable capture. JACK
warned about memory locking. After recording, verify 64 frames, four
audio routes and preamps 28/28.

### Drum pad 2 with index 91

Replay programs 57, 59, 61, 63 and 67 on firmware 1.02 and Blackfin
`fe21963`. Send note 38 on channel 10 at velocities 48, 80 and 112.
Bypass master effects and retain the factory pad controls. Use fixed
inverted SPORT gain of +12 dB, fractional attack alignment, the 20 Hz
analysis high-pass and 50 ms windows with a −80 dBFS threshold.

Fit 8,060 stereo frames from the indexed dry take for both trials.
The first image used 6,200 Hz without compensation. All 15 strikes
exceeded the 1 dB window limit. The largest errors occurred at
100–150 or 250–300 ms. Freeze the [second image](sound-rom.md#tuned-drum-pad-2)
with a 7,000 Hz source and linked envelope compensation. Capture a
fresh set with a longer gate. Both rate and compensation changed, so
the comparison measures their combined effect.

| Gate / window (ms) | Note RMS peak (dB) | Audible window peak (dB) | Attack RMS peak (dB) | Dominant octave peak (dB) |
| --- | ---: | ---: | ---: | ---: |
| 850 / 2,100 | 0.2602 | 1.8079 | 0.8230 | 0.0060 |
| 950 / 2,300 | 0.0204 | 0.4158 | 0.0798 | 0.8042 |

All 15 new strikes pass the note, audible window and dominant octave
limits. The worst window is program 61 at velocity 80 at 500–550 ms.
Minimum attack correlation is 0.9222. The level improvement comes with
a larger dominant octave error. The recordings had complete tails,
zero XRuns and zero dropped events at 44,100 Hz and 1,024 frames.
These offline comparisons leave full-band fidelity, effects, other
velocities and live deadlines open.

### Higher storage rate for drum index 91

Build both [overlapping banks](sound-rom.md#overlapping-unused-slots)
before recording. Use the preceding five programs, note 38, velocities
48, 80 and 112, a 1,050 ms gate and 2,450 ms window. Bind the new
hardware plans to the 22,050 Hz image. For comparison replay the same
MIDI bytes at the same cycles with the 7,000 Hz image and score against
the same hardware WAV hashes. Retain the fixed gain and alignment rules
above. The storage rate and retained duration both change.

| Stored Hz | Frames before alignment | Peak note error dB | Peak window error dB | Peak attack error dB | Peak dominant octave error dB | Minimum attack correlation |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 7,000 | 8,060 | 0.02015 | 0.43774 | 0.07889 | 0.81165 | 0.92116 |
| 22,050 | 26,460 | 0.00283 | 0.24786 | 0.00312 | 0.02234 | 0.99754 |

Both images pass all 15 level and dominant octave comparisons. Keep the
22,050 Hz source for its closer attack waveform and smaller errors. The
largest audible window error occurs at 950–1,000 ms in program 57 at
velocity 112. All takes had complete decays with zero XRuns and zero
dropped MIDI events at 44,100 Hz and 1,024 frames. This checks one
sound with effects bypassed. Full-kit and live checks remain open.

### Drum pads 7 to 9 with active decay

Use firmware 1.02 with Blackfin `fe21963`. Record factory programs 44,
54, 58, 60, 62 and 64 on MIDI channel 10, notes 48, 47 and 41,
velocities 48, 80 and 112, master effects bypassed. Keep the same
gain, polarity and fractional alignment as the preceding drum tests.
Use the [tom controls](sound-rom.md#tom-levels-and-decay) fitted on
separate velocity-80 strikes. All recording sessions used 44,100 Hz
with 1,024 frames, zero XRuns and zero dropped events. The three
batches contain 96 distinct usable WAV hashes.

1. Freeze the assignments and record all 54 cases with a 750 ms gate
   and 2,800 ms window. 51 pass. On pad 7 in programs 44, 58 and 60
   at velocity 48 the emulated note exceeds the hardware by
   5.17–5.19 dB. With the two layer-level edits the same 54 recordings
   all pass. This second comparison reuses the diagnostic recordings.
2. Record all seven assignments using 272 or 273 at all three
   velocities. Use pad 7 in programs 41, 42, 44, 48, 58 and 60 plus
   pad 8 in program 48. At a 1,150 ms gate and 2,100 ms window all
   seven velocity-48 cases pass. At 80 and 112 the ends of the stored
   samples fall short on program 41 pad 7 and program 48 pad 8.
   The largest audible window error reaches 5.62 dB.
3. Freeze the longer PCM records. Repeat these 21 cases with a
   1,250 ms gate and 2,200 ms window. All pass. Peak whole-note RMS
   error is 0.028 dB, peak audible 50 ms error 0.183 dB and dominant
   octave error 0.029 dB or less.


Replay the first batch with the longer image, using the same event
bytes and hardware reference hashes. All 54 pass. Peak whole-note
error is below 0.084 dB, peak audible window error below 0.406 dB,
peak attack RMS error below 0.098 dB and dominant octave error below
0.082 dB. The original three velocity-48 observations informed the
correction. The third batch provides the independent check of those
records. These runs leave effects, other velocities and real-time
behavior open.

### Six more tom groups

Freeze the [18 additional assignments](sound-rom.md#six-more-tom-groups)
for programs 43, 45, 56, 57, 67 and 73 before recording. Repeat the
preceding MIDI and analysis settings with a 750 ms gate and 2,800 ms
window. Each program has nine strikes. All 54 WAV hashes are distinct
and separate from the control fits and indexed dry recordings.
OCTA-CAPTURE inputs 5/6 at gain 28/28 and 44,100 Hz with 1,024 frames
reported no XRuns, MIDI drops, clipping or incomplete tails. Restore
64 frames and verify both gains and the four JACK connections.

Replay firmware 1.02 with Blackfin `fe21963` and the frozen image.
All 54 bypass comparisons pass. Peak absolute errors across the batch
are below 0.314 dB for whole-note RMS, 0.668 dB for audible stereo
50 ms windows, 0.465 dB for attack RMS and 0.726 dB for the dominant
octave. This checks the three measured velocities with effects bypassed.

Run the twelve-strike live probe with this image on a separate JACK
dummy server at normal speed, 44,100 Hz and 64 frames. JACK warned
that memory locking failed. The client preloaded 767 additional native
blocks and needed zero preparation periods. All 28 MIDI events arrived.
Of 4,847 periods, 1,216 lacked audio. There were nine XRuns and 458
over-budget renders. Render p99 was 1,911 µs and the maximum was
2,592 µs against a 1,451 µs deadline. All twelve attacks crossed 0.0001
within 100 ms, six within 5 ms. Logical MIDI-to-audio p99 was 13.036 ms
and the maximum was 13.061 ms. Live qualification remains open.

### Mixed factory programs with active decay

Use the [26 assignments](sound-rom.md#mixed-factory-programs-with-active-decay)
with firmware 1.02, Blackfin `955a4cb` and the preceding drum
comparison settings. Send MIDI on channel 10 at velocities 48, 80 and
112 with effects bypassed. Capture OCTA-CAPTURE inputs 5/6 at 44,100 Hz,
gain 28/28 and 1,024 frames. The recorder requested real-time priority
through the launcher after JACK client scheduling warnings. Verify the
capture plan, image hash, MIDI events, raw audio and extracted WAVs for
each accepted session. Keep all recordings local.

Start with a 750 ms gate and 2,800 ms windows. One of the last two
50 ms bins on program 01 pad 8 velocity 80 exceeded the tail threshold. Replace all nine program 01 takes with a
3,600 ms window and the same gate. The resulting set contains 78
distinct references. The first image passes 65. Five misses occur on
program 40 pads 1 and 8, three on 72 pad 1, three on 96 pad 8 and two
on 98 pad 3.

Check the [corrections](sound-rom.md#corrections-from-longer-windows)
on new strikes recorded after freezing each revision. Include two
already assigned pads using the same PCM to catch regressions.

| Image prefix | Program and drum pads | Gate / window ms | Pass |
| --- | --- | ---: | ---: |
| `8232fd1b` | 40 pads 1 and 8 | 1,100 / 2,600 | 6/6 |
| `965052db` | 72 pad 1, 96 pads 8 and 9, 98 pad 3, 99 pad 6 | 1,100 / 2,600 | 9/15 |
| `0b9b6fa5` | 72 pad 1, 96 pads 8 and 9, 99 pad 6 | 1,250 / 2,800 | 12/12 |

The middle trial exposed a gain error on program 99 pad 6 and a
short tail on 72 pad 1. Both use J0060240. The soft strike on each
program 96 pad also missed. After correction the 21 independent
checks across all changed pads pass. Peak whole-note error is below
0.241 dB, peak audible 50 ms error below 0.698 dB, peak attack RMS
error below 0.481 dB and dominant octave error below 0.810 dB.

Replay all 78 original comparisons with the last image. Match the
hardware WAV hashes and the original firmware UART schedules. Only
programs 40, 72, 96 and 98 change rendered WAV hashes. All 78 pass
the three drum checks. Maximum whole-note RMS error is 0.384 dB or
less, audible 50 ms error below 0.976 dB and dominant octave error
below 0.858 dB. The 13 original misses informed the corrections, so
use the separate strikes above to assess those changes. Across the
23 sessions the recorder reported zero XRuns and no MIDI drops.
Of 120 distinct recorded WAVs, 119 passed capture checks. Restore the
64-frame period and verify the four JACK connections and both gains
after each batch.

Measure 10–90% rise with `attack_audio` on the full stereo streams,
using the scheduled hardware frame and final firmware UART byte.
The emulator responds earlier on all 78 strikes. The scheduled rise
comparison passes 73 of 78 at 5 ms. Misses occur on program 40 pad 1
at all three velocities, 96 pad 8 at 80 and 98 pad 3 at 112. The
largest difference is 6.327 ms on that last case. There the emulator
onset occurs 1.020 ms after the final byte. The first 10 ms RMS
window already contains most of the attack. Measured from one full
window before each detected onset, the two rise times are 7.686 and
7.679 ms. All 78 onset-relative rise errors are below 1.733 ms.
Keep the scheduled misses open. This experiment does not qualify
fixed-offset timing, live performance, stock effects or other velocities.

### Bass roots for programs 33, 35 and 36

The [four new roots](sound-rom.md#bass-roots-for-programs-33-35-and-36)
change exactly 12 targets from missing to mapped after resolving sample
indices to record names. The 100-program grid now contains 6,246 mapped
targets, 150 missing layers, 129 shared PCM cases and 1,575 targets
without explicit assignment. Coverage counts describe routing only.

Record independent dry factory notes through inputs 5 and 6 at 44,100 Hz
with preamps at 28. Use 2,350 ms gates at velocities 48, 80 and 112,
then 8,050 ms at 80. Leave 3,150 and 3,400 ms respectively for release.
All 16 hardware takes have complete tails and distinct hashes outside
the fit set. Recording at 1,024 frames had zero XRuns and zero dropped
MIDI events. Restore the four JACK connections and 64-frame period.

Replay the same events through firmware 1.02. Apply the fixed 12 dB
gain and polarity inversion and align attacks for waveform comparison.
Minimum channel correlation over the first two 60 ms windows was
0.99993. Maximum absolute errors across all takes were 0.151 dB in
whole-note RMS, 0.147 dB in dominant octave, 0.444 dB in held 50 ms
windows and 0.028 cent in sustained pitch (rounded up).

| Program | Key | Worst 50 ms error at 2,350 ms gate (dB) | At 8,050 ms gate (dB) |
| --- | --- | --- | --- |
| 33 | 60 | 0.97 | 5.34 |
| 35 | 60 | 10.61 | 1.31 |
| 36 | 43 | 9.58 | 0.20 |
| 36 | 60 | 0.91 | 13.19 |

Only seven takes meet the 1 dB envelope limit. All nine failures peak
in the first 50 ms after Note Off. For program 36 key 43 the firmware
release crossing leads hardware by 12.08–12.33 ms with the shorter
gate and 0.71 ms with the longer gate. A single fixed delay cannot
explain the spread. Leave release timing and stock processing open.

### Held transpositions for bass programs 11 and 46

The [two new bass roots](sound-rom.md#two-bass-roots-for-programs-11-and-46)
change exactly 12 factory targets from missing to mapped. Resolving
record indices by name leaves every other selection unchanged.
Across 100 programs there are now 6,258 mapped targets, 138 missing
layers, 129 shared PCM cases and 1,575 without explicit assignments.
These counts measure routing.

Use independent dry notes at velocities 48, 80 and 112 with a
2,350 ms gate and 3,150 ms release allowance. Repeat velocity 80 with
an 8,050 ms gate and 3,400 ms release allowance. The initial image
`2c5fd708a6bef1dafc355023fc018a700dc32110fbaae8d60452dc353c24def3`
left program 46 key 52 about 2.17 dB low. Key 43 played 0.605 cent
flat. Apply the documented gain and tuning corrections and check
program 46 with eight fresh takes. Use 1,850 and 7,150 ms gates and
3,350 and 3,450 ms release allowances respectively. Keep the original
program 11 holdout. Its timed SPORT0 trace and rendered WAV are
bit-identical on both images.

The table shows maximum absolute errors across the four validation
takes per key with the fixed 12 dB gain and polarity correction.
Held and envelope errors use 50 ms windows. The envelope includes
the release. Pitch is measured during sustain.

| Program | Key | Note RMS dB | Held dB | Pitch cents | Envelope dB |
| --- | ---: | ---: | ---: | ---: | ---: |
| 11 | 52 | 0.154 | 0.561 | 0.012 | 10.561 |
| 11 | 60 | 0.163 | 0.624 | 0.461 | 0.624 |
| 46 | 43 | 0.023 | 0.253 | 0.182 | 15.556 |
| 46 | 52 | 0.010 | 0.030 | 0.010 | 7.399 |

All 16 notes meet the RMS and sustained pitch limits. The largest
dominant octave error across both 60 ms attack windows is 0.163 dB.
Ten envelopes exceed 1 dB in the first 50 ms after Note Off. On the
long program 46 key-43 hold the firmware release crossing precedes the
hardware by 5.282 ms. Keep release timing and decay open.

Recheck the affected drum assignment with two effects-bypassed hits
on program 48 pad 9 at velocity 112. After averaging S306V112, the worst
window differs by 0.141 dB or less. The final image reproduces both
timed traces and rendered audio exactly as on the initial image.
B625N052 has no selection on the factory grid. All 32 hardware takes
including indexed sources and calibration used 44,100 Hz, 1,024 frames
and inputs 5 and 6 at preamp setting 28. Every tail completed with
zero XRuns and no MIDI drops. Restore the 64-frame period and four
JACK connections after acquisition.

### Shared drums and bass 610

The [repacked image](sound-rom.md#sharing-four-drum-records-and-fitting-bass-610)
has 996 sample records. Resolve sample indices by name across all
8,100 factory targets. Six targets gain a layer on key 43 in programs
30 and 34. Six key-52 targets on those programs use a new root and four
drum targets change record names. The final counts are 6,264 mapped,
132 missing layers, 129 shared PCM cases and 1,575 targets without
explicit assignments. These are routing counts.

Use 44.1 kHz hardware captures with inputs 5 and 6 at preamp setting 28,
a 1,024-frame period, effects bypassed for drums and dry settings for
bass. All 43 reference hashes are distinct. Both sessions completed
without XRuns, MIDI drops, clipping, missing attacks or incomplete tails.
Restore the four JACK connections and 64-frame period after each session.

Record two hits per changed drum target with a 1,800 ms gate and
1,150 ms release allowance. Compare the previous and initial images
against identical references with the existing 12 dB correction and
polarity inversion. Maximum absolute errors in audible 50 ms windows
are in dB.

| Program | Drum pad | Velocity | Previous | Initial shared |
| --- | ---: | ---: | ---: | ---: |
| 48 | 8 | 80 | 0.103 | 0.135 |
| 75 | 8 | 48 | 0.189 | 0.201 |
| 75 | 8 | 80 | 3.287 | 3.271 |
| 83 | 9 | 112 | 0.065 | 0.062 |

The velocity-80 error on program 75 peaks at 1,050 ms on both images.
After extending the shared D300V080, record two independent velocity-80
hits per program with a 2,050 ms gate and 1,150 ms release allowance.
Check pad 8 on 75 and pad 9 on 46, 68, 69, 71 and 76. Across those
twelve hits the maximum whole-note RMS error is 0.085 dB and the largest
window error is 0.278 dB. The worst window on 75 is now 0.180 dB.
Replaying the original eight drum references with the final image also
passes. The worst program 75 window at velocity 80 falls from 3.271
to 0.233 dB against the same hardware takes.

For programs 30 and 34, capture keys 43 and 52 at velocities 48, 80 and
112 with a 2,250 ms gate and 3,050 ms release allowance. Add velocity-80
holds of 8,250 and 7,350 ms with 3,300 and 3,200 ms release allowances
respectively. Replay each original event stream against the final
image. Across 20 takes the maximum whole-note RMS error is 0.148 dB,
the maximum dominant octave error in the first two 60 ms windows is
0.150 dB and the worst held window differs by 0.466 dB. Sustained pitch
differs by at most 0.335 cent. Thirteen takes exceed the 1 dB limit
in the first window after Note Off, with a worst error of 6.056 dB.
For the six shorter key-52 notes, changing the root reduces the largest
envelope error from 2.748 to 1.497 dB on 30 and from 1.591 to 0.450 dB
on 34.

Repeat the short three-velocity test on program 29 key 43 to check the
mono conversion. Maximum held error moves from 0.186 to 0.184 dB. All
three releases already exceeded the limit and still do. The worst
release error changes from 10.368 to 10.354 dB. Leave release and
stock effects qualification open.

### Bass 610 release and sustain drift

Use the 20 dry bass references above with their original event streams.
Re-render the archived SPORT traces and verify the trace, WAV and
hardware take hashes. At velocity 80 use each 8,250 ms note as the
held control for the 2,250 and 7,350 ms notes of the same program and
key. Align controls by attack on each path. Keep the earlier attack
alignment between paths and the scheduled gate fixed.

`release_audio.paired_envelope` measures −3, −6 and −12 dB relative
to the held control using 89-frame stereo power and 10 ms confirmation.
The two additional thresholds must lie above the −80 dBFS floor. Report
the −3 to −12 dB duration only for ordered, confirmed crossings. In the
table each delta is firmware minus hardware in ms, across programs 30
and 34. A negative crossing delta means earlier attenuation.

| Key | Gate ms | −6 dB delta | Duration delta |
| ---: | ---: | ---: | ---: |
| 43 | 2,250 | −0.635 | −5.896 to −5.873 |
| 43 | 7,350 | −2.608 | +2.449 to +2.472 |
| 52 | 2,250 | −0.930 | +4.331 to +4.535 |
| 52 | 7,350 | −0.930 to −0.884 | −4.785 to −4.694 |

For a sensitivity check, replace the 20 Hz high-pass and Fourier
fractional shift with linear interpolation of the unfiltered signals
at the same offsets. The eight −6 dB deltas remain negative (−2.290 to
−1.338 ms). The duration deltas now span −2.789 to +0.771 ms. These
crossings depend on waveform and filtering. They cannot establish a
different firmware envelope rate by themselves.

Measure the final 100 ms ending 25 ms before each gate with
`release_audio.sustain_lag`. Subtract per-channel means, search ±176
frames and maximize the weaker channel correlation at one common lag.
Keep this diagnostic shift out of all acceptance scores. On both
programs the firmware lag on key 43 grows from 22 to 64 to 68 frames
as the gate increases from 2,250 to 7,350 to 8,250 ms. At 8,250 ms
the fixed correlation is 0.706–0.713 and the peak is 0.999. Key 52
stays at zero lag. The unfiltered check differs by at most one frame.

Trial two shared zero-crossing cuts on B610N052 at 22,251 Hz with
`bass_preroll.py`. The default guard removes 13 frames. With
`--onset-bin` the last quiet crossing is between −13 and +9 at frames
30 and 31. The cut replaces frame 30 with zero. Packed loop starts
move from 18,844 to 18,831 and 18,814 respectively. Both preserve all
46,116 loop frames and the retained waveform following the opening zero.
Build with zero-crossing alignment and replay all 20 cases per image.
For each case take the maximum absolute dB error over audible 50 ms
release windows in both channels.

| Frames removed | Mean dB | Worst dB | Above 1 dB on 43 | Above 1 dB on 52 |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 2.444 | 6.056 | 6/10 | 7/10 |
| 13 | 2.695 | 8.682 | 10/10 | 6/10 |
| 30 | 1.412 | 5.000 | 10/10 | 5/10 |

The trial image SHA-256 values in cut order are
`3eb7549cce65db990f22600d981985bf1c499be37d30ad009ccc59145831dcaf`
and `daba34889cd3465b2ad783a39913b239668099ef6afd485be5c287ff985491ee`.
The longer cut brings all four key-52 paired crossings within 0.091 ms
of hardware. Both cuts still show the same 22, 64 and 68 frame lags on
key 43. Both lose previously passing long notes. Retain the original
image and check the transposed playback step against an independent
key-43 source before changing the guard.

### Bass 610 pitched playback

Use the [integer pitch model](sound-rom.md#pitched-playback-step) on
B610N052. Measure the indexed dry velocity-80 recordings separately
from the preset checks. Take 380,000 frames from each detected onset.
The 52 recording has SHA-256
`e85bc61e62f18a939ed982201c6230662f702209adeaf090f399e9c43f9f5e22`
and the 43 recording has SHA-256
`dbb9b5361fd23916878d22472050fcaee845344e77e5e0d903f3826db0e8c6a9`.

At capture frame 200,000, `bass_period.repeat_peaks` gives a repeat of
91,403.969 frames on 52. Search the corresponding long repeat on 43,
excluding the local peaks near 900 and 1,800 frames. Starting the
comparison at 200,000 gives 153,728.846 frames and correlation 0.99838.
At 250,000 the earlier comparison window now starts within the steady
repeat. The lag is 153,728.538 frames with correlation 0.99982. Starts
at 230,000 and 300,000 agree within 0.004 frame of this second value.
For the stored 46,116-frame loop the two estimates imply Q16 steps of
19,975.482 and 19,975.522 respectively. Test both integer neighbours.

Keep the original waveform for the first trial and the 30-frame cut
from the preceding section for the second. Compare each to its own
control with the same cut. Measure native SPORT0 periods on program 30
using the first channel and 340,000 frames from the scheduled note,
with a late window starting at 220,000. Recover each step as
`round(46116 × 65536 / native_period)`.

| Header Hz | Layer cents | Cut | Key 43 period | Key 43 step | Key 52 step |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 22,251 | 0 | 0 | 151,324.764 | 19,972 | 33,596 |
| 22,154 | +8 | 0 | 151,302.036 | 19,975 | 33,596 |
| 22,164 | +7 | 30 | 151,294.462 | 19,976 | 33,596 |

All three key-52 periods measure 89,958.870 native frames. The test
images have SHA-256
`e608d637767298fd71524d8525cc6fd3f7b7aee567f4d68063980169b591cfc4`
and `4c4d4f7c7e31c3d52da70d0d6311f5a35134cb09ca93ba0f32dd544b465001d2`
respectively. Only B610N052 changes among 996 sample records. The six
key-43 and key-52 layers use the new tuning. All 8,100 routing results
remain identical.

Replay the same 20 hardware cases on 30 and 34. The key-52 measurements
match each respective control exactly. On 43, measure sustain lag at
velocity 80 for 2,250, 7,350 and 8,250 ms. Worst pitch and window errors
cover all ten key-43 cases.

| Step | Cut | Lag in frames | Pitch error in cents | Held dB | Release dB | Releases above 1 dB |
| ---: | ---: | --- | ---: | ---: | ---: | ---: |
| 19,972 | 0 | 22, 64, 68 | 0.334 | 0.466 | 4.184 | 6 |
| 19,975 | 0 | 8, 16, 14 | 0.074 | 0.194 | 12.388 | 8 |
| 19,972 | 30 | 22, 64, 68 | 0.334 | 0.466 | 5.000 | 10 |
| 19,976 | 30 | 3–4, 0, −4 | 0.044 | 0.150 | 2.648 | 9 |

After freezing the +7 cent image, capture six more velocity-80 dry
notes on the physical unit through OCTA-CAPTURE 5/6. Verify each
manifest against the new ROM and keep the same events in the baseline
render. Use the uncut 22,251 Hz bank from #309 as the baseline. The
three sessions at 44.1 kHz and 1,024 frames recorded no XRuns, MIDI
drops, clipping, missing attacks or incomplete tails. Verify the
restored JACK period of 64 frames, four original connections and both
preamp settings of 28. All six references are distinct from the
original twenty and the indexed sources.

| Program | Gate ms | Key | Baseline lag | New lag | Baseline release dB | New release dB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 30 | 3,050 | 43 | 30 | 4 | 7.363 | 1.343 |
| 30 | 3,050 | 52 | 0 | 0 | 5.433 | 1.416 |
| 34 | 5,650 | 43 | 48 | −1 | 9.713 | 0.657 |
| 34 | 5,650 | 52 | 0 | 0 | 7.349 | 1.480 |
| 30 | 8,850 | 43 | 72 | −5 | 1.313 | 2.991 |
| 30 | 8,850 | 52 | 1 | 1 | 2.325 | 0.300 |

Across all 26 cases, the worst sustained pitch error falls from 0.334
to 0.044 cent. The worst held window improves from 0.620 to 0.158 dB.
The mean of the per-note worst release errors falls from 3.168 to
1.344 dB. Keep the +7 cent, 30-frame-cut image for further work on
the reconstructed bank. It leaves 3,090 bytes free. Retain the uncut
control for regressions. Among the original 20 checks, 14 now exceed
1 dB during release compared with 13 before. Across all 26 the count
falls from 19 to 18. The pitch correction does not close the release
criterion. These parameters describe the reconstructed source and
do not establish the factory sample rate or tuning.

### Three key 60 bass roots

The [999-record image](sound-rom.md#three-key-60-bass-roots) maps 6,273
of 8,100 dry targets. Nine missing layers now resolve for programs 04,
09 and 17. Comparing by sample name leaves every other assignment intact.
There are still 123 missing layers, 129 provisional shared PCM cases and
1,575 targets without explicit assignments. The directory is full.

For each indexed source, screen eight velocity pairs against the archived
takes. Over all 24 pairs the first and second correlations exceed 0.9996
and 0.9989 respectively. Channel level errors stay below 0.026 dB.
The three repeats have at least 156 consecutive 50 ms windows each,
with correlation above 0.9966 and level error below 0.043 dB.

Record separate dry program takes on OCTA-CAPTURE 5/6 at 44,100 Hz.
Use a 1,850 ms gate at velocities 48, 80 and 112 on key 52 and key 60
for all three programs, plus key 43 on program 17. Add an 8,050 ms gate
at velocity 80 on key 60 for each program. Replay the same MIDI through
firmware 1.02. Compare attack-aligned audio at the fixed board gain.
The 12 lower-key checks exercise the three mono replacements. Their
maximum note RMS, held and release errors are 0.221, 0.364 and 27.407 dB.
The worst release also failed on the previous image at 27.641 dB.

Use the 12 key 60 takes for calibration. Removing 31 and 39 stored guard
frames on 587 and 616 respectively coincided with excessive attack peaks.
Restore both guards and apply the measured level corrections. On 587 at
velocity 80 with the short gate the worst held window drops from 5.602
to 0.018 dB. Across the 12 replays the maximum note RMS error is below
0.012 dB and held error below 0.359 dB. Eleven releases still exceed 1 dB.

After freezing the image, record three independent velocity 80 checks
with 3,650 ms gates and 2,650 ms tails. All three captures completed
without clipping, XRuns, MIDI loss or truncated tails. The acquisition
buffer was 1,024 frames. Live qualification at 64 frames remains open.

| Program | Note RMS error dB | Worst held error dB | Pitch error cents | Worst release error dB |
| ---: | ---: | ---: | ---: | ---: |
| 04 | 0.0014 | 0.0347 | 0.0109 | 0 |
| 09 | 0.0037 | 0.0323 | 0.0169 | 0 |
| 17 | 0.0048 | 0.0429 | 0.0075 | 21.2575 |

A zero release score includes windows with both signals below −80 dBFS.
For program 17 the first 50 ms after Note-Off measure −64.92 dBFS on
hardware and −86.18 dBFS in replay. The release crossing occurs at
5.01 ms on hardware and 1.81 ms in replay. Retain the onset alignment
throughout the note. The release criterion remains open.

### Bass note 52 in programs 02 and 03

The [two new roots](sound-rom.md#bass-roots-603-and-615-at-note-52)
resolve six additional grid targets. Compare sample names across all
8,100 targets to account for directory renumbering. The only changes
are note 52 at velocities 48, 80 and 112 in programs 02 and 03. Totals
are 6,339 mapped, 117 missing layers, 129 provisional shared PCM and
1,515 without explicit assignments. Mapping does not imply audio acceptance.

Capture both programs on OCTA-CAPTURE inputs 5/6 at 44,100 Hz and gain
indices 28/28. Replay the MIDI through firmware 1.02 with Blackfin
`7a3be24`. Align each attack once, invert the firmware polarity and
apply the fixed 12 dB board calibration. Use 50 ms per-channel level
windows split at Note Off with a −80 dBFS floor. Compare the dominant
octave in two 60 ms attack windows.

For tonal sustain, call `bass_sustain.compare_partials` on the aligned
stereo float arrays with the gate length in frames. Start 250 ms into the
note. Measure successive 550 ms Hann windows and include a final window
ending at Note Off. Use the stronger reference channel and find each
signal's strongest 35–4,000 Hz partial independently. Interpolate the
log magnitude around each peak. A harmonic change can therefore cause
a large discrepancy even if the original partial is still present.

Use six dry 3,400 ms holds for calibration. With the short leads, the
maximum held errors reach 3.49 and 3.21 dB for 02 and 03. The hardware
keeps decaying until roughly 800 ms. The new leads reduce those errors
to 0.156 and 0.138 dB. The largest partial error drops from 2.380 to
0.011 cent. With the original program controls and master effects
bypassed, a separate six-note replay still has an 11.6 dB attack deficit
and note RMS errors between 4.92 and 5.45 dB. Factory envelopes, levels
and releases remain open.

Freeze the new image before capturing six dry 4,250 ms holds with
2,550 ms tails. All 18 hardware recordings across the three sessions
have unique hashes distinct from the indexed sources. All completed
without clipping, unfinished tails, XRuns or dropped MIDI events.
Acquisition used 1,024 frames. Restore JACK to 64 frames after recording.

| Program | Velocity | Note RMS dB | Held max dB | Attack octave max dB | Partial max cents | Release max dB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 02 | 48 | 0.0215 | 0.1502 | 0.0040 | 0.0137 | 0 |
| 02 | 80 | 0.0221 | 0.1536 | 0.0044 | 0.0097 | 0.7451 |
| 02 | 112 | 0.0217 | 0.1516 | 0.0055 | 0.0089 | 2.8340 |
| 03 | 48 | 0.0458 | 0.2538 | 0.0033 | 0.0096 | 31.4185 |
| 03 | 80 | 0.0477 | 0.2544 | 0.0066 | 0.0083 | 28.1991 |
| 03 | 112 | 0.0482 | 0.2228 | 0.0065 | 0.0095 | 27.0070 |

All six held notes pass the level and pitch thresholds across eight
partial measurements per note. Four releases exceed 1 dB in the first
50 ms after Note Off. At velocity 48 in program 03 the left channel
measures −69.29 dBFS on hardware and −100.70 dBFS in replay. Zero
release error includes windows below the floor on both paths.

### Factory bass envelopes in programs 02 and 03

Start with the [note 52 bank](sound-rom.md#bass-roots-603-and-615-at-note-52).
Reload program 02 before each of five hardware strikes on channel 1, key
52, velocity 80. Bypass the master effects, select bass pad 1 and set
just one property per strike. The first 50 ms measure about −32.6 dBFS
with level 72, minimum release or filter 99. With decay 0 the same interval
measures −44.3 dBFS. Setting level 99, decay 0, release 0 and filter 99
together gives −44.2 dBFS. The level difference disappears on sustained
notes. A fixed gain correction would spoil the sustain.

Replay the same key and velocity through firmware 1.02 with Blackfin
`7a3be24`. Compare the first 25 stereo power windows of 50 ms each with
the 3,400 ms hardware reference. Keep level 72 and filter 99. Among
decay codes 60–67 the smallest RMS difference in dB is 0.097 at 64
for program 02. Compare attenuation in the first 150 ms after Note Off
with release codes 17–19 and 22–25. Select the following pad controls
and verify both programs with the original 3,400 ms event stream.

| Program | Attack | Decay | Release | Note RMS max dB | Held max dB | Release max dB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 02 | 0 | 64 | 23 | 0.0043 | 0.1558 | 0.2223 |
| 03 | 0 | 64 | 18 | 0.0050 | 0.0901 | 0.4545 |

Only four bytes change. The new SHA-256 is
`7ebbdb9410ee66ec577d3610849b318e35b51472b485ad91cf962e5ebf1cd84f`.
All 8,100 target rows remain unchanged. To verify the edit and select
the affected playable notes, set `BASE` to the preceding ROM, `PLAN` to
the revised plan and `OUT` to a local working directory.

```sh
python3 tools/program_coverage.py "$PLAN" --zero-crossings \
    --envelope-baseline "$BASE" > "$OUT/envelopes.json"
python3 tools/preset_capture.py "$OUT/hold" 2 3 --layer bass \
    --envelopes-from "$OUT/envelopes.json" --profile bypass \
    --bass-gate-ms 1900 --window-ms 3300
```

The envelope comparison permits only attack, decay and release changes
on active drum and percussion pads and the first bass pad. The capture
selector includes playable shared layers. Dry mode would overwrite
the controls, so use stock or bypass. The generated plan, event timeline
and restore MIDI match the independent hardware session byte for byte.

Record all twelve combinations of programs 02 and 03, keys 52 and 60,
and velocities 48, 80 and 112 after freezing the ROM. Keep the master
effects bypassed. The control probe and holdout used OCTA-CAPTURE 5/6,
gain 28/28 and 44,100 Hz at 1,024 frames with zero XRuns, MIDI losses,
clipped takes or unfinished tails. Restore JACK to 64 frames. Measure
each note using the [same alignment and windows](#bass-note-52-in-programs-02-and-03).
The table shows maximum absolute errors across velocities.

| Program | Key | Note RMS dB | Held dB | Release dB | Attack octave dB | Partial cents | −6 dB crossing ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 02 | 52 | 0.0086 | 0.1487 | 0.1863 | 0.0179 | 0.0096 | 0.016 |
| 02 | 60 | 0.1157 | 0.1598 | 0.3816 | 0.1603 | 0.1929 | 0.211 |
| 03 | 52 | 0.0092 | 0.0812 | 0.4431 | 0.0347 | 0.0090 | 2.855 |
| 03 | 60 | 0.3645 | 0.3700 | 0.6710 | 0.3739 | 0.0171 | 0.598 |

All twelve meet the measured audio thresholds. The release crossing in
program 03 at key 52 is early by 2.84–2.86 ms. The original longer
key 52 trials also cross early by up to 5.57 ms. Gate timing and
effects-enabled qualification remain open. Key 43 still lacks a layer
in both programs.

### Key 43 and drum pad 9

Compare the [new key 43 sources](sound-rom.md#key-43-for-bass-indices-603-and-615)
against the preceding envelope image by sample name. Two new sources
resolve six previously missing rows. Six drum rows change selection
and three bass rows retain a name with new PCM. The full grid now has
6,345 mapped targets, 111 missing layers, 129 provisional shared PCM
targets and 1,515 without explicit assignments.

Use firmware 1.02 and Blackfin `7a3be24` throughout. Record program 02
and 03 key 43 with a 3,200 ms gate at velocity 80 and measure the
attack gain at the fixed board calibration. Increase the source gains
by 0.126 and 0.374 dB respectively. Compare drum pad 9 in programs
02 and 63 at velocities 48, 80 and 112 with a 2,250 ms gate before
and after sharing. Five of the six original takes exceed 1 dB error
late in the decay. With the longer source all six are within 0.294 dB.

Freeze the revised bank. Record the 15 affected targets at velocities
48, 80 and 112 with master effects bypassed. Use a 2,650 ms gate for
bass key 43 and drum pad 9 and a 1,900 ms gate for bass key 60.
Check that the union of the three plans matches `--changed-from`
on the sample comparison. Verify the capture hashes, event schedules,
source independence and full tails. The eight calibration and 15 new
takes on OCTA-CAPTURE 5/6 at 44,100 Hz and 1,024 frames completed
without XRuns, MIDI loss, clipping or missing attacks. Restore the four
routes, 64 frames and gain indices 28/28.

Maximum absolute errors over each group use the same calibrated attack
alignment, 50 ms windows, two attack octave measurements and sustained
partial comparison as the preceding test.

| Program and target | Note RMS dB | Worst window dB | Attack octave dB | Partial cents | −6 dB crossing ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 02 bass 43 | 0.0086 | 0.1450 | 0.0073 | 0.0593 | 0.173 |
| 03 bass 43 | 0.0141 | 0.4698 | 0.0090 | 0.0129 | 0.820 |
| 02 bass 60 | 0.1052 | 0.3930 | 0.1606 | 0.1943 | 0.353 |
| 02 drum pad 9 | 0.1071 | 0.1903 | 0.0070 | — | — |
| 63 drum pad 9 | 0.0882 | 0.2624 | 0.0280 | — | — |

The measured bass release crossings are within 1 ms. The drum sounds
have already decayed by Note Off. These aligned checks leave relative
onset, timing at other gates and stock effects open.

### Additional drum and percussion pairs

Start from the 999-record image with three key 60 bass roots.
The [full-record screen](sound-rom.md#screening-the-remaining-drum-pairs)
identified five candidate pairs. Test the three substitutions with
the fewest affected program targets in the chosen direction. Replace
D312V080 with D285V080, D292V048 with D264V080 and D489V048 with
D488V048. Leave all velocity ranges and
levels intact. Two layers refer to D312V080, one to D292V048 and
one to D489V048.

For each affected program, pad and velocity, record two independent
hardware strikes with effects bypassed, a 1,800 ms gate and 1,150 ms
release allowance. All twelve takes completed at 44,100 Hz with inputs
5/6 at 28, 1,024 frames per period and no XRuns, MIDI loss, clipping,
missed attacks or unfinished tails. Restore the four connections and
64-frame period. Replay the identical events in firmware 1.02 with the
original and trial banks. Apply the measured polarity inversion and
12 dB gain. Compare both channels in attack-aligned 50 ms windows down
to −80 dBFS, retaining the final partial window. The table gives the
largest absolute error across both strikes.

| Program | Layer | Pad | Velocity | Original dB | Shared dB |
| ---: | --- | ---: | ---: | ---: | ---: |
| 00 | Drum | 9 | 48 | 5.524 | 5.574 |
| 00 | Drum | 9 | 80 | 93.188 | 90.147 |
| 22 | Drum | 7 | 48 | 0.173 | 0.160 |
| 46 | Drum | 7 | 48 | 0.102 | 0.078 |
| 69 | Drum | 7 | 48 | 3.870 | 0.105 |
| 59 | Percussion | 9 | 48 | 0.285 | 0.079 |

Keep the substitutions for 292 and 489. Across those eight takes
the largest whole-note RMS error stays below 0.017 dB and the largest
dominant octave error below 0.012 dB. Reject the substitution for
312. At velocity 80 hardware still measures −78.37 dBFS on the right
in the window starting at 1,550 ms. Both images have already fallen
below −160 dBFS there. This accounts for the large relative errors.

Repeat the eight retained checks after restoring the separate 312
record. The SPORT traces and rendered WAV hashes match the trial for
all four programs. Resolve all 8,100 targets by name. Only the four
listed uses of 292 and 489 change source. Counts remain 6,273 mapped,
123 missing layers, 129 provisional shared PCM cases and 1,575 without
explicit assignments. These two substitutions apply only to the
reconstructed bank. The factory storage arrangement remains unknown.

For index 312 refit the original dry stereo velocity 80 capture
`9e4b64f1bfd985470f3dbba321219b517163368e0a66715f44cdb6747fa6c445`
with `pad_source.py` at 7,400 Hz and 8.264416361832138 dB gain.
At 11,544 frames per channel the worst window improves to 0.240 dB
at velocity 48 and 5.651 dB at velocity 80. The latter still fails
at 1,550 ms. Only 1.56 seconds of held source audio are available
from the selected onset through the original Note-Off.

Repeat the dry source capture with a 2,800 ms gate. Preserve stereo
and extend the fit to 13,320 frames. At velocity 80 in the same late
window, the first strike measures −78.37 dBFS on the right. Replay
measures −76.70 dBFS with no filtering and −79.80 dBFS with a 33 Hz
high-pass on the source. Try 23 Hz between these controls. Hold the
firmware, digital output calibration and scoring filter fixed.

Repeat both velocities twice at a 2,250 ms gate and 1,050 ms release
allowance. These four references are distinct from the first twelve
and the dry indexed source. The 23 Hz trial measures −79.40 dBFS for
the first 1,800 ms strike at velocity 80, with worst errors of 1.033
and 1.150 dB across the two gates. Use both gates for calibration.
Try a gentler 14 Hz source correction to preserve more of the decay.

At 14 Hz the worst window is 0.239 dB or less on all eight calibration
strikes. The largest note RMS and dominant octave errors stay below
0.113 and 0.013 dB. The final bank retains 996 byte-identical records
from the original 999. The four other programs produce identical SPORT
trace and WAV hashes to the trial with shared sources.

Freeze the 14 Hz image and record four new strikes at a 2,050 ms
gate with a 1,400 ms release allowance. The worst audible window
measures 0.262 dB or less at velocity 48 and 0.266 dB or less at
velocity 80. Maximum note RMS and dominant octave errors are below
0.113 and 0.010 dB. The capture completed with no dropped MIDI,
XRuns, missed attacks, clipping or incomplete tails. These checks
cover pad 9 in program 00 at the two velocities using D312V080.
They leave live timing and other sounds open.

### Program 13 drum holdouts

Freeze the [eleven assignments](sound-rom.md#matched-tuning-for-program-13)
before recording new effects-bypassed strikes at velocities 48, 80 and
112. Use channel 10, a 250 ms gate and separate windows for pads 2–4
(2.9 seconds), 5–7 (3.5 seconds) and 8–12 (6.8 seconds). Record inputs
5 and 6 at 44.1 kHz with preamps at 28. One acquisition stopped during
pads 11–12 before it produced a WAV. Repeat those six strikes. All 33
accepted recordings have distinct hashes, complete tails, detected
attacks and no clipping. None appear in the paired control fit or
indexed sources for these pads.

Replay the event streams through firmware 1.02 with the aligned image
starting `effa64f7`. Use the board polarity correction and 12 dB gain,
align attacks and compare the first two 60 ms windows and audible 50 ms
decay windows. All 33 note RMS errors are below 0.393 dB and the largest
dominant octave error is below 0.715 dB. Twelve also pass the 1 dB tail
criterion. The table gives the largest audible window error in dB per
velocity. When firmware PCM ends early the error against digital silence
depends on the numerical floor.

| Drum pad | 48 | 80 | 112 |
| ---: | ---: | ---: | ---: |
| 2 | 0.193 | 0.149 | 0.154 |
| 3 | 0.163 | 0.151 | 0.484 |
| 4 | 1.461 | 0.313 | 0.305 |
| 5 | 5.989 | 4.449 | 4.260 |
| 6 | 0.255 | 0.255 | 0.256 |
| 7 | 80.877 | 65.311 | 41.424 |
| 8 | 15.182 | 0.593 | 2.889 |
| 9 | 100.299 | 80.340 | 3.574 |
| 10 | 108.581 | 110.322 | 121.108 |
| 11 | 189.731 | 162.363 | 128.225 |
| 12 | 147.702 | 143.319 | 127.037 |

Freeze the [longer sources](sound-rom.md#extending-two-short-sounds)
and acquire another six strikes for pads 4 and 5 with the same gate
and 1.8-second windows. Verify both images against those same new WAVs.
Two tails passed before the change and all six pass afterward.

| Pad and velocity | Previous peak error dB | Longer source dB |
| --- | ---: | ---: |
| 4 at 48 | 1.415 | 0.267 |
| 4 at 80 | 0.305 | 0.305 |
| 4 at 112 | 0.304 | 0.304 |
| 5 at 48 | 5.682 | 0.368 |
| 5 at 80 | 4.244 | 0.321 |
| 5 at 112 | 4.272 | 0.316 |

The largest note RMS error increased from 0.251 to 0.301 dB. The largest dominant octave error stayed below 0.416 dB.
The three altered records have zero endpoints. Their only uses on
the grid are these two pads. Seventeen other tails on pads 7–12 still
exceed 1 dB. Stock effects, relative timing and tonal pitch remain
separate checks.

The completed captures used 1,024 frames with zero XRuns and zero
dropped MIDI events. JACK reported a memory locking warning. Restore
and verify 64 frames, 44.1 kHz, the four original routes and sensitivity
28 on both inputs after each session. These recordings do not qualify
live performance.

### Program 13 stereo decay comparison

Freeze the [revised stereo bank](sound-rom.md#stereo-decays-for-program-13-pads-7-to-12)
before acquiring two new effects-bypassed hardware sessions. Use
program 13, drum pads 7–9 with 3,750 ms windows and pads 10–12 with
4,600 ms windows. Play velocities 48, 80 and 112 with 250 ms gates,
at 44.1 kHz on channel 10. All 18 source and 18 comparison WAV hashes
are distinct. Every take passed the attack, clipping and tail checks.
The OCTA-CAPTURE used inputs 5 and 6 at sensitivity 28. The completed
1,024-frame captures had zero XRuns and zero dropped MIDI events.
JACK reported a memory lock warning. Verify 64 frames, 44.1 kHz, four
audio routes and both original preamp settings after each session.

Replay identical timed MIDI bytes through firmware 1.02 for both ROMs
and compare each pair to the same hardware WAV. Use the established
polarity and 12 dB gain correction, aligned attacks and audible 50 ms
windows. The table shows maximum absolute decay error in dB, first
for the previous image and then for the revised image. Large values
in the previous image reflect the numerical floor after early cutoffs.

| Drum pad | Velocity 48 | Velocity 80 | Velocity 112 |
| ---: | ---: | ---: | ---: |
| 7 | 80.683 → 0.156 | 65.050 → 0.113 | 42.195 → 0.205 |
| 8 | 21.338 → 0.253 | 0.590 → 0.207 | 2.893 → 0.226 |
| 9 | 116.344 → 0.390 | 80.127 → 0.373 | 3.599 → 0.227 |
| 10 | 106.679 → 0.560 | 110.941 → 0.544 | 115.964 → 0.516 |
| 11 | 139.911 → 0.205 | 153.457 → 0.209 | 129.798 → 0.448 |
| 12 | 140.689 → 0.251 | 129.642 → 0.228 | 126.816 → 0.217 |

One previous tail and all 18 revised tails meet the 1 dB limit. The
largest note RMS error fell from 0.389 to 0.077 dB. The maximum dominant
octave error rose from 0.713 to 0.788 dB, within the 1.5 dB threshold.
Minimum channel correlation across the two 60 ms windows fell from
0.899 to 0.876. This comparison leaves waveform fidelity, tonal pitch,
relative onset, live timing and stock effects open.

### Gate comparison for indices 529 and 530

Capture indexed dry sources at velocities 48, 80 and 112. Use 1,600 ms
gates and 2,500 ms windows. The quiet index 530 take had an unfinished
tail flag. Repeat all three velocities for that index at 2,600 ms with
4,000 ms windows. The three retakes passed. Use only the velocity-112
take from the first session for 529 and from the repeat session for 530.

Compare the [longer sources](sound-rom.md#shared-pad-sources-at-indices-529-and-530)
with the earlier image on 42 development strikes. Play every affected
target at 250 and 750 ms gates with master effects bypassed. Use MIDI
channel 10, 1,650 ms windows and programs 13, 40 and 41 in one session,
then 83, 84 and 86 in a second session. The longer sources passed all
21 long gates but only nine short gates. Failures clustered after Note
Off on five pads with Decay 0. Change those five controls to 99, freeze
the resulting bank and record both sessions again.

The nine indexed WAVs and 84 comparison WAVs have distinct hashes.
The OCTA-CAPTURE recorded inputs 5 and 6 at sensitivity 28/28 and
44.1 kHz with 1,024 frames. Reject the first development recording
with one XRun and use its complete repeat. Retained comparison sessions
had zero XRuns, zero dropped MIDI events, no clipping and complete
tails. JACK reported a memory lock warning. Verify restoration to
64 frames, the four audio routes and the original preamp settings
after each batch.

Replay the same timed MIDI through firmware 1.02 for all three images.
Verify byte-identical MIDI streams and identical note cycles before
reusing renders. Compare each image with the same 42 independent
hardware takes. Use the established polarity, 12 dB correction and
attack alignment. Require note RMS within 0.5 dB, audible decay
within 1 dB in 50 ms windows and the dominant octave within 1.5 dB
in both initial 60 ms windows.

| Image | 250 ms | 750 ms | Total |
| --- | ---: | ---: | ---: |
| Previous | 5/21 | 10/21 | 15/42 |
| Longer sources | 9/21 | 21/21 | 30/42 |
| Longer sources and five Decay edits | 21/21 | 21/21 | 42/42 |

Maximum absolute errors in dB on the final bank cover both gates
and all three velocities per pad.

| Program | Layer | Pad | Note RMS | Decay | Dominant octave |
| ---: | --- | ---: | ---: | ---: | ---: |
| 13 | Percussion | 7 | 0.0353 | 0.7054 | 0.0277 |
| 13 | Percussion | 8 | 0.0783 | 0.2748 | 0.4320 |
| 40 | Percussion | 6 | 0.0440 | 0.2058 | 0.0079 |
| 41 | Percussion | 2 | 0.0437 | 0.1666 | 0.0099 |
| 83 | Drum | 12 | 0.0472 | 0.1777 | 0.0034 |
| 84 | Drum | 11 | 0.1561 | 0.1887 | 0.2674 |
| 86 | Percussion | 1 | 0.1547 | 0.1878 | 0.2668 |

These measurements leave stock effects, other velocities, absolute
timing and the remaining factory grid open.

### Program 13 percussion tail recheck

Compare the [candidate sources](sound-rom.md#program-13-percussion-tails-at-indices-142-and-524)
with the previous assignments below. Use three separate hardware
sessions with program 13, percussion pads 1 and 10, channel 10,
master bypass, velocities 48, 80 and 112, two repeats, 250 ms gates
and 2,000 ms windows. All 36 WAV hashes were distinct. All attacks
were present with complete tails and no clipping. The OCTA-CAPTURE
recorded inputs 5 and 6 at sensitivity 28/28, 44.1 kHz and 1,024
frames with no XRuns or dropped MIDI events. JACK warned about
memory locking. After each session verify the original 64 frames,
four connections, rate and sensitivity.

Use the first two sessions for development. Fitting index 142 with
a 20 Hz high-pass removed the excess energy at 1,000 ms but attenuated
the bass near 850 ms. Peak decay error reached 1.652 dB. At 9 Hz the
worst error was 1.680 dB at 900 ms. Keep the previous waveform and
taper only its end, with the small gain change described above.

Freeze the image before the third session. Replay identical timed
MIDI through firmware 1.02 for both images. Compare each pair with
the same new hardware take using the same alignment, polarity, 12 dB
correction, 50 ms decay windows and two 60 ms spectral windows as
below. The table gives the worst absolute errors in dB across both
repeats and all three velocities.

| Pad | Image | Note RMS | Decay | First octave comparison | Second octave comparison | Passed |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Previous | 0.192 | 0.725 | 0.041 | 35.514 | 0/6 |
| 1 | Revised | 0.167 | 0.121 | 0.025 | 8.691 | 0/6 |
| 10 | Previous | 0.113 | 17.092 | 0.011 | 0.007 | 4/6 |
| 10 | Revised | 0.313 | 0.681 | 0.211 | 0.202 | 6/6 |

Pad 10 now passes these three checks. For pad 1 the residual is
largest in the quiet right channel. On the first velocity-80 repeat
the dominant 16 kHz octave in the second window measured approximately
−99.8 dBFS on hardware and −108.2 dBFS in the emulator using a
Hann window with power normalization. Keep all six spectral failures.
The independent holdout does not cover stock effects or live timing.

### Program 13 percussion comparison

Use 39 hardware takes to identify the [nine percussion assignments](sound-rom.md#program-13-percussion-assignments).
At velocity 80, compare dry pads transposed to their estimated pitch
with the original controls under master bypass. Seven pairs resolve
to one setting each at 0.12 dB gain tolerance and 0.995 correlation.
Repeat pads 1 and 2 at velocities 48, 80 and 112 with 550 ms gates.
Only velocity 48 for pad 1 and 112 for pad 2 support the respective
control fits. The nine half-speed takes test pad 1 identity separately.

Freeze the ROM before recording the 27 new comparison hits with
effects bypassed on channel 10. Use 250 ms gates, 1,700 ms windows
for pads 1–5 and 2,300 ms for pads 7, 8, 10 and 11. All 66 extracted
WAV hashes are distinct. All comparison takes have complete tails.
OCTA-CAPTURE inputs 5 and 6 ran at 44.1 kHz and sensitivity 28/28.
The 1,024-frame recordings had zero XRuns and zero dropped MIDI events.
JACK warned about memory locking. Verify restoration to 64 frames,
four audio connections and unchanged preamps after each batch.

Replay both streams through firmware 1.02, align each attack and
apply the fixed polarity and 12 dB correction. Values below are
maximum absolute errors in dB over velocities 48, 80 and 112.
Check the dominant octave in both 60 ms windows and decay in 50 ms
windows audible on either side at −80 dBFS or above.

| Pad | Note RMS | Dominant octave | Decay |
| ---: | ---: | ---: | ---: |
| 1 | 0.181 | 36.122 | 0.726 |
| 2 | 0.080 | 0.348 | 0.199 |
| 3 | 0.169 | 0.021 | 0.166 |
| 4 | 0.249 | 0.293 | 0.887 |
| 5 | 0.126 | 0.044 | 0.929 |
| 7 | 0.036 | 0.031 | 1.110 |
| 8 | 0.051 | 0.372 | 13.446 |
| 10 | 0.115 | 0.012 | 16.543 |
| 11 | 0.021 | 0.057 | 0.036 |

Twenty of 27 hits meet all three limits. Pad 1 misses the spectral
limit in the second window at every velocity. Pad 7 exceeds the decay
limit at velocity 112 at 150 ms. Pad 8 falls short at velocities 80
and 112 at 250 ms. Pad 10 has excess energy at velocity 112 at
1,000 ms. Retain these failures for follow-up. Stock effects and
the remaining velocities are still open.

#### Program 13 throughput and JACK timing

On an i5-1135G7, pin the release executable to logical CPU 2. Use the
first percussion stream above and stop at 4,800,000,000 cycles. Include
startup and disable file and JACK output. Each run loaded 3,043 native
blocks and compiled zero. The elapsed times of 10.967, 10.953 and
10.887 seconds give a median of 1.096 times real time for 12 seconds
of firmware execution. This measures average throughput.

For live timing use the OCTA-CAPTURE JACK server at 44.1 kHz and
64 frames. Connect the MIDI source directly to the emulator and its
stereo outputs to a JACK monitor. This excludes external MIDI and
converter delays. Use a dry temporary index 10 on channel 10, key 36,
velocity 100, spacing 22,017 frames and gates of 17,200 frames.
Measure the first absolute sample at or above 0.0001 within 100 ms.
Report latency only for detected attacks. JACK could neither lock
memory nor grant RR priority 65 to the clients.

The first 64-hit attempt pinned the emulator to CPU 0. It stopped
on a JACK clock discontinuity. Leave CPU placement to the scheduler
for the repeats. With 12 hits, all 28 MIDI messages arrived. JACK
reported zero XRuns, but 3,174 of 4,904 periods lacked audio.
Eleven attacks were detected with 7.213 ms p99. The render p99
was 2,109 µs against a period budget of 1,451 µs.

The unpinned 64-hit run also stopped on a clock discontinuity.
Exclude both incomplete runs from latency statistics. For a separate
diagnostic, label each callback thread on first entry in a local
release build and request RR priority 15 through RealtimeKit for
the emulator callback, MIDI source and stereo monitor. Keep the
render worker at normal priority.

With priority 15 verified on all three callbacks, the 64-hit run
completed. All 132 MIDI messages arrived. The emulator reported
one XRun, 21,321 missing audio periods out of 23,407 and a peak
backlog of 2,639 periods. Of 20,765 renders, 14,971 exceeded the
budget. Render p99 reached 2,432 µs. Only 18 of 64 attacks crossed
the threshold in time, with 12.864 ms p99 among those detections.
Live acceptance remains open.

### Factory pad measurements for programs 29–99

The velocity-80 dry screen for programs `29`–`32` recorded the 24 drum and
percussion pads and bass notes 43, 52 and 60. At 0.995 correlation, 66 of
the 100 assignments had one candidate, 27 had several and seven had none.
Layer gain fits narrowed ten more. Against program `00` drum level 98, the
drum/percussion header levels fit `89/88`, `99/98`, `90/84` and `97/95`.
The three bass notes pointed to indices `609`, `610`, `611` and `612`.
All 108 dry takes passed the attack, clipping and decay checks.

Another 48 dry takes tested the 24 open assignments at velocities 48 and
112. The combined comparison and gain fits gave 85 single candidates, six
ambiguous assignments and nine without a consistent match. Percussion pad
7 in `30`, `31` and `32` retained indices `408` and `411`. Drum pad 11 in
`30` and pad 10 in `31` retained `404` and `406`. Drum pad 6 in `31`
retained `216` and `218`.

The velocity-80 effects-bypassed takes yielded one compatible level, pan
and integer tuning combination for 73 of the 96 drum and percussion pads
at 0.12 dB gain tolerance and 0.995 waveform correlation. Of those, 66
pads also had one sound index. The pad control fit remains open for all
12 bass note comparisons.
Only one of the 108 stock takes fit the same level, pan and tuning model
with the master effects enabled. Stock processing needs separate qualification.

Seventeen sessions produced 156 usable dry takes and 108 usable
effects-bypassed takes at 44.1 kHz and 512 frames. All sessions used
OCTA-CAPTURE sensitivity index 28 on inputs 5 and 6 and logged zero xruns
and zero dropped MIDI events. Seven-second retakes captured the remaining
effects-bypassed cymbal tails in `30` and `31` through 2.15 and 2.40 seconds.
JACK returned to 64 frames after recording.

The velocity-80 dry screen for programs `33`–`36` recorded all 24 drum and
percussion pads and bass notes 43, 52 and 60 per kit. At 0.995 correlation,
59 of the 100 assignments had one candidate, 34 had several and seven had
none. Layer gain fits narrowed nine more. With the program `00` drum level
at 98, the inferred drum and percussion levels were `96/88`, `99/86`,
`98/99` and `99/92`. All three bass notes pointed to indices `613`, `610`,
`628` and `629`, respectively.

The 64 follow-up takes at velocities 48 and 112 gave 89 single candidates,
three ambiguous assignments and eight without a consistent match. All 25
assignments in `33` had one candidate. Percussion pad 7 in `34`–`36` still
matched both `408` and `411`.

With master effects bypassed at velocity 80, 70 of the 96 drum and
percussion pads had a unique level, pan and integer tuning combination
under the same 0.12 dB and 0.995 comparison limits. Of those, 64 also had
a single sound candidate. The bass settings and master effects still
need their own qualification.

The 17 accepted sessions produced 172 dry and 108 effects-bypassed takes
at 44.1 kHz and 512 frames. Each used OCTA-CAPTURE sensitivity index 28 on
inputs 5 and 6 and logged zero xruns and zero dropped MIDI events. The
first `36` percussion follow-up was discarded after an xrun. The 7.5-second
retake of the effects-bypassed `34` drum pad 11 captured the decay through
4.20 seconds. JACK returned to 64 frames after recording.

The velocity-80 dry screen for programs `37`–`40` compared 108 takes
covering the 24 drum and percussion pads and bass notes 43, 52 and 60 per
kit. With 0.995 correlation and the layer gain fits, 82 of 100 assignments
had one candidate, nine had several and nine had none. With program `00`
drum level 98 as reference, the drum/percussion header levels fit `97/81`,
`99/84`, `99/99` and `99/90`. All three bass notes in each kit pointed to
indices `621`, `585`, `586` and `601`, respectively.

The 36 follow-up takes at velocities 48 and 112 yielded 88 single
candidates, two ambiguous assignments and ten without a consistent
match. Drum pad 6 in `38` retained `216` and `218`. Percussion pad 7 in
`39` retained `408` and `411`.

The effects-bypassed screen at velocity 80 found a unique level, pan and
integer tuning combination for 62 of 96 drum and percussion pads at
0.12 dB gain tolerance and 0.995 waveform correlation. Of those, 60
also had a single sound index. The bass mix and stock effects remain
open.

The 18 accepted sessions yielded 144 dry takes and 108 effects-bypassed
takes at 44.1 kHz, with OCTA-CAPTURE sensitivity index 28 on inputs 5 and
6. Every accepted session logged zero xruns or dropped MIDI events.
Three dry screens ran at 512 frames. The other sessions ran at 1,024
frames, including the retakes after xruns in the `38` dry screen and
`40` drum follow-up. The 7.5-second bypass retakes captured the decay of
three percussion pads and one drum pad, through 3.20 seconds on `39`
drum pad 12. JACK returned to 64 frames after recording.

The velocity-80 dry screen for programs `41`–`44` compared 108 takes of
all 24 drum and percussion pads and bass notes 43, 52 and 60 per kit.
At 0.995 waveform correlation, including the layer gain fits, 64 of the
100 assignments had one candidate, 28 had several and eight had none.
Against program `00` drum level 98, the drum/percussion levels fit
`98/80`, `81/99`, `93/75` and `98/80`. The three bass notes in each kit
pointed to indices `604`, `607`, `618` and `627`, respectively.

The 72 follow-up takes at velocities 48 and 112 gave 89 single
candidates, two ambiguous assignments and nine without a consistent
match. Percussion pad 7 in kits `41` and `42` retained `408` and `411`.
With master effects bypassed at velocity 80, 76 of 96 drum and
percussion pads had one level, pan and integer tuning combination
at 0.12 dB gain tolerance and 0.995 waveform correlation. Of those,
72 also had one sound index. The bass mix and stock effects remain open.

The 16 sessions yielded 180 usable dry and 108 usable effects-bypassed
takes at 44.1 kHz and 1,024 frames. Each used OCTA-CAPTURE sensitivity
index 28 on inputs 5 and 6 and logged zero xruns, dropped MIDI events,
clipping and unfinished tails. JACK returned to 64 frames after recording.

The velocity-80 dry screen for programs `45`–`48` compared 108 takes
covering the 24 drum and percussion pads and bass notes 43, 52 and 60
in each kit. At 0.995 correlation with the layer gains applied,
62 of 100 assignments had one candidate, 30 had several and eight
had none. Against program `00` drum level 98, drum and percussion
header levels fit `88/70`, `85/99`, `99/99` and `93/93`. The three
bass notes per kit identified indices `620`, `626`, `630` and `631`.

The 76 follow-up takes at velocities 48 and 112 yielded 84 single
candidates, eight ambiguous assignments and eight without a consistent
match. At velocity 80 with the master effects bypassed, 72 of 96 drum
and percussion pads had one level, pan and integer tuning combination
at 0.12 dB gain tolerance and 0.995 waveform correlation. Of those,
63 also had a single sound index.

The 17 accepted sessions yielded 184 dry takes and 108 effects-bypassed
takes at 44.1 kHz and 1,024 frames, with OCTA-CAPTURE sensitivity index
28 on inputs 5 and 6. Every session logged zero xruns and dropped MIDI
events. An 8.5-second window captured the four previously unfinished
percussion tails in program `46`, through 2.65 seconds on pad 12.
JACK returned to 64 frames after recording.

The velocity-80 dry screen for programs `49`–`52` compared all 108
takes of the 24 drum and percussion pads and bass notes 43, 52 and 60
per kit. At 0.995 waveform correlation with the layer gains applied,
78 of the 100 assignments had a single candidate, 15 had several and
seven had none. Against program `00` drum level 98, the drum and
percussion levels fit `99/99`, `99/99`, `90/99` and `79/89`. The three
bass notes per kit pointed to indices `588`, `600`, `600` and `600`.

The 44 follow-up takes at velocities 48 and 112 yielded 91 single
candidates, two ambiguous assignments and seven without a consistent
match. Percussion pad 7 in both `49` and `50` retained indices `408`
and `411`.

With master effects bypassed at velocity 80, 86 of the 96 drum and
percussion pads had one level, pan and integer tuning combination
at 0.12 dB gain tolerance and 0.995 waveform correlation. Of those,
83 also had a single sound index.

The 14 sessions yielded 152 dry and 108 effects-bypassed takes at
44.1 kHz and 1,024 frames. They used OCTA-CAPTURE sensitivity index
28 on inputs 5 and 6. The captures logged zero xruns and dropped MIDI
events and all 260 takes passed the onset, clipping and tail checks.
JACK returned to 64 frames with the same audio and MIDI routes.

The velocity-80 dry screen for programs `53`–`56` compared all 108
takes of the 24 drum and percussion pads and three bass notes per kit.
At 0.995 waveform correlation with the layer gains applied, 64 of 100
assignments had a single candidate, 29 had several and seven had none.
Against program `00` drum level 98, the drum and percussion levels fit
`90/82`, `85/85`, `99/88` and `91/85`. All three bass notes in each kit
pointed to index `600`.

The 72 follow-up takes at velocities 48 and 112 yielded 88 single
candidates, four ambiguous assignments and eight without a consistent
match. With master effects bypassed at velocity 80, 77 of 96 drum and
percussion pads had one level, pan and integer tuning combination at
0.12 dB gain tolerance and 0.995 waveform correlation. Of those,
71 also had a single sound index.

The dry and effects-bypassed comparison used 17 sessions at 44.1 kHz
and 1,024 frames, with OCTA-CAPTURE sensitivity index 28 on inputs 5
and 6. The sessions yielded 180 usable dry and 108 usable bypassed
takes with zero xruns and dropped MIDI events. The initial window for
program `54` percussion pad 6 had activity in its final bin. The
8.5-second retake matched the attack at 0.99995 correlation and was
below the tail threshold after 200 ms. JACK returned to 64 frames
with its original audio and MIDI routes.

Six additional effects-bypassed hardware takes of program `53` drum
pads 1 and 2 used velocities 56, 96 and 120. The ROM with ranges limited
to the recorded anchors 48, 80 and 112 returned silence for all six.
A second image kept the PCM and mapped index `61` across 1–127, with
a provisional split of 1–64 and 65–127 for index `88`. It played all six
strikes. The largest 60 ms attack RMS and dominant-octave errors were
0.135 and 0.054 dB after alignment. All three pad 1 decays were within
0.065 dB. The pad 2 decays exceeded the 1 dB limit at all three
velocities. At 96 and 120 the 7,100 Hz sample record reached its end
before the hardware's last active bins at 650 and 700 ms. The factory velocity
split and calibrated onset comparison remain open. The hardware
session used 44.1 kHz and 1,024 frames with zero xruns or dropped
MIDI events.

An effects-bypassed sweep of the same snare covered 39 velocities,
including every value from 48 through 80. The apparent attack changes
at 51 and 77 aligned to the low-velocity source at 79 in both later
waveform windows after shifting by the measured start positions.
The smallest aligned correlation in those windows was 0.9957.
Both start steps fit a velocity-to-start depth of 5 and an effective
low-source rate near 22,950 Hz. The change at 80 persisted after
alignment and identifies the high-velocity source.

The refitted ROM uses the measured split at 80, a 22,950 Hz low source
recovered from the velocity-79 strike, and an extended 7,100 Hz high
source. The latter retains its first 390 ms of stored PCM, then blends
into the decay fitted from the earlier velocity-80 kit recording.
The two records add 32,714 PCM bytes. The original 999-entry count,
the other 997 PCM records and the zero sample endpoints and loop
points were verified after packing.

The control and refitted ROMs were frozen before 20 new hardware takes
at velocities 48, 50, 51, 56, 76, 77, 79, 80, 96 and 120. All 20
refitted decays met the 1 dB limit. The largest audible 50 ms error fell
from 44.618 to 0.802 dB. The largest first-60-ms attack RMS and dominant
octave errors were 0.399 and 0.034 dB after alignment, and the weakest
attack correlation was 0.94956. The 39 sweep and 20 comparison takes
used 44.1 kHz and 1,024 frames with zero xruns or dropped MIDI events.
JACK returned to 64 frames. The uncalibrated onset difference varied
by 3.04 ms across the new strikes.

The low-velocity follow-up observed the predicted start change at 26.
For velocities below 26, the first-60-ms RMS was up to 0.617 dB higher
than hardware. A further ROM reduces the low source by 0.24 dB.
It was frozen before 24 new takes at sensitivity index 56. Two
velocity-80 strikes served as gain references and measured a capture
gain increase of 13.593 dB over index 28. The other 22 comparisons
covered velocities 1 through 120 at eleven selected values. Both
aligned 60 ms windows met the 0.5 dB RMS limit, with a maximum of
0.391 dB, and the largest audible 50 ms decay error was 0.778 dB.
The standard attack detector missed both velocity-1 strikes and
detected an early transient in one velocity-7 take. The waveform
comparison through velocity 7 used the attack window established by
the velocity-2 takes. The weakest attack correlation was 0.92270.
The uncalibrated onset difference varied by 2.91 ms, and the relative
onset acceptance test remains open. The session logged zero xruns or
dropped MIDI events. JACK returned to 64 frames and both preamps
returned to sensitivity index 28.

The velocity-80 dry screen for programs `57`–`60` compared all 108
takes of 24 drum and percussion pads and three bass notes per kit.
At 0.995 waveform correlation with the layer gains applied, 60 of the
100 assignments had one candidate, 33 had several and seven had none.
Against program `00` drum level 98, the drum and percussion levels
fit `98/88`, `99/92`, `93/70` and `99/87`. The three bass notes in each
kit pointed to index `600`.

The 80 follow-up takes at velocities 48 and 112 yielded 91 single
candidates, one ambiguous assignment and eight without a consistent
match. At velocity 80 with the master effects bypassed, 68 of the 96
drum and percussion pads had one level, pan and integer tuning combination
at 0.12 dB gain tolerance and 0.995 waveform correlation. Of those,
65 also had a single sound index.

Eighteen accepted sessions yielded 188 dry and 108 effects-bypassed
takes. The sessions used 44.1 kHz, 1,024 or 2,048 frames, and OCTA-CAPTURE
sensitivity index 28 on inputs 5 and 6. All accepted sessions had zero
xruns and dropped MIDI events. Two sessions with one xrun each were
discarded and repeated. Long retakes captured the tails of program `57`
percussion pad 10 and program `59` percussion pad 2. Their aligned
attack correlations with the first takes were 0.999997 and 0.999983,
with last active bins ending at 500 and 300 ms on the retakes.
JACK returned to 64 frames with the original routing.

Before a separate hardware comparison, a diagnostic ROM froze the drum
pad 1 settings and multisamples `4`, `10`, `4` and `21` in kit order.
All 999 PCM records have exact zero endpoints. The 57 loop records also
have zero loop starts and matching crossing directions. The firmware
played all eight independent velocity-80 strikes at 44.1 kHz with master
effects bypassed. The largest first-120-ms RMS error across the two 60 ms
windows was 0.0462 dB, and the largest dominant-octave error was 0.0516 dB.
Both program `60` decays met the 1 dB limit. Programs `57` and `59` had
audible decay errors of up to 2.94 dB. In both program `58` takes the left
channel still had about −76.4 dBFS at 600 ms, after the ROM playback had
fallen below the comparison floor. The earlier bypass take and both
comparison takes had the same strongest component near 125 Hz in that
window. The minimum aligned correlation across both channels of the three
takes was 0.956. The uncalibrated onset difference
varied by 1.60 ms. The eight hardware takes used 2,048 frames and logged
zero xruns or dropped MIDI events.

Two refitted 4,450 Hz records extend the kick decays for those programs.
The mono index `4` record retains its first 1,669 source frames and
extends from 2,298 to 3,961 frames. The stereo low-velocity index `10`
record retains its first 1,335 frames and extends from 1,848 to 4,228
frames. The refit used the earlier effects-bypassed takes and the measured
playback interpolation. The other 997 PCM records were checked byte for
byte against the comparison ROM. All record endpoints and loop starts
remained exactly zero.

Six fresh velocity-80 hardware takes covered drum pad 1 in `57`–`59`.
The original ROM exceeded the 1 dB decay limit on every take. With the
refitted ROM the largest audible 50 ms decay error was 0.897 dB. The
largest RMS and dominant-octave errors in the two 60 ms windows were
0.039 and 0.047 dB. The attack windows gave the same results before
and after extending the decays.

Index `4` used the same waveform across all eight screened velocities
from 48 through 120. A single layer now selects the record across 1–127
in the local ROM. Eight additional takes of program `57` drum pad 1 at
velocities 49, 70, 94 and 119 reproduced the attack within 0.038 dB RMS
and the audible decay within 0.875 dB. The uncalibrated onset difference
varied by 0.248 ms in those eight takes. The hardware sessions used
44.1 kHz and 2,048 frames, with zero xruns and dropped MIDI events.

The combined local 999-record image includes these kick records and
the earlier program `53` snare refit. The four corrected PCM records
matched their respective qualification images byte for byte. The
combined image reproduced the six program `57`–`59` comparison scores.
Replaying 22 calibrated snare comparisons against the previous program
`53` recordings gave at most 0.391 dB RMS error and 0.777 dB decay error.

For program `58` drum pad 1, a dense sweep between velocities 89 and
110, with the earlier probes at 88 and 111, identified three waveform
groups. The low group lasts through 89, the middle group covers 90–110,
and the high group starts at 111. Each classification met 0.995
correlation in both audible 60 ms windows against its group reference.
Eight fresh boundary takes at velocities 89, 90, 110 and 111 reproduced
the hardware transitions. A three-layer diagnostic ROM also played two
fresh velocity-118 strikes. The low layer stayed within the audio limits.
The middle layer reached 1.26 dB decay error, and the high layer reached
2.20 dB RMS error in the second 60 ms window. The first source fit had
applied the comparison high-pass filter during the PCM crop. Rebuilding
the middle and high records from the raw channels removed that transfer
error. Twelve fresh strikes at velocities 89, 90, 104, 110, 111 and 118
gave at most 0.0271 dB RMS error, 0.0424 dB dominant-octave error and
0.790 dB audible decay error. The lowest aligned correlation was 0.99739.
The uncalibrated onset difference varied by 3.58 ms. The combined bank
still needs a free record for the middle layer.

To test whether the new layer could share an existing slot elsewhere in
the bank, two takes per velocity compared index `297` against index `298`
with layer level 64. At velocities 48, 80 and 112, the largest audible
decay error was 0.265 dB after alignment and the lowest 60 ms correlation
was 0.9985. The uncalibrated relative onset shifted from −7.50 ms to
+0.143 ms across those velocities. The two records stay separate in the
combined bank pending a calibrated start-position fit.

Screening the 942 nonlooping records in the earlier bank found other
sources that could share PCM. A test of five replacements used 30 fresh
dry strikes at velocities 48, 80 and 112. Index `417` shared index
`461`'s velocity-80 PCM for its lower two anchors. Index `428` shared
index `435`'s velocity-80 PCM at level 64, and index `558` shared index
`554`'s velocity-80 PCM at level 85. The 18 comparisons for these three
changes had at most 0.076 dB attack RMS error and 0.228 dB audible
decay error. The weakest attack correlation was 0.99738.

The index `402` replacement still gave an attack correlation below
0.93 on one anchor. The index `426` replacement reached 3.68 dB decay
error. The final bank uses separate records for those indices. The three accepted
replacements made room for the measured middle layer of index `10`,
bringing the combined bank to 997 PCM records. The three-layer kick
reproduced its earlier hardware comparison scores in the combined
bank. Its source rates, zero crossings and loop points were verified
from the packed image.

The index `297` and `298` sweep recorded 13 velocities per sound. For
index `297` the stepped start-offset formula at depth 6 and a fitted
source rate of 22,255 Hz matched the measured offsets within 0.092 ms.
The first continuous reconstruction reproduced the transitions, with
a 0.279 ms span in the uncalibrated onset differences. Its calibration
take released the note at 1.1 seconds, leaving an incomplete natural tail.

The extended record uses the longer velocity-127 take and retains
its first 21,142 source frames from the first reconstruction. Fourteen
new dry strikes at velocities 42, 43, 63, 64, 84, 85 and 127 used a
2.2-second Note On. In the 997-record bank the largest attack RMS
error was 0.0482 dB, and the largest audible 50 ms decay error was
0.315 dB. The range of uncalibrated onset differences was 0.227 ms.
These hardware takes used 44.1 kHz and 2,048 frames with zero xruns
and dropped MIDI events. The same bank kept the three-layer kit `58`
kick within 0.790 dB decay error in its twelve hardware comparisons.

Dry recordings of all 24 drum and percussion pad assignments and three
bass notes per kit screened programs `61`–`64` at velocity 80. All 108
takes were compared. At 0.995 correlation in both audible 60 ms windows,
57 of the 100 assignments had one candidate, 36 had multiple candidates
and seven had no consistent candidate. The three bass notes gave index
`600` as the sole candidate for each of the four programs. These candidate
sets still need the other velocities and the stock mix comparison. All
four sessions ran at 44.1 kHz and 512 frames with zero xruns and zero
dropped MIDI events.

The fitted drum and percussion levels for `61`–`64` were `95/80`,
`92/99`, `93/89` and `84/83` against program `00` drum level 98. Layer
gain narrowed the velocity-80 screen to 62 single candidates. Another
76 dry takes at velocities 48 and 112 yielded 90 single candidates,
three ambiguous assignments and seven without a consistent match.

The effects-bypassed comparisons yielded 65 unique level, pan and integer
tuning fits for 95 eligible pads at 0.12 dB gain tolerance and 0.995
waveform correlation. Of these, 62 also had a single sound index. Across
the 20 sessions, 184 dry and 107 effects-bypassed targets supplied usable
takes. Each accepted session logged zero xruns and dropped MIDI events.
One capture with an xrun was repeated, and five long retakes completed
the previously unfinished tails. The longest active bin ended at 2.50 s.

Program `64` percussion pad 11 exceeded the standard attack detector's
window in its bypass take and both retakes. The waveform detector found
the same onset at 145.65 ms relative to the recorded MIDI schedule in
all three takes. The lowest repeat correlation was 0.99877 in the
aligned 60 ms windows. Both additional strikes with a 650 ms Note On
retained the delayed attack. Their aligned dry comparison gave one fit
for index `422`, with level 99, pan 39 and tune 0. That gives 66 pads with
unique control fits, 63 of which also have a single sound index. The
relative onset still needs calibration. The new sessions used 44.1 kHz
and 2,048 frames. JACK returned to 64 frames with the same routing and
both OCTA-CAPTURE preamps at sensitivity index 28.

For programs `65`–`68`, the initial dry screen and the subsequent
velocity-48 and velocity-112 follow-ups yielded 93 unique assignments,
one ambiguous assignment and six without a consistent match. The fitted
drum and percussion levels were `85/82`, `95/87`, `93/84` and `98/99`,
using program `00` drum level 98 as the reference. The effects-bypassed
comparisons yielded 72 unique level, pan and integer tuning fits for the
95 drum and percussion pads that passed the standard attack screen.

Longer 650 ms Note Ons gave unique velocity-80 waveform candidates for
two delayed pads in program `65`. Drum pad 10 pointed to index `351`
in both takes, with the onset detector reading 142.65 ms. Percussion
pad 11 pointed to index `422` in both dry takes. Its two bypassed takes
gave level 94, pan 39 and tune 0, bringing the group to 73 unique
control fits. Their onsets were 145.65 ms after the recorded MIDI
schedule. The late pads still need calibrated onset comparisons.

The capture audit counted 170 usable dry and 107 usable effects-bypassed
targets at 44.1 kHz and 2,048 frames. Four long retakes recovered
unfinished tails. The longest retake stayed active through 6.55 seconds
on program `68` drum pad 10. Every accepted session logged zero xruns
and dropped MIDI events. JACK returned to 64 frames and the original
routing.

For programs `69`–`72`, the dry screen and the velocity-48 and velocity-112
follow-ups gave 86 assignments with one candidate, six with two candidates
and eight without a consistent match. At kit `00` drum level 98, the fitted
drum/percussion header levels were `98/99`, `93/99`, `97/97` and `98/99`
in program order. The bypass comparisons fitted level, pan and integer tuning
uniquely for 79 pads. Of those, 71 also had a unique sound index.

Two 650 ms Note Ons on program `72` percussion pad 11 both pointed to
index `422`, above 0.9994 correlation at a measured onset of 145.65 ms.
Only one of the two dry repeats on the same pad in program `71` pointed
to that index. The effects-bypassed repeats gave no unique control fit for
either pad. Both gates and onset offsets remain part of the test evidence.

The hardware audit accepted 166 dry targets and 107 effects-bypassed
targets under the standard attack screen. Five extended retakes recovered
all five unfinished tails. The 23 sessions used 44.1 kHz and 2,048 frames
with zero JACK xruns and zero dropped MIDI events. JACK returned to
44.1 kHz and 64 frames with the original routes and both preamps at
sensitivity index 28.

The velocity-80 dry screen for `73`–`76` compared all 108 takes. At 0.995
correlation in both audible 60 ms windows, 56 of the 100 assignments had
one candidate, 39 had multiple candidates and five had no consistent
candidate. Comparing levels with `tools/fit_kit_levels.py` narrowed five
more assignments to one candidate. Follow-ups at velocities 48 and 112
brought the totals to 84 single candidates, ten ambiguous assignments
and six without a consistent match. The three bass notes in each program
pointed to index `600`.
The drum and percussion fit against the kit `00` drum reference gave
levels `92/80`, `99/99`, `87/99` and `99/94` for the four programs in
order. The bypass comparisons fitted level, pan and integer tuning
uniquely for 83 pads, including 72 with a unique sound index.

Program `76` percussion pad 11 again matched index `422` across three
650 ms dry Note Ons. The lowest attack correlation was 0.99868 and the
onset detector found all three at 146.64 ms. The three bypassed repeats
had onsets at 144.65–153.63 ms and left the control fit open.

The standard attack audit accepted 186 dry and 107 effects-bypassed
targets over 18 sessions. The four earlier dry sessions used 512 frames
and the 14 follow-up sessions used 2,048 frames. All used 44.1 kHz with
zero JACK xruns and zero dropped MIDI events. Every accepted take captured
its full audible tail.

A diagnostic ROM used the recovered assignments and controls for 72 pads
with the reconstructed PCM. The independent hardware pass recorded 32
effects-bypassed hits on eight pads at velocities 80 and 112, and ran at
44.1 kHz with zero xruns or dropped MIDI events. Using the earlier fixed
capture gain and polarity calibration, six pads were approximately 5.2 dB
louder in firmware playback. Their seven PCM records still used the
level-84 diagnostic normalization.

Applying the documented level-84 to level-98 correction of −5.20058 dB to
those seven PCM records gave at most 0.113 dB RMS error and 0.037 dB
dominant-octave error in the two 60 ms attack windows of the 16 replayed
holdout cases. Twelve met the 1 dB decay limit. The remaining four used
index `21`. The physical unit still had a tail in the 350–400 ms window,
where the firmware output was effectively silent with pad Decay 0. The
diagnostic image retained 997 PCM records, 635 multisamples and 57 loops
with zero-crossing endpoints.

Using the same PCM, a short-gate sweep of the original firmware recovered
the index `21` tail with pad Decay 99. Changing Release had no observed
effect. The frozen ROM changed two program bytes from 0 to 99, one for
drum pad 1 in each of programs `75` and `76`. Across 36 fresh
effects-bypassed hardware takes at velocities 48, 80 and 112 with 120,
250 and 1,000 ms Note Ons, the aligned comparisons had at most 0.333 dB
error in audible 50 ms decay windows, 0.037 dB attack RMS error and
0.053 dB dominant-octave error. The adjusted value is supported by the
playback comparison. The actual factory program bytes remain unread.

The velocity-80 dry screen for `77`–`80` compared all 108 takes. At 0.995
correlation in both audible 60 ms windows, 64 of the 100 assignments had one
candidate, 31 had multiple candidates and five had no consistent candidate.
The layer gain fit narrowed eight more assignments, leaving 72 single
candidates and 23 ambiguous assignments. The three bass notes in each
program pointed to index `600`. Against the kit `00` drum reference, the
fitted drum and percussion levels were `99/75`, `80/75`, `94/80` and `99/85`
in program order. All four accepted sessions ran at 44.1 kHz and 512 frames
with zero xruns and zero dropped MIDI events. The direct stock-to-dry fit
found waveform differences at 95 of 96 drum and percussion pads. The last
pad also yielded no compatible level and pan pair. Four pads in Studio03
have a separate [effects-bypassed comparison](sound-rom.md#pad-level-and-pan-from-paired-captures).

Velocity-48 and velocity-112 follow-ups brought this group to 88 unique
sound assignments, four ambiguous assignments and eight without a
consistent candidate. The effects-bypassed comparisons uniquely fitted
level, pan and integer tuning for 73 pads. Of those, 68 also had a
single sound index. Three extended dry notes confirmed index `422` on
program `77` percussion pad 11. Two of three supported that index in
program `79`. Program `78` and the bypassed controls on all three pads
remain unresolved.

The 22 accepted sessions covered 162 dry and 105 effects-bypassed targets
under the standard attack screen, with zero JACK xruns and dropped MIDI
events at 44.1 kHz. A drum follow-up for program `78` was discarded after
one xrun and repeated successfully. An extended retake captured the full
tail on program `80` drum pad 11. JACK returned to 64 frames, with the
original routes and both OCTA-CAPTURE preamps at sensitivity index 28.

The velocity-80 dry screen for `81`–`84` compared all 108 takes. At 0.995
correlation in both audible 60 ms windows, 68 of the 100 assignments had one
candidate, 17 had multiple candidates and 15 had no consistent candidate.
The layer gain fit narrowed six more assignments, for 74 single candidates
and 11 ambiguous assignments. The three bass notes in each program pointed
to index `600`. Using level 98 as the kit `00` drum reference gave equal drum
and percussion levels for each kit, at `99`, `85`, `95` and `85` in program
order. Four sessions at 44.1 kHz and 1,024 frames were accepted with zero
xruns and zero dropped MIDI events. Other velocities and the stock mix
still need comparison against firmware playback.

The velocity-80 dry screen for `85`–`88` compared all 108 takes. At 0.995
correlation in both audible 60 ms windows, 67 of the 100 assignments had one
candidate, 23 had multiple candidates and 10 had no consistent candidate.
The layer gain fit narrowed another 13 assignments, for 80 single candidates
and 10 ambiguous assignments. The three bass notes in each program pointed
to index `600`. Against level 98 on the kit `00` drum reference, the inferred
drum and percussion levels were `94/99`, `98/91`, `99/98` and `70/77` in
program order. All four sessions ran at 44.1 kHz and 1,024 frames with zero
xruns and zero dropped MIDI events. Other velocities and the stock mix still
need comparison against firmware playback.

The additional velocity-48 and velocity-112 dry comparisons for `81`–`88`
gave 171 unique assignments, four ambiguous assignments and 25 without
a consistent candidate. Effects-bypassed captures fitted level, pan and
integer tuning uniquely for 137 pads. Of those, 133 also had a unique
sound assignment. These counts use the standard attack screen.

Longer 650 ms notes on program `82` drum pad 8 matched index `539` in
two of three dry takes, both at about 145.65 ms after the scheduled MIDI
onset. The bypassed repeats left the control fit open. On program `83`
percussion pad 11, one of three dry takes matched index `422` at 0.99986
correlation. All three bypass repeats fitted level 94, pan 39 and tune 0.
On program `85` percussion pad 11, all three dry takes matched index
`422` and all three bypass takes fitted level 92, pan 50 and tune 0.
The late onsets still need independent timing calibration.

The audit covered 302 dry and 214 effects-bypassed targets with full
tails under the standard attack screen. All 44 sessions passed the
44.1 kHz capture checks with zero xruns and zero dropped MIDI events.
The session set includes the eight earlier 1,024-frame dry captures.
The follow-ups used 2,048 frames. JACK returned to 64 frames with the
original graph and input sensitivity index 28 on both channels.

The local diagnostic image applies the [packed PCM gain correction](sound-rom.md#transferring-packed-anchors-to-a-factory-program)
and the fitted pad controls. A sweep tested Decay values 0, 96 and 99
against the earlier velocity-80 bypassed captures. Six pads used Decay 99
in the image frozen for the independent comparison.

The two independent sessions recorded 48 strikes on 16 pads with 16
different assigned sounds. The three cases per pad used velocity 48 at
650 ms, velocity 80 at 250 ms and velocity 112 at 120 ms. The sessions
had zero xruns or lost MIDI events. Attack alignment yielded 44 cases
within 0.5 dB RMS and 1.5 dB dominant-octave error. Thirty also stayed
within 1 dB in all audible 50 ms decay windows. At velocity 112 and
120 ms, three of the 16 cases met the decay limit. In several of those
comparisons, the hardware tail stayed audible after emulator output
had ended.

The three strikes on program `85` percussion pad 1 reproduced the attack
shape for index `443` but were about 5.2 dB too loud in firmware playback.
Its three extended PCM records came from a separate prototype outside the
two corrected source directories. Program `82` percussion pad 11 also
had a velocity-48 attack error above tolerance. Relative timing and the
effects-enabled factory mix remain open.

A new independent matrix for `81`–`88` used 160 ms and 410 ms holds at
velocities 80 and 112 on 12 pads. For index `443`, it used both holds
at velocities 48, 80 and 112, with two repetitions per case. The frozen
ROM uses the five corrected PCM records and Decay 99 on ten more pads,
selected by comparing Decay 0, 98 and 99 against the preceding recordings.
All 60 new strikes met the 0.5 dB attack RMS and 1.5 dB dominant-octave
limits. In 46, all audible 50 ms decay windows also met the 1 dB limit.
For index `443`, the largest attack RMS error was 0.018 dB. Eight of its
12 decay comparisons met the limit. Index `171` still exceeded the decay
limit on all four strikes, despite the longer recorded tail.

The velocity-80 dry screen for `89`–`99` compared all 297 takes. At 0.995
correlation in both audible 60 ms windows, 186 of the 275 assignments had
one candidate, 68 had multiple candidates and 21 had no consistent
candidate. The layer gain fit gave 219 single candidates and 35 ambiguous
assignments. All three bass notes in each kit pointed to index `600`.
Using level 98 on the kit `00` drum reference, the fitted drum and
percussion levels in program order were `88/96`, `92/92`, `90/92`, `88/90`,
`95/98`, `93/90`, `88/99`, `92/92`, `99/99`, `99/88` and `94/99`. The 11
dry sessions ran at 44.1 kHz and 1,024 frames with zero xruns and zero dropped
MIDI events. A follow-up captured the same 297 targets with only the
master effects bypassed. These recordings retain the factory pad envelope
and filter. The indexed sample sources use a separate dry configuration
with Attack 0, Decay 0 and MIDI holds long enough for the entire tail.

With the added velocity-48 and velocity-112 dry takes, 248 of the 275
assignments had one gain-compatible index, six were ambiguous and 21 had
no consistent match. Of the 264 drum and percussion pads, 202 had a unique
level, pan and integer tuning fit. 194 also had a unique sound index.
The standard capture audit accepted 399 dry and 293 effects-bypassed
targets with complete tails. The 64 accepted sessions ran at 44.1 kHz
with zero xruns and dropped MIDI events. JACK returned to 64 frames
with the original routes and input sensitivity index 28 on both channels.

The standard attack screen rejected ten longer dry retakes. Examining
their isolated attacks before Note Off found six unique matches above
0.998 correlation, beginning 144.6–149.6 ms after the scheduled MIDI
onset. Four matched sound `422` on percussion pad 11 in `93`, `94` and
`96`. Two matched sound `466` on `90` percussion pad 11 and `99`
percussion pad 6. These diagnostic matches still need a calibrated
timing comparison and were kept out of the standard fit counts.

The next independent comparison included one drum pad and one percussion
pad from each program `89`–`99`, covering 22 distinct sounds. The two
velocity-80 strikes per program used 160 ms and 410 ms holds, with master
effects bypassed. All 22 captures had full tails and no xruns or dropped
MIDI events at 44.1 kHz and 2,048 frames. With the original v1.02 firmware,
21 met the attack RMS and dominant-octave limits, 17 met the decay limit,
and 16 met all three limits. The comparison aligned attacks and leaves
the absolute transport and relative gate timing tests open.

The diagnostic ROM now combines the recovered pad settings from programs
`29`–`99` in one image. A pad enters the combined set when its
multisample index is unique after the gain fit and its level, pan and
integer tuning fit uniquely in a valid effects-bypassed take. The ROM
contains all 100 program slots, including 1,215 fitted pad settings
across 71 programs. It adds 850 pads with no conflicts and retains
the packed PCM and loop points. To check the merge, the original v1.02
firmware rendered one fitted pad from each of programs `29`–`88`. In 46
of the 60 comparisons, both stereo channels reached 0.98 correlation in
both 60 ms attack windows. In 45, the RMS errors also stayed within
0.5 dB in both windows. This merge check used the recordings that
supplied the pad fits.

Across `89`–`99`, 249 complete velocity-80 drum and percussion takes could
be paired with the stock captures. Bypassing all master effects changed
first-60-ms RMS by more than 0.5 dB on at least one channel of 201 pairs.
Separate effect toggles on `89` drum pad 5 and `99` drum pad 1 showed an
approximately 7 dB drop when bypassing the compressor alone. On those two
pads the restored stock attacks matched within 0.001 dB and at least 0.9994
correlation. The two percussion probes did not reproduce their stock
attack shapes after restoration and need repeated captures.

A 44.1 kHz hardware round trip compared a kick, a percussion hit and a bass
note before the dry changes and after the scheduled restore. With Bank Select
and Program Change on both channels, the corresponding stock recordings
matched above 0.9999 correlation in both channels after timing alignment.
The 512-frame capture reported zero xruns and zero dropped MIDI events.

The first isolated reference pass for program 00, at MIDI velocity 80,
detected all 24 pad attacks without clipping. Its three bass probes used
the bass program already selected on the reference unit. At
44.1 kHz and a 512-frame JACK period, the pass and its retake had zero xruns
and dropped MIDI events. Drum pad 12 (note 53) needed a 6.5-second window.
Its last active 50 ms bin ended 3.25 seconds after the Note On timestamp.
The matching emulator render and the other velocities and presets are pending.

The pattern and sound list also prints entry `100` as `80sR+B`. Diagnostic
captures on the reference unit used Bank MSB 0 and LSB 0 with programs
`00`, `99`, `100` and `101`. The kick and snare signatures for each
program repeated across two selection orders. For program `100` the
aligned waveform correlation was over 0.999 for both notes. Both sessions
reported JACK xruns at 44.1 kHz and 64 frames. Include the additional
programs when determining the physical kit inventory, and verify their
displayed names directly on the unit. [Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf), [Alesis reference manual, p. 48](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf)

### Individual master effects on program 42

Four drum pads in `42` were recorded at velocity 80 with stock settings,
each master effect bypassed separately, all three bypassed, and stock
settings restored. The first 60 ms of the restored attacks agreed with
stock to within 0.001 dB RMS and had correlation above 0.99996. The
all-bypassed attacks agreed with the preceding effects-bypassed session
to within 0.010 dB RMS.

Bypassing EQ accounted for most of the attack change. The EQ-bypassed
attacks matched the all-bypassed attacks within 0.075 dB RMS and at least
0.99776 correlation. Bypassing only the compressor reduced first-60-ms
RMS by 8.975–9.045 dB while retaining at least 0.9990 correlation with
stock. Bypassing only reverb changed that RMS by at most 0.029 dB. These
measurements constrain attack processing. The effect parameter values
and the reverb decay remain open.

All 24 attacks passed clipping and onset detection at 44.1 kHz and
1,024 frames with zero xruns or dropped MIDI events. The last 50 ms of
the all-bypassed snare window was still active. Its attack is included
in the comparisons above.

## User memory backups

Alesis documents a User-data MIDI dump on System Setup page 17. Its Trigger I/O
archive supplies a reference dump with 100 User drum/percussion kits, 2,400
pad assignments and the User 00 pattern `World 2`. The dump reports application
`V1.01a` and sound ROM `V1.04`. The included setup instructions identify the
destination as User memory. Factory kit verification still uses independent
captures from the Preset bank. [Alesis transfer instructions](https://support.alesis.com/support/solutions/articles/69000856472-alesis-sr18-how-to-transfer-song-pattern-data-between-two-sr18-s), [Alesis Trigger I/O archive](https://www.alesis.com/rscdn/919/downloads/sr18_trigger_io_setup.zip)

An individual factory pattern can also be copied into an empty User slot
before sending a backup. Use a named pattern and record the original pattern
number, selected variation and destination slot. `SAVE TO PATT` saves the
pattern with all its sub-patterns, while the sub-pattern copy operation copies
the selected variation. Verify the copied pattern's timing, events and kit
assignment against playback from the Preset bank. The sample PCM lives in
the separate sound ROM.
[Alesis reference manual, pp. 35 and 52](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=35)

With the three-note `TIMING` diagnostic installed as Preset 00,
hold SAVE/COPY and press REC on the emulated panel. Export the
User memory through System Setup page 17. Firmware 1.02 sends
two packets for User slot 00, a 76-byte Pattern file of type 2.
Both exported pages match the corresponding bytes in serial
flash. The version 1 file has a 34-byte header and 12 tracks.
Each track begins with a little-endian 16-bit event count.
Each six-byte event has a tagged little-endian tick word and
four payload bytes. Shifting the tick word right by two gives
0, 96 and 192 for the diagnostic notes. The low two bits are
1 for all three notes. The inspector preserves the tag and
payload separately.

The same decoder reads the 4,666-byte `World 2` Pattern in the
official Trigger I/O archive. Its twelve tracks contain 768
events and account for the complete record. Alesis lists it
as User 00 in the published pattern list. [Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf#page=1)

Seed only the 78 serial-flash pages for `World 2` and boot
firmware 1.02. The System Setup export produces the same
4,666-byte file, with the same decoded tracks and SHA-256
`c098b1e916a125726d8740e52f8cb0a75961ca6c979c67d26beedf9fe587c9fb`.
The exported flash image matches the input byte for byte.
Playback of the hardware's Factory preset sequences remains
an independent comparison.

The PRESET/USER contact is row 0, column 0. In firmware 1.02
the panel dispatch entry for key 1 reaches `0x1793e` and calls
the bank toggle at `0x9424`. To verify recall, boot the flash
containing `TIMING` as User 00 with the Preset pattern table
empty. Press the contact at core cycle 600,000,000 and release
it at 628,000,000. Send MIDI Start, 80 clocks at 120 BPM and
Stop, with the first clock completing at cycle 900,128,000.
Use the same MIDI sequence with `TIMING` in Preset 00 and
blank User flash, leaving the panel in the Preset bank.

The two runs produce the same 410,366 timestamped SPORT0
words through core cycle 1,900,000,000. The first nonzero
word is at cycle 900,344,420. The trace SHA-256 is
`739fcd136bb31046baaefa933a6d8993d6217259ce8c12a1cf89e82fc4365d72`.
Selecting User 00 with blank flash produces 205,183 silent
stereo frames under the same schedule. All three runs return
Start, 80 Clock bytes and Stop. Exporting the flash after
User playback reproduces the input byte for byte.

Repeat the User-bank test with the 78 pages for Alesis's
`World 2` and the reconstructed kit bank, leaving the
Preset pattern table empty. The 205,183-frame run contains
189,552 nonzero primary words and returns the same transport
and clock messages. Blank User flash with the same ROM and
panel and MIDI sequence produces entirely silent frames.
The seeded flash is byte-identical after playback. This
exercises a manufacturer-supplied User pattern through the
original sequencer and the current reconstructed kits.

Test the SAVE/COPY and ERASE startup combination on the emulated
panel with the exported `TIMING` User 00 pages loaded. Firmware
1.02 takes the startup reinitialization path and writes erased
bytes throughout the 1 MiB User flash export. User 00 then emits
silent stereo PCM and still returns MIDI Start, 80 clocks and
Stop. This test used only the emulator and a synthetic preset
directory. Use User backup or per-pattern copies to preserve
existing recordings on physical hardware.

The local ALSA sequencer receiver recorded all 59,017 bytes of the Alesis
Trigger I/O backup from a temporary local MIDI source. The received file
matched the original byte for byte, including all 678 data packets and the
packet-count trailer. Receiving a backup from the physical SR-18 remains
pending a front-panel send.

Of the 503 distinct pad sound names in the dump, 491 match the published
sound list exactly and six more match after ignoring case. Slot names also
differ from the printed Kit List at slots 34, 48 and 59. Preserve the original
names for comparison and verify any proposed alias against the hardware.
[Alesis pattern and sound list](https://www.alesis.com/rscdn/919/documents/sr18_patternsoundlist.pdf)

The published sound numbers combined with the archive's pad names pointed to
19 of 156 single waveform candidates across Preset programs `00`–`03`,
`61`–`64` and `73`–`76`. A fitted offset between printed numbers and native
indices used programs `00`–`03` and `61`–`64` as training evidence. Applied
to the separate `73`–`76` recordings, it found 35 of the 52 single waveform
candidates, including 15 of 25 for names absent from training. The offsets
can prioritize candidate comparisons. Preset assignment requires independent
waveform, velocity and timing evidence.

A refit through `76` was frozen before matching programs `77`–`80`. Among
the 59 single waveform candidates with a unique printed sound number, the
refit pointed to 34. It matched 15 of the 37 single candidates with names
absent from training. Directly using the printed sound number agreed with
seven of the 59 candidates. Keep recording-based assignments for further
firmware tests.

The v1.02 backup sender at `0x00000004` emits commands `04`, `05` and `06`
using the Alesis SysEx prefix `f0 00 00 0e 2d`. Command `04` supplies two
NUL-terminated version strings. The packet and count records use the MIDI
packing routine at `0x00003e30`. One mask byte supplies bits 6 through 0 as
the high bits of the next seven data bytes. The final group may be shorter.

Each decoded command `05` has a little-endian sequence number, a checksum
byte, a reserved byte, a little-endian source sector number and a 64-byte
filesystem page. The sum of all 70 bytes modulo 256 is 255. The page's
little-endian 32-bit header stores the file type in bits 0–3, slot in 4–10,
logical page number in 11–22 and payload length in 23–28. Payloads form a
file in logical page order. The last byte is the file's own complement
checksum. Command `06` carries the little-endian packet count.

The compact kit reader at `0x0000af6a` handles 24-pad drum/percussion files
(type 4) and one-pad bass files (type 5). A 16-byte header precedes the pad
records. Each stored sound name identifies a multisample by its internal
name. Save the dump hash, slot, layer and pad with any derived mapping.

To exercise the boot-time reader, six synthetic filesystem pages for User
kit 07 were placed at the start of a 1 MiB flash image. Unmodified firmware
v1.02 read the kit name and first pad sound over SPI and reached the kit
reader's post-load path at `0x0000b1c0`. The exported flash was byte-for-byte
identical to the input. A separate fixture wrote a byte through SPI, waited
for programming to complete, and read that byte after a fresh emulator start.

Holding SAVE/COPY at row 2, column 7 through power-on took the v1.02 startup
branch at `0x00003b06`. The display SPI writes contained `RESTORE` and
`MIDI`. A paced 552-byte MIDI transfer of the synthetic Kit 07 backup
then programmed flash through the original restore handler. The exported
1 MiB matched the previously boot-tested image byte for byte. This probe
covers a synthetic User kit in the emulator. Hardware backup and recall
comparisons remain pending.
[Alesis reference manual, pp. 52–53](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf)

With the same User kit seeded in flash, the panel sequence from
[Quickstart](quickstart.md) reached System Setup page 17 and started the
original v1.02 backup sender. The 546-byte UART export contained six data
packets and one 352-byte User Kit 07 file. The file hash and all 24 pad
records matched the restore fixture. Flash before and after the export
matched byte for byte. The diagnostic sound ROM supplied an empty version
string, recorded as `null` in the inspection report. Keep the named sound
ROM version for the comparison with a physical dump.

## Observable behavior

- Compare startup version, display, LEDs and responses to the same panel and
  footswitch actions. Exercise reset, user data retention and backup round trips
  with separately identified test data.
- Compare ordered MIDI events for drum, percussion and bass, including Note On,
  Note Off, velocity, channel, Program Change, clock and pattern playback. Cover
  A/B transitions, fills, song changes, swing, mute, note-off/gating and choke
  groups. Apply the audio onset tolerance to comparable event and gate timings.

An OCTA-CAPTURE probe recorded both MIDI directions and stereo audio at
44.1 kHz. The SR-18 played the MIDI control note, and the capture reported
zero xruns and zero dropped MIDI events. The external MIDI Start and Clock
portion yielded no audible pattern and no MIDI return under the unit's
settings for that run.

After MIDI OUT was connected to the OCTA-CAPTURE, an ALSA sequencer monitor
observed 40 Note On and 40 Note Off messages for note 41 on MIDI channel 1.
This confirms that the interface receives note messages from the SR-18.
Pattern event order and clock timing still need a controlled comparison.

For a hardware master-clock reference, route the SR-18's MIDI OUT / THRU
to the capture interface's MIDI IN and use the front-panel PLAY and STOP
buttons on a named preset pattern. In System Setup, enable DRUM OUT,
PERC OUT and BASS OUT on page 3, disable CLOCK IN on page 5, enable
CLOCKOUT on page 6, and disable MIDITHRU on page 7. Record both audio
channels and the MIDI return on one capture timeline. Compare real-time
clock and transport bytes as well as note messages, and log the pattern,
tempo and layer channels for each pass. To exercise the clock-slave path,
use CLOCK IN and send the master clock and transport to the SR-18.
[Alesis reference manual, pp. 45–48 and 54](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=45)

Use `--midi-out` for the emulator side of this comparison. It records the
ordered decimal core-cycle timestamp and byte value at each completed MIDI
transmit frame. The UART fixture checks that Start and Clock go out in
order with the programmed frame interval and the same timestamps as the
board trace.

Replay the three-note diagnostic pattern in firmware 1.02 at 120 BPM
with Clock In enabled and THRU disabled. With Clock Out disabled the
UART trace is empty. Enabling Clock Out returns Start, 80 Clock bytes
and Stop in order. The 262,796 timestamped SPORT0 words are identical
in the two runs. The longest receive-to-transmit completion interval
is 0.367 ms on the guest timeline.

Insert Stop after clock 30, withhold clock for 750 ms, then send
Continue and the remaining 50 clocks. The UART trace has the same
ordered 84 transport and clock bytes as the input. The third pad
strike moves by 749.998 ms, from 0.564 ms after its original clock
to 0.562 ms after the corresponding resumed clock. This verifies an
authored pattern and the guest UART and SPORT paths. The factory
pattern comparison still needs a physical reference.

## Audio limits

Measure and report actual MIDI-to-audio latency separately for the hardware
and emulator. The emulator may respond earlier. Apply each path's independently
calibrated fixed offset only in the comparison, keeping note lengths, event
spacing and timing variation in the results. The live latency limit applies
to the emulator's measured response before alignment.

Use matched dry and stock-effect passes. Measure stereo level and channel routing
before alignment. For each intended hit, use a 1 ms RMS envelope and a threshold
relative to its pre-note floor. Measure 10–90% rise with a 10 ms RMS envelope. At
comparison gain, score tail windows of 0–100, 100–250, 250–450 and 450–750 ms
past Note Off if either capture is at least −80 dBFS in the window. Apply the
same causal second-order 20 Hz high-pass for rise and tail measurements and
retain the unfiltered results.

| Measurement | Initial limit, derived from MyWS |
| --- | --- |
| Relative onset and gate error | At most 1 ms after removing each path's independently calibrated fixed offset |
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

Use `stock_replay.py score --audible-transients` for short strikes.
When either of the two 60 ms reference windows is below −80 dBFS in both
channels, find the hardware transient in 5 ms blocks. Split its audible
extent into two windows when at least four blocks are audible. Score the
same frames from the emulator and keep the original 1.5 dB limit. If two
audible windows cannot be formed, the spectrum remains unresolved. The
report records the window bounds and the fixed-window band error for
comparison with earlier runs.

## Live qualification

An offline replay ran firmware 1.02 with the same two pad strikes in one
uninterrupted session and in 1,413 steps sized for 64 frames at 44.1 kHz.
The stepped session queued the MIDI bytes as their deadlines approached.
It produced the same 175,991 timestamped SPORT0 records and the same rendered
24-bit WAV. This checks the session boundary and serial event order.

The direct WAV export and the offline trace renderer produced byte-identical
files of 89,409 stereo frames for that replay. With one native frame fed per
call, the best-quality sinc converter first emitted PCM after 145 native frames
(3.34 ms of input). Include converter lookahead and host buffering when
measuring live latency. [libsamplerate streaming FAQ](https://libsndfile.github.io/libsamplerate/faq.html)

Feeding one native frame per call produced the first output after 145 frames
with `SRC_SINC_BEST_QUALITY`, 48 frames with `SRC_SINC_MEDIUM_QUALITY`
and 21 frames with `SRC_SINC_FASTEST`. Those input intervals are 3.341,
1.106 and 0.484 ms at the firmware's nominal frame rate.
Re-rendering the existing Ethno holdout with the same gain and alignment kept
per-channel RMS differences below 0.1883, 0.1884 and 0.1903 dB, respectively,
in the two attack windows. Relative to best quality, medium
quality changed the measured 16–20 kHz band error by at most 0.105 dB and
fastest by up to 2.67 dB. The dominant-band error changed by less than
0.001 dB for both. This comparison covers the 24 effects-bypassed takes
of four pads. The live test also needs end-to-end timing and spectral
comparison on the wider corpus.
[libsamplerate converter modes](https://libsndfile.github.io/libsamplerate/api_misc.html#converters)

A restart with the native cache retained replayed the same 89,409 PCM frames.
The runner checked for missing code before each compilation. Of 1,413
64-frame steps, 66 needed on-demand preparation because their blocks had been
evicted. Among the 600 steps after startup that used prepared code throughout,
the median wall time was 24.1 ms and the 99th percentile was 47.7 ms. The
64-frame period is 1.45 ms at 44.1 kHz. These timings cover offline execution
and resampling on the reference host before the PF9 product selection was
corrected. The two-pad offline replay after the PF9 correction reproduced
the SPORT0 trace and 44.1 kHz WAV byte for byte.

Using exact nominal-cycle deadlines for the same replay also reproduced all
175,991 SPORT0 records and 89,409 stereo PCM frames. In two pinned offline runs
on the reference host, the 598 post-startup steps that used prepared code
throughout had median and 99th-percentile wall times of 24.5 and 50.4 ms with
instruction estimates and 21.5 and 29.6 ms with cycle deadlines. These times
include resampling. Each full replay needed preparation in 70 steps.

Replaying with the Blackfin instruction-start index preserved all SPORT0
records and PCM frames again. In one same-CPU pair of runs, the 598 prepared
steps after startup took 22.8 ms at the median with the previous core and
19.9 ms with the index. The indexed run measured 32.6 ms at p99.

Selecting each prepared Blackfin variant without copying the compilation
report preserved the same SPORT0 words and 44.1 kHz PCM frames. In an isolated
benchmark alternating two prepared images, the median installation time went
from 18.05 ns to 4.48 ns per call.

Skipping calls to the Blackfin event dispatcher when no interrupt is latched
and the timer is in the future preserved the same SPORT0 stream and rendered
PCM. The median time per guest instruction in an isolated RAM load and branch
loop went from 9.36 ns to 7.66 ns. The firmware replay still exceeded the
64-frame callback deadline.

Using fixed-width little-endian transfers for mapped Blackfin RAM preserved
all 175,991 SPORT0 records and 89,409 rendered stereo frames. In a pinned
word-load and branch loop, the median went from 12.53 to 11.02 ns per guest
instruction. The separate store loop measured 11.36 and 11.33 ns.
In one same-CPU firmware replay pair, the 598 prepared steps after startup
took 17.40 and 17.50 ms at the median, with p99 times of 23.85 and 31.02 ms,
before and after the change, respectively.

Extended blocks in the instruction-only L1 banks reproduced the same 175,991
SPORT0 records and 89,409 rendered stereo frames. Across 1,413 steps, the
basic-block replay needed preparation in 70 steps and the extended-block
replay needed it in 59. In the extended replay, the 604 fully prepared steps
after startup had a median wall time of 13.23 ms and a p99 of 20.24 ms.

Counting device deadlines in both passes of that offline replay gave
241,444,954 calls to advance the board after a CPU slice. The earliest
SPORT0, timer, memory DMA or UART deadline was due after 453,148 slices
(0.188%). After another 2,172 slices there was no queued device deadline.
The counters reproduced all 175,991 SPORT0 records and 89,409 PCM frames.
The replay still executed every peripheral advance, including interrupt
forwarding.

With the board deadline cached between peripheral accesses and service
limited to due deadlines, the same replay produced identical SPORT0 records
and PCM frames. In a pinned before-and-after pair, the 604 fully prepared
64-frame steps after startup went from 13.38 to 10.36 ms at the median and
from 20.19 to 15.90 ms at p99. All 604 steps still exceeded the 1.45 ms
period. A separate replay of the firmware UART handlers returned the same
three MIDI bytes at the same core cycles before and after the change.

In a separate Kit 00 replay, 40,168,360 transfers returned to the host after
startup. Sampling every 251st transfer found 68.3% starting in SDRAM. One
L1 loop at `0xffa09786`–`0xffa097aa` accounted for 14.5%. Its forward
conditional branch skips an indirect call and falls into a backward branch
to the loop head. The instrumented replay preserved the timestamped SPORT0
records from the uninstrumented replay.

The same replay entered 5,434 distinct preparation addresses within the
first 128 KiB of SDRAM. Before core cycle 457,000,000, the CPU wrote to that
region 2,497 times. No write overlapped the window installed at the time.
The replay recorded no CPU or memory DMA writes to that region at or after
that cycle. A separate loader test overwrites an instruction later in the
installed window and exercises its replacement after `SSYNC` and `CSYNC`.
It passes with mapped RAM and traced I/O when the runner invalidates the
active block on the store.

Extended blocks in SDRAM with write monitoring preserved all 175,991 SPORT0
records and 89,409 PCM frames. In the 1,413-step offline replay, the prepared
pass needed compilation in 10 steps, down from 59. Across the 626 fully
prepared steps after startup, median wall time was 6.62 ms and p99 was
9.21 ms. The preceding replay with basic blocks in SDRAM measured 10.22 ms
and 17.26 ms over 604 fully prepared steps after startup.
In a separate instrumented run, transfers to the host after startup fell
from 34,312,675 to 17,929,896 while the SPORT0 trace stayed identical.
The MIDI-clock replay of the diagnostic preset pattern also reproduced
all 262,796 timestamped SPORT0 words.

Sampling user-space cycles in the prepared pass attributed 9.3% to the
Blackfin runtime dispatcher and 7.7% to the mapped-memory read callback.
Separate probes for gating hardware-loop updates, optimizing the LLVM module,
keeping progress local, deferring PC stores, splitting the runtime dispatcher
and reading the first mapped RAM window in generated code all reproduced the
original trace. Their p99 times across the 626 prepared steps after startup
ranged from 10.12 to 13.21 ms. The profiled baseline measured 9.36 ms over
the same steps.

Using the byte span reported by the Blackfin compiler for cache validation and
write monitoring preserved all 175,991 SPORT0 records and 89,409 stereo PCM
frames in the Kit 00 replay. In one same-CPU pair, the prepared pass needed
compilation in nine steps, down from ten. Across the 626 fully prepared steps
after startup, median wall time went from 6.71 to 6.51 ms and p99 from 11.86
to 11.74 ms. All 626 steps exceeded the 1.45 ms period. The restart test also
reused a prepared loop after data changed just beyond the loop's final jump.

Scanning toward forward conditional targets across intervening transfers and
allowing up to 96 instructions per block kept more of the branch paths in the
subroutine at `0x13342` inside prepared code. Across the cold and warm Kit 00
replays, after cycle 457,000,000 in each pass, transfers to the host fell from
35,859,792 to 26,292,318. Both traces contain the same 175,991 timestamped
SPORT0 records per replay. The MIDI-clock pattern replay also reproduced its
262,796 timestamped SPORT0 words. In a same-CPU timed pair, the 626 fully
prepared steps after startup went from 6.47 to 5.58 ms at the median and
from 9.56 to 8.02 ms at p99. The prepared pass needed compilation in four
steps, down from nine. All 626 steps still exceeded the 1.45 ms period.

Skipping host interrupt service at prepared entry when the timer and
interrupt latch are idle preserved all 175,991 SPORT0 records and 89,409
PCM frames in the Kit 00 replay. In two offline pairs pinned to the same CPU,
the p99 wall time across the 626 prepared steps after startup fell from
11.34 to 8.80 ms and from 13.51 to 10.51 ms. All 626 steps exceeded the
1.45 ms period in both pairs.

A prototype with direct host branches for decoded guest targets reproduced
the same Kit 00 SPORT0 and PCM output. Across two same-CPU pairs of 626
prepared steps, p99 changed from 11.98 to 13.21 ms and from 9.71 to 9.05 ms.
Both timings exceeded the callback budget. A separate Blackfin regression
checks that expiry of the core timer at branch retirement enters the handler
before executing the destination and saves that destination in `RETI`.

Reusing the memory bus binding for each Blackfin core reproduced the same
Kit 00 SPORT0 and PCM output. An isolated prepared branch and transfer took
41.25 to 39.74 ns in one pair and 41.48 to 38.84 ns in the second. The Kit 00
p99 times for the 626 prepared steps moved from 10.24 to 10.94 ms and from
9.70 to 9.66 ms. All steps in both pairs exceeded the 1.45 ms period.

A mapped-window lookup prototype reproduced the Kit 00 trace and PCM. For
an isolated load loop using the fourth mapped window, median time went from
9.02 to 7.78 ns and from 9.28 to 7.97 ns per guest instruction. In the firmware
replays, the p99 for the prepared steps went from 9.80 to 12.62 ms and from
8.96 to 12.55 ms. Background load varied during these pairs. The associated
Blackfin regression exercises a cross-window transfer and a subsequent RAM
rebind through the same bus callbacks.

Skipping writes to the disabled guest cycle counter preserved all 175,991
timestamped SPORT0 words and 89,409 PCM frames in the Kit 00 replay. In
two same-CPU pairs, the p99 wall time across 626 prepared steps after
startup fell from 10.213 to 9.855 ms and from 9.859 to 9.459 ms. The median
rose from 5.870 to 6.159 ms in the first pair and fell from 6.090 to
5.692 ms in the second. All 626 steps exceeded the 1.45 ms callback period
in both pairs.

In a separate instrumented Kit 00 run, 2,233 user-space cycle samples
from the prepared phase attributed 12.05% to the Blackfin runtime
dispatcher, 8.84% to the mapped-memory read callback and 6.76% to the
consumer's prepared-block installation. The timed phase breakdown of the
same 626 post-startup steps gave medians of 21.43 ms for firmware
execution and 0.24 ms for PCM conversion. Background work and the profiler
were active. The output still matched the 175,991 timestamped SPORT0
words and 89,409 PCM frames of the reference.

A prototype combined the native conditions for pending events and an
exhausted cycle budget. The Kit 00 replay preserved the same SPORT0 words
and PCM frames. In two pinned pairs the p99 wall time for 626 prepared
post-startup steps changed from 10.427 to 10.263 ms and from 10.599 to
11.175 ms. The associated regression checks that a peripheral read can
latch an interrupt at the instruction where the exact cycle deadline is
reached. The regression verifies the read result, event handler PC and
saved continuation.

Grouping straight-line Blackfin register instructions under one retirement
guard preserved all 175,991 SPORT0 records and 89,409 stereo PCM frames in
the Kit 00 replay. The MIDI-clock pattern replay also matched all 262,796
timestamped SPORT0 words. Four alternating pairs on the same CPU gave p99
times of 16.619 to 15.509 ms, 16.030 to 13.352 ms, 14.768 to 11.303 ms and
12.438 to 11.178 ms across each set of 626 prepared steps after startup.
Every measured step exceeded the 1.451 ms callback period. The comparison
measures offline execution time per step.

An offline firmware 1.02 MIDI-clock replay used the CLI's `--aot-cache` to save
3,059 native objects. Compilation, saving and replay took 185.79 seconds on the
test host. Two fresh processes on the same CPU linked all saved objects,
compiled zero blocks and completed the replay in 11.18 and 11.29 seconds.
All three processes reproduced the archived 262,796 timestamped SPORT0 words
and generated byte-identical stereo WAVs at 44.1 kHz. These measurements
include process startup and offline firmware execution.

The same MIDI-clock replay also ran in nominal 64-frame steps at 44.1 kHz.
After loading all 3,059 objects from disk, a prepared-only restart reproduced
133,509 stereo PCM frames and the same 262,796 timestamped SPORT0 words.
All 1,315 prepared steps after startup exceeded the 1.451 ms period on the
test host. Their median was 5.034 ms and their p99 was 9.359 ms.

The fixed SDRAM binding reproduced all 262,796 timestamped SPORT0 words and
133,509 stereo PCM frames in two paired runs pinned to the same CPU.
The prepared replay retired 106.411 billion user-mode host instructions
with the prior binding and 105.623 billion with the fixed binding in both
pairs, a reduction of 0.74%. The prior binding measured 7.02 and 7.23 ms
at p99 after startup. The fixed binding measured 6.96 and 9.06 ms.
All 1,315 prepared steps after startup in each run exceeded the 1.451 ms
period.

Direct native targets for static branches and guarded loop-bottom retirement
preserved the same SPORT0 and stereo WAV outputs in the CLI from both cold
and reloaded caches. The warm CLI linked all 3,059 objects and compiled none.
In two alternating pairs pinned to the same host CPU, prepared replay retired
105.623 billion user-mode host instructions before the changes and 95.868
billion after, a reduction of 9.24%. The p99 time for the 1,315 prepared
steps after startup fell from 7.604 to 4.574 ms and from 8.328 to 5.539 ms.
Each step still exceeded the 1.451 ms callback period.

Extending native Blackfin loads to all three fixed SR-18 RAM regions reduced
the prepared replay to 81.753 billion user-mode host instructions, a further
14.72% reduction. A consumer built against the installed Blackfin package
reproduced the 262,796 timestamped SPORT0 words and 133,509 stereo PCM frames
with both an empty cache and 3,059 reloaded objects. The prepared firmware
steps still exceeded the 1.451 ms callback period on the test host.

Lowering stores to fixed writable RAM while preserving the mapped-write
notification reduced the prepared replay further to 71.912 billion user-mode
host instructions. This is 12.04% below the replay with direct loads alone.
Cold compilation and warm reuse of all 3,059 objects produced the same
262,796 timestamped SPORT0 words and 133,509 stereo PCM frames. At 44.1 kHz,
the 1,315 prepared post-boot steps had a 2.985 ms median and a 4.869 ms p99.
Every step still exceeded the 1.451 ms deadline for the 64-frame period.

Grouping native RAM loads with register instructions reduced the prepared
MIDI-clock replay from 71.912 to 68.106 billion user-mode host instructions
in both paired runs, a further 5.29% reduction. Both versions reproduced
the 262,796 timestamped SPORT0 words and 133,509 stereo PCM frames, and
each warm run loaded all 3,059 cached objects without compilation.

On the same pinned CPU, the medians for the 1,315 prepared post-boot
steps went from 3.088 to 3.021 ms and from 3.174 to 2.934 ms. The p99
measurements went from 5.587 to 5.215 ms and from 5.512 to 5.277 ms.
Every measured step exceeded the 1.451 ms period. These are offline
execution times.

With MIDI Thru enabled in a separate firmware replay, the installed
Blackfin package reproduced all 15 timestamped outgoing UART bytes
and the complete SPORT0 trace of the prior core. [Blackfin change](https://github.com/Weichwolf/blackfin/pull/127)

Reusing verified Blackfin blocks within each peripheral deadline reduced
the number of times the replay returned to the outer loop to install a block.
After startup, 26,716,097 of 26,719,941 block transitions continued within the
same core run. The remaining 3,844 returned to service the board. Reuse
checks each target against the current instruction bytes.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/129)

In both paired warm runs on the same pinned CPU, host instructions fell
from 68.106 to 61.412 billion, a 9.83% reduction. The median for the 1,315
prepared post-boot steps went from 2.966 to 2.527 ms and from 3.051 to
2.520 ms. The p99 went from 5.412 to 4.723 ms and from 5.333 to 4.281 ms.
Every measured step still exceeded the 1.451 ms period at 44.1 kHz.

Cold compilation and warm loading of all 3,059 blocks reproduced the
262,796 timestamped SPORT0 words and 133,509 stereo PCM frames exactly.
A separate MIDI Thru replay preserved all 15 timestamped outgoing UART
bytes and 130,418 timestamped SPORT0 words. The separately installed
Blackfin package also passed the firmware integration tests.

An address sample of 382,852 board reads in the MIDI-clock replay found
190,054 reads of the chip ID and 192,275 reads of the SPI status or receive
registers. Checking these addresses before the RAM and peripheral search
reduced the replay from 61.412 to 57.375 billion host instructions. Reusing
the already admitted Blackfin entry on a resolved transfer reduced the
same baseline to 59.281 billion when tested separately.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/131)

Together, the changes used 55.244 billion host instructions in both warm
runs, 10.04% below the paired controls. The medians for the 1,315 post-boot
steps were 2.741 and 2.547 ms, against 2.716 and 2.702 ms. Their p99 values
were 5.204 and 4.410 ms, against 4.639 and 4.761 ms. Every step still
exceeded the 1.451 ms period. The paired runs reproduced all 262,796
timestamped SPORT0 words and 133,509 stereo PCM frames. The MIDI Thru
replay also matched all 15 outgoing UART bytes and its complete SPORT0 trace.

Skipping the RAM scan for accesses outside all stable RAM windows reduced
host instructions from 55.244 to 52.241 billion in both warm runs, a 5.44%
reduction. The median post-boot times were 2.331 and 2.324 ms, against
2.275 and 2.356 ms. The p99 values were 3.977 and 4.039 ms, against
3.441 and 3.993 ms. Each run had 1,314 of 1,315 steps above the 1.451 ms
period. A cold run rebuilt all 3,059 native objects, and each warm run
loaded them without compilation. In both cases the 262,796 timestamped
SPORT0 words and 133,509 stereo PCM frames matched exactly. The separate
MIDI Thru replay also reproduced all 15 timestamped UART bytes and
130,418 SPORT0 words.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/133)

Cached code entries now retain a view of their instruction storage. Each
reuse compares it with the prepared bytes, and a restart binds the views
to the new board before reusing any native code. The cache set index uses
the fixed table capacity. Both warm runs used 51.135 billion host
instructions, 2.12% below the paired controls. The post-boot medians went
from 2.587 and 2.597 ms to 2.413 and 2.391 ms. The p99 values went from
4.760 and 4.684 ms to 4.138 and 4.062 ms. Each candidate run had at least
1,314 of 1,315 steps above the 1.451 ms period. The on-demand and prepared-only
passes reproduced the complete 262,796-word SPORT0 trace and all 133,509
stereo PCM frames.

Using release ThinLTO, reading the current PLL divider directly and
servicing SPI status reads at the same transfer deadline reduced host
instructions from 51.135 to 48.642 billion in two paired warm replays on
the same CPU, a 4.88% reduction. The replays matched all 262,796 timestamped
SPORT0 words and 133,509 stereo PCM frames bit for bit. Across the 1,315
prepared post-boot steps, the medians fell from 2.168 and 2.178 ms to 2.161
and 2.142 ms. The p99 values fell from 3.873 and 3.736 ms to 3.736 and
3.573 ms. In each candidate run 1,314 steps exceeded the 1.451 ms period.

In a profile of the complete replay, 52.0% of sampled user-mode cycles
were in generated Blackfin code. The largest single block, starting at
`0x00012c04`, accounted for 11.9%. The firmware reads SPI status and the
chip ID inside its hardware polling loops there.

Precomputing width-specific RAM bounds in Blackfin reduced the prepared
MIDI-clock replay from 48.642 to 47.523 billion host instructions in both
pairs. The 1,315 post-boot steps had medians of 2.138 and 2.164 ms,
against 2.172 and 2.228 ms. The p99 values were 3.608 and 3.437 ms,
against 3.826 and 3.999 ms. Both candidate runs had 1,314 steps above the
1.451 ms period. Cold compilation and warm reload of all 3,059 native
objects preserved all 262,796 timestamped SPORT0 words and 133,509 stereo
PCM frames. [Blackfin change](https://github.com/Weichwolf/blackfin/pull/135)

The board supplies Blackfin with the fixed chip ID and the current SPI status
up to the next transfer deadline. At that cycle the normal SPI read advances
the transfer. Traced runs continue to record those accesses through the board
callback. The cycle-bounded reads lowered warm replay host instructions from
47.523 to 39.094 billion in two same-CPU comparisons. The replay preserved
262,796 timestamped SPORT0 words and 133,509 stereo PCM frames bit for bit.
Separate MIDI Thru and User backup replays preserved UART, audio and flash.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/137)

The saving was concentrated before startup finished. A separate count of
the prepared post-boot phase fell from 23.729 to 23.670 billion host
instructions. In the paired replays the post-boot medians were 2.307 and
2.366 ms, against 2.334 and 2.332 ms. The p99 values were 3.752 and 4.048 ms,
against 4.287 and 4.136 ms. Both candidate runs had 1,314 steps above the
1.451 ms period.

Reusing the Blackfin runtime and memory bindings across blocks and calling
the mapped-write callback directly reduced post-boot host instructions
from 23.670 to 23.196 billion in two paired warm runs on the same CPU. The
medians for the 1,315 prepared steps were 2.176 and 2.154 ms, against 2.181
and 2.130 ms. The p99 values were 3.252 and 3.603 ms, against 3.923 and
3.800 ms. Each candidate run exceeded the 1.451 ms period in 1,314 steps.
Cold compilation and warm loading of all 3,059 objects reproduced all
262,796 timestamped SPORT0 words and 133,509 stereo PCM frames.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/139)

Allowing a conditional branch to close a guarded Blackfin run reduced
post-boot host instructions from 23.196 to 22.341 billion in two paired
warm replays on the same CPU. Guarding for the slower branch outcome keeps
the actual cycle count and selected PC at retirement. The medians for the
1,315 prepared steps went from 2.703 to 2.574 ms and from 2.621 to 2.522 ms.
The p99 times were 4.730 and 4.415 ms, against 4.595 and 4.698 ms. All
1,315 steps in both candidate runs exceeded the 1.451 ms period. The
replays preserved all 262,796 timestamped SPORT0 words and 133,509 stereo
PCM frames. [Blackfin change](https://github.com/Weichwolf/blackfin/pull/141)

The board now binds the current SDRAM instruction window to Blackfin's
mapped write notification range. Native and scalar mapped stores check the
range after committing their bytes. The board checks DMA writes to its L1
instruction banks separately. Two paired warm replays used 21.308 billion
host instructions after startup, down from 22.341 billion. Both cold
compilation and warm replays yielded the same 262,796 timestamped SPORT0
words and 133,509 stereo PCM frames. At least 1,314 of the 1,315 measured
steps per candidate replay exceeded the 1.451 ms period.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/143)

The board keeps all native lookup images stable throughout each core run.
Borrowing those images reduced post-boot host instructions from 21.308
to 20.808 billion in two paired warm replays on the same CPU. The medians
for the 1,315 post-boot steps were 1.961 and 1.888 ms, against 1.904 and
1.903 ms. The p99 values were 3.609 and 3.184 ms, against 3.398 and
3.013 ms. Both candidate runs had 1,314 steps above the 1.451 ms period.
Cold compilation and warm loading of all 3,059 native objects preserved
all 262,796 timestamped SPORT0 words and 133,509 stereo PCM frames. The
separate MIDI Thru and User backup replays preserved UART, audio and flash.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/145)

A post-boot sample of the prepared 64-frame pattern replay at 44.1 kHz
attributed 64.4% of user-mode CPU cycles to native Blackfin blocks,
13.5% to `Core::run_with_limit`, 6.6% to sample-rate conversion and 6.0%
to the board's native block lookup callback. The largest individual
native blocks began at `0x0001338e` and `0xffa09786`, with 8.0% and 5.3%
of sampled cycles. The measurements used 8,690 cycle samples on logical
CPU 2. The instrumented replay preserved the timestamped SPORT0 stream
and the output PCM.

Grouping standalone DSP operations and retiring a terminal MAC at a loop
bottom reduced post-boot host instructions from 19.304 to 19.251 billion
in four alternating warm replay pairs. Cold and warm replays preserved all
262,796 timestamped SPORT0 words and 133,509 stereo PCM frames. Each
candidate run exceeded the 1.451 ms period in at least 1,314 of 1,315
steps. [Blackfin change](https://github.com/Weichwolf/blackfin/pull/159)

The wider native runs in blocks with multiple DSP products preserved the
262,796 timestamped SPORT0 words and 133,509 stereo PCM frames. In four
warm pairs, the median post-boot step ranged from 1.709 to 1.747 ms,
against 1.745 to 1.789 ms for the baseline. Host instructions rose from
19.251 to 19.291 billion. Each run still exceeded the 1.451 ms period in
1,314 of 1,315 post-boot steps. [Blackfin change](https://github.com/Weichwolf/blackfin/pull/161)

The board tracks writes to the instruction-only L1 banks so a cached
block can reuse its instruction-byte comparison when the bank version
stays current. A fixture executes an L1 entry before and after memory DMA
changes its first instruction. Disabling the version advance causes the
fixture to execute the stale instruction on the second call. Four warm
replay pairs reduced post-boot host instructions from 19.291 to 19.091
billion. The SR-18 pattern replay preserved all timestamped SPORT0 words
and stereo PCM frames.

The Blackfin lookup shortcut for a variant's first decoded entry reduced
the same warm workload from 19.091 to 18.690 billion host instructions
in four further pairs. The 262,796 timestamped SPORT0 words and 133,509
stereo PCM frames stayed identical. At least 1,314 of the 1,315 post-boot
steps still exceeded the 1.451 ms period. [Blackfin change](https://github.com/Weichwolf/blackfin/pull/163)

Grouping load-only DSP bundles reduced host instructions from 18.631 to
18.387 billion in four alternating pairs with the same replay on logical
CPU 2. The candidate preserved all 262,796 timed SPORT0 words and 133,509
stereo PCM frames. It exceeded the 1.451 ms period in 1,313 of the 1,314
prepared steps in each run. [Blackfin change](https://github.com/Weichwolf/blackfin/pull/165)

Entering a prepared LLVM block at its first guest PC reduced host
instructions from 18.014 to 17.781 billion over four warm pairs. The
median of the post-boot step medians fell from 1.745 to 1.579 ms. The
candidate preserved 262,796 timed SPORT0 words and 133,509 stereo PCM
frames. Between 1,214 and 1,313 of the 1,314 steps still exceeded the
64-frame period. [Blackfin change](https://github.com/Weichwolf/blackfin/pull/169)

Giving LLVM the expected branch frequencies improved the host layout of
prepared blocks. In four warm replay pairs the median of the post-boot
step medians moved from 1.502 to 1.458 ms and the median p99 from 2.730 to
2.607 ms. The median number of steps above the 1.451 ms period fell from
899 to 690 of 1,314. Median host cycles fell from 7.828 to 7.659 billion
while retired host instructions rose from 17.781 to 18.056 billion. The
replay preserved 262,796 timed SPORT0 words and 133,509 stereo PCM frames.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/171)

Adding the Blackfin PC-relative register forms of `CALL` and `JUMP`
preserved the 262,796 timed SPORT0 words and 133,509 stereo PCM frames in
the same SR-18 replay. The core tests cover forward and backward targets,
a call from the bottom of a hardware loop, and an unaligned target.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/173)

The same replay with Blackfin reverse-carry addressing preserved all
262,796 SPORT0 words and 133,509 stereo PCM frames bit for bit. The new
core test covers the full pointer and index address sequence and an index
increment issued alongside a load from the original index.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/175)

Adding the signed index-modify forms preserved the same 262,796 timed
SPORT0 words and 133,509 stereo PCM frames. The new core test covers
linear and circular updates, wraparound in both directions, flag
preservation and an index update issued alongside a load.
[Blackfin change](https://github.com/Weichwolf/blackfin/pull/177)

### Prepared instruction cache conflicts

In the 64-frame pattern replay, five of 2,952 distinct block addresses
mapped to the same four slots. The primary cache therefore prepared some
addresses again even with identical MIDI after restart. With the alternate
set, the first pass loaded 2,952 objects from disk instead of 2,958.
The prepared pass needed zero fallbacks in each of four runs. The
regression in `test/stream.cpp` also changes the fifth block after restart
and checks that execution stops for preparation at the modified PC.

Four interleaved runs per configuration on logical CPU 0 reproduced all
262,796 timestamped SPORT0 words and 133,509 PCM frames. Each row reports
the median of the per-run post-boot medians and p99 values. Late counts
are ranges. The step timings omit periods with fallback preparation.
One of the four previous fallback periods was after startup.

| Configuration | Fallback periods | Post-boot steps | Median ms | p99 ms | Late steps |
| --- | ---: | ---: | ---: | ---: | ---: |
| SR-18 `5939670`, Blackfin `8010d52` | 4 | 1,314 | 1.397 | 2.926 | 333–642 |
| Same SR-18 with [loop retirement](https://github.com/Weichwolf/blackfin/pull/183) | 4 | 1,314 | 1.433 | 2.339 | 461–620 |
| Loop retirement and alternate sets | 0 | 1,315 | 1.375 | 2.289 | 286–731 |

The 44.1 kHz period is 1.451 ms. These offline measurements still miss
deadlines and only cover the prepared sequence. New live input may need
additional native code.

### Repeated transfers to prepared blocks

With Blackfin `3f072e4`, a post-boot profile of the pattern on logical CPU 2
attributed 4.4% of 7,537 cycle samples to `BlockCache::find_entry` and
3.9% to the board's transfer callback. The core run loop accounted for
19.3% and generated instructions for 63.8%.

Six pairs on logical CPU 0 alternated which build ran first. Each replay
loaded 2,952 native objects and used the live PCM converter offline.
All runs reproduced 262,796 timestamped SPORT0 words and 133,509 stereo
frames exactly with zero fallback blocks. The table gives medians across
the six prepared runs of each build for 1,315 post-boot steps.

| Build | Host instructions (billions) | Host cycles (billions) | Step median (ms) | Step p99 (ms) | Late steps |
| --- | ---: | ---: | ---: | ---: | ---: |
| SR-18 `0f85f90` | 16.613 | 6.811 | 1.3075 | 2.4315 | 289 |
| Transfer hints | 16.277 | 6.613 | 1.3005 | 2.3580 | 274 |

Host instruction counts fell in all six pairs. Late counts fell in four
and ranged from 151 to 643 for the baseline and 155 to 351 with hints.
The p99 exceeded the 1.451 ms deadline in every run.

### JACK playback

The JACK client timestamps incoming MIDI against the same frame clock as
its stereo output. It boots the firmware before activation. The rendering
thread in this baseline serviced MIDI, ran native Blackfin blocks and
converted SPORT0 PCM with `SRC_SINC_FASTEST`. The JACK process callback reads the next
64-frame stereo block with one period of buffering. It supplies silence
for a missing block and counts that separately from server XRuns.

On a separate JACK dummy device at 44.1 kHz and 64 frames, an unpaced
configured-drum replay received 28 MIDI events with zero dropped events.
It reported 75 server XRuns and 4,888 missing audio periods out of 4,890.
A paced freewheel run of the same configured drum hit produced stereo
PCM for all twelve Note Ons. In nine of those hits the first sample
above the measurement threshold was 5.08–5.24 ms after the Note On on
the logical 44.1 kHz timeline. Delayed audio raised p99 to 38.33 ms across
all twelve. In a further paced replay, all 106,554 captured stereo frames
above the onset threshold matched the offline 24-bit render exactly after
one fixed sample offset. That replay still had missing audio periods.
Sustained real-time playback and whole-run digital comparison remain open.

Repeating the unpaced dummy-server test with the PC-relative branch core
and a populated disk cache delivered all 28 MIDI events. JACK reported 44
xruns and the emulator missed 4,877 of 4,879 audio periods. The twelve
scheduled drum hits produced no samples above the −80 dBFS detection
threshold in their 100 ms observation windows.

An isolated test pre-ran the firmware, then restarted the emulated board
with its native images retained before activating JACK. With a populated
object cache, the baseline's longest render was 674 ms. Preparing another
half-second of idle firmware reduced that to 408 ms. A separate pattern
replay reduced it to 370 ms. Even preparing the test's own drum MIDI
sequence left a 974 ms render in its run. Each test accepted all 28 MIDI
messages and produced no audio above −80 dBFS in its observation windows.

Preparing with the same 64-frame render boundaries and the same MIDI
timing as the live fixture left two renders that needed native preparation.
The longest render was 10.51 ms. In that run, 1,991 renders exceeded the
1.45 ms budget, and 5,024 of 5,068 audio periods were missing. The isolated
JACK server recorded 97 xruns. All 28 MIDI messages arrived, and the output
stayed below −80 dBFS. Live playback and latency qualification remain open.

### Native preparation before JACK activation

A separate offline run of the configured drum at velocity 100 populated
3,075 disk artifacts under Blackfin `ab855ef`. To test different input,
delay the entire sequence by 577 frames and change the twelve Note Ons
to velocity 96. Start each run from the same disk cache contents. After
booting to cycle 800,000,000, advance the firmware at 64-frame deadlines
on the 44.1 kHz timeline. Count each period that needs additional native
code once. The last step ends at the fixed stop cycle. This diagnostic
captures SPORT0 before PCM conversion.

| Preparation after boot | Periods needing code out of 4,581 | Disk loads during replay | Compilations during replay |
| --- | ---: | ---: | ---: |
| On demand | 60 | 315 | 27 |
| Preload 347 matching blocks | 25 | 0 | 27 |
| Preload and index interior entries | 0 | 0 | 0 |

All three traces reproduced the same 748,628 timestamped SPORT0 words.
The last configuration took 84.95 ms to preload and index on this host.
Its longest measured firmware step took 3.14 ms.

With the same initial cache, the isolated JACK dummy server at 44.1 kHz
and 64 frames received all 28 MIDI events with zero preparation periods.
The unpaced run had 19 XRuns, 4,807 unavailable periods out of 4,858 and
a maximum render time of 4.233 ms. None of the twelve 100 ms onset windows
reached −80 dBFS.

In a separate paced freewheel run the client again reported zero
preparation periods and no dropped MIDI. All twelve attacks were present,
with a logical p99 of 5.238 ms. The client reported one XRun and 552
unavailable periods out of 5,354. With one fixed offset and the live
resampler, 288,985 of 290,329 overlapping stereo frames matched the offline
PCM24 render exactly. This includes all 120,335 captured frames above
839 PCM24 counts. Another 977 expected audible frames were absent.
Neither run qualifies live playback.

### Causal live conversion

The JACK path now uses the [minimum-phase converter](architecture.md).
The default offline conversion remains unchanged. For the live filter,
an 8,192-point FFT of every 251st phase measured less than 0.001 dB
deviation through 19 kHz, at most 0.60 dB through 20 kHz and at least
71 dB attenuation from 21.5 kHz to native Nyquist. Group delay varies
with frequency. After correcting the fractional offset, mean delay was
3.07 native frames at 50 Hz and 440 Hz, 3.88 at 10 kHz and 14.37 at
19 kHz. These are converter measurements only.

The isolated JACK dummy server ran at 44,100 Hz with 64 frames per
period. Four setup messages selected dry drum 10. The probe sent note 36
at velocity 100 every 22,017 frames and searched each following 100 ms
for the first stereo peak reaching −80 dBFS. In paced freewheel mode
the twelve-hit logical p99 was 4.850 ms, down from 5.238 ms in the earlier
run. The client counted one XRun and 481 missing periods out of 5,344.
All 290,308 overlapping PCM24 frames matched an independent offline replay
with one fixed alignment and `--resampler live`.

At normal speed, the client received all 28 MIDI events and needed no code
preparation. It reported 7 XRuns, 4,841 missing periods out of 4,877 and
a worst render of 2.957 ms against a 1.451 ms deadline. None of the
twelve attacks reached the threshold. The paced latency is a measurement
on the sample timeline and does not establish real-time performance.

A second paced run covered every offset in a 64-frame period once. All
64 attacks arrived in 206–214 frames, with p99 and maximum both 4.853 ms.
All 132 MIDI events arrived. The client reported two XRuns and 1,595
missing periods out of 24,125. Of 1,435,192 overlapping frames, 1,409,923
matched exactly, including all 630,610 captured frames above 839 PCM24
counts. Another 16,425 expected frames above that threshold were absent.
Detecting all attacks does not guarantee uninterrupted playback.

Using the same Ethno trace, calibration and 24 independent hardware takes
from kits 17 and 18 as in the earlier converter comparison, the maximum
absolute per-channel RMS error in the two windows was 0.1881 dB. Relative
to best quality, the measured 16–20 kHz band error changed by at most
0.081 dB and dominant-band error by at most 0.0011 dB. The worst absolute
16–20 kHz difference from hardware remained 3.754 dB (rounded up).
Minimum attack correlation fell from 0.99878 to 0.99443.

### JACK render backlog

An isolated synchronous JACK dummy server ran at 44,100 Hz with 64 frames
per period and no real-time scheduling. The release client preloaded 484
additional native blocks. Neither run below compiled blocks during playback.
Both received all 28 MIDI events.

| Run | Callbacks | Completed renders | Late starts | Peak backlog (periods) | Over budget | Render p99 / max (µs) | Missing periods | XRuns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Normal clock | 4,900 | 4,733 | 2,440 | 185 | 1,235 | 2,660 / 3,154 | 4,004 | 21 |
| Paced freewheel | 5,194 | 4,879 | 38 | 109 | 3,402 | 2,974 / 7,916 | 379 | 1 |

The normal run exceeded the 1,451.25 µs period budget often enough to
accumulate about 268 ms of backlog at peak. Even a short render can miss
its deadline when earlier work has piled up. Only eight of twelve note
windows crossed the detection threshold within 100 ms.

In a separate instrumented run, mean thread CPU time per render was
1,411 µs and mean elapsed time was 1,420 µs. When the worker was idle
before a callback, median delay from callback entry to render start was
62 µs. A busy-wait experiment with separate CPU placement brought that
median below 1 µs but still missed 4,567 of 4,880 periods. Load and CPU
placement varied across runs. The client retains its existing sleep interval.

Paced freewheel detected all twelve attacks with a logical p99 of 4.827 ms.
After one fixed alignment, 290,180 of 290,308 overlapping stereo frames
matched offline replay with `--resampler live` at PCM24 precision. All
121,315 captured frames above 839 counts matched exactly. No expected
frame above that threshold was missing. Neither run passes live qualification.

A later check of the transfer hints used the same isolated normal-clock
setup. All four runs preloaded 513 additional blocks, received 28 MIDI
events without drops and needed zero preparation periods. JACK reported
that it could not lock memory. Rows follow execution order.

| Build | Callback periods | Missing periods | XRuns | Render p99 (µs) | Peak backlog (periods) |
| --- | ---: | ---: | ---: | ---: | ---: |
| SR-18 `0f85f90` | 4,879 | 3,959 | 23 | 2,213 | 9 |
| Transfer hints | 4,846 | 4,618 | 11 | 2,652 | 108 |
| Transfer hints | 4,834 | 2,822 | 19 | 2,133 | 4 |
| SR-18 `0f85f90` | 4,855 | 3,075 | 27 | 2,165 | 9 |

The offline reduction in host instructions did not yield a consistent
improvement in JACK playback. Missing attacks preclude a latency pass.

### Version checks for low SDRAM

Use firmware 1.02 with Blackfin `fe21963`, the same diagnostic pattern,
the live filter and logical CPU 0. Compare release `a51e92a` against
[versioned SDRAM](architecture.md) in four pairs. Run the control first
in odd pairs and the candidate first in even pairs. Measure the prepared
1,315 steps of 64 frames after startup. Each run loaded 2,952 objects
and compiled none. All eight runs matched the control's 262,796 timed
SPORT0 words and 133,509 stereo PCM frames exactly.

The first four columns of results give medians across four runs. The
last column counts all steps over 1.451 ms across the four runs.

| Entry check | Billion host instructions | Billion cycles | Median ms | p99 ms | Late / 5,260 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Compare bytes | 15.919 | 6.234 | 1.229 | 1.889 | 464 |
| Check version | 15.548 | 5.973 | 1.185 | 1.980 | 409 |

The counter saves 2.34% of host instructions. Median time fell in every
pair. The p99 rose in three pairs. The loader tests replace a dormant
function from L1 and from memory DMA. The CPU test covers both sides of
the 128 KiB boundary and spans crossing it, using mapped and traced RAM.

Repeat the pattern with the [index 91 bank](sound-rom.md#tuned-drum-pad-2).
Both versions still reproduce the same trace and PCM. Separately replay
drum pad 2 in program 61 at velocities 48, 80 and 112 with the 950 ms
gate. All 1,213,317 timed SPORT0 records and the resulting 616,404-frame
44,100 Hz WAV match the archived replay from before this change exactly.

Run the isolated normal-clock JACK probe at 44,100 Hz and 64 frames
with the new code. JACK reported a memory lock warning. All 28 MIDI
events arrived with no drops. The client preloaded 484 additional
blocks and needed zero preparation periods. Of 4,895 periods, 1,760
lacked audio. There were six XRuns and 555 over-budget renders. Render
p99 was 2,204 µs and the maximum was 2,723 µs. All twelve attacks crossed
0.0001 within 100 ms. Three arrived within 5 ms. The interpolated p99
was 28.095 ms with a maximum of 30.340 ms. Live qualification remains open.

### Audible pattern benchmark

Build a separate diagnostic ROM from a local plan with playable drum
pads 0 and 1 in kit 00 and no preset patterns. Set `PLAN` to its path and
`FIRMWARE` to the unmodified v1.02 LDR. Use the Python environment for
the sound ROM builder and install the libsamplerate development package.

```sh
cmake --preset release
cmake --build --preset release --target sr18-pattern-bench
python3 tools/build_sound_rom.py "$PLAN" build/local/timing.rom \
    --benchmark-pattern --zero-crossings
build/release/sr18-pattern-bench "$FIRMWARE" build/local/timing.rom build/local/timing-cache
```

The builder refuses to replace an existing pattern list or output file.
The 114-byte diagnostic plays pads 0, 0 and 1 at velocity 80 on ticks
0, 96 and 192. The benchmark sends MIDI Start, 80 clock pulses at
120 BPM and Stop. It runs to cycle 1,220,000,000 on demand, restarts,
preloads the cache and repeats with only prepared code. A missing block
fails the second pass. The passes must match every timestamped SPORT0
word and every byte of live-mode float PCM. Silent PCM fails. Each beat
must have nonzero SPORT0 data within 50 ms. A preceding tail can also
satisfy this activity check. Use isolated strikes for latency qualification.

Report the prepared pass at 44,100 Hz in 64-frame steps with deadlines
from cycle 457,000,000 onward. Time MIDI queueing, firmware execution,
capture and PCM conversion. The median, nearest-rank p99 and maximum
cover 1,315 steps including the final partial step. Count times above
64 / 44,100 seconds as late. This offline test excludes JACK scheduling.

With the 996-sample plan from #309, the regular image produced silence
under this transport input. The diagnostic image had 2,896 bytes free
and SHA-256 `b78222573b69347a3a331a482a3009a2df133ee50caf7df80424c68fbbaae51b`.
Both passes matched 262,796 words and 133,509 stereo frames. The first
active cycles were 500,370,020, 700,394,084 and 900,344,420. One warm
release run loaded 3,405 objects, compiled none and took 1.192 ms at
the median and 2.241 ms at p99 with 212 late steps.

#### Prepared throughput and accumulated delay

Use the first 1,314 complete periods in chronological order. Exclude the
last partial period from this calculation only. Divide the 1,906.939 ms
audio budget by the sum of measured render times to obtain the realtime
factor. A value above one means the measured work fits on average.

Model one serial renderer with input arriving at each period boundary.
Start with zero delay and update it after each period with
`max(0, delay + render_ms - 64000/44100)`. Count every positive result
as a simulated miss. This includes short renders that finish late due to
earlier overruns. The peak delay is the largest such result. This model
excludes JACK scheduling, buffering and MIDI transport.

Build the diagnostic from the 996-sample plan used in #328. The image
has 54 bytes free and SHA-256
`d59f2b35fcc8e38bfec38c16a21badd61ab1e6541461b122750fa96582e8913d`.
Pin the release benchmark with Blackfin `7a3be24` to CPU 0 on the
i5-1135G7. All three runs loaded 3,292 objects with zero compilations,
matched 262,796 SPORT0 words and 133,509 stereo frames between passes,
and reproduced the three active cycles above.

| Run | Render ms | Realtime factor | p99 ms | Over budget | Simulated misses | Peak delay ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1529.379 | 1.247 | 1.695 | 62 | 79 | 1.891 |
| 2 | 1535.586 | 1.242 | 1.601 | 34 | 42 | 0.505 |
| 3 | 1523.584 | 1.252 | 1.664 | 35 | 51 | 1.456 |

A separate 997 Hz user-cycle profile before adding the summary covered
startup and both passes with a warm cache. Of 5,406 samples, the generated
code accounted for 61.90% of the weighted profile, `Core::run_with_limit`
for 15.96%, the application's native lookup callback for 4.66% and PCM processing
for 0.97%. Live acceptance remains open.

#### Host profile experiment

Use Clang 19 release ThinLTO with Blackfin 93c6b8b. Train the host CLI
with `-fprofile-generate` on the separate twelve-strike replay. Merge the
raw counters with `llvm-profdata-19 merge` and rebuild the host with
`-fprofile-use`. Leave the generated Blackfin objects unchanged. The
local measurement driver replaced the CLI entry point, so Clang
discarded the mismatched main profile. Collect host counters after
startup in the prepared pass. Alternate order on CPU 0 in four pairs.

An initial control with ROM prefix `79b3fd46` produced all-zero PCM.
Its 122 late control steps and 220 late profiled steps out of 5,260
measure silent transport. Repeat with the audible diagnostic above.
All eight audible runs matched the reference SPORT0 and PCM byte streams
and loaded 3,405 objects without compilation or fallback.

| Pair | First | Release p99 ms | Profiled p99 ms | Release late | Profiled late |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Release | 1.747 | 2.991 | 55 | 651 |
| 2 | Profiled | 2.191 | 2.039 | 209 | 154 |
| 3 | Release | 2.893 | 2.939 | 1,315 | 1,271 |
| 4 | Profiled | 2.772 | 2.494 | 1,080 | 488 |

Retired host instructions fell from 15.538 to 15.407 billion per run
(0.84%). Host load varied during these measurements, including concurrent
builds. The p99 rose in two pairs and fell in two. Keep the release flags
unchanged. Live qualification remains open.

### Live acceptance run

Use a 64-frame JACK period at 44,100 Hz for live qualification.
Run isolated notes across all frame offsets, then a dense sequence with all three
layers, fill transitions and overlapping drum tails. Require zero xruns, zero
lost MIDI events and a 99th-percentile MIDI-to-PCM latency of at most 5 ms.
Record the worst timing and callback deadline alongside the p99.

### Program 40 tuned pad holdouts

Freeze the [six assignments](sound-rom.md#program-40-with-individual-pad-tunings)
before recording the changed targets with effects bypassed at velocities
48, 80 and 112. Use MIDI channel 10, a 250 ms gate, 3.2-second windows and
OCTA-CAPTURE inputs 5 and 6 at gain index 28 and 44,100 Hz. Both nine-hit
captures passed the ROM and event checks. All 18 tails were complete.
The 18 holdouts and 12 fitting strikes have distinct hashes and none
occur in the PCM source list. Capture used 1,024 frames with zero XRuns
and zero MIDI drops. The 64-frame live test remains open.

Replay each stream through firmware 1.02 with image `ab9e0173`, correct
board polarity and gain, and align attacks. Across the 18 notes the
largest stereo note RMS error is below 0.177 dB. The largest dominant
octave error in the first two 60 ms windows is below 0.097 dB. Fourteen
notes meet the 1 dB limit across audible 50 ms windows. The four
exceptions are quieter in firmware playback than on the hardware.

| Percussion pad | Velocity | Window start (ms) | Maximum error (dB) |
| ---: | ---: | ---: | ---: |
| 1 | 48 | 150 | 19.982 |
| 1 | 80 | 150 | 1.817 |
| 3 | 80 | 450 | 2.065 |
| 3 | 112 | 450 | 2.241 |

For pad 1 at velocity 48, the louder hardware channel measures
−78.04 dBFS in that window and playback measures −98.02 dBFS.
Keep this failure in the count.

### Percussion tail extension and Note Off in programs 40 and 97

Compare the [extended anchors](sound-rom.md#extending-the-percussion-anchors-for-programs-40-and-97)
with image `ab9e0173` using the same eight effects-bypassed strikes.
Use the two changed velocities on program 40 percussion pad 1 and all
three on program 40 percussion pad 3 and program 97 percussion pad 9.
Capture at 44,100 Hz on OCTA-CAPTURE inputs 5 and 6, gain index 28,
channel 10, with 250 ms gates and 1,700 ms windows. Replay through
firmware 1.02. After polarity and gain correction and attack alignment,
compare note RMS, the dominant octave in two 60 ms windows and peak
audible 50 ms window error.

| Program / pad | Prior peak (dB) | Extended PCM and decay 99, source 543 at velocity 80 (dB) | Same settings, source 543 at velocity 112 (dB) |
| --- | ---: | ---: | ---: |
| 40 / 1 | 20.010 | 0.196 | 0.196 |
| 40 / 3 | 1.687 | 1.325 | 0.743 |
| 97 / 9 | 171.542 | 1.195 | 0.299 |

With decay 0 in program 97 the emulator falls silent after Note Off.
Extending the PCM alone leaves the note RMS error above 1.66 dB.
Decay 99 with the louder source brings this below 0.020 dB.

Freeze image `c40033b7` and repeat each target twice with a 150 ms
gate and a 1,600 ms window. The 16 new captures passed ROM and event
verification. All had complete tails, distinct hashes and no overlap
with the eight selection takes. Both sessions used 1,024-frame periods
and recorded zero XRuns and zero dropped MIDI events. Restore 64 frames
after capture.

All 16 note RMS errors are below 0.020 dB and dominant octave errors
below 0.092 dB. Fifteen pass the 1 dB window limit. On the second
velocity 112 strike of program 40 percussion pad 3, the right channel
at 500–550 ms measures −81.079 dBFS on hardware and −79.902 dBFS
in playback. The 1.1775 dB difference remains a failure. The other
repeat differs by 0.655 dB in that window.

### Drum pads 2, 3 and 7 across 18 programs

Freeze the [20 tuned assignments](sound-rom.md#tuned-drum-pads-in-programs-38-through-99)
in image `43de6d72`. Record MIDI channel 10 through OCTA-CAPTURE inputs
5 and 6 at gain index 28, 44,100 Hz, with effects bypassed, velocities
48, 80 and 112 and a 250 ms gate. Split the sorted pad list into three
sessions by taking every third entry. One velocity 80 capture in program
85 reached the end of its 1.6-second window above threshold. Replace
that entire 21-strike session using 2.4-second windows. The other 39
strikes retain 1.6-second windows. Verify all 60 targets against the
image, capture hashes and MIDI plans, excluding control-fit takes.

Replay each stream through firmware 1.02 and correct board gain and
polarity before aligning attacks. Program 87 drum pad 2 exceeded the
note RMS limit at all velocities, with a peak error of 5.429 dB. Repeat
those three strikes independently with 2.1-second windows after the
source correction in `b8c3a844`. The new maximum is below 0.229 dB.
All accepted sessions have complete tails, zero XRuns and zero dropped
MIDI events at 1,024 frames. Restore 64 frames after acquisition.

Across the 57 unaffected strikes and three replacements, maximum note
RMS error is 0.404 dB and maximum dominant octave error in the two
60 ms attack windows is 1.015 dB or less. All 60 meet both limits.
Only 35 meet the 1 dB limit across audible 50 ms windows. The table
lists every failing combination.

| Program | Drum pad | Index | Failing velocities | Peak window error (dB) |
| --- | ---: | ---: | --- | ---: |
| 38 | 2 | 87 | 48, 80, 112 | 115.514 |
| 39 | 2 | 136 | 48, 80, 112 | 90.798 |
| 46 | 2 | 97 | 48, 80, 112 | 127.683 |
| 56 | 2 | 98 | 48, 80, 112 | 131.909 |
| 66 | 2 | 98 | 48, 80, 112 | 123.993 |
| 87 | 2 | 128 | 48 | 1.635 |
| 90 | 2 | 74 | 48, 80, 112 | 97.825 |
| 95 | 3 | 113 | 48, 80 | 1.089 |
| 96 | 3 | 159 | 48, 80, 112 | 21.223 |
| 96 | 7 | 69 | 48 | 1.111 |

For indices 74, 87, 97, 98 and 136, the stored samples run out while
hardware remains audible. For example, D098V080 holds 366 ms before
transposition. At 500 ms in program 56 velocity 112 the left channel
measures −78.24 dBFS on hardware and −210.15 dBFS after filtering
the silent playback. These tails need longer source intervals.

### Paired verification of extended drum anchors

Replay images `b8c3a844` and `be7a02dd` against the same 26 bypass
strikes for the [six extended anchors and the channel reduction](sound-rom.md#stereo-extension-of-short-drum-anchors).
Use firmware 1.02, channel 10, 250 ms gates, 2,050 ms windows and
OCTA-CAPTURE inputs 5 and 6 at gain index 28 and 44,100 Hz. Reject
the initial 12-strike run with one XRun and recapture it. All retained
sessions in this comparison used 1,024 frames, with zero XRuns, zero
dropped MIDI events, complete tails and no clipping. Restore JACK to
64 frames after each batch.

After polarity and gain correction and attack alignment, measure note
RMS, the dominant octave in each of two 60 ms attack windows and peak
error across audible 50 ms windows. The original image passes the 1 dB
window test on zero of the selected 26 strikes. The first extension
passes 12. Program 78 already exceeds the level tolerance by about
5 dB in the original stereo version. With both images, playback in
programs 49 and 78 falls silent prematurely after Note Off.

After the source and pad adjustments, image `846ec58c` passes the window
test on 24 of the same 26 strikes. Freeze that image and capture all
27 affected targets independently, adding velocity 48 on program 78.
Use 150 ms gates and 1,900 ms windows. All 27 pass note RMS and dominant
octave limits. Two velocity 112 strikes miss the window limit again.
Program 66 drum pad 2 is 1.986 dB too loud at 600 ms and program 78
percussion pad 1 is 1.233 dB too quiet at 350 ms.

After the short fade on index 98 and the 0.36 dB gain adjustment on
S557V112, verify image `5d6fd6ff` with two fresh strikes on each of
the eight changed targets using 200 ms gates and 1,700 ms windows.
Verify the ROM hash, event plan, source separation and distinct WAV
hashes. Both repetitions pass all three limits. Combine these 16
strikes with the 19 unaffected targets from the independent 150 ms
session. The table gives maximum absolute errors in dB across these
35 strikes covering all 27 targets. This comparison uses bypassed
master effects and does not establish stock processing or live timing.

| Program | Strikes | Note RMS | Audible window | Dominant octave |
| --- | ---: | ---: | ---: | ---: |
| 38 | 3 | 0.171 | 0.410 | 0.028 |
| 39 | 3 | 0.073 | 0.909 | 0.041 |
| 46 | 3 | 0.177 | 0.748 | 0.653 |
| 49 | 3 | 0.138 | 0.141 | 0.256 |
| 56 | 6 | 0.150 | 0.813 | 1.014 |
| 66 | 6 | 0.151 | 0.811 | 1.016 |
| 78 | 5 | 0.355 | 0.892 | 0.376 |
| 90 | 3 | 0.312 | 0.921 | 0.523 |
| 96 | 3 | 0.109 | 0.357 | 0.021 |

### Percussion holdouts across 23 factory programs

Check the [32 percussion assignments](sound-rom.md#percussion-controls-from-short-attacks)
at velocities 48, 80 and 112 with effects bypassed. Use channel 10,
250 ms gates and OCTA-CAPTURE inputs 5 and 6 at gain index 28 and
44,100 Hz. Record the first 93 strikes against `2298575b` in groups
of 33, 30 and 30, using windows of 1,550, 1,550 and 1,900 ms respectively.
Check the three new targets on program 37 pad 5 separately against
`957c91f8` with 3,200 ms windows. Verify MIDI plans, ROM hashes and
distinct recording hashes. All 96 takes have complete tails without
clipping or missing attacks. Acquisition used 1,024-frame periods with
zero XRuns and zero lost MIDI events. Restore 64 frames afterwards.

Replay through firmware 1.02 with board polarity and gain correction
and aligned attacks. Use two 60 ms windows for dominant octave errors
even where the gain fit used shorter windows. Score full-note RMS and
all audible 50 ms windows. Initially 73 strikes pass all three limits.
Index 412 exceeds the window limit in all six cases, peaking at
37.604 dB. After extending the source, record those six targets again
against image `a26205ab` with 200 ms gates and two-second windows.
The largest window error for index 412 falls below 0.230 dB.

Combine those six fresh strikes with the 90 unchanged targets. All
96 meet the 0.5 dB note RMS limit, with a maximum below 0.292 dB.
95 meet the 1.5 dB dominant octave limit and 79 meet the 1 dB window
limit. Of the 27 strikes identified only with the shorter gain windows,
26 pass all three limits. These are effects-bypassed results.

| Program | Pad | Index | Failed velocities | Peak window error (dB) |
| --- | ---: | ---: | --- | ---: |
| 00 | 5 | 430 | 48, 80, 112 | 4.393 |
| 37 | 5 | 185 | 112 | 48.645 |
| 47 | 9 | 570 | 48, 80, 112 | 126.116 |
| 47 | 10 | 483 | 112 | 81.221 |
| 62 | 6 | 424 | 80, 112 | 1.620 |
| 72 | 10 | 480 | 80 | 10.029 |
| 90 | 1 | 433 | 80 | 8.039 |
| 91 | 12 | 512 | 48, 112 | 4.268 |
| 99 | 4 | 511 | 48, 80, 112 | 46.584 |

The velocity 48 strike on program 91 pad 12 also misses the dominant
octave limit by producing a 7.460 dB error. Its largest window error
is at the attack. Retain this as a separate spectral failure.

### Percussion tail and gate comparisons

Freeze the [extended one-shots](sound-rom.md#extending-six-percussion-sounds-in-the-full-image).
Use MIDI channel 10, effects bypassed, OCTA-CAPTURE inputs 5 and 6 at
gain index 28 and 44,100 Hz. Cover all 48 changed targets in 21 programs
using 250 ms gates. Allow 2,700 ms for the group containing the long
sound in program 37 and 1,600 ms for the other groups. Replay the same
events through firmware 1.02 with images `a26205ab` and `2d192069`.
Correct board polarity and gain and align attacks. Compare full-note
RMS, audible 50 ms windows and dominant octaves in two 60 ms windows.

Program 37 percussion pad 5 at velocity 112 improves from 47.870 to
0.778 dB peak window error. Program 47 percussion pad 9 improves from
94.433, 88.904 and 121.070 dB to 0.348, 0.340 and 0.341 dB at velocities
48, 80 and 112 respectively. The largest error for the channel reduction
on program 78 percussion pad 1 at velocity 48 changes from 0.035 to
0.036 dB.

For index 480 the extension fixes the 350 ms window in program 72.
In programs 53, 71 and 76 both images lose about 30 dB relative to
hardware in the 250 ms window immediately after Note Off.

Both images pass the 0.5 dB note RMS limit for all 48 strikes. The count
within 1 dB in every audible window rises from 17 to 45. The count within
1.5 dB in the dominant octave rises from 43 to 44.

Change decay from 0 to 99 on twelve pads using the affected samples.
Retest their 36 strikes at a 150 ms gate with image `ae6f5490`. Together
with the 18 unaffected strikes from the previous session, all 54 pass
both level checks. Four dominant octave failures remain in the second
window for drum pad 3 in programs 15 and 16 (index 131). The baseline
stereo version also has spectral errors there. Leave those two pads and
their stereo sample unchanged pending further investigation.

For the retained image `43909c84`, take fresh recordings with a 200 ms
gate. The 42 targets using changed PCM and 30 using changed decay overlap
at 24 targets. All 48 distinct targets in 19 programs pass all three
checks. Maximum errors are 0.212 dB for note RMS, 0.745 dB for audible
windows and 0.884 dB for dominant octaves. No recording digest repeats
across the 132 strikes or matches an indexed anchor source. All eight
capture sessions at 1,024 frames had zero XRuns and zero dropped MIDI
events. Restore JACK to 64 frames after recording. These tests cover
only the changes and leave the overall program mapping counts unchanged.

#### Prepared timing with the extended percussion sounds

Repeat the [prepared throughput test](#prepared-throughput-and-accumulated-delay)
on CPU 0 with Blackfin `7a3be24` and the retained plan plus the diagnostic
pattern. Its SHA-256 is
`22840d12ac7fa3d8eda59b711785e49a83bebb37287c50cf27f374553ba3c0fa`.
After one warmup the three runs loaded 3,978 objects with zero compilations.
Both passes matched all 262,796 SPORT0 words and 133,509 frames in each run.

| Run | Render ms | Realtime factor | p99 ms | Over budget | Simulated misses | Peak delay ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1505.139 | 1.267 | 1.458 | 18 | 24 | 0.631 |
| 2 | 1535.030 | 1.242 | 1.822 | 88 | 142 | 2.768 |
| 3 | 1475.709 | 1.292 | 1.697 | 23 | 48 | 8.269 |

All runs fit on average. The 99th percentile exceeds the 1.451 ms
period in every run. Live MIDI latency and XRuns require separate testing.

### Drum pads with short decay and fixed tuning

Use the [36 drum assignments](sound-rom.md#drum-assignments-with-a-short-decay-search)
in `321fd01d`. At velocity 80 the short decay comparison gives a
single candidate for program 50 pad 4 (decay 25) and programs 57, 61
and 64 pad 5 (decay 35). All four reach at least 0.9986 correlation
and at most 0.051 dB gain error on both channels in both 60 ms windows.
After freezing the bank, repeat the dry and effects-bypassed sessions
at velocity 112 with a 1,050 ms gate and 2,100 ms windows. All four
recover exactly the same level, pan, tuning and decay. These checks
compare the two hardware settings and isolate the pad controls from
the reconstructed PCM.

Separately record the 108 new mapped targets at velocities 48, 80 and
112, effects bypassed, on MIDI channel 10. Use a 250 ms gate with
OCTA-CAPTURE inputs 5 and 6 at gain index 28, 44,100 Hz and 1,024
frames. Reject the 24-strike session in which program 46 pad 11 at
velocity 112 outlasted 2,700 ms. Repeat that pad at all three velocities
with 6,000 ms windows and the other seven pads with 2,900 ms windows.
Use 1,550, 1,700, 2,250 and 8,900 ms windows for the other groups.
Program 68 pad 10 at velocity 112 has activity through the bin ending
at 8,650 ms.

Replay the event bytes with firmware 1.02 and Blackfin `fa24c25`.
Apply the established board polarity and 12 dB gain correction before
detecting emulator attacks. This places both signals on the same scale
for the −80 dBFS floor. Program 48 pad 10 at velocity 48 falls below
the detector threshold without this correction. Use
`load_attack(..., calibration_gain=-(10 ** (12 / 20)))` on the original
emulator PCM24 file, with unity calibration for hardware. Compare the
returned clips directly. Apply the same correction once to the original
full render for level and tail measurements.

All 108 independent strikes have complete, unclipped attacks and tails.
The six retained comparison sessions had zero XRuns and zero dropped
MIDI events. Restore JACK to 64 frames after recording. The note RMS
test passes for 86 strikes, all audible 50 ms windows for 76 and both
dominant octave windows for 105. In total 64 strikes pass all three
tests, including every velocity on 16 pads. This leaves 44 strikes
outside at least one limit.

The three index 124 strikes in program 79 exceed the hardware note
level by about 5.14 dB. The fast decay settings confirmed by hardware
still give errors of 0.711–0.720 dB on index 205 and 1.136–1.138 dB
on index 217. Keep the controls and investigate their source levels
and timing across the other pads sharing those records. For index 401
the emulator is silent at 800 ms at velocity 112 while the hardware
right channel still measures −69.45 dBFS. The error uses a numerical
floor of −300 dBFS for digital silence.

The table lists failures by velocity. R means the whole-note RMS error
exceeds 0.5 dB, W means an audible window exceeds 1 dB and B means a
dominant octave exceeds 1.5 dB. A dash indicates all three passed.
Omit pads that passed at all three velocities.

| Program | Drum pad | Index | 48 | 80 | 112 |
| --- | ---: | ---: | --- | --- | --- |
| 00 | 10 | 369 | R | RW | RW |
| 38 | 5 | 196 | – | W | W |
| 39 | 11 | 390 | W | W | W |
| 41 | 11 | 373 | – | – | W |
| 45 | 12 | 377 | – | – | W |
| 46 | 11 | 380 | R | – | – |
| 48 | 10 | 351 | – | – | R |
| 50 | 4 | 217 | RW | RW | RW |
| 57 | 5 | 205 | R | R | R |
| 61 | 5 | 205 | R | R | R |
| 64 | 5 | 205 | R | R | R |
| 66 | 11 | 389 | RW | W | W |
| 68 | 10 | 343 | W | – | W |
| 78 | 7 | 539 | W | – | – |
| 79 | 2 | 124 | RWB | RWB | RWB |
| 82 | 2 | 127 | W | W | W |
| 86 | 11 | 401 | W | W | W |
| 94 | 10 | 347 | – | – | RW |
| 94 | 12 | 354 | W | W | W |
| 98 | 6 | 459 | W | – | – |

### Shared drum levels and fast decay

Compare images `321fd01d` and `b6347e66` using the
[three edited records](sound-rom.md#lead-in-and-level-checks-on-three-reused-records).
Use firmware 1.02, Blackfin `fa24c25`, MIDI channel 10, effects bypassed
and OCTA-CAPTURE inputs 5 and 6 with gain index 28. At 44,100 Hz record
each assigned pad at velocities 48, 80 and 112. Include all four pads
using index 124 (one percussion), eleven using index 205 and seven
using index 217. Include the seventeen pads with decay zero.

For a paired comparison use a 1,100 ms gate and 2,300 ms windows.
Replay the same MIDI through both images. In a separate hardware
session after freezing the trial bank, use a 650 ms gate and windows
of 1,750, 1,800 and 2,000 ms for 124, 205 and 217 respectively.
Calibrate the emulator by −1 times the linear gain for 12 dB before
attack detection and align attacks to 1/16 frame. Compare full-note
RMS, the largest error in audible 50 ms windows and the dominant octave
in each of the first two 60 ms windows. Require at most 0.5, 1 and
1.5 dB respectively.

Check the PCM shared by indices 122 and 124 separately. Use program
00 drum pad 1, select the sound by index, apply dry properties with
level 72, pan 50 and zero tune, attack and decay. Record all three
velocities at a 1,200 ms gate with 2,250 ms windows. Verify the indexed
MIDI selection before each attack. The hardware waveforms agree within
0.002 dB in both 60 ms windows at 48 and 80. At 112 the second window
differs by up to 0.188 dB with correlation down to 0.9857. Retain the
distinct indices. All six comparisons to the trial bank pass with
maximum errors of 0.041, 0.308 and 0.011 dB respectively.

On the same 66 long-gate strikes, the first trial raises the number
passing all three checks from 25 to 49. All 66 pass the RMS and octave
limits. For index 124 the maximum RMS error drops from 5.213 to 0.064 dB.
The other two edits isolate the effect of a quiet lead-in on a fast
envelope. Compare the first 60 ms at velocity 80.

| Program | Index | Fast pad | Decay | First-window gain change L/R (dB) | Pad 6 change L/R at decay 0 (dB) |
| --- | ---: | ---: | ---: | --- | --- |
| 57 | 205 | 5 | 35 | +0.437 / +0.438 | +0.022 / +0.020 |
| 61 | 205 | 5 | 35 | +0.437 / +0.438 | +0.022 / +0.020 |
| 64 | 205 | 5 | 35 | +0.437 / +0.438 | +0.022 / +0.020 |
| 50 | 217 | 4 | 25 | +0.700 / +0.700 | +0.002 / +0.002 |

Subtracting the change on pad 6 gives the predicted gain to within
0.003 dB. The aligned attack advances by about 5.44 ms for 205 and
4.65 ms for 217 relative to the previous render.

At 650 ms the first trial passes 12/12, 31/33 and 3/21 strikes on
indices 124, 205 and 217. The two failures on 205 occur on the
open sound in program 67 at 80 and 112. For 217 every pad 6 strike
misses the window limit. At velocity 112 the hardware in program 24
still has −62.7 dBFS on the left in the window starting at 850 ms.
The rendered signal there has fallen below −190 dBFS. In separate
indexed tests with the 1,200 ms gate, 205 passes all three velocities
and 217 passes two. A longer held gate alone cannot restore the
missing PCM.

For the second trial (`ec30b6d0`), replay the previous captures with
both tails extended, the fourteen new pad 6 decay settings and the
shared record stored in mono. After freezing the image, record all 22
assigned pads again at a 250 ms gate. Use windows of 1,500, 1,750 and
2,350 ms for 124, 205 and 217 respectively. The table gives maximum
absolute errors across all three velocities and both channels.

| Gate and selection | Passing all three limits | Note RMS (dB) | Audible window (dB) | Dominant octave (dB) |
| --- | ---: | ---: | ---: | ---: |
| 1,100 ms assigned | 66/66 | 0.4394 | 0.6699 | 0.7655 |
| 650 ms assigned | 66/66 | 0.4382 | 0.6942 | 0.7633 |
| 250 ms assigned, independent | 66/66 | 0.4375 | 0.7049 | 0.7668 |
| 1,200 ms indexed, including 122 | 12/12 | 0.3799 | 0.6690 | 0.5840 |

All 210 takes have distinct digests. The thirteen capture sessions
at 1,024 frames reported zero XRuns and zero dropped MIDI events.
JACK returned to 64 frames after each batch. The results cover these
four indices with effects bypassed. The mapping counts are unchanged.

#### Prepared timing with the corrected drum levels

Repeat the [prepared throughput test](#prepared-throughput-and-accumulated-delay)
on CPU 0 with Blackfin `fa24c25` and the second trial plus the three-note
diagnostic pattern. The diagnostic image has SHA-256
`3463a1ebd324651bd49efd85d93eeaaf3310f1f3c4a5c07979b7bbfb3f76f402`.
After warmup each run loaded 4,739 objects with zero compilations.
Both passes matched all 262,796 SPORT0 words and 133,509 stereo frames.

| Run | Render ms | Realtime factor | p99 ms | Over budget | Simulated misses | Peak delay ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1458.278 | 1.308 | 1.458 | 15 | 16 | 0.363 |
| 2 | 1459.416 | 1.307 | 1.548 | 22 | 29 | 1.032 |
| 3 | 1502.321 | 1.269 | 1.917 | 73 | 135 | 8.402 |

Every run exceeds the 1.451 ms period at the 99th percentile.
The simulation excludes JACK and MIDI transport. Live qualification
at 64 frames remains open.

### Independent checks for programs 00–28

For the [early pad assignments](sound-rom.md#restoring-early-drum-and-percussion-assignments)
use the archived tuning scan and record tuned dry takes at velocity 80.
Use MIDI channel 10, OCTA-CAPTURE inputs 5 and 6 at gain index 28,
44,100 Hz and a 1,050 ms gate. Group the 64 targets by the last active
bin of the archived velocity-80 bypass take. Use 1,800, 2,100, 2,750
and 5,400 ms windows for bin ends up to 350, 900, 1,800 and 5,000 ms.

Freeze image `11a610fb` before a fresh effects-bypassed capture of each
new assignment at velocities 48, 80 and 112. Use a 250 ms gate and
windows of 1,600, 1,800, 2,100, 2,650, 3,300 and 6,500 ms for bin
ends up to 250, 350, 650, 1,200, 1,800 and 9,000 ms respectively.
Replay each MIDI stream at its original timing through firmware 1.02
with Blackfin `25f0b80`. Apply the calibrated polarity and 12 dB gain
before attack detection. Align attacks to 1/16 frame. Compare the note
RMS, audible 50 ms windows and dominant octaves in the first two 60 ms
windows using the [same limits](#shared-drum-levels-and-fast-decay).

The four dry and six independent capture sessions at 1,024 frames
reported zero XRuns and zero dropped MIDI events. All 141 independent
strikes have distinct digests and complete, unclipped audio. They cover
exactly the 141 newly mapped targets. Of 47 pads, 34 pass all three
limits at every tested velocity.

| Layer | Strikes | RMS within 0.5 dB | Windows within 1 dB | Octaves within 1.5 dB | All three |
| --- | ---: | ---: | ---: | ---: | ---: |
| Drum | 69 | 63 | 52 | 66 | 48 |
| Percussion | 72 | 72 | 66 | 71 | 66 |
| Total | 141 | 135 | 118 | 137 | 114 |

Only indices 344 and 365 exceed the note RMS limit. Both do so
at all three velocities. The biggest window errors occur when the
reconstructed tail has already ended. For 192 at velocity 80 the left
channel at 1,500 ms measures −79.54 dBFS on hardware and −226.16 dBFS
in the render. For 350 at velocity 112, hardware still measures
−76.16 dBFS at 3,800 ms on that channel. For 175 both octave failures
are in the second window. Even the strongest hardware octave on each
channel measures below −95 dBFS with a power-normalized Hann window.
Keep these failures in the totals.

R, W and B denote the RMS, window and octave failures respectively.
A dash indicates a pass. Omit pads passing all three velocities.

| Program | Layer and pad | Index | 48 | 80 | 112 |
| --- | --- | ---: | --- | --- | --- |
| 03 | drum 4 | 172 | – | W | W |
| 04 | drum 4 | 175 | B | B | – |
| 06 | drum 6 | 192 | – | W | WB |
| 06 | drum 10 | 343 | W | – | – |
| 06 | drum 12 | 355 | – | – | W |
| 08 | percussion 8 | 458 | – | W | W |
| 10 | drum 10 | 344 | RW | RW | RW |
| 11 | drum 7 | 338 | W | W | W |
| 11 | drum 10 | 365 | R | R | RW |
| 12 | drum 10 | 350 | W | W | W |
| 14 | percussion 8 | 460 | W | W | W |
| 27 | drum 2 | 121 | – | – | W |
| 28 | percussion 12 | 464 | WB | – | – |

### Direct decay comparisons

Record the factory pad at velocities 64 and 96 with effects bypassed,
a 950 ms gate and the same gain and routing as above. After that pair,
select the layer and pad using properties 37 and 38. Wait 100 ms, write
only property 44, then wait 200 ms and repeat the pair. Repeat for each
candidate in ascending order without changing the sound or other pad
controls. Reload the program after each series. Use 2,200 ms windows for
07 and 1,800 ms for 03, 09 and 62. Reject the first program 21 series
because the decay 37 strike at velocity 96 still shows activity at
1,800 ms. Repeat all eight strikes with 3,400 ms windows.

For each velocity align the forced strike to the corresponding factory
attack, rounding the fractional delay to the nearest frame. Measure the
standard deviation on each channel in six consecutive 50 ms windows
from the onset. Use channel windows where the factory signal reaches
−65 dBFS. Rank by the RMS of the resulting gain differences in dB.
For 07 and 62 require both velocities to select the same code with
less than a quarter of the next best error. The other three pads
test the short decay estimates against their two immediate neighbors.

| Program | Layer and pad | Candidates | Selected | Best / next at 64 (dB) | Best / next at 96 (dB) |
| --- | --- | --- | ---: | ---: | ---: |
| 03 | drum 5 | 29–31 | 30 | 0.0067 / 0.4597 | 0.0130 / 0.5176 |
| 07 | percussion 12 | 68–72 | 70 | 0.0035 / 0.0895 | 0.0012 / 0.0896 |
| 09 | drum 5 | 29–31 | 30 | 0.0074 / 0.3464 | 0.0156 / 0.4560 |
| 21 | drum 1 | 36–38 | 37 | 0.0116 / 0.3816 | 0.0502 / 0.3855 |
| 62 | drum 4 | 49–50 | 50 | 0.0071 / 0.0599 | 0.0142 / 0.0659 |

The 42 retained comparison takes confirm all three short decay codes
and distinguish both ambiguous pads. Freeze the [updated bank](sound-rom.md#distinguishing-adjacent-decay-codes)
before recording 07 percussion 12 and 62 drum 4 again at velocities
48, 80 and 112 with a 250 ms gate and 2,650 ms windows. All six strikes
pass the three audio checks with maxima of 0.4602 dB for note RMS,
0.5840 dB for audible windows and 0.4239 dB for dominant octave.
The control tests and the additional six strikes had zero XRuns and
zero dropped MIDI events at 1,024 frames. Restore JACK to 64 frames
after each batch.

Across the two images 120 of 147 independent strikes pass the three
checks. The first 141 were measured on `11a610fb` and the last six on
`670f35b5`. All 999 sample records match across the images. Only the
two added assignments differ in the plan. A full factory and live
qualification remains open.

### One-shot tails at three gate lengths

For the [seven extended anchors and one shared sample](sound-rom.md#recovering-seven-one-shot-tails)
select the 47 targets from `sample_changes.targets` against `670f35b5`.
Send the effects-bypassed presets on channel 10 at velocities 48, 80
and 112 where affected. Record OCTA-CAPTURE 5/6 at 44,100 Hz and gain
index 28. Use 2,100 ms windows for indices 441, 442, 444, 338, 343 and
460, 6,250 ms for 350 and 3,200 ms for 192 and 458. Repeat the entire
18-hit group for 441, 442 and 444 after one incomplete tail on program
51 drum pad 7 in the first long-gate recording.

Use the 1,200 ms and 250 ms gates to diagnose the bank. Compare
identical MIDI and reference hashes across images for each gate.
Replay through firmware 1.02 with Blackfin `25f0b80`. Invert the
decoded signal and apply +12 dB before detecting attacks. Align to
1/16 frame and use the [existing limits](#shared-drum-levels-and-fast-decay)
on both channels. Measure note RMS, audible 50 ms windows and the
dominant octave in each of the first two 60 ms windows.

The extended image fixes the early cutoff of 350 on program 12 drum
pad 10. Its worst long-gate window error falls from 127.54 to 0.59 dB.
The shared anchor still plays about 5.21 dB too loud on 442 and 444.
Short notes expose early release on those pads and four more using 460.
After correcting levels and decay, freeze `4a5040aa` for a separate
650 ms gate test. Include velocity 112 on program 18 percussion pad
11 because its decay also changed. Use 2,400 ms windows for 441, 442
and 444 and 2,350 ms for 338, 343 and 460. Retain the longer windows
for the other three indices.

| Image | Gate ms | Strikes | RMS within 0.5 dB | Windows within 1 dB | Octaves within 1.5 dB | All three |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 670f35b5 | 1200 | 47 | 30 | 6 | 28 | 6 |
| 36883866 | 1200 | 47 | 30 | 29 | 28 | 28 |
| 36883866 | 250 | 47 | 30 | 17 | 28 | 16 |
| 4a5040aa | 1200 | 47 | 47 | 46 | 46 | 46 |
| 4a5040aa | 250 | 47 | 47 | 46 | 46 | 46 |
| 4a5040aa | 650 | 48 | 48 | 48 | 48 | 48 |

Keep the two diagnostic failures. Program 08 percussion 8 at velocity
48 (1,200 ms gate) differs by 2.46 dB in the windows and 2.67 dB in
the octaves. Program 06 drum 6 at velocity 80 (250 ms gate) differs by
6.84 and 8.41 dB respectively. Both have unusual detected onset offsets.
All 48 independent hits pass with maxima of 0.3371, 0.9592 and 1.4720 dB
for RMS, windows and octaves respectively.

All 142 retained preset strikes have distinct digests, complete tails
and no clipping. Their twelve capture sessions reported zero XRuns and
zero dropped MIDI events at 1,024 frames. Restore JACK to 64 frames.
This tests only the affected subset. Live qualification remains open.

### CPU time and PCM cost at 64 frames

Repeat the [prepared pattern test](#prepared-throughput-and-accumulated-delay)
on CPU 0 with firmware 1.02, Blackfin `25f0b80` and the
[extended bank](sound-rom.md#recovering-seven-one-shot-tails).
Adding the three-note diagnostic to `4a5040aa` leaves 174 bytes free.
The diagnostic image has SHA-256
`0cbf1b9b069bf85aadf1f4998fb02d63e96e81255bb62210c09bd9eecddff84e`.

On Linux append `--profile` after the cache directory to collect
thread resource usage on the prepared pass. Use the ordinary command
for uninstrumented timings. Each invocation still compares all SPORT0
words and float samples between the two passes.

For each full period after boot, read `CLOCK_THREAD_CPUTIME_ID` and
`getrusage(RUSAGE_THREAD)` around the wall interval. The CPU total
includes user and kernel time and a small cost for instrumentation.
Use only the switch counters from `getrusage`. In an initial trial its
CPU accounting reported 434 periods above budget while only 59 exceeded
the same threshold on the wall clock.
Read the steady clock again immediately before processing the buffered
PCM. The resulting PCM time includes delivery to the capture buffer.
The earlier interval includes MIDI delivery, firmware, board emulation
and SPORT0 output. Exclude the last partial period from all profile
fields, as in the throughput calculation.

Count periods exceeding 64/44,100 seconds in wall time (`wall_over`),
CPU time (`cpu_over`), both (`both_over`) and wall time before PCM
processing (`before_pcm_over`). Count wall overruns with at least one
voluntary or involuntary thread switch as `switched_over`. A switch
may coincide with a CPU overrun. Neither counter measures interrupt
time directly.

Three ordinary runs on CPU 0 reached realtime factors of 1.216,
1.240 and 1.245. Their p99 times were 1.861, 1.639 and 1.803 ms.
Alternate the ordinary and instrumented versions in pairs, reversing
the order in the second pair. Follow with three instrumented runs on
CPU 1.

All nine runs loaded 3,145 objects without compilation. Each matched
262,796 SPORT0 words and 133,509 frames.

| CPU | Run | Wall ms | Thread CPU ms | PCM ms | Wall over | CPU over | Both | Before PCM | With switch |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | 1502.621 | 1486.480 | 18.300 | 15 | 14 | 14 | 14 | 14 |
| 0 | 2 | 1565.398 | 1547.012 | 19.580 | 47 | 38 | 38 | 38 | 43 |
| 0 | 3 | 1524.362 | 1507.292 | 19.223 | 31 | 28 | 28 | 28 | 31 |
| 1 | 1 | 1582.258 | 1568.327 | 18.577 | 96 | 92 | 92 | 91 | 93 |
| 1 | 2 | 1507.372 | 1496.027 | 17.835 | 16 | 15 | 15 | 15 | 16 |
| 1 | 3 | 1520.494 | 1508.607 | 18.568 | 27 | 24 | 24 | 22 | 25 |

Across 7,884 profiled full periods, 232 exceeded the wall budget.
Of these, 208 were already late before processing PCM and 211 also
exceeded the CPU budget. Context switches coincided with 222 overruns.
The overlap means time spent off the CPU alone cannot explain the
misses. The PCM stage took 1.22% of total wall time. Prioritize the
firmware execution path when reducing render cost.

Run three separate isolated normal-clock JACK probes with the original
`4a5040aa` image, without the diagnostic pattern. Use a non-realtime
dummy server on CPU 2, client on CPU 1 and probe on CPU 6. Repeat the
twelve dry drum 10 strikes on note 36 every 22,017 frames at velocity
100, starting at a different in-period offset for each strike. Search
100 ms for −80 dBFS after each strike. The p99 below uses only detected
attacks on the JACK frame timeline. A missing attack fails the run.

| Run | Periods | Missing periods | XRuns | Render p99 µs | Attacks | Detected p99 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 4871 | 1173 | 13 | 2150 | 11/12 | 6.925 |
| 2 | 4873 | 580 | 6 | 1836 | 12/12 | 13.319 |
| 3 | 4877 | 519 | 10 | 1787 | 12/12 | 4.762 |

All runs received all 28 MIDI events and needed zero preparation periods.
JACK reported a memory lock warning. Even the third run missed audio
periods and had XRuns. None passes live qualification.

### Independent pad checks for programs 29–36

Use firmware 1.02 and Blackfin `6a3d4c1`. Record the SR-18 at 44.1 kHz
on OCTA-CAPTURE inputs 5 and 6, both at gain index 28. Keep the
60 tuned identification takes and 118 decay test strikes separate
from the verification audio. Replay the same effects-bypassed MIDI
events through the firmware, with velocities 48, 80 and 112 and a
250 ms gate. Invert the emulator polarity and apply the fixed +12 dB
calibration before onset detection. Align to 1/16 of a frame.

Count an error above 0.5 dB over the note as R, above 1 dB in any
audible 50 ms window as W, and above 1.5 dB in a dominant octave
in either of the first two 60 ms windows as B. A dash means all
three checks passed. The tables list only pads with failures.

The 17 constant-gain assignments in `49a1818f` passed 43 of 51
independent strikes. Twelve pads passed at all three velocities.
Note level passed 50 times, window level 46 and octave level 46.

| Program | Layer and pad | Index | 48 | 80 | 112 |
| --- | --- | ---: | --- | --- | --- |
| 31 | drum 2 | 141 | – | – | W |
| 31 | drum 11 | 361 | – | W | RW |
| 32 | percussion 12 | 464 | – | – | WB |
| 33 | drum 4 | 175 | B | B | B |
| 34 | percussion 12 | 464 | – | – | WB |

At velocity 112 the emulator ran out of sound around 1,200 ms on
program 31 drum pad 11 while the measured hardware tail was still
audible by the test threshold. The 132.02 dB difference measures a
near-silent emulator window against this faint tail. Program 33
drum pad 4 reached 14.09 dB octave error. Both occurrences of index
464 narrowly exceeded the octave limit at velocity 112.

For program 34 drum pad 8, the first 60 ms of the emulator signal
exceed the measured hardware level by 5.09 to 5.12 dB across both
channels and all three velocities. Attack correlations exceed 0.998.
Index 297 uses the extended velocity-127 record and a velocity-to-start
depth of 6. Preserve the earlier dry calibration and investigate the
gain difference separately from the decay comparison.

The 15 decay assignments in `e5f22d86` passed 42 of 45 independent
strikes. Fourteen pads passed at all three velocities.

| Program | Layer and pad | Index | 48 | 80 | 112 |
| --- | --- | ---: | --- | --- | --- |
| 34 | drum 8 | 297 | RWB | RWB | RWB |

Across both images 85 of 96 strikes and 26 of 32 pads passed these
three checks. All 16 recording sessions at 1,024 frames reported
zero XRuns and zero dropped MIDI events. All 274 takes had usable
attacks and complete hardware tails. Restore 64 frames after capture.
These comparisons leave stock effects, other velocities, all-kit
qualification and live execution open.

### Paired level and tail tests in programs 31 and 34

Record indexed dry controls at velocities 80, 112 and 127 twice per
sound. Use a 900 ms gate for 141, 175 and 464 and 2,100 ms for 361.
The latter remained active to 1,300 ms at velocity 112. Reuse the
original velocity-80 sources to reconstruct 141 and 361. Keep the
new indexed measurements separate from preset qualification.

An eight-record trial (`8e0edb67`) covered 42 changed preset targets
with a 400 ms gate. The 43,403 Hz version of 464 missed seven of 21
strikes, including large end-of-record errors in program 23. Drop
this change. Also retain the original stereo records for 131 and 152.
Their mono trial missed the second octave check on nine of twelve
strikes. Sound 175 remains unresolved.

Use the same calibration and acceptance limits as the preceding
comparison. For each gate replay identical MIDI through firmware
1.02 and Blackfin `6a3d4c1` with both `e5f22d86` and the revised
bank. Each row gives maxima in dB over velocities 48, 80 and 112
for note RMS, 50 ms window level and dominant octave. The first two
gates use `d1e1bb0f`. The last uses the final bank `53bb7fde`.
The intervening level correction affects only index 226.

| Gate ms | Program | Drum pad | Index | Original R / W / B | Revised R / W / B | Pass before | Pass after |
| ---: | ---: | ---: | ---: | --- | --- | ---: | ---: |
| 250 | 31 | 2 | 141 | 0.146 / 4.106 / 0.229 | 0.038 / 0.103 / 0.038 | 2 | 3 |
| 250 | 34 | 8 | 297 | 5.112 / 5.130 / 5.105 | 0.102 / 0.242 / 0.105 | 0 | 3 |
| 250 | 31 | 11 | 361 | 0.503 / 124.504 / 0.082 | 0.378 / 0.464 / 0.215 | 1 | 3 |
| 750 | 31 | 2 | 141 | 0.146 / 5.924 / 0.229 | 0.038 / 0.101 / 0.038 | 2 | 3 |
| 750 | 34 | 8 | 297 | 5.113 / 5.143 / 5.104 | 0.102 / 0.280 / 0.105 | 0 | 3 |
| 750 | 31 | 11 | 361 | 0.501 / 122.356 / 0.082 | 0.379 / 0.465 / 0.217 | 1 | 3 |
| 550 | 31 | 2 | 141 | 0.146 / 5.792 / 0.229 | 0.037 / 0.100 / 0.037 | 2 | 3 |
| 550 | 34 | 8 | 297 | 5.112 / 5.190 / 5.105 | 0.102 / 0.257 / 0.106 | 0 | 3 |
| 550 | 31 | 11 | 361 | 0.503 / 133.599 / 0.080 | 0.378 / 0.464 / 0.220 | 1 | 3 |

The three revised pads passed 27 of 27 strikes across these gates.
The original passed nine. Large window errors on index 361 occur
where the old sample ends while the hardware is still above −80 dBFS.
The new sample retains that tail. Its maximum octave error increased
to 0.220 dB and remains within tolerance.

Test 225 and 226 directly on kit 00 drum pad 1 with effects bypassed
at velocity 48. After three 650 ms calibration strikes per index,
capture four fresh 850 ms strikes per index. For 226 the original
failed all four. The adjusted version passed all four with a maximum
note level error of 0.0021 dB. Both versions of 225 passed three of
four. The fourth strike missed the second octave check at 1.697 dB
before conversion and 3.943 dB after. Retain this failure even though
the second 60 ms window was below the RMS scoring floor.

All 107 takes across ten sessions were usable, with zero XRuns
and zero lost MIDI events at 44.1 kHz and 1,024 frames. Inputs 5 and
6 used gain index 28. Restore 64 frames after capture. This test
covers individual sounds and bypassed pads only.

### Independent pad checks for programs 37–99

Use the 36 new assignments in `fce9326e`, firmware 1.02 and Blackfin
`b8a6bc2`. Keep the 50 tuned strikes separate from verification. Record
one new bypassed strike per pad at velocities 48, 80 and 112 with a
250 ms gate. Group pads by previous decay time for recording windows
of 1,650 to 5,800 ms. Replay the same MIDI on the firmware. Use the
fixed polarity inversion and +12 dB calibration before onset detection
and align to 1/16 frame.

R denotes a note RMS error above 0.5 dB, W an error above 1 dB in
an audible 50 ms window and B a dominant octave error above 1.5 dB
in either of the first two 60 ms windows. A dash marks a pass.

Of 108 strikes, 102 passed the note check, 79 the window check and
99 the octave check. All three passed for 45 of 75 drum strikes and
28 of 33 percussion strikes. Eighteen pads passed at every velocity.
These are the failures before the index 126 correction.

| Program | Layer and pad | Index | 48 | 80 | 112 |
| --- | --- | ---: | --- | --- | --- |
| 39 | drum 4 | 175 | B | – | – |
| 48 | drum 6 | 202 | – | – | R |
| 48 | percussion 10 | 480 | W | – | – |
| 51 | drum 8 | 550 | B | B | – |
| 53 | percussion 11 | 478 | – | – | W |
| 68 | drum 6 | 192 | – | W | W |
| 69 | drum 10 | 343 | – | – | W |
| 69 | drum 12 | 355 | W | W | W |
| 74 | drum 11 | 388 | W | W | W |
| 74 | drum 12 | 356 | W | W | W |
| 80 | drum 2 | 126 | RWB | RWB | RWB |
| 82 | drum 12 | 567 | W | W | – |
| 82 | percussion 6 | 550 | B | B | – |
| 83 | percussion 11 | 422 | – | – | W |
| 84 | drum 10 | 400 | W | W | W |
| 86 | drum 9 | 539 | WB | – | – |
| 89 | drum 11 | 389 | W | W | W |
| 95 | drum 12 | 405 | – | RW | RW |

At 1,900 ms in program 69 drum pad 12 at velocity 112 the measured
right channel was still at −78.01 dBFS. The emulator was silent.
The 221.99 dB window difference reflects the −300 dBFS calculation
floor. Other early endings include indices 192, 356, 388 and 400.

On program 80 drum pad 2 compare both images against three more
independent strikes with the same gate. Entries give the maximum
note, window and octave errors in dB, in that order.

| Velocity | Before (`fce9326e`) | After (`84225a1c`) |
| --- | ---: | ---: |
| 48 | 5.274 / 5.303 / 5.213 | 0.073 / 0.577 / 0.718 |
| 80 | 5.136 / 5.155 / 5.212 | 0.067 / 0.594 / 0.688 |
| 112 | 5.126 / 6.217 / 5.183 | 0.078 / 0.387 / 0.589 |

All three new strikes failed before the change and passed afterwards.
In total the 161 hardware strikes across 11 sessions had complete
tails, no clipping, no XRuns and no dropped MIDI events at 44.1 kHz
and 1,024 frames on OCTA-CAPTURE inputs 5 and 6 at gain index 28.
Restore the original routes and 64 frames after recording.

### Timing with the revised program 80 image

Repeat the [prepared pattern test](#prepared-throughput-and-accumulated-delay)
on CPU 0 with firmware 1.02, Blackfin `b8a6bc2` and the corrected
image plus the diagnostic pattern. The diagnostic SHA-256 is
`2d81679a2b164b6d693b78d22ebab13eec5e375e774295eeb125daad78b878da`.
The first run compiled 144 objects on demand. The other two loaded
3,289 without compilation. All three matched 262,796 SPORT0 words
and 133,509 frames between passes.

| Prepared run | Realtime factor | Median ms | p99 ms | Over 64 frames | Simulated misses |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 1.191 | 1.152 | 1.979 | 113 | 234 |
| 2 | 1.207 | 1.124 | 2.136 | 110 | 222 |
| 3 | 1.264 | 1.119 | 1.585 | 20 | 32 |

Repeat the isolated dummy JACK test with `84225a1c` at 44.1 kHz
and 64 frames. Run the non-realtime server on CPU 2, emulator on
CPU 1 and probe on CPU 6. Pause the archive search during timing.
Each run received all 28 MIDI events and detected 12 of 12 strikes.
Both reported a memory lock warning and zero preparation periods.

| Run | XRuns | Missing periods | Render p99 ms | MIDI to audio p99 ms |
| --- | ---: | ---: | ---: | ---: |
| 1 | 13 | 1382 | 2.226 | 37.514 |
| 2 | 8 | 1240 | 2.040 | 45.449 |

Both runs failed the live criteria. The latency here uses the JACK
frame timeline, which includes gaps from missing audio periods.

### Paired tests of the six extended drum sounds

Use firmware 1.02, Blackfin `b8a6bc2`, 44.1 kHz and OCTA-CAPTURE
inputs 5 and 6 at gain index 28. Record 18 indexed dry strikes with
a 3,600 ms gate and a separate 57 effects-bypassed preset strikes
with a 250 ms gate. Test candidate fits at velocities 48, 80 and 112.
The previous image `84225a1c` used decay 0 on ten of the selected pads.
With those settings, both 306 and 317 lost over 15 dB relative to
hardware during the first 50 ms after note-off at velocity 80.

A first trial with longer samples but unchanged decay passed eight
of fifteen strikes on 355 and 388. With decay 99 it passed fourteen.
For 306 and 317, simply reducing source rates with the old start
depths changed the attack. In program 23 at velocity 48 the attack
correlation in one channel fell below 0.75. Fit the quantized start
differences as described in [the sound ROM notes](sound-rom.md#extending-six-drum-sounds-in-programs-6889).

For the independent comparison, record another 57 strikes with
650 ms gates. Use the same hardware WAV for both ROMs per strike.
Check distinct hashes from the fitting set and identical MIDI event
streams on replay. Keep the fixed polarity inversion, +12 dB correction
and 1/16-frame alignment. Score absolute note RMS error at 0.5 dB,
audible 50 ms windows at 1 dB and dominant octaves in the first two
60 ms windows at 1.5 dB. Compare unrounded errors to those limits.

The table gives the pass count on the original and extended
(`f4640e76`) images and the largest errors in dB on the extended image.

| Index | Strikes | Pass before | Pass after | Note | Window | Octave |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 192 | 6 | 4 | 5 | 0.156 | 1.0004 | 1.062 |
| 306 | 3 | 0 | 3 | 0.055 | 0.187 | 0.018 |
| 317 | 3 | 0 | 3 | 0.043 | 0.290 | 0.012 |
| 355 | 6 | 2 | 6 | 0.171 | 0.717 | 0.531 |
| 356 | 3 | 0 | 2 | 0.098 | 1.129 | 0.442 |
| 388 | 9 | 0 | 8 | 0.287 | 1.204 | 1.195 |
| 389 | 24 | 0 | 0 | 0.836 | 1.942 | 2.000 |
| 400 | 3 | 0 | 3 | 0.284 | 0.777 | 0.790 |

Six strikes passed before the change. Those six and 24 others passed
afterwards. Apart from index 389, only three windows failed. Program
68 drum pad 6 at velocity 112 exceeded the limit by 0.000416 dB at
2,300 ms. Program 74 drum pads 12 and 11 at velocity 48 missed at
1,250 and 50 ms respectively.

All 24 strikes on index 389 missed both the note and window checks.
The largest errors now occur during the attack. In program 19 the
right channel at velocity 80 was 1.93 dB low over the first 50 ms
and 0.71 dB high over 450–500 ms. Use this set for calibration of
the [linked gain curves](sound-rom.md#linked-gain-curves-for-index-389)
and hold out new recordings for that change.

Repeat all 24 index 389 strikes at a 450 ms gate. Compare identical
MIDI and fresh hardware references with and without the linked curves.
Before correction no strike passed. With `cdecde6a`, all 24 passed
the note check, 22 passed the window check, 22 passed the octave
check and 21 passed all three. The maximum note error was 0.220 dB.

| Program | Pad | Velocity | Remaining failures |
| --- | ---: | ---: | --- |
| 19 | 11 | 48 | Octave 2.643 dB |
| 43 | 11 | 112 | Window 37.806 dB and octave 35.959 dB |
| 87 | 11 | 112 | Window 1.111 dB at 1,500 ms |

The program 43 comparison placed the hardware attack about 14 ms
after the emulator attack, versus about 68 ms on the other two
velocities. The minimum channel correlation in the first 60 ms
was 0.025. Program 19 at velocity 48 also had poor alignment.
Keep both failures pending more timing evidence. The reduced rate
also limits high-frequency fidelity. Passing the three level tests
alone does not establish waveform or timing equivalence.

The ten accepted sessions contained 156 usable strikes, no missing
attacks, clipping, unfinished tails, XRuns or dropped MIDI events.
Discard a separate 12-strike attempt with one XRun and repeat it
in full. Use 1,024 frames for acquisition and restore 64 afterwards.

#### Drum note 51 with indices 371 and 376

Use firmware 1.02 in bypass mode and the board calibration above.
The five new pad assignments share PCM and retain both possible IDs.
Include the six previously assigned velocity cases in programs 15 and
59 when checking the revised sample. See the [bank recipe](sound-rom.md#drum-pad-11-in-programs-53-55-57-67-and-73).

During fitting with a 650 ms gate, repeat the entire 15-strike
session after two unfinished tails. Retain the initial results for
diagnosis. The window at 1,450 ms was 1.043 dB too loud in program
67 on the first run and 1.040 dB too loud in program 55 on the repeat,
both at velocity 112. Apply a linked gain ramp over the late tail.

In programs 15 and 59, both the previous ROM and the longer source
with decay 0 cut off after note-off. All six strikes failed the
window test. Changing only decay to 99 on the extended bank reduced
the maximum window error to 0.498 dB on those same recordings.

Freeze ROM `4afc9ff5` before recording a fresh 850 ms gate with
2,600 ms windows at velocities 48, 80 and 112. Verify both manifests
against the ROM, planned MIDI and raw recordings. Replay each schedule
through the firmware. All 21 strikes passed the three amplitude and
band checks after fractional onset alignment. The table gives maximum
absolute differences in dB.

| Programs | Strikes | Note RMS | Audible 50 ms window | Dominant octave |
|---|---:|---:|---:|---:|
| 53, 55, 57, 67, 73 | 15 | 0.282 | 0.501 | 0.117 |
| 15, 59 | 6 | 0.263 | 0.502 | 0.110 |

Both 44.1 kHz hardware sessions had complete tails, no clipping,
no XRuns and no lost MIDI at 1,024 frames. Restore JACK to 64 frames
after capture. The checks leave absolute timing, effects, live
execution and the original choice between 371 and 376 open.

#### Paired controls and late tails in 22 factory pads

See [paired controls](sound-rom.md#paired-controls-for-the-remaining-single-index-pads-in-programs-3799)
and [extended sources](sound-rom.md#extended-tails-for-indices-172-and-379)
for the acquisition settings and local image recipes. Use the original
1.02 firmware, master effects bypassed, velocities 48, 80 and 112,
stereo board calibration and fractional onset alignment throughout.

On `c67124bf`, 33 of 60 strikes across 20 new pads met the note RMS,
audible window and dominant octave thresholds together. The 650 ms
gate exposed early cutoffs on program 63 drum pad 12. At velocity
112 the hardware was still audible 3,050 ms after onset. Programs
59 and 61 on drum pad 4 and program 79 on drum pad 4 were consistently
too quiet.

As a first trial raise D172V080 and D220V080 by 0.50 and 0.72 dB
respectively. Check every pad using either source with a fresh
850 ms gate. All nine strikes on the three new pads passed, but
program 16 pad 5, program 79 pad 5 and program 90 pad 4 exceeded
the 0.5 dB RMS limit at every velocity. Seven strikes on the older
pads using 172 also had audible window errors over 1 dB. Discard
this trial and use the smaller 0.38 and 0.46 dB increases with the
extended sources.

Replay the original 60 schedules on the later `04769683` image
and add six fresh program 58 strikes at a 750 ms gate. Of these
66 newly assigned cases, 50 meet all three audio limits. The largest
remaining program-level offset is about +4.8 dB on program 85
percussion pad 12, even though the independent decay tests agree on
code 69. Keep this discrepancy open. The following failures give
maximum absolute errors over the listed velocities.

| Program | Layer | Pad | Velocities | Note RMS (dB) | Window (dB) | Dominant octave (dB) |
|---:|---|---:|---|---:|---:|---:|
| 51 | percussion | 12 | 48, 112 | 0.302 | 1.953 | 1.503 |
| 58 | drum | 10 | 112 | 0.811 | 1.019 | 0.122 |
| 64 | percussion | 11 | 112 | 0.172 | 3.378 | 0.413 |
| 79 | percussion | 11 | 48 | 0.219 | 7.654 | 9.109 |
| 81 | drum | 3 | 48, 80 | 2.009 | 4.959 | 3.571 |
| 82 | drum | 8 | 48 | 0.027 | 15.881 | 4.720 |
| 85 | percussion | 12 | 48, 80, 112 | 4.819 | 5.393 | 5.082 |
| 89 | drum | 10 | 48, 80, 112 | 0.551 | 1.110 | 0.085 |
| 98 | drum | 11 | 48, 80 | 0.169 | 18.887 | 0.156 |

Check every selection of 172, 220 and 379 on `6a112f94` with a new
750 ms gate, including all previously assigned pads. The subsequent
`04769683` plan changes only program 58, which uses none of these
three indices. Of 27 strikes using 172 or 220, 26 pass. Of 33 using
379, 32 pass. Two older pads still miss the window limit at velocity
112. On program 55 drum pad 4, the emulator is 2.664 dB louder at
250 ms. On program 39 drum pad 12, hardware is still at −78.947 dBFS
on the right at 3,600 ms, beyond the extended sample. The difference
there is 53.952 dB. Keep both cases open.

Against the previous `4afc9ff5` bank, the sample and assignment
comparison identifies 114 affected cases after accounting for
directory renumbering. The 126 distinct reference WAVs above include
12 overlapping cases at the two gate lengths. Count those once at
750 ms for the following totals. Check each session against its own
capture plan, ROM digest, raw recording and MIDI file.

| Cases | Tested | Note RMS | Audible windows | Dominant octave | All three |
|---|---:|---:|---:|---:|---:|
| Newly assigned | 66 | 58 | 50 | 59 | 50 |
| Previously assigned | 48 | 48 | 46 | 48 | 46 |
| Total | 114 | 106 | 96 | 107 | 96 |

All seven reference sessions had complete tails and no clipping,
XRuns or dropped MIDI events at 44.1 kHz with a 1,024-frame capture
period. Restore 64 frames after acquisition. These measurements cover
bypassed audio only. Timing and stock processing remain open.

#### Timing with the 22 additional pads

Rebuild both the benchmark and emulator with Blackfin `fac045b`.
Use `04769683` plus the diagnostic pattern for the offline test on
CPU 0. The diagnostic ROM has SHA-256
`8faf104f685dda548b6233dae6ed60f783701251b450d3adb00ce24b2411e647`.
Each on-demand and prepared pair matched all 262,796 SPORT0 words
and 133,509 PCM frames. The first invocation compiled 75 blocks
during the on-demand pass. The next two loaded 4,685 cached blocks
and compiled none.

| Run | Real-time factor | Median block (ms) | p99 (ms) | Simulated misses |
|---:|---:|---:|---:|---:|
| 1 | 1.201 | 1.176 | 1.646 | 66 |
| 2 | 1.242 | 1.140 | 1.680 | 48 |
| 3 | 1.192 | 1.156 | 1.865 | 193 |

Use the unmodified bank for a separate JACK dummy server at 44.1 kHz
and 64 frames. Pin the emulator to CPU 1, server to CPU 2 and probe
to CPU 6. Reuse the local cache between runs. All 28 MIDI events
arrived in each run. Measure the first stereo sample reaching 0.0001
within 100 ms after each strike on the JACK frame timeline.

| Run | XRuns | Missing periods | Preparation periods | Detected | Onset p99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 1 | 18 | 4705 | 2 | 0/12 | unavailable |
| 2 | 14 | 529 | 0 | 12/12 | 8.2331 |
| 3 | 19 | 392 | 0 | 12/12 | 74.5528 |

The first recording contained only silence and the maximum render
took 2.433 s. Both subsequent runs missed the 5 ms threshold.
These dummy-server measurements do not establish hardware JACK
latency or live PCM equivalence.

#### Rehearsing the UART path before JACK activation

Repeat the preceding dummy-server probe in A/B/B/A order using
Blackfin `fac045b`, ROM `04769683` and firmware 1.02. Start each run
from a separate copy of the same 4,686 native artifacts saved before
the earlier live tests. The A runs use `a5ab2ec`. For B, add
`--jack-prepare` with a 120-byte rehearsal. All runs reported the
JACK memory lock warning and received 28 live MIDI messages without
drops. Latency uses detected strikes only.

Generate the rehearsal with the local sample capture helpers. The
live probe plays twelve strikes at velocity 100 with different timing.
The rehearsal plays two at velocity 96. All timestamps below are
serial byte completion cycles from boot.

```sh
PYTHONPATH=tools python3 - <<'PY' > build/local/rehearsal.txt
from sample_capture import DRY_EFFECT_PROPERTIES, DRY_PAD_PROPERTIES, property_message, sound_message

def send(ms, message):
    for index, value in enumerate(message):
        print(800_000_000 + ms * 400_000 + index * 128_000, value)

send(100, property_message({60: 1}))
send(180, sound_message("drum", 1, 10))
send(260, property_message(DRY_PAD_PROPERTIES))
send(340, property_message(DRY_EFFECT_PROPERTIES))
for start in (500, 980):
    send(start, [0x99, 36, 96])
    send(start + 350, [0x89, 36, 0])
PY
```

| Run | Preparation periods | Max render (ms) | XRuns | Missing periods | Detected | Onset p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| A1 | 2 | 2425.144 | 16 | 4688 | 0/12 | unavailable |
| B1 | 0 | 2.377 | 15 | 507 | 12/12 | 7.0723 |
| B2 | 0 | 2.443 | 17 | 874 | 11/12 | 12.4785 |
| A2 | 2 | 2396.668 | 16 | 4689 | 0/12 | unavailable |

Both control captures contained only silence. Rehearsal removed
native preparation from the measured renders at the cost of an extra
firmware run before activation. Both prepared runs exceeded the
1.451 ms period budget and 5 ms onset threshold. Unseen MIDI paths,
sustained real-time playback and hardware JACK remain open.

#### Native transfer lookup

A six-second user-cycle profile of the prepared dummy JACK drum probe
at `60fe4c9` attributed 10.51% of samples to the native lookup callback.
Compare that revision (A), a separate fallback for all but validated
exact entries with inline write-window updates (B), and a local variant
that also stores the window in each cached block (C).

Run the pattern benchmark on CPU 0 with Blackfin `fac045b`, diagnostic
ROM `0cbf1b9b` and the same 4,825 cached objects. The local harness
counts host instructions and cycles from the first prepared period
crossing the boot boundary. It dumps the full timestamped SPORT0 stream
and stereo float output after timing. In order B A A B C C A C B B C A,
every run compiled zero blocks and matched all 262,796 words and
133,509 frames against A. Values below are medians of four runs each.

| Build | Host instructions (G) | Host cycles (G) | Full periods total (ms) | Render p99 (ms) |
|---|---:|---:|---:|---:|
| A | 14.899 | 5.713 | 1530.587 | 1.824 |
| B | 14.623 | 5.499 | 1472.808 | 1.591 |
| C | 14.513 | 5.557 | 1491.211 | 1.664 |

Keep B. It used 3.8% less total render time than A. C retired fewer
instructions but used more cycles than B. All three median p99 values
exceed the 1.451 ms budget.

Repeat the prepared drum probe on dummy JACK at 44.1 kHz and 64 frames
using the same expanded cache, ROM `04769683` and 120-byte rehearsal
for both builds. All runs reported the memory lock warning, no live
preparation, 28 MIDI messages, zero drops and 12/12 detected strikes.

| Run | Render p99 (ms) | Missing periods | XRuns | Onset p99 (ms) |
|---|---:|---:|---:|---:|
| A1 | 1.820 | 707 | 15 | 8.2016 |
| B1 | 1.760 | 352 | 18 | 8.6900 |
| B2 | 1.679 | 325 | 15 | 5.4683 |
| A2 | 1.937 | 509 | 11 | 5.4683 |

B missed fewer periods in this probe. Neither the XRun counts nor the
onset measurements show a consistent improvement. Hardware qualification
remains open.

#### Shared drum playback in five more programs

Test aligned ROM `9b9890ad` with firmware 1.02 and Blackfin `fac045b`.
Use new bypassed hardware recordings at velocities 48, 80 and 112
with 850 ms gates. Allow 2,350 ms per strike in program 38 and
3,650 ms elsewhere. The ten fitting takes and fifteen test takes
have distinct hashes. All four OCTA-CAPTURE sessions at 44.1 kHz and
512 frames completed without XRuns, dropped MIDI events, clipping or
unfinished tails. Restore the 64-frame period and verify routing and
both input sensitivity settings (28).

Replay the capture events through the firmware and compare calibrated
stereo PCM. Each row gives maximum absolute errors in dB over the three
velocities. Check both 60 ms attack windows for the dominant band
and every audible 50 ms window for tail error.

| Program | Drum pad | Note RMS | Tail | Dominant band |
|---:|---:|---:|---:|---:|
| 38 | 6 | 0.0185 | 0.5484 | 0.1107 |
| 47 | 12 | 0.1233 | 0.4423 | 0.1311 |
| 78 | 11 | 0.0463 | 0.1349 | 0.0701 |
| 88 | 10 | 0.1178 | 0.2089 | 0.1562 |
| 95 | 11 | 0.0719 | 0.1672 | 0.0251 |

All 15 cases meet the 0.5, 1 and 1.5 dB limits respectively.
The original IDs remain ambiguous. Stock effects, independent timing
and live playback require separate qualification.

#### Bass programs 07 and 10 at keys 43, 52 and 60

Use firmware 1.02 and Blackfin `fac045b`. Start with the
[additional bass layers](sound-rom.md#bass-layers-from-a-second-indexed-voice)
in ROM `5ea92a8e`. Capture the six new combinations on bass channel 1
at a 2,650 ms gate and a 4,000 ms window, with effects bypassed.
After board calibration the first 60 ms are 11.21 to 11.92 dB too
quiet. With zero decay and release, note RMS errors span 4.58 to
6.27 dB. A constant gain adjustment would raise the sustained part
of the sound as well.

Compare decay 64, 62 and 60 with release 18 in program 07. Across
the four new combinations, the worst held 50 ms error decreases
from 0.977 to 0.648 and then 0.317 dB. In program 10 keep decay 64
and compare release 18 and 17. The worst release window error drops
from 1.656 to 0.734 dB. These are fitted settings. The measurements
do not establish the factory parameter bytes.

Verify the four changed bytes against the intermediate image
and cover all twelve playable combinations affected by the envelopes.
Use the same command separately for programs 07 and 10, with
`PROGRAM` set to 7 or 10 and a separate output directory for each.

```sh
python3 tools/program_coverage.py "$PLAN" --zero-crossings \
    --envelope-baseline "$INTERMEDIATE" > envelopes.json
python3 tools/preset_capture.py "$OUT" "$PROGRAM" --layer bass \
    --envelopes-from envelopes.json --profile bypass --bass-gate-ms 1900 --window-ms 3300
```

With image `8306bb08`, all six added notes meet the RMS, 50 ms
window, dominant attack band and sustained partial limits.
The largest partial error is 0.460 cent on key 60 of program 10.
The −6 dB release crossings at key 52 of program 07 differ by
2.671 and 2.526 ms, exceeding 1 ms. The three existing key 60
assignments in program 07 are too loud by 1.15 to 1.16 dB in
the first 60 ms. Record three further takes of that key at a
2,300 ms gate with a 3,750 ms window to compare gain settings.

Decrease the gain of V614N060 by 1.15 dB. On B615N060 in index
614 compare levels 92 and 93 using both key 60 gates. Level 92
leaves a 1.138 dB error at 1,950 ms on the velocity-80 strike.
Level 93 reduces the maximum audible window error to 0.780 dB
over both gates and all three velocities. The largest note RMS
error is 0.240 dB. The release crossing at velocity 80 still differs
by 5.461 ms at the 1,900 ms gate and by 0.156 ms at the 2,300 ms
gate. The low-velocity one-shot has no measurable sustained partial
or release crossing. Leave those checks unresolved.

Freeze image `305c8087`. Replay the five program 10 cases and require
the timestamped SPORT0 trace and stereo WAV to match `8306bb08`
byte for byte. They match. Record the seven playable program 07 cases
again with a 2,150 ms gate in a 3,500 ms window.

All seven fresh program 07 takes meet the note RMS, audible-window
and dominant-band limits. Maximum absolute errors by note follow.
Partial and crossing columns cover only the six sustained takes.
The short velocity-48 strike on key 60 ends before Note Off.

| Key | Note RMS dB | Worst window dB | Attack band dB | Partial cents | Crossing ms |
|---:|---:|---:|---:|---:|---:|
| 43 | 0.0715 | 0.8845 | 0.2308 | 0.0099 | 0.3524 |
| 52 | 0.2626 | 0.3481 | 0.1763 | 0.0087 | 0.8356 |
| 60 | 0.2302 | 0.4878 | 0.6350 | 0.0139 | 0.1512 |

The 1,900 ms gate failures remain open. All 28 hardware takes across
the six captures completed at 44.1 kHz and 512 frames with no XRuns,
MIDI drops, clipped peaks or unfinished tails. JACK returned to 64
frames with four routes and input sensitivities 28/28. The capture
results do not qualify the emulator's live path or stock effects.

#### Early shared factory pads at three velocities

Use firmware 1.02, Blackfin `fac045b` and the
[32 additional pads](sound-rom.md#shared-drum-and-percussion-records-in-programs-00-through-36)
in image `44d34047`. After fitting the controls at velocity 80, take
separate hardware recordings at velocities 48, 80 and 112. Bypass
the master effects and send Note Off after 750 ms. Set the strike
window from the previous bypassed tail measurement at velocity 80.

| Last active bin end | Strike window | Pads | Strikes |
|---|---:|---:|---:|
| Through 600 ms | 1,650 ms | 21 | 63 |
| Above 600 through 1,050 ms | 2,100 ms | 6 | 18 |
| Above 1,050 through 3,000 ms | 3,550 ms | 5 | 15 |

Check the recorded MIDI events, raw and extracted hashes and image
digest against the coverage report. Verify the union of all three
sessions against the 96 changed targets. Replay the events through
the firmware and measure calibrated stereo note RMS, the worst
audible 50 ms window and the dominant band in both 60 ms attack
windows. Use limits of 0.5, 1 and 1.5 dB respectively.

All 96 strikes were usable with complete tails and distinct WAV
digests outside the fitting set. Their events matched the planned
schedules. The table gives maximum absolute errors in dB by candidate
pair. All strikes met the note RMS and dominant-band limits.

| Possible indices | Strikes | All three limits met | Note RMS | Worst window | Dominant band |
|---|---:|---:|---:|---:|---:|
| 203, 204 | 6 | 6 | 0.0906 | 0.1796 | 0.0373 |
| 216, 218 | 3 | 3 | 0.1343 | 0.3966 | 0.0244 |
| 371, 376 | 3 | 3 | 0.2622 | 0.4918 | 0.1026 |
| 404, 406 | 6 | 6 | 0.0559 | 0.3411 | 0.0722 |
| 408, 411 | 57 | 56 | 0.2587 | 3.7181 | 0.0285 |
| 437, 439 | 21 | 21 | 0.0193 | 0.8580 | 0.0255 |

Program 16 percussion pad 7 at velocity 112 missed the tail limit.
In the 1,000–1,050 ms window the left channel measured −83.018 dBFS
on hardware and −79.300 dBFS on the emulator. The latter exceeds the
−80 dBFS comparison floor. Keep the failure in the 95/96 result.

Three further strikes at velocity 112 repeated the error (3.69–3.76 dB).
After [correcting the local mean](sound-rom.md#correcting-the-end-of-s408v080)
in image `5ccd2a50`, all three replay errors fell below 0.336 dB.
Replay all 96 strikes and another 66 earlier references from the
`24fe2843` bank. The 57 new and 66 earlier cases using S408V080 cover
exactly the 123 targets affected by the PCM change. All 162 replays
meet the three limits. These are regression results because the
initial comparisons informed the correction.

For an independent check after repacking, record program 16 percussion
pad 7 again at velocities 48, 80 and 112 with a 1,000 ms gate and
2,300 ms windows. All three pass with maximum errors of 0.2590 dB for
note RMS, 0.3356 dB for audible windows and 0.0182 dB for dominant
band. The new hardware sessions ran at 44,100 Hz and 512 frames with
zero XRuns and zero lost MIDI events. Restore JACK to 64 frames after
recording. Live performance and factory effects remain open.

#### Paired controls and extended tails

Use firmware 1.02 and Blackfin `fac045b` with the
[27 paired controls](sound-rom.md#paired-controls-for-27-pads-in-programs-00-through-36).
All 54 tuning and bypass takes were usable. For the three ambiguous
decays compare ten 50 ms stereo windows at velocities 64 and 96 with
`compare_pad_decay.py`. Require the same winner at both velocities,
attack correlation at least 0.995, RMS error below 0.03 dB and less
than a quarter of the runner-up error. The table lists RMS errors
in dB in order of increasing velocity.

| Program and pad | Tested decay | Best code | Best errors | Runner-up errors | Decision |
|---|---|---:|---|---|---|
| 28 drum 11 | 94–96 | 95 | 0.0090 / 0.0066 | 0.0438 / 0.0625 | accept |
| 28 drum 12 | 94–96 | 95 | 0.0109 / 0.0072 | 0.0590 / 0.0592 | accept |
| 32 drum 8 | 97–98 | 98 | 0.0219 / 0.0050 | 0.0563 / 0.0596 | inconclusive |
| 32 drum 8, repeat | 96–98 | 98 | 0.0093 / 0.0051 | 0.0529 / 0.0566 | accept |

For the 18 assignments in trial image `ad0c40f9`, capture 54 fresh
effects-bypassed strikes at velocities 48, 80 and 112 with a 900 ms
gate. Use 1,900 ms windows for the six pads with prior tails through
600 ms, 2,450 ms for the four through 1,050 ms and 4,000 ms for the
remaining eight. Verify all 54 changed targets against the recorded
events and hashes. Apply the preceding note RMS, audible window and
dominant band limits. The trial passes 43 of 54.

After extending D143V080 and D395V080, repeat the firmware replays
on `7c65f510`. Program 17 drum 11 velocity 112 improves from 5.640
to 0.210 dB worst window error. Program 12 drum 3 velocity 48 changes
from 1.122 to 1.116 dB and still fails. Keep both full tails.
The revised image passes 44 of 54 cases. The entire 24-strike long
window replay is byte-identical to the trial WAV.

| Remaining discrepancy | Velocity | Observation |
|---|---|---|
| 00 drum 11 | 112 | At 1,500 ms the right hardware channel still measures −79.59 dBFS, versus −121.28 dBFS on replay. |
| 12 drum 1 | 48, 80, 112 | Worst window errors of 6.157, 1.837 and 3.542 dB at 400 or 500 ms. |
| 12 drum 3 | 48 | The 100 ms window exceeds the 1 dB limit. |
| 12 drum 11 | 48, 80 | Note RMS errors of 7.746 and 2.663 dB. The velocity 112 fit does not generalize. |
| 12 drum 11 | 112 | The hardware left channel reaches −79.44 dBFS at 2,800 ms after playback has stopped in the emulator. |
| 36 percussion 6 | 48, 80 | Second attack band errors of 6.786 and 2.292 dB. Both signals are below the RMS comparison floor in that window. Retain the spectral failures. |

Record 12 further strikes on 12 drum 1 and 3, 17 drum 11 and 36
percussion 6 after repacking, using 1,100 ms gates and 2,100 ms
windows. Six pass. All three new strikes on 17 drum 11 pass with
worst window error below 0.212 dB. The other six reproduce the
failures above. All 150 hardware takes across the 13 sessions were
usable at 44,100 Hz with 512-frame JACK periods, zero XRuns and zero
dropped MIDI events. Restore 64 frames and the original monitoring
routes after each batch. These measurements leave factory effects
and live performance open.

#### Program 12 drum 11 filter and shared sample tail

With firmware 1.02 and Blackfin `fac045b`, isolate program 12 drum 11
at velocities 48 and 80. On the effects-bypassed SR-18, changing only
property 46 to 99 raises the first 60 ms left RMS by 9.516 and 3.147 dB.
Setting attack and decay to zero afterwards changes those readings by
less than 0.03 dB. The indexed dry attacks match both 404 and 406.
Use the [filter sweeps](sound-rom.md#velocity-dependent-pad-filter-in-program-12)
to fit the pad code and velocity depth. Replaying the velocity 80
sweep with depth zero underestimates the attack by 18.86 dB at code
20. With depth 99 all ten strikes have note RMS error below 0.056 dB.

Take 39 independent strikes on the 13 assigned pads using S404V080 at
velocities 48, 80 and 112. Use a 1,200 ms gate, 3,600 ms windows and
effects bypass. Check raw, extracted and event hashes and confirm that
these targets exactly cover the affected set. With the longer source
before local mean correction, image `c9dfc951` passes 38/39. Program
12 drum 11 at velocity 112 measures −78.95 dBFS versus −81.28 dBFS
on the left at 2,850 ms. After correction all 39 regression cases pass
on `d6a22b82`. Apply the same 0.5 dB note RMS, 1 dB audible 50 ms
window and 1.5 dB dominant attack band limits throughout.

On `c3f321eb` the three complete rendered WAVs for the same 39 cases
are byte-identical to the corresponding files from `d6a22b82`.
Only S404V080 changed relative to `7c65f510` among the packed PCM
records. Its first and last frames are zero. A separate hardware
session after the velocity range change uses program 12 drum 11,
a 1,550 ms gate and 4,000 ms windows at 32, 56, 64, 72, 88, 96, 104,
112, 120 and 127. These ten strikes include a fresh check of the
previously failing tail. Maximum absolute differences are in dB.

| Programs | Passed | Note RMS | Audible window | Dominant band |
|---|---:|---:|---:|---:|
| 12, original velocities | 3/3 | 0.05543 | 0.39693 | 0.03109 |
| 10, 27, 28, 30, 31 | 18/18 | 0.08431 | 0.61778 | 0.10659 |
| 47, 78, 80, 88, 95 | 18/18 | 0.12096 | 0.44838 | 0.13834 |
| 12, independent session | 10/10 | 0.05894 | 0.50297 | 0.03217 |

All 81 strikes in seven hardware sessions were usable at 44,100 Hz
and 512 frames with no XRuns or dropped MIDI. Restore 64 frames after
capture. Intermediate velocities outside the measured set and values
below 32 remain extrapolations. This test bypasses master effects.

#### Intermediate velocities across all 100 programs

Use firmware 1.02 with Blackfin `fac045b` and the
[continuous velocity trial](sound-rom.md#continuous-velocity-trial-for-identical-drum-layers).
Select one different multisample per program by matching eligible pads
to unique indices. Prefer moderate lengths and high levels to keep
attacks and tails measurable. Use velocity 64 for even programs and
96 for odd programs, bypass master effects and record OCTA-CAPTURE
inputs 5/6 at 44,100 Hz. The resulting 61 drum and 39 percussion
strikes exercise 100 indices outside their three anchor velocities.

Replay the recorded MIDI schedule through the firmware. Convert SPORT
to 44,100 Hz, apply the measured polarity inversion and +12 dB gain
in floating point and align the attacks. Require absolute note RMS
error at most 0.5 dB, each audible 50 ms stereo window within 1 dB
including after Note Off, and the dominant octave within 1.5 dB in
each of two 60 ms attack windows. The audible threshold is −80 dBFS
in either signal. This measures audio after alignment and does not
qualify live latency.

Image `13efd34d` passed 80/100 independent strikes. Use these strikes
as regression cases after correcting levels, decay and PCM length.
The 8,100 standard program targets still comprise 7,080 direct mappings,
279 shared PCM mappings, 636 without explicit assignments and 105
missing bass layers. These numbers describe routing only.

The revised image `f238c711` passed 93/100 on the same recordings.
All 80 earlier passes held. The largest window differences occur
where one signal has already ended. A very large dB ratio against
digital silence does not describe a gain discrepancy on the attack.

| Program | Part | Pad | Index | Velocity | Failing measurement |
|---:|---|---:|---:|---:|---|
| 23 | Percussion | 12 | 464 | 96 | Tail at 450 ms |
| 36 | Percussion | 6 | 550 | 64 | Dominant attack octave 4.533 dB |
| 61 | Drum | 10 | 368 | 96 | Tail at 1,950 ms and note RMS 0.562 dB |
| 76 | Drum | 12 | 353 | 64 | Tail at 1,100 ms |
| 86 | Drum | 11 | 401 | 64 | Tail at 650 ms |
| 95 | Drum | 1 | 58 | 96 | Tail at 500 ms, 1.239 dB |
| 97 | Percussion | 10 | 574 | 96 | Tail at 400 ms, 2.360 dB |

For the anchor check, compare the affected target set against the
union of fresh hardware schedules at velocities 48, 80 and 112.
Verify each schedule against its acquisition plan and ROM digest.
Replay it against `f238c711` and require the same program, layer, pad,
note and velocity. Check raw audio, extracted takes and MIDI hashes
and require unique reference takes across both comparisons.

For the 13 modified sources other than J0055376, 86/105 passed.
All note RMS and dominant octave errors stayed within 0.389 and
0.607 dB respectively. Each failure was in the tail. Index 558 also
uses D554V080. The table lists each failing program and velocity.

| Index | Passed | Program/velocity outside tolerance |
|---:|---:|---|
| 1 | 2/9 | 00/80, 00/112, 02/48, 02/80, 02/112, 24/80, 24/112 |
| 34 | 6/6 | — |
| 58 | 1/3 | 95/80, 95/112 |
| 76 | 3/3 | — |
| 83 | 5/6 | 24/112 |
| 104 | 1/3 | 34/80, 34/112 |
| 114 | 3/3 | — |
| 201 | 9/9 | — |
| 465 | 15/15 | — |
| 472 | 12/15 | 85/112, 89/112, 98/112 |
| 475 | 15/18 | 39/112, 85/112, 89/112 |
| 478 | 5/6 | 39/112 |
| 554 | 6/6 | — |
| 558 | 3/3 | — |

The separate upper layer D432V112 shares the edited pad decay.
With 450 ms gates both additional checks failed the tail criterion.
Program 18 differs by 3.952 dB at 550 ms and program 98 by 1.117 dB
at 500 ms. Both note RMS errors are below 0.006 dB.

Discard four acquisition attempts with XRuns and repeat two batches
where a 1,200 ms window cut off one strike each. Use 1,750 and
2,000 ms windows for the replacement batches. Preserve the 450 ms
gates. Exclude the superseded batches from all pass counts.

All 205 J0055376 targets across 69 programs passed. Maximum absolute
errors were 0.0195 dB for note RMS, 0.80931 dB for audible windows
and 0.02031 dB for the dominant octave. This gives 291/312 for the
affected anchor targets including the two separate upper layer cases.
The 412 retained hardware strikes across both comparisons had no
XRuns or MIDI drops at 512 frames. Verify restoration of JACK at
44,100 Hz and 64 frames, four connections and preamp settings 28/28.
Full kit coverage, effects and live qualification remain open.

#### Tail and Note Off checks for ten PCM records

Use the [tail reconstruction](sound-rom.md#drum-tail-and-note-off-reconstruction)
with firmware 1.02 and Blackfin `fac045b`. Retain the same calibrated
stereo RMS, 50 ms window and dominant octave limits. Use the existing
62 anchor strikes on the eight refitted records as regression cases.
The other two records, 131 and 152, have twelve assigned targets.
Replay the seven affected intermediate velocity strikes from the
100-program comparison separately.

The initial 510 ms fit of 472 with unchanged program decays
(`dfcf8efa`) passes 59/62 anchor regression cases, up from 41/62
on `f238c711`. The failures are percussion pad 4 in programs 85 and
89 and drum pad 12 in program 98, all at velocity 112. The 500 ms
window has excess energy. A fresh set covering all 74 affected targets
repeats those three failures. It uses gates of 1,500 ms for 1 and 104,
500 ms for 131 and 152 and 850 ms elsewhere. It also finds nine
spectral differences on the two short sounds.

For 131 and 152 replay the twelve fresh strikes with the prior stereo
bank as a control. Both versions are below −80 dBFS in both channels
in the second 60 ms attack window on all twelve strikes. The dominant
octave comparison still counts errors there. The stereo bank passes
2/12 and the mono fit passes 3/12. The latter has at most 0.014 dB
note RMS error, 0.014 dB audible window error and 0.021 dB dominant
octave error in the first 60 ms. Keep the failures in the totals.

Use one additional 100 ms strike per assigned pad at velocity 80,
except for the separate upper layer of 432 at 112. Of the 26 strikes,
five pass on `dfcf8efa`. For 18 of the other 21 the firmware has
already silenced the sound in a window where the hardware still
produces audible output. The remaining three fail on the second
attack window of the short sounds.

On `d4081faf`, replay the same strikes after the 18 decay edits and
the shorter 472 cut. For the independent 250 ms gate comparison use
fresh captures of all 74 targets. Reject three batches with XRuns.
One subsequent batch had a strike still active at the end of its
1,250 ms window. Replace that whole batch with a 1,800 ms window.
All 174 retained new strikes used 44,100 Hz and 512 frames, zero
XRuns and no dropped MIDI events. Restore JACK to 64 frames and verify
its four connections and both preamp settings at 28.

All 18 edited pads now pass with 100 ms gates. Their maximum errors
are 0.20444 dB note RMS, 0.84941 dB audible window and 0.39349 dB
dominant octave. The separate upper layer of 432 now passes both
original checks at velocity 112. The 250 ms comparison passes 62/62
on the eight refits. The same nine second-window spectral failures
remain on the two short sounds.

| Comparison on `d4081faf` | Passed | Maximum note RMS error (dB) | Maximum audible window error (dB) |
|---|---:|---:|---:|
| Original eight-source regression | 62/62 | 0.20660 | 0.93491 |
| All ten sources, 500–1,500 ms gates | 65/74 | 0.20814 | 0.92938 |
| All ten sources, 100 ms gates | 23/26 | 0.20444 | 0.84941 |
| All ten sources, fresh 250 ms gates | 65/74 | 0.21049 | 0.88885 |

For both complete 74-strike sets the unresolved cases are program 15
drum 3 at 48 and 112, program 16 drum 3 at 48 and 80, program 51
drum 6 at 48 and 80, and program 88 percussion 5 at all three
velocities. The maximum second-window octave errors are 16.77922 dB
and 15.97827 dB respectively.

Replay all 100 intermediate velocity strikes on the final image.
All seven affected strikes pass. Program 95 drum 1 at velocity 96
is the sole change in outcome, bringing the total to 94/100.
Programs 23, 36, 61, 76, 86 and 97 retain the failures listed above.
This comparison covers one strike per program with effects bypassed.

## Linux renderer wake-up under JACK

Compare the 50 µs polling loop at `a46f87b` with a private futex and a
local busy-wait control. Use Blackfin `6b5edaa`, firmware 1.02, bank
`d4081faf` and the same warm cache and drum preparation trace. Pin the
renderer process, dummy JACK server and probe to CPUs 1, 2 and 6.
Run 4,800 probe periods at 44,100 Hz and 64 frames with a 1,451 µs
dummy wait. JACK ran without real-time scheduling and reported a memory
lock failure. This diagnostic does not qualify the OCTA-CAPTURE path.

Record a steady clock marker after MIDI input and at render start and
finish in preallocated arrays. For idle delay, include only consecutive
periods where the previous render finished before the new MIDI marker.
Reverse the order for the second pass. Render p99 includes busy periods.

| Method | Idle median (µs) | Idle p99 (µs) | Render p99 (µs) | Missing periods |
|---|---:|---:|---:|---:|
| Poll | 53.11 | 100.33 | 1829.69 | 478 |
| Wake | 3.56 | 7.44 | 1770.62 | 326 |
| Spin | 3.04 | 6.80 | 1514.97 | 326 |
| Spin | 3.03 | 7.60 | 1756.81 | 624 |
| Wake | 3.44 | 7.23 | 1789.71 | 346 |
| Poll | 53.14 | 100.21 | 1835.36 | 482 |

The wake saves about 50 µs after idle. Spinning saves less than another
microsecond at the median and occupies a CPU while idle. In both wake
runs the render p99 alone exceeds the entire period budget.

Repeat without the timestamp probes. The first two pairs precede a
declaration cleanup. Measure logical onset at the first stereo peak
of at least 0.0001 after each Note On.

| Run | XRuns | Missing periods | Over budget | Render p99 (µs) | Detected | Onset p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| poll1 | 4 | 229 | 104 | 1566 | 12/12 | 4.7619 |
| wake1 | 12 | 258 | 138 | 1661 | 12/12 | 4.7619 |
| wake2 | 1 | 446 | 236 | 1840 | 12/12 | 5.7673 |
| poll2 | 2 | 277 | 87 | 1566 | 12/12 | 4.7619 |
| wake5 | 3 | 331 | 149 | 1749 | 12/12 | 5.4707 |
| poll5 | 2 | 690 | 303 | 2094 | 12/12 | 47.0971 |
| poll6 | 0 | 397 | 152 | 1806 | 12/12 | 4.7619 |
| wake6 | 5 | 839 | 279 | 2147 | 11/12 | 4.7596 |

All eight runs accepted 28 messages with zero dropped MIDI events and
zero preparation periods. In wake6 the strike at frame 367046 had no
detected onset in 100 ms. Its p99 covers only the eleven detected
strikes. The maximum backlog reached 72 periods in that run and 33 in
poll5. Even poll6 with zero XRuns missed 397 audio periods. The wake
improves idle delay, but these runs show no consistent improvement in
delivered audio. LIVE remains open.

## Firmware transfer cost at 64 frames

Sample user cycles at 4 kHz for 6.9 seconds during the same dummy
JACK probe at `e0197de`. Generated code accounts for 67.04% of cycles,
`Core::run_with_limit` for 17.99% and the application's transfer
callback for 9.49%. The profile includes the entire process after
activation. It does not attribute every sample to a particular voice.

Compare each candidate against a fresh control series with Blackfin
`6b5edaa`, firmware 1.02 and the warm pattern benchmark on CPU 0.
Run four pairs, reversing order for the middle two. Count user-mode
instructions and cycles during prepared playback and compare the
cycle-stamped SPORT stream and float PCM byte for byte with the
reference. Times below are medians of the individual runs' p99 values.
Miss counts come from the benchmark's simulated queue.

| Layout | Instructions (G) | Cycles (G) | Real-time factor | p99 (ms) | Misses |
|---|---:|---:|---:|---:|---:|
| Control | 14.246 | 5.480 | 1.3045 | 1.446 | 18 |
| 64-byte slot alignment | 14.246 | 5.494 | 1.3020 | 1.600 | 38.5 |
| Control | 14.246 | 5.442 | 1.3145 | 1.612 | 46 |
| Copy metadata into recent entries | 14.167 | 5.428 | 1.3185 | 1.690 | 58.5 |
| Control | 14.246 | 5.426 | 1.3190 | 1.623 | 35 |
| Also cache the watch end there | 14.014 | 5.408 | 1.3225 | 1.580 | 33 |
| Control | 14.246 | 5.627 | 1.2730 | 1.856 | 113.5 |
| Cache the watch end in the original slot | 14.003 | 5.379 | 1.3295 | 1.492 | 22 |

Keep the original pointer table and store the exclusive watch end
beside the block address. A nonzero verified version already implies
that the slot has a bank counter. The final variant retired 1.70% fewer
host instructions. Timing varied substantially, including one control
with 420 simulated misses. The four final runs still missed 27, 79, 12
and 17 simulated periods. Every comparison matched all 262,796 SPORT0
words and 133,509 stereo frames with zero new compilations.

Repeat the 4 kHz profile in both orders on dummy JACK at 44,100 Hz
and 64 frames. The callback column is the share of user cycles in
the firmware block resolver. Onset uses detected attacks only.

| Run | Callback | XRuns | Missing periods | Render p99 (µs) | Detected | Onset p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|
| final1 | 8.67% | 12 | 235 | 1728 | 12/12 | 5.6902 |
| control1 | 9.48% | 13 | 297 | 1641 | 12/12 | 8.2735 |
| control2 | 9.22% | 4 | 233 | 1632 | 12/12 | 4.7619 |
| final2 | 8.57% | 16 | 376 | 1700 | 12/12 | 4.7619 |

All four runs accepted 28 MIDI events without drops or live preparation.
Both final profiles spent a smaller share in the resolver. Missing
periods moved in opposite directions. JACK reported memory lock failures
and ran without real-time scheduling, so LIVE remains open.

## Pad tails and Note Off in programs 61 and 97

Use firmware 1.02 and the aligned bank `66db179f` at 44,100 Hz. Compare
against `d4081faf` with effects bypassed. In program 61 drum 10, the
old PCM lasted 2.265 s but the sound stopped at the 1.5 s gate. The
held portion also ran about 0.5–0.6 dB low. In program 97 percussion
10, the 400 ms window ran up to 2.36 dB high. Use these two previous
velocity-96 strikes for diagnosis. Count them as regression cases.

Capture the 93 standard targets affected by the three PCM edits on
OCTA-CAPTURE inputs 5 and 6 with both sensitivities at 28. Send MIDI
at velocities 48, 80 and 112. For 368 use 3,500 ms windows in three
18-strike batches. For 574 reject a nine-strike 100 ms gate batch
because one take was still active at 1,250 ms. Replace the batch with
2,000 ms windows. Use 1,250 ms windows for 566. All retained standard
gates are 250 ms. Separately record programs 61 and 97 with 650 ms
gates, 3,650 ms windows and velocities 64, 96 and 120. All 99 retained
takes had complete tails, no clipping, no XRuns and no MIDI losses at
512 frames. Verify raw frames, extracted WAVs, capture plans and MIDI.
Restore the 64-frame JACK graph and verify its four connections and
both sensitivity settings.

On the initial trial `22a34381`, changing decay and correcting the gain
without extending 368 passed 44/54. The other ten had audible hardware
windows at 2,250–2,350 ms. A first gain curve for 574 passed 7/9.
Both misses were on program 90 drum 11 at +2 semitones. Refine the
gain near 400 ms on the source grid and extend 368 from the indexed
dry take. These standard targets now form a regression set. The six
additional strikes use separate recordings and a different gate.

| Comparison | Passed | Max note RMS error (dB) | Max audible window error (dB) | Max dominant octave error (dB) |
|---|---:|---:|---:|---:|
| 368 across 18 programs | 54/54 | 0.1835 | 0.9321 | 0.0956 |
| 574 across three programs | 9/9 | 0.0274 | 0.5405 | 0.1041 |
| Additional strikes on 61 and 97 | 6/6 | 0.1824 | 0.4494 | 0.1039 |
| 566 before averaging | 0/30 | 0.3963 | 0.3963 | 17.2217 |
| 566 after averaging | 0/30 | 0.3976 | 0.3976 | 20.0865 |

For 566 the first 60 ms pass the octave test in all 30 cases in both
images. The maximum error there goes from 0.4135 to 0.4147 dB. In the
60–120 ms window the highest channel RMS across all takes is −92.31
dBFS on hardware, −84.54 dBFS with the old stereo source and −86.98
dBFS with the new mono source. All are below the −80 dBFS threshold
for the window level test. The independent spectral test still fails
in every case and its worst error increases after averaging. Keep
these failures in the count. The final result across the 93 standard
targets is 63 passes. Preserve the stereo source locally.

Replay all 100 intermediate strikes with the new image. Verify that
every reference hash and selected index matches the prior regression
and that all 100 programs are represented. Program 61 drum 10 now
passes at velocity 96 with 0.1752 dB note RMS error and 0.4322 dB
maximum window error. Program 97 percussion 10 now passes at velocity
96 with 0.0064 and 0.0500 dB respectively. The other 98 outcomes
are unchanged. This brings the bypassed single-strike regression to
96/100. Programs 23, 76 and 86 still miss the tail criterion and 36
still misses the second-window spectrum. Full factory qualification
including other pads, bass and stock processing remains open.

## Short drum references and stereo restoration

Replay the eleven bypassed intermediate-velocity sequences through
firmware 1.02 with the [short-name image](sound-rom.md#short-drum-sample-names-and-three-overlapping-bodies).
Verify the capture plans against their acquisition bank and match
the take hashes, pad identities and indices to the preceding run.
All 8,100 standard routing results are unchanged. The eleven rendered
44,100 Hz stereo WAV files match the 368/574 refit bank byte for byte.
The same 96 of 100 single strikes pass. These sequences do not exercise
every pad or the stock effects.

Separately replay all 30 standard targets of sound 566. The restored
render matches the pre-averaging stereo control byte for byte. All
30 still fail the second-window spectrum test. Maximum octave error
returns to 17.2217 dB from 20.0865 dB. Keep this failure visible.

## Percussion 464 and fractional attack alignment

Test percussion pad 12, MIDI note 80 on channel 10, in programs
01, 23, 28, 30, 32, 34, 51 and 52. Capture with effects bypassed
at 44,100 Hz, OCTA-CAPTURE inputs 5/6 at sensitivity 28. Allow
150 ms after the bypass message and a 1,550 ms observation window.
Use the [464 builds](sound-rom.md#extending-percussion-464-in-the-short-name-bank)
and the same acquisition manifest for each comparison.

For the first 24 strikes, use velocities 48, 80 and 112 with
250 ms gates. Six strikes expose a limitation of the earlier
alignment method. Refining only the best integer lag can select
a different cycle. In program 23 at velocity 80 that method selects
235.0625 frames. Searching the full range selects 25.625 frames.
The smaller of the two channel correlations in the first 60 ms
rises from 0.613 to 0.988. The same six shifts change on all three
images. No per-take corrections are used.

For waveform comparison use `ReferenceAudio.compare(observation,
exhaustive=True)`. Interpolate the cross-correlation by zero padding
its spectrum, split the Nyquist bin and normalize each lag by its
own centered reference power. Search −264 through +264 frames in
1/16-frame steps. Use only the first 60 ms to select the lag and
apply it unchanged to both channels and the entire decay. Retain
the original timestamps for timing qualification.

On the calibrated, aligned stereo arrays use `pad_strike_errors`.
Check whole-note RMS within 0.5 dB and the worst audible 50 ms
block within 1 dB, splitting at Note Off and retaining partial
blocks. For each channel and each of the first two 60 ms Hann
windows choose the strongest hardware octave from 63 Hz to 16 kHz.
Check the rendered energy in that same band within 1.5 dB.
The octave comparison retains quiet windows. The −80 dBFS threshold
applies to the level comparisons.

| Image | Local fractional search | Full fractional search | Worst note / block / octave error in dB with full search |
|---|---|---|---|
| Stereo restoration | 13/24 | 16/24 | 0.3355 / 93.6715 / 0.4903 |
| Extended 464 | 15/24 | 20/24 | 0.3355 / 93.6715 / 0.4903 |
| Extended 464 and two decay changes | 18/24 | 24/24 | 0.3355 / 0.8160 / 0.4903 |

Repeat at velocities 64, 96 and 120 with 150 ms gates. The two-edit
image passes 21/24. Program 52 fails all three cases, with worst
block errors of 27.547, 58.300 and 58.033 dB. At velocity 96 the left
channel in the 200–250 ms block measures −79.28 dBFS on hardware
and −137.58 dBFS in the emulator. Program 52 is the only remaining
assignment of this pad with decay 0. Treat these takes as diagnostic
after using them to select the third decay change.

Freeze the three-edit image before the last eight hardware takes.
Use a new velocity of 88 with 100 ms gates, one strike per kit.
Verify distinct hashes against the dry source and the two previous
sets. All three hardware sessions used JACK periods of 512 frames
with zero XRuns and no MIDI drops. Restore the original connections
and 64-frame period after each recording. These are offline
comparisons and leave the live execution gate open.

| Gate | Velocities | Pass | Worst note / block / octave error in dB |
|---|---|---|---|
| 250 ms | 48, 80, 112 | 24/24 | 0.3355 / 0.8160 / 0.4903 |
| 150 ms | 64, 96, 120 | 24/24 | 0.3314 / 0.8004 / 0.4891 |
| 100 ms | 88 | 8/8 | 0.3210 / 0.6444 / 0.4876 |

Recheck the eleven intermediate-velocity sequences with full
fractional alignment on both images. The stereo restoration bank
passes 96/100 and the final image passes 97/100. In program 23
at velocity 96 the peak window error falls from 68.9322 to 0.7617 dB.
The other 99 results are unchanged. All eleven final WAVs also
match the extended PCM build before the decay edits byte for byte.
Programs 76 and 86 still fail decay and 36 fails the second octave
window. This check covers one bypassed strike per program.

## Drum 353 in five kits and velocity-controlled drum 92

Use the [five-body packing](sound-rom.md#five-overlapping-voices-with-two-byte-names)
and compare aligned stereo at 44,100 Hz with effects bypassed. Use
the full fractional search and the same note, block and octave limits
as for percussion 464. Use channel 10 and OCTA-CAPTURE inputs 5/6
at sensitivity 28. The sessions used 512-frame buffers and restored
64 frames and all prior routes afterward.

For drum 353 use pad 12, note 53 in programs 05, 37, 71, 75 and
76. First capture velocities 48, 80 and 112 with 250 ms gates and
2,350 ms windows. The previous image passes 0/15. At this gate,
decay 0 lets Note Off end playback early. Use decay 99 for all five
assignments and check the following alternatives.

| Source | Passed | Minimum first-window channel correlation |
|---|---|---|
| Original dry recording extended to 1,250 ms | 5/15 | 0.99087 |
| 1,560 ms at 28,900 Hz | 12/15 | 0.95533 |
| 1,560 ms at 35,900 Hz | 12/15 | 0.99087 |
| Joined 1,940 ms at 35,900 Hz | 14/15 | 0.99087 |
| Joined with late gain curve | 15/15 | 0.99087 |

The 1,250 ms trial already passes the original program 76 strike
at velocity 64. The additional captures reveal audible blocks up
to 1,950 ms in program 37. Retain the higher attack correlation.
The first joined trial misses at velocity 112 by 1.401 dB in the
1,700–1,750 ms block. Apply the late gain correction only to the
new take after the crossfade. Reject the entire initial 150 ms gate
series because the program 37 velocity 64 take was still above the
tail threshold at 2,500 ms. Recapture all 15 with 3,900 ms windows.

The corrected 353 render passes the three level and spectral checks
on 15/15 at 250 ms, 15/15 at 150 ms and 5/5 additional velocity 88
strikes with 350 ms gates. Maximum note, block and octave errors
are 0.1328 / 0.8355 / 0.0077 dB, 0.1325 / 0.8250 / 0.0090 dB and
0.1298 / 0.8073 / 0.0071 dB respectively. Retain the timing exception.
Raw emulator-minus-hardware onset offsets span 2.112 ms in the
250 ms gate set. Program 71 at velocity 112 is the outlier at
−35.385 ms. A single fixed correction cannot put all 15 within
±1 ms. The other two sets span 0.602 and 0.344 ms.

For drum 92 record program 02 drum pad 2, note 38, with 250 ms
gates and 2,650 ms windows. The acquisition bank maps velocities
48, 80 and 112 and leaves 64, 96 and 120 unassigned. Keep all six
hardware events, including the three with no corresponding firmware
attack on that bank. Validate the raw WAV slices, event bytes,
manifest hashes and new selectors individually. The acquisition
bank cannot certify the three missing mappings.

Changing only the upper rate to 32,000 Hz disturbs the velocity 80
attack. The weaker channel correlation falls from 0.992 to 0.928.
With recalculated skip distances at depth 18, gain correction and
decay 99, all six pass the audio checks but raw relative delays
span 4.058 ms. At depth 15 with leading padding adjusted on both
sources they span 0.350 ms. The upper layer uses less bandwidth,
with a minimum first-window channel correlation of 0.972 over
these six takes. The observations support the selected velocities.
The unmeasured low-velocity split still needs a sweep.

Freeze the combined image and capture velocities 72, 88, 104 and
124 with 350 ms gates and 3,200 ms windows. At velocity 124 the
hardware left channel reaches −79.975 dBFS in the 1,450–1,500 ms
block, while firmware reaches −87.091 dBFS. After extending the
upper layer the largest block error on this strike is 0.352 dB.
Treat the four strikes as diagnostic after using them for the edit.

Freeze the extension before a new six-strike test at velocities
76, 84, 100, 116, 125 and 127 with 450 ms gates and 3,200 ms windows.
Verify the capture against the new image, including all raw recording
slices and event timings. All six pass with maximum note, block and
octave errors of 0.1793, 0.3905 and 0.0158 dB. The earlier two
sets pass 6/6 and 4/4 with the same bank. Across all 16 strikes
the raw relative onset spans 0.942 ms. Both stereo channels begin
and end at zero in both stored 92 samples. The mono 353 record
also begins and ends at zero.

Run all eleven bypassed sequences again with firmware 1.02 on the
extended 92 bank. Program 76 at velocity 64 improves from 220.5993
to 0.1678 dB maximum block error. The other 99 strike results are
unchanged from the three-edit 464 bank. The eleven sequence renders
and all three 353 test WAVs match the build before the last 92
extension byte for byte. This brings the intermediate single-strike
comparison to 98/100. Program 36 still exceeds the second-window
octave tolerance and program 86 still has a truncated tail. This
comparison excludes stock processing and does not qualify live timing.

## Drum 401 and two shared mono records

Use the [401 stereo reconstruction](sound-rom.md#reconstructing-stereo-drum-401).
Capture note 51 on channel 10 with effects bypassed in program 86
on drum pad 11. The pad has tune +1 and decay 99. Use velocities
48, 80 and 112 with a 250 ms gate and 4,500 ms windows. The prior
13,781-frame record plays for approximately 487 ms at this tuning.
The right channel on the unit still has audible energy in the
1,700–1,750 ms block at velocity 112. The three strikes all fail
the block limit on the previous image.

The initial 52,332-frame trial without the late gain curve passes
at 48 and 80. At 112 it is 2.346 dB too loud on the right in the
1,750–1,800 ms block. After the curve all three pass. Preserve
the first 120 ms and require identical WAVs from the command-line
join and the separately prepared fit. Repeat the command-line
check on the earlier mono 353 splice as well.

Use the same 44,100 Hz comparison and thresholds as for 353.
For the 205 QX targets, replay the archived hardware sequences from
the 431/432 gain checks, including the two replacement sessions.
For the 18 QY targets, record the six relevant pad assignments
with a 250 ms gate and 2,400 ms windows. Check each recording
against its acquisition bank, hash, MIDI events and raw windows.
Require each program, layer, pad, note and velocity combination to
occur exactly once in the affected set. Keep the hardware reference
hashes separate from all three fitted inputs.

At velocity 127 the right channel of the unit still measures
−79.718 dBFS from 1,850 to 1,900 ms. Extend the stored record
from 52,332 to 54,468 frames and rerun with QY at 12,208 Hz.
The first five extra strikes at velocities 56, 72, 96, 120 and
127 with a 450 ms gate are now diagnostic. Four pass. The last
strike still misses the 1 dB limit on the left at 1,100–1,150 ms.
Hardware measures −81.501 dBFS and the firmware render reaches
−79.972 dBFS. Keep this block in the score because one signal
exceeds −80 dBFS. All 18 extra QX and QY strikes at velocities
64, 104 and 124 pass.

Freeze the 54,468-frame version. Repeat drum 401 at velocities
60, 88, 104, 124, 126 and 127 with a 650 ms gate. Also record
percussion pad 2 in program 29 at velocities 72, 100 and 120
with a 350 ms gate. The OCTA-CAPTURE recordings use inputs 5/6
at 44,100 Hz with a 512-frame buffer. Both sessions report zero
XRuns, dropped MIDI events, clips and unfinished tails.

Seven of the nine independent strikes pass. All three percussion
strikes pass, as do the drum strikes through velocity 124. At 126
the left channel differs by 1.1120 dB at 1,000 ms. At 127 it
differs by 1.5581 dB at 1,100 ms, reproducing the earlier miss
with a different gate. The corresponding right channel differences
are 0.2093 and 0.1881 dB. The early cutoff has been removed.
The high-velocity stereo balance near the noise floor remains open.

All 226 affected standard strikes pass. Maximum absolute note,
block and octave differences are 0.1247, 0.7008 and 0.1650 dB
rounded up. Replaying all eleven sequences with firmware 1.02
changes only the three strikes in programs 01, 29 and 86. The
program 86 block error drops to 0.315 dB. The single-strike
comparison now passes 99/100. Program 36 percussion pad 6 at
velocity 64 still differs by 4.5331 dB in the second octave-band
comparison. This test bypasses effects and covers one strike per
program. Full kit and live qualification remain pending.

## Percussion 550 after the attack

Measure program 36 percussion pad 6 (note 75, channel 10) with
effects bypassed. Re-score the original 12-strike sequence with
`pad_strike_errors`. The dominant frequencies, octave differences,
note and block scores are unchanged for all twelve. In the second
60 ms window at velocity 64 the hardware and rendered levels are

| Channel | Hardware RMS (dBFS) | Firmware RMS (dBFS) | Hardware 16 kHz band (dBFS) | Firmware 16 kHz band (dBFS) |
|---|---:|---:|---:|---:|
| Left | −96.142 | −98.070 | −99.809 | −104.342 |
| Right | −96.344 | −98.599 | −99.810 | −104.309 |

The RMS measurement uses the untapered window. For absolute band
power, sum squared FFT magnitudes in the selected hardware band
and divide by the FFT length times the sum of squared Hann weights.
Double paired bins only. Keep the original relative score including
its unweighted Nyquist bin for compatibility with prior reports.
The absolute levels help distinguish a spectral mismatch in the
attack from a difference in background noise.

Record velocities 48, 64, 80, 96, 112 and 127 twice, first with
250 ms gates and then 450 ms gates. Use 1,550 ms windows. On the
extended 401 image the first-window octave errors stay below
0.004 dB. In the second window the hardware 16 kHz band spans
−100.391 to −99.532 dBFS across both channels. The corresponding
firmware band rises from about −106.85 to −98.36 dBFS with velocity.
Only four of these twelve strikes pass both windows.

Capture all 51 standard selections of record Po across 17 programs
at velocities 48, 80 and 112 with a 250 ms gate and 1,350 ms
windows. Check each raw slice, hash and MIDI event against its
plan and require the exact set of 51 targets. The five sessions
including both velocity sweeps have 63 distinct usable recordings,
no clips, no unfinished tails, zero XRuns and no dropped MIDI events
at 44,100 Hz and 512 frames. Restore the 64-frame setting afterward.

As a control, measure two consecutive 60 ms windows at each of
500, 700 and 900 ms relative to onset in every recording.
All 378 idle windows select 16 kHz in both channels. The idle band
spans −100.743 to −99.323 dBFS, encompassing the full range of
−100.637 to −99.417 dBFS observed at 60–120 ms on the standard
strikes. The recorded background is sufficient to explain that
band. These measurements cannot isolate the SR-18 output noise
from noise introduced by the recording chain.

Test a separate build by changing only the Po source selection
from [0, 4537) to [0, 1800) at 40,103 Hz and aligning the endpoints
to zero. Each channel retains the first 1,796 frames exactly.
With either image, all 51 standard strikes have absolute note,
audible block and first-window octave errors under 0.365, 0.365
and 0.368 dB respectively. In the second window the original
firmware render spans −116.156 to −92.408 dBFS in the measured
band. The shortened sample leaves that band below −173 dBFS.
The original passes 11/51 and the short trial passes 0/51.
Reject the trial. Keep the 99/100 single-strike result and the
independent spectral failures. Do not add noise to the samples
to match the analog capture background.

Re-score 45 archived, distinct effects-bypassed takes available
with both renders. Select two spectra within each measured audible
transient using `--audible-transients`. For each take the base
and short trial give the same audible-window band error, at most
0.370 dB. Both pass all three limits on these 45 takes. The fixed
windows still pass the band limit on ten base takes and zero
short-trial takes. The re-score preserves note level, tail level
and onset results. It covers the audible part of these dry strikes.

## High velocities on drum 401

Use the [independent decay gains](sound-rom.md#independent-decay-gains-for-drum-401).
Run the prior linked-gain commands again for mono 353 and stereo
401 and require both WAV files to match the preceding fits byte for
byte. Run firmware 1.02 with the revised bank against the archived
program 86 drum pad 11 captures. Check note 51 at 44,100 Hz with
effects bypassed. Treat the 250, 450 and 650 ms gates as diagnostic
after using the earlier results to adjust the left channel.

| Gate (ms) | Velocities | Passes | Maximum audible block error (dB) |
|---|---|---:|---:|
| 250 | 48, 80, 112 | 3/3 | 0.3415 |
| 450 | 56, 72, 96, 120, 127 | 5/5 | 0.8369 |
| 650 | 60, 88, 104, 124, 126, 127 | 6/6 | 0.8182 |

Block errors are rounded up. At the 650 ms gate, the maximum
error at velocity 126 falls from 1.1120 to 0.7050 dB and the error
at 127 falls from 1.5581 to 0.8182 dB. Both maxima now occur
1,750 ms after onset.

Freeze the revised image before collecting nine strikes at velocities
52, 68, 84, 100, 116, 122, 125, 126 and 127 with an 850 ms gate and
4,100 ms windows. Use OCTA-CAPTURE inputs 5/6 at sensitivity 28
and a 512-frame buffer. Discard the first run after one XRun.
The repeat has zero XRuns and zero dropped MIDI events. All nine
attacks and tails are complete and free of clipping. Restore the
64-frame buffer before offline evaluation.

Verify each raw recording slice, its MIDI events, its program and
pad assignment and the acquisition image hash. Require distinct
reference hashes across the four sessions and keep the dry source
hashes separate. All nine new strikes pass with maximum absolute
note, audible block and dominant octave differences below 0.121,
0.804 and 0.168 dB. The 23 diagnostic and independent strikes
together have raw emulator-minus-hardware offsets from −34.0533
to −33.0088 ms. The new group alone spans 0.4805 ms. These are
uncalibrated observations. Neither this span nor the offline audio
results establish the live latency or relative timing criteria.

Replay all eleven single-strike sequences with the updated image.
Ten rendered WAVs are byte-identical to the previous run. Only
the sequence containing program 86 changes. All 100 reference
hashes and multisample assignments match. The result remains
99/100 with program 36 outside the second-window octave limit.

## Replaying all 64 JACK offsets

Use a dedicated JACK server at 44,100 Hz and 64 frames with the
emulator as its only MIDI receiver. The probe sends temporary pad
and effect edits to `sr18-emu:midi_in`. Start a fresh emulator
without a flash output file. Leave physical MIDI ports disconnected
from the probe. Set `FIRMWARE`, `ROM` and `CACHE` to the local
firmware, ordinary sound image and writable AOT cache. Run from
the project root. Use a new private directory for each trial.

```sh
cmake --build build/release --target sr18-emu sr18-jack-probe sr18-jack-reference
dir=$(mktemp -d build/local/offsets.XXXXXX)
build/release/sr18-jack-probe --rehearsal > "$dir/rehearsal.txt"
build/release/sr18-emu --firmware "$FIRMWARE" --sound-rom "$ROM" \
    --aot-cache "$CACHE" --jack --jack-prepare "$dir/rehearsal.txt" \
    2> "$dir/emulator.log" &
pid=$!
```

Wait for the emulator to report `JACK live at 44100 Hz / 64 frames`.
Then run the following in the same shell.

```sh
build/release/sr18-jack-probe "$dir/capture.bin" > "$dir/events.tsv"
kill -TERM "$pid"
wait "$pid"
python3 tools/jack_offsets.py "$dir"
first=$(sed -n 's/^JACK first frame: \([0-9]*\);.*/\1/p' "$dir/emulator.log")
build/release/sr18-jack-reference "$FIRMWARE" "$ROM" "$CACHE" \
    "$first" "$dir/events.tsv" "$dir/capture.bin"
```

The emulator can exit with an error on a timing failure. Preserve
that exit status and evaluate both reports even after a failed run.
The probe uses separate source and sink clients to avoid a feedback
edge. It schedules 64 note pairs on channel 10 at velocity 100,
spaced 22,017 frames apart with a 17,200-frame gate. Each strike
advances one sample within its JACK period. The four preceding
messages enable reception and configure drum pad 1 for sound 10
with effects bypassed. Capture 23,000 periods of stereo float PCM.
Each little-endian record starts with the 32-bit JACK frame number
and contains 64 interleaved left/right pairs. Each event row stores
the absolute frame, offset in the period and first MIDI byte.

The Python check requires the scheduled events and callback clocks
to agree across 32-bit wrap. Measure the first sample reaching
−80 dBFS on either channel in the first 100 ms, requiring 220 quiet
frames before Note On. An interrupted capture still reports onsets
from windows with contiguous, unrepeated audio. Missing, ambiguous
and already-active strikes leave p99 undefined. A complete run needs
all 23,000 periods and zero XRuns, missing periods, dropped events
and on-demand preparations. Measure graph latency separately from
physical converter latency.

The reference executable reboots the original firmware and submits
the recorded messages at the emulated UART byte times. Use the
live resampler at each 64-frame deadline and retain the last stereo
frame at activation. Model one period of output buffering. Compare
all captured float bits at their JACK timestamps, including silence.
There is no gain fit or offset search. Both checks are required.
A sparse offset sweep leaves dense-load qualification open.

### Firmware 1.02 offset sweep with the revised 401 bank

Use the ordinary `ae298fdc` sound image. Compare Blackfin
`86292a6` and [the inline primary span](https://github.com/Weichwolf/blackfin/pull/233).
Run an isolated synchronous dummy JACK server on CPU 2 with a
1,451 µs wait, the emulator on CPU 1 and the probe on CPU 6.
JACK ran without real-time scheduling and reported memory locking
failures. Use warm caches and the two-note rehearsal. The original
and revised builds preloaded 2,871 and 351 additional blocks
respectively. Both reported zero preparation periods during playback.
The first exploratory run overlapped compilation and had 171 XRuns.
Exclude it from the following pair, recorded without build jobs.

| Core | Render p99 (µs) | XRuns | Missing periods | Peak backlog | Differing captured periods |
|---|---:|---:|---:|---:|---:|
| Original | 2065 | 98 | 16665 | 1278 | 13940 |
| Revised | 2002 | 70 | 16807 | 938 | 14112 |

Each session received 132 MIDI events with zero drops. Neither the
sender nor the recorder had timestamp gaps. Both detected offsets
0–18 only, so no 64-note onset p99 is available. The first unequal
period is 3,584 frames after the first Note On in the original run
and 1,728 frames after it in the revised run. Every unequal period
contains only zeros on the JACK side. All 5,287 nonzero original
blocks and 5,114 nonzero revised blocks match the offline reference
bit for bit. The last nonzero block starts before Note On number
20 in both sessions. Missing periods include intervals of expected
silence and cover the entire emulator session. Differences count
only the probe's captured interval. The timing results fail LIVE.

### Diagnosing sustained playback

Append `--profile NEW_DIRECTORY` to the offline reference command above
to save the replay even if captured periods differ. Keep the directory
under `build/local/`. The first row of `periods.tsv` samples the end of
boot. Subsequent rows report the end frame, host render nanoseconds,
cumulative guest cycles and instructions, PC, IMASK, ILAT, IPEND and
cumulative cache loads and compilations every 64 frames. The raw
`reference.f32` contains interleaved native float stereo starting at
the emulator origin, including the initial silent period. Compare
columns 1 and 3–8 and the entire audio file across core revisions.
Wall time and cache activity can differ between identical executions.

Replay the revised session above with origin 195840. The first period
ending with IVG6 latched ends at frame 430208, about 9.76 seconds
after activation, at guest cycle 4,702,113,385. IMASK is 0xff9f.
The timer request stays masked and latched for all 16,346 remaining
observations including that one. The old dispatcher repeatedly tested
delivery and skipped grouped execution despite the mask.

Compare Blackfin `0250e8e` with the masked interrupt change from
[issue 234](https://github.com/Weichwolf/blackfin/issues/234).
All 23,068 observations agree on the six guest fields above.
The 1,476,288 stereo frames match byte for byte, SHA-256
`ce4d0baa7212bf16fda5ef9cc5d4506e7b6b442ba6cf6e91bbf939e2a5d1da9d`.
Both replays therefore still differ from the original live capture
in the same 14,112 silent periods.

In a separate instrumented replay with warm caches on CPU 1, group
100 periods per hardware counter sample. Omit the group containing
the first observed masked timer request and the next group. Median
retired host instructions per group changed from 1.044 to 1.052
billion before the transition (67 groups) and from 1.431 to 1.052
billion afterwards (161 groups). The latter is a 26.5% reduction.
Other jobs ran during the revised replay, so use a separate live run
for wall time.

Repeat the isolated dummy JACK sweep with
[Blackfin PR 235](https://github.com/Weichwolf/blackfin/pull/235)
and the same firmware, sound image, 44,100 Hz rate, 64-frame period
and rehearsal. This run preloaded 115 additional blocks. JACK again
reported a memory locking failure. All 132 events arrived in order
with no drops, timestamp gaps or schedule errors. The probe detected
64 of 64 onsets, up from 19. MIDI-to-audio p99 was 21.668 ms. Render
p99 was 1,688 µs with 535 over-budget renders, zero preparation periods,
peak backlog 13, 70 XRuns and 1,189 missing periods across the session.

Replay at origin 236672. The first unequal period starts at JACK
frame 262656. All 978 differences in the 23,000 captured periods
were silent on the JACK side. There were no clock discontinuities.
The smaller backlog restores onset coverage in this run. The latency,
continuity and bitwise comparison still fail LIVE. This test uses
software ports only and leaves physical converter timing open.

#### Separating missing attacks from firmware response

For the same session, run the reference with `--profile "$dir/profile"`.
Then run the following command with NumPy available.

```sh
python3 tools/jack_offsets.py "$dir" --reference "$dir/profile/reference.f32"
```

The reference starts at emulator activation, which can precede the
capture. Compare the exact stereo bits at each captured timestamp and
apply the same silence and onset tests to both signals. Positive
`live_minus_reference_frames` means the live onset was later. A null
entry means one or both onsets could not be measured. Report a silent
onset loss only when the period containing the reference attack was
captured, was all zero and differed from the reference. A timestamp
gap alone is insufficient. A supplied reference with any mismatch
fails the probe, even when the onsets agree.

At origin 236672 the uninterrupted reference has 64 measurable
onsets at 202–211 frames including the one-period output buffer.
Its p99 is 4.7703 ms. Of the 64 live onsets, 57 match exactly.
All seven late onsets coincide with a silent period at the expected
attack. The following delays are relative to the reference.

| MIDI offset (frames) | 3 | 19 | 21 | 28 | 36 | 38 | 48 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Additional frames | 428 | 219 | 283 | 22 | 14 | 1293 | 324 |

The worst loss delays detection by 29.32 ms. Retain every offset
in the live p99. The reference timing alone cannot qualify LIVE.

#### Exact-entry table collisions

Profile the replay at origin 236672 on `45a2b2c` and Blackfin
`4e4766d`. A 997 Hz user-cycle sample of the entire reference
process attributes 17.94% to the core execution loop and 9.28% to
the native lookup callback. A separate instrumented build records
each lookup PC from guest cycle 800,000,000 through frame 44,160.
Count an exact hit only when the slot has the requested address
and a current bank version. There are 14,562,952 lookups to 1,636
addresses and 375,528 misses. Two addresses in slot 272 account for
179,911 and 179,908 of those misses.

Simulate a cold direct-mapped table with one tag update per lookup.
This omits bank changes and includes interior PCs, so the results
measure index conflicts and compulsory misses only. The original
1,024 slots miss 376,029 times. Using 8,192 slots reduces this to
7,629. Keeping 1,024 slots and XORing the halfword address with
the byte address shifted right by 12 reduces it to 13,667.

Compare those layouts on CPU 1 over the first 1,400 periods after
boot. Use the same warm cache and count retired user instructions
and cycles only during playback. Run A B C C B A B A C C A B.
All twelve runs retire 415,762,713 guest instructions and match
the uninterrupted stereo reference byte for byte over 89,600 frames.

| Table | Median host instructions (billions) | Median host cycles (billions) | Median wall time (ms) |
|---|---:|---:|---:|
| A, 1,024 slots | 15.0526 | 5.898 | 1604.19 |
| B, 8,192 slots | 15.0146 | 5.829 | 1584.00 |
| C, 1,024 slots with XOR | 15.1331 | 5.836 | 1583.84 |

Choose B. The two alternative timings overlap, but B saves 38 million
host instructions per run compared with A. It adds 56 KiB per
application on a 64-bit host. Even eliminating most conflicts changes
the median runtime by only about 1.3% for this sequence.

Repeat the full reference replay with B at origin 236672. All 23,074
guest observations agree with A in columns 1 and 3–8. All 1,476,672
stereo frames are identical, SHA-256
`5614213cbe8261ef54e35a1c1b63f06835fd886899c6c6384dfc87d86b86c50a`.

Repeat the isolated JACK sweep with B at 44,100 Hz and 64 frames.
The session at origin 192576 preloaded 210 additional blocks.
The non-real-time server again reported a memory locking failure.
All 132 MIDI events arrived without drops or timing errors. All
64 attacks were detected. Render p99 was 1,643 µs with 512 periods
over budget, peak backlog nine, no on-demand preparation, 50 XRuns
and 939 missing audio periods. At capture time 770 of 23,000 periods
differed from the corresponding offline replay. All were silent on
the live side, with the first difference at JACK frame 219456.
There were no clock gaps.

Live MIDI-to-audio p99 was 5.456 ms. The reference for this start
phase also misses the limit at 5.070 ms. Offset 14 took 245 frames
in both paths. Offset 18 took 209 frames offline and 238 live after
a silent attack period. All other delays matched. Fixing the missed
periods alone would leave this schedule outside the 5 ms requirement.
The MIDI schedule relative to activation differs from the previous
sweep, so the change in live p99 cannot be attributed to B alone.

### JACK input timing through the firmware

Use the two offset sweeps with origins 192576 and 236672. Keep
firmware 1.02, the revised 401 bank, 44,100 Hz, the initial silent
period and the MIDI event timestamps fixed. Trace the following
points in a private build of the reference program.

1. Record guest cycles and data for each firmware read of the UART
   receive register after boot. For this isolated stimulus the
   velocity byte 100 completes each Note On.
2. Record the next external sound ROM read from memory DMA. Use
   this as a marker only for isolated strikes with no active voices.
3. Record the first DMA2 audio word reaching −80 dBFS and the first
   SPORT0 primary word reaching the same threshold. Use signed 32-bit
   amplitude relative to 2³¹. Use the scheduled transmission cycle
   for SPORT0 and the pump clock for the DMA read.
4. Locate the first threshold crossing in the stereo reference at the
   JACK rate. Compare the complete PCM files against ordinary builds
   to check that tracing did not affect playback.

On the default DIN schedule at origin 192576, offset 14 takes 245
frames. The firmware reads the velocity 92 cycles after it arrives.
It takes 392,903 cycles to the next external sample read compared
with a median of 48,369 cycles for all 64 strikes. From there the
first active DMA2 word takes 924,533 cycles, identical to the median.
SPORT0 follows 27,648 cycles later. The PCM onset follows by 3.47
frames plus the 64-frame output period. At origin 236672 the same
offset takes 202 frames, with 9,101 cycles from the velocity read to
the external read. The unusually long interval precedes sample
fetching. These observations do not identify the firmware routine
responsible for the wait.

For the optional virtual transport, add `--jack-packets` to the live
command and put the same flag immediately after the capture filename
in the reference command. Leave the probe and its event list unchanged.

```sh
build/release/sr18-jack-reference "$FIRMWARE" "$ROM" "$CACHE" "$first" \
    "$dir/events.tsv" "$dir/capture.bin" --jack-packets --profile "$dir/profile"
python3 tools/jack_offsets.py "$dir" --reference "$dir/profile/reference.f32"
```

Compare the two saved input schedules offline before acquiring fresh
live captures. In each instrumented replay, all 492 UART reads match
the corresponding default input byte sequence. The short spacing only
applies inside complete channel messages. Verify each implementation
against its own instrumented version, since changing the receive cycles
can change the PCM. Both packet replays reproduce the profiled stereo
samples and CPU observations exactly.

| Origin | DIN reference p99 (ms) | Packet reference p99 (ms) | Packet range (frames) | Offset 14 (frames) |
|---:|---:|---:|---:|---:|
| 192576 | 5.070 | 4.286 | 181–189 | 188 |
| 236672 | 4.770 | 4.286 | 181–189 | 186 |

These values describe uninterrupted offline rendering. Keep the DIN
comparison for hardware checks. Report live timing separately and
reject any UART byte loss even when JACK reports no dropped events.

Repeat the sweep twice with fresh JACK captures, `--jack-packets`,
the same dummy server settings and the two-note rehearsal. Both
sessions received 132 events with zero host or UART losses, zero
preparation periods, no schedule errors and no clock gaps. Neither
server had real-time scheduling or successful memory locking.

| Origin | Attacks | Live p99 (ms) | Render p99 (µs) | XRuns | Missing periods | Peak backlog |
|---:|---:|---:|---:|---:|---:|---:|
| 194944 | 63/64 | unavailable | 1780 | 64 | 1293 | 52 |
| 192128 | 64/64 | 4.755 | 1678 | 80 | 1214 | 6 |

Both corresponding reference runs measure 4.286 ms p99. The first
live capture has 1,188 unequal periods out of 23,000, including
twelve silent attack periods. Offset 34 has no measurable attack.
The second has 1,062 unequal periods, including the attacks at
offsets 40, 50 and 63. Every unequal period in either capture is
silent on the JACK side. The second latency result meets the
numerical limit in isolation. Both sessions fail LIVE.

#### Bass programs 02 and 19 at keys 43, 52 and 60

Test [the shared roots](sound-rom.md#shared-bass-roots-for-programs-02-and-19)
against fresh hardware takes on MIDI channel 1 with effects bypassed.
Use velocities 48, 80 and 112, a 2,150 ms gate and a 3,500 ms window.
Discard the first program 19 pass after one XRun. Both retained
passes have nine usable notes, no XRuns, no MIDI loss, no clipping
and complete tails. Capture at 44,100 Hz with 512 frames on
OCTA-CAPTURE inputs 5 and 6 at gain 28. Restore 64 frames afterward.
Replay through firmware 1.02 and apply the existing inverted +12 dB
board calibration. Compare both banks against the same program 02
take. Values are worst absolute errors across the three velocities.

| Bank | Program | Key | Note RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) |
|---|---:|---:|---:|---:|---:|---:|---:|
| ae298fdc | 02 | 43 | 0.0078 | 0.0435 | 0.2310 | 0.0124 | 0.0798 |
| f0a2f4f4 | 02 | 43 | 0.0078 | 0.0445 | 0.2217 | 0.0125 | 0.0794 |
| ae298fdc | 02 | 52 | 0.0194 | 0.1428 | 0.1290 | 0.0272 | 0.0129 |
| f0a2f4f4 | 02 | 52 | 0.0194 | 0.1437 | 0.1130 | 0.0274 | 0.0129 |
| both | 02 | 60 | 0.1109 | 0.1669 | 0.5453 | 0.1686 | 0.1956 |

With decay and release both zero, program 19 starts 11.47–11.57 dB
too quietly on the left channel across all nine notes, including
the unchanged key 60. Whole-note errors reach 7.173 dB. Reject
that envelope even though the dry indexed attacks match.

Change only the bass pad of program 19 to decay 64 and release 27.
Treat the same take as diagnostic after this adjustment. The revised
image is `89fb276823176c1b6063eac98bca57471013bdfbab2bd9a5b911a601f2dd88a2`.

| Key | Note RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) |
|---:|---:|---:|---:|---:|---:|
| 43 | 0.8411 | 6.2385 | 9.1671 | 0.1605 | 1199.6551 |
| 52 | 1.4170 | 10.4869 | 11.8970 | 0.2780 | 1199.9851 |
| 60 | 0.0576 | 0.0870 | 10.3143 | 0.0530 | 0.0213 |

The initial levels recover. The sustained spectra diverge.
At key 43 and velocity 112 the dominant hardware peak switches
from 49.09 to 98.05 Hz in the window starting at 800 ms while
the render stays near 49 Hz. The peak later returns to 49 Hz
on hardware. The octave difference describes a change of dominant
partial and does not justify transposing the entire sample.

Reject both candidates. Keep `ae298fdc` and its 105 missing bass
layers. Compare the full held waveforms of indices 590 and 603
before choosing new loop regions or allocating separate records.

#### Two simultaneous layers for program 19

Use [detuned pairs](sound-rom.md#detuned-bass-pairs-for-program-19)
instead of the louder single layer. Replay the previous 2,150 ms
gate recordings through firmware 1.02. Treat them as development
data. Keep the same calibration and the same two 60 ms attack
windows. Values below are worst absolute errors over both channels
where applicable and all velocities tested at each key.

| Image | Key | Note RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) |
|---|---:|---:|---:|---:|---:|---:|
| ±8 cents, original rates | 43 | 0.1880 | 0.2771 | 0.1796 | 0.1892 | 0.1100 |
| ±8 cents, original rates | 52 | 0.2129 | 1.7020 | 1.9482 | 0.1912 | 1200.2529 |
| 355a7cee | 52 | 0.1744 | 0.4107 | 0.3487 | 0.1757 | 0.0409 |
| 355a7cee | 60 | 0.0560 | 0.0870 | 0.3031 | 0.0530 | 0.0213 |
| 6ca7da7f, fresh | 43 | 0.1887 | 0.2838 | 0.1383 | 0.1913 | 0.1265 |
| 6ca7da7f, fresh | 52 | 0.1742 | 0.3897 | 0.5045 | 0.1774 | 0.0475 |

At key 52, the uncorrected upper step of 19372 moves the beat
minima enough to change the dominant partial. Raising this to
19378 restores the measured trajectory. Key 43 retains the first
pair. The complete nine-note program 02 render from `355a7cee`
has the same WAV SHA-256 as the original `ae298fdc` render,
`589759d7aefe90227e2e6de1d09b7c1ca1431b53a17d816e7514760f10cfc28d`.

For the fresh check freeze the velocity range image before capture.
Play keys 43 and 52 at velocities 48, 64, 80, 96 and 112, including
the two intermediate velocities absent from the fit. Use a 1,750 ms
gate and 3,200 ms window with effects bypassed. All ten captures
are usable with no clipping, truncated tails, XRuns or lost MIDI
events. All ten meet the listed audio limits. Record and restore
the same JACK and preamp settings as the preceding check.

Timing remains open. The sustained −6 dB release crossing differs
by 3.913 ms at key 52, velocity 80 in the fresh check. The other
nine differences are below 0.26 ms. The unchanged key 60 source
also shows up to 6.812 ms difference on the development take.
Keep these exceptions visible when qualifying gate timing.

Use `6ca7da7f` as the next local reconstruction baseline. Replaying
the nine development notes of program 19 with that image gives
the same WAV as `355a7cee`, SHA-256
`983c5f4c9d943e1a86cd36b156fd08bbbf215a9abe0a2cba34964d8729486ed1`.

#### Doubled voices in programs 19 and 28

Use the [harmonic measurements](sound-rom.md#measuring-doubled-voices-across-harmonics)
to test two simultaneous layers at upper key 60 in program 19 and
all three keys in program 28. Keep the preceding bypass and board
calibration. The first image `10a92a2c` retains the old B603N060
waveform. Fitting two playback steps around that single step gives
up to 1.443 cents error in program 19 at the first sustained peak
on a 1,750 ms gate. Use all five velocities 48, 64, 80, 96 and 112
as development data.

Reconstruct the single voice from the longer dry recording.
A 21,595 Hz fit with an 825-frame loop reduces the peak error to
0.948 cent. Jointly fitting the two detuned steps and the single
step at loop length 1,114 reduces it to 0.593 cent. The first
550 ms spectral window includes a beat minimum and remains more
sensitive than later windows. Search integer Q16 steps for a
slightly narrower pair at −7.940 and +7.865 cents, preserving the
measured single period. At loop length 934 the maximum drops to
0.095 cent. The 2,150 ms development gate also passes the spectral
limit at 0.103 cent. Its release crossing still differs by up to
7.120 ms on this key.

For program 28 use keys 43, 52 and 60, velocities 48, 80 and 112
and a 2,150 ms gate. At pad level 72, decay 64 and release 23 the
largest audible release error is 22.180 dB. At 71, 60 and 28 it
is 4.457 dB. At 70, 59 and 30 it is 0.979 dB but whole-note RMS
on key 60 misses by 0.579 dB. Reduce both layers of keys 52 and
60 from level 95 to 94. Keep 43 at 95 and match the initial loop
crossing to the wrap in each plane before the independent check.

Freeze `61723e8b` before taking new recordings. Use velocities
64 and 96 on all three keys at 1,950 ms for program 19 and
1,750 ms for program 28. In program 02 use key 60 at velocities
48, 80 and 112 with a 1,950 ms gate. Leave 1,500 ms after Note
Off. All 15 hardware notes are usable at 44,100 Hz, 512 frames,
gain 28 on inputs 5 and 6, without XRuns or MIDI loss. Restore
64 frames and the original routes. Maximum absolute errors follow.

| Program | Key | Note RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) | −6 dB crossing (ms) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 02 | 60 | 0.1358 | 0.1418 | 0.4592 | 0.1409 | 0.0062 | 0.1970 |
| 19 | 43 | 0.1864 | 0.2703 | 0.1297 | 0.1893 | 0.0542 | 0.5618 |
| 19 | 52 | 0.1715 | 0.3852 | 0.1767 | 0.1745 | 0.0226 | 0.0495 |
| 19 | 60 | 0.0575 | 0.2513 | 0.9053 | 0.0560 | 0.0931 | 3.9374 |
| 28 | 43 | 0.2005 | 0.2189 | 0.8007 | 0.2537 | 0.0561 | 0.3221 |
| 28 | 52 | 0.0616 | 0.3811 | 0.3924 | 0.2320 | 0.0173 | 8.2223 |
| 28 | 60 | 0.2196 | 0.4331 | 0.7075 | 0.1180 | 0.0985 | 2.9603 |

The 15 notes meet the measured audio limits. Timing remains open.
The −6 dB crossing is an envelope diagnostic. It can move with
the beat phase. It does not establish the MIDI gate time. On the
2,150 ms development gate for program 28 key 60 neither signal
has a sustained crossing within the search interval.

For a digital regression check replay programs 01, 06 and 08
on `6ca7da7f` and `61723e8b`. Use gates of 600 ms in 1,350 ms
windows on keys 43, 52 and 60 at velocities 48, 80 and 112.
The 24 sounding notes differ by at most 0.00004 dB in note RMS
and less than 0.001 dB over audible 50 ms windows. Program 06 at
velocity 112 remains silent on both banks for all three keys.
Exclude those from the level comparison. These short controls
do not exercise every loop. In particular the loop at key 43
starts after the gate. Use the longer program 28 captures above
for evidence on the shared sustained waveform.

#### Bass velocity switch and filter in program 06

Use the [joint loop fit](sound-rom.md#joint-loop-fitting-for-high-velocity-bass-voices)
to investigate the three missing velocity-112 strikes at index 619.
Probe dry bass indices 619 and 596 at keys 43, 52 and 60 and
velocities 80, 96, 110, 111, 112 and 127. Use a 450 ms gate and
1,100 ms window. Test the 110/111 switch with
`bass_velocity.screen_transition` and anchors 80 and 112. At
index 619 keys 52 and 60 pass, with minimum correlations above
0.99992. Key 43 matches the expected anchor on each side, but
the opposite comparisons reach the ±264-frame alignment limit.
Retain this ambiguity. The alternate 96/127 anchors do not
resolve it either.

Set up an independent hardware check of bass pad property 46.
Use program 06 at key 60 and program 23 at key 52. In each sweep
the first note uses factory controls with effects bypassed. Send
only the bass pad selection and filter code before each subsequent
note. Use the following commands with distinct local directories.
After recording, run the same command with `compare` replacing
`plan` to verify the event sequence and score the first ten 50 ms
windows. The MIDI gate is 600 ms on channel 1.

```sh
python3 tools/pad_filter.py plan "$coarse" 6 1 20 25 30 35 40 45 50 55 60 70 80 90 99 \
  --layer bass --bass-note 60 --velocity 112 --window-ms 1400
python3 tools/pad_filter.py plan "$fine" 6 1 27 28 29 30 31 \
  --layer bass --bass-note 60 --velocity 112 --window-ms 1700
```

Repeat with program 23 and `--bass-note 52`. On both programs
the nearest coarse setting is 30. The RMS differences are 0.116
and 0.068 dB respectively.

Only 29 matches in the fine sweep, with RMS differences of
0.00173 and 0.00116 dB. The next closest tested setting is 30
on both. This identifies the effective response at velocity 112.
The depth of any velocity modulation needs separate evidence.

In program 06, starting with pad level 72, decay 64, release 23
and filter 99 gives the wrong dominant partial at all three high
velocity strikes. At key 60 the earliest sustained peak is
523.97 Hz against 130.79 Hz on hardware. In later windows both
signals have dominant peaks near 131 Hz. Set decay to 59 and
filter to 29, retaining level 72 and release 23. Keep the
original 2,150 ms gate and repeat all nine measurements with
2,400 ms after Note Off. Exclude the previous set with 1,500 ms
after Note Off from qualification. Its key 52, velocity 48
capture exceeded the activity threshold near the end.

#### Comparing the two new sources in programs 06 and 23

At keys 43 and 52 of program 23, the equal-level pairs reproduce
the attack but miss the dominant partial by more than an octave in
some sustain windows. A least-squares comparison with two pitch
shifted versions of the single indexed voice suggests unequal
amplitudes near 0.8 and 1.2. The firmware level table is nonlinear.
The initial combination of single level 94 and doubled levels 89
and 99 gives more than 1 dB whole-note error on both keys. Use
98 and 93/99 in image `1696aa58`.

Compare against hardware with effects bypassed, OCTA-CAPTURE
inputs 5/6 at gain 28, 44,100 Hz and 512 frames. Restore 64 frames
after recording. Use the earlier inverted +12 dB calibration.
For program 06 compare the nine repeated notes at velocities
48, 80 and 112. On the same keys use a 1,750 ms gate at 111
and 127. For program 23 use a 2,150 ms gate at 111, 112 and
127 for keys 43 and 52, plus 48, 80, 110, 111 and 112 on key
60 to check existing layers. The separate 1,750 ms captures
at 116 and 124 test the newly assigned keys of both programs.
These ten intermediate strikes were recorded after freezing
the image. Values are worst absolute errors across each group.

| Program | Velocities | Notes | RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) | −6 dB crossing (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 06 | 48, 80, 112 | 9 | 0.1423 | 0.1653 | 0.8735 | 0.1507 | 0.0321 | 6.9567 |
| 06 | 111, 127 | 6 | 0.1422 | 0.1610 | 0.5281 | 0.1509 | 0.0185 | 5.0932 |
| 23 | 111, 112, 127 | 6 | 0.1211 | 0.2726 | 0.6017 | 0.1578 | 0.1523 | 1.6130 |
| 23 | 48, 80, 110, 111, 112 | 5 | 0.0170 | 0.0698 | 0.4127 | 0.0129 | 0.0195 | 4.0960 |
| 06 | 116, 124 | 6 | 0.1428 | 0.1643 | 0.6231 | 0.1510 | 0.0103 | 5.6917 |
| 23 | 116, 124 | 4 | 0.1222 | 0.2218 | 0.8195 | 0.1570 | 0.0943 | 13.1812 |

All 36 retained strikes meet the measured audio limits. All
hardware takes in the table are complete with zero XRuns and no
MIDI loss at 512 frames. Restore 64 frames after capture.
Keep timing open. The largest sustained release crossing offset
is on program 23 at key 43. This measures the envelope and does
not establish the timing of the Note Off event.

#### Shared bass voices in programs 18, 23 and 28

Replay the [shared bank candidate](sound-rom.md#shared-detuning-in-programs-18-23-and-28)
through firmware 1.02 with effects bypassed. Use OCTA-CAPTURE
inputs 5/6 at gain 28, 44,100 Hz and 512 frames. Restore 64 frames
after capture. Use keys 43, 52 and 60. The three-velocity groups
have a 2,150 ms gate. For programs 18 and 23 use those groups
to select levels and release. At key 43 the initial program 18
release of 24 misses by 4.0986 dB. Release 23 alone reduces the
error to 1.0864 dB. Reduce both voice levels by one at key 43
for each program. Freeze the bank before recording velocities 64
and 96 with a 1,750 ms gate. Reuse the earlier program 28 takes
for regression. Check every reference hash against the extracted
manifest and exclude sample fitting inputs. Report absolute maxima.

| Program | Velocities | Notes | RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) | −6 dB crossing (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 18 | 48, 80, 112 | 9 | 0.2163 | 0.3746 | 0.8611 | 0.2029 | 0.4358 | 5.9839 |
| 18 | 64, 96 | 6 | 0.2121 | 0.3684 | 1.0485 | 0.2032 | 0.3931 | 18.7822 |
| 23 | 48, 80, 110 | 9 | 0.2687 | 0.5553 | 0.7942 | 0.2563 | 0.1564 | 6.2858 |
| 23 | 64, 96 | 6 | 0.2648 | 0.5553 | 0.7701 | 0.2564 | 0.5686 | 3.9261 |
| 28 | 48, 80, 112 | 9 | 0.2196 | 0.4318 | 0.7440 | 0.2519 | 0.0512 | 10.8852 |
| 28 | 64, 96 | 6 | 0.2196 | 0.4331 | 0.8127 | 0.2517 | 0.0985 | 8.0313 |

All 45 hardware references have complete tails, zero XRuns and
zero dropped MIDI events. Keep the candidate provisional. Four
of the twelve new holdout notes miss an audio limit at key 52.
Program 18 release errors are 1.0485 and 1.0129 dB. Program 23
partial errors at frame 52,920 are 0.5686 and 0.5668 cent.
Timing remains open. Crossing maxima cover 40 measurable pairs.
Two program 23 and three program 28 pairs lack a crossing.

Replay the nine program 06 control notes against the previous
bank. The audio limits still pass. The rendered stereo WAVs
differ in 12,519 channel samples between 34.9286 and 35.6682 s,
with a peak difference of 54 signed 24-bit units. Digital
equivalence for this control remains unresolved.

#### Velocity boundaries and lower layers in programs 07 and 10

Use the [lower velocity bank](sound-rom.md#lower-velocity-sources-for-bass-programs-07-and-10)
with firmware 1.02 and effects bypassed. Compare program 07 at
keys 43 and 52 with a 1,550 ms gate and program 10 at keys 52
and 60 with a 1,900 ms gate. Use the first 20 notes to check
the boundaries and correct the two one-shots. Freeze image
`217cf71a` before acquiring velocities 64 and 96 with 2,100 ms
and 2,600 ms gates respectively. Keep the following 2,300 ms
for release. Use gain 28 on OCTA-CAPTURE inputs 5/6 at 44,100 Hz.

| Program | Velocities | Notes | RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) | −6 dB crossing (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 07 | 48, 75 | 4 | 0.0072 | 0.4257 | — | 0.0890 | — | — |
| 07 | 76, 80, 112 | 6 | 0.2536 | 0.2961 | 0.8923 | 0.2386 | 0.0101 | 2.3871 |
| 10 | 48, 80, 110 | 6 | 0.1762 | 0.1847 | 0.4749 | 0.1840 | 0.0110 | 1.6114 |
| 10 | 111, 112 | 4 | 0.1668 | 0.3063 | 0.6868 | 0.1736 | 0.4607 | 0.6289 |
| 07 | 64 | 2 | 0.0057 | 0.4436 | — | 0.0905 | — | — |
| 07 | 96 | 2 | 0.2461 | 0.2948 | 0.6455 | 0.2381 | 0.0118 | 4.4338 |
| 10 | 64, 96 | 4 | 0.1761 | 0.1867 | 0.5254 | 0.1838 | 0.0131 | 0.3722 |

All 28 strikes meet the measurable audio limits, including the
eight independent strikes. For the six low program 07 one-shots,
the signal decays before Note Off. There is no measurable
sustained partial or release crossing. Keep timing open. The
largest crossing offset is 4.4338 ms at velocity 96 in program
07. The initial and revised program 10 renders of the ten
boundary and control strikes are byte-identical.

Check the reference WAV hashes against the four capture manifests.
All takes are usable with complete tails, no XRuns and no MIDI
loss at 512 frames. Restore 64 frames and verify all four JACK
routes and both preamps. Live performance at 64 frames remains
a separate test.

#### Programs 41 and 48 with shared bass roots

Replay firmware 1.02 using the [transposed bass bank](sound-rom.md#sustained-transposition-in-bass-programs-41-and-48).
Measure keys 43, 52 and 60 at velocities 48, 80 and 112 with a
2,150 ms gate and 2,300 ms after Note Off. Use the bypassed
factory programs and compare against the separate dry takes.
With decay 59 and release 18 on both pads (image `91412bb8`),
program 41 reaches 1.7128 dB held error and 7.6195 dB release
error. Program 48 reaches 0.9308 dB and 7.0949 dB respectively.

Sweep program 41 key 52 at velocity 80 with a 2,150 ms gate
and 2,800 ms spacing in the emulator. Send pad property codes
44 and 45 with paired values (56, 11) through (68, 23). At
release 20, the first three 50 ms release windows measure
−50.51, −61.86 and −73.08 dBFS. The corresponding hardware
levels are −50.0, −61.6 and −72.7 dBFS. Fit the held and
release portions separately. On image `8a440ce6` use decay
50 and release 20 for program 41 and decay 59 and release
15 for program 48. The maximum release errors decrease to
1.3226 and 2.0325 dB.

Run `pad_filter.py` on hardware at key 60 velocity 80 with
a 1,650 ms window, testing 20, 25, 29, 30, 35, 40, 45, 50,
60, 70, 80, 90 and 99. Program 41 matches the four tested
codes from 70 up. Program 48 also matches 60. Retain 99 on
both pads. A unique factory filter code remains unresolved.

Trim the quiet pre-roll at the two shared roots. Replay the
same 18 notes on image `4cf81c33`. Program 41 reaches 0.7589 dB
held error, 0.2644 dB release error and 0.2231 ms maximum
absolute difference in the sustained −6 dB crossing. Program 48
reaches 0.9160 dB release error and 0.3552 ms crossing difference.
All three key 43 attacks exceed 1 dB in the first 50 ms, with a
maximum of 1.0092 dB. Reduce the layer level by one on that key
only. Keep both original hardware reference sets.

Level 98 attenuates the first 60 ms by approximately 1.80 dB
relative to level 99. At key 43 program 48 this gives a maximum
1.5242 dB note RMS error and 2.3324 dB release error. Reject
image `a7adabba`. Restore 99 and lower B631N060 by 0.05 dB
before PCM16 rounding in the ROM builder. Freeze `ed418a51`.
Replay the original notes and record independent velocities
64 and 96 with a 2,750 ms gate and 2,300 ms release window.
Use OCTA-CAPTURE inputs 5/6 at gain 28, 44,100 Hz and 512 frames.
Compare maximum absolute errors over each group.

| Program | Velocities | Notes | RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) | −6 dB crossing (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 41 | 48, 80, 112 | 9 | 0.2360 | 0.7589 | 0.2644 | 0.0675 | 0.0368 | 0.2231 |
| 48 | 48, 80, 112 | 9 | 0.2319 | 0.9594 | 0.9683 | 0.1419 | 0.1019 | 0.3556 |
| 41 | 64, 96 | 6 | 0.2167 | 0.7574 | 0.3092 | 0.0670 | 0.0548 | 0.6262 |
| 48 | 64, 96 | 6 | 0.2296 | 0.9593 | 0.3646 | 0.1422 | 0.1343 | 0.5470 |

All 30 strikes meet the measured audio limits. Check 132
sustained partial windows. The largest absolute difference
in the sustained −6 dB release crossing is 0.6262 ms. This
is an envelope measurement. The full onset, gate and live
tests remain open. The program 41 nine-note WAV is unchanged
from `4cf81c33`.

The two initial 37 s offline renders stop after one silent
SPORT word of the last stereo pair. Extend the stop cycle
from 14,800,000,000 to 14,800,004,000. Both runs now end on
a complete pair at cycle 14,800,003,172 with zero clipping.
The calibrated comparison JSONs remain byte-identical.
Verify the capture, event, plan and WAV hashes, including
30 distinct factory references separate from the indexed
sources. All four factory takes are complete with no XRuns
or MIDI loss. Restore 64 frames, the four JACK routes and
the original preamp settings.

#### Bass programs 44 and 49

Use the [shared roots for 627 and 588](sound-rom.md#shared-loops-for-bass-programs-44-and-49).
Record bypassed factory programs 44 and 49 at keys 43, 52
and 60 with velocities 48, 80 and 112. Gate for 2,150 ms
and capture another 2,300 ms. Use 44,100 Hz, OCTA-CAPTURE
inputs 5/6 at gain 28 and JACK at 512 frames for recording.

On image `3e74de8c`, program 44 with decay 69 and release
20 reaches 2.6938 dB note RMS error. Program 49 with decay
59 and release 20 reaches 10.0624 dB release error. Sweep
key 52 at velocity 80 on firmware 1.02. Pair releases 14–24
with decays 64–74 for 44 and even decays 50–70 for 49.
Compare the held envelope and the first 150 ms after Note
Off separately. Use decay/release 74/20 for 44 and 69/17
for 49. Restore the 2.167 dB source gain on 627. The
resulting image `69866e9b` reduces the note RMS errors to
0.1093 and 0.2272 dB. The first 50 ms of the 44 bass at
key 43 still differ by up to 2.9391 dB.

At key 60 velocity 80 run `pad_filter.py` with a 1,650 ms
window and codes 20, 25, 29, 30, 35, 40, 45, 50, 60, 70, 80,
90 and 99. Keep filter 99 for 44. The five codes from 60
through 99 all match. Only 50 matches for 49 (0.00146 dB
RMS error). Test attack 1 on 44 in the emulator. This still
leaves 2.9450 dB held error. Verify the setting on the unit
by comparing the unmodified bass pad with property 43 codes
0 through 10. Use a separate capture directory for the sweep.

```sh
python3 tools/pad_filter.py plan "$OUT" 44 1 0 1 2 3 4 5 6 7 8 9 10 \
    --parameter attack --layer bass --bass-note 60 --velocity 80 --window-ms 1650
```

After capture and extraction repeat with `compare` in place of
`plan`. Code 0 alone matches, with correlation 0.999996 and
0.000925 dB RMS error. Use attack 0 and the initial lobe
correction on 627. Keep the revised bank `bc725fc4` fixed.
Repeat program 44 key 52 velocity 80 five times with the
same gate. Also capture all three keys at velocities 64
and 96 with a 2,750 ms gate on each program.

| Program | Velocities | Notes | RMS (dB) | Held (dB) | Release (dB) | Attack band (dB) | Partial (cent) | −6 dB crossing (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 44 | 48, 80, 112 | 9 | 0.0562 | 0.2089 | 1.1313 | 0.0233 | 0.0263 | 6.5632 |
| 49 | 48, 80, 112 | 9 | 0.2114 | 0.8577 | 0.4579 | 0.1679 | 0.0156 | 5.8073 |
| 44 | 80, repeats at key 52 | 5 | 0.0171 | 0.1171 | 0.4259 | 0.0065 | 0.0105 | 5.9793 |
| 44 | 64, 96 | 6 | 0.0599 | 0.2093 | 0.3304 | 0.0227 | 0.0239 | 0.3349 |
| 49 | 64, 96 | 6 | 0.2068 | 0.8573 | 0.4701 | 0.1674 | 0.0164 | 0.3877 |

Of 35 strikes, 34 meet the measured audio limits. Keep the
original program 44 key 52 velocity 80 miss of 1.1313 dB.
The hardware release crossing there is 44.811 ms and the
firmware crossing is 38.247 ms. Across the five repeats the
hardware spans 37.876–44.048 ms and the emulator spans
37.679–38.094 ms. Timing remains unresolved. The crossing
maxima cover 33 measurable pairs. Program 44 key 60 at
velocities 64 and 96 lacks a measurable pair.

Check all 35 reference hashes and the corresponding capture
plans, recordings and MIDI events. All five comparison runs
have complete tails and render without clipping or unpaired
final words. Hardware capture uses inputs 5/6 at gain 28,
44,100 Hz and 512 frames with zero XRuns and no MIDI loss.
Restore the four JACK routes and 64 frames after recording.

### Shared bass roots for programs 39 and 45

Use image `8073cf07` and bypass effects. Set bass level 72,
attack 0 and filter 99. In the key 60 velocity 80 sweeps,
99 gives the smallest filter mismatch (0.00177 and 0.00318 dB).
Several codes fit within tolerance so the original parameter
is ambiguous. Use decay/release 49/17 for 39 and 64/26 for 45.
Compare keys 43, 52 and 60 against independent preset takes
at velocities 48, 80 and 112 with a 2,150 ms gate. Freeze the
image before recording velocities 64 and 96 at 2,750 ms.

Measure the strongest sustained partial twice in each 550 ms
window. Keep the standard 35–4,000 Hz band and also evaluate
20–4,000 Hz to cover the key 43 fundamental near 24.5 Hz.
The standard band selects an overtone on this key. The table
reports absolute maxima with both pitch measurements and
the release crossing difference as a timing diagnostic.

| Program | Velocities | Notes | RMS dB | Held dB | Release dB | Attack band dB | Standard cents | Extended cents | Crossing ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 39 | 48, 80, 112 | 9 | 0.2361 | 0.5870 | 0.7731 | 0.2082 | 0.0311 | 0.3603 | 0.7991 |
| 45 | 48, 80, 112 | 9 | 0.2780 | 2.4805 | 0.7244 | 0.2908 | 0.0302 | 0.0575 | 8.8003 |
| 39 | 64, 96 | 6 | 0.2310 | 0.5844 | 0.7590 | 0.1980 | 5.0521 | 0.0493 | 0.8846 |
| 45 | 64, 96 | 6 | 0.2490 | 2.4963 | 0.6226 | 0.2950 | 0.2605 | 0.0362 | 1.4918 |

Of 30 strikes, 18 meet the measured audio limits. On 39 key
43 both longer gates miss the standard pitch limit near the
upper peak pair. At velocity 96 the peak moves from 293.0452
to 293.9016 Hz. The low fundamental agrees within 0.05 cent
on these two strikes. Retain the standard failures. On 45
all ten strikes on keys 43 and 52 miss the first 50 ms level
limit. Timing remains open with 29 measurable crossing pairs.

Verify 30 distinct reference hashes, capture plans, MIDI
events, raw WAVs and renders. The four hardware takes at
44,100 Hz and 512 frames on inputs 5/6 have complete tails,
zero XRuns and zero dropped events. Firmware renders have
no clipping or unpaired final words. Restore 64 frames and
verify four JACK routes and preamp gains of 28 on both inputs.

### Preset 45 with the measured factory attack

Use keys 43, 52 and 60 with effects bypassed. Test MIDI pad
property 43 in the range 0–6 against the untouched preset on
key 43 at velocity 80, using 1,650 ms windows. The device
matches attack 0 only. Reject the alternate attack 3 image
`a61e58fd` despite its passing level and pitch measurements
on 21 strikes. Keep the original preset parameters and use
the [reconstructed transient](sound-rom.md#preset-45-bass-transient).

Replay the original 15 notes and six more at velocities 56
and 104. Freeze image `afecdfbd` before capturing the final
six at velocities 72 and 88. Gates are 2,150 ms in the first
row and 2,750 ms elsewhere. Report absolute maxima.

| Velocities | Notes | RMS dB | Held dB | Release dB | Attack band dB | Standard cents | Extended cents | Crossing ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 48, 80, 112 | 9 | 0.1984 | 0.2522 | 0.7239 | 0.2032 | 0.0308 | 0.0580 | 8.8079 |
| 64, 96 | 6 | 0.1995 | 0.2509 | 0.6234 | 0.2033 | 0.2608 | 0.0363 | 1.4722 |
| 56, 104 | 6 | 0.1989 | 0.2506 | 0.9649 | 0.2022 | 0.3087 | 0.0345 | 0.2172 |
| 72, 88 | 6 | 0.1991 | 0.2488 | 0.5245 | 0.2032 | 0.3562 | 0.0274 | 0.9342 |

All 27 strikes meet the measured level, pitch and dominant
attack band limits. The worst held window across the first
15 falls from 2.4963 to 0.2522 dB. Check all 27 distinct WAV
hashes, plans, raw captures, MIDI logs and rendered audio.
Tails are complete, with no clipping or unpaired final words.
Record at 44,100 Hz and 512 frames on inputs 5/6 with zero
XRuns and no dropped MIDI. Restore 64 frames, all four routes
and both preamps at 28.

Timing remains unresolved. Of 23 measurable release crossing
pairs, key 52 at velocity 48 differs by 8.8079 ms. Apply
`attack_audio.measure_attack` to both complete streams at the
scheduled MIDI frames, using the final UART byte for firmware.
The raw onset difference ranges from −41.927 to −37.415 ms.
The filtered 10–90% rise differs by 5.969–7.128 ms, exceeding
the 5 ms limit. The onset-relative diagnostic stays within
0.352 ms, but the unfiltered relative rise differs by up to
16.774 ms. Keep the scheduled measurement and the separate
path calibration requirement.

### Bass reconstruction on programs 04 and 42

Use the [individual 616 keys and shared 607 root](sound-rom.md#bass-roots-for-programs-04-and-42).
Record independent bypassed preset references on keys 43, 52
and 60 at velocities 48, 80 and 112 with a 2,150 ms gate.
Check filter codes 20, 25, 29, 30, 35, 40, 45, 50, 60, 70,
80, 90 and 99 at key 60 velocity 80 against each untouched
preset. For 04, all tested codes from 60 upward match. For 42,
only 99 matches. Code 99 has the lowest RMS difference for
both at about 0.00166 dB.

Sweep decay/release pairs in firmware at key 52 velocity 80.
For 04 pair codes 58–68 with 15–25 in order. For 42 use
54–64 and 20–30. Minimize the standard deviation of signed
level differences in held 50 ms windows 2–39 (zero based).
Match the first three release windows relative to the final
held window. Freeze image `8b535b7e` before the second round
at velocities 64 and 96 with a 2,750 ms gate.

| Program | Velocities | Notes | RMS dB | Held dB | Release dB | Attack band dB | Pitch cents | Crossing ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 04 | 48, 80, 112 | 9 | 0.0557 | 0.1717 | 0.4359 | 0.0457 | 0.0394 | 2.6470 |
| 42 | 48, 80, 112 | 9 | 0.0917 | 0.8180 | 0.3255 | 0.0892 | 0.0365 | 15.6096 |
| 04 | 64, 96 | 6 | 0.0555 | 0.1750 | 0.4524 | 0.0465 | 0.0434 | 3.0904 |
| 42 | 64, 96 | 6 | 0.0656 | 0.7974 | 0.7933 | 0.0882 | 0.0468 | 11.2485 |

All 30 strikes meet the measured level, dominant attack band
and pitch limits. Both the standard and extended pitch bands
give the same maxima. Verify all 30 reference hashes against
the recordings, MIDI events, plans and render hashes. All four
recordings have complete tails, zero XRuns and no MIDI loss at
44,100 Hz and 512 frames. No render clips or has an unpaired
last word. Restore 64 frames, four JACK routes and gain 28 on
both preamps after capture.

Timing remains open. On program 42, key 43, velocity 112,
the release crossing is 60.0553 ms on hardware and 44.4457 ms
in firmware. Across both programs the scheduled filtered rise
difference reaches 11.894 ms using the full streams in
`attack_audio.measure_attack` and the final UART byte in the
render. The onset-relative diagnostic still reaches 5.173 ms
on 42. Retain both failures for further analysis.

### Preset 09 and the velocity split on 25

Use [image 76238efa](sound-rom.md#three-bass-keys-and-two-detuned-velocity-layers-in-programs-09-and-25).
Bypass effects. Set attack 0, level 72 and decay 64 on both
bass pads, release 20 on 09 and 19 on 25. Compare filter
codes 20, 25, 29, 30, 35, 40, 45, 50, 60, 70, 80, 90 and
99 to each factory preset at key 60, velocity 80. Use 99
for the lowest RMS difference on each. On 09 all tested
codes from 80 upward also fit and on 25 those from 60 fit.

At keys 43, 52 and 60 compare velocities 48, 80 and 112 with
a 2,150 ms gate. Freeze the bank before capturing velocities
64 and 96 and the 110/111 boundary on 25 at 2,750 ms. Report
absolute maxima over both channels and all measured windows.

| Program | Velocities | Notes | RMS dB | Held dB | Release dB | Attack band dB | Pitch cents | Crossing ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 09 | 48, 80, 112 | 9 | 0.3508 | 0.7007 | 0.3776 | 0.3490 | 0.0090 | 1.1150 |
| 25 | 48, 80, 112 | 9 | 0.0559 | 0.1188 | 0.9281 | 0.0503 | 18.5352 | 0.9589 |
| 09 | 64, 96 | 6 | 0.3503 | 0.6999 | 0.2602 | 0.3475 | 0.0084 | 0.2520 |
| 25 | 64, 96 | 6 | 0.0417 | 0.1220 | 0.3680 | 0.0419 | 0.0479 | 1.1234 |
| 25 | 110, 111 | 6 | 0.0525 | 0.1246 | 0.7408 | 0.0512 | 18.3548 | 1.5152 |

Of 36 strikes, 34 pass the measured audio criteria. Both
pitch misses occur in the window starting at frame 59,535
on key 52 of program 25. At velocity 112 the dominant peak
is 245.9446 Hz in hardware and 248.5919 Hz in firmware.
At velocity 111 the corresponding values are 245.9578 and
248.5793 Hz. Retain both failures in both pitch bands.
Timing remains open. The largest release crossing difference
is 1.5152 ms and the scheduled filtered rise differs by up
to 5.342 ms.

Check all 36 distinct references, recording and render hashes,
MIDI events and plans. All five preset recordings have complete
tails with no XRuns or MIDI loss. No render clips or ends on an
unpaired word. Capture at 44,100 Hz and 512 frames on inputs 5/6.
Verify 64 frames, four routes and both gains at 28 after capture.

### Bass programs 20, 21, 24 and 27

Compare keys 43, 52 and 60 with effects bypassed. Use velocities
48, 80 and 112 with a 2,150 ms gate to fit the programs. Keep
level 72. The final decay, release and filter values are
59/18/29, 63/19/90, 64/19/29 and 61/22/99 respectively.
The filter sweep uniquely selects 29 on 20 and 24. On 21 and
27 several high settings fit, so the selected values are
estimates. Freeze the 999-record image described in
[sound-rom.md](sound-rom.md) before capturing velocities 64
and 96 with a 2,750 ms gate.

Of 36 development notes, 32 meet the note, held, release,
dominant attack octave and pitch limits together. Program 21
key 52 at velocity 48 exceeds the 1 dB release limit at
1.00523 dB. Key 60 misses the pitch limit at all three
velocities. At velocity 80 the strongest partial at frame
35,280 differs by 17.6831 cents. The same three windows fail
in both pitch bands out of 144 windows per band. Six of 33
measurable release crossings differ by more than 1 ms, with
a maximum of 5.264 ms. Report timing separately.

On the 24 independent notes, all pass the four level tests.
Maximum absolute errors are 0.4454 dB for note RMS, 0.7342 dB
held, 0.9202 dB in release and 0.4706 dB for the dominant
attack octave. The same pitch discrepancy on 21 key 60 persists
at both new velocities, up to 17.6057 cents. This leaves 22
notes within the combined sound limits and 118 of 120 windows
within the pitch limit in each band. Two of 22 measurable release
crossings miss by over 1 ms, up to 4.897 ms on 27. The scheduled
filtered rise can be 6.808 ms earlier across the two sets.

Check all 60 distinct reference hashes against the plans, events,
raw recordings and firmware renders. All tails are complete, with
zero XRuns and no dropped MIDI events at 44,100 Hz and 512 frames
on inputs 5/6. No render clips or ends on an unpaired word.
Verify restoration to 64 frames, four routes and gains 28/28.
Live operation and factory effects remain unqualified.

### Recheck the unassigned stock recordings

Use `preset_coverage.py build/local/captures --check-unassigned REPORT`
with the full program coverage report for image `68d73d9c`.
The stock audit found recordings for all 8,100 standard targets.
Join the stock receipts to the program grid by program, layer,
pad, MIDI note and velocity. Re-read each unassigned take with
the attack detector used for preset matching. Keep absent receipts
and unresolved attacks separate. A detected attack establishes
an audible hardware response, leaving sound ID, controls and
playback accuracy to separate comparisons.

| Layer | Audible unassigned takes | Earliest and latest onset in frames after MIDI |
|---|---:|---:|
| Drum | 306 | 1671–3299 |
| Percussion | 312 | 1671–3651 |
| Bass | 18 | 1715–1847 |

These are raw capture delays before interface calibration. All
636 entries have detected attacks, covering 102 drum pads, 104
percussion pads and six bass keys at three velocities each.

### Independent bass checks on 12 and 13

Use image `8cc71b1a` from [the bass reconstruction](sound-rom.md).
Compare the effects-bypassed presets on keys 43, 52 and 60.
Of 18 development takes with a 2,150 ms gate, score all nine
on 13 and only the three at velocity 80 on 12. The other six
on 12 remain missing. Repeating the middle layer at both outer
velocities failed to reproduce their short envelopes.

Freeze the bank before recording nine more notes with a 2,750 ms
gate. Repeat velocity 80 on 12 and use new velocities 64 and 96
on 13. The following are maxima across the scored notes.

| Set | Notes | Note RMS dB | Held dB | Release dB | Attack octave dB | Pitch cents | Release crossing ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 12 | 0.3493 | 0.5474 | 0.4722 | 0.3470 | 0.0090 | 0.4399 |
| Independent | 9 | 0.3500 | 0.5471 | 0.3455 | 0.3472 | 0.0079 | 0.4790 |

Both pitch bands cover 48 development and 45 independent windows.
The scheduled filtered rise on 12 is up to 5.155 ms earlier.
Keep timing open. Verify 21 distinct reference hashes, complete
tails and unclipped renders. Extend the 19 s capture replay by
4,000 core cycles to finish the final stereo pair. All four
preset sessions on inputs 5/6 ran at 44,100 Hz and 512 frames
without XRuns or MIDI loss. Verify restoration of the 64-frame
period, four routes and gains 28/28. Stock effects remain open.

### In-kit substitutions on drum pad 4 and percussion pad 5

See [the program and level table](sound-rom.md#short-drum-and-percussion-sounds-on-36-factory-pads).
At velocity 112 the minimum first-window correlation for 36
factory and edited pairs is 0.99941. The largest gain change is
0.00181 dB. The second 60 ms window misses 0.995 on 12 pads.
Repeat those pairs at velocity 127. Drum programs 32 and 42
and percussion programs 59 and 61 now reach the threshold.
Retain both sets of scores. The weaker second windows on drum
programs 07, 22, 43, 46, 56, 71 and 72 and percussion program
03 remain unresolved. The attack evidence supports trial
playback without establishing the complete factory waveform.

Verify the full event sequence, including bank selection, the
temporary sound write and program restoration. Compare the
extracted PCM to the original stereo recording at the planned
frame offsets. Keep the unedited strikes for the pad-control
fits and exclude the substitution strikes. The direct analysis
of the paired manifests gives the same 36 fits as isolating
the factory strikes in separate bypass manifests.

Freeze image `91feb3aa` before recording 108 new bypassed
strikes at velocities 48, 80 and 112 with the same gates and
windows. Replay through firmware 1.02 at 44,100 Hz, applying
the existing polarity inversion, +12 dB calibration and
fractional alignment. All 108 pass note RMS and dominant
attack octave limits. At velocity 112 ten cases on index 179
and one on 425 exceed the window limit between 100 and 150 ms.
Both source records end around 116 ms.

Extend those two tails from the original indexed recordings.
Freeze image `bb5042cc` before recording the 32 affected targets
again. These are 23 notes at velocity 112 on 179 and nine at all
three velocities on 425. Verify that the 32 WAV hashes are
distinct from the preceding 240 strikes. Keep the first 108
as development comparisons once their results inform the edit.
The other 76 results are unchanged. The maxima below are in dB.

| Image and set | Within all three limits | Note RMS | Audible 50 ms window | Dominant attack octave |
|---|---:|---:|---:|---:|
| Original | 97/108 | 0.2949 | 2.0253 | 0.9482 |
| Extended, same takes | 108/108 | 0.2949 | 0.9404 | 0.9482 |
| Extended, independent | 32/32 | 0.2343 | 0.6918 | 0.5904 |

Verify complete tails, MIDI and capture hashes, no clipped
renders and no unpaired final words. For one original offline
replay move the stop cycle to the middle of the gap between
stereo pairs after the planned interval. Hardware sessions on
OCTA-CAPTURE inputs 5/6 used 512 frames with no XRuns or lost
MIDI events. Verify restoration to 64 frames, four routes and
both preamps at 28. These measurements leave stock effects,
calibrated timing and live operation open.

### Independent checks of 47 assignments from dry attack rankings

Freeze `571543ab` after the 255 development strikes described
in [the attack ranking trial](sound-rom.md#testing-consistent-attacks-across-factory-velocities).
Use a new bypassed factory capture at velocities 48, 80 and 112
for each pad, with no temporary sound substitution. Replay the
same MIDI schedules through firmware 1.02 and decode the stereo
SPORT output. Apply the established inverted polarity and +12 dB
in floating point, then align each attack to fractional frames
for this level and spectrum test. This alignment does not test
live latency or relative onset timing.

Check absolute error per strike against 0.5 dB for note RMS,
1 dB for each audible 50 ms interval and 1.5 dB for the dominant
octave in each of the first two 60 ms intervals. The table lists
only strikes outside at least one limit. The last column gives
the start of the worst interval when it exceeds 1 dB.

| Program | Layer | Pad | Velocity | Index | RMS (dB) | Interval (dB) | Octave (dB) | Start (ms) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 85 | percussion | 11 | 112 | 422 | 0.1952 | 3.3470 | 0.4353 | 150 |
| 52 | drum | 4 | 48 | 177 | 0.2502 | 0.2092 | 1.9711 | – |
| 81 | drum | 4 | 112 | 183 | 0.1838 | 4.9729 | 0.1869 | 150 |
| 40 | percussion | 11 | 112 | 466 | 0.2632 | 4.6089 | 0.2514 | 100 |
| 98 | drum | 5 | 112 | 454 | 0.1752 | 2.4475 | 0.0581 | 100 |
| 89 | drum | 4 | 112 | 173 | 0.2225 | 2.7439 | 0.2600 | 150 |
| 99 | percussion | 6 | 48 | 466 | 0.2522 | 4.8508 | 0.2249 | 100 |
| 99 | percussion | 6 | 80 | 466 | 0.1976 | 4.1400 | 0.2123 | 100 |
| 99 | percussion | 6 | 112 | 466 | 0.2448 | 32.9445 | 0.2208 | 150 |
| 1 | percussion | 11 | 48 | 422 | 0.1925 | 1.2214 | 0.8115 | 100 |
| 26 | drum | 4 | 48 | 187 | 0.2345 | 1.7635 | 0.1669 | 100 |
| 26 | drum | 4 | 80 | 187 | 0.2291 | 1.7111 | 0.1662 | 100 |
| 78 | drum | 4 | 80 | 173 | 0.2208 | 2.6791 | 0.2617 | 150 |
| 78 | drum | 4 | 112 | 173 | 0.2176 | 2.7695 | 0.2618 | 150 |
| 81 | percussion | 11 | 48 | 466 | 0.2454 | 4.6844 | 0.2284 | 100 |
| 81 | percussion | 11 | 80 | 466 | 0.1935 | 30.8266 | 0.2116 | 150 |
| 81 | percussion | 11 | 112 | 466 | 0.2433 | 32.4195 | 0.2167 | 150 |
| 82 | percussion | 10 | 80 | 466 | 0.1987 | 4.0664 | 0.2115 | 100 |
| 82 | percussion | 10 | 112 | 466 | 0.2461 | 4.6207 | 0.2177 | 100 |
| 48 | percussion | 11 | 48 | 466 | 0.2719 | 16.9078 | 2.0506 | 100 |
| 48 | percussion | 11 | 80 | 466 | 0.1497 | 15.3133 | 1.7908 | 100 |
| 48 | percussion | 11 | 112 | 466 | 0.1923 | 17.9807 | 2.1158 | 100 |
| 78 | drum | 5 | 48 | 231 | 0.2363 | 4.2674 | 0.5919 | 100 |
| 78 | drum | 5 | 80 | 231 | 0.2252 | 35.7031 | 0.2481 | 150 |
| 78 | drum | 5 | 112 | 231 | 0.2217 | 35.4181 | 0.2056 | 150 |
| 89 | drum | 5 | 80 | 231 | 0.2278 | 3.6621 | 0.2049 | 100 |
| 89 | drum | 5 | 112 | 231 | 0.2264 | 36.1106 | 0.2929 | 150 |
| 67 | drum | 4 | 112 | 172 | 0.0724 | 2.3518 | 0.1001 | 250 |
| 84 | drum | 2 | 48 | 509 | 0.1828 | 3.5757 | 0.0154 | 300 |

Of 141 strikes across 21 sound indices, 112 meet all three
limits and 30 of 47 pads pass at every tested velocity. All
note levels pass (maximum 0.4052 dB). There are 25 interval-only
failures, one octave-only failure and three failures on both.
On 466 and 231 alone, 17 strikes fail. For instance, program
89 drum 5 at 112 measures −79.4 dBFS on the louder hardware
channel in the interval starting at 150 ms. The emulator
measures −115.5 dBFS after record HD ends at about 114 ms.
Recheck the original indexed tails before changing the gain.

All 141 reference hashes are distinct and disjoint from the
development strikes, indexed reference set and bank source
WAVs. All hardware tails are complete. The eleven firmware
renders have no clipped samples or unmatched stereo words.
Capture at 44.1 kHz and 512 frames logged zero XRuns and
zero lost MIDI events. JACK reported a memory lock warning
during restoration. Verify 64 frames at 44.1 kHz, four routes
and preamps 28/28 after capture. Live operation at 64 frames
and stock effects remain unqualified.

### Tail recovery for sounds 466 and 231

Use the 21 affected strikes from the 47-pad trial as development
data. Replay the five original MIDI schedules on both
[extended banks](sound-rom.md#recovering-the-tails-of-466-and-231).
Compare against the same reference hashes. All 39 unaffected
strikes in those schedules retain identical comparison results.
Freeze `27cf969f` before recording two new hardware schedules.
Repeat the seven affected placements at 48, 80 and 112 with
350 ms gates. Additionally test both placements of 231 at 64,
96 and 120 with 250 ms gates. Keep master effects bypassed and
use 1300 ms windows throughout. The maxima below are in dB.

| Image and data | Within all three limits | Note RMS | Audible 50 ms interval | Dominant octave |
|---|---:|---:|---:|---:|
| 571543ab development | 4/21 | 0.3547 | 36.1106 | 2.1158 |
| 2fe7d6f2 development | 16/21 | 0.3409 | 2.5952 | 0.6981 |
| 27cf969f development | 21/21 | 0.3409 | 0.5627 | 0.6981 |
| 27cf969f fresh grid | 21/21 | 0.3448 | 0.7369 | 0.4158 |
| 27cf969f additional velocities on 231 | 6/6 | 0.2331 | 0.3301 | 0.2527 |

All 27 new WAV hashes are distinct and disjoint from the 141
previous references, the original bank sources and the four
indexed takes. Hardware tails are complete. Neither new render
has clipped samples or an unmatched stereo word. Both 44.1 kHz
captures used 512 frames with zero XRuns or dropped MIDI events.
JACK reported memory lock warnings during setup or restoration.
The final check found 64 frames, four routes and input gains
28/28. The measurements leave intermediate velocities on 466,
stock effects and 64-frame live performance open.

### Continuous-velocity trial for 466

Compare [two playback models](sound-rom.md#auditioning-a-continuous-drum-source-on-466)
with a 127-strike indexed sweep on drum pad 1. Hold each note
for 250 ms, with attack and decay codes zero, level 72 and
effects bypassed. At sensitivity 28, velocities 1–8 and 10
lack a reliable attack. The detected strikes at 9 and 11–13
exceed the spectral limit in both models. Report velocities
14–127 separately below. All columns of errors are maxima in dB.

| Data | Alignment search | Passes | Note RMS | Audible 50 ms interval | Dominant octave |
|---|---:|---:|---:|---:|---:|
| Three ranges | ±6 ms | 109/114 | 0.3362 | 0.5963 | 6.4993 |
| Single source | ±6 ms | 109/114 | 0.3296 | 0.6027 | 2.6386 |
| Three ranges | ±10 ms | 114/114 | 0.3362 | 0.5963 | 1.3909 |
| Single source | ±10 ms | 114/114 | 0.3296 | 0.6027 | 1.3535 |
| Single source, fresh factory placements | either | 45/45 | 0.3228 | 0.5980 | 0.4702 |

The ±6 ms search chooses weak correlation peaks at velocities
17, 23, 25, 48 and 89. For the diagnostic wider search set the
alignment margin to 441 frames, retain both 60 ms windows and
recompute the derived clip and FFT sizes. The minimum first-window
channel correlation on the single source rises from 0.127 to
0.979. This is a waveform alignment test only. No timing or
live latency criterion changes.

Freeze `87b7a56b` and capture programs 40, 48, 81, 82 and 99 at
32, 48, 63, 64, 80, 95, 96, 112 and 127, with 250 ms gates
and master effects bypassed. Both alignment searches pass the
same 45 independent strikes. Separately capture program 81
percussion pad 11 at velocities 1–16 and two calibration levels
with sensitivity 40 on both inputs. At 32 and 48 the measured
gain increases by 5.828 and 5.826 dB respectively. Apply their
mean to the firmware comparison. The hardware noise floor is
about −81 dBFS. Velocities 1 and 2 lack a reliable attack,
3–6 exceed at least one limit, and 7–16 pass with ±10 ms.

At the original sensitivity 28 repeat program 81 four times at
velocities 1–8, 16 and 32, with 350 ms gates. Seven of the eight
strikes at 1–2 have no detected attack and the eighth cannot
be aligned. All four strikes at 3 exceed the spectral limit.
The remaining 28 pass the audible-window checks. For velocities
4–6 the full-note mean power falls below the −80 dBFS cutoff
in both paths, so the returned zero RMS error is uninformative.
Keep the lowest velocities open for further measurements.

All 230 hardware WAV hashes are distinct. Sessions used
44.1 kHz and 512 frames with zero XRuns and lost MIDI events.
No firmware render clipped or ended on an unmatched word.
JACK printed memory lock warnings during the changes. Verify
64 frames, four routes and both sensitivity indices at 28 after
each run.

### Five stored tail extensions across 33 factory programs

Use 34 affected strikes from the 47-pad trial as development
data for the [five stored fits](sound-rom.md#extending-five-more-stored-drum-and-percussion-fits).
At the standard ±6 ms alignment search, 25 pass on the original
bank. Trial `dbe5001f` passes 29 after extending the five records
and adjusting Mf and GB by +1.43 dB, NQ by +0.88, GI by +0.75
and Fw by −4.93. Trial `d32c2488` passes 31 with no adjustment
on Mf and GB, +0.15 on GI, −1.8 on Fw and the same NQ gain.
Both trials reproduce the comparison metrics of 62 unchanged
control strikes exactly.

Freeze `d32c2488` before recording all 112 affected grid targets
on hardware. Play factory settings with master effects bypassed,
350 ms gates and 1100 ms capture windows. Reproduce the same
MIDI schedules on firmware 1.02. For the final trial change
only Fw to −0.45 dB, verify that all other packed sample records
are identical, then independently record all six Fw targets
again on programs 78 and 89. Retain the original 106 comparisons
on the other four sources. Errors are maxima in dB.

| Data | Alignment search | Passes | Note RMS | Audible interval | Dominant octave |
|---|---:|---:|---:|---:|---:|
| d32c2488 hardware | ±6 ms | 109/112 | 0.3831 | 1.3430 | 1.1899 |
| d32c2488 hardware | ±10 ms | 110/112 | 0.3831 | 1.2242 | 0.8210 |
| 6b7feeeb new Fw | either | 6/6 | 0.2487 | 0.3491 | 0.2648 |
| Combined | ±6 ms | 111/112 | 0.3831 | 1.3430 | 1.1899 |
| Combined | ±10 ms | 112/112 | 0.3831 | 0.6217 | 0.8210 |

Program 33 percussion 11 at velocity 80 remains outside the
standard interval limit. Widening the diagnostic search moves
the alignment from −215 to −383.25 frames, increases minimum
attack correlation from 0.082 to 0.989 and reduces the worst
interval error to 0.222 dB. Keep the standard result visible.
Neither alignment measures absolute latency.

All 118 fresh WAV hashes are distinct and disjoint from the
previous 141 strikes. All captures have complete tails, no
clipping, zero XRuns and zero lost MIDI events at 44.1 kHz with
512 frames. Firmware renders ended on stereo pairs with no
clipping. JACK printed memory lock warnings. Both restoration
checks found 64 frames, four routes and preamps 28/28.

### Hard strikes on 412 and 424 and 39 additional assignments

Start from `6b7feeeb`. Use 325 development strikes for same-kit
substitutions, mix controls, velocity sweeps and checks of prior
assignments. Repeat the first dry comparison after an XRun and
repeat two groups with unfinished tails on programs 12 and 70.
Use only the replacements. See the velocity table discussion in
[sound-rom.md](sound-rom.md#separating-indices-412-and-424-at-high-velocities).

With a common low waveform and a separate hard strike from 124
on index 412, all 56 dry boundary strikes at velocities 113–126
pass the level, decay and band limits. Maximum absolute errors
are 0.14957, 0.26568 and 0.17744 dB respectively. These strikes
helped select the split and are excluded from the holdout.

For local image `28c7b5b4` record 61 factory placements of
412 or 424 at 48, 80, 112 and 127, plus six placements of 225
or 254 at 48, 80 and 112. Bypass effects. Compare the unchanged
firmware render to fresh stereo hardware strikes with the fixed
12 dB gain and polarity correction. Measure absolute note RMS
error, worst audible 50 ms interval error and dominant octave
error over the first two 60 ms windows, all in dB.

| Index | Pass | RMS | Interval | Band |
|---|---:|---:|---:|---:|
| 412 | 28/28 | 0.15510 | 0.25780 | 0.16750 |
| 424 | 216/216 | 0.15951 | 0.33070 | 0.18071 |
| 225 and 254 | 14/18 | 0.25657 | 2.08945 | 19.02710 |
| All | 258/262 | 0.25657 | 2.08945 | 19.02710 |

The standard ±6 ms and diagnostic ±10 ms searches give identical
pass counts and maxima. All four misses concern index 225 on
drum pad 4. On program 82 at 112 the 100–150 ms left channel
measures −80.79 dBFS on hardware and −78.70 dBFS in the render.
On program 88 the right channel dominant band at 60–120 ms
differs by 19.03, 12.60 and 10.03 dB at 48, 80 and 112.
Both channels in both paths are below −86 dBFS RMS throughout
that window when averaged over its 60 ms. The band comparison
has no level gate. Keep all three failures in the result.

The 262 hardware WAV hashes are unique and disjoint from source
and development strikes. All have complete tails, no clipping,
zero XRuns and no lost MIDI at 44.1 kHz and 512 frames. Renders
have no clipped samples or unpaired final words. JACK warned
about memory locking and initial scheduling. All four restoration
checks found 44.1 kHz, 64 frames, four routes and gains 28/28.
These offline results leave live timing and stock effects open.

### Cross-velocity substitutions on 17 factory pads

Image `ee9796b5` adds 17 assignments after 57 development strikes.
Record 51 independent effects-bypassed factory strikes at 48,
80 and 112. Use windows of 1,600, 2,250 and 3,100 ms with
450, 1,050 and 1,450 ms gates respectively. Compare against
firmware 1.02 with the fixed inverted 12 dB calibration.
The standard ±6 ms and diagnostic ±10 ms searches both give
47/51 within all three limits. Maximum note RMS error is
0.42379 dB. Preserve the four failures below.

| Program | Drum pad | Index | Velocity | Failed measurement | Error (dB) |
|---:|---:|---:|---:|---|---:|
| 88 | 2 | 129 | 48 | Dominant octave, 60–120 ms | 1.50507 |
| 88 | 2 | 129 | 112 | Level, 150–200 ms | 1.00053 |
| 38 | 11 | 358 | 80 | Level, 1,050–1,100 ms | 121.17391 |
| 38 | 11 | 358 | 112 | Level, 1,600–1,650 ms | 117.34968 |

Program 38 transposes the sound up one semitone. At this pitch
LD (35,555 frames at 36,803 Hz) lasts approximately 912 ms
and LE (45,854 frames at 29,000 Hz) lasts 1,492 ms. In the
failed intervals the right hardware channel still measures
−79.82 and −79.46 dBFS, while the render has fallen below
−196 dBFS. Check longer dry sources before accepting the tails.

All 51 hardware WAV hashes are distinct and disjoint from the
development and ROM sources. All 108 strikes have complete
recorded tails, no clipping, zero XRuns and no dropped MIDI
at 44.1 kHz and 512 frames. Renders have complete stereo pairs
and no clipping. JACK issued memory lock and initial scheduling
warnings. All three restoration checks found 44.1 kHz, 64 frames,
four routes and input gains 28/28. Live qualification remains open.

### Extended decay on index 358

For program 38 drum pad 11 use velocities 48, 80 and 112,
effects bypassed. Record three development strikes with
3,400 ms gates and 4,400 ms windows separately from the six
dry strikes used for source selection. Run the same MIDI plan
on firmware 1.02 with each image. Use the fixed inverted 12 dB
calibration and ±6 ms search. The table gives maximum absolute
errors in dB for note RMS, audible 50 ms intervals and the
dominant octave in either of the first two 60 ms windows.

| Image and data | Gate (ms) | Pass | RMS | Interval | Band |
|---|---:|---:|---:|---:|---:|
| ee9796b5 development | 3400 | 1/3 | 0.30596 | 118.16726 | 0.24195 |
| 05fec591 longer sources | 3400 | 0/3 | 0.68219 | 1.04894 | 0.57645 |
| 43a917bb adjusted attack | 3400 | 3/3 | 0.06920 | 0.38889 | 0.51152 |
| 43a917bb independent | 1050 | 3/3 | 0.06841 | 0.34977 | 0.51660 |
| 43a917bb independent | 3400 | 3/3 | 0.06926 | 0.34552 | 0.51950 |

Both independent sets were recorded after fixing the image,
with windows of 2,500 and 4,450 ms respectively. All 15 WAV
hashes are distinct. All strikes have complete recorded tails
without clipping, XRuns or dropped MIDI at 44.1 kHz and 512
frames. All five firmware renders ended on stereo pairs without
clipping. JACK reported memory lock and scheduling warnings.
Both restorations verified 64 frames, four routes and input
gains 28/28. These comparisons cover the two previous tail
failures on 358. The separate index 129 failures remain open.

### Index 129 on program 88

Compare dry index 129 and the factory drum pad 2 on program 88
with effects bypassed. Use velocities 48, 80 and 112 on both
paths. The six dry strikes include three used as sources. The
three development pad strikes use 550 ms gates with 1,450 ms
windows. Compare firmware 1.02 at the fixed inverted 12 dB
calibration with the standard ±6 ms alignment search. Values
are the maximum absolute note RMS, audible 50 ms interval and
dominant octave errors in dB.

| Image | Reference | Pass | RMS | Interval | Band |
|---|---|---:|---:|---:|---:|
| 43a917bb original | Dry | 4/6 | 0.35837 | 1.00199 | 1.50664 |
| 43a917bb original | Pad | 2/3 | 0.35862 | 1.00096 | 1.49347 |
| a8c5eb6f 225 ms | Dry | 6/6 | 0.04556 | 0.42662 | 0.74976 |
| a8c5eb6f 225 ms | Pad | 3/3 | 0.04335 | 0.40354 | 0.60390 |
| e6c5b129 265 ms | Dry | 6/6 | 0.09553 | 0.86346 | 1.41469 |
| e6c5b129 265 ms | Pad | 3/3 | 0.10062 | 0.91511 | 1.37463 |
| bec14627 adjusted | Dry | 6/6 | 0.05688 | 0.26035 | 0.72984 |
| bec14627 adjusted | Pad | 3/3 | 0.06191 | 0.32445 | 0.78847 |
| bec14627 independent | Pad, 450 ms | 3/3 | 0.06201 | 0.33281 | 0.79156 |
| bec14627 independent | Pad, 750 ms | 3/3 | 0.06044 | 0.32324 | 0.79064 |

Record the last two sets after fixing the image, with 1,600
and 1,750 ms windows. All 15 hardware WAV hashes are distinct.
All takes have complete tails, zero clipping, zero XRuns and
no lost MIDI at 44.1 kHz and 512 frames. The ten firmware
renders have no clipping or unpaired stereo words. JACK warned
about memory locking and scheduling. Both restoration checks
verified 64 frames, four routes and gains 28/28. This covers
the two earlier failures on index 129 under bypassed effects.

### Bass 625 outer layers and record sharing

Use the standard ±6 ms fractional search at 44,100 Hz with
effects bypassed. Apply the inverted 12 dB calibration. Compare
note RMS, every audible 50 ms interval and the dominant octave
in each of the first two 60 ms windows. Keep the original
0.5, 1 and 1.5 dB limits respectively.

On program 12 use the earlier 2,150 ms gate recordings to fit
six one-shots. The first trial at 19.271127 and 11.183242 dB
source gain overstates the initial levels by about 1.45 and
0.74 dB. On key 52 at 48 the 100–150 ms window is −77.3 dBFS
in the render and below −90 dBFS on the hardware. On key 60 at
112 the 300–350 ms render measures −79.8 dBFS against less
than −92 dBFS. Use the adjusted gains and tail curves in
[sound-rom.md](sound-rom.md#six-one-shot-layers-for-bass-625).
The nine development strikes then pass the three limits.

On program 24 changing pad level from 72 to 74 did not restore
the level lost by sharing the quieter B622 records. All nine
development strikes failed the RMS limit. Raising the bass
program level to 98 instead, with pad level 72 and the adjusted
key 52 source, brings all nine within the three limits.

For 428 and 435 record all 17 selections of My with 350 ms
gates. The original and shared records both cut off early.
Lengthening the source alone still fails all 17. With decay 99
and new sources, all 17 pass. An additional 18 dry strikes of
426, 428 and 435 include the two source strikes. Treat those
comparisons as development data.

Freeze image `3da4e6d3` only for the longer-source diagnostic.
The subsequent image `dedb9236` includes the decay edits.
For its independent comparisons use programs 12 and 24 with
1,700 ms gates and 3,000 ms windows, plus all 46 percussion
placements with 300 ms gates and 1,350 ms windows. Exercise
each at velocities 48, 80 and 112.

All 156 independent strikes pass these three limits on
`dedb9236`. Maximum absolute errors in dB follow.

| Index | Strikes | RMS | Interval | Band |
|---:|---:|---:|---:|---:|
| 625 | 9 | 0.34686 | 0.54625 | 0.41575 |
| 597 | 9 | 0.29527 | 0.60995 | 0.38227 |
| 435 | 21 | 0.00287 | 0.16795 | 0.00379 |
| 428 | 3 | 0.00279 | 0.10443 | 0.00255 |
| 426 | 114 | 0.00362 | 0.36079 | 0.00472 |

Measure the strongest sustained partial above 20 Hz separately
on the 12 held bass cases. The maximum absolute difference is
0.071 cent. For the six short 625 strikes, use an additional
transient diagnostic. From the aligned onset take 120 ms at
velocity 48 and 240 ms at 112. Average the channels, subtract
the mean and apply a Hann window. Find the strongest peak in
20–4,000 Hz with a 262,144 point FFT and parabolic interpolation
of the log magnitude. This estimates a short-window spectral
peak and cannot establish sustained tuning.

On key 52 at velocity 48 the initial render differs by −1.93
cents on the development recording and −1.84 cents on the
first independent recording. Treat the latter as development
evidence for this correction. Adding two cents on just that
layer reduces the original development error to −0.29 cent.

Record all nine program 12 cases again with `e06f5f4d` frozen.
The corrected strike measures 84.4090 Hz on hardware and
84.3924 Hz in firmware (−0.341 cent). The other five transient
comparisons are within 0.328 cent. The three sustained cases
are within 0.008 cent. All nine pass the three audio limits.

Combine those nine new strikes with the 147 unaffected cases
from `dedb9236`. The images differ only in one tuning byte
on index 625, selected solely on program 12. All 156 pass
with maxima of 0.34760, 0.60995 and 0.53247 dB respectively.
The 165 comparison WAVs are distinct and disjoint from the
development recordings. All have complete tails and no clipping,
XRuns or lost MIDI at 44.1 kHz with 512 frames. Firmware renders
have no clipped or unpaired samples. JACK reported memory lock
and initial scheduling warnings. Four restoration checks found
64 frames, four routes and gains 28/28. This comparison does
not cover stock effects or live latency.

### Independent comparison of nine gain-resolved drum pads

Freeze `c308984e` and record each pad once at velocities 48, 80
and 112 with effects bypassed. All 27 recordings are distinct from
each other, the reconstruction inputs and the development probes.
At 44.1 kHz and 512 frames there were no XRuns, lost MIDI events,
clipped strikes or unfinished tails. The firmware renders contain
no clipping or unpaired words.

24 of 27 pass all three offline limits. All note RMS errors are
within 0.298 dB. Widening the alignment search from ±6 to ±10 ms
leaves the same three failures.

| Program | Drum pad | Index | Velocity | Failed measurement | Absolute error |
| --- | --- | --- | --- | --- | --- |
| 18 | 7 | 256 | 48 | Dominant octave, second 60 ms | 19.202 dB |
| 29 | 6 | 226 | 112 | Tail, 100–150 ms | 4.656 dB |
| 47 | 4 | 226 | 48 | Dominant octave, second 60 ms | 10.873 dB |

For program 29 the hardware tail is about −84.5 dBFS on both
channels and the firmware tail is −79.9 dBFS. Keep all three
failures open. The index comparisons establish which candidate
preserves the factory gain. They cannot establish fidelity of the
reconstructed PCM or qualify stock processing and live timing.

### Five filtered drum pads

Freeze `12509f92` after the short filter sweeps. Record the five
factory drum pads again at velocities 48, 80 and 112 with effects
bypassed. All 15 WAVs are distinct and disjoint from the source
samples, substitution runs, control diagnostics and filter sweeps.
At 44.1 kHz and 512 frames all strikes have complete tails, with
zero clipping, XRuns and MIDI drops. Firmware renders have no
clipping or unpaired words. JACK reported memory locking warnings.
After capture, verify 44.1 kHz at 64 frames, four routes and 28/28
preamp settings.

All 15 note RMS and dominant octave errors are within 0.236 and
0.744 dB respectively. All nine strikes on index 227 also pass the
tail limit. All six on index 226 exceed it at 100–150 ms. Widening
the alignment search from ±6 to ±10 ms leaves the results unchanged.

| Program | Drum pad | Excess tail at 48 | At 80 | At 112 |
| --- | --- | --- | --- | --- |
| 29 | 10 | 7.927 dB | 3.459 dB | 3.503 dB |
| 30 | 4 | 7.905 dB | 3.321 dB | 3.501 dB |

Program 29 pad 6 also had excess tail on this index in the preceding
comparison. Check the shared source and its velocity layers before
changing individual kit controls. Retain the failures for regression
and use fresh strikes for any subsequent acceptance decision.

### Index 226 after aligning and averaging dry repeats

Freeze `75628cc2`. Record programs 29 pads 6 and 10, 30 pad 4
and 47 pad 4 again at velocities 48, 80 and 112, effects bypassed.
The 12 fresh strikes pass both level limits, with worst note RMS
error 0.03026 dB and worst audible tail error 0.28157 dB. The former
100–150 ms failures are resolved. Ten strikes pass all three limits
with both ±6 ms and ±10 ms alignment searches.

At velocity 48 the second 60 ms window fails the spectral test
on programs 30 and 47. Errors are 22.633 and 19.371 dB. On the
quieter right channel, the hardware's strongest octave is 16 kHz.
For diagnosis, compute band power from the Hann-windowed FFT using
twice the sum of the positive-frequency bin powers divided by
frame count times the sum of squared window weights. Compare with
the median over disjoint 60 ms windows starting at 300 ms and
ending before 1.1 s.

| Program | Right 16 kHz, 60–120 ms | Right 16 kHz, idle |
| --- | --- | --- |
| 30 | −100.03 dBFS | −100.02 dBFS |
| 47 | −99.83 dBFS | −100.17 dBFS |

Repeat those two strikes 16 times each, retaining the frozen ROM.
All 32 pass both level limits. Four individual spectra pass on 30
and none on 47. For a separate diagnostic, align both paths to
the first hardware attack per program and average the waveforms
before measuring the second window. The strongest hardware octave
is now 63 Hz for both channels. Maximum channel errors over each
half of eight repeats and the full set are as follows.

| Program | First eight | Last eight | All 16 |
| --- | --- | --- | --- |
| 30 | 1.420 dB | 1.310 dB | 1.370 dB |
| 47 | 1.351 dB | 0.533 dB | 0.942 dB |

The averages help isolate the repeatable signal at the noise floor.
Keep the individual spectral failures open. Captures used 44.1 kHz
at 512 frames with no XRuns or dropped MIDI. All 44 comparison
strikes had complete tails and no clipping. Firmware renders had
no clipped samples or unpaired final words. JACK reported memory
locking and initial scheduling warnings. Four restoration checks
confirmed 64 frames, four audio routes and gains 28/28.

### Four pads identified at maximum velocity

Freeze `df88b679` and reload the four programs with master effects
bypassed. Check each newly assigned pad at 48, 80 and 112. All
12 independent strikes pass, with maximum note RMS, audible tail
and dominant octave errors of 0.29642, 0.51876 and 0.13973 dB.
Expanding alignment from ±6 to ±10 ms gives the same result.
All comparison recordings are distinct from the 34 development
strikes and the ROM plan sources. No firmware render clipped or
ended with an unpaired word.

These comparisons exercise the standard grid. Sound selection at
127 on hardware alone does not qualify playback at 127. The initial
image still has isolated 48, 80 and 112 layers on 112 and 115, and
indices 371 and 376 share one reconstructed PCM record despite
distinct hardware attacks at 127.

For a separate upper-layer test, play two dry strikes per kick at
48, 80 and every velocity from 112 through 127. Use 350 ms gates,
800 ms windows and an independent pair of velocity 127 references
per index. All 60 strikes at 113–127 have attack correlation above
0.99995 with both references of their own index and below 0.954
with the rival. At 112 neither index reaches 0.664 against either
hard reference. The switch to the distinct upper layers is between
112 and 113. At 48, 80 and 112 the two indices have closely matching
attacks. The lower switch still needs a separate measurement.

On drum pad 4 of programs 17 and 31, temporarily change level and
pan to 72 and center, then set tune, attack and decay to zero and
filter to 99 in successive steps at velocity 112. The first change
suggests level/pan 99/41 and 91/23 respectively. Opening the filter
raises gain by 2.024 and 3.432 dB. Setting decay to zero also changes
the first pad by 0.18 dB. These are diagnostic strikes only.

All 130 hardware takes in these two sessions had complete tails
with no clipping, XRuns or lost MIDI at 44.1 kHz and 512 frames.
JACK emitted memory lock and scheduling warnings. Both restoration
checks confirmed 64 frames, four audio routes and gains 28/28.

### Continuous kick layers in programs 01 and 06

The dry sweep for indices 112 and 115 contains 222 strikes at
velocities 1–111. At level 72 the attack detector missed velocity 1
on both indices. Index 112 at 57 failed the tail check. Replace
the latter with two strikes in 1,400 ms windows. For velocities
1–4 use two new strikes at level 99 on each index and repeat 8 as
a control. Across the retained evidence, every velocity through
111 matches both repeats of its selected layer at correlation
above 0.997. No rival layer exceeds 0.664. The earlier sweep
covers 112–127. These tests measure source selection on hardware.

On the first packed trial record program 01 pad 3 (115) and program
06 pad 3 (112), master effects bypassed. Test each at 16, 32, 48,
64, 80, 96, 99, 100, 101, 102, 108, 111, 112, 113, 114, 120 and
127. Of 34 comparisons, 31 pass. Program 06 at 96, 99 and 100
is 1.80–1.82 dB too quiet at 150–200 ms. Two 220 ms trials at
9,900 Hz, using 115 at 80 or 112 at 100, bring these three tail
errors below 0.32 dB on the development takes. Use a 200 ms
interval for the next trial to retain a higher sample rate.

Freeze `7e770615` before recording either program again. Include
velocity 8 in addition to the previous 17 velocities. Use a 400 ms
gate and 1,250 ms capture window. On program 01 at 100 the final
bin was still above the isolation threshold. Exclude the whole
program 01 run and repeat with 1,600 ms windows. Keep the firmware
image and comparison limits unchanged. In program 06 the three
previous tail errors at 96, 99 and 100 are now all below 0.262 dB.

All 36 independent strikes pass at both ±6 and ±10 ms alignment
search widths. Maximum note RMS, audible tail and dominant octave
errors are 0.29789, 0.40900 and 0.04502 dB respectively. All final
takes are distinct from the development sets, initial comparison,
excluded run and source recordings. They have complete tails and
no clipping. No render clipped or ended with an unpaired word.
Hardware captures at 44.1 kHz and 512 frames reported no XRuns
or lost MIDI. JACK reported memory lock and scheduling warnings.
All four restoration checks found 64 frames, four routes and gains
28/28. These measurements cover bypassed kicks on the two programs.
The 254 packed selections are a structural check, with independent
audio comparisons at 18 velocities per pad.

### Drum pad 4 in programs 17 and 31

Freeze `86cfa2c3`. Reload programs 17 and 31 with master effects
bypassed and record pad 4 at velocities 48, 64, 80, 96, 112 and
127. The 12 comparison recordings are distinct from one another,
the 85 filter and decay sweep takes, the earlier sound substitutions
and control diagnostics, and the ROM plan sources.

All six strikes in program 17 pass the three offline limits. In
program 31 the first four pass. The left channel is too quiet in
the 150–200 ms window at 112 and 127 by 3.227 and 3.265 dB.
At 127 the note RMS error also reaches 1.108 dB and first-window
minimum correlation falls to 0.908. Dominant octave error is
below 0.851 dB across all 12 strikes. Both alignment searches
give the same failures.

The two pads use different samples. Program 17 uses 497, while
program 31 uses 176. The latter currently selects one 5,681-frame
mono recording at 34,200 Hz, about 166 ms long, for the full
velocity range. Eight program pads reference this index.

Probe 176 directly at level 72, centered, at velocities 48, 80,
96 and 112–127. Record two dry strikes per velocity with a 300 ms
gate and 950 ms window. Compare every attack with both 80 and both
127 strikes. At all measured velocities through 124, both repeats
match the 80 group above 0.9991 correlation. At 125–127 they match
the 127 group above 0.9993. Cross-group correlation stays below
0.911. The hard switch begins at 125. This establishes a separate
waveform problem from the short tail already present at 112.
Keep both errors open for a new ROM and fresh comparison takes.

All 135 hardware strikes have complete tails and no clipping,
XRuns or lost MIDI at 44.1 kHz with 512 frames. Firmware renders
have no clipped or unpaired samples. JACK reported scheduling and
memory locking warnings. Four restoration checks found 64 frames,
four routes and preamps at 28/28.

### Drum 176 and shared records on 126 and 128 (#480)

Check key 64 in the packed image at every velocity from 1 to 127.
Compare separate dry hardware sweeps against two attacks per layer
at 124 and 127. Require correlation above 0.995 with both matching
attacks and below 0.98 with both alternatives. At least one strike
at every velocity supports the split at 125. Repeatability at 1
remains uncertain. The initial sweep missed 1 and 2. At level 99
only one of seven strikes at 1 passed, five fell below the correlation
threshold and one lacked a detectable attack in the matcher. Exclude
one ambiguous strike at 66. All five repeats there passed.

Reserve 54 fresh strikes with effects bypassed, a 400 ms gate and a
1,300 ms window. Keep these separate from the 38 source strikes and
the diagnostic sweeps. Compare offline firmware audio using inverted
polarity and +12 dB. Both ±6 ms and ±10 ms searches pass the three
level limits on all 54 strikes.

* For 176 test drum pad 4 in programs 14, 19, 20, 24, 31, 66 and
  74 and pad 6 in 78 at velocities 48, 80, 112, 124, 125 and 127.
  Maximum note RMS, audible 50 ms tail and dominant octave errors
  are 0.054, 0.180 and 0.047 dB. Minimum attack correlation is
  0.9977 or higher. Program 31 tail errors at 112 and 127 fell
  from 3.227 and 3.265 dB to 0.116 and 0.089 dB across runs.
* For 126 and 128 test drum pad 2 in programs 80 and 87 at 48,
  80 and 112. Replaying the old image against these same six takes
  puts the program 87 tail errors at 48 and 80 at 1.598 and
  1.010 dB. Sharing the gain-adjusted record reduces them to
  0.619 and 0.614 dB. Both 112 renders are unchanged. At 48
  attack correlations near 0.968 still show waveform differences.

Across all ten pads the worst errors are 0.229, 0.619 and 0.904 dB
respectively. All comparison takes have complete tails, zero XRuns
and zero lost MIDI events. Firmware output has no clipping or
unpaired words. Capture used 44.1 kHz and 512 frames with scheduling
and memory locking warnings. Three restoration checks found 64 frames,
four routes and preamps at 28/28. Live qualification remains open.

### Same-kit substitutions and pad diagnostics (#482)

Compare the seven single gain candidates at velocity 112 with
temporary substitutions. All seven attacks correlate above 0.9995
and the largest absolute gain change is below 0.004 dB. Check
percussion pad 11 in program 38 again at 48 and 80. All three
pairs support index 514. A dry reference tuned to +10 gives level
99 and pan 61 at 112, but the first dry comparison window at 48
and 80 has correlation below 0.14. Leave this pad unresolved.

For the six drum pads, reload each kit with effects bypassed. Compare
the original against level 72 and pan 50, then change tuning,
attack, decay and filter in sequence. Use the first 20 ms to fit
level and pan. The table gives the change in attack gain from the
preceding strike for the final two edits.

| Program | Pad | Candidate | Level | Pan | Tune | Decay to 0 (dB) | Filter to 99 (dB) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 00 | 12 | 377 | 89 | 59 | +1 | −0.001 | +2.114 |
| 12 | 6 | 247 | 95 | 42 | −2 | 0.000 | +2.856 |
| 16 | 4 | 220 | 73 | 33 | 0 | −0.002 | +4.194 |
| 92 | 4 | 223 | 85 | 23 | 0 | +1.298 | +2.890 |
| 95 | 4 | 253 | 74 | 34 | −3 | 0.000 | +2.059 |
| 98 | 4 | 462 | 92 | 23 | 0 | 0.000 | +3.187 |

Setting the indicated tuning and then attack 0 changes the gain
by less than 0.003 dB per edit. Measure the filter separately on
each pad and check decay on 92. Keep all six out of the ROM until
the controls are resolved.

For drum pad 10 in programs 57, 70 and 78, render the new image
with firmware 1.02. Compare to nine independent bypassed strikes at
48, 80 and 112 with a 1,450 ms gate and a 3,850 ms window. Apply
the previously measured polarity inversion and +12 dB gain. Both
±6 ms and ±10 ms searches give nine passes with maximum errors of
0.199 dB in note RMS, 0.472 dB in the audible tail and 0.075 dB
in the dominant octave. First-window correlations of 0.947–0.951
still indicate waveform differences. No clipped or unpaired firmware
samples were reported.

Coarse filter probes at 112 bracket the factory gains on 16, 95
and 92. Interpolating the four nearest gains suggests testing
63–65, 70–72 and 58–60 respectively. At velocity 80 on program
38, filter codes 65, 75, 85 and 99 all match the factory strike
within 0.012 dB over ten 10 ms windows. This saturation precludes
gain interpolation. The open filter alone cannot account for the
poor dry match there. Retest the dry settings individually.

Discard the initial ten-strike run with one XRun. Verify hashes
across 124 distinct retained strikes including the nine holdouts.
All have complete tails, no clipping, zero XRuns and zero lost MIDI
events at 44.1 kHz with 512 frames. JACK emitted scheduling and
memory locking warnings. Three restoration checks found 64 frames,
four routes and preamps at 28/28.

### Filtered drums and percussion pad 11 in kit 38 (#484)

The weak dry match for sound 514 in #482 depends on the analysis
window. During the nine-step edit run at velocity 80, the detector
chose frame 2,244 for the unedited strike but 3,300 after writing
tune +10. This 24 ms difference exceeds the ±6 ms alignment range.
With windows relative to MIDI, the earlier level 72 dry references
at 48 and 80 correlate at 0.964 and 0.974 with the corresponding
unedited strikes. Treat that comparison only as a diagnostic.

Repeat at the independently fitted level 99, pan 61 and tune +10
with attack and decay set to 0, filter 99 and effects bypassed.
The original onset detector now gives correlation above 0.9992
and gain differences below 0.004 dB at 48, 80 and 112. This
confirms a working set of controls. It does not establish a unique
factory filter byte where velocity modulation saturates the filter.

Compare offline renders with independent effects-bypassed hardware
takes at 48, 80 and 112. Apply the measured polarity inversion and
+12 dB gain. The initial image passes eight of twelve comparisons.
Kit 92 pad 4 exceeds the 0.5 dB note limit at every velocity, with
a maximum error of 0.595 dB. Kit 95 pad 4 at 48 has a second-window
dominant octave error of 2.700 dB.

Refit both 223 and 253 using ten independent dry repeats each at
112. Include kit 92 pad 5, which also uses 223. Nine of fifteen new
comparisons pass. On pad 5 note errors stay below 0.016 dB. On
pad 4 with decay 32 the first window is about 0.53 dB too quiet.
The attempted 120 ms refit of 253 makes all three note errors
exceed 0.61 dB. Discard that refit.

With the original 253 and trimmed 223, record another fifteen
strikes on the five pads. Both ±6 ms and ±10 ms searches give
14 passes. Maximum note and audible tail errors across all fifteen
are 0.340 and 0.398 dB. In kit 92 the largest note errors are
0.092 dB on pad 4 and 0.019 dB on pad 5. In kit 95 at velocity
48 the 60–120 ms dominant octave error is 17.169 dB. The hardware
window measures −88.67 and −92.11 dBFS, the calibrated render
−89.60 and −94.16 dBFS. The spectral test remains failed even
though both channels are below the RMS activity threshold.

Check hashes across all 146 distinct takes. All have complete
tails, no clipping, zero XRuns and zero lost MIDI events at
44.1 kHz and 512 frames. Firmware renders have no clipped or
unpaired samples. JACK emitted memory locking and scheduling
warnings. Six restoration checks found 64 frames, four routes
and preamps at 28/28. Live qualification remains open.

### Searching the dry archive and testing kit 12 (#486)

For candidate discovery, compare the first 30,000 frames from
each MIDI event against dry strikes at the same velocity. Downmix
to mono, center, taper the last 100 frames and zero-pad to 65,536.
Use FFT bins 120 through 19,999 and normalize the correlation by
the energy of each filtered signal. Compare all 583 IDs. Across
90 archived observations, the lag of the strongest match relative
to a reference at 512 frames follows the recorded JACK period.

| Period | Observations | Reference lag (frames) | Residual range (frames) |
| --- | --- | --- | --- |
| 512 | 25 | 0 | −91 to +27 |
| 1,024 | 42 | −1,536 | −92 to +34 |
| 2,048 | 23 | −4,608 | −94 to +35 |

For a separate attack ranking, advance the observation window
by three times the excess period over 512 frames. Start 6 ms
before that adjusted MIDI position. Rank the references on
the first 60 ms, then refine the top 15 with fractional alignment.
This empirical correction applies only to these archived candidate
searches. Keep the new hardware comparisons and live timing
measurements independent of it.

On drum pads 4 and 5 of program 12 the strongest refined matches
are 224 and 252 at 48, 80 and 112. Both exceed 0.999 correlation
and the runners-up stay below 0.8. Verify on hardware by changing
only the index between two strikes of each pad in the same kit.
All six new pairs exceed 0.9997 with absolute gain error below
0.001 dB. Changing level and pan to 72 and center independently
identifies level 95 and pan 42 on both pads. Setting tune to −2
and −4 respectively, attack to 0 and decay to 0 changes gain by
less than 0.002 dB per step. Opening the filter adds 4.808 and
3.233 dB respectively.

Compare independent bypassed strikes at velocities 48, 80 and 112
with offline firmware 1.02 audio after polarity inversion and +12 dB
calibration. The first image with three new assignments passes 4/9.
The combined image adds pads 4 and 5 to program 12. Use a fresh set
of 15 strikes for that image. Both ±6 ms and ±10 ms alignment searches
give 10/15 passes. All 15 note RMS errors are below 0.258 dB and
dominant octave errors below 0.316 dB. All nine program 12 strikes
pass the three limits with tail errors below 0.345 dB. First-window
correlation there reaches as low as 0.9598.

The same five strikes fail the tail limit on both images.

* Program 00 pad 12 uses 377 at +1 semitone. Le stores 966 ms
  and Lf stores 1,716 ms before transposition. The hardware is
  still active in windows starting at 1,100, 2,100 and 2,350 ms
  respectively. The render has already reached silence. The largest
  reported difference of 149.43 dB reflects the numerical floor.
* Program 98 pad 4 uses 462. At 48 and 80 the combined image is
  3.84 and 4.09 dB too quiet in windows beginning at 150 and
  200 ms respectively. Nd and Ne store 167 and 216 ms. The
  separate 112 record passes.

Verify distinct hashes for 141 diagnostic takes and both independent
sets of 9 and 15 strikes. All 165 captures have complete tails, no
clipping, zero XRuns and zero dropped MIDI events at 44.1 kHz and
512 frames. Firmware output has no clipped or unpaired samples.
JACK reported scheduling and memory locking warnings. Four restoration
checks found 64 frames, four routes and preamps at 28/28. These
captures do not establish live performance.

### Longer hardware tails and sharing across velocities (#488)

Measure 360 and 388 at velocity 48 with three dry strikes per
sound. All nine pairings exceed 0.9991 attack correlation.
The mean gain of 388 relative to 360 is −7.00396 dB. Level 84
relative to 99 gives −7.00358 dB in the firmware table. Reuse
LH for 388 at 48 only. The other two tested velocities retain
their own records. In the initial run all nine comparisons of 388
passed. In the second run program 32 at 48 had an anomalous
first-window correlation of 0.199 with an onset delta of −11.0 ms,
compared with 0.947 and −32.9 ms previously. Retain the failed
result in the run history.

An initial mono fit for 377 lost the stereo image and failed all
nine comparisons across programs 00, 45 and 73. Discard it. With
Le and Lf in stereo at 29 and 22 kHz, all three program 00 tails
pass. The note errors at 80 and 112 on 45 and 73 reach 0.509–0.513 dB.
Replay the same nine hardware cases with the Lf fit at 25 kHz.
All nine pass, with note errors below 0.288 dB on the changed
layer. Treat these as development comparisons.

Sharing the previous velocity 80 recordings across the three
anchors of 369 and 387 exposed truncated tails at 80 and 112,
where the sample selection itself had not changed. Refit those
two stereo records before the next independent comparison.

For 369 and 387 compare the archived velocity 80 strike to 48
and 112. For 380 compare 80 to 48 only. For those pairings, early
correlations exceed 0.99929 and late correlations exceed 0.99883.
After velocity normalization the absolute gain differences are
below 0.0044 dB. Use only the selected, verified archive entries.

The mono trial passed 33 of 42 strikes. The next trial passed
40 of 63 with the four 377 note errors, one 388 outlier and
18 tail failures across 369 and 387. After refitting the two
long records and adding 380, test 22 pads with 66 fresh strikes.
The 66 comparisons pass in 55 cases. All nine cases for 377 and
all 24 for 462 now pass, with maximum tail errors of 0.739 and
0.317 dB respectively. The outlier on 388 did not recur. In five
cases on 369 and six on 387 the firmware render drops to near
silence after Note Off at 1,450 ms. The worst windows start
1,500–1,950 ms after onset. Program 00 uses decay 99 and passes
for 369. The six affected pads use decay 0. Change only those six
bytes to 99 and replay the 21 development strikes on 369 and 387.
All 21 pass. Maximum tail error falls to 0.732 dB.

Record 18 fresh strikes at 48, 80 and 112 on the six changed
pads. All 18 pass at both ±6 and ±10 ms alignment search ranges.
Maximum note RMS, tail window and dominant octave errors are
0.446, 0.733 and 1.088 dB respectively. The minimum first-window
correlations are 0.9561 for 369 and 0.9247 for 387. The searches
use the same recordings. Across the 60 diagnostic strikes, nine
selected archive entries and four comparison sets (42, 63, 66,
18), all 258 capture hashes are distinct.

Use stock pad settings with effects bypassed for these comparisons.
Apply the measured inverted polarity and +12 dB in floating point.
Record at 44,100 Hz with 512 frames. JACK issued memory locking
and scheduling warnings. The capture receipts report zero XRuns
and dropped MIDI events. Verify 64 frames, four routes and input
sensitivities 28/28 after each of the seven sessions. These offline
level measurements leave timing, stock effects and live acceptance
open.

Replay the same MIDI schedules for the unchanged 48 strikes on
the corrected image. Verify identical audio bytes for the five
complete renders and the first 16 seconds of the mixed 369 run,
including all three program 00 strikes. Combining these 48 cases
with the 18 new ones gives 66/66 within the three level limits at
both search ranges. Maximum errors are 0.482 dB for note RMS,
0.949 dB for tail windows and 1.144 dB for dominant octaves.

### Aligning pitched substitutions in programs 84 and 88 (#490)

For each substitution compare the untouched preset strike to a
second strike on the same pad after selecting the candidate ID.
Bypass effects. Use velocities 48, 80 and 112, gate 1,450 ms and
window 2,900 ms. The archived dry ranking in #486 suggests the
same leader at all available velocities (80 and 112 for sound 516,
all three for the others). Across those eleven observations the
lowest leading attack score is 0.98998 and the highest runner-up
is 0.59703. Use the new substitution pairs to test those leads.

For 510 on percussion pad 11 of program 84, refining only around
the best whole-frame shift chooses the wrong cycle. At 48 and 80
the shifts are +85.0625 and +76.9375 frames, with correlations
0.95577 and 0.95874. Search the existing ±6 ms interval on the
full 1/16-frame grid for each pair and for comparisons of repeated
originals. The two shifts become +5.5 and −2.625 frames, with
correlations 0.99988 and 0.99985. Apply the same search to all
twelve pairs. Minimum attack correlation exceeds 0.99913 and maximum
absolute gain error is below 0.008 dB. The acceptance limits
remain 0.995 and 0.05 dB. Alignment is for waveform comparison
only and does not measure MIDI latency.

With the four assignments packed, capture each pad again at all
three velocities. Use a 1,450 ms gate and 3,200 ms window for 516
and a 650 ms gate and 1,750 ms window for the three shorter sounds.
The 24 substitution strikes, 24 control strikes and 12 independent
test strikes have 60 distinct hashes. Replay the bypass schedules
through firmware 1.02, invert polarity and apply +12 dB in float.
All 12 comparisons pass the three offline level limits at both
±6 and ±10 ms search ranges. Maximum errors are 0.237 dB in note
RMS, 0.225 dB in tail windows and 0.262 dB in dominant octave
levels. The minimum first-window correlation exceeds 0.9806.

Both sessions used 44,100 Hz, 512 frames and inputs 5/6 at
sensitivity 28. JACK emitted memory locking and scheduling warnings.
The capture receipts show zero XRuns and dropped MIDI events. Both
restorations checked 64 frames, four routes and sensitivities 28/28.
Stock effects, live timing and the full preset grid remain open.

### Paired checks on percussion sounds 464–466 (#492)

Use the same-kit substitution schedule on eight pads at 112, 80
and 48. Use a 1,050 ms gate and a 2,450 ms window. At 112 and 80
all sixteen pairs pass. At 48 two pairs on pad 11 fail. Program
04 gives 0.99154 correlation and +0.0894 dB. On 99 the onset bins
start at frames 1,232 and 2,200 of their respective extractions.
The difference exceeds the ±6 ms search interval and the resulting
correlation is 0.05111. Retain both failed measurements. Schedule
two new pairs per affected pad at 48 with a 650 ms gate and a
1,650 ms window, requiring both pairs to pass independently.

For program 90 pad 11 the archived tune estimate of −3 has an
attack score of only 0.1511. Changing the centered strike to −3
on the unit produces a correlation of 0.15007 and gain change of
+0.847 dB. Compare the three new original strikes to the dry
reference for sound 466. Tune 0 ranks first at each velocity.
After normalizing each stereo channel separately, the original
strikes also match program 04 with attack correlations above
0.9984 at all three velocities.
A second control sequence at tune 0 gives 0.99811 attack correlation
and −0.0326 dB gain change. Both sequences recover level 99 and
pan 39. On programs 04 and 78 some later cumulative edits cross
the onset threshold at different times. Their low correlations
do not establish alternate decay or filter settings.

For program 99 pad 11 both repeated low pairs pass with attack
correlations above 0.9997 and absolute gain changes below 0.019 dB.
For 04 the first repeat exceeds the gain limit at +0.10712 dB,
while the second passes at −0.00368 dB. To check whether position
in the recording matters, place a known sound (464 on program 02
percussion pad 12) ahead of 04 in two additional schedules. Keep
the same gate, window and velocity.
Both control pairs exceed 0.99996 correlation. The two following
pairs on 04 give 0.998707 and 0.999634, with gain changes −0.0314
and −0.00277 dB. These runs corroborate ID 466. They do not
identify the cause of the earlier deviations.

Freeze the eight assignments and capture all 24 bypass cases
independently. For 464 and 466 use a 650 ms gate with 1,750 ms
windows. For 465 use a 1,450 ms gate with 3,200 ms windows.
All six cases of 464 and fifteen of 466 pass the three level
checks. On program 99 percussion pad 12 the 48 and 80 strikes
pass. At 112 the 50 ms window starting at 1,600 ms gives
−79.32 dBFS on the left hardware channel and −141.80 dBFS in
the calibrated render. The packed source has already ended.

With the full replacement at 34,500 Hz the release error at
112 falls below 0.518 dB on the same hardware recording, but
all three strikes fail. The note RMS errors exceed 0.88 dB
and dominant octave errors exceed 1.68 dB. Treat this replay
as development evidence. Retain the original attack and splice
the longer source as described in the [Ni reconstruction](sound-rom.md#extending-the-shared-mono-record-ni-for-sound-465-492).
Test the result with 18 new strikes across all six uses, at
the same three velocities, gate and window as the first 465 run.
Include drum pad 10 on program 30 and percussion pad 12 on
programs 35, 62, 85, 90 and 99.

All three new program 99 cases pass, but program 30 at 112
loses its tail after Note Off. The worst error is 63.96 dB at
1,500 ms. Shorten the gate to 250 ms for six diagnostic strikes
at 112 (windows of 2,450 ms). All four programs with decay 0
lose audible tails. Programs 85 and 99 pass with maximum tail
errors below 0.613 dB. Change only those four decay bytes.

Record 18 independent short-gate strikes at 48, 80 and 112 on
all six pads with the revised settings. Replay the previous
long-gate schedule on the same image, keeping the 18 long-gate
recordings as development cases. Replay the 21 original cases
on 464 and 466 and compare output bytes to the original renders.

The output for 464 and 466 is byte-identical. The 18 new
short-gate cases pass, with maximum note RMS, 50 ms tail and
dominant octave errors of 0.413, 0.545 and 0.629 dB. Across the
57 cases including the development replays those maxima are
0.413, 0.606 and 0.631 dB. The ±6 and ±10 ms searches agree.
Apply inverted polarity and +12 dB in floating point as before.

All 213 extracted strikes across these eight sessions have
distinct hashes. Capture at 44,100 Hz and 512 frames, effects
bypassed, OCTA-CAPTURE inputs 5/6 at sensitivity 28. JACK
reported memory locking and scheduling warnings. Capture logs
report zero XRuns and dropped MIDI events. After each session,
verify 64 frames, four routes and sensitivities 28/28. These
offline level comparisons leave live timing and stock effects
open.

### Comparing quiet strikes on percussion pad 11 (#494)

Test sound 422 against the original assignments in programs
19, 32, 34, 52, 93, 94 and 96. Use the same-kit substitution
schedule at 112, 80 and 48, with effects bypassed, 450 ms gates
and 1,350 ms windows. Aligning to each strike's own threshold
crossing first gives four failures in 21 pairs. The crossings
differ by more than the ±6 ms alignment range.

| Program | Velocity | Factory crossing | Edited crossing | Independent correlation | Shared correlation |
| --- | --- | --- | --- | --- | --- |
| 32 | 80 | 2,684 | 2,288 | 0.09216 | 0.99979 |
| 94 | 80 | 2,596 | 2,244 | 0.08729 | 0.99968 |
| 32 | 48 | 2,420 | 2,860 | 0.08278 | 0.99982 |
| 96 | 48 | 2,332 | 2,640 | 0.11662 | 0.99962 |

Crossings are frames from the start of each extracted strike,
including 441 frames of pre-roll. For pairs in one recording,
`tools/pad_index_probe.py compare MANIFEST --shared-onset` starts
both 60 ms attack windows at the earlier crossing relative to
the scheduled note. Require both crossings to fall within the first
window even after allowing for the alignment margin. Preserve both
detections and the common start in the result. Compare on the
same ±6 ms, 1/16-frame grid. Keep independent onset detection
for the separate indexed dry references.

Across all 21 pairs, the minimum attack correlation exceeds
0.9994 and the largest absolute gain change is below 0.005 dB.
The four cases above each align within two frames on the shared
grid. This test compares recorded waveforms. Retain the original
timing evidence for onset and live qualification.

For programs 65, 71 and 72, record nine additional dry strikes
at tune 0 with a 750 ms gate and 1,850 ms window. An initial
threshold-based search misses the leader for 65 at 112 and
cannot locate an attack on one archived reference at 48. Repeat
the full search using the same fixed time origin for all three
programs. Compare each strike against all 583 drum and percussion
IDs at the same velocity. Set the center of the alignment margin
to frame 2,156 in a 512-frame extraction, just ahead of the
observed 2,244-frame crossings. For archived references advance
the position by three times the excess JACK period over 512
as in #486. Use the full fractional grid for every candidate.

Sound 422 leads all nine searches. The minimum first-window
correlation is 0.99865 and the strongest runner-up reaches only
0.11208. Use these as candidate rankings. Collect separate
substitution pairs with the same schedule as the first seven
programs to check identity on the device.
All nine additional substitution pairs pass with shared windows.
The lowest attack correlation is 0.99782 on program 65 at 48,
where the threshold crossings are 1,408 frames apart but the
best shared-grid shift is only 18.25 frames. Gain changes stay
below 0.018 dB in magnitude.

Use `tools/pad_controls.py --analyze LOADER --shared-onset` on
the six-strike sequences from #492. Compute a separate shared
start for each adjacent pair. This keeps the normalized mix fit
and each later control comparison independent of the other
edits. For 94 and 96 the first tune-0 probes correlate below
0.11 after the pitch change. Rank a new tune against the indexed
recordings at 112 and 48 and test each proposed value in a new
six-strike sequence. Setting +2 on 94 gives 0.99851 correlation
and setting −4 on 96 gives 0.99951. The level and pan fits from
the original and repeated sequences agree.
For 71 and 72 the pitch ranking suggests +2 at all three
velocities. Setting tune 0 on the centered strikes gives attack
correlations 0.09937 and 0.10020. The new +2 sequences give
0.99865 and 0.99866, with the same level and pan fits as before.

Freeze the ten assignments and record two independent groups
of 15 strikes at 48, 80 and 112. Use 650 ms gates and 1,650 ms
windows. Compare with firmware 1.02, effects bypassed and board
calibration of inverted polarity and +12 dB. Use independently
detected onsets for hardware and emulator playback.
All 30 cases meet the three offline level limits at both ±6
and ±10 ms search ranges. Maximum errors are 0.383 dB for note
RMS, 0.558 dB for the tail and 0.817 dB for dominant octave
levels. Waveform similarity is lower on the transposed strikes.
Minimum first-window correlation is 0.92433 on 72 at +2 versus
0.98906 across the six programs at tune 0. The level checks
alone cannot establish phase or timing equivalence.

The four sessions yield 183 distinct strike hashes across 60
substitution strikes, nine dry observations, 84 cumulative control
strikes and 30 independent comparisons. Record at 44,100 Hz and
512 frames on inputs 5/6 at sensitivity 28. JACK emitted memory
locking and scheduling warnings. The capture receipts show zero
XRuns and dropped MIDI events. Verify 64 frames, four routes
and sensitivities 28/28 after every session. Stock effects and
live qualification remain open.

### Checking rival substitutions across velocities (#496)

Run `tools/pad_index_probe.py resolve-grid` with one `--runs`
group per velocity. Supply one manifest per rival sound within
each group. Use the same pads and candidates at each velocity.
Include 48, 80 and 112. Additional velocities can distinguish
sounds that share a waveform across those three strikes. Reject
reused strike hashes, incomplete groups and mismatched pads.
Use the schedule, preamp and raw recording checks from the
single-velocity comparisons.

For each pad and velocity, require every pair of unmodified
strikes to correlate at least 0.995 and agree within 0.05 dB.
Require a single candidate to meet both conditions against the
factory pad at every tested velocity. For every other candidate
require at least one velocity with correlation at or below
0.98, or correlation of at least 0.995 with absolute gain change
at least 0.5 dB. Do not infer a winner from a marginal miss.
Retain the individual measurements and waveform-only decisions
in the comparison report.

Test programs 05 and 25 together, then programs 42, 45 and 65.
Use 1,250 ms gates, 2,600 ms windows and effects bypassed for
the standard velocities. Program 05 percussion pad 12 reproduces
457 at all three velocities. At 80 and 112, replacing it with
458 preserves the attack shape but raises the level by 10.84
and 10.85 dB. At 48 the correlation falls to 0.520. Program 25
drum pad 4 reproduces 187. Substituting 188 gives correlations
below 0.741 at all three velocities.

At velocity 112, programs 42 and 65 both reproduce the level of
351. Substituting 349 lowers the level by 8.81 to 8.82 dB and
352 raises it by 5.20 dB. However, at velocity 48 the correlations
with 351 are 0.99391 and 0.99484. In program 42 even two original
strikes correlate at only 0.99051. Leave both pads unresolved.
The preliminary firmware renders at velocity 112 also miss the
note level limit by about 0.063 dB in both programs.

Repeat the three-way substitutions at velocity 127 with 1,550 ms
gates and 3,300 ms windows. Program 45 drum pad 11 now separates
376 (0.99945 correlation) from 371 (0.67734) and 372 (0.44655).
At velocity 80, however, 376 changes the level by +0.05310 dB.
The two detected onsets agree, so using a shared onset gives the
same result. Keep this pad unresolved as well.

Compare six fresh bypass strikes against firmware 1.02 using
the [two new assignments](sound-rom.md#multi-velocity-substitutions-in-programs-05-and-25-496).
Use 1,500/3,100 ms gate/window for 05 and 550/1,450 ms for 25.
All six pass the three level checks with both ±6 and ±10 ms
alignment searches. Maximum errors are 0.26930 dB for note RMS,
0.26474 dB for the tail and 0.26383 dB for the dominant octave.
The minimum first-window correlation is 0.96948. All tails are
complete. The 138 distinct hardware strikes including development
captures have zero XRuns or lost MIDI at 44.1 kHz and 512 frames.
JACK returned to 64 frames with four routes and input sensitivities
28/28. This offline comparison leaves LIVE and full-kit audio open.

### Single-candidate substitutions across six programs (#498)

Screen the dry factory attacks against indexed sounds 1–583.
Align the MIDI-relative windows for the capture period, rank
all indices, refine the first 15 with fractional alignment and
keep candidates above 0.90 correlation in any available standard
velocity. Use this screen only to propose an index. A matching
replacement cannot prove that every other sound is distinct.

Run `pad_index_probe.py corroborate --shared-onset` on the nine
manifests from the following three groups at 48, 80 and 112.
For each pair, play the factory pad, replace just its index and
play again with effects bypassed. Require verified MIDI schedules,
matching preamps, distinct strike hashes across the entire set,
one proposed index per pad and all three velocities. Every pair
must meet the 0.995 correlation and 0.05 dB absolute gain limits.

| Program | Pad | Index | Gate/window ms | Min correlation | Max absolute dB |
| --- | --- | ---: | --- | ---: | ---: |
| 14 | drum 5 | 182 | 550/1500 | 0.99981 | 0.00104 |
| 40 | percussion 5 | 511 | 550/1500 | 0.99984 | 0.00342 |
| 14 | drum 11 | 389 | 1550/3100 | 0.99906 | 0.01795 |
| 40 | drum 11 | 391 | 1550/3100 | 0.99983 | 0.00388 |
| 63 | drum 11 | 391 | 1550/3100 | 0.99761 | 0.05074 |
| 52 | drum 11 | 389 | 2750/4600 | 0.99689 | 0.04752 |
| 69 | drum 6 | 192 | 2750/4600 | 0.99963 | 0.00205 |
| 83 | drum 8 | 539 | 2750/4600 | 0.99930 | 0.01762 |

Leave program 63 unresolved. At 48 the gain change exceeds
the limit even though the waveform matches. In development
renders of program 40 the original 416 ms stereo source for
391 ends before the hardware signal. At velocity 112 the
1,150 ms window still measures −78.75 and −77.34 dBFS.

Test the [repacked sources](sound-rom.md#stereo-tail-for-sound-391-and-shared-source-for-355-498)
with the same timing groups for the seven new assignments.
Include drum pad 12 in 06 and 69 and percussion pad 5 in 37
with 650 ms gates and 3,500 ms windows. After the first
27-strike comparison exposed the short 355 tail in program 69,
exclude all 27 strikes from the final comparison. Check 30 fresh
bypass strikes against offline firmware 1.02 with the calibrated
board polarity and gain. With both ±6 and ±10 ms alignment,
all 30 pass the three level limits. Maximum note RMS, tail and
dominant octave errors are 0.27308, 0.95737 and 1.07577 dB.
The largest tail error is close to the 1 dB limit. The first
window correlation drops to 0.72641 on sound 389 in program
52. Waveform fidelity needs further work even where levels pass.

The 28 capture runs contain 183 distinct usable strikes, with
zero XRuns and zero lost MIDI events at 44.1 kHz and 512 frames.
All 30 final strikes have complete tails. JACK returned to 64
frames with four routes and both input sensitivities at 28.
These measurements leave LIVE and full factory-kit audio open.

### Repeated substitutions in programs 42, 45, 63 and 65 (#500)

Use the gain and waveform separation from #496 for the rivals
and #498 for the single candidate in program 63. The earlier
individual strikes remain inconclusive under the original test.
For a separate repeatability test, acquire six factory/replacement
pairs per pad at each of 48, 80 and 112, with a 1,250 ms gate and
a 2,600 ms window. In each run play all four programs in order.
Use the following substitutions with effects bypassed.

| Program | Drum pad | Index |
| --- | ---: | ---: |
| 42 | 10 | 351 |
| 45 | 11 | 376 |
| 63 | 11 | 391 |
| 65 | 10 | 351 |

Run `tools/pad_repeats.py --offset-frames 1536` with the
18 extracted manifests in capture order. Verify the raw stereo
audio, strike hashes, MIDI schedules, plan hashes, capture
receipts, preamps and balanced repetitions. Start the first
60 ms comparison three 512-frame periods after Note On. This
keeps the start independent of amplitude crossings. In two
of the six soft factory strikes in 42, the threshold detector
missed the attack. Pre-roll RMS including DC was near −80 dBFS
while the variation around the mean was near −97 dBFS.

Subtract the pre-roll mean per channel before applying the
zero-phase 20 Hz high-pass from `pad_source.remove_rumble`
to the first half second. Require attack power above both
−80 dBFS and 16 times the pre-roll variance. Align stereo pairs
on the full fractional grid within ±6 ms with no gain scaling.
Compare every filtered pair and each strike against the first
strike of its own group. Average the factory and edited clips
separately after alignment. Compare the first three against
the last three for each group and the two full means against
each other. Also compare the two means without the high-pass.
Require at least 0.995 attack correlation and at most 0.05 dB
absolute gain error in every check. This tests reproduction
by the proposed sound, leaving the exclusion of other indices
to the substitution evidence.

Across all 144 strikes the minimum correlation among the
required checks was 0.996478 (program 42 at 48). The largest
absolute gain difference was 0.021019 dB (unfiltered means in
program 63 at 48). The latter pair of means gave 0.00077 dB
after the high-pass. These results include all six repetitions
at every velocity.

#### Stock playback diagnostic

Use the [same packed image](sound-rom.md#routing-all-standard-program-targets-500)
for an additional stock run with no bypass. Compare the four
newly assigned pads with the archived stock batches for each
program and velocity, at 250 ms gates and 2,600 ms windows.
Check the selected strike against its raw capture and the gate
against its original schedule. The archive used separate
program/velocity batches. The diagnostic firmware run selected
the twelve targets in a shorter sequence, so it does not
reproduce the full preceding effect history.

All twelve stock comparisons miss the 0.5 dB note RMS limit.
At velocity 112, calibrated emulator levels in the first 60 ms
relative to the hardware are as follows.

| Program | Left dB | Right dB | Absolute note RMS error dB |
| --- | ---: | ---: | ---: |
| 42 | −11.95 | −11.95 | 12.99 |
| 45 | −10.27 | −10.86 | 9.97 |
| 63 | −17.16 | −17.24 | 16.07 |
| 65 | −11.16 | −11.16 | 11.72 |

The stock signal chain and program parameters require separate
investigation. Do not absorb these differences into the dry PCM
or mark FACTORY-KITS complete.

#### Independent bypass measurements

Use 2,250 ms gates and 3,800 ms windows on drum pad 10 in
programs 35, 42, 48 and 65. Use 1,550 ms gates and 3,100 ms
windows on drum pad 11 in programs 45 and 63. Compare 18
fresh strikes against offline firmware 1.02 at velocities
48, 80 and 112. All pass the three level limits at both ±6 and
±10 ms alignment. Maximum errors are 0.36722 dB for note RMS,
0.68127 dB for the tail and 0.38031 dB for the dominant octave.
The minimum first-window correlation is 0.93019. All 18
hardware tails are complete. The 162 distinct hardware strikes
including the paired runs have no XRuns or dropped MIDI events
at 44.1 kHz and 512 frames. JACK returned to 64 frames, four
routes and both input sensitivities at 28. LIVE remains open.

### Master effect switches (#502)

Use `tools/pad_effects.py plan` with `--pad 42 drum 10`,
`--pad 45 drum 11`, `--pad 63 drum 11` and `--pad 65 drum 10`.
Use velocity 112, a 250 ms gate and a 3,600 ms window. First
capture stock. Repeat with all three effects disabled, then
disable reverb, compressor and EQ individually. Finally disable
each of the three possible pairs and repeat stock. Repeat
`--disable` for each affected switch. A kit reload before every
probe retains the same settling time even without a switch edit.

Run `tools/pad_effects.py compare` on the nine extracted manifests
in this order. Check each strike against the recorded MIDI schedule
and raw audio. All 36 strikes are distinct. The repeated stock
attacks correlate at 0.99943 or better with gain changes below
0.001 dB. The table gives measured stereo attack changes in dB
relative to stock over the first 60 ms.

| Disabled | 42 | 45 | 63 | 65 |
| --- | ---: | ---: | ---: | ---: |
| All | −12.054 | −10.409 | −16.891 | −11.286 |
| Reverb | −0.019 | −0.001 | −0.001 | +0.001 |
| Compressor | −8.957 | −8.001 | −7.996 | −7.999 |
| EQ | −11.943 | −10.417 | −16.888 | −11.286 |
| Reverb and compressor | −9.016 | −8.002 | −7.996 | −7.997 |
| Reverb and EQ | −12.061 | −10.424 | −16.912 | −11.289 |
| Compressor and EQ | −11.946 | −10.411 | −16.894 | −11.289 |

Replay the same nine schedules with firmware 1.02 and image
`5c5d366f`. The emulator has the same timestamped SPORT trace
and rendered WAV for every setting. Stock note RMS errors of
13.005, 9.993, 16.087 and 11.732 dB reproduce the earlier
discrepancy even after matching the program selection sequence.

With reverb off, setting property 25 to zero reduces hardware
attack levels by 9.001, 8.002, 7.996 and 8.003 dB respectively.
Writing 9, 8, 8 and 8 instead reproduces the original attacks
within 0.0012 dB and with at least 0.99986 correlation. This
measures the makeup term on these strikes. It cannot determine
the dynamics at other input levels. With reverb and compressor
off, clearing EQ gains 28, 30, 33 and 36 together reproduces
full bypass within 0.0044 dB. Clearing them individually shows
that 30 changes the attack of 42 by −1.91 dB, 33 changes 65 by
−3.10 dB and 36 changes 63 by −5.90 dB.

#### Isolated makeup gain test

With the [diagnostic effect records](sound-rom.md#isolating-compressor-makeup-gain-502),
stock note RMS errors fall to 4.007, 1.994, 8.088 and 3.733 dB
respectively. All still exceed the limit. For a separate test
disable reverb and set the four EQ gains to zero on both paths,
leaving compressor enable and gain untouched. Capture fresh
strikes at 48, 80 and 112 with the same gate and window. All
twelve pass note RMS and dominant octave limits with maximum
errors of 0.339 and 0.378 dB. Four pass the tail limit. All
six 351 tails and the loudest 376 and 391 tails fail. For
example, the left channel of 65 at velocity 112 still reaches
−77.01 dBFS at 2,250 ms after Note On while the emulator is
already silent there. Repeat after revising the sources.

All 76 distinct hardware strikes including the parameter probes
were usable with zero XRuns or lost MIDI at 44.1 kHz and 512
frames. After each batch JACK returned to 64 frames with four
routes and sensitivities 28/28. The offline measurements leave
FACTORY-KITS, AUDIO and LIVE open.

#### Amplified tail retest (#504)

Replay the same ten MIDI schedules on #502 and the
[longer diagnostic sources](sound-rom.md#extending-amplified-tails-504).
Use independent stereo strikes at velocities 48, 80 and 112
for both comparisons. Apply the same polarity inversion and
12 dB calibration to both offline renders. Check the note RMS,
worst audible 50 ms block and dominant octave against the
0.5, 1 and 1.5 dB limits. Repeat alignment at ±6 and ±10 ms.

With reverb off, EQ gains zero and compressor gain active,
use the four pads from #502, a 250 ms gate and 3,600 ms
window. The previous bank passes four of twelve on the new
captures. All twelve pass after extending the sources.
Maximum errors are 0.257, 0.949 and 0.598 dB respectively.
The closest result is the right channel of program 63 at
velocity 112, 1,600 ms into the tail. This leaves little
margin for the factory EQ.

For bypass, test each affected pad at all three velocities.
Use these gates and analysis windows in milliseconds.

| Indices | Gate | Window | Strikes |
| --- | --- | --- | --- |
| 359, 373, 390 | 650 | 3300 | 21 |
| 351, 391 | 2250 | 3800 | 18 |
| 371, 376 | 1200 | 3100 | 45 |

Both banks pass only two of 21 on 359, 373 and 390.
The firmware output becomes silent while the hardware
still has audible energy. Sharing the louder PCM on 359
also raises the absolute note error at velocity 48 in
71, 75 and 76 from 0.459–0.481 to 0.643–0.664 dB.
Revisit the duration and level of these sources before
accepting the substitutions.

Both banks pass 17 of 18 on 351 and 391. At velocity 48
in program 48 the detected onset difference is about 78 ms
instead of the roughly 34 ms measured on the other strikes.
The new source gives first-window correlation 0.219 and
1.722 dB tail error at ±6 ms. As a diagnostic, center the
hardware search 34 ms after the firmware onset relative
to MIDI. Correlation rises to 0.978 and tail error falls
to 0.241 dB. Keep the original failure in the count until
the onset detector is independently validated.

On 371 and 376 the previous image passes 44 of 45 strikes.
The longer sources also recover program 00 at velocity 112,
passing all 45 strikes with
maximum errors of 0.286, 0.501 and 0.140 dB. Overall the
diagnostic image passes 64 of 84 bypass strikes with either
alignment range. All 96 validation strikes and 40 new dry
strikes were usable at 44.1 kHz and 512 frames with zero
XRuns and zero lost MIDI events. JACK returned to 64 frames
with four routes and sensitivities 28/28. The offline tests
leave stock processing, AUDIO and LIVE open.

#### Isolated EQ and stock replay (#506)

Use the [candidate EQ records](sound-rom.md#estimating-factory-eq-bands-506)
on the four #502 pads. First check the model at velocity 112
on hardware with properties 1 and 20 zero. Record four
schedules with these additional edits applied separately.

* Set gains 28, 30, 33 and 36 to (8, 3, 4, 3), (3, 0, 0, 4),
  (5, 0, 6, 12) and (5, 0, 6, 12) in program order.
* Set frequencies 27, 29, 32 and 35 to (80, 5600, 8500, 11100),
  (200, 500, 2500, 9700) and (75, 500, 5500, 10100) for
  the final two programs.
* Repeat the frequency edits with 31 and 34 both set to 1.
* Repeat with 31 and 34 both set to 10.

Compare stereo power against the EQ-only schedule in #502.
On 42 the 7–9 kHz difference stays under 0.01 dB with Q
property 1 and reaches 4.19 dB with 10. On 63 and 65 the
frequency edits with Q property 1 raise 400–1000 Hz power
by over 4.5 dB. These probes leave the original gains in
place. The candidate image explicitly zeros the first peak
on those programs. Its nominal frequency is a placeholder.

Capture new stock and EQ-only strikes at velocities 48, 80
and 112, 250 ms gates and 3,600 ms windows. Replay each
schedule with #504 and #506. At 112 add a separate schedule
with just reverb disabled and one with all three switches
disabled. Invert polarity and apply 12 dB to both firmware
renders. Compare note RMS, audible 50 ms blocks and both
dominant octave windows.

Stock improves from zero of twelve to six of twelve. All
three velocities pass on the tested pads of 42 and 45.
Maximum errors fall from 7.907, 9.141 and 15.366 dB to
0.680, 3.719 and 1.501 dB. On 63 all velocities miss the
note level. On 65 velocities 48 and 80 miss it and 112
misses the tail. The octave error of 1.5007 dB on 65 at
48 also exceeds the limit before rounding.

At velocity 112 the #506 stock and reverb-disabled SPORT
traces match byte for byte. The latter passes two of four.
The 63 tail error remains 3.788 dB without reverb and drops
to 0.802 dB with compressor also off. All four bypass
strikes pass. Inspect the high-frequency content of the
source recordings and the amplified noise floor on 63
and 65 before tuning compressor dynamics.

Across all three velocities EQ-only improves from zero of
twelve to seven of twelve. Maximum errors are 0.676, 0.890
and 1.515 dB. All 16 parameter probes and 32 independent
validation strikes were usable with zero XRuns and lost
MIDI events at 44.1 kHz and 512 frames. After each batch
JACK returned to 64 frames with four routes and sensitivities
28/28. These offline diagnostics leave FACTORY-KITS, AUDIO
and LIVE open.

#### Source precision and spectral correction (#508)

Reserve the #506 stock strikes for development. Build the
[revised 351 and 391 sources](sound-rom.md#preserving-detail-under-the-factory-high-shelf-508)
before capturing fresh references. Compare #506 and #508
on the same schedules at velocities 48, 80 and 112. Require
disjoint clip hashes from the dry repeats and previous
validation recordings. Use the same calibration, 50 ms
blocks and dominant octave tests as in #506. Repeat the
fractional alignment at ±6 and ±10 ms.

Use drum pad 10 in 42 and 65 and drum pad 11 in 45 and 63
for two sets of twelve strikes, each with a 250 ms gate and
3,600 ms window. Keep 45 as an unchanged control. For flat
EQ use the #504 profile with compressor makeup gain active.
For stock reload each program without any parameter edits.

| Profile | Bank | Pass | Max note dB | Max tail dB | Max octave dB |
| --- | --- | --- | --- | --- | --- |
| Flat EQ | #506 | 12/12 | 0.257 | 0.915 | 0.602 |
| Flat EQ | #508 | 12/12 | 0.176 | 0.504 | 0.539 |
| Stock | #506 | 6/12 | 0.679 | 3.755 | 1.506 |
| Stock | #508 | 12/12 | 0.451 | 0.781 | 1.267 |

The stock results cover one pad in each of four programs.
Residual spectral differences remain. For example at 112
on 63 the first 300 ms still lack about 2.4 dB in the
17–19 kHz band. On 65 at 112 the first 60 ms minimum
channel correlation is only 0.840. Passing the three level
tests does not establish waveform identity.

For bypass, include all six pads using these sources. Test
351 on drum pad 10 of 35, 42, 48 and 65, and 391 on drum
pad 11 of 40 and 63. Use a 2,250 ms gate and 3,800 ms window.

Both images pass all 18 bypass strikes at either alignment
range. The revised sources have maximum errors of 0.182,
0.492 and 0.540 dB. As a separate onset check, center
the ±6 ms search three 512-frame periods after hardware
Note On and 1 ms after the firmware event. Subtract each
pre-roll mean and high-pass at 20 Hz for the alignment
search. Both images again pass all 18. The previous late
onset in 48 at velocity 48 did not recur on this recording.

All 42 captures were usable with zero XRuns and lost MIDI
events at 44.1 kHz and 512 frames. JACK returned to 64 frames
with four routes and sensitivities 28/28. The measurements
are offline and leave LIVE, FACTORY-KITS and AUDIO open.

#### Bandwidth of the loud 351 strike (#510)

Use the #508 stock recording at velocity 112 for rate
selection. Fit 2,940 ms with the same dry repeats, 20 Hz
high-pass, layer level 70 and gain 6.403496339542157 dB
at each candidate rate. Compare the first 60 ms minimum
channel correlation on the original firmware.

| Stored Hz | Program 42 | Program 65 |
| --- | --- | --- |
| 16200 (#508) | 0.94326 | 0.83902 |
| 26500 | 0.99226 | 0.94133 |
| 34500 | 0.99773 | 0.98504 |
| 43403 | 0.99942 | 0.99884 |

Reduce the last candidate's gain by 0.31 dB to compensate
for the measured excess in both programs. Use the
[shared source and final rate](sound-rom.md#high-velocity-bandwidth-on-351-510)
for independent validation. Repeat the #508 stock schedule
on all four pads at 48, 80 and 112. Both banks pass all
twelve level comparisons. At 112 the new 42 and 65 attack
correlations are 0.99955 and 0.99882. Respective maximum
audible block errors fall from 0.730 and 0.766 dB to
0.093 and 0.104 dB.

Use 2,300 ms gates and 4,200 ms windows for bypass. On
drum pad 10 in 35, 42, 48 and 65 at 112 the minimum attack
correlation rises from 0.96043 to 0.99963. Maximum note,
tail and dominant octave errors fall from 0.106, 0.492
and 0.541 dB to 0.012, 0.084 and 0.016 dB.

Also compare percussion pad 12 of 46 at 48, 80 and 112.
Both banks pass at 48. At 80 the revised note error drops
from 0.245 to 0.228 dB but both renders become silent
too soon after Note Off. The right hardware channel is
still at −79.52 dBFS at 2,750 ms. At 112 the unchanged Lh
also fails the tail check at 2,700 ms. Investigate Note Off
and the source lengths before accepting this pad.

The twelve dry and nineteen validation strikes were usable
at 44.1 kHz and 512 frames with no XRuns or lost MIDI.
After both batches JACK returned to 64 frames, four routes
and sensitivities 28/28. These offline comparisons leave
AUDIO, FACTORY-KITS and LIVE open.

#### Separating gate and source duration (#512)

Use program 26 drum pad 11 (373), program 46 percussion
pad 12 (378) and program 75 drum pad 11 (359). Bypass master
effects. Capture velocities 80 and 112 with a 250 ms gate,
then a 3,600 ms gate, both with 4,700 ms windows. Replay
each schedule using #510, the [six-byte decay edit](sound-rom.md#restoring-factory-decay-and-shared-levels-512)
and the final #512 reconstruction.

| Bank | Short gate | Long gate |
| --- | --- | --- |
| #510 | 0/6 | 2/6 |
| Decay 99 only | 2/6 | 2/6 |
| Decay and longer sources | 6/6 | 6/6 |

The decay edit alone reproduces the #510 long-gate SPORT
trace byte for byte under **both** schedules. Both 46
velocities now pass. On 26 and 75 the same tail blocks
remain missing with either gate. The right channel on 26
at velocity 112 still reaches −77.44 dBFS at 2,550 ms
while LZ lasts only about 1,866 ms. With the source changes
the short and long SPORT traces again match each other.
For four further checks at 112 use drum pad 11 of 02, 04,
23 and 70 with a 250 ms gate and 4,200 ms window. All four
fail on #510 and pass on #512.

Freeze the resulting image before recording the following
15 pads. Test 48, 80 and 112 on each with a new 750 ms gate
and 4,200 ms window. Compare both images against each
strike with the same calibration and ±6 and ±10 ms
fractional alignment searches.

| Sound | Programs | Pad |
| --- | --- | --- |
| 359 | 71, 75, 76 | Drum 11 |
| 373 | 25, 26, 41 | Drum 11 |
| 374 | 02, 04, 23, 61, 70 | Drum 11 |
| 378 | 46 | Percussion 12 |
| 387 | 15, 16 / 49 | Drum 12 / Drum 11 |

For a separate regression check replay the earlier #504
650 ms schedules and the #510 2,300 ms percussion test.
On 359 the nine old failures now pass. On 373 the pass
count rises from two to nine of nine, and on 378 from one
to three of three. The three 390 failures in the same
#504 batch remain unchanged. Keep the archive comparisons
separate from the fresh 750 ms results.

On the 45 fresh strikes the pass count rises from 14 to
45 with both alignment ranges. The worst errors are 0.292
dB for note RMS, 0.614 dB for the audible tail and 0.100 dB
for dominant octave. The minimum first-window channel
correlation is 0.99744 or better on the refitted sources.
The retained Lh on 378 at 112 has correlation 0.93057.
Keep the remaining waveform difference open.

All 95 distinct strikes including training, dry fits and
level comparisons were usable with zero XRuns or lost MIDI
at 44.1 kHz and 512 frames. Each batch restored 64 frames,
four routes and sensitivities 28/28. The offline bypass
checks leave stock effects, other velocities and LIVE open.

### Tuned tails and independent velocity checks (#514)

Compare images `d6b2b3e0` and `11e9f424` on the same fresh
effects-bypassed drum pad 11 recordings for programs 39, 46,
62 and percussion pad 12 on 46. Use velocities 48, 80 and 112,
a 750 ms gate and a 4,700 ms window. The earlier image passes
six of twelve level, tail and dominant-band checks. Its tails
end early on 39 and 62 at all three velocities. The new image
passes twelve of twelve with maximum absolute differences of
0.311 dB for note RMS, 0.592 dB for audible tail and 0.131 dB
for dominant octave (upper bounds rounded up).

Check drum pad 11 on 39 and 46 again at velocities 64, 96,
106, 107 and 120 with 1,400 ms gates. All ten pass the same
three checks, including both sides of the transition. Maximum
differences are below 0.270, 0.508 and 0.081 dB respectively.
Both alignment searches give the same pass counts. Minimum
first-window channel correlation across all 22 is 0.9367.
Waveform differences remain. Stock effects and LIVE are open.

Verify the 163 distinct hardware strikes including development
data against the original raw captures. All were usable with
zero XRuns and dropped MIDI events at 44.1 kHz and 512 frames.
Each batch restored 64 frames, four routes and gains 28/28.
The firmware replays had no clipped samples or unpaired words.

### Screening complete stock sessions (#516)

Use `preset_coverage.py` with the capture root and default grid.
Pass its JSON to `stock_replay.py prepare STOCK DIRECTORY` to
generate one firmware MIDI stream per original session. Keep
the entire session including unselected events. The output
lists each directory and its stop cycle. For each directory
run the original 1.02 firmware with the same aligned sound ROM,
`--midi-in DIRECTORY/events.txt`, the printed `--stop-cycle`
and `--sport-out DIRECTORY/sport.txt`. Use that session's
directory for each path. Render with the defaults of
`render_sport.py` to `audio.wav` and save its JSON as
`render.json` there. Keep separate directories for different
images. Verify the ROM and executable hashes in the run log
before comparing. The SPORT trace alone cannot identify the
input ROM.

For direct WAV scoring, use `--wav-out DIRECTORY/audio.wav`
and save the emulator's combined output to
`DIRECTORY/emulator.log`. Pass `--native-wav` to
`stock_replay.py score`. The log supplies the first SPORT0
cycle, number of words, PCM frame count, clipped sample
count and reached cycle. Scoring checks all five against
the prepared run and the WAV header. The MIDI schedule and
the comparison metrics use the same paths as trace scoring.

On the program 32 bass probe and the nine-strike Rock01
holdout, the direct WAV and decoded SPORT versions have
identical file hashes and strike scores. The WAVs use 4.0
and 8.7 MB respectively. The corresponding SPORT traces
use 27.3 and 75.2 MB. CPU time is comparable on these two
sessions, including trace decoding.

Start the 313 original schedules on `282bd11c` with
direct WAV scoring. Keep the 488 measurements already
completed on `0ce9ccca` with their original ROM receipt.
The new comparison uses a separate result directory
and records the executable and ROM hashes for every
completed session.

Use `stock_replay.py score STOCK DIRECTORY` to compare the
selected strikes to OCTA-CAPTURE 5/6. Verify original raw
samples, extracted clips, MIDI selection, period, sensitivities
and the full rendered frame count. Apply inverted polarity and
+12 dB in floating point. Use one common stereo alignment from
the attack for the entire note, the causal 20 Hz high-pass,
50 ms blocks split at release including the last partial block,
and the two 60 ms dominant octave windows. Keep the raw timing
difference. An inaudible second correlation window supplies no
shape evidence. Count missing and unresolved rows separately.
The three level and spectrum checks do not establish pitch,
timing, independent holdout provenance or LIVE compliance.

The baseline for image `11e9f424` contains 8,100 distinct
selected strikes in 313 sessions spanning 21,233 seconds.
All selected clips match their source frames. The 44.1 kHz
recordings include 6,854 selected takes at 512 frames, 1,244
at 1,024 and two at 64. Both preamps were at 28 throughout.

The complete rerun on `74611541` covers all 8,100 selected
strikes at 44.1 kHz. Of these, 8,098 yield measurements and
3,148 meet all three limits. The measured strikes include
2,437 note RMS failures, 4,751 tail failures and 1,732
dominant-band failures. These categories can overlap.
Rock01 and Metal46 yield 55 and 24 passes out of 81 each.
The comparison finds no firmware attack above the pre-roll
on program 41 drum pad 12 at velocity 48 and program 48
percussion pad 12 at velocity 80. Record both pads again
at all three velocities, with the factory effects enabled
and bypassed. All twelve new takes are usable at 44.1 kHz
and 512 frames, with zero XRuns and no dropped MIDI events.
In the separate stock replay on `73a59702`, program 41
drum pad 12 is measurable at all three velocities and
still misses the note and tail limits. Program 48
percussion pad 12 is measurable at velocity 48 and
remains unresolved at velocities 80 and 112.

The preserved SPORT waveform contains all three attacks
on program 48. Its calibrated pre-roll has a steady offset
near −68 dBFS left and −63 dBFS right. Subtract each
channel's pre-roll mean when estimating the attack threshold
and measuring onset power. Replay the comparison with the
same rendered and recorded audio. All three velocities on
program 48 percussion pad 12 then pass. The maximum note,
tail and dominant-band errors round up to 0.148, 0.321
and 0.050 dB. Program 41 drum pad 12 still misses the
note and tail limits at all three velocities.

#### Separating routing and kit gain

Run `stock_routes.py STOCK CAPTURES` to match each velocity-80
take to an unedited pad with all three effects disabled. Verify
the bypass writes after kit selection, both raw recordings and
the note schedules. The 2,700 bypass strikes span 163 sessions.
With effects enabled, first-window gain rises by at least 2 dB
on 1,200/1,200 drum strikes, 300/300 bass strikes and 851/1,200
percussion strikes. This is a routing diagnostic. Differences
in waveform, reverb and attack detection can also affect gain.
Avoid deriving an EQ curve from these ratios alone.

In 70 programs all percussion pads exceed that threshold.
In 28 programs all twelve stay within 0.5 dB with attack
correlation at least 0.985. On 48 this holds for eleven pads.
Pad 12 needs another check (−0.633 dB, correlation 0.846).
In 52 only percussion pad 11 stays near unity (+0.025 dB,
correlation 0.99983).

Use `kit_effects.py plan DIRECTORY MODE` for each of `eq`,
`chain` and `dry`. The schedule puts multisample 191 on drum
pad 1, keeps the kit master gain, routes through the EQ bus
and disables reverb. It resets the kit between probes. Compare
the three extracted manifests in that order with
`kit_effects.py compare`. Each kit's compressor comparison
uses that kit's own EQ-only reference. Relative correlations
against 42, 45 and 63 test existing EQ candidates on the same
broadband input. A single input cannot establish the entire
compressor response.

The initial eight-kit run used 00, 01, 02, 03, 42, 45, 63
and 65. All 24 strikes were usable. The compressor raises
the first 60 ms by 9.010 dB in 42 and 7.996–8.004 dB in the
others. For 00, 01 and 02, both EQ-only windows correlate
above 0.999 with 45. For 03 neither window reaches 0.985
against any of the three references.

#### Effect state at program selection

Build an experimental image from `11e9f424`. Select EQ/compressor
record 2 in the drum/percussion headers of 00, 01 and 02.
Set `mix_eq` to 1 on every drum pad and bass pad of those
programs and on the percussion pads of 01 only. Leave bass
headers unchanged. The aligned image has SHA-256
`9ca0b1058c734fd627fce5b615ec4ed2faf3c1fb1206a8a19d8d44fe2148d89a`.
With the original MIDI streams the three velocity-112 sessions
produce exactly the baseline SPORT trace hashes. Their 75
selected strikes yield 19 note RMS passes, 16 dominant octave
passes and zero tail passes.

In a separate diagnostic use `--prior-program 10` for both
preparation and scoring. This selects a different drum kit
before the session while preserving all recorded note times.
The firmware then passes 56 note RMS, 57 dominant octave and
nine tail checks. Eight strikes pass all three checks. Program
02 drum note RMS median error drops from 9.406 to 0.191 dB
over nine strikes. The three bass notes on 02 pass all three
checks. Bass on 00 and 01 still has median note RMS errors
of 9.569 and 8.753 dB. Keep the original schedule as baseline.

Isolate 02 drum pad 1 by keeping the first eight events of its
velocity-112 session and rendering through five seconds plus
the firmware lead. Reversing the order of channel 1 and 10
selection or omitting the channel 1 change leaves the 11.271 dB
note RMS error unchanged. Setting the bass header selector to
2 also leaves that error unchanged. With prior program 10 or
42, the note RMS error is 0.008 dB and tail error is 3.132 dB.
Changing only 02 in the baseline image, leaving 00 and 01
untouched, reproduces the improvement without a prior change.
Selecting 10 without changing the baseline ROM does not.
Investigate effect initialization when the destination and
startup kits share the same effect preset. Do not inject extra
program changes into normal playback.

The accepted full sweep contains 300 distinct strikes across
the 100 programs. Discard two earlier EQ takes of the whole
sequence with seven and three XRuns. The three accepted 212 s
sessions at 512 frames have zero XRuns or lost events. Use
`kit_effects.py compare` and check both windows of each dry
strike against program 00. Minimum correlations are 0.99898
and 0.99909 or higher. For each program compare the measured
dry gain with 20 log10 of its reconstructed drum master gain
divided by that of program 00 using the firmware level table.
Median absolute error is below 0.001 dB and maximum below
0.009 dB. This verifies relative drum master levels on this
probe. It does not test pad-specific levels or bass gain.

#### Hall and decay checks on 02

Use the #516 change on 02 alone (image `8dae4709`). Reload
00 then 02 on channel 10 and capture drum pads 1–9 in order
at 112 with a 250 ms gate and 3,000 ms windows. Compare stock,
property 1 set to zero and a fresh stock reload. Replay the
same schedules with firmware 1.02. Both stock runs have one
note RMS failure, one dominant octave failure and nine tail
failures. Without reverb all nine pass the octave check. Pad
5 also passes the tail check. Eight tail failures remain.

On 02 only, change drum pads 3 and 6–9 from decay 0 to 99.
Replay the same reverb-off schedule with image `673ccc78`.
All nine now meet the note and octave limits, but eight tail
failures remain. In the worst 50 ms blocks on pads 3, 7 and
8 the stronger hardware channel is still at −70.3, −63.1
and −68.5 dBFS respectively. Both firmware channels have
already fallen below −126 dBFS. These comparisons identify
truncated or mismatched sources for further measurement.

#### Checking the effect candidates

For image `f11c6855` replay the common 191 probe through
firmware 1.02. Use the unmodified hardware event files,
including the temporary sound selection. These recordings
also contribute to the effect fit, so keep them out of the
independent acceptance set. On the eleven EQ-only reference
kits, all note RMS and octave errors are below 0.375 and
0.590 dB respectively. Nine pass the tail check. On 13 and
81 the largest block errors are 6.631 and 5.231 dB.

On the eight pilot programs all EQ-only comparisons pass.
With compression restored all eight still pass note RMS and
octave limits. Each fails the tail limit in the first 50 ms
block after Note Off with errors of 2.797–6.923 dB. Compare
input level and gate length separately before attributing
these release-window differences to compressor parameters.

For `427a9952` compare percussion pad 12 on 48 and pad 11
on 52 with `pad_effects.py plan`. Use velocity 112, gate
350 ms and window 2,300 ms. Replay stock, reverb disabled
and all effects bypassed. All six pass note RMS, tail and
dominant octave with errors below 0.196, 0.607 and 0.437 dB.
This leaves the low correlation on 48 at velocity 80 open.

On the same image select drum pad 1 of the 51 programs
assigned the three earlier profiles. Split the ascending list
into three batches of 17. Use 112, a 350 ms gate, 2,300 ms
windows and reverb disabled. Replay each entire schedule
including all intervening kit reloads. Of the 51 distinct
strikes, 50 pass note RMS, all 51 pass dominant octave
(maximum 0.438 dB) and 10 pass the tail limit. The same
10 pass all three. The exception for note RMS is program 87
at 0.649 dB. Do not extrapolate this single pad result to
the full program or to stock reverb.

Across all #516 hardware probes 463 distinct accepted strikes
match the original stereo frames. These include 24 pilot
strikes, 300 across-kit effect controls, 27 on 02, 55 band
isolation strikes, six percussion controls and 51 drum controls.
All accepted sessions report zero XRuns and dropped MIDI at
44.1 kHz and 512 frames. Each recording batch restored the
64-frame period, four routes and sensitivities 28/28.

#### Separating Note Off errors from sample truncation (#516)

Repeat the 51 reverb-off drum controls above with the exact
same MIDI schedules and hardware clips. For the worst aligned
block, `stock_replay.py` reports both stereo levels in dBFS,
the zero-based channel with the largest absolute error, the
exclusive end frame and whether the block starts at or after
Note Off. Subtract hardware from firmware on that channel.
A negative difference means the emulator is quieter in that
block. Include the last partial block on each side of Note
Off. The limits and absolute error scores are unchanged.

Start from `427a9952`. Set drum pad 1 decay from 0 to 99 in
programs 01, 04, 25, 28, 32, 33, 34, 35, 37, 38, 41, 42, 44,
47, 49, 52, 61, 62, 65, 67, 70, 77, 87, 90 and 94. Preserve
all PCM and all 8,100 sample selections. The resulting image
has SHA-256
`784856acdd37dea6484964218ca20b4a335d513331bae9bb72a47bb716b1cfd8`.

At velocity 112 and a 350 ms gate the median of the 51 worst
block errors falls from 16.782 to 3.091 dB. Programs 01, 32,
44, 52, 62 and 94 now pass all three checks. The previous ten
passes remain within limits. All 51 pass note RMS and both
dominant-band windows. The other 35 still fail on block level.
These strikes informed the edits and count as development data.

Extending all 18 candidate sources raised the count to 23/51
but broke the previous pass on 14. The same source also made
19 and 20 worse. Extending C8 improved 37 by 35.6 dB and
worsened 42 by 10.5 dB. For each source, require at least one
improvement over 0.25 dB relative to the decay-only trial,
no regression over 0.10 dB and no newly failing tail among
its tested users. Repack the ten retained extensions as
`4718603f` per `sound-rom.md` and render all three sessions
again. Programs 04, 06, 33, 35, 87 and 90 join the previous
16 passes. The median worst block error falls to 2.237 dB.
All 51 pass note RMS and band level. None of the original
51 worst block errors increased. Other pads, velocities and
programs sharing those sources need separate checks.

Freeze this image before recording another set at velocity
112 and a 120 ms gate. Keep each 2,300 ms window, program
reload, reverb bypass and pad identity unchanged. Use
`pad_effects.py gates LONG_MANIFEST SHORT_MANIFEST` for each
of the three pairs of 17-strike sessions. This compares
hardware to hardware at unity gain and splits blocks at the
earlier Note Off. The maximum note RMS difference is below
0.0003 dB and the maximum dominant-band difference below
0.002 dB. In 50/51 pairs all audible blocks agree within
1 dB. In program 28 the right channel from 420 to 470 ms
measures −81.08 dBFS at 350 ms gate and −79.54 dBFS at
120 ms gate. Keep this as a failure under the same limit.

The two new hardware sets each contain 51 independent strikes
in three sessions. The second set changes both velocity to
80 and gate to 650 ms. Do not use that set to isolate the
effect of gate alone. Both sets retain the same 2,300 ms
windows, disabled reverb and the hash of the frozen image
`4718603f`. All 102 clips match their original stereo frames,
with distinct digests disjoint from the 51 development strikes,
the 18 dry anchors and the 8,100 stock clips. No clip has a
missing attack, clipping or an unfinished tail. Each of the
six sessions recorded 2,601,900 frames at 44.1 kHz and a
512-frame period with zero XRuns and zero lost MIDI events.
After capture the 64-frame period, four audio routes and
input sensitivities 28/28 were verified. JACK clients warned
that they could not lock memory. These recordings do not
qualify live execution at 64 frames.

On the 120 ms set the frozen image passes 17/51 strikes.
All 51 pass note RMS and dominant bands. The median worst
block error is 8.666 dB. In 06, 14, 19, 20, 48, 50, 66, 71,
74 and 93, the physical pad passes the gate comparison but
the firmware cuts the note short. Change only drum pad 1
decay from 0 to 99 in those programs. Repack and verify
identical sample records and 8,100 selections. SHA-256 is
`1e19ce6d500a6b114228488a327824d0168fa384180dc8dbd0b37806d457f15f`.

Using identical schedules and captures, the revised image
passes 24/51. All 51 still pass note and dominant-band limits.
The median worst block error is 2.059 dB. All ten edited
programs improve, with 14, 50 and 66 still exceeding 1 dB.
The revised image used these hardware results for tuning.

Compare `4718603f` and `1e19ce6d` with the same nine hardware
sessions, matching all 153 clip hashes and event streams.
Each row below covers drum pad 1 on the same 51 programs,
with reverb disabled. Both images pass all 153 note RMS and
dominant-band checks. The medians cover the worst audible
block on each strike.

| Velocity | Gate (ms) | Passes before | Passes after | Median before (dB) | Median after (dB) |
| --- | --- | --- | --- | --- | --- |
| 112 | 120 | 17 | 24 | 8.666 | 2.059 |
| 112 | 350 | 22 | 23 | 2.237 | 1.781 |
| 80 | 650 | 25 | 25 | 1.200 | 1.200 |

At 350 ms, 48 now passes. The error on 71 increases from
0.159 to 0.571 dB and on 93 from 0.135 to 0.954 dB. Both
remain within limits. At 650 ms the three rendered WAVs are
byte-identical between images.

For a separate stock trial start from `f11c6855`, take the
ten sample extensions and 35 drum pad 1 decay changes of
`1e19ce6d`, retaining all eleven EQ and makeup profiles.
Check the 22 embedded packets against the firmware directory,
the PCM records against `1e19ce6d`, and the 8,100 sample
selections against `11e9f424`. The combined image has SHA-256
`c22fabe4a7bdabd68a39888449b73e5f41eadea767bd4190beaf09dee68a9cc3`.

#### Isolating the factory reverb (#516)

Use `kit_effects.py plan DIRECTORY send` with programs 00, 02,
03, 10, 42, 45, 63 and 81. Repeat with mode `muted` and
another independent `send`. Each program reload sets drum pad 1
to sound 191 at level 72, center pan, attack and decay zero,
reverb send 99 and EQ routing zero. Disable EQ and compression
and leave the factory reverb enable unchanged in `send`. Only
`muted` clears property 1. Use velocity 112, 250 ms gate and
4,300 ms capture windows. The original send batch failed the
tail check on 42. Reject the batch and use the two complete
send runs recorded after the muted series. The 24 accepted
clips match the raw stereo frames. All three sessions used
44,100 Hz, 512 frames, preamps 28/28 and had zero XRuns and
lost MIDI events.

Use `kit_effects.py reverb SEND MUTED REPEAT` on the extracted
manifests. For each channel, subtract the muted attack level
(0–50 ms) from each of three 50 ms send levels (300–450 ms).
The muted tail stays below −94 dBFS. The largest change
between the two send runs is 0.284 dB. Within 0.5 dB on all
six relative measurements, 02 pairs with 42, 03 with 45 and
10 with 63. Neither 00 nor 81 matches another program here.
These comparisons describe late levels only. Equal levels
cannot establish equal reverb parameters.

#### Reverb survey across 100 programs (#516)

Run ten fresh `send` plans with ten successive programs each.
Use `kit_effects.py survey DRY SEND...` with the 100-program
`dry` reference used in the EQ survey. That reference sends
nothing to reverb and bypasses the three master effects. It
retains pad EQ routing. In the eight pilot kits the difference
between the dry and muted attack levels stays below 0.050 dB.
Relative levels for the new send and the first accepted pilot
send agree within 0.198 dB. All 224 clips including the pilot
have distinct digests disjoint from the stock comparison.

All ten new sessions returned 2,425,500 frames at 44.1 kHz,
with 512 frames per period, 28/28 sensitivities, no XRuns,
no MIDI drops, no clipping and no unfinished tails. The JACK
client reported memory locking and RR/65 setup errors. The
recorder confirmed RR priority 15 on its callback thread.
Verify 64 frames, four original routes and both input settings
after the final session.

Normalize the six late measurements by each program's dry
attack. In increasing program order, compare to each group's
first member using the maximum difference where either side
reaches −80 dBFS. Assign the closest group within 0.5 dB
or start a new one. Keep entirely inaudible late windows
unassigned. The 20 groups below cover 97 programs and label
measured responses. They do not establish ROM selector order.

| Reference | Factory programs |
| --- | --- |
| 00 | 00, 35, 49, 51, 64, 77 |
| 01 | 01, 02, 04, 09, 15, 28, 33, 42, 44, 54, 55, 58, 66, 67, 94, 98 |
| 03 | 03, 06, 19, 36, 45, 60, 61, 62, 74, 99 |
| 05 | 05, 07, 21, 34, 56, 71, 72, 76 |
| 08 | 08 |
| 10 | 10, 23, 48, 57, 63, 65, 68, 93 |
| 12 | 12, 16, 26, 41 |
| 13 | 13, 31, 43, 47, 53, 81, 86 |
| 14 | 14, 18, 22, 69, 73, 89, 90 |
| 17 | 17, 24, 37, 50, 59, 70, 78, 88 |
| 20 | 20, 75, 96 |
| 25 | 25 |
| 27 | 27, 29 |
| 30 | 30, 38, 79, 83, 84, 92 |
| 32 | 32 |
| 39 | 39, 87 |
| 40 | 40, 46, 80, 91 |
| 82 | 82 |
| 95 | 95 |
| 97 | 97 |

Programs 11, 52 and 85 fall below the late measurement floor.
At 100–150 ms the two channels are 25.66 and 21.22 dB above
dry on 11 and 25.67 and 21.22 dB above dry on 52. Comparing
11 and 52 directly gives correlations above 0.9998 on both
60 ms attack windows. Program 85 differs from dry by only
0.044 and 0.026 dB in the 100–150 ms block. The two short
responses and the near-dry response need separate treatment.

#### Distinguishing startup state from the kit selector (#516)

Compare the velocity-112 program 45 batch with `c22fabe4`.
All 27 selected strikes fail all three checks. On a local
diagnostic copy change only ROM byte `0x1fe2335`, the
EQ/compressor selector in drum program 00, from 2 to 0.
SHA-256 is
`1e7184230841600a3986f532e004388da24ecc20c96f59e17e6a6f2fa461d48e`.
With identical MIDI bytes, cycles and hardware references,
24/27 now pass note RMS, 26 pass both dominant-band windows,
eight pass tail and seven pass all three. This deliberately
disables the selector in another kit. Keep it out of the
factory reconstruction.

Observe SDRAM after core execution slices on the original
combined image. The EQ/compressor selector at `0x42eefc`
becomes 2 at cycle 405856269. EQ enable at `0x42ebbc` and
compressor enable at `0x42eb24` both become 1, with makeup
gain 8 at `0x42eb2b`. The initializer at `0xffa089b8` clears
EQ enable and the one at `0xffa082d2` disables compression
and sets makeup to 11. At cycle 405866115 both are off, yet
the selector still reads 2. On program 45 the comparison at
`0xa8aa`–`0xa8b2` skips the call at `0xa8c6` because the
selector already matches. The separate reverb comparison
uses `0x42eef8` and the call at `0xa8d2`.

Replay to cycle 2,200,000,000 from erased serial flash, export
flash and repeat with the exported image. The same startup
changes occur on both runs. Both exports have SHA-256
`f5fb04aa5b882706b9309e885f19477261336ef76a150c3b4d3489dfac3953ec`.
The local diagnostic reads guest bytes only. Keep firmware and
the measured replay unmodified. This establishes behavior on
the reconstructed ROM, not the physical unit's power-on state.

To reproduce a kit switch from a known state on both paths,
use a separate stock capture. For example, run

```sh
python3 tools/preset_capture.py build/local/captures/reload45 45 \
    --velocity 112 --window-ms 2600 --percussion-window-ms 1450 \
    --bass-window-ms 1600 --restore-first
```

The extra twelve events repeat the end-of-session bank and
program changes on channels 10 and 1 during the lead-in.
Kit 10 begins at 100 ms and 00 at 400 ms. Every original
event retains its frame. Use the recorded events on both
paths without an emulator-only preselection. With the combined
image the observed EQ/compressor selectors change from 2 to 7
to 2, with both enables set and makeup 8 before selecting 45.

For 45 this produced a SPORT trace identical to the one-byte
diagnostic with the original MIDI. The trace SHA-256 is
`4034a95ba91764c1719a6ec59423b4b6551219a37f905b357841dd9a37d10dbe`
and the WAV SHA-256 is
`9b4aa3ef95142c3f975f8f0022f6db2f7383d73182ea9a5920b339b71c760b57`.
The 27 new hardware attacks correlate above 0.99956 with the
older 45 recordings. Absolute gain differences are below
0.011 dB. The firmware again passes 24 note RMS, 26 dominant
band, eight tail and seven combined checks.

The selected reconstruction `74611541` assigns the power-on
program and factory program 66 to EQ/compressor selector 2.
On the program 66 velocity-80 schedule, the startup trace
loads selector 2 with makeup 8, then clears both enables.
Selecting 66 leaves the enables clear. An emulator preselection
of program 10 loads selector 7 and the subsequent recorded
Program Change to 66 reloads selector 2 and makeup 8.

For the first drum strike, replaying the same hardware receipt
with this preselection reduces note RMS error from 11.302 to
0.00016 dB and band error from 11.423 to 0.007 dB. Its largest
tail error is still 1.067 dB. The preselection is diagnostic.
Use the same recorded setup on the hardware and emulator for
qualification.

Across the 313 archived schedules, 60 contain one or more
strikes before the first drum Program Change to a different
EQ/compressor selector. For this ROM that affects 1,407 targets
in 18 kits. Track these comparisons as dependent on the
startup effect state. Establish the effect state on both paths
before scoring those targets for acceptance.

For Blues01, replay both complete archived kit 01 schedules from
`74611541` with the diagnostic preselection of kit 10. The recorded
events retain their times and each scored take retains its hardware
hash. At velocity 48, 21 of 27 takes pass the combined audio limits,
compared with zero on the cold replay. At velocity 112, 16 of 26 pass,
compared with zero. Band failures drop to one per schedule and note
level failures to five per schedule. The hardware recordings lack an
explicit matching effect preselection, so keep these results diagnostic.

For kit 00 use the same command with program 0, a separate
output directory and `--window-ms 6000`. Reject the shorter
session because drum pads 10 and 12 were still audible at
2.6 seconds. All 27 new takes passed capture checks with
zero XRuns and zero dropped MIDI events. Comparing their
attacks with the original usable hardware takes by program,
layer, pad, note and velocity gives correlation above 0.99913
and absolute gain differences below 0.015 dB. Against this
new recording the combined image passes 22 note RMS, 21
dominant band, one tail and one combined check out of 27.
The repeatable hardware attacks help isolate differences in
the rendered decays. Both sessions are diagnostic data.

#### Measuring reverb input gain (#516)

Probe each of the 20 group references plus 11 and 85. Split
the sorted list into two batches of 11. For each batch run
`kit_effects.py plan DIRECTORY send-minus6` with repeated
`--program` options and repeat with `send-minus12`. These
schedules add only the signed input level (property 2) to
the existing master edits. Leave enable, gate, filters and
the rest of the reverb preset untouched. Use

```sh
python3 tools/kit_effects.py inputs DRY --factory SEND... \
    --minus6 SIX_A SIX_B --minus12 TWELVE_A TWELVE_B
```

Supply extracted manifests, using the dry and send recordings
from the survey. Compare corresponding stereo 50 ms blocks
at 300–450 ms. Require factory and both edited captures to
reach −80 dBFS and exceed the dry reference by at least 15 dB
in both channels. When no block qualifies, try 150–300 ms.
The JSON reports block start times relative to each attack.

For every qualifying channel and block, estimate the input
level twice by adding the commanded level to the difference
between factory and edited RMS in dB. Require all estimates
to agree with a common integer in [−90, 0] within strictly
less than 0.5 dB. Also require the measured step between
the two edits to be within strictly less than 0.5 dB of 6 dB.
An empty or inconsistent measurement yields no candidate.

The four sessions yielded 44 usable strikes, each distinct
from the 224 previous probe clips and the stock recordings.
Each session returned 2,690,100 frames at 44.1 kHz, period
512, preamps 28/28, zero XRuns and zero dropped MIDI events.
After recording, verify period 64, four routes and 28/28.

All 20 reference kits and 11 are consistent with 0 dB.
The maximum step error is 0.218 dB and the largest departure
from 0 dB is 0.191 dB (upper bounds). Kit 11 uses 150–250 ms
and 39 uses 150–300 ms. The other 19 estimates use late
blocks. Kit 85 has no qualifying block. These results cover
the measured representatives only. They leave the gate,
filters, delay network, pad sends and selector mapping open.

#### Reverb predelay (#516)

Repeat the two 11-kit gain batches using `zero-predelay`.
Run a separate `ten-predelay` schedule for 00, 01, 03, 05,
11, 30 and 85. The only extra property relative to `send`
is ID 10. All 29 new stereo takes passed the capture checks
at 44.1 kHz, period 512 and 28/28 sensitivity with zero XRuns
and dropped MIDI events. The four routes, preamps and period
64 were verified after both recording runs.

```sh
python3 tools/reverb_timing.py DRY zero-predelay --factory SEND... --edited ZERO_A ZERO_B
python3 tools/reverb_timing.py DRY ten-predelay --factory SEND... --edited TEN
```

Each argument for a recording is its extracted manifest.
Estimate a stereo impulse response from the first second
using regularized division by the corresponding dry spectrum.
Use the first local peak reaching 0.5 on both channels within
96 frames of the nominal origin. The largest peak instead
selected a reflection in 00, 03 and 05 at setting zero.

Measure the lag of the response excluding the first 48 frames.
Separately measure lag on the 150–500 ms audio tail relative
to each direct arrival. Require agreement within one frame,
response correlation at least 0.55, overlapping tail correlation
at least 0.75 and both tails at least 10 dB above dry in both
channels. Invert the firmware delay formula within two capture
frames. Values below are candidates for measured programs.

| Kit | Shift vs 0 (frames) | Shift vs 10 (frames) | Property 10 (ms) |
| --- | ---: | ---: | ---: |
| 00 | 822 | 394 | 19 |
| 01 | 123 | -305 | 3 |
| 03 | 4666 | 4238 | 107 |
| 05 | 865 | 437 | 20 |
| 08 | 1434 | — | 33 |
| 10 | 1259 | — | 29 |
| 11 | 0 | -429 | 0 |
| 12 | 385 | — | 9 |
| 13 | 2176 | — | 50 |
| 14 | 1477 | — | 34 |
| 17 | 1302 | — | 30 |
| 20 | 167 | — | 4 |
| 25 | 385 | — | 9 |
| 27 | 560 | — | 13 |
| 30 | 9080 | 8650 | 208 |
| 32 | 647 | — | 15 |
| 39 | 0 | — | 0 |
| 40 | 3181 | — | 73 |
| 82 | 386 | — | 9 |
| 95 | 2176 | — | 50 |
| 97 | 1040 | — | 24 |

Both references give the same setting in all six measurable
overlapping kits. Program 85 lacks sufficient wet energy for
either estimate. Use `send-minus6` and `send-minus12` in
place of the timing edits as negative controls. Across 41
qualifying pairs the measured delay change stays within one
frame of zero. Both controls on 85 and the −12 dB control on
20 fail the wet energy requirement. No timing result assigns
a preset to other members of a late-level group.

#### Early reflection measurements (#516)

Use the same two groups of eleven programs as in the predelay
experiment. Record `early-minus12` and `early-minus90` with
`kit_effects.py plan`. These set only property 12 in addition
to the existing EQ and compressor bypasses. Separately test
00, 01, 10, 11, 20 and 85 in modes `early-count0`,
`early-count1` and `early-count2`. These fix the early level
at −12 dB and explicitly set property 11.

```sh
python3 tools/reverb_early.py DRY early-minus12 \
    --factory SEND... --zero ZERO_A ZERO_B \
    --reference REF_A REF_B --quiet QUIET_A QUIET_B
```

Use the extracted manifests for each recording. For a count
control substitute its mode and reference manifest. Keep
the original dry, send, zero predelay and quiet recordings.
The program checks for distinct strikes and matched recording
settings. It measures the predelay again for each program.

Align the two signals to the −90 dB take using the direct
arrival followed by a fractional shift shared between channels.
Subtract that take to isolate changes to the early path.
Project the factory difference onto the −12 dB difference
per channel, accounting for the finite −90 dB reference.
Require correlation of at least 0.95 on both channels and
agreement within less than 0.5 dB of one integer setting.

For the count, deconvolve the controlled difference against
the dry clip and sum energy in 13-frame windows centered on
the five predicted [arrivals](sound-rom.md#early-reflection-network-516).
Use the strongest return at offsets 0, 430 or 1419 internal
frames to identify zero, one or two stages respectively.
Require a 3 dB margin on both channels and agreement between
them. Skip the count when predelay is unresolved. Reject both
estimates if the controlled difference is below −35 dB relative
to the quiet take in either channel. Changing the stage count
can also affect the late response, so the count controls
never supply level candidates.

The seven sessions at 44.1 kHz, period 512 and sensitivities
28/28 produced 62 usable takes with zero XRuns and zero
dropped MIDI events. The 359 clips across the pilot, survey,
input, timing and early reflection experiments have distinct
digests disjoint from the stock comparison. After each series
verify period 64, all four routes and both sensitivities.

The 18 count controls yield 14 correct estimates. The count
of two on 20 and all three controls on 85 remain unresolved.
No resolved control reports the wrong count. The table below
uses only the measured representatives. A dash means that
the measurement failed to distinguish a setting.

| Kit | Property 11 (stages) | Property 12 (dB) |
| --- | ---: | ---: |
| 00 | 0 | -3 |
| 01 | 1 | 0 |
| 03 | 0 | 0 |
| 05 | 0 | 0 |
| 08 | 1 | -21 |
| 10 | 2 | 0 |
| 11 | 2 | — |
| 12 | 2 | 0 |
| 13 | 1 | — |
| 14 | 2 | -28 |
| 17 | 2 | -25 |
| 20 | 0 | -1 |
| 25 | 2 | 0 |
| 27 | 2 | 0 |
| 30 | 2 | 0 |
| 32 | 2 | -15 |
| 39 | 2 | — |
| 40 | 1 | -16 |
| 82 | 2 | 0 |
| 85 | — | — |
| 95 | 1 | — |
| 97 | 2 | -23 |

#### Reverb delay network (#516)

Use the early level pair as a measurement of the signal
entering the comb bank. Subtract the aligned −90 dB take
from the −12 dB take. For the late output, subtract the
time-aligned dry clip from the −90 dB take. Normalize both
paths by the same per-channel early norm.

```sh
python3 tools/reverb_network.py DRY --factory SEND... \
    --zero ZERO_A ZERO_B --reference REF_A REF_B --quiet QUIET_A QUIET_B
```

The inputs are the same extracted manifests as for the
early reflection measurement. Rank the 40 combinations of
one to eight comb delays and zero to four all-pass stages
using the first returns before any comb feeds back. Use a
common stereo lag and fit mid and side gains independently.
For the best combination, fit the [feedback and damping
coefficients](sound-rom.md#comb-feedback-and-stereo-width-516)
by least squares. Evaluate the first twelve returns on a
32,768-point grid to avoid folding later echoes into the
attack. The longer comparison spans [1100, 12000) capture
frames after the estimated arrival of the predelayed signal.

Require a first-return correlation of at least 0.95 and
a lead of 0.003 over the next combination. Also require
correlation of at least 0.99 on the longer interval and
a fitted mid gain within 0.05 of unity. Keep feedback,
damping and width estimates continuous. They are diagnostic
values and may differ from the integer controls.

Repeat with `--profile ungated` using `ungated-minus12` and
`ungated-minus90` as reference and quiet respectively. The
additional edit clears property 15. For a positive control
on kits 00, 01, 10, 12, 20 and 32 use `--profile network`
and the corresponding `network-minus12` and `network-minus90`
plans. These also set feedback 45, damping 60, width 70,
five combs and two all-pass stages. Neither test changes
the dry, send or timing inputs.

The table reports candidate comb / all-pass counts for
each measured program. A dash indicates no second recording.
An open entry failed at least one measurement criterion.

| Kit | Factory gate | Gate disabled |
| --- | ---: | ---: |
| 00 | 7 / 4 | 7 / 4 |
| 01 | 6 / 3 | — |
| 03 | 4 / 2 | — |
| 05 | 2 / 4 | — |
| 08 | 3 / 4 | — |
| 10 | 8 / 3 | 8 / 3 |
| 11 | open | 8 / 3 |
| 12 | open | 8 / 3 |
| 13 | 4 / 3 | 4 / 3 |
| 14 | 8 / 4 | 8 / 4 |
| 17 | 7 / 4 | 7 / 4 |
| 20 | open | open |
| 25 | open | 8 / 3 |
| 27 | 8 / 2 | 8 / 2 |
| 30 | 8 / 0 | — |
| 32 | open | open |
| 39 | 8 / 3 | 8 / 3 |
| 40 | 8 / 3 | — |
| 82 | open | 8 / 3 |
| 85 | open | open |
| 95 | 4 / 3 | 4 / 3 |
| 97 | 3 / 4 | 3 / 4 |

The four additional sessions yielded 44 usable takes at
44.1 kHz, period 512, preamps 28/28 with no XRuns or MIDI
drops. All 403 reverb probe clips are distinct from one
another and the stock comparison. Verify the original four
routes, both sensitivities and period 64 after each pair.

All six positive controls recover five combs and two
all-pass stages. Their longer correlations exceed 0.9984.
The largest absolute error in width is below 0.10 points.
Feedback and damping are underestimated by up to 2.46 and
1.48 points respectively. Avoid rounding the continuous fit
into a ROM record without further verification. Disabling
the gate resolves four additional count pairs. The nine
programs with two qualifying estimates agree on both counts.

#### Relative clock calibration for the network fit (#516)

Use the six known network controls as calibration data. For
each, refit at nominal delays and at ±30 parts per million.
Use the vertex of a concave quadratic through the three
correlations if it falls inside this interval. The inferred
corrections for 00, 01, 10, 12, 20 and 32 are −14.27, −16.06,
−15.62, −15.98, −16.60 and −15.86 ppm. The rounded median
is −16 ppm. This describes the relative delay scale of the
measurement chain. It does not identify an absolute clock
error of either device.

Append `--delay-ppm -16` to the three network commands. This
affects the analysis filters only. The default remains zero,
and the audio renderer and capture rate are unchanged. On
the same six calibration recordings the maximum errors fall
below 0.32, 0.11 and 0.14 points for feedback, damping and
width. These results describe calibration fit, so use separate
takes to test the inferred values.

#### Independent network replay (#516)

For 20 and 32 the first-return score favors seven and six
combs respectively. Evaluate the next five ranked alternatives
with the longer fit. Eight combs and four all-pass stages give
correlations above 0.997 for both. Keep the failed first-return
checks in the table. Test these alternatives alongside the
19 initial candidates in a separate hardware run.

```sh
python3 tools/kit_effects.py plan DIRECTORY network-replay
python3 tools/reverb_replay.py DRY REPLAY SEND...
```

The plan uses the five integer values in `NETWORK_PROBES`
for each program. Each kit reload changes only properties
7, 8, 9, 13 and 14 relative to the original send schedule.
The gate and factory early level remain untouched. Compare
the extracted replay manifest with the original dry and
factory send manifests. Require correlation at least 0.995
on each channel from 150 to 700 ms after fractional alignment.
Compare every stereo 50 ms window from 150 ms to 3.9 s when
either recording reaches −80 dBFS on that channel. Require
at least one audible window per channel and absolute errors
within 1 dB. These diagnostic comparisons use one sound,
velocity and send setting per kit.

Eight repeated pilot sends pass this comparison with minimum
correlation above 0.99994 and maximum level error below 0.150 dB.
The new 114-second recording returned 5,027,400 frames, 21 usable
takes, no XRuns and no dropped MIDI events. All 424 diagnostic
clips have unique digests disjoint from the stock recordings.
The original JACK period, routing and preamp settings were restored.

All 21 replays pass. Programs 20 and 32 reach at least 0.99977
and 0.99998 correlation respectively with errors below 0.14 dB.
Program 97 has both the lowest correlation (0.99973 rounded)
and highest error (0.549 dB rounded). Keep its integer settings
provisional, particularly damping. This replay directly tests
the effect of applying five controls together to hardware.
It cannot prove that each control is uniquely identified or
that the firmware on the emulator produces identical output.

#### Firmware reverb replay (#516)

Use the [diagnostic bank](sound-rom.md#diagnostic-reverb-bank-516)
with the unchanged 1.02 loader. Capture a separate
`kit_effects.py plan DIRECTORY open-network-long` session
on hardware. This reloads each measured kit and sets the
same sound, send, EQ and compressor bypasses as the original
survey. It clears the high-pass, low-pass and gate enables.
All five network controls come from the ROM on the emulator
and from the loaded kit on the hardware. A 4.3-second pilot
had an unfinished tail on 12 at about −75.6 dBFS. Reject
that session and use six seconds per strike.

```sh
python3 tools/reverb_firmware.py prepare open-network-long MANIFEST ROM RUN
build/release/sr18-emu --firmware build/local/firmware/sr18-v1.02.ldr \
    --sound-rom ROM --midi-in RUN/events.txt \
    --stop-cycle "$(jq .stop_cycle RUN/cases.json)" --sport-out RUN/sport.txt
python3 tools/render_sport.py RUN/sport.txt RUN/audio.wav >RUN/render.json
python3 tools/reverb_firmware.py score open-network-long MANIFEST ROM RUN
```

For the second comparison use the independent `network-replay`
capture, its matching mode and a new run directory. This
schedule sets the five measured controls explicitly and retains
the physical kit's gate and filter settings. Both comparisons
use the recorded MIDI after the standard boot lead and program
change enable. Neither comparison measures stock pad sends.

In the six-second open-network run, all 21 notes passed the
0.5 dB level and 1.5 dB band checks. Nineteen also passed the
1 dB decay check. The largest decay errors for programs 10
and 97 were 2.41 dB at 450 ms and 2.38 dB at 2,150 ms.
With the original hardware filters and gate active where
configured, the same ROM passed 8 level, 13 band and 4 decay
checks. Only 00, 05, 17 and 40 passed all three.

To isolate the input filters, repeat the open-network test
using `gate-off-long` on 00, 08, 11, 12, 13, 20, 25, 39,
82 and 95. The ten strikes covered 3,175,200 frames and
116 MIDI events with zero XRuns and no lost events. Supply
the dry, open-network, gate-off and ten original send survey
manifests in that order.

```sh
python3 tools/reverb_filters.py DRY OPEN GATE_OFF SEND{0..9} --delay-ppm -16 >filters.json
```

All 21 fits had error below 0.00023. Pass `--filters filters.json`
to the bank builder and both firmware replay commands for a
second comparison with the gate still disabled in the ROM.
These measurements use a fixed sound and send. Factory kit
qualification requires independent strikes with stock settings.

With the measured filters, the same 21 network-replay cases
passed 17 note, 18 band and 14 tail checks. The 14 passing
all three include every case outside the gated set. The
seven remaining tail failures are 11, 12, 13, 25, 39, 82
and 95. The score reproduced every per-take measurement
using the second build and independently generated MIDI.

### Reverb gate timing

Record `gate-hold120`, `gate-times`, `gate-attack83` and
`gate-threshold40` with the default program lists. The first
two sessions each cover seven kits. The third isolates three
slower attacks and the last changes only the threshold in the
seven gated kits with the same EQ and compressor bypasses.
These four sessions yielded 24 usable strikes, no XRuns
and no lost MIDI events. Follow with `gate-threshold60`,
`gate-candidate` and `gate-replay` on the seven kits. These
21 strikes also completed with no XRuns or dropped events.
Use the same dry, gate-disabled and stock send manifests as
the filter experiment.

```sh
python3 tools/reverb_gate.py DRY GATE_OFF HOLD120 TIMES ATTACK83 \
    THRESHOLD40 THRESHOLD60 CANDIDATE REPLAY SEND{0..9}
```

Subtract the aligned dry recording and compare stereo energy
in 44-frame windows. For exponential decays, extrapolate the
falling slope back to unity gain. Subtract the closure time
of the 120 ms control from the stock closure time and add
120 ms. This gives 8 ms for 12, 25 and 82, and 116 ms for
13 and 95. Replaying these holds and the estimated attack
and release times moved the fitted closure by at most 0.07 ms.
The two sharp closures on 11 and 39 have approximately 1 ms
resolution. A hold of 85 ms matched both original edges,
although differencing the 120 ms control gave 81 ms on 39.
The edge alone cannot establish the exact release setting.
On 12, 25 and 82 the 83 ms attack trial reproduced the
estimated original attack within 0.31 ms. The 84 ms trial
differed by over 1 ms on each.

Changing the threshold to −40 dB advanced the closure by
12–125 ms. At −60 dB it moved later by 0.93–108 ms.
Test −43 dB on 11 and 39, and −58 dB on the other five.
Only 82 moved by more than one analysis window, closing
14.13 ms early. Change 82 to −59 dB and repeat all seven.

| Program | Threshold (dB) | Attack (ms) | Hold (ms) | Release (ms) |
| --- | ---: | ---: | ---: | ---: |
| 11, 39 | −43 | 0 | 85 | 0 |
| 12, 25 | −58 | 83 | 8 | 123 |
| 13, 95 | −58 | 0 | 116 | 122 |
| 82 | −59 | 83 | 8 | 123 |

The five fitted closures moved by less than 0.08 ms on
the independent repeat. Both sharp edges fell in the same
44-frame windows. These settings reproduce the closure for
sound 191 at velocity 112 on hardware. Several thresholds
can give the same last crossing. Other sounds and velocities
are needed to establish uniqueness.

### Stereo reverb assignments for all 100 programs

Use the same 100 dry and 100 send captures. Add three
independent control sessions using `gate-off-long` for 11
and 52, `gate-short` for 11 and 52 and `reverb-on` for 85.
All five takes completed with zero XRuns and no lost events.

```sh
python3 tools/reverb_assignment.py DRY OPEN_11_52 SHORT_11_52 ON_85 SEND{0..9}
```

Compare the first 32,768 frames of each aligned strike.
Find a common fractional shift on the two dry channels.
Use the dry-subtracted return for the second fit. Require
correlation of at least 0.999 per channel on dry and wet,
relative gain error within 0.1 dB per channel and a change
in alignment of at most one frame. Test every reference
and reject ambiguous matches.

Of 79 programs outside the reference set, 77 matched uniquely.
The minimum return correlation was 0.99951. The largest
relative level and timing differences were 0.00427 dB
and 0.927 frames. The highest runner-up score across the
weaker stereo channels was 0.99842. These assignments agree
with the late-window groups above.

- With the gate off, 52 and 11 agree above 0.99993 on both
  channels. With the same explicit gate settings, each
  reproduces its own factory return above 0.99994. The gate
  closes around 210 ms on 52 and 213 ms on 11. Assign both
  to the same record.
- Enabling reverb on 85 increased the isolated return by
  49.08 and 47.26 dB. Its only match was 00, above 0.99994
  on both channels. Keep a disabled copy of 00 for 85.

For firmware replay use `send` with `reverb_firmware.py`,
the measured filters, `--gates hardware` and the full ROM.
Each survey session must contain one complete decade of
program numbers. These strikes use a common broadband sound
and explicit send. They cannot qualify the stock pad sends.

### Detector-level comparison

Replay the 21-program `network-replay` schedule with the
measured filters and `--gates detector` on the reference-only
bank. A second build reproduced the MIDI bytes, stop cycle
and all per-strike results. The 5,158,705 output frames at
44,100 Hz contained no clipped samples or unpaired words.
All 21 passed note RMS and dominant band. Seventeen passed
the decay check, up from 14 with filters alone.

| Program | Maximum decay error (dB) | Worst block end (ms) |
| --- | ---: | ---: |
| 11 | 31.051 | 300 |
| 13 | 1.022 | 550 |
| 39 | 11.046 | 350 |
| 82 | 1.649 | 300 |

Each of these blocks is quieter in the emulator. On 11 the
left channel falls to −102.55 dBFS while the hardware is
still at −71.50 dBFS. Keep the original limits and all four
failures. This is an internal-level diagnostic on a fixed
sound and velocity. The thresholds require separate validation
against the device settings across other sounds.

Using `--gates hardware` instead on the same 21-program
replay gave 14 passes. The seven gated kits all failed the
note and decay checks while passing the band checks. The
second build reproduced all per-strike scores. The device
settings and the diagnostic thresholds remain separate
until the internal level difference is accounted for.

### SPORT trace decoding during the stock audit

On VIRUS, compare the scalar decoder and block reader on the
first 1,000,001 and 4,000,000 lines of the hardware-profile
network replay. Use process CPU time, the same source file
and the default best-quality converter. For each prefix
check the first cycle, every signed stereo word, the unpaired
word count, the complete render report and WAV bytes.

| Trace rows | Scalar parse (s) | Block parse (s) | Scalar render (s) | Block render (s) |
| ---: | ---: | ---: | ---: | ---: |
| 1,000,001 | 2.72 | 0.37 | 3.96 | 1.62 |
| 4,000,000 | 10.82 | 1.47 | 15.52 | 7.94 |

Both paths gave identical results. The longer prefix produced
2,032,128 stereo frames at 44,100 Hz with SHA-256
`8501765ad0a4d9b1c643b6e5456e42d405ea8fb3e0426acfcd576b2175424a9f`.
These timings cover offline trace conversion only. The block
reader checks cadence across buffer boundaries and validates
both unsigned slots before narrowing. Mixed slot counts and
irregular input use the scalar reader with row diagnostics.

On the Metal46 independent dry replay with six strikes, the
direct WAV export and rendering the 65,075,029-byte SPORT
trace both produce the same 1,586,605 stereo frames at
44,100 Hz. The 24-bit WAV SHA-256 is
`8011d2f83fbb9666de13ed953bf149af0b64305a832039cd593cc950a4de7595`.
The direct export took 45.65 seconds of process CPU time.
The trace took 32.18 seconds, followed by 2.54 seconds for
conversion and the render receipt. The stock audit continues
to use the trace and its cadence and clipping checks.

On the 410,366-word `TIMING` replay, replacing stream
insertion with one decimal encoding and one write per row
preserved the full text SHA-256. Two alternating measurements
per executable used 4.74 and 4.79 seconds of process CPU time
with stream insertion and 4.69 and 4.86 seconds with the
alternative. The existing writer is retained.

### Measuring individual pad sends

Use a temporary kit edit to isolate a single early return.
Set property 10 to 145 ms, early level to −6 dB and the
comb, all-pass, early-stage and feedback counts to zero.
Bypass the gate, both input filters, compressor and EQ.
Select sound 191 at level 85, play at velocity 112 and
hold for 120 ms. Record 600 ms per hit and reload program
00 at the end. The calibration writes property 49 from 0
to 99 on one pad. Each kit survey leaves 49 untouched on
all 12 drum and 12 percussion pads.

```sh
python3 tools/pad_send.py plan CALIBRATION --calibration
python3 tools/pad_send.py plan KIT --program 0
python3 tools/pad_send.py survey CAL_MANIFEST KIT_MANIFEST ... >sends.json
python3 tools/pad_send_bank.py BASELINE sends.json OUTPUT
```

After alignment, correlate the return against the direct
strike and refine the common stereo delay around the peak.
Fit return gain independently on each channel over frames
256–1,599 and 1,600–4,399. Require four strictly increasing
calibration curves. For a nonzero send require all four
nearest settings to agree and a delay of 6,335 ±0.5 frames.
Accept zero only below half the first nonzero projection in
all four measurements. Retain unresolved measurements in
the survey and reject incomplete kits at build time.

The 100-point sweep and 240 pad strikes on programs 00–09
completed with no XRuns or dropped events. Adjacent nonzero
calibration steps differed by at least 0.3509 dB. All four
estimates agreed on every pad. The nonzero return delays
ranged from 6,335.054 to 6,335.061 frames. Of 240 sends, 168
were 32 and one was zero (07 drum pad 2). For 00, percussion
pads 5, 6 and 11 measured 36, 38 and 53. All other pads on
that kit measured 32.

Programs 10–19 supplied another 240 resolved pad levels.
Two attempts on 11 had one and two XRuns respectively.
Exclude both. The third recording had zero XRuns, zero
dropped MIDI events and all 24 strikes usable. Across 00–19
eight sends were zero and 335 were 32. The 480 assignments
changed 472 bytes of the full reverb image, yielding SHA-256
`a20b2b9396fff56abef126668dd4ea1e7f147275d097869865645d7c7904853c`.

### Checking the send measurements on stock program 03

Use the velocity-112 stock gap session for 03. Preserve the
factory sounds, effect records and levels on the physical
device. Insert three seconds after kit selection to write
only the 24 measured sends using volatile pad selection and
property 49. Extend drum pad 10 from 2.6 to 5 seconds. Its
original tail was incomplete. Compare the selected original
takes to their new recordings at unity gain.

```sh
python3 tools/pad_send_replay.py plan STOCK ORIGINAL SENDS SESSION --extend-drum 10
# Record the generated events and extract the new takes.
python3 tools/pad_send_replay.py compare STOCK ORIGINAL SENDS SESSION --extend-drum 10
```

The physical replay captured 2,866,500 frames and 120 MIDI
events with no XRuns or lost events. All 27 takes were usable.
All 26 with eligible original references (11 drum, 12 percussion,
three bass) passed the three audio screens. The maximum errors
were 0.00292 dB note RMS, 0.939 dB decay and 0.132 dB band.
The bass notes are controls. The extended drum pad 10 remains
outside the paired comparison.

Separately, run the unedited factory MIDI with firmware 1.02
on the combined EQ/decay image `c22fabe4` and the image with
reverb records plus measured 00–03 sends `a6797cbb`.
Verify identical MIDI bytes, note cycles and original clip
hashes. Recompute the scores from both output WAVs.

| Image | Note RMS | Dominant band | Decay | All three |
| --- | ---: | ---: | ---: | ---: |
| Combined | 21/26 | 26/26 | 8/26 | 6/26 |
| Reverb and sends | 22/26 | 26/26 | 11/26 | 9/26 |

The median worst decay error fell from 101.26 to 12.32 dB
on drums and from 38.08 to 1.34 dB on percussion. Drum pad 4
regressed from 6.21 to 6.55 dB. These are tuning comparisons
and leave the independent factory audio qualification open.

### Factory pad release at different note durations

Run `tools/pad_note_off.py build/local/captures` with the measurement
environment. Group bypassed hardware takes by program, layer, pad,
note, velocity and JACK period. Require preamp indices 28/28 and
at least 750 ms recorded after each Note Off. Compare the shortest
and longest gates separated by at least 100 ms. Verify the original
audio and MIDI schedule, including a fresh bypass after program changes.

Align on the attack at unity gain. Measure each channel over the last
50 ms before the shorter gate expires and 50–100 ms after it expires.
Keep the full common-window score separately. The time origin here
is the audio attack, so these windows test the response to changing
gate duration without estimating absolute MIDI latency.

The local survey covered 1,040 pairs on 476 pads, including 1,027
distinct program/layer/pad/note/velocity combinations. Count a pair
when either recording exceeds −80 dBFS in a channel and compare
only those channels. Before release 4 of 818 audible pairs exceeded
1 dB difference. After release 3 of 726 exceeded 1 dB, with a maximum
of 1.4213 dB. Over the full window 10 of 1,040 pairs exceeded
1 dB. A pad already below the floor cannot establish release behavior.

For a separate firmware experiment, change only the twelve zero
decay bytes of program 03 in image `a6797cbb` to 99. Verify the
remaining bytes and the coverage targets unchanged. Replay the same
velocity 112 session on image `3b748b94` and check the same 26 clip
hashes and MIDI schedule as above. Median worst decay error fell
from 12.32 to 1.52 dB on drums and from 1.34 to 0.85 dB on percussion.
Eleven strikes passed all three screens, up from nine. Drum pad 6
still missed by 37.33 dB. This single-velocity trial does not establish
the factory decay values.

### Controlled reverb replay across all programs

Run `reverb_firmware.py` in `send` mode for the ten complete decades
with the measured filters, `--gates hardware` and image `5b688368`.
Repeat scoring from the saved renders and original captures, checking
the ROM, MIDI bytes, stop cycles, WAV digests and all row scores.
Require exactly programs 00–99 and 100 distinct hardware clip hashes.

| Reverb gate | Passed all three | Max note error (dB) | Max decay error (dB) | Max band error (dB) |
| --- | ---: | ---: | ---: | ---: |
| Off | 82/82 | 0.174 | 0.656 | 0.535 |
| On | 0/18 | 4.397 | 49.770 | 0.535 |

Every gated program failed both note RMS and decay. The worst decay
error occurred on 39. All 100 passed the band check. This comparison
uses sound 191 and a fixed send, leaving ordinary pad playback open.

### Direct sound check for the pad send survey

Before estimating send levels, compare the first 5,200 frames of
each aligned strike with the zero-send calibration strike. Exclude
the return around frame 6,335. Fit one fractional delay for both
channels, normalize each channel independently, and require at
least 0.999 correlation on each. Check the calibration series too.

The original 00–19 survey reproduced the same 480 values and
projection scores byte for byte. In the first capture of kit 30, percussion
pad 1 measured 0.02154 and 0.02162. Reject the kit even if its
reflected signal would otherwise yield an apparent send value.

### Program 03 at velocity 48

Repeat the two decay renders on the full 27-strike velocity 48
session. Compare original clip hashes, schedules and freshly scored
output as at velocity 112. Changing the twelve decay bytes in
`a6797cbb` to produce `3b748b94` raised the number passing all three
checks from 9 to 11. Median worst decay errors dropped from 7.17 to
5.23 dB on drums and from 1.41 to 0.85 dB on percussion. Drum pad 1
regressed from 8.11 to 8.33 dB while percussion pad 10 improved
from 17.17 to 0.06 dB. Keep the altered image diagnostic.

### Cross-checking fitted gate times and thresholds

Use the following six schedules on the physical device. They leave
EQ and compression bypassed and use the same 250 ms note and maximum
send as the original reverb probe. Each pair covers programs 11, 12,
13, 25, 39, 82 and 95 in order. The second capture writes only the
additional threshold and timing fields 16–19 after each program reload.

| Probe | Multisample | Velocity |
| --- | ---: | ---: |
| `gate-191-v48` | 191 | 48 |
| `gate-142-v80` | 142 | 80 |
| `gate-1-v112` | 1 | 112 |

For each probe, replace `MODE` with the first-column value.

```sh
python3 tools/kit_effects.py plan FACTORY MODE
python3 tools/kit_effects.py plan REPLAY MODE-replay
```

Record and extract both sessions, then run

```sh
python3 tools/kit_effects.py compare-gate MODE FACTORY/extracted/manifest.json REPLAY/extracted/manifest.json
```

The comparison requires equal preamp settings and JACK periods, distinct
recordings, identical targets and matching windows. Both hardware paths
use unity gain. For the firmware comparison run `reverb_firmware.py`
with the first capture, the reference bank with measured filters and
`--gates hardware`. Keep diagnostic threshold trials separate. Replaying
the second MIDI stream would overwrite the ROM thresholds.

### Moving gain ahead of the gate detector

Use the reference-only hardware gate image `11294ca9` with measured
filters. Add 13 dB to the source gain of GP, the only layer of
MD000191. Rebuild and verify that every byte outside the two PCM
planes is unchanged. Replay the same 21-program `network-replay`
schedule on `e2eecad3`. Divide the usual comparison gain by
10^(13/20), retaining polarity. This models a change in internal
signal level while preserving the nominal output level.

The 5,158,705-frame render had no clipped samples or unpaired words.
Recompute the scores from the checked WAV and original hardware
clips. All 21 passed note RMS and band limits. All seven gated
references still exceeded the 1 dB decay limit.

| Program | Original note (dB) | Trial note (dB) | Original decay (dB) | Trial decay (dB) |
| --- | ---: | ---: | ---: | ---: |
| 11 | 3.421 | 0.328 | 35.081 | 31.051 |
| 12 | 1.057 | 0.165 | 11.447 | 1.091 |
| 13 | 0.547 | 0.111 | 11.445 | 1.022 |
| 25 | 1.995 | 0.361 | 12.577 | 2.619 |
| 39 | 1.148 | 0.107 | 49.559 | 11.042 |
| 82 | 1.761 | 0.233 | 13.836 | 1.788 |
| 95 | 0.799 | 0.143 | 13.800 | 1.651 |

The trial cannot be applied uniformly. For each packed sample, take
the largest absolute PCM16 value across all channel planes in
`5b688368`. GP peaks at −19.06 dBFS. Of 982 records, 145 would
exceed full scale at +13 dB, including 142 drum or percussion
records and three bass records. Keep the calibrated bank unchanged.

Repeat the internal level experiment with +12 dB instead. Image
`874159a5` changes only the same two planes with respect to
`11294ca9`. Divide the usual comparison gain by 10^(12/20). The
verified 21-strike replay again passed all note and band checks.
The seven gated references failed the decay check at both gains.
At +12 dB the largest window errors for 82 and 95 increased to
3.072 and 3.082 dB respectively.

### Checking low-level sound after a quiet interval

On program 03 drum pad 6 the worst decay error occurs 1,150 ms
after the attack at all three velocities. The reconstructed stereo
record Gg for index 205 lasts 739.56 ms at 38,800 Hz. Measure the
left channel on independent hardware repeats. At velocity 112 the
stock capture and the send replay both fall below −93 dBFS in the
1,000–1,050 ms window, then reach −72.0 and −71.7 dBFS in the
1,150–1,200 ms window. With effects bypassed the same window is
around −87 to −90 dBFS across three captures. A single threshold
crossing earlier in the strike can underestimate its length.

Use `sample_capture.acquisition` with one index, drum pad 1 on
channel 10, note 36, program 00, velocity 112, a 3,300 ms window,
a 2,500 ms gate, dry controls and twelve repeats. After extraction run
`python3 tools/pad_tail.py MANIFEST FIRMWARE`. The tool checks the MIDI
schedule, raw audio, preamp settings and firmware level calibration.
Align the twelve dry attacks on the original stereo time grid, keeping
5 ms of lead-in. Average the first and last six strikes separately.
Apply the common 20 Hz measurement filter, then report both channel
levels and signed normalized inner products for 48 consecutive 50 ms
windows. The tail uses the original attack alignment throughout.

Generate each probe in a separate local directory, replacing `INDEX`
with 205, 483, 488, 305 or 13.

```sh
python3 tools/sample_capture.py OUTPUT INDEX --profile dry --velocity 112 --repeats 12 --window-ms 3300 --gate-ms 2500
```

### Program 03 at velocity 80 and a longer index 205

At velocity 80 the main capture supplied 24 strikes for 03 and the
second session another three. Verify the original MIDI schedules
including the other programs, every WAV digest and all per-strike
scores. For the same twelve decay changes tested at velocities 48
and 112, the number passing all three limits rose from 9 to 12 of
27. The median worst error fell from 15.99 to 6.60 dB on drums and
5.83 to 0.84 dB on percussion. Across the three velocities the
comparison covers 80 strikes. It excludes the short original window
of drum pad 10 at velocity 112.

For a separate trial use the original dry velocity 80 anchor of
index 205 at 35,000 Hz with 1,250 ms of stereo audio, cutting 190
lead frames. Pack at zero crossings and verify only Gg changed
among the 982 records. All 8,100 assignments match `3b748b94`.
On image `5259594a` the original program 03 velocity 112 schedule
gives 10 passes out of 26, down from 11. The worst decay error on
drum pad 6 drops from 37.33 to 17.91 dB. The new worst window
starts at 900 ms, with −72.05 dBFS on the left against −89.96 dBFS
on hardware. Drum pad 5 uses the same PCM and its note error rises
from 0.33 to 0.58 dB. Reject this replacement.

### Independent hardware gate results

Repeat the comparisons for all three pairs of gate probes from the
original WAVs and verify identical scores. All 42 hardware clip hashes
are distinct. Each 22-second session recorded 970,200 frames at
44,100 Hz with a 512-frame JACK buffer, zero XRuns and no MIDI losses.
The table shows maximum errors rounded up across seven programs.

| Index | Velocity | Note RMS (dB) | Decay (dB) | Band (dB) | All three |
| --- | ---: | ---: | ---: | ---: | ---: |
| 191 | 48 | 0.101 | 0.550 | 0.013 | 7/7 |
| 142 | 80 | 0.025 | 0.296 | 0.005 | 7/7 |
| 1 | 112 | 0.005 | 0.171 | 0.004 | 7/7 |

The physical unit reproduces these factory responses when the
fitted gate fields are sent explicitly. These measurements do not
resolve the firmware replay errors on the reconstructed sample bank.

### Isolating short PCM records in program 03

Rebuild `3b748b94` with longer velocity 80 anchors for 483, 13 and
488. Retain the original rates and channel counts. Verify the first
120 ms of each source byte for byte, the other 979 sample records
and all 8,100 assignments. The resulting image `b24d118d` passes 13
of 26 velocity 112 comparisons, up from 11. Recompute both scores
on the same unedited MIDI stream and clips.

| Index | Pad | Source duration (ms) | Old worst decay (dB) | New worst decay (dB) |
| --- | --- | ---: | ---: | ---: |
| 483 | Percussion 6 | 800 | 21.36 | 0.48 |
| 483 | Percussion 11 | 800 | 28.95 | 0.64 |
| 13 | Drum 1 | 1,200 | 10.51 | 23.65 |
| 488 | Percussion 9 | 710 | 18.01 | 27.54 |

Keep the multi-record change experimental because of both regressions.

### Repeatable low-level intervals in the five dry probes

Five sessions produced 60 distinct usable clips at 44,100 Hz with
zero XRuns and no dropped MIDI events. With 1/16-frame attack
alignment, three of the twelve strikes on 205 fell below 0.999
correlation. Refine one common delay for both channels on the
60 ms attack, limited to one phase step from the original fit.
The minimum attack correlation on 205 then exceeded 0.99989. Keep
the original 0.999 and 0.02 dB checks. Use `--refine-delay` with
`--average-with` in `pad_source.py` to apply this fit when encoding.

For a compact view, list the last 50 ms window with normalized
inner product at least 0.8 on both channels. The level columns
give the louder channel of each six-strike average. This is a
repeatability screen only. Keep all windows when fitting endpoints.

| Index | Start (ms) | Left | Right | First six (dBFS) | Last six (dBFS) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 13 | 900 | 0.9761 | 0.9033 | −87.30 | −87.19 |
| 205 | 1,150 | 0.9288 | 0.9424 | −92.07 | −90.56 |
| 305 | 1,400 | 0.8945 | 0.9815 | −86.17 | −86.21 |
| 483 | 650 | 0.9230 | 0.9134 | −92.73 | −93.24 |
| 488 | 450 | 0.9935 | 0.9927 | −81.71 | −81.71 |

On 205, both channels fall below 0.18 similarity in the window
starting at 1,050 ms and exceed 0.87 in the next two windows.
The late component is present across independent groups of strikes.

### Shared multisample replay (#516)

Use `tools/stock_multisample.py plan BANK 483 V48 V80 V112` with three
fresh capture directories. The decoded drum and percussion programs
and the coverage report must agree on every occurrence. Record and
extract the three stock sessions, then use the same arguments with
`prepare`, render each generated schedule and use `score`. This checks
all occurrences together so a change to a shared sound can be tested
outside the program that first exposed the error.

Index 483 occurs on 30 pads across 28 programs. Three fresh 74-second
sessions at 44.1 kHz yielded 90 distinct takes outside the original
8,100, with no XRuns or lost events. At velocity 112, the original
send100 bank passed 0/30. Setting the 28 zero decay values to 99 passed
2/30. Extending only O9 from 480 to 800 ms at 27,800 Hz on top of that
change passed 23/30. All seven misses exceeded the tail limit. Programs
17, 22, 57 and 63 also missed level and spectrum with EQ 63. These
diagnostic edits do not establish the original decay settings.

For index 205, applying `--compensate` to the aligned mean of twelve
stereo repeats before trimming reduced program 03 drum pad 5 level
error from 0.57 to 0.09 dB at velocity 112. Pad 6 still missed decay
by 2.48 dB. The same 26-event session passed 11 cases versus 10 before
compensation. The 35 kHz rate here is internal to the sample bank.

The detector gate experiment (ROM prefix `d0676774`, sound 191, send
99, velocity 112) retained all 82 ungated passes. Eight of 18 gated
programs passed, up from zero with the hardware threshold values.
The other ten failed decay only. This probe uses the fitting velocity
and cannot establish performance on independent sounds.

### Independent gate replay and isolated decay checks (#516)

Replaying the 21 gate references from the physical settings check
through the firmware gave the following results. Each row covers
programs 11, 12, 13, 25, 39, 82 and 95. Recomputing the scores from
the original manifests and rendered WAVs reproduced all six reports.

| Index | Velocity | Explicit hardware settings on device | Hardware thresholds in ROM | Detector thresholds in ROM |
| --- | ---: | ---: | ---: | ---: |
| 191 | 48 | 7/7 | 0/7 | 4/7 |
| 142 | 80 | 7/7 | 0/7 | 0/7 |
| 1 | 112 | 7/7 | 0/7 | 2/7 |

All 15 remaining detector failures were confined to decay. Program 39
missed by 31.52, 15.26 and 14.10 dB respectively. The largest error
occurred in blocks beginning at 250, 350 and 350 ms. The detector
profile remains experimental.

In a separate program 03 replay, extending only index 305 (Ja) to
6,675 stereo frames at 4,450 Hz with a crossfade over frames
5,650–6,000 reduced drum pad 9 decay error from 27.29 to 0.79 dB
at velocity 112. The session improved from 11 to 12 of 26 passes.
Extending only index 483 on the same base improved velocity 48 from
11 to 13 of 27 passes. Percussion pads 6 and 11 went from 21.49 and
29.03 dB decay error to 0.70 and 0.48 dB respectively.

Use the optional `--spectrum` flag with `stock_multisample.py score`
to inspect the signed firmware minus hardware power difference over
the first 120 ms. The diagnostic sums both channels after applying
a Hann window to each aligned waveform. It leaves every acceptance
metric unchanged. At velocity 112, the median across all 30 extended
483 strikes was −1.79 dB at 11–13 kHz, −3.44 dB at 13–15 kHz and
−2.91 dB at 15–17 kHz. For this 27,800 Hz source the deficit spans
the source Nyquist frequency. A controlled rate comparison is needed
to distinguish a bandwidth limit from processing differences.

### Comparing reverb decay times on program 39 (#516)

Use the two hardware manifests from each independent gate comparison.
The first contains the factory settings. The second writes the measured
threshold and times to the device. Only the first MIDI stream can test
the ROM thresholds, since the other stream overwrites them.

```sh
python3 tools/reverb_edges.py gate-191-v48 FACTORY REPLAY ROM OUTPUT \
    --filters FILTERS --gates detector
```

Repeat with `gate-142-v80` and `gate-1-v112`. The tool verifies both
hardware schedules and the firmware render. It measures stereo mean
square over sliding 44-frame windows within the first 650 ms of each
aligned strike. It reports the centre of the last window above each
of −55, −60, −65 and −70 dBFS. Null means the level was never reached
or the final window was still above it.

| Sound | Velocity | Factory (ms) | Explicit hardware replay (ms) | Detector ROM (ms) | Firmware minus factory (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 191 | 48 | 236.67 | 236.69 | 205.37 | −31.29 |
| 142 | 80 | 366.37 | 366.51 | 350.63 | −15.74 |
| 1 | 112 | 352.74 | 352.86 | 324.56 | −28.19 |

The table uses −60 dBFS and ROM `8e6a52ac`. All twelve level crossings
on program 39 occurred earlier in the firmware replay. The two hardware
runs differed by at most 0.35 ms across the twelve. These are output
level crossings. The direct signal and reverberation both contribute,
so the comparison alone cannot locate the internal gate transition.
The differences are relative to each aligned onset and leave absolute
MIDI latency out of this decay measurement.

For a common threshold adjustment use `--gate-offset-db -13` in both
`reverb_bank.py` and `reverb_firmware.py` with the measured filters.
The reference-only build produced SHA-256
`3f1fd32bd94f51a0219f915d9b1161f3e76504d06518b2bbdbec74544acc00b9`.
Direct substitution of the seven threshold bytes in the hardware
profile reproduced this image exactly. The three prepared MIDI
schedules and stop cycles match those of the detector trial.

### Memory DMA service during stock replay (#516)

A 35-second user-cycle profile across six concurrent firmware renders
at 499 Hz collected 46,255 samples with zero lost. The core run loop
accounted for 13.34% and the lookup callback for 4.73%. Peripheral
interrupt forwarding alone accounted for 3.15%. Moving instruction
backups out of each cached block saved only 0.001% of instructions
and 0.53% of cycles in the short comparison below. Discard that layout.

The board now remembers the earliest timer, SPORT0 or UART deadline
separately while memory DMA is active. A transfer that precedes all
three devices services memory DMA and refreshes just its deadline.
When any other event is due, including ties and instruction overshoot,
the existing service order applies. The stream test schedules four
halfword transfers at cycles 25 through 40 and MIDI at 30 and 45.

Compare release builds against `eaab531` with Blackfin `78d73c6` and
a warm AOT cache. Use firmware 1.02, the 800 ms O9 trial image
`70bc7f8e` and the velocity 112 multisample schedule through cycle
2,650,000,000. Pin to CPU 0 and alternate A B B A B A A B. Count
user instructions and cycles with perf stat. Each process includes
boot and SPORT file output. Other stock renders are running on
separate logical CPUs, so treat cycle counts as host-specific.

| Build | Median instructions (billions) | Median cycles (billions) |
| --- | ---: | ---: |
| Original | 74.106 | 30.224 |
| Separate memory DMA deadline | 69.055 | 28.649 |

All eight runs loaded 3,326 blocks without compilation, stopped at
PC `0x0001adf0` and reproduced all 573,126 SPORT records byte for byte
(SHA-256 `dc28da59127d47dcb2ab06c2885711cf90bfe33d8abf67458d1138335a425229`).
The medians decreased by 6.82% for instructions and 5.21% for cycles.

Replay the independent seven-kit `gate-191-v48` schedule through cycle
10,000,008,548 on detector image `8e6a52ac`. All 2,168,180 SPORT records
match the original trace digest. The rendered 1,101,505 stereo frames
at 44,100 Hz are byte-identical to the original WAV, with zero clipped
samples and no unpaired words. These checks cover offline equivalence.
The live JACK deadline still needs separate verification.

#### Bass 600 envelope and the remaining key 60 transient

Start from send image `7d17ee6e`. Programs 00 and 50–99 share bass
multisample 600. At velocity 80, compare the bypass recordings for
50–99 with program 81 at the same 650 ms gate. Across the 49 other
programs and three keys the worst note, tail and band differences
are below 0.020, 0.693 and 0.026 dB. Program 00 uses a 700 ms gate
and is excluded from that comparison.

On program 81 key 52 the initial 50 ms were 11.609 dB low with
zero decay and release. Decay 59 reduced the absolute attack level
error to 0.001 dB. With attack 0 and decay 59, only release 24
among codes 22–26 passed the three level and spectrum checks on
both 43 and 52. Use the following commands for the candidate bank
and the independent hardware check.

```sh
python3 tools/bass_envelope_bank.py SEND_BANK TRIAL
python3 tools/bass_envelope.py plan TRIAL/pads.rom 81 0 59 24 FACTORY EXPLICIT STOCK
# Record and extract each plan separately before comparing.
python3 tools/bass_envelope.py compare TRIAL/pads.rom 81 0 59 24 FACTORY EXPLICIT STOCK
```

Repacking produced SHA-256
`c47de9da624c194167385cbbf048773ff2fcb1becc64c6f1223140c9a909329c`.
Only the 102 decay and release bytes changed. All 8,100 targets
are preserved. Each new hardware session uses keys 43, 52 and 60
at velocities 48, 80 and 112, an 800 ms gate and a 1,650 ms window.
The factory bypass and explicit bypass differ by one RAM edit
80 ms before the first note. Stock keeps the original effects.
All 27 strikes are distinct from the baseline recordings.

For all nine physical pairs, explicit 0/59/24 reproduced factory
bypass within 0.002 dB note RMS, 0.130 dB tail and 0.004 dB band.
This establishes audible agreement for those inputs. It does not
uniquely identify the stored codes. Under firmware 1.02 both
43 and 52 passed all three checks at every tested velocity with
and without effects. Key 60 still exceeds the reference by about
3.28 dB RMS in bypass and 4.26 dB with effects. Keep the common
envelope fixed while investigating the attack of that sample.
These trials do not qualify the entire group of 51 programs.

#### Multisample 483 rate trial

Compare the same 30 velocity-112 pad strikes. With an 800 ms mono
sample at 27,800 Hz, 23 passed the three checks. Rebuilding just
O9 from the same take at 43,403 Hz moved the median 13–15 kHz
difference from −3.44 to +0.02 dB. Image `e3b1f71f` had no band
failures but 12 tail failures and only 18 passes. Averaging 12
aligned independent dry strikes with a 5 Hz high-pass filter
(`9eb137cc`) yielded 20 passes and 10 tail failures. All three
missed program 47 at pitch −1. Keep the rate change experimental.

#### Reconstructing the stereo attack of B600N060

Use the earlier program 90 bypass recording as training data. Keep it
separate from the 8,100 stock targets and the new program 81 recordings.
The program 81 bypass peaks at velocities 48, 80 and 112 are 0.0491,
0.0819 and 0.1145 of full scale after the analysis high-pass. Their
proportionality and the agreement of the explicit and factory controls
motivated a source correction with the envelope held fixed.

```sh
python3 tools/bass_attack_bank.py TRIAL PROGRAM_90_MANIFEST NEW.wav OUTPUT
```

The tool verifies the bypass MIDI events and original capture frames.
Resample both channels together to 32,048 Hz. Find the shared delay
and positive least-squares gain over stored frames 500–999 and check
correlation separately on each channel. Blend from the original
between frames 8 and 32 and back to it between frames 500 and 799.
The first frame, loop, release material, all other samples and all
8,100 target assignments remain unchanged. The independent byte
comparison limits any differences to the first 800 frames per channel.

Training take `6c59d64a` gave a 61-frame offset and gain 1.337615.
Repacking WAV `44ef3273` yielded ROM SHA-256
`05dbe6b52a66db813711aeb02f8c151dc98d535d52187012e500ce0e5c035935`.
Replaying the program 81 schedules through firmware 1.02 gave these
upper bounds on absolute differences for key 60 across the three velocities.

| Effects | Previous note RMS (dB) | Note RMS (dB) | Tail (dB) | Band (dB) |
| --- | ---: | ---: | ---: | ---: |
| Bypass | 3.277 | 0.095 | 0.387 | 0.022 |
| Factory | 4.265 | 0.178 | 0.273 | 0.025 |

All 18 bass strikes across the two schedules passed the three level
and spectrum checks. The original program 81 results guided the source
investigation, so reserve fresh strikes for the final holdout.

Recheck the complete stock MIDI batches at velocity 112 against
`7d17ee6e` with the same schedules and stop cycles. The combined
envelope and attack edits brought all six bass strikes within the
three limits. The selected program 63 batch improved from 7/25
to 10/25 and program 81 from 4/27 to 7/27. All 35 remaining
failures involve tail levels. These counts exclude retry sessions.

#### Independent common gate offset results

The previously prepared −13 dB trial `3f1fd32b` passed 3/7 for
191 at velocity 48, 0/7 for 142 at 80 and 3/7 for 1 at 112.
The total stays at 6/21. Program 39 on 191 crossed −60 dBFS at
214.06 ms, closer to 236.67 ms on hardware, but its worst tail
error rose from 31.52 to 43.03 dB. Keep the offset experimental.

#### Measuring 24 remaining bass envelope pairs (#516)

On image `05dbe6b5`, the 24 programs below still had zero decay and
release. For a first diagnosis, set 64/20 by temporary MIDI edits in
firmware with effects bypassed. Compare keys 43, 52 and 60 at velocity
80 against the archived hardware bypass takes. Calibrate on program
81 key 52 with a 650 ms gate using the same 64/20 control and 29 more
pairs covering decay 38–99 and release 8–36. Compare the shape of
signed level differences in held 50 ms blocks 2 through 13 and the
change between successive release blocks. Use these estimates to
choose candidates for direct testing on the unit.

Supply a JSON array of objects with integer fields `program`, `decay`
and `release`. Use one group per gate duration. The first ten programs
through 26 use 700 ms, the others 650 ms. The capture plan sends only
the two envelope codes after selecting the bass pad in the bypassed
kit. The comparison uses the common recording interval and verifies
both raw sources, matching note lengths and the scheduled edits.

```sh
python3 tools/bass_codes.py plan CANDIDATES 700 CAPTURE
# Record and extract the plan, then compare with the archived bypass.
python3 tools/bass_codes.py compare CANDIDATES 700 CAPTURE --routes ROUTES
python3 tools/bass_code_bank.py BASE ROUTES BANK CAPTURE ... > REPORT
python3 tools/bass_code_replay.py prepare REPORT ROUTES BANK/pads.rom RENDER
# Run firmware 1.02 using the prepared events and stop cycle, then render SPORT.
python3 tools/bass_code_replay.py score REPORT ROUTES BANK/pads.rom RENDER
```

| Program | Decay/release | Program | Decay/release | Program | Decay/release |
| --- | --- | --- | --- | --- | --- |
| 01 | 64/24 | 22 | 64/19 | 35 | 64/14 |
| 05 | 64/20 | 26 | 64/23 | 36 | 64/14 |
| 08 | 59/24 | 29 | 54/27 | 37 | 64/14 |
| 11 | 64/17 | 30 | 46/27 | 38 | 49/34 |
| 14 | 63/20 | 31 | 54/14 | 40 | 49/34 |
| 15 | 61/26 | 32 | 54/27 | 43 | 64/34 |
| 16 | 64/23 | 33 | 54/20 | 46 | 71/20 |
| 17 | 59/54 | 34 | 99/15 | 47 | 64/14 |

The first attempt at programs 01–26 had an XRun and was discarded.
The repeat and remaining sessions had no XRuns or dropped MIDI events
at 44,100 Hz and 512 frames. The first release-49 take on 17 still
had an active tail at 1,500 ms. Exclude it and repeat with
`--tail-ms 2200` at releases 52–57. Only 54 passed, with a 0.166 dB
worst tail difference. Use `--tail-ms 1100` for the follow-up on
30, 40 and 43. On 30, decay 46 reduced note error from 0.098 to
0.018 dB. On 40 and 43, release 34 reduced worst tail errors from
2.461 and 2.184 to 0.125 and 0.161 dB. Restore JACK to 64 frames.

All 24 selected hardware pairs passed on key 52 at velocity 80.
Worst absolute errors were below 0.023 dB note RMS, 0.630 dB tail
and 0.026 dB band. These are audible matches on that stimulus.
The two independent builds of ROM
`238c7ee836e41e9314be190bdb0e1bad4ccc2e4ed826130c7f3a18aa2e0117fe`
matched byte for byte. Only 48 bytes changed and all 8,100 targets
are preserved.

Firmware replay uses no envelope overrides. Run through cycle
48,800,004,452. The 72 bypass strikes are disjoint from the 8,100
stock and 24 explicit recordings. The original key 52 strikes were
used to select the codes. Score the first 1,300 ms of each strike,
including the onset offset within that window.

| Velocity 80 | Control 64/20 | Measured bank |
| --- | ---: | ---: |
| Key 43 | 2/24 | 18/24 |
| Key 52 | 2/24 | 21/24 |
| Key 60 | 2/24 | 17/24 |
| All | 6/72 | 56/72 |

Fourteen programs pass all three keys. All 16 misses exceed the
1 dB block limit, including a regression to 1.001 dB on 22 key 43.
Two also exceed 0.5 dB note RMS. All pass the dominant band check.
Investigate 17 key 60 at attack (4.755 dB), 40 key 60 at 1,000 ms
(6.674 dB) and 46 key 43 at 800 ms (3.785 dB). Full factory effects,
other velocities, complete tails and independent holdouts still
require separate comparisons.

#### Bass 587 attack and continuous bass velocities (#516)

Record a separate program 17 bypass strike on key 60 at velocity
80 with a 1,500 ms gate. Keep it separate from three new bypass
sessions on 17, 40 and 46. These each use keys 43, 52 and 60 at
velocities 64 and 96 with a 1,200 ms gate and 3,200 ms window.
All 19 recordings completed without clipping, unfinished tails,
XRuns or MIDI loss at 44.1 kHz and 512 frames.

```sh
python3 tools/bass_attack_bank.py BASE SOURCE_MANIFEST NEW.wav ATTACK --name B587N060
python3 tools/bass_ranges.py ATTACK RANGES
```

Start from `238c7ee8`. Align both channels of training take
`c21d7229` together before averaging at 39,568 Hz. Fit stored frames
400–899 against the mono source. The offset is 63 frames and the
gain is 0.672429. Preserve frames 0–7, blend back to the original
from frame 400 and keep the original loop. In ROM `c0ae3cb3`
only 1,104 bytes in frames 8–892 changed. Rebuilding the older
stereo sample with the default command still reproduces `05dbe6b5`.

The initial program 17 replay had no measurable attack for any of
the six new inputs. Its layer selectors matched only 48, 80 and
112. Join three identical layers on the same isolated key into
one covering 1–127. Compare each packed control byte independently
of the plan, including the unknown byte after the sample name.
Skip overlapping keys, different tunings, different samples and
existing ranges. This expanded 75 keys across 25 bass multisamples
and retained all 8,100 original assignments. The inferred range
outside the tested velocities still needs hardware verification.

The two builds of ROM
`95716b9093c1cc31ecc62a4c82248802ca41c47cbc57f5753d34e4171c32da73`
matched. Replay the three new schedules on firmware 1.02. Each
comparison uses both velocities on all three notes.

| Program | Passes | Worst note RMS dB | Worst 50 ms block dB | Worst dominant band dB |
| --- | ---: | ---: | ---: | ---: |
| 17 | 6/6 | 0.149 | 0.309 | 0.061 |
| 40 | 2/6 | 0.248 | 7.145 | 0.082 |
| 46 | 6/6 | 0.035 | 0.449 | 0.024 |

At the original bypass velocity 80, program 17 key 60 now has
0.167 dB note RMS, 0.215 dB worst block and 0.070 dB band error.
Program 40 key 60 and 46 key 43 still miss by 6.674 and 3.785 dB
respectively on the shorter 650 ms gate. Retain these failures
alongside the long-gate results.

On the preceding `238c7ee8` bank the complete stock MIDI batches for
05, 40 and 22 at velocity 112 passed 19/25, 9/26 and 5/26 selected
strikes respectively. Bass passed all three on 05, only key 43 on
40 and keys 52 and 60 on 22. Keep stock effects separate from
the bypass results.

#### Delayed level change in program 40 (#516)

The earlier B601N052 loop began at frame 13,653 at 43,380 Hz,
about 315 ms into the sample. Both keys 52 and 60 replay this
sample. Record index 601 dry at velocity 80 with a ten-second
gate and 1,600 ms release window for each of keys 52, 60 and 43.
All three 44,100 Hz recordings completed without XRuns, dropped
MIDI, clipping or unfinished tails at 512 frames. Restore 64 frames.
The first nine seconds show a change from approximately −41 to
−49 dBFS on each key. It begins earliest on 60, then on 52,
then on 43. Preserve the separate key 43 sample in this experiment.

```sh
python3 tools/bass_long_loop.py RANGES DRY_52_MANIFEST NEW.wav OUTPUT
```

The first 12,000 interpolated frames of the previous PCM match
the key 52 take at correlation 0.99999 and a gain of 14.12 dB.
On the nine-second held signal, search for a repeat up to 5,000
frames using the last four seconds. The 4,278.563-frame period
gives 132 stable windows starting at frame 101,430 (2.30 s),
with minimum correlation 0.9985 and maximum level drift 0.0331 dB.
Search 18,500–19,900 Hz to fit the longer prefix in the available
ROM space. The resulting mono record at 19,688 Hz contains 47,059
frames after phase matching, with loop entry 45,149. Sample start,
loop entry and last frame are exactly zero.

The new image has SHA-256
`bc204318ddafe3342b5cd9db4298b988d6148c7621d203a36e546b3d6a7a7149`.
All other PCM records and the 8,100 target assignments match.
This correction used only the new dry key 52 take for PCM.
The earlier bypass comparisons motivated the change, so the
following rechecks remain development measurements.

| Program 40 replay | Bass passes | Worst 52 block dB | Worst 60 block dB |
| --- | ---: | ---: | ---: |
| Bypass 64 and 96, 1,200 ms gate | 6/6 | 0.192 | 0.140 |
| Bypass 80, 650 ms gate | 3/3 | 0.173 | 0.123 |
| Stock 112, full batch | 3/3 | 0.275 | 0.418 |

In the stock batch the 52 and 60 block errors were previously
2.789 and 4.783 dB. The batch improved from 9/26 to 11/26
selected strikes. Remaining failures involve the other layers.
The long dry 43 recording also shows a delayed transition.
The present comparisons do not establish long-note agreement
on that key or the pitch limit across the keyboard.

### Drum velocity switches and hard strikes (#516)

Starting from the corrected 601 bank above, record dry pad 1 at
44,100 Hz with a 300 ms gate. Of 224 survey strikes, 217 cover
the seven indices below. Keep 427 out of the rebuild because its
low velocities remain ambiguous. Use drum_switches.py to compare
each attack against 48, 80 and 112, adding 127 for indices 413,
487 and 488. Require a unique matching sample and measurements
on both sides of each switch at consecutive velocities. Interior
gaps are inferred and velocities 1–19 are extrapolated.

| Index | First velocity of each sample |
| --- | --- |
| 179 | 1 G3, 61 G4, 101 G5 |
| 198 | 1 GX, 61 GY, 101 GZ |
| 413 | 1 MR, 103 MS, 125 D413H |
| 437 and 439 | 1 S437V080, 88 S437V112 |
| 487 | 1 OF, 58 OG, 125 D487H |
| 488 | 1 OH, 58 OI, 125 D488H |

Use drum_switch_bank.py with two additional velocity 127 takes
per hard layer, each gated for 1,250 ms. Averaging at 20 kHz
gives three mono records. Reducing B601N043 to mono saves 54,740
bytes with RMS error below two PCM16 units. All 8,100 existing
targets resolve to their original sample names after directory
renumbering. The resulting image has SHA-256
`f8f3fc05c8f68a122b89fcd6ffc91f3aace2228797aa601879a00e5bbadaa688`.

Use drum_switch_replay.py to score the 217 survey strikes against
firmware 1.02. Of these, 157 meet all three limits for note level,
tail and dominant band. A separate 27-strike set at velocities
45, 57, 58, 87, 102, 103, 124, 125 and 126 gives 9/9 for 413,
0/9 for 487 and 8/9 for 488. The first seven 487 strikes show
a level error near 5.2 dB. The OF and OG refits lack the gain
correction used by the other anchors.

Rebuilding with --normalize restores that correction and yields
`83995f2f572c2c95ecd8782e39b1a9cced6cad2ed90eeed8fe1c35b4cbe78373`.
All 27 now pass note and band limits. Eight fail in the first
50 ms after the gate. In a separate diagnostic, removing quiet
lead-in up to the last common zero before the −60 dB threshold
on OF, OG, D487H and D488H reduces those failures to six.
Keep this experimental trim outside the normalized build.
These rechecks inform development and require fresh holdouts.

The normalized image retains all six program 40 bypass passes
at keys 43, 52 and 60 and velocities 64 and 96. The largest
tail error on the changed key 43 is 0.4641 dB.

### Lead-in and measured release of 487 and 488 (#516)

After aligning attacks, the untrimmed samples lose energy in the
first 50 ms after Note Off. A quiet lead-in consumes part of the
gate. Compare three builds of the normalized bank above with the
same firmware, MIDI schedule and hardware take for each gate.
The 250 ms series uses velocities 47, 55, 60, 82, 99, 104, 121,
125 and 127 on 413, 487 and 488. All 27 hardware strikes were
usable, with zero XRuns and zero dropped MIDI events. The nine
413 strikes per series serve as unchanged controls.

| Normalized build | 300 ms passes | Worst tail dB | 250 ms passes | Worst tail dB |
| --- | ---: | ---: | ---: | ---: |
| Original lead-in | 19/27 | 21.776 | 10/27 | 23.529 |
| --trim threshold | 26/27 | 1.396 | 17/27 | 1.737 |
| --trim crossing | 27/27 | 0.756 | 27/27 | 0.906 |

The threshold version keeps one zero frame ahead of the first
sample above 1% of peak magnitude. On the four low-rate records,
a small precursor precedes a sign change into the main attack.
For --trim crossing, move the initial zero to that sign change
if the precursor is at most 3% of peak, the next frame exceeds
3% and a source frame spans more than 0.125 ms. This removes
26, 26, 30 and 25 frames from OF, OG, OH and OI respectively.
Both variants remove 115 and 113 frames from D487H and D488H.
The 4,450, 5,200 and 20,000 Hz rates describe reconstructed PCM.
All comparisons use 44,100 Hz stereo audio.

The crossing image built with drum_switch_bank.py --normalize
--trim crossing has SHA-256
`df4ea1edda373dd915baff4b97abb0779085baf9924763f9b521d2e5672c1ce5`.
Both series informed the choice of cut and count as development
measurements.

Compared with the normalized image, 979 of 985 packed records
are byte-identical. For the six changed records, all frames
after the new first zero match the original suffix byte for
byte. All six endpoints are zero at both ends. The shorter
records save 335 mono frames.

After fixing the crossing image, record two strikes per voice
and velocity at 46, 54, 59, 84, 98, 105, 122 and 126 with a
200 ms gate. All 32 takes were usable with zero XRuns and zero
dropped MIDI events. The capture hashes are disjoint from the
source strikes, switch survey and both development series.
Program 00 dry pad 1 passes 16/16 on 487 and 14/16 on 488.
Maximum note and band errors are 0.042 and 0.018 dB rounded
up. Both misses are in the first 50 ms after Note Off.

| 488 velocity | Repeat | Hardware right dBFS | Firmware right dBFS | Worst channel error dB |
| --- | ---: | ---: | ---: | ---: |
| 59 | 1 | −78.618 | −79.476 | 0.866 |
| 59 | 2 | −75.080 | −78.832 | 3.751 |
| 126 | 1 | −75.578 | −71.644 | 3.934 |
| 126 | 2 | −71.956 | −71.625 | 0.342 |

The hardware block varies by over 3.5 dB within each pair.
The direction of the discrepancy changes across velocities.
Keep both failures in the result. These measurements alone
cannot distinguish MIDI timing variation from variation in
the release envelope.

### Release behavior of 487 and 488 in factory kits (#516)

The decoded crossing image and its 8,100-target coverage agree on
35 factory pads for 487 and 30 for 488. Program 80 has both.
The other 63 programs have one each. All 65 pads currently use
decay 0. Test whether the factory pad stops after Note Off with
effects bypassed, keeping the original pad settings and tuning.
This test concerns factory playback. Keep the separate dry sample
acquisition controls unchanged.

Use tools/pad_gate_bank.py plan BANK FOLDER --indices 487 488,
with --programs to split the measurement into 80, 00–49 and
50–99 excluding 80. Select the kit before applying bypass.
Play each pad at 112 with 150 and 800 ms gates, retaining a
1,650 ms window per strike. The 10, 139 and 143 second captures
contain 4, 62 and 64 usable strikes at 44,100 Hz respectively,
with zero XRuns and zero dropped MIDI events. All 130 clip hashes
are distinct and outside the original 8,100 stock clips. JACK was
restored to 64 frames and both preamps to index 28.

Use the build action with all three folders. Check the schedules
and original audio, then compare the short and held strikes.
Require the normal note, band and decay limits and audible
agreement within 1 dB both 50 ms before and 50–100 ms after
the short gate. All 65 pairs passed. Maximum note, band and
block differences were 0.00046, 0.00330 and 0.15141 dB.

These pairs establish that sound continues after Note Off in
the measured windows. They do not identify an exact decay byte.
Test 99 as a candidate for the measured zero-valued pads only.
Verify the full packed image byte for byte with just the expected
edits at byte 12 of each pad record. The 65-byte trial has SHA-256
`d8f5e9f55f4719413a93d34a10121d98c44e52beda808bb0c7b0a4e53e57a3c5`.
The prepare and score actions keep the two gate lengths separate
when replaying these development measurements.

For the initial program 80 trial, use --programs 80 and just
the four relevant takes. Changing two bytes yields SHA-256
`89322e7444c30b3d3e06f3413a40afdd5337c20a496ce20c7e01e77758ce9f80`.
Use stock_replay.py with --rom and --sessions for the three
sr18-stock-program-80-v{48,80,112}-batch directories. Check the
complete source grid before selecting whole MIDI schedules. Verify
the saved ROM hash, stop cycle, event bytes and matching clip
hashes. Both builds were rescored from the 44.1 kHz renders.
These sessions cover 78 strikes. The remaining three program 80
strikes are drum pad 11 in other recordings.

| Percussion pad | Velocity | Worst block before (dB) | Worst block after (dB) |
| --- | ---: | ---: | ---: |
| 9 (488) | 48 | 27.901 | 14.067 |
| 9 (488) | 80 | 18.458 | 14.915 |
| 9 (488) | 112 | 18.658 | 14.932 |
| 10 (487) | 48 | 21.645 | 0.506 |
| 10 (487) | 80 | 17.121 | 1.123 |
| 10 (487) | 112 | 17.142 | 2.168 |

The three batches improved from 27/78 to 28/78. All six strikes
above pass both note and dominant band limits in both builds.
With effects bypassed, the two program 80 strikes on pad 10
pass with worst block errors of 0.161 and 0.123 dB or less.
On pad 9, both fail near 600 ms with errors above 70 dB.

### Extending the middle layer of 488 (#516)

Use pad_tail_bank.py with the verified 12-strike dry probe of 488,
firmware 1.02, --duration-ms 550 and --rate 10000. The layer
covering velocity 112 is OI, also used from 58 through 124.
The original trimmed record has 1,832 frames at 4,450 Hz. Align
the twelve velocity 112 attacks with delay refinement and fit the
mono average at 10,000 Hz. After removing 54 lead-in frames the
new record has 5,447 frames. The source rate, duration and method
of averaging all changed, so this experiment cannot isolate the
individual contribution of each.

Verify that only OI changes among 985 records and preserve all
8,100 target assignments. On the two-byte program 80 trial the
result has SHA-256
`19249dc2bac2a8aaf52dcaa911bd49ce559b13f6043a1726b0a255936a68ab0f`.
A separate rebuild matched byte for byte. With the 65-byte decay
trial the corresponding image has SHA-256
`4be1f2a5991eab88aea0928c4ae3ca27e5976dfabe1be4f978cdee53c9efb57c`.
For drum_switch_replay.py --holdout, pass the original switch
report and --derived GATE_REPORT TAIL_REPORT to check the bank
hashes in sequence and exclude the additional source recordings.

Replaying the two-byte trial with the new OI on program 80 pad 9
reduces bypassed worst block errors from 70.247 and 70.267 dB
to 0.138 and 0.185 dB for the 150 and 800 ms gates. Both pad 10
comparisons still pass. With the stock effects restored at 112,
the pad 9 error falls from 14.932 to 1.152 dB. The worst block
now starts at 700 ms. This still exceeds the 1 dB limit.

At velocity 80 the stock pad 9 block error falls from 14.915 to
0.427 dB. Pad 10 immediately follows it and improves from 1.123
to 0.756 dB in the same schedule. Only pad 9's OI record changed,
so the pad 10 result depends on preceding audio or firmware state.
Across the two stock batches at 80 and 112, 19/52 strikes now
pass the three limits, up from 17/52 on the two-byte trial.
Velocity 48 selects OH, a different record.

The complete 65-byte gate trial also reproduces the two-byte
program 80 trial's four-strike bypass WAV byte for byte
(SHA-256 `73028e39f086cbd0339904c1f8ada4031df30bbb212f829496d97a81b92c705d`).
This checks the selected program before changing OI.

Recheck the combined 65-byte and OI image against the earlier
dry sessions. These are development rechecks. The 200 ms series
still passes 30/32 with the same misses. Among the ten strikes
using OI, maximum note error fell from 0.0416 to 0.0081 dB and
maximum band error from 0.0167 to 0.0047 dB. Minimum attack
correlation increased from 0.99335 to 0.99905. The second strike
at velocity 59 regressed from 3.751 to 4.283 dB after Note Off.
The velocity 126 strike uses D488H and still misses by 3.934 dB.
The 250 ms series retains all 27 passes.
The 300 ms series also retains 27/27. For the five OI strikes
in each series, the maximum block error falls from 0.906 to
0.810 dB at 250 ms and from 0.052 to 0.011 dB at 300 ms.

### Shared low-velocity record OH (#516)

On combined image `4be1f2a5`, program 03 percussion pad 9 at 112
passes with a 0.4464 dB worst block error. The complete 26-strike
stock schedule passes 10/26. This tests the revised OI in a second
kit. At velocity 48, index 488 uses OH on 30 pads. Index 489
also uses OH on program 59 percussion pad 9.

Record twelve 48-velocity dry strikes separately for 488 and 489
with the same 3,300 ms window and 2,500 ms gate as the 112 probe.
The verified MIDI velocity selects the layer in pad_tail_bank.py.
For a shared record, include --alias MANIFEST for each other index.
Require disjoint audio, the same velocity, an attack correlation
of at least 0.999 and gain agreement within 0.02 dB. Apply the
same fractional delay to both channels for the whole comparison.
Check the waveform correlation and audible 50 ms blocks before
allowing the shared record to change.

For these two recordings the shift was 19.8074 frames at 44.1 kHz.
The attack correlation was 0.999986, the level difference was
−0.000394 dB and the stereo correlation over 1,205 ms was 0.999989.
The largest audible block difference was 0.024 dB. Only the twelve
488 strikes contribute to the new PCM.

Use --rate 5200 --duration-ms 800. The packed OH grows from
2,920 to 4,131 mono frames after trimming 29 frames of lead-in.
The SHA-256 is
`c3bec3b42d716991d4950a665eeb0c8c7e1882cb727d78a61d2b8456c39d40e6`.
All other records and 8,100 target assignments match.

Compare percussion pad 9 on programs 03 and 80 with effects
bypassed. Use velocities 48 and 55, gates of 150 and 900 ms
and a 1,750 ms window. All eight takes were outside the source
and gate measurements. The original record failed all eight on
decay. All eight pass with the new OH, with maximum note, block
and band errors below 0.005, 0.145 and 0.015 dB respectively.

On program 59 pad 9, verify the 48-velocity hardware pair
separately. Use pad_gate_bank.py with --indices 489 --programs 59
--velocity 48 --held-ms 900. The largest difference between
the hardware strikes is 0.040 dB. The bank still stops the
short strike early. Testing decay 99 changes one byte at offset
33,525,344. The new SHA-256 is
`05b847493f29884187ed8a22da763909b66c56dbda6ad142f6a251079242f608`.
The short and held errors are now 0.0873 and 0.1268 dB.
Count both as development measurements. The four new capture
sessions yielded 34 usable takes with zero XRuns and no lost
MIDI events. JACK returned to 44,100 Hz and 64 frames.

Pass the gate and tail reports to drum_switch_replay.py --derived
in build order. The exclusion list includes the other index's
probe even when its audio only verified the shared record.
The 391 source, survey and gate hashes are disjoint from the
original 8,100 stock clips and from the eight new bypass checks.

Replay the 48-velocity stock schedules for programs 03, 59 and
80 on `05b84749` with stock_replay.py. Use the original gap
session for 03 and batch sessions for 59 and 80. All 80 selected
strikes are measurable. Of these, 29 pass all three limits, 13
miss note RMS, 46 miss the decay limit and all pass the band
check. The following table covers percussion pad 9 only.

| Program | Index | Note dB | Band dB | Worst block dB | Block start ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 03 | 488 | 0.005 | 0.010 | 0.102 | 850 |
| 59 | 489 | 0.023 | 0.015 | 3.837 | 500 |
| 80 | 488 | 0.007 | 0.008 | 9.861 | 950 |

Program 80's worst block is now too loud on the right. The
hardware measures −88.995 dBFS and the emulator −79.134 dBFS.
On the 488 dry training recording, the two six-strike averages
have correlations above 0.98 on both channels from 600–650 ms.
They fall below 0.12 from 700–750 ms. The last part of the
packed OH record beyond 700 ms has a peak of one PCM16 unit.

To test this interval, repeat the tail build on `05b84749` with
--duration-ms 705, retaining the 5 ms pre-attack allowance before
trimming. The resulting SHA-256 is
`5550bad7ebb6f766d65fdf9543bb2074505c4eb05ab5bbb9e5172a71ef0e97ca`.
Its first 3,636 OH frames are byte-identical to the longer trial.
Frame 3,637 is the new zero endpoint.

On the same 26 program 80 strikes at velocity 48, the shorter
record moves the worst pad 9 block to 900 ms, with an error of
8.254 dB. Both versions pass 11/26. Shortening this quiet region
alone cannot explain the remaining discrepancy. Keep the 705 ms
build experimental. Rebuilding OI from the original 112 probe
with the velocity-aware selection reproduces `4be1f2a5` exactly.

#### Isolating the quiet percussion tail with matched effect settings

Use image `05b84749` and firmware 1.02. Play percussion pad 9
(note 65) in programs 03, 59 and 80 at velocity 48, with a
250 ms gate and 1,800 ms window. All three use OH at this
velocity. Record all eight switch combinations, starting with
stock, then repeat stock. Use `pad_effect_replay.py prepare ROM
OUTPUT FOLDERS...`, render each generated case and run the same
command with `score`. The report pairs strikes differing by
one switch and compares the two hardware stock takes at unity
gain. The largest hardware repeat error is 0.109 dB or less.

Worst absolute stereo decay block error in dB against hardware

| Disabled | 03 | 59 | 80 |
| --- | ---: | ---: | ---: |
| None | 0.237 | 7.123 | 9.839 |
| Reverb | 0.142 | 0.033 | 17.398 |
| Compressor and EQ | 0.074 | 0.037 | 0.183 |
| All | 0.055 | 0.067 | 0.112 |
| Compressor | 0.073 | 3.605 | 0.136 |
| EQ | 0.206 | 0.065 | 0.185 |
| Reverb and compressor | 0.077 | 0.042 | 0.067 |
| Reverb and EQ | 0.161 | 0.056 | 0.144 |
| Restored stock | 0.167 | 7.108 | 10.181 |

All 27 pass note and band limits. With reverb disabled, program
80 reaches −79.06 dBFS on the right at 950–1,000 ms where the
hardware measures −96.46 dBFS. All 12 EQ-off comparisons pass.

Use the reverb-off session as REFERENCE for
`pad_effect_controls.py plan ROM FIRMWARE REFERENCE OUTPUT FOLDERS...`.
Supply five folders in the order below. After recording, run
`prepare`, render and run `score` with the same arguments.

| Reverb off, additional change | 03 | 59 | 80 |
| --- | ---: | ---: | ---: |
| Zero only the low gain | 0.068 | 0.094 | 0.078 |
| Zero all gains except low | 0.192 | 0.025 | 12.843 |
| Write decoded EQ | 0.197 | 0.032 | 17.901 |
| Write decoded compressor | 0.232 | 0.044 | 17.647 |
| Write both | 0.245 | 0.039 | 14.544 |

Writing the decoded settings on hardware changes the measured
decay blocks by at most 0.174 dB against REFERENCE. Zeroing
the low gain changes them by up to 2.093 dB. Keep the factory
gain. A separate OH rebuild with a 15 Hz high-pass increases
stock errors to 0.319, 8.119 and 11.289 dB. Discard that trial.
The low band exposes the discrepancy. Its cause remains open.

All 42 clips have distinct hashes disjoint from the baseline
and bank source sets. Each of the 14 hardware runs captured
485,100 frames at 44.1 kHz, 512 frames per period and preamps
28/28 with zero XRuns or lost MIDI events. These are diagnostic
runs. Live qualification at 64 frames remains separate.

#### Block boundaries and the OH endpoint

Using the unchanged 1.02 loader, image `05b84749` and the reverb-off
03/59/80 schedule above, change only the Blackfin CodeSelection
in the application block preparation from extended_blocks to
basic_blocks. Use a separate empty cache for the latter. Stop at
cycle 5,600,004,452. The SPORT0 trace of both variants has SHA-256
`16e0d90a3d4d275ccea7fc3c22f5c1b76bb0315aeb3dce5989f7ff3f5c455338`.
All 606,659 stereo frames agree before resampling. Both
runs stopped at cycle 5,600,004,455 at PC 0xffa0976a. This check is
limited to SPORT output. Both variants use the same AOT backend.

Rebuild OH from index 489 with the 488 manifest as --alias.
Use pad_tail_bank.py on `05b84749` at 5,200 Hz. Its edge_windows
now report centered correlation and uncentered RMS per channel
every 5 ms around the proposed end. Round each time boundary
independently at 44.1 kHz. Use the same delay from the attack
for the whole waveform. All times include the 5 ms lead-in.
The correlations fall from 0.944/0.932 at 670 ms to 0.850/0.820
at 680 ms and 0.332/0.323 at 690 ms. This indicates where the
two recordings start to disagree. It cannot identify the exact
factory sample length.

Worst absolute stock decay block error in dB at velocity 48

| PCM source | Duration ms | 03 | 59 | 80 |
| --- | ---: | ---: | ---: | ---: |
| 488 | 800 | 0.237 | 7.123 | 9.839 |
| 488 | 685 | 0.237 | 3.998 | 8.366 |
| 489 | 675 | 0.508 | 3.440 | 0.781 |
| 489 | 680 | 0.279 | 2.986 | 0.264 |
| 489 | 685 | 0.279 | 2.312 | 0.264 |

Select the last candidate for a separate factory sweep. Twelve
strikes of 489 contribute to the PCM. After trimming 26 frames
the record has 3,536 mono frames. The rebuilt image has SHA-256
`e38b4a6c4b99624533924b8ae7506a6ed017dbe52e140577fcc72fa020b8937a`.
The independent build using the verified alias reproduces it
byte for byte. No other record or target assignment changed.

Use `pad_tail_replay.py plan BANK FOLDER OUTPUT REPORTS...`.
Start the chain with the confirmed switch bank and append the
gate and tail reports in build order. The last tail determines
the record and velocity. Rebuild the program mappings for that
velocity, including every pad where that record is a layer.
For OH the schedule has one percussion pad 9 strike for each
of 31 programs. Use the factory effects, 250 ms gate and
1,800 ms capture window. After recording run prepare, render
the case and run score for each bank. Exclude source, gate,
alias and survey recordings from both comparisons.

The new 44.1 kHz hardware session captured 3,924,900 frames
and 254 MIDI events at a 512-frame period and gains 28/28.
All 31 takes are usable with zero XRuns, drops, clipped attacks
or unfinished tails. Their hashes are also distinct from the
8,100 selected factory recordings and the 42 effect probes.
JACK returned to 64 frames, with four connections restored.

On `e38b4a6c`, 30/31 strikes pass the note, band and decay
screen. Across all 31, note error stays below 0.024 dB and band
error below 0.030 dB. The one failure is program 59. At 450–500 ms
on the left the hardware measures −81.763 dBFS and the firmware
−79.531 dBFS. The block counts because at least one path reaches
−80 dBFS. Keep this failure in the report. This sweep tests one
layer of one sound across 31 kits. Full-kit and live checks remain
open.

A separate development trial averaged the 488 and 489 probes
after compensating the attack delay on both channels. At the same
685 ms duration the stock 03/59/80 errors were 0.140/3.099/0.215 dB.
Keep the single-source candidate for further testing.

The exact same 31 strikes on `05b84749` pass 23/31. The largest
decay error is 18.147 dB on 87. Programs 09, 19, 22, 28, 80, 87
and 92 move into tolerance with `e38b4a6c`, and all 23 previous
passes remain within tolerance. Program 59 improves from 7.129
to 2.232 dB. Use `e38b4a6c` for the next OH checks. Keep the
separate 8,100-target baseline tied to its original ROM hash.

### Note length on all 50 assignments of 492 (#516)

Decode the factory assignments on `e38b4a6c`. Percussion pad 10
uses index 492 in 50 programs. The three standard velocities
select the same OO record. It has 3,952 mono frames at 5,200 Hz.
Use pad_gate_bank.py with --indices 492, velocity 112, holds of
150 and 800 ms, and a 1,650 ms recording window with effects
bypassed. In ascending program order, split the assignments into
groups of 6, 22 and 22. The first group covers 01, 02, 03, 06,
09 and 12.

All 100 hardware strikes were usable. The three sessions captured
10,010,700 frames at 44.1 kHz with preamps 28/28, a 512-frame
period, zero XRuns and no dropped MIDI events. JACK returned
to 64 frames with the same gains and four audio connections.
The 100 hashes are unique and disjoint from the bank source
chain, the switch survey and the original 8,100 factory takes.

All 50 short and held hardware pairs pass the sustained test.
The maximum differences are 0.0024 dB for note level, 0.0039 dB
for the dominant band and 0.217 dB for a decay block. Rebuild
with decay 99 on the 48 assignments where the value was zero.
Programs 09 and 21 already have 99. The only changes in the
packed image are those 48 bytes. Its SHA-256 is
`fe4c0cda208d6b7e978412b3241bb0e201c62c71b01c7d4c6a65fa028a210d31`.

Use prepare and score on the first group with the preceding
image and on all groups with the new one. The pairs report
matches each recording hash to its own program, layer, pad,
note, velocity and duration. It counts both passes, short only,
held only, neither and unresolved pairs separately. A failure
on one duration remains visible even if the other passes.

On the preceding image, all six held strikes pass. Only 09
passes at 150 ms. In the other five the firmware is already
effectively silent during an audible hardware block. For example,
on 01 the right channel measures −66.33 dBFS on hardware and
below −190 dBFS in the render at 350–400 ms.

On `fe4c0cda` both durations pass on each of the 50 pads.
The first six assignments improve from 7/12 to 12/12 strikes.
For the other 44 this run measures the new bank only.

| Gate ms | Strikes | Max note dB | Max band dB | Max block dB |
| ---: | ---: | ---: | ---: | ---: |
| 150 | 50 | 0.027 | 0.011 | 0.354 |
| 800 | 50 | 0.027 | 0.011 | 0.298 |

The same takes establish the gate behavior and score the replay.
Treat this as a development check. Stock effects, other velocities
and independent holdout recordings still need verification.

#### Prioritizing the remaining gate measurements

Run `pad_gate_survey.py ROM STOCK CAPTURES` on `fe4c0cda`.
Use the same verified velocity-80 stock and bypass selection as
stock_routes.py. All 2,400 drum and percussion hash pairs agree
with the earlier route survey. At 1,193 of these addresses the
reconstruction still has decay zero. Using the capture detector's
last active window at least 100 ms after Note Off gives an initial
list of 845.

For a common signal test, apply the 20 Hz analysis high-pass
to each bypass capture and use Note Off on the MIDI timeline.
Require at least −80 dBFS RMS in the same channel during both
50–100 and 100–150 ms after Note Off. Among the decay-zero pads,
484 drum and 232 percussion addresses meet this condition.
All 716 were in the initial list. The leading multisample indices
are 427 with 30 candidates and 483 with 28. All 50 assignments of
492 also have measurable signal in these windows, with decay 99
on the new image.

This ranks candidates for independent comparisons at different
gate lengths. A voice can continue into a release stage after
Note Off. The ranking alone cannot establish the decay byte.

### Gate and source checks on percussion indices 427 and 483 (#516)

Use pad_gate_bank.py on `fe4c0cda` with --indices 427 483,
--velocity 80 and --held-ms 800. The two groups occupy 32 and
30 pads across 47 programs. In ascending order split the programs
into groups of 5, 17, 17 and 8. Capture the 150 and 800 ms notes
in 1,650 ms windows with all master effects bypassed. The first
group covers 01–05. Program 03 includes two pads using 483.

All 124 takes were usable and distinct. The four sessions recorded
11,862,900 frames at 44.1 kHz, JACK period 512, preamps 28/28,
zero XRuns and no MIDI losses. All 62 hardware pairs pass the
sustained check. Maximum note, dominant band and block differences
are 0.0016, 0.0114 and 0.813 dB or less. The resulting 30 and
28 changes to decay 99 give SHA-256
`2dcad9169e61866d1e29980354eb7eaa0fe8fd03f031697a4a61b09b326b10a7`.

#### Fitting the longer O9 in the packed image

With that image as the baseline use pad_tail_bank.py with the
original indexed dry 483 manifest and the following options.

```
--extend-anchor c9cceb52cb929beadc5e4737d5fecd0e7ebd5a1a47b567bf81b13819b6db36fa
--rate 27800 --duration-ms 800 --mono-loop B628N043
```

Check the original MIDI schedule, velocity and gain before fitting.
The 480 ms and 800 ms records contain 13,344 and 22,240 mono frames.
The first 120 ms match exactly in the WAV and in packed PCM.
Without a space reduction the image exceeds 32 MiB. An initial
trial on B624N043 had the wrong sign immediately before loop
entry. Discard it. The B628N043 version saves 56,268 PCM bytes
and preserves 28,134 frames, 43,353 Hz playback rate and loop
start 24,596. The start, loop point and end are zero. Entry
and wrap cross in the same direction. The channel reduction
differs from the original stereo PCM by 1.640 RMS units or less,
at most 7 units per sample and at most 0.5 unit from the mean.

The resulting SHA-256 is
`cff078987ac07de4b5d2ea8e6397beb335315e046a6bb9e963e0ab2eb42dce0f`.
All other sample records and the 8,100 target assignments match
the preceding image. Applying the same PCM changes to `fe4c0cda`
produces `7916e696b21cc691f746bf9f661f396cdf62ec5d638a79809cbee90b5510f4b3`.
Changing the 58 decay bytes at the relocated program addresses
in this second image reproduces `cff07898` exactly.

#### Bass loop regression and independent stock notes

Use `pad_loop_replay.py prepare REPORT FOLDER STEREO MONO OUTPUT`
and then score with the same arguments after rendering. Use the
report for `7916e696`, original bank `fe4c0cda` and trial bank
`7916e696`. The schedule plays bass note 43 on program 35 with
effects bypassed at velocities 48, 80 and 112. Use a 1,800 ms
hold, 3,200 ms window and restore_first. The tool checks the
selected loop against the decoded kit, key and velocity ranges
and the full bass target list for this record.

After onset alignment, compare the dominant partial above 20 Hz
in three 550 ms intervals starting at 250, 800 and 1,250 ms.
The largest pitch change from the stereo render is 0.0047 cent
or less. Against hardware the maximum is below 0.371 cent for
both banks. The difference signal over the entire hold is below
−88.87 dBFS on each channel.

| Velocity | Stereo maximum block dB | Mono maximum block dB |
| ---: | ---: | ---: |
| 48 | 1.495 | 1.492 |
| 80 | 0.745 | 0.743 |
| 112 | 0.598 | 0.598 |

The first note still fails on the release at 1,850 ms. Both
other notes pass note, band and tail limits. Keep the original
stereo source for further loop work.

On `7916e696` also test percussion pad 10 on 01, 02, 03 and 35
with stock effects, velocities 48 and 80, gate 210 ms and
window 3,100 ms. All eight 492 strikes pass with maximum note,
band and block errors below 0.036, 0.013 and 0.321 dB. These
are independent of the earlier 150 and 800 ms gate recordings.
Both new sessions at 44.1 kHz and 512 frames with preamps 28/28
had no XRuns, drops, clipped strikes or unfinished tails. JACK
returned to 64 frames with four connections.

#### Separating decay and sample length on 427 and 483

Replay the first nine pads at velocity 80 with effects bypassed
on `fe4c0cda`, `2dcad916` and `cff07898`. The number of short
notes meeting the three audio limits rises from 1/9 to 9/9 with
the decay edits alone. All nine held notes pass on each bank.
The 800 ms O9 retains all passes.

On all four bypass groups with `cff07898`, both gates pass
for all 30 pads assigned to 483. Maximum note, band and block
errors are 0.207, 0.243 and 0.940 dB or less. For 427, 28/32
pads pass at each gate. Programs 16, 23, 42 and 49 fail at
550–600 ms at both durations. All eight misses are confined
to the tail. The 580 ms Mo record ends inside this block.

Run pad_tail_bank.py on `cff07898` using the original dry
velocity-80 manifest for 427 with these arguments.

```
--extend-anchor 266261cf600600b31c6f4e01304c3ba13760a67314d35adeb29ed31e7201c7b9
--rate 5200 --duration-ms 800
```

This extends only Mo and yields SHA-256
`66aaa97ae66a2c74d6361a0ed0e91757cfc7dfdb2bc3a546a0db739f99a59ee2`.
On the second bypass group, programs 16 and 23 now pass at
both durations. The other 44 passes remain intact.

With stock effects, use the prior factory483v80 recording and
the stock_multisample.py schedule. Compare `2dcad916` to
`cff07898` on the same 30 strikes. The longer O9 improves
the count from 3 to 25, retaining all three prior passes.
Programs 17, 22, 57 and 63 still miss level, band and decay.
Program 47 misses decay only. The factory recordings are
development rechecks from earlier in this audit.

The complete bypass replay on `66aaa97a` retains all 116 prior
passes and fixes eight tails. All 62 pads now pass at both 150
and 800 ms with velocity 80. The combined scores agree row for
row with the three partial reports (24, 21 and 17 pads), with
62 distinct hardware takes per gate. Programs 42 and 49 improve
alongside 16 and 23. Across the 64 strikes on 427, maximum note,
band and decay errors are below 0.010, 0.013 and 0.366 dB.
Velocity switching below 48 on 427 remains unresolved.

#### Splitting the attack and decay bandwidth of 483

For a controlled trial on `66aaa97a`, rebuild O9 twice from
one dry strike. Require the 27,800 Hz fit to reproduce the
entire packed original after applying the plan gain. Fit the
attack at the internal 43,403 Hz player rate. Interpolate the
lower-rate fit with the truncated Q15 phase step and crossfade
on the player timeline with a raised cosine from 360 to 410 ms.
Keep both endpoints at zero. Apply the source gain once to the
combined PCM. Using the already attenuated ROM tail would apply
another −5.20 dB and led to 28 decay failures at velocity 80 in
a discarded trial. External capture and replay remain at 44,100 Hz.

Run pad_tail_bank.py on `66aaa97a` with the original dry
velocity-80 manifest for 483 and the following options.

```
--extend-anchor c9cceb52cb929beadc5e4737d5fecd0e7ebd5a1a47b567bf81b13819b6db36fa
--rate 43403 --duration-ms 800 --blend-ms 360 410
```

The result matches the independently built trial image byte
for byte, with SHA-256
`88341f907c18b844a54826af244984f772949da7ff7f12e7eec0a5d4e4d7eea6`.

On the three factory483v recordings, score the 480 and 800 ms
versions at 27,800 Hz against identical hardware strikes. The
combined reports reproduce all per-velocity rows. No pass was
lost and all 90 strikes were measured on each image.

| Velocity | 480 ms, `2dcad916` | 800 ms, `cff07898` |
| ---: | ---: | ---: |
| 48 | 11/30 | 26/30 |
| 80 | 3/30 | 25/30 |
| 112 | 2/30 | 23/30 |
| Total | 16/90 | 74/90 |

The remaining 16 failures include all three velocities on
programs 17, 22, 57 and 63. The other four miss decay only,
on 47 at 80 and 112 and on 03 and 26 at 112.

The blended attack on `88341f90` passes 23, 23 and 18 at
velocities 48, 80 and 112. Compare all 90 hashes and the
individual scores with `cff07898`. The two banks agree on
62 passes and 14 failures. Two strikes improve and twelve
regress. Band failures fall from twelve to zero. Note failures
fall from twelve to three, all on program 47 with 0.769–0.776 dB
of error. Decay failures rise from 16 to 26. Retain the 800 ms
27,800 Hz O9 as the stronger overall candidate. Neither bank
qualifies on all stock uses.

#### Velocity tuning on index 427

Record the dry drum at every velocity on pad 1, note 36,
channel 10, kit 00 with a 300 ms gate and 1,100 ms window.
Split the recording into 20–55, 56–91, 92–127 and 1–19. All
127 strikes were usable with zero XRuns, lost MIDI events,
clipping or incomplete tails at 44,100 Hz, 512 frames and
preamps 28/28. JACK returned to 64 frames and four connections.

The earlier seven-velocity probe showed a progressive time
shift relative to the 48 and 80 anchors. In a sweep of integer
offsets from −13 to +13 cents, the closest attack to 20 was
48 at −10 cents. For 64 it was 80 at −10 cents. Use these
two hypotheses alongside the three unchanged anchors. Require
a single match with correlation at least 0.995 in each of two
60 ms windows and at most 0.5 dB of gain error after allowing
for velocity. Fit the five regions on the 108 new strikes
from 20 through 127, using the older probe as the reference.

```sh
python3 tools/drum_tuning_bank.py BANK REFERENCE TRIAL V20 V56 V92 --index 427 > tuning.json
python3 tools/drum_switch_replay.py prepare tuning.json TRIAL/pads.rom V1 OUTPUT --holdout
```

Render the schedule through firmware 1.02, then repeat the
second command with score in place of prepare. For the three
training sessions omit --holdout. Starting from `66aaa97a`
gives SHA-256
`0a8d14e74c3306a34c6562a551c469242a9cb9467d83341e62112f3d61bf572c`.
All packed samples and all existing factory target mappings
at the three anchor velocities remain unchanged.

| Velocities | Record | Tuning in cents | Measured switch evidence |
| --- | --- | ---: | --- |
| 1–25 | Mn | −10 | 20–25 |
| 26–50 | Mn | 0 | 26–50 |
| 51–76 | Mo | −10 | 51–76 |
| 77–100 | Mo | 0 | 77–100 |
| 101–127 | Mp | 0 | 101–127 |

The first region extends below the fitting data. The separate
1–19 recording was inspected during development. It contains
no training hashes. All 18 strikes from 2 through 19 pass
note, band and tail limits. Velocity 1 remains unresolved by
the audibility check. Its aligned 300 ms RMS was −75.49 and
−75.51 dBFS on hardware and −75.54 dBFS on both emulator
channels. This diagnostic does not establish a tail pass.

Across the full sweep, the replay resolves 126 distinct strikes.
All 126 pass note and band limits. Of those, 65 also pass decay.
Every decay miss has its largest error at 300–350 ms, directly
after Note Off. At velocity 56 the worst channel measures −74.66
dBFS on hardware and −94.96 dBFS in the replay. Treat these
as release discrepancies even with very similar attacks.

| Velocities | Within all three limits | Unresolved | Decay misses |
| --- | ---: | ---: | ---: |
| 1–25 | 24 | 1 | 0 |
| 26–50 | 12 | 0 | 13 |
| 51–76 | 1 | 0 | 25 |
| 77–100 | 1 | 0 | 23 |
| 101–127 | 27 | 0 | 0 |

Repeat velocities 56, 74, 80 and 91 at 44,100 Hz and 64 frames
with the same 300 ms gate. The four new audio hashes are disjoint
from all tuning references and sweep inputs. The capture receipt
reports no XRuns or lost MIDI events while armed. Velocity 74
passes again. The other three still miss the 300–350 ms block
by 20.65–22.17 dB (rounded). Reducing the JACK period alone did
not resolve the release errors.

The 64-frame session is unsuitable for live qualification.
JACK logged a client XRun during setup. Three other runs at
64 frames had 13, 23 and 57 XRuns while armed, respectively,
with no lost MIDI events. Exclude them from the audio comparison.
The first two ran with background renders paused. CPU affinity
alone did not give repeatable operation.

#### Full factory bypass comparison before extending OI

The complete firmware replay on `d8f5e9f5` confirms the split
first observed on program 80. With the 65 decay edits, all
35 pads assigned to 487 pass both gates at velocity 112. All
30 assigned to 488 miss decay at both gates while passing
note and band limits. For each gate, the worst block begins
at 550 ms on one pad, 600 ms on 23 and 650 ms on six.
These are the original development recordings with effects
bypassed. This comparison predates the longer OI sample.

Repeat the complete bypass test with only OI replaced. The
`4be1f2a5991eab88aea0928c4ae3ca27e5976dfabe1be4f978cdee53c9efb57c`
image retains all 70 passes on 487. All 60 strikes on 488 now
pass. Compare the sets of 130 unique hardware hashes and check
the decoded sample records on both images. OI is the sole
record that changed. Across both gates the maximum note, band
and block errors are below 0.032, 0.017 and 0.312 dB. This
result concerns velocity 112 with stock effects bypassed.

#### Timing the release of 427 against a sustained note

With the same dry settings used for the 127 velocities, make
three separate recordings at gates 300, 325 and 800 ms. Each
plays velocities 23, 35, 48, 56, 64, 74, 76, 77, 80, 91,
100 and 112 in that order. All 36 takes are usable and disjoint
from the tuning and reference strikes. There were no XRuns or
lost MIDI events at 44,100 Hz and 512 frames. The original four
connections, preamps 28/28 and 64-frame period were verified
after the recordings.

Build the same five velocity regions with drum_tuning_bank.py,
adding --trim. Trim to the attack crossing on each mono record.
Require the original waveform after the first zero to survive
packing exactly, along with its rate and final zero. The cuts
are 22 frames at 4,450 Hz for Mn, 27 at 5,200 Hz for Mo and 32
at 6,000 Hz for Mp. The new SHA-256 is
`47e833d9b322f863252fb75dfe65fb30d4cf4d9f974fbaabc711444496f6c10f`.

Prepare, render and score each session with drum_switch_replay.py
and --holdout. Compare each short session against the 800 ms
session on the same bank.

```sh
python3 tools/drum_release_replay.py REPORT BANK SHORT HELD SHORT_OUTPUT HELD_OUTPUT
```

Use the same calibrated attack alignment and gate frames as
stock_replay.py. Check both recordings for identical Note On
times, order, velocities, controls and capture windows, with
distinct audio hashes. Measure the confirmed 6 dB drop relative
to each path's own held strike. Only the held controls move
during this measurement. The short-note scores retain their
original alignment.

| Gate | Original passes | Trimmed passes | Confirmed crossings | Median absolute delta before / after, ms |
| ---: | ---: | ---: | ---: | ---: |
| 300 ms | 3/12 | 8/12 | 11 | 5.624 / 0.136 |
| 325 ms | 6/12 | 11/12 | 10 | 5.533 / 0.079 |
| 800 ms | 12/12 | 12/12 | — | — |

Across both short gates 18 of 21 measurable crossings are
within 1 ms after trimming, up from zero. The other three
miss by absolute deltas of 1.043 ms (48 at 300 ms), 1.247 ms
and 1.610 ms (56 and 64 at 325 ms). The original and trimmed
comparisons both lack a confirmed crossing at 112 on both
gates and at 23 on the 325 ms gate. Keep these unresolved.

The trimmed bank gains eleven audio passes and loses one at
64 on the 325 ms gate. Four misses persist at 48, 56, 74 and 77
on the 300 ms gate. Note and band errors across all 36 strikes
stay below 0.157 and 0.103 dB. The initial comparison motivated
the trim, so these numbers are development evidence.

Replay all 127 earlier velocities with the trimmed image and
check the individual hardware hashes against the original run.
The score improves from 65 to 108 within limits. There are
45 gains, 63 retained passes, 16 persistent misses and two
regressions. Velocity 1 remains below the audibility threshold.
All 126 measured note and band scores pass. The 18 remaining
misses peak in the 300–350 ms block. These include regressions
at 74 and 87 from 0.070 and 0.111 dB to 13.145 and 11.082 dB
respectively. A fresh 300 ms recording of 74 above has a much
smaller 1.054 dB error. Investigate timing consistency before
deciding whether any further PCM change is justified.

#### Applying the crossing test to other mono drums

Run tools/drum_trim_survey.py on `47e833d9`. Consider individual
mapped drum and percussion records with a complete mono PCM16
source at the packed rate and no loop. Verify the source hash.
Require the cut picked by drum_switch_bank.attack_start in
crossing mode to fall within 4–6 ms of the start, with opposite
signs or a zero at the cut. Rank by the number of stock targets
using the record. There are 441 candidates with 3,482 such
targets. These counts measure reach only. An audible attack
or quiet precursor can still be damaged by a cut.

Test the eleven records with at least 40 uses each. These
account for 1,104 stock targets, with 14 distinct indices
selecting the records at velocity 80. Require all users of
each selected sample. The dry pilot uses these indices in
the order shown, 1,300 ms windows and separate 200 and 800 ms
gates. Both sessions recorded 14 usable takes at 44,100 Hz
and 512 frames with no XRuns or MIDI losses. Verify the return
to 64 frames and unchanged 28/28 preamp settings.

```sh
python3 tools/drum_trim_bank.py BANK TRIAL --velocity 80 \
  --indices 412 424 492 426 428 435 415 434 429 483 413 325 207 418 > trial.json
python3 tools/drum_switch_replay.py prepare trial.json BANK/pads.rom SHORT SHORT_OUTPUT
```

Use the same trial report for both banks and both gates.
Render each saved schedule separately, then score with the
same arguments. For paired timing, run drum_release_replay.py
as above with --development. Trim surveys carry no independent
source receipts. The two accepted image hashes are `47e833d9`
and the trimmed trial
`0157327bdfee2f9b1e92be0f97e95264c67af5959ede06485e6b9b6e0203864d`.

At 200 ms, six decay failures become passes and all eight
other passes survive. The records for 492, 325 and 207 and
the shared record for 426, 428 and 435 account for the gains.
Maximum note, band and block errors on the 14 short notes
are below 0.427, 0.808 and 0.905 dB respectively.

At 800 ms, 207 also improves. All 14 long notes now pass,
with maximum note, band and block errors below 0.287, 0.811
and 0.521 dB. Overall, the two schedules go from 21 to 28 of
28 without losing any passes. The short versus held comparison
resolves a 6 dB crossing for six indices (492, 426, 428, 435,
325 and 418). On these, absolute timing differences fall from
5.419–6.032 ms to 0.045–0.726 ms. The other eight lack a
confirmed crossing on at least one path. These dry results
cannot establish performance with factory effects enabled.

### Mixed velocity checks for drum sample starts

Use `tools/drum_trim_batches.py build BASELINE TRIAL --limit 14`
with the previous pilot bank (`0157327b`). This ranks the remaining
430 candidates by affected stock strikes (2,378). Keep all aliases
of a sample in the same batch. Prefer velocity 80 if available,
otherwise take the highest surveyed velocity. The resulting 32
batches cover 439 distinct pairs on 301 multisample indices.
There are 78 strikes at 48, 267 at 80 and 94 at 112. Check each
selection against the packed layers at key 64 in both images.
The experimental ROM is
`942b089006faa8bac4eaf438998955bf37c1cc1e75e517658cd6260ba6bfb8a7`.

Use the `plan` subcommand with `TRIAL/batch-00.json CAPTURE --gate-ms 200`
and again with a separate directory and 800 ms. Capture dry stereo
at 44.1 kHz. Pass the batch JSON to `drum_switch_replay.py` for
both banks. Verify the complete capture schedule including strikes
on repeated indices. Use these recordings for development only.

The first batch covers 379 stock targets. At 200 ms the trial
gains four passes and loses one (10/14 to 13/14). At 800 ms
one gain and one loss leave 13/14 passing. Index 464 regresses
at both gates with approximately 0.78 dB note error. Keep its
previous start in the follow-up experiment. The remaining batches
have only been checked for selection and scheduling.

### Rock01 live diagnostic

Use the same local Rock01 MIDI excerpt with firmware 1.02 and
`942b0890` at 44.1 kHz and 64 frames. Connect JACK MIDI directly
and record both output ports with monitoring disconnected. The
per-period budget is 1.451 ms. In a local experiment delaying
output by another 64 frames, one run logged 6,522 callbacks,
78 XRuns, 5,334 missing audio periods and a p99 render time of
3,631 microseconds. Only 122 of 123 sent events reached the
client before shutdown, despite zero reported queue drops.
Other runs stopped on clock discontinuities, including repeats
with the emulator callback running at RR priority 15. Reject
the extra period. Offline renders and buffered playback do not
qualify as live measurements.

### Rock and Metal pad coverage

Run `program_coverage.build_coverage` on the same experimental
plan with programs `[46, *range(54, 70)]`, velocities `range(1, 128)`
and PCM alignment enabled. Check the rebuilt bytes against the
trial ROM before filtering the drum rows. The 204 pads have
25,908 possible nonzero velocity selections. Of these, 12,994
are mapped, 762 use shared PCM and 12,152 lack a matching layer.
All gaps are on 98 pads using 43 multisamples with only three
explicit velocities. On Metal these are indices 207, 292, 268
and 300. On Rock01 they are 93, 119, 270 (two pads) and 277.
The three-velocity stock screen alone cannot establish live
playability. This is a directory check, not an acoustic test.

The first Rock01 session at velocity 80 contains 26 strikes,
with one more scheduled separately. Five drums, five percussion
strikes and three bass notes pass. On the kick (17) note and band
errors are under 0.002 and 0.020 dB but the 250–300 ms block
differs by 4.05 dB. On the snare (93) the respective note and
band errors are 0.69 and 6.45 dB. Both need further study.

Recheck the previous pilot image `0157327b` against the 90 factory
strikes using index 483. The same 74 strikes pass as before
(26, 25 and 23 at velocities 48, 80 and 112). Of the 16 failures,
15 exceed the block limit, down from 16.

### Measured Rock01 and Metal velocity switches

Repeat the dry trim trial with just the 13 passing records from
batch 00. Use the pilot ROM as the baseline and exclude the
sample for 464. Image
`e30501327039099ebfa57c7fbca1ffbdb7fc25a1edf3b2121369b6a7116e5f1f`
passes all 28 development strikes across both gates.

For the next experiment, measure dry notes at 44.1 kHz with a
200 ms gate and 850 ms window. On 93, 119, 270, 277, 292, 268,
300 and 207, use 20, 32, 48, 64, 80, 96, 112, 120 and 127.
Add every velocity from 97 to 111 on 93, 119 and 207 and from
65 to 79 on 292. The three sessions contain 132 usable strikes
with no clipped samples, truncated tails, XRuns or dropped MIDI.
Run `tools/drum_range_bank.py BASELINE OUTPUT A B C --indices 93 119 292 207`.
Leave 270, 277, 268 and 300 unchanged because intermediate
attacks do not consistently match a unique reference.

| Kit | Pad | Multisample | Last lower strike | First upper strike |
| --- | ---: | ---: | ---: | ---: |
| Rock01 | 2 | 93 | 105 | 106 |
| Rock01 | 3 | 119 | 100 | 101 |
| Metal | 6 | 207 | 100 | 101 |
| Metal | 7 | 292 | 79 | 80 |

Keep the three existing packed slots, including consecutive
slots referencing the same sample. Interpolate between observations
and extrapolate below velocity 20. The resulting ROM
`d201d364e7eddb90f021cd62205c0b2d34505ea8bcf09a794526ec7f53f8c247`
differs in 19 velocity bytes only. All 8,100 stock anchor
assignments are unchanged. Across the 17 kits this adds 1,240
selections on ten pads. There are still 10,912 missing selections
on 88 pads using 39 distinct multisamples.

Record an independent 16-strike dry session with a 200 ms gate.
For each of the four rows above, play velocity 42, both sides
of its switch, and 115. Verify these recordings are absent from
the switch survey with `drum_switch_replay.py --holdout`.
All 16 notes meet the level and band limits. Nine miss the block
limit in the first 50 ms after note-off. The largest error is
23.251 dB. Use this finding for development from here on.

Call `drum_trim_bank.pack` on the new plan with `mode="common"`
and records E7, E8, Gj, I8 and JB. Remove 41, 45, 127, 29 and
22 frames respectively. For stereo require a crossing on both
channels at the same frame. Check both channel planes against
the packed originals after the first zeroed frame. Image
`9f24cba0dd1779cac3cb1af729b41f039d19bd3256b126a9689a08019eaaceb9`
retains seven passes and gains seven on the same 16 strikes.
Index 292 at velocities 42 and 79 still exceeds the 1 dB limit
(1.061 and 1.107 dB). A fresh holdout is needed for acceptance.

### Velocity-dependent pitch in Metal

The Metal floor tom uses multisample 300. Measure dry notes at
44.1 kHz with a 200 ms gate and an 850 ms observation window.
Use the 300 strikes from the first Rock and Metal velocity survey,
then add 46, 49, 51, 76, 78, 81, 113, 115 and 116. Record all
15 velocities from 97 through 111 to measure the sample transition.
All 33 strikes used here were usable with no clipped peaks or
unfinished tails.

With firmware 1.02, the note initializer at `0x1b58e` sends the
velocity and slot depth to `0xffa12476`. The helper multiplies
the two inputs, divides by 127 and multiplies the quotient by 10.
The initializer adds this contribution to the existing pitch
before calling the fixed-point step calculator. Compare both
60 ms windows of each dry strike after applying this pitch shift.
Use the velocity ratios to check the gain independently.

Run `tools/drum_velocity_pitch.py BASELINE OUTPUT REFERENCE SURVEY EDGE
--index 300 --max-depth 15` with the previous common-crossing bank
(`9f24cba0`). Depth 10 is the only tested value matching the
survey with the measured sample transition. The two low references
match after applying their relative pitch shift. The switch to the
high reference lies between 99 and 100.

| Velocity | Sample | Constant tuning (cents) | Modulation depth |
| --- | --- | ---: | ---: |
| 1–63 | JO | −30 | 10 |
| 64–99 | JP | −60 | 10 |
| 100–127 | JQ | −80 | 10 |

The split at 64 retains both lower anchor recordings around their
midpoint. The measured physical transition is at 100. Offset each
record by its own anchor contribution, so the stored PCM plays at its
original tuning at 48, 80 and 112. The rebuilt image
`cb4e1536bf03c2378032ad025bbddc04878515df89c26fcfccac8d71a5276171`
matches the baseline outside the three layer slots. The anchor
selections across all 100 programs remain identical. This fills 372
velocity selections on pad 9 of Metal, Rock15 and Rock16.

Replay nine newly recorded strikes at velocities 27, 48, 63, 64,
80, 99, 100, 112 and 125. Use a 200 ms gate and reject hashes
from the survey. Before trimming, all nine meet the note and band
limits and fail the first 50 ms block after note-off. The largest
block difference is 23.155 dB.

Use `drum_trim_bank.pack` in common-crossing mode to remove 24,
24 and 19 frames from JO, JP and JQ. The three trimmed one-shots
start and end at zero. Check the sample planes and all anchor
assignments. The resulting image is
`8cbe786d02b7944c33f93afbd6071fbcae206ea13d910720e43fce22d357930a`.
On the same nine strikes all levels, bands and blocks pass.
The maximum errors are 0.228, 0.020 and 0.969 dB respectively.
Verify the trimmed bank on two fresh ten-strike sessions at
250 and 600 ms with an unchanged 1,050 ms window. Play velocities
17, 35, 63, 64, 92, 99, 100, 101, 110 and 126. The captures have
zero XRuns and no clipped, missing or truncated takes. The replay
passes eight strikes per session. Four block errors immediately
after note-off exceed 1 dB. They are 1.125 and 1.025 dB at
velocities 63 and 126 for the short gate, and 1.046 and 1.082 dB
at 92 and 100 for the long gate. All 20 level and band checks
pass. The two-gate acceptance is open.

### Dense Rock01 timing without JACK scheduling

Replay the first eight seconds of the Rock01 MIDI excerpt through
the firmware with JACK packet timing and the live PCM converter.
Run each 64-frame period against a separate cycle deadline. Compare
the original implementation with local trials that reuse the next
memory DMA transfer deadline and optimize the system clock divisor.
Count elapsed render times without JACK callbacks or output routing.
The laptop also ran stock replays and two AOT cache builds, so this
experiment gives no isolated host timing.

| Build | Render median (ms) | Render p99 (ms) | Periods above 1.451 ms |
| --- | ---: | ---: | ---: |
| Original | 2.232 | 4.205 | 5,343 |
| Reuse DMA deadline | 2.325 | 4.413 | 5,342 |
| Optimize clock division | 2.322 | 4.431 | 5,359 |

All 5,512 measured periods match in guest PC, cycles, instruction
count and interrupt state. The full PCM is byte-identical, SHA-256
`f1405779c614257e55c1ba6c3cdab850dae27151c44322b920e0c97959e59449`.
The first configuration compiled five extra blocks. Neither trial
reduces missed deadlines appreciably. The underruns under load
have a compute bottleneck even without JACK scheduling in this run.

Repeat the control and DMA deadline runs on CPU 1 after pausing
the eight stock and AOT jobs. Both runs use warm caches and compile
zero blocks. The PCM digest remains identical. The control has a
1.893 ms median and 3.838 ms p99 with 5,294 late periods. The DMA
trial has a 1.948 ms median and 3.949 ms p99 with 5,338 late periods.
This comparison confirms that this DMA change does not solve the
compute bottleneck. Keep the existing implementation.

Try invariant RAM window descriptors for a single Blackfin native
entry. The mapping can still change between entries. The contents
of guest RAM and timed register views remain mutable. On the
ten-second SPORT replay, 2,143 of 3,465 objects change and total
ELF size increases by 303,712 bytes. Alternate four warm runs on
CPU 3. All traces match byte for byte. Median user cycles fall
from 52.74 to 49.93 billion while host instructions increase from
108.77 to 109.62 billion.

On the eight-second dense PCM replay, pause the stock and AOT
jobs and alternate control, trial, trial, control on CPU 1.
Every run loads its warm cache without compilation. The guest
state and PCM match the preceding diagnostic for all four runs.

| Run | Render median (ms) | Render p99 (ms) | Periods above 1.451 ms |
| --- | ---: | ---: | ---: |
| Control 1 | 1.871 | 3.010 | 5,297 |
| Trial 1 | 1.850 | 3.385 | 5,298 |
| Trial 2 | 1.875 | 3.413 | 5,295 |
| Control 2 | 1.879 | 2.963 | 5,294 |

The shorter SPORT replay suggests a throughput improvement, but
the dense workload has comparable missed deadlines and a higher
p99. Keep this experiment outside the core branch.

### Two pitch depths in the Metal middle tom

Use multisample 268 on the trimmed floor tom bank (`8cbe786d`).
Combine the first nine-velocity dry survey with the nine follow-up
strikes at 46, 49, 51, 76, 78, 81, 113, 115 and 116. Add
14, 38, 55, 67, 79, 83, 87, 101, 108 and 123. All 28 takes
use a 200 ms gate and an 850 ms observation window.

Run `drum_velocity_pitch.py BASELINE OUTPUT REFERENCE SURVEY EDGE
--index 268 --max-depth 15 --shared-upper`. Both high anchors
match the same waveform after gain normalization. Fit separate depths
for the low sample and the upper pair. The depth is 10 below
velocity 80 and zero from 80 through 127. Keep both upper anchor
slots and divide their interval at the midpoint, velocity 96.
This produces SHA-256
`dec0df264e800ac3825dc4c564fe8484a7a7730c3eb1e00e610db471cae62fb1`.
The 100 stock kits retain all original anchor selections. In
Metal, Rock15 and Rock16, pad 8 gains 372 playable velocities
across the three pads.

Shorten records IG and IH using `drum_trim_bank.pack` in
common-crossing mode. Remove 41 and 19 frames respectively.
The resulting image
`156f55b3f8d3fe895f7b4d34a56c5ad28d828e8eceec257bd70bcfb05a23e4c0`
passes all eleven fresh 250 ms strikes. At 600 ms, eight strikes
pass and three have a block error over 1 dB just after note-off.
The latter are 1.140 dB at 61, 1.020 dB at 81 and 1.277 dB at 96.
The recordings cover velocity 79 and 80 on both gates, and all
22 notes meet the level and band limits.

### Rock01 native-code profile

Sample user cycles at 999 Hz on a ten-second offline Rock01 run.
Record the loaded native code address and ELF text size together
with the guest entry point. Omit the first 3.5 seconds of host
samples. Of 10,096 remaining samples, 5,919 resolve to generated
Blackfin code. The time-weighted shares include 3.90% in the
block at `0x1338e`, 3.20% at `0xffa0bdec`, 2.86% at
`0xffa095b0`, 2.81% at `0xffa09786` and 2.30% at
`0xffa0947e`. These blocks include sample interpolation,
fixed-point arithmetic, indirect dispatch and stack traffic.

Extending preparation past calls preserved all SPORT words on the
ten-second replay. In two alternating warm pairs the median
retired host instruction count increased from 108.77 to 110.46
billion and median user cycles rose from 49.91 to 52.15 billion.
The trial increases the cost of this workload.

### Factory decay evidence on the Metal and Rock toms

Use the bypass stock controls for Metal, Rock15 and Rock16,
multisamples 268 and 300 on pads 8 and 9. With a 250 ms gate,
Metal's pad 9 has about −40.5 dBFS on the right from
300 to 350 ms with effects bypassed, and −28.2 dBFS with
the factory settings. The packed kit used decay 0.

Use `pad_gate_bank.py plan` with `--indices 268 300
--programs 46 68 69 --velocity 80`. All six pairs at 150
and 800 ms agree after the early release. The largest block
difference is 0.226 dB. Test decay 99 with the existing build
action on these six pads. The image
`b87491c0f44b9bbb298037804884c9fe5090c41448da6d97d6b5dd98443a2b64`
differs from the previous image only at the six measured decay
fields. The firmware replay with effects bypassed passes all six
floor tom strikes across the two gate lengths. Its maximum block
error is 0.329 dB. The middle tom passes level and band checks,
with block errors of 1.084–5.062 dB. Factory effects still need
a separate comparison on this image.

### Visit the SR-18 stack window first

Firmware writes the stack pointer to `0xffb00a74` at startup.
The scratchpad, L1 data SRAM and SDRAM are disjoint. Supply them
to Blackfin in that order so the generated memory path reaches
the stack after the first bounds check. Nothing in native code
generation depends on the order. The matched region still must
cover the complete access, and mapped write watches still apply.

With firmware 1.02 and the warm Rock01 cache, compare SDRAM first
against scratchpad first with SDRAM second, then scratchpad first
with L1 data SRAM second. The two repeats per layout on the
ten-second SPORT replay have identical traces. Median retired
host instructions are 108.77, 105.24 and 104.88 billion.
Host cycles vary with the concurrent work and host temperature.

Pause the stock and cold-cache jobs. Use the eight-second dense
PCM replay on CPU 1 in the order A B C C B A, where C is the
scratchpad, L1 data SRAM, SDRAM order. All six runs reproduce the
same PCM and guest counters and compile zero new blocks.

| Order | Render median range (ms) | Render p99 range (ms) | Periods above 1.451 ms |
| --- | ---: | ---: | ---: |
| SDRAM first | 1.860–1.884 | 3.199–3.295 | 5,306–5,320 |
| Scratchpad, SDRAM, L1 data SRAM | 1.750–1.758 | 3.263–3.321 | 5,294–5,300 |
| Scratchpad, L1 data SRAM, SDRAM | 1.746–1.747 | 3.380–3.384 | 5,292–5,293 |

Choose C for its lower median and retired instruction count. The p99
in this small run is higher than the control, and all three orders
still miss most dense deadlines.

### Stack register sets and the dual MAC

The Blackfin stack trial combines the aligned contiguous RAM
accesses of a register-set save or restore. Watched writes and
cross-window accesses still take the per-word path. Compare four
warm Rock01 runs in A B B A order on CPU 1 with the same SR-18
memory map and the cold-cache and stock jobs paused. All four
digital renders and guest progress records match, with no new
AOT compilations during the run.

| Run | Render median (ms) | Render p99 (ms) | Periods above 1.451 ms |
| --- | ---: | ---: | ---: |
| Control 1 | 1.887 | 3.115 | 5,312 |
| Stack trial 1 | 1.807 | 3.151 | 5,307 |
| Stack trial 2 | 1.811 | 2.984 | 5,294 |
| Control 2 | 1.912 | 3.362 | 5,315 |

The trial also produces the same ten-second SPORT trace,
`f7a6f81c41fd45e62088feea11b69c7f2bf2daf75db77cc187bc8f617cfaf823`.
The change improves throughput but still misses the live budget.
See [Blackfin PR 239](https://github.com/Weichwolf/blackfin/pull/239).

At `0xffa0be38`, the mixer multiplies the same signed 16-bit
operand by the low unsigned and high signed halves of a sample
difference. At `0xffa0be40`–`0xffa0be48`, it shifts the mixed
product, adds it to the other accumulator and writes the result
back. Later in the same loop, `0xffa0be78`–`0xffa0beba`
reads and updates shared output words. Preserve that order when
evaluating any reorganization across voices.

A local LLVM trial widens the signed or unsigned halves to 32-bit
lanes and generates a single x86 `vpmulld` for the two products
at a mixed dual MAC. It applies the fractional shift and
accumulator rules separately afterward. The accumulator suite
and short reference kernels pass. The full Blackfin FFT benchmark
reproduces all output words. Over two A/B pairs, median host cycles
per guest instruction fall from 3.677 to 3.431. The ten-second
firmware replay reproduces the same SPORT words. In the dense
Rock01 replay all four runs have identical PCM and guest progress
over 5,512 periods with zero new AOT compilations.

| Run | Render median (ms) | Render p99 (ms) | Periods above 1.451 ms |
| --- | ---: | ---: | ---: |
| Control 1 | 1.926 | 3.022 | 5,304 |
| Dual products 1 | 1.915 | 3.046 | 5,296 |
| Dual products 2 | 1.924 | 3.113 | 5,310 |
| Control 2 | 1.907 | 3.058 | 5,314 |

In a separate mixed-MAC benchmark of 16 million iterations, keep
the same final accumulator values while also vectorizing the
40-bit accumulator updates. The two repeats use 442–456 million
host user cycles, compared with 316–321 million for the control
and 304–305 million for the product-only variant. Keep the
existing Blackfin MAC lowering. The product-only gain in the FFT
does not appear in the firmware replay, and vectorizing the
accumulator updates raises the cost of the mixed-MAC benchmark.

### RAM write notifications on Rock01

A local trial explicitly opts out of mapped-write notifications
only in ordinary scratchpad and L1 data SRAM. The SDRAM window
retains notifications. Run two alternating A/B pairs with the
same RAM order and compare the full PCM and guest progress. The
5,512 periods match across all four runs with zero new AOT
compilations, and the ten-second SPORT trace matches the control.

| Run | Render median (ms) | Render p99 (ms) | Periods above 1.451 ms |
| --- | ---: | ---: | ---: |
| Control 1 | 1.758 | 3.421 | 5,294 |
| Data RAM opt-out 1 | 1.714 | 2.991 | 5,296 |
| Data RAM opt-out 2 | 1.708 | 2.793 | 5,295 |
| Control 2 | 1.779 | 2.792 | 5,292 |

The median improves by about 3% in this first trial. Repeat
against the merged stack path on CPU 1 in A B C C B A order.
B opts out of scratchpad and L1 notifications, while C groups
single stack transfers with neighboring instructions. The replay
executes 1,914,441,259 guest instructions, about 347,000 per
audio block. All six runs have zero new compilations, identical
period-by-period guest progress and identical PCM.

| Run | Render median (ms) | Render p99 (ms) | Periods above 1.451 ms |
| --- | ---: | ---: | ---: |
| Control 1 | 1.871 | 3.228 | 5,296 |
| RAM opt-out 1 | 1.685 | 2.693 | 5,297 |
| Single stack groups 1 | 1.825 | 2.940 | 5,296 |
| Single stack groups 2 | 1.810 | 3.332 | 5,293 |
| RAM opt-out 2 | 1.696 | 3.074 | 5,291 |
| Control 2 | 1.868 | 2.894 | 5,293 |

Both trials reproduce the ten-second Rock01 SPORT trace against
the merged stack path. The RAM opt-out improves median throughput
by 9.6%. Use the new option for scratchpad and L1 data SRAM.
The live deadline remains open.
[Blackfin PR 241](https://github.com/Weichwolf/blackfin/pull/241)

### Stock Metal check after the decay trial

At velocity 80 in kit 46, changing the measured tom decays passes
the note and band limits on both pads. The largest block errors are
21.669 dB on pad 8 and 15.889 dB on pad 9. Before the decay
change and sample trimming, the corresponding Metal comparison
reported 36.052 and 35.281 dB. From 200 to 950 ms, right-channel
block levels agree to 0.1 dB with factory effects and with effects
bypassed. At 1,350 ms with effects bypassed, the levels are
−82.7 dBFS on hardware and −142.0 dBFS in the replay for pad 8,
and −90.6 and −144.9 dBFS for pad 9. The early loss is already
present with effects bypassed.

### Extend the captured Metal tom decays

Capture twelve dry velocity-80 strikes for each of indices 268 and
300 with a 2,500 ms gate and a 3,300 ms window. Both sets have
twelve usable takes, zero XRuns and zero dropped MIDI events at
44.1 kHz. `pad_tail.py` compares the first and second sets of six.
Both channels in both halves exceed −99 dBFS and reach a
correlation of at least 0.82 through the block starting at
1,650 ms for index 268 and 1,150 ms for index 300. Retain 150 ms
beyond the start of those last matching 50 ms blocks and end
each fit on a zero crossing.

Run `pad_tail_bank.py --preserve-prefix --rate 4450` in sequence
on `metal-gates24`, first with the index-268 manifest and
`--duration-ms 1800`, then with the index-300 manifest and
`--duration-ms 1300`. The first edit keeps 5,255 existing frames
of IH byte for byte and extends it to 8,011 frames. The second
keeps 4,075 frames of JP and extends the new JP300 record to
5,781 frames. Index 381 retains the existing JP record. Check all
8,100 stock pad and velocity mappings by sample name because
adding a sample can shift the packed sample offsets and indices.

The resulting bank SHA-256 is
`9a477bc32cf0eaf1c6e9e5a5d2645006ee81165fc1cf9e8db737fd19275331eb`.
Replay the independent velocity-80 factory session of Metal
(program 46) with the stock effects and 250 ms gate. Pad 8 meets
the note, band and tail limits with errors of 0.043, 0.004 and
0.738 dB. Pad 9 meets the same limits with errors of 0.015, 0.012
and 0.836 dB. These measurements qualify the two tested pad and
velocity combinations. In the same kit, both pads still exceed
the 1 dB tail limit at velocities 48 and 112. At 48, the errors
are 26.303 and 20.856 dB. At 112, they are 2.205 and 15.459 dB.
The quieter layers and the upper sample for index 300 use
different records and need their own long dry probes.

The separate Rock15 factory session at velocity 80 also passes
on both pads. Its tail errors are 0.618 dB on pad 8 and 0.740 dB
on pad 9.

The separate Rock16 factory session at velocity 80 gives tail
errors of 1.161 dB on pad 8 and 0.777 dB on pad 9. Only pad 9
passes the tail limit in that kit.

### Low and high Metal tom layers

Capture twelve dry strikes for each combination of indices 268
and 300 at velocities 48 and 112. All four sessions have twelve
usable takes and no XRuns or dropped MIDI events at 44.1 kHz.
Use the same split-half comparison and extend IG at 7,400 Hz to
approximately 1,700 ms, JO at 4,450 Hz to 1,250 ms and JQ at
4,450 Hz to 1,300 ms. Keep the shared JO record for its other
multisample and use JO300 for index 300. Index 268 at velocity 112
has the same dry decay as the velocity-80 anchor within 0.14 dB
of their expected relative velocity gain from 1,100 to 1,600 ms.

The combined image is
`c666cc6e5f2fbd2d7ee770dc8263728f75e92a2f572682ad039cc5b39dc56978`.
In the independent Metal factory replays, all four note and band
measurements pass. Both drums at velocity 48 pass the tail limit
at 0.888 dB and 0.968 dB. At velocity 112, the floor tom passes
at 0.573 dB. The middle tom still exceeds the limit at 2.205 dB
in the left channel around 1,600 ms.

Repeat the middle tom in Metal, Rock15 and Rock16 with a 600 ms
gate, at velocities 80 and 112, using stock effects and with the
reverb master disabled. In Metal at 112, the fresh stock comparison
gives a 2.327 dB maximum block difference. With reverb disabled it
gives 1.787 dB. Across the other stock combinations the maxima
are 0.782 dB for Metal at 80, 0.555 and 0.486 dB for Rock15,
and 1.171 and 2.015 dB for Rock16. In the 1,600–1,700 ms block
of Metal at 112 with reverb disabled, the left and right levels
are −84.51 and −81.68 dBFS on hardware, and −81.88 and −81.28
dBFS in the firmware replay. The residual is already present
in the direct playback with reverb disabled.

The 4,450 Hz source fitted from the harder dry strikes, at the
previous layer level of 99, gives a 2.429 dB worst block error
in the fresh Metal velocity-112 stock replay. Refitting the same
dry takes with greater gain before PCM16 rounding and a compensating
firmware layer level of 60 reduces that error to 0.308 dB. The
shared master effects, pad settings and layer choices are unchanged.
This gain trial uses 21.253758461564423 dB of gain on the aligned
dry mean, with source gain zero in the ROM plan. It has 8,011
frames and a peak of 23,079 PCM16 units. Its bank SHA-256 is
`a4834478a6a9c98f4886944be2b10dcb63d2827b85f74be7f5f084c5859a7cba`.
Its attack is about 1.6 ms later relative to the control bank.
Trim seven leading frames at a zero crossing, keeping the
following PCM bytes unchanged. The resulting bank
`3363ce5243956fdf32f936d0edce41b0f23526efb7313922ce2e419ed80a0068`
agrees with the previous attack offsets within 0.161 ms in
the six stock replays. The largest note, band and tail errors
across those replays are 0.143, 0.018 and 0.528 dB. With reverb
disabled, the largest velocity-112 tail error is 0.583 dB.
The same sample index and all 8,100 stock pad selections remain
in the bank.

### Rock01 kick and snare

Capture pads 1 and 2 of program 54 at velocity 80 with effects
bypassed and 150 and 800 ms gates. The two hardware gate lengths
agree within 0.195 dB for the kick and 0.117 dB for the snare
after the first Note Off. Both packed decay settings were zero.
Use `pad_gate_bank.py` with `--indices 17 93 --programs 54
--velocity 80` to set decay 99 on just these pads. The independent
factory kick passes at 0.564 dB worst tail error, compared with
4.049 dB in the previous factory replay. The snare still exceeds
the tail limit. In the bypass replay the worst block on both
gates occurs at 400–450 ms, after the packed sample has ended.

Capture twelve dry velocity-80 notes for index 93 with a 2,500 ms
gate. The two halves correlate above 0.95 in both channels in
the block starting at 450 ms. Extend E7 at its packed rate with
`pad_tail_bank.py --preserve-prefix --rate 7400 --duration-ms 600
--fade-ms 245 320`. A shared alignment for both channels reaches
0.9962 correlation or better in that interval. Leave the first
1,813 frames of each plane byte-identical and end at a common
zero crossing. The resulting bank
`80a6389c0c2392af37c54d892678603c6377e14694250fbc40e4ec0a7be49d51`
has a 4,439-frame E7. The previous mono extension rebuilds
byte-identically under the same tool.

With the new bank, both pads pass the bypass test at both gates.
The largest snare tail errors are 0.862 and 0.870 dB. A separate
factory snare take still shows 0.681 dB note error, 6.489 dB band
error and 2.498 dB worst tail error with all factory effects enabled.

### Rock01 snare bandwidth with factory EQ

Make separate velocity-80 captures with all effects set to their
factory values and with each master switch disabled in isolation.
The largest band differences are 6.489 dB for stock, 6.547 dB
with reverb disabled and 6.411 dB with the compressor disabled.
Disabling EQ brings the band error down to 0.032 dB. In the
4–6 kHz interval the measured EQ gain is 14.071 dB on hardware
and 14.015 dB in the firmware replay. The 7,400 Hz sample is
about 8.6 dB short of hardware energy in that band with EQ both
enabled and disabled. This identifies sample bandwidth as the
cause of the factory discrepancy in this test.

From the same twelve dry strikes, rebuild the stereo E7 sample
with `pad_tail_bank.py --rate 26000 --duration-ms 600
--mono-loop B585N043`. The two channels use one phase alignment,
15,601 frames and common zero endpoints. The mono reduction of
B585N043 releases 58,334 bytes for the wider-bandwidth snare. It
retains the original frame count, playback rate and loop frame,
with phase-matched entry and wrap. Its PCM16 difference from the
stereo planes is 1.834 RMS units. Check only these two records
changed and all 8,100 stock pad selections remain the same. The
bank SHA-256 is
`a0d0ff116e2a5b0d535be698fdaec12e1e307a3dcd207bbfefcf8c0f24567b4c`.

All three fresh factory snare strikes at velocities 48, 80 and
96 meet the note, band and tail limits. The maximum respective
errors are 0.017, 0.021 and 0.215 dB. For B585N043, replay all
three mapped stock velocity anchors of note 43 in program 38
with effects bypassed and a 1,300 ms hold. Each passes the note,
band, tail and sustained pitch limits. The maximum tail error
is 0.935 dB and the maximum absolute pitch error against hardware
is 0.013 cent. The mono repack changes measured pitch by at most
0.009 cent. The stereo-to-mono RMS residual over the held interval
is below −88 dBFS for every strike.

### Rock01 upper snare layer

Capture twelve dry notes for index 93 at velocity 112 with a
2,500 ms gate. The last 50 ms block meeting the split-half tail
criteria starts at 500 ms. Refit E8 with `pad_tail_bank.py --rate
26000 --duration-ms 650 --mono-loop B613N052`. The new stereo
snare has 16,901 frames and starts and ends at common zero
crossings. The phase-checked mono repack of B613N052 releases
56,570 bytes. The same loop length, playback rate and loop start
are preserved. The only changed PCM records are E8 and B613N052.
All 8,100 stock pad selections match. The bank SHA-256 is
`4f266278ede53d7f361deae0f13e9094989560fdbee61630e3ab074b54526679`.

Fresh factory snare strikes at velocities 106, 112 and 127 all
pass. The worst note, band and tail errors across the three are
0.014, 0.031 and 0.896 dB. The previous bank's band error on
these same notes was 2.973–3.009 dB. For the mono bass repack,
hold note 52 in program 33 for 1,300 ms at each of the three
stock velocity anchors with effects bypassed. All three reach
the loop and pass the audio and pitch limits. The maximum tail
error is 0.230 dB and measured pitch changes by less than 0.002
cent. The held-interval RMS difference between the two renders
stays below −96 dBFS.

### Middle tom alignment in Metal, Rock15 and Rock16

The gain-compensated upper layer of index 268 passes the decay
comparison. Its attack begins about 1.6 ms later than the prior
bank over the same six factory takes. Remove seven leading frames
from IH at its existing 4,450 Hz rate. The cut is at a zero crossing.
Verify that the packed waveform after the new first frame is
byte-identical, no other sample record changes and all 8,100
factory sample assignments are preserved. The resulting image is
`3363ce5243956fdf32f936d0edce41b0f23526efb7313922ce2e419ed80a0068`.

Replay the 600 ms notes at velocities 80 and 112 in programs 46,
68 and 69. The largest attack timing change relative to the bank
before the gain trial is 0.161 ms. The factory notes have maximum
RMS, band and 50 ms tail errors of 0.143, 0.018 and 0.528 dB.
With the reverb master off, the respective maxima are 0.142,
0.018 and 0.584 dB. The factory Metal note at velocity 112 has
a 0.278 dB tail error, down from 2.327 dB on the prior bank.
These comparisons cover drum pad 8 at both velocities in each
of the three kits.

On the same image, the complete Rock01 factory grid contains
81 measured targets across velocities 48, 80 and 112. It has
47 targets within the RMS, band and tail limits. The misses
include 12 RMS, 2 band and 28 tail failures, with some strikes
failing more than one measure.
Metal has 20 passes on its 81-target grid. It has 30 RMS and
58 tail failures, with no band failures.

### Note Off controls for the Rock01 and Metal decays

Capture independent 150 and 850 ms MIDI gates at velocity 80 with
the master effects bypassed. Use 3,750 ms windows to retain the
quiet cymbal decay. Keep the capture gain and stereo phase settings
identical. All 18 strikes are usable at 44,100 Hz with zero XRuns
and zero lost MIDI events.

The loudness of the hardware decay is independent of the earlier
Note Off on all nine pads in this test. The largest paired 50 ms
error is 0.149 dB. For Rock01 drum pad 12, the right channel is
−52.04 dBFS in the second block after the short Note Off for both
gates. The stock firmware replay on image `3363ce52`, using a
250 ms gate, matches the first 200 ms closely, then falls more
than 25 dB below the hardware in the right channel at 300 ms.
The sample directory gives record LO 55,318 frames per channel at
18,650 Hz. It contains measurable signal beyond two seconds.

| Kit | Drum pads with matching hardware decays |
| --- | --- |
| 02 | 12 |
| Metal 46 | 3, 7, 10 |
| Rock01 54 | 3, 6, 12 |
| Kit 57 | 12 |
| Kit 82 | 10 |

For an indexed dry probe, `pad_tail.py` reconstructs the exact MIDI
schedule from the recorded window and hold lengths. Longer held
notes extend the comparison before Note Off while retaining the
95 ms allowance for the attack offset and alignment.
With a 5,100 ms window and a 4,200 ms hold, the right channel of
index 364 still has a repeatable tail at 3,300 ms. The two
independent six-strike means measure −82.80 and −82.75 dBFS in
that block with a correlation of 0.991. The packed record ends
at about 2,966 ms. This sample needs a longer dry reconstruction
in addition to the factory decay setting.

With eight Decay fields changed from 0 to 99, ROM `94df5d9a`
passes 14 of the 18 bypass replays, up from four. Rock01 pad 12
passes both gate lengths with at most 0.574 dB of tail error.
In the independent 600 ms factory session, that pad passes at
velocities 48 and 80. At velocity 112 it still drops a block of
audible tail beginning at 3,100 ms. The Metal tom on pad 7 and
cymbal on pad 10 still miss the paired decay limit with effects
bypassed.

The indexed dry takes from the 6,500 ms hold survey support the
shared source of 364 and 378 at velocity 112. At that velocity
their attack correlation is 0.99995 and maximum block difference
is 0.115 dB. At velocity 48 the attack correlation is 0.083.
The extended LO trial (`dd974993`) keeps the shared reference
for 378 restricted to velocity 112 and extends the stereo record
to 74,974 frames. The independent 600 ms Rock01 factory notes
pass at all three standard velocities. The maximum RMS, band
and tail errors are 0.272, 0.051 and 0.410 dB. At velocity 112
the measured onset differs by 0.014 ms from the shorter ROM
with the same Decay setting. Capture all 61 assignments of LO
over 21 factory programs in four fresh batches with 5,100 ms
windows and 250 ms note lengths. All 61 clips are usable at
44,100 Hz with zero XRuns and zero lost MIDI events. All 61 replay
and can be scored. Rock01 passes at all three velocities. Metal
percussion pad 12 passes at velocity 112 with a 0.663 dB maximum
tail error. Each of the 48 cases with Decay 0 misses the RMS and
tail limits. Nine further cases with Decay 99 miss both limits.
All 61 cases meet the frequency-band limit. The new sample extends
the source decay, and the factory controls still need measured
corrections for the remaining assignments.

In image `1180fec5`, set Decay 99 on the 16 remaining pads that
use LO. Verify the packed ROM changes only those 16 bytes.
Replaying the nine strikes from programs 67, 70 and 77 removes
their largest late errors. Their new worst blocks all start at
the attack. Across the nine strikes, those blocks differ by
1.342–3.129 dB and the note RMS differs by 0.700–1.746 dB.
The fixture uses each kit's stock effect settings. Separate effect
and pad-level measurements are needed to explain the remainder.

### LO bandwidth under the factory EQ

Capture pad 12 at velocity 80 in 54, 67, 70 and 77, using the
same 250 ms gate for stock, all effects bypassed, each master
effect bypassed separately, and a fresh restored stock take.
All 24 captures are usable at 44,100 Hz with zero XRuns or MIDI
losses. Stock-to-restored note RMS differs by less than 0.001 dB
and the maximum 50 ms difference is 0.155 dB.

With all effects bypassed or with EQ switched off, the 18,650 Hz
LO image passes the four pads. Switching off reverb or compression
leaves the early level errors essentially unchanged in 67, 70 and
77. With the compressor off, hardware EQ and firmware EQ give
similar gains between 1 and 9 kHz. In program 67 the hardware EQ
raises the 12–15 kHz band by about 14 dB on both channels. The
firmware reproduces that boost. The underlying emulator signal
in this band is still 6.24 dB short on the left and 7.88 dB short
on the right with EQ bypassed.

Refit LO from the same twelve long dry strikes, keeping the
approximately 4.02-second duration and one shared stereo alignment.
Image `31b67605` uses 32,000 Hz and `c1fd3c0d` uses 38,400 Hz.
In `c1fd3c0d` the 154,356-frame record has zero endpoints and
16 leading frames to retain the alignment of the earlier trial.
Both images keep the original EQ and compressor records and all
8,100 pad selections. They reduce B600N060 to its common mono
waveform to free 312,284 PCM bytes, preserving the loop length,
rate and crossing directions. The stereo residual of that packed
loop is 1.934 PCM16 units RMS.

The 32,000 Hz version passes 54 and 77 in restored stock. The
note RMS errors at 67 and 70 are 0.515 and 0.517 dB. The 38,400 Hz
version passes all four independent stock clips, with maximum
note RMS of 0.162 dB, band error of 0.019 dB and tail error of
0.259 dB. On those same clips the measured onset differs by at
most 0.015 ms from the 18,650 Hz replay. Split the long bass survey
into capture batches and supply the later batches to
`pad_loop_replay.py` with `--additional-folder`. The verifier
checks the full union against both ROMs.

The independent B600N060 survey contains 153 usable note-60
takes in 51 programs at velocities 48, 80 and 112. Use six
bypassed batches with 1,300 ms holds and 2,900 ms capture
windows. Program 78 at velocity 48 needed a fresh 6,500 ms
window. Its replacement retains the same hold time. The seven
sessions use 44,100 Hz and have zero XRuns and lost MIDI events.
The validated union includes each assignment exactly once
and uses the longer replacement for program 78 at velocity 48.

All 61 standard LO assignments in 21 kits pass the stock audio
limits on `c1fd3c0d`. The union of the four independent batches
matches the complete set of targets that use the packed record,
including the velocity-112 alias of Metal46. The maximum note,
band and tail errors are 0.167, 0.188 and 0.325 dB.

The held pitch report can switch between two almost equally
loud partials. In program 94 at velocity 48, the late hardware
window has peaks near 259.793 and 263.400 Hz, separated by
0.0024 dB in level. The two probes of the same bass record
retain both peaks. Comparing only the loudest peak can give
an apparent error of about 24 cents as their ordering changes.
At four other velocity-48 targets these peaks differ by
0.0106–0.0122 dB in hardware. Use `pad_loop_replay.py
--co-dominant-db 0.02` for the complete survey. Match in
frequency order and mark unequal peak counts as unresolved.
The pitch limit is unchanged.

All 153 assignments pass the bypassed audio limits with both
banks. The mono bank has maximum note, band and tail errors of
0.093, 0.024 and 0.598 dB. Both banks match all 459 held peaks
against hardware. The maximum held pitch error is 0.030 cent
for the stereo bank and 0.024 cent for the mono bank. Repacking
changes the measured pitch by at most 0.007 cent and the held
stereo-to-mono residual stays below −89.5 dBFS.

For the two bass loops that free space for LO, replay each
assignment with 1,300 ms holds and the master effects bypassed.
Each trial passes the note, band, tail and held-pitch limits
against hardware. Program 25 uses two layers of the same
B623N043 record. Include both of its mapped velocities without
dividing the combined PCM level by the number of layers.

| Loop | Programs and notes | Takes | Max tail error (dB) | Max pitch error (cent) |
| --- | --- | ---: | ---: | ---: |
| B621N052 | 37, notes 52 and 60 | 6 | 0.726 | 0.349 |
| B623N043 | 10 and 25, note 43 | 4 | 0.648 | 0.017 |

The mono repacking retains both loop lengths, playback rates
and exact zero crossings at entry and wrap. It saves 97,062
PCM bytes and changes the highest measured held pitch by less
than 0.002 cent. The held stereo-to-mono residual stays below
−90 dBFS on every take.

The lower layer of Rock01's drum pad 3 uses index 119 record Es.
Refit it from the twelve clean velocity-80 dry strikes at
26,000 Hz. The 7,021-frame stereo record has common zero
endpoints. At velocities 48 and 80 the maximum factory band
error falls from 3.663 to 0.017 dB and both tail errors are below
0.047 dB. The measured onset moves about 5.35 ms earlier on the
same two clips. Relative timing still needs independent
calibration.

Build the upper layer Et from an independent set of twelve
velocity-112 dry strikes. At 22,050 Hz it packs 10,604 stereo
frames with common zero endpoints. On the same 600 ms Rock01
factory replay, its RMS, band and tail errors are 0.054, 0.093
and 0.447 dB. The onset moves 5.197 ms earlier on that clip.
ROM `6c845d0e` contains both refits of index 119. Replays in
the other kits that use these layers and relative onset
calibration are still needed. The B613N043 reduction used for
space changes sustained pitch by at most 0.001 cent and stays
below −96 dBFS against the stereo version. Both versions miss
the hardware pitch limit in the second held interval by
measuring about 0.63 cent high.

The combined bank `02d50d9a` keeps the 38,400 Hz LO and both
rim layers and uses the B585N052 loop for the remaining space.
Qualify its six bass assignments and the 18 rim strikes and
controls with the replacement captures. The first two runs are
excluded following reported manual activity at capture start.
Both replacement runs use the original MIDI schedules at
44,100 Hz and contain 24 usable takes in total, with zero
XRuns and lost MIDI events.
All six bass takes pass the audio and held pitch limits in
both banks. The maximum error for the mono version is 0.1941 dB
for note level, 0.1971 dB for bands, 0.5000 dB for the tail and
0.0295 cent for held pitch. The held stereo-to-mono residual
is below −88.8 dBFS.

The stock rim comparison passes 16 of 18 takes with the
combined bank and 10 of 18 with the previous bank. Rock01's
three rim strikes and both control pads pass with the new bank.
The remaining failures are in the 250–300 ms block at velocity
48 in program 09 and the 500–550 ms block at velocity 112 in
program 68. In those two takes the maximum tail errors are
1.6195 and 1.5485 dB. Both pass note and band limits.

Repeat each of these two rim strikes six times with the
stock settings and six times with all master effects bypassed.
All 24 new takes are usable with no XRuns or lost MIDI events.
In stock, program 09 misses the tail limit on all six strikes
and program 68 misses on two. The ranges are 1.630–1.923 dB
and 0.403–1.436 dB. With the master effects bypassed, all
twelve pass the audio limits and the maximum tail error is
0.162 dB. The remaining stock discrepancy depends on master
effect processing for these two assignments.

Disable each master effect separately on the same two targets.
Make three new strikes per target and setting with the 600 ms
gate. All 18 captures are usable at 44,100 Hz with no XRuns or
lost MIDI events. JACK returns to 64 frames with the original
four routes and preamp settings.

| Disabled effect | Program 09 at 48 | Worst tail (dB) | Program 68 at 112 | Worst tail (dB) |
| --- | ---: | ---: | ---: | ---: |
| Reverb | 0/3 | 15.326 | 3/3 | 0.887 |
| Compressor | 3/3 | 0.919 | 3/3 | 0.252 |
| EQ | 3/3 | 0.182 | 3/3 | 0.052 |

With reverb disabled in program 09, the 250–300 ms block on
the left measures −94.390 dBFS on hardware and −79.064 dBFS
in the replay. Both paths still have EQ and compression
enabled. The replay peak is near 34 Hz on the left and 29 Hz
on the right. With EQ disabled and reverb enabled, the hardware
and replay both peak near 1,019 Hz on the left and 1,099 Hz on
the right in that block. These spectra localize the excess to
low-frequency content in the EQ-enabled replay.

#### Rim sample endpoints after the dry repeat check

The two independent groups of dry Es strikes still correlate
above 0.993 in the 200–250 ms window. In the 250–300 ms window
their correlations fall to 0.096 and 0.045, and both groups
measure below −103 dBFS. End Es at the common zero crossing
at 250 ms. This keeps the first 6,500 frames of each channel
byte for byte and yields a 6,501-frame record at 26,000 Hz.

For comparison, extend Et to the common crossing at 540 ms
from the original dry mean. The 11,908-frame trial preserves
the first 10,603 frames of both channels at 22,050 Hz. After
extension only one of six program 68 stock takes passes,
compared with four without the extension. With reverb bypassed
the three Et takes move from 3/3 passes to 0/3. Keep the earlier
Et record while evaluating that program's tail.

In the same combined experiment, program 09 with the shorter
Es changes from 0/6 to 6/6 factory passes. The worst tail
error falls from 1.924 to 0.770 dB. With only reverb disabled,
the result changes from 0/3 to 3/3 passes, with a maximum tail
error of 0.345 dB. Both Es variants pass all six dry strikes.
The Es-only bank `74611541` changes just that record. Both
packed channels have exact zero endpoints, and all 8,100
standard assignments match `02d50d9a`.

An independent stock session uses 900 ms holds and four
MIDI positions within the capture period. It covers velocities
48, 64, 80 and 96 on all four Es assignments and velocity 112
controls on programs 09 and 68. All 18 recordings are usable
at 44,100 Hz with no XRuns, clipping or lost MIDI events.
Their hashes are disjoint from the dry sources and the earlier
stock and effects probes.

The shorter Es passes all 16 strikes with maximum note, band
and tail errors of 0.024, 0.025 and 0.746 dB. The original Es
passes 15. On program 09 at velocity 48, the tail error falls
from 1.614 to 0.746 dB. Both banks pass the program 68 control
and miss the tail limit on the program 09 control at velocity
112. The earlier result on that kit's upper layer was 0.990 dB.

Test two shorter Et extensions from the same dry mean. The
502.676 ms common zero yields 11,085 stored frames, and the
510 ms trial yields 11,247. Both preserve the previous attack
and the first 10,603 packed frames in each channel. Each
passes only one of six stock strikes at velocity 112 in
program 68. With reverb bypassed, the largest tail errors
are 1.226 and 1.139 dB, respectively, compared with 0.887 dB
for the original Et. Use `74611541` for the broad stock replay.

#### Factory replay for the selected bank

Run the original firmware across all 313 complete MIDI
schedules from the 8,100-target hardware archive. Score the
selected takes from each schedule and keep every unmeasured
target in the report denominator. Start with the schedules
containing presets 46 and 54. Bind each result to the hashes
of the executable, loader, ROM, extracted take and continuous
hardware capture. Retain the SPORT and WAV hashes with the
scores so each render can be reproduced independently.

The first Metal46 schedule measures 13 targets at velocity
112. All 13 pass note RMS and band limits, and seven pass the
tail limit. The largest discrepancies are on drum pad 7
(index 292, record JB) and drum pad 10 (index 342, record Kh).
At 1,050 ms and 2,050 ms respectively, the firmware tail is
about 19 dB below hardware. Both slots already use Decay 99.
The indexed archive has audible dry signal through 1,300 ms
for 292 and 2,150 ms for 342 at this velocity.

Record twelve new dry strikes at velocity 112 for each index.
Use 2,000 and 2,750 ms holds for indices 292 and 342. All 24
takes are usable at 44,100 Hz with zero XRuns or lost MIDI
events. In the 1,400–1,450 ms window for 292, both independent
means measure about −89 dBFS and correlate above 0.968. For
342, both means agree on −89.0 dBFS on the left and −93.3 dBFS
on the right at 2,300–2,350 ms, with correlation above 0.923.

Extend JB at 4,450 Hz with the matched dry mean. The new
6,444-frame mono record in `2cd7fb9b` preserves the first
4,367 frames of the packed source. The overlap correlation is
0.99918. Refit Kh independently at its previous 16,200 Hz.
Its earlier source fit did not meet the overlap threshold for
a splice. The 22,050 Hz trial exceeds the 32 MiB ROM capacity.
The 37,666 stereo frames in `8c71d15e` fit and preserve all
8,100 assignments. JB and Kh have exact zero endpoints and
are the only changed records. Stock replays for both trials
use the same schedule and takes as the original Metal46 batch.

The JB extension by itself reduces the worst stock tail error
on drum pad 7 from 18.959 to 10.723 dB at velocity 112. The
largest discrepancy moves from the 1,050–1,100 ms block to
the 1,300–1,350 ms block. The level and band limits still pass
and the measured onset is identical in the two replays.

Adding the Kh refit reduces the worst tail error on drum pad 10
from 18.917 to 1.637 dB, in the right channel at 350–400 ms.
The note RMS error rises from 0.341 to 1.014 dB and the alignment
shifts by 4.497 ms. The two changes together leave seven of the
13 factory strikes within the audio limits. The Kh attack and level
require further work before selecting the new record.

The next gate probe compares 150 and 3,950 ms at velocity 80
with all master effects bypassed. It covers Metal46 drum pads
5 and 12, percussion pads 1–5 and 10, and Rock01 drum pad 10.
The 18 independent takes at 44,100 Hz have zero XRuns and lost
MIDI events. All eight pairs with an audible second block
after the short Note Off agree within 0.173 dB over the tail.
On Metal46 percussion pad 1, both gates match and the measured
second block is already below −96 dBFS on both channels.

On `b9f7a25f`, seven Metal46 slots with measured sustained
playback go from Decay 0 to 99. Rock01 drum pad 10 already
uses 99. The only changed ROM bytes are the seven Decay
fields. Keep the default on Metal46 percussion pad 1 until
a gate comparison resolves an audible tail.

Replay both effects-bypassed gates with the seven Decay changes.
Metal46 drum pad 5 and percussion pad 2 pass at both durations.
Their short-gate tail errors drop from 63.929 and 146.965 dB
to 0.266 and 0.165 dB. Drum pad 12 also passes the tail limit
at both durations, with 0.700 and 0.693 dB errors. Its note RMS
error is 0.530 dB at the short gate. The other four changed
percussion pads still exceed the tail limit at 3,950 ms.
Preserve the stock effects on a separate replay of the original
Metal46 schedules to test whether the corrected gates improve
those factory comparisons.

The first complete factory replay with the seven Decay edits
uses the same 13 velocity-80 takes as the original bank.
Drum pad 5 improves from 6.401 to 0.234 dB maximum tail error
and passes the note, tail and band limits. Percussion pad 10
improves from 23.899 to 13.096 dB in the tail and from
1.322 to 0.647 dB note RMS error. Six of the 13 takes pass
all three limits, compared with five in the original bank.

For Metal46 percussion pad 3, compare a 6,500 ms indexed dry
strike of sound 352 with the independent effects-bypassed kit
strike at velocity 80. Align both from their attacks. The two
channels correlate at 0.969 and 0.959 in the 2,250–2,300 ms
block, where the kit's left channel is still above −80 dBFS.

Extend the L0 record from 35,884 to 43,333 frames at 16,200 Hz,
ending on a zero crossing. The first 32,968 packed frames and
all 8,100 assignments match the control. With the longer sample,
the short and held gate replays reduce the maximum tail error
from 75.407 and 75.627 dB to 0.968 and 0.967 dB. Both still
measure 0.570 dB note RMS error against a 0.500 dB limit.
Raise the program's pad level from 70 to 71 in `44065589`. At
velocity 80, both bypassed gate replays then pass the note, tail
and band limits. Their maximum errors are 0.197, 0.596 and
0.566 dB. The stock comparison at all three velocities and
the remaining percussion tails are pending.

For Metal46 percussion pad 4, align dry index 363 at velocity
80 to the two effects-bypassed kit takes. The independent kit
takes correlate at 0.893 and 0.917 in the two channels at
1,600–1,650 ms, where the indexed take has already released.
Blend their pan- and gain-normalized mean into the dry record
from 1,400 to 1,520 ms. The resulting LN record preserves
39,141 packed frames and ends at a zero crossing near 1,735 ms.
For pad 10, the dry index 396 and held kit take correlate
above 0.969 in both channels at 1,200–1,250 ms. Extend MA
from that dry source to a zero crossing near 1,440 ms.

Raise both pad levels from 77 to 78 in the respective trials.
At both gate lengths the LN trial has maximum note, tail and
band errors of 0.161, 0.610 and 0.134 dB. The MA trial has
errors of 0.265, 0.603 and 0.365 dB. Each preserves the audio
records and assignments of the other pads. The combined 32 MiB
image requires a lower stored rate for LN. Recheck both gate
lengths against the same hardware receipts in the combined image.

For pad 5, undo the two-semitone kit transposition before
comparing index 264 to its indexed dry take. The attacks
correlate above 0.9999. Extend the 5,200 Hz record to 5,447
frames with 4,064 packed frames unchanged. Remove the measured
low-frequency drift from the added decay before choosing the
ending zero crossing. Give index 264 a separate record so the
existing low-velocity index 292 assignments retain their PCM.
With the longer record the short and held gate tail errors
drop from 5.746 and 5.728 dB to 0.059 and 0.095 dB, with
note and band errors below 0.014 dB.

Two combined trials fit the 32 MiB ROM. `9ce56e64` stores LN
at 26,000 Hz and leaves 1,800 bytes free with the separate 264
record. `03249756` stores LN at 29,200 Hz and leaves 778 bytes
free by sharing the longer I8 between 264 and 292. The second
trial also requires independent comparisons at the affected
lower velocities of index 292.

Replay pads 4, 5 and 10 together at velocity 80 against the
six independent short- and held-gate hardware takes, with
master effects bypassed. Both ROMs pass all six comparisons.
With the separate I8 record, pad 4 reaches 0.737 dB tail error
and 0.422 dB band error. The higher-rate LN in the shared-I8
trial reaches 0.693 and 0.270 dB respectively. Pads 5 and 10
are within 0.001 dB of one another across the two replays.

On the separate-record ROM, the independent indexed dry takes
of 292 at velocities 42 and 79 give 1.061 and 1.107 dB error
in the first 50 ms after Note Off. At 80 and 115, the other
layer passes at 0.406 and 0.802 dB. Replay a 1,600 ms held dry
strike at velocity 48 from the earlier indexed survey. Its
maximum level error over the complete tail is 0.109 dB.
The 200 ms takes from the velocity survey give errors of
0.965 dB at 48 and 2.571 dB at 72, with opposite signs.

At 44,100 Hz, align all 21 recorded lower-layer strikes
with 200 ms gates to the held hardware strike. The waveform
correlation during the first 125 ms exceeds 0.999998 in
every case. Estimate the release from the projection onto
the held waveform in 0.75 ms windows. The −6 dB
point ranges from 200.375 to 203.125 ms after the aligned
attack, with a median of 202.250 ms. The short-gate cases
outside tolerance remain pending a comparison with measured
hardware Note Off timestamps.

The shared-I8 and separate-record ROMs produce the same SPORT
trace and WAV on the four independent 200 ms takes of index
292. On the separate 1,600 ms take at velocity 48, the shared
record gives 0.100 dB maximum tail error, compared with
0.109 dB with the separate record. The longer shared I8
affects the held portion and preserves the short-gate scores.

### Bass loop entry and wrap on the current banks

Inspect all packed PCM planes in `74611541`, `9ce56e64` and
`03249756`.
Every head, tail and loop start is zero. On 11 of the 81
loop planes, the neighboring samples do not cross in the
same direction on initial entry and on a wrap. Enable
`match_loop_entry` on the affected records
`B608N043`, `B609N052`, `B611N052`, `B612N043`,
`B612N052`, `B624N043`, `B633N043`, `B633N060` and
`V596N060`. The new images `6d46ec15`, `c2487ce2` and
`fae11d1a`
preserve all nine loop periods, source playback rates and
8,100 target assignments. All 81 loop planes cross in the
same direction at entry and wrap.

Replay nine archived indexed dry probes through the original
firmware with both `74611541` and `6d46ec15`. Use their
recorded controls, velocities and 1,250–1,600 ms gates.
The phase change moves the largest held-window error by
at most 0.00036 dB and the maximum tail error by at most
0.00376 dB. Two probes pass all three limits. The seven
remaining errors peak in the first block at Note Off
and need independent release verification.

Repeat `V596N060` with the archived 12-second held note.
The first digital difference is 1,812.35 ms after onset,
at the loop. The difference over the remainder of the held
note peaks at −92.29 dBFS and measures −137.15 dBFS RMS.
The 6.295 dB late-held difference against the hardware
is the same in both ROMs.

Replay the same 13 Metal46 factory takes at velocity 80
with `fae11d1a`. Seven pass all three limits, compared
with five in `74611541` and six with the seven Decay
edits alone. The percussion pad 10 note and tail errors
drop to 0.281 and 0.635 dB. Its reference measurements in
the original bank were 1.322 and 23.899 dB. Drum pad 7
still has an 18.991 dB tail error.

Build `0d55d608` from this ROM with the extended JB and
the independently screened 26,000 Hz LN. The image has
9,592 bytes free and changes only those two PCM records.
The selections in the 8,100-target grid and the
phase-matched bass loops carry over. Replay both complete Metal46
factory schedules at velocities 80 and 112. Eight of 13 strikes
pass at each velocity. The original `74611541` passes five at
velocity 80 and seven at velocity 112. For drum pad 7, the
maximum tail error drops from 18.991 to 0.532 dB at velocity 80
and from 18.959 to 10.722 dB at velocity 112.

The kit transposes drum pad 7 up two semitones. The first JB
extension plays for about 1.29 s at that pitch. Its largest
velocity-112 error falls in the 1,300–1,350 ms block, where the
hardware strike still decays. Extend the same dry recording mean
to 7,332 frames at 4,450 Hz in `3870358e`. Remove low-frequency
drift from the appended mean before selecting the final zero
crossing. The first 5,643 packed frames remain byte-identical to
`0d55d608`, the overlap correlation is 0.99919, both endpoints
are zero and all other samples and assignments are preserved.

Replay the unchanged MIDI prefixes through the complete scoring
window for drum pad 7, using the same independent hardware takes.
Maximum tail errors are 0.504 dB at velocity 80 and 0.850 dB at
velocity 112. Both pass with note error at most 0.101 dB and band
error at most 0.017 dB. Complete both schedules and verify the
same results for drum pad 7. Eight of 13 strikes pass at velocity
80 and nine of 13 at velocity 112, for 17 of 26 overall. Each of
the other 24 strikes retains its previous pass or fail result,
with no scored level changing by 0.06 dB or more. Drum pad 10
still has 18.917 dB tail error at velocity 112.

For drum pad 10, align the repeated dry index 342 strikes to the
packed Kh record with a common delay of 1.1125 frames at 16,200 Hz.
Blend the measured decay between 1.60 and 1.78 s, with both
endpoints at zero. Two trials retain all 8,100 assignments and
change only Kh. Use identical firmware, factory MIDI schedules
through the pad's scoring window, and independent hardware takes.

| Trial | Stored frames per channel | Velocity | Note RMS error (dB) | Maximum tail error (dB) |
| --- | ---: | ---: | ---: | ---: |
| `2c94a80a`, 14,800 Hz | 34,040 | 80 | 1.234 | 2.276 |
| `2c94a80a`, 14,800 Hz | 34,040 | 112 | 1.235 | 2.342 |
| `30bf316a`, 16,200 Hz | 34,167 | 80 | 0.340 | 0.999 |
| `30bf316a`, 16,200 Hz | 34,167 | 112 | 0.341 | 8.524 |

The longer 14,800 Hz trial keeps the final scored block within
0.116 dB at velocity 112. Its peak discrepancy is now at 350–400 ms.
The 16,200 Hz trial keeps the first 25,920 frames of both PCM
planes byte-identical. It passes the velocity-80 strike and loses
the 2,100–2,150 ms block at velocity 112.

Recover 4,304 bytes by shortening the digitally zero ends of six
unlooped records. Each keeps eight zero frames after its last
nonzero frame, and the retained PCM and playback rates match the
previous packed image exactly. Use the space to store Kh at 16,200 Hz
with 35,218 frames in `a23d89e5`. At velocity 112 the independent
Metal46 strike now has 0.341 dB note, 0.523 dB band and 1.037 dB
maximum tail error. The largest discrepancy returns to the right
channel at 350–400 ms. At velocity 80 the strike passes with
0.340 dB note, 0.524 dB band and 0.999 dB tail error. The same
multisample is also assigned to drum pad 10 in program 82.
Its independent velocity-48 take improves from 46.849 to 1.468 dB
maximum tail error, with 0.682 dB note error. At velocity 112 the
hardware left channel still measures −78.855 dBFS at 2,300–2,350 ms,
past the end of the fit. Keep `a23d89e5` as a diagnostic image. A
longer stereo fit and the comparisons for presets using the
shortened records remain open.

Test a 39,686-frame stereo Kh fit at the same 16,200 Hz rate in
`5509c3aa`. Keep the first 25,920 stored frames in both channels
and the six digital-silence trims. To fit the image, average the
channels of `Po` and `Q4`. Across the archived dry strikes at
velocities 48, 80 and 112, the highest 5 ms RMS levels of half
the channel difference are −93.979 dBFS for index 550 and
−96.384 dBFS for index 566. The conversion
recovers 18,006 bytes. For each record, the packed mono values
match the exact stereo mean to within half a PCM16 unit. The
record lengths and all 8,100 pad assignments carry over.

At velocity 112, replay the same independent hardware takes from
both kits through drum pad 10's scoring window. The largest error
from 1,600 ms onward is 0.423 dB in Metal46 and 0.261 dB in kit 82.
Kit 82's last scored block at 2,300–2,350 ms differs by 0.128 dB.
The maximum tail error over the complete recording is 1.037 dB
in Metal46 at 350–400 ms and 1.483 dB in kit 82 at 450–500 ms.
Kit 82 also has 0.685 dB note RMS error against the 0.500 dB limit.
The earlier errors and validation of the two mono records still
need separate comparisons.

Replay one indexed dry training strike of 342 from the twelve-take
source session. Its largest block error is 0.971 dB in the right
channel at 350–400 ms with all effects bypassed. Estimate separate
gain corrections for the two channels from the signed 50 ms power
ratios of that dry strike and the firmware output. Smooth the corrections
over three neighboring blocks and limit the edited interval to
50–975 ms. The maximum corrections are 0.365 dB left and 0.758 dB
right. `90052434` changes only Kh, and its initial 50 ms and
all PCM after 975 ms match `5509c3aa` byte for byte.

Replay the same factory schedule prefixes through the pad's full
scoring window at velocity 112. Both factory takes are independent
of the dry calibration. Drum pad 10 passes all three limits in both
kits with the same measured attack offsets as before.

| Program | Note RMS error (dB) | Maximum tail error (dB) | Dominant band error (dB) |
| --- | ---: | ---: | ---: |
| Metal46 | 0.062 | 0.473 | 0.633 |
| 82 | 0.363 | 0.939 | 0.589 |

The complete Metal46 velocity-112 schedule repeats the drum pad 10
result and passes ten of thirteen archival strikes, up from nine on
`3870358e`. The other twelve score records are identical, including
their take hashes and onset offsets. Drum pad 2 and percussion pads 1
and 5 still exceed the tail limit. The other full schedules and the
independent comparisons for the two mono encodings remain pending.

#### Metal46 drum pad 2 reverb

The native stereo record EG for sound 97 already passed the
effects-bypassed velocity-112 comparison. Compare the archived
bypass take with the factory strike and its firmware replay with
only the pad send set to zero. In the first 60 ms, before the
73 ms predelay expires, the factory-to-bypass octave gains agree
between hardware and firmware within 0.21 dB. The factory replay's
largest tail error is 6.061 dB on the left at 1,200–1,250 ms.
With send zero the firmware signal is below −125 dBFS by 750 ms.
The stock reverb return is therefore responsible for the late excess.

At send 23 the largest error is 3.453 dB, now with too little
reverb in the right channel at 800–850 ms. A second diagnostic
changes the R40 input level to −4 dB and feedback from 83 to 82,
keeping the measured pad send at 32. Its worst error is 3.839 dB
in the same block. Test the latter change with the original kit 40
send probe and its separately recorded sound 191 strike. The stock
R40 control passes with 0.192 dB maximum tail error. The edited
network rises to 6.237 dB, so keep the original shared preset.

#### Channel format for the two short percussion records

For dry indices 550 and 566, the last above-threshold 5 ms block
ends by 34.921 ms across velocities 48, 80 and 112. In `6783fc55`,
restore stereo for both. Retain the prior 1,800-frame Po selection
at 40,103 Hz and cut Q4 at a common crossing after 2,115 frames
at 38,453 Hz. The first 1,796 and 2,114 frames respectively match
both previously packed stereo channels byte for byte. All 8,100
assignments remain the same and the image uses 2,346 fewer sample
bytes than `90052434`.

Inspect the 987 packed sample records in `6783fc55`. The first and
last values are zero in all 1,193 channel planes. On all 81 looped
planes the loop starts at zero, and the samples around the initial
entry and the wrap cross in the same direction.

Replay the same factory MIDI prefix through both complete scoring
windows for program 27 percussion pads 6 and 11 at velocity 112.
The two hardware takes and their MIDI timings are identical for
the long stereo `3870358e` control and the short stereo `6783fc55`
trial. Both retain the two standard 60 ms spectral windows.

| Pad | Note RMS error, long / short (dB) | Maximum tail error, long / short (dB) | Dominant band error, long / short (dB) |
| --- | ---: | ---: | ---: |
| 6 (Po) | 0.0273 / 0.0273 | 6.0486 / 6.0488 | 6.0408 / 6.0370 |
| 11 (Q4) | 0.3621 / 0.3620 | 6.4868 / 6.4326 | 6.4644 / 6.4391 |

Both encodings still exceed the tail and band limits in program 27.
On pad 6 with the short encoding, the 0–40 ms level error is 0.007 dB
in both channels. From 60 to 150 ms the emulator is 6.036–6.040 dB
louder, with correlation above 0.999 on both channels. The archived
sound 191 send probes in programs 27 and 29 use the identical R27
record and give a maximum tail error of 0.128 dB.

The isolated-reflection captures of those two percussion pads with
sound 191 give send values 32 and 20, with all four stereo projections
agreeing for each pad. Use the calibrated send curve to choose 21 and
11 as a diagnostic for the observed excess. The `54ab63c6` trial
changes only those two pad bytes. On the same factory MIDI and
hardware takes, the maximum tail errors drop to 0.211 and 0.426 dB.
The note RMS errors are 0.004 and 0.361 dB and both dominant-band
errors are within 0.362 dB. Preserve the separately measured send
values and shared network in the factory candidate.

Repeat the same capture comparison with the long mono encoding in
`5509c3aa` and the original send values. The 0–40 ms level changes by
at most 0.006 dB across both pads and channels. On pad 6 the 60–150 ms
return falls by 6.013 dB on both channels. Both strikes meet the note,
tail and band limits while retaining the measured program settings.

| Pad | Note RMS error (dB) | Maximum tail error (dB) | Dominant band error (dB) |
| --- | ---: | ---: | ---: |
| 6 (Po) | 0.005 | 0.081 | 0.020 |
| 11 (Q4) | 0.361 | 0.686 | 0.449 |

In `25f3501f`, encode the short cuts as mono with the same measured
rates and zero endpoints. The first 1,796 Po frames and 2,111 Q4
frames match the long mono encoding byte for byte. This build saves
7,830 sample bytes compared with the short stereo image while
preserving all program records, effect parameters and 8,100 pad
assignments.

On the same two program 27 strikes the short mono cuts give note
errors of 0.005 and 0.361 dB, tail errors of 0.082 and 0.528 dB,
and band errors of 0.016 and 0.426 dB. The short mono image retains
zero endpoints in all 1,191 channel planes and phase-matched zero
crossings on all 81 loop planes. Use this image for the next
round of verification. The two records cover 81 targets across
the three stock velocities, including the two tested here.

#### Metal46 percussion pad 5 at velocity 48

Use the same archived factory strike and complete MIDI prefix
from the `74611541` stock run. The combined bank uses Decay 99
and the extended I8 record for index 264. At velocity 48 the
tail error falls from 15.793 to 0.187 dB. The note and band
errors are 0.012 and 0.008 dB. The take hash and measured
attack offset carry over. The separate I9 layer at velocity
112 still reaches 1.723 dB tail error with the current Decay.

Record index 264 directly with the dry pad controls at 44.1 kHz
and 512 JACK frames. All 14 coarse sweep strikes are usable. The
attack uses I8 through at least velocity 104 and I9 from at least
112. Resolve the boundary in a second capture at sensitivity
index 56 with two strikes per velocity. A velocity-111 take still
has an active tail at 2,250 ms, so repeat both 111 and 112 with a
3,100 ms window. The three capture receipts have zero XRuns and
zero dropped MIDI events. Restore both inputs to sensitivity 28.

For all 40 selected strikes the two takes agree on the assignment.
The weakest matching attack correlation is 0.99864 and gain
residuals stay within 0.056 dB. `bbd880bd` assigns I8 at velocities
1–110 and I9 at 111–127. Only the layers of index 264 change.
All PCM records, program controls and other multisample layers
reproduce their previous contents. The original 14 coarse strikes
serve as an independent firmware replay of the new mapping. All
14 pass with note, tail and band errors at most 0.249, 0.407 and
0.022 dB, respectively. This comparison uses the full decay
under the dry controls. The factory effects and short gate have
a separate holdout.

Record Metal46 percussion pad 5 with stock effects, the shared
kit reload and a 250 ms gate. All seven takes at velocities 8,
48, 80, 110, 111, 112 and 127 are usable with zero XRuns and
zero dropped MIDI events. Replay the unchanged capture schedule
on `bbd880bd`. The four I8 strikes pass all three audio limits.
The three I9 strikes pass note RMS and dominant band. Their tail
errors reach 1.806, 1.934 and 1.996 dB. All three excesses are
on the left channel at 1,150–1,200 ms. Keep the measured layer
boundary and examine the late signal on that upper layer.

Record the same pad at velocities 48, 110, 111, 112 and 127
with stock effects, reverb off, and all master effects off.
Use the same kit reload, a 250 ms gate and 2,650 ms windows.
All 15 hardware strikes are usable at 44.1 kHz and 512 frames
with zero XRuns and no dropped MIDI events.

Align stock and reverb-off on the 6–60 ms direct attack, before
the reverb predelay. For velocity 112 the physical left channel
at 1,150–1,200 ms has −81.46 dBFS direct and −75.08 dBFS wet.
The combined level is −76.89 dBFS because the signals partially
cancel. `bbd880bd` gives −175.77 dBFS direct there, so its combined
level stays at the wet level of −75.10 dBFS. Across velocities
111, 112 and 127 and both channels, the wet levels agree within
0.15 dB in that block.

Phase-align two dry velocity-112 retakes, remove rumble below
15 Hz and continue I9 at its previous 4,450 Hz playback rate.
`c8ddec91` retains the first 3,894 packed frames. The overlap
correlates at 0.99907. The new 6,183-frame record ends at zero,
adds 1,986 PCM bytes, and leaves 9,928 bytes free. All other
sample records and the 8,100 anchor selections are unchanged.
Replay the same stock, reverb-off and all-effects-off captures.
Both I8 strikes keep their previous scores in all three modes.
All nine I9 comparisons now pass, with at most 0.416 dB tail
error. Keep the measured send and effect settings.

Replay the earlier, independent seven-strike stock schedule
with the extended record. All seven strikes meet the note,
tail and band limits. The largest I9 errors are 0.262, 0.416
and 0.013 dB, respectively. The late velocity-112 stock level
on the left becomes −76.62 dBFS versus −76.89 dBFS on hardware.

#### Finding other samples with audible tails after their packed end

Use the verified velocity-80 bypass takes for all 2,400 drum
and percussion pads. For each playable one-shot, calculate the
end from its PCM frame count and the firmware Q16 step for its
pad and layer tuning. Leave out looped layers and velocity-to-tune
layers in this screen. Ignore velocity-to-start trim to keep the
predicted end conservative. Align each capture on its attack.
Starting 50 ms after the predicted end, screen stereo 50 ms
blocks against −80 dBFS. Use the archive end marker to limit
the initial search to plausible late decays.

On `c8ddec91`, the screen covers 2,395 usable one-shot pad
assignments. In 94 cases the hardware still has a scored block
after the packed end. The strongest candidate is program 39
drum pad 6 (index 246), at −69.53 dBFS after a predicted end of
616.17 ms. Index 349 appears in four programs, reaching −70.41 dBFS
with late blocks through 1,866 ms. Metal46 has three further
candidates, percussion pads 7, 8 and 11 at indices 293, 301 and
370. Verify each with repeated held captures and check its
factory envelope independently before changing the bank.

#### Metal46 percussion pads 7, 8 and 11

Record short 250 ms and held 3,050 ms gates at velocity 80 with
master effects bypassed. All three physical pad pairs agree
through the decay within 0.276 dB. At 50–100 ms after the short
Note Off, neither stereo channel differs by more than 0.002 dB
between the two gates on any pad. This supports Decay 99 for
all three pads. The program-only trial `37ff1b90` changes those
three Decay bytes. It brings the stock note errors for pads 7
and 8 to 0.007 and 0.024 dB, but their tail errors still reach
2.498 and 12.591 dB.

Use two held, dry indexed recordings for each source. At pad 7
the indexed dry fit agrees with the bypassed kit at 1,050–1,100 ms,
where the right channel measures −74.35 dBFS. At pad 8 it agrees
at 1,800–1,850 ms, where the right channel measures −76.25 dBFS.
Both are after the previous packed PCM ends. `15b595a0` keeps
the three Decay edits and extends JC (index 293) to 16,470 frames
at 13,600 Hz and JR (index 301) to 13,245 frames at 7,100 Hz.
Each ends at a zero crossing. The first 11,900 and 10,721 frames
respectively match the previous packed PCM. The build retains
1,782 free bytes. All other PCM and assignments carry over.

With the extended records, the two bypassed strikes pass with
maximum tail errors of 0.153 and 0.286 dB. With stock effects,
pad 8 passes at 0.383 dB and pad 7 still reaches 1.502 dB.
Pad 11 retains its earlier stereo PCM in this build. The
bypassed hardware still reaches −77.92 dBFS on the right at
1,900–1,950 ms, after its packed end at 1,866 ms.

#### Space for the pad 11 stereo tail

Trial `ecd1c137` resamples QZ for indices 470 and 471 from
32,000 to 20,800 Hz. It resamples the two shared 437/439
layers from 36,000 Hz to 32,750 Hz at velocity 80 and
28,800 Hz at velocity 112. These three records recover
21,082 bytes and leave 22,864 bytes free. The remaining PCM
and the routing match `15b595a0` byte for byte. The six dry
A/B comparisons at the retaken velocities pass on both banks.
The trial's largest note, tail and band errors are 0.0143,
0.0918 and 0.0221 dB. Check the changed records in factory
programs and at other mapped velocities before adopting them.

Record new stock strikes at velocities 48, 80 and 112 for
program 72 drum pad 1 and percussion pad 6 and for program 99
drum pad 6 and percussion pad 5. All 12 are usable with zero
XRuns and no dropped MIDI at 44.1 kHz and 512 frames. The
control at the previous rates passes eight strikes and `ecd1c137`
passes nine. Program 72 drum pad 1 at velocity 80 improves
from 1.039 to 0.463 dB tail error. The three remaining
excesses are program 99 drum pad 6, at 5.817–5.908 dB in
the first 50 ms after Note Off with the trial. The control
has the same excesses at 5.819–5.882 dB. All 12 note and
band comparisons pass on both banks.

Fit a longer stereo LW (index 370) from two held dry strikes.
An independent archived strike at the stock capture gain puts
the difference between preamp settings at 13.595 dB, with
0.99975 attack correlation. `9b1e71f6` packs 35,634 frames at
16,200 Hz with zero-valued endpoints and leaves 1,252 bytes
free. It changes only LW relative to `ecd1c137`. On the same
independent Metal46 hardware strikes, pad 11's stock tail
error drops from 22.593 to 0.878 dB and the bypass tail error
drops from 126.097 to 0.865 dB. The stock and bypass note
errors remain at 0.688 and 0.690 dB, respectively. Pad 7 and
8 scores carry over. This is a stereo tail fit with an open
level error in both effect states.

Compare the fitted LW with its dry training signal using the
firmware's interpolation step. Restore the measured local RMS
loss with one gain curve for both channels. The correction adds
about 0.64 dB to the first 50 ms and reaches unity during the
quiet tail. `8a2de1f5` keeps the same rate, frame count, zero
endpoints and ROM footprint. On the independent Metal46
velocity-80 strike, pad 11 now passes all three limits in
both effect states. Its stock note, tail and band errors are
0.083, 0.287 and 0.522 dB. The bypass errors are 0.081, 0.236
and 0.523 dB. Check the remaining factory assignments for
index 370 and its other velocities before adopting the fit.

On pad 7, align the hardware stock and bypass signals before
the effects arrive. At 1,250–1,300 ms, the right channel has
−91.66 dBFS direct and −79.89 dBFS in the difference signal.
Their combined level is −78.79 dBFS. The firmware trial has
already reached the end of its 1,211 ms direct record and
measures −80.29 dBFS in that block with stock effects. This
points to the contribution of the low-level direct signal to
the remaining stock error.

Continue the original 13,600 Hz JC fit using the same dry
repeats. `e019010b` retains the first 11,900 PCM frames, has
18,629 frames through the last zero crossing and changes only
JC in `ecd1c137`. Pad 7's stock tail error falls from 1.502
to 0.077 dB. The bypass tail error is 0.158 dB. The stock
note and band errors are 0.007 and 0.010 dB. This extension
uses 4,318 more bytes than the first JC extension.

Pack the longer JC at 12,300 Hz with the compensated LW and
the existing JR and I9 extensions. `b91a969e` stores 16,848
JC frames, leaves 496 bytes free, and keeps the same pad and
velocity assignments. All four records begin and end at
zero in each stored channel. The Metal46 velocity-80 strikes
on pads 7, 8 and 11 meet all three audio limits with both
the stock and bypass settings. Stock tail errors are 0.143,
0.383 and 0.287 dB. Bypass tail errors are 0.177, 0.286 and
0.236 dB. The largest note and band errors across the six
comparisons are 0.0833 and 0.5232 dB.

#### Factory gates for the next decay corrections

Record 250 ms and 2,300 ms gates at velocity 80 with the
master effects bypassed. Test drum pad 6 in programs 39 and
99 and drum pad 10 in programs 22, 47, 74 and 83. All 12
takes are usable at 44.1 kHz and 512 frames with zero XRuns
and no dropped MIDI events. The brief and held takes agree
within 0.001 dB in note RMS and within 0.246 dB across the
scored decay blocks for all six pads. Program 99 drum pad 6
agrees within 0.026 dB across decay blocks. The current bank
has Decay 0 on these six pads. The gate comparison supports
Decay 99 independently of the PCM rate and packed end.

Change only the program 99 drum pad 6 Decay byte in
`97c51dd2`. Replay the earlier independent stock schedule for
programs 72 and 99. All 12 strikes now pass. On the three
program 99 drum pad 6 strikes, the tail errors fall to
0.126, 0.089 and 0.095 dB at velocities 48, 80 and 112.
The highest note, tail and band errors on the complete
12-strike schedule are 0.051, 0.591 and 0.081 dB. Programs
22, 39, 47, 74 and 83 still need a longer PCM fit and stock
replay.

#### Program 39 drum pad 6 and the audibility of quiet tails

Record two held dry strikes each at velocities 48, 80 and 112
for indices 246 and 349, at preamp indices 80 and 64
respectively. All twelve capture windows are usable and come
from runs with zero XRuns and no dropped MIDI events. The
automatic onset falls 17 ms early on one index 246 velocity-48
take. The index 349 velocity-48 pair also falls below the
repeat alignment criterion. Exclude both velocity-48 pairs
from fitting. Index 246's velocity-80 and -112 waveforms agree
on the first two aligned comparison windows at correlations
of 0.99969 and 0.99967, with the level ratio matching the
velocity ratio within 0.002 dB. Index 349's velocity-112
attack and second window differ from its velocity-80 waveform.

Align the four usable index 246 strikes at velocities 80 and
112 to the original dry anchor before fitting the longer PCM.
The new HY at 28,900 Hz has 26,589 frames, with the first
12,427 frames identical to the baseline. The overlap
correlates at 0.99934. The larger record costs 17,568 bytes.
Trial `cfe4b32b` first recovers 18,200 bytes by resampling the
stereo E7 and E8 records to 23,400 Hz and Es to 20,800 Hz.
The three records were previously stored at 26,000 Hz. They
retain their routing and both stereo channels. `a41bad26`
adds the longer HY and changes Decay from 0 to 99 on program
39 drum pad 6. It leaves 1,128 bytes free.

Replay twenty independent stock strikes through the baseline
and trial at 44.1 kHz. All seventeen comparisons of the
resampled records retain their original pass or fail
classification. Fourteen strikes pass across programs 03,
09, 54 and 68. The three remaining resampled strikes miss
the decay limit on program 09 drum pad 2. On program 39 drum
pad 6, all three note errors improve from 0.860–0.868 dB to
0.156–0.163 dB. Their stock tails still exceed the limit.

Record another velocity-80 strike with factory effects, with
only reverb off, and with all master effects off. The trial
passes with all master effects off at 0.224 dB note, 0.249 dB
tail and 0.157 dB band error. At 1,000–1,050 ms, the hardware
left channel measures −77.21 dBFS stock, −77.20 dBFS with
reverb off and −88.20 dBFS with all effects off. With stock
processing, the firmware reaches the end of its direct sample
at about 920 ms and measures −123.97 dBFS in that block. The
EQ and compressor chain raises the early hardware signal by
about 12.6 dB. This makes part of the direct tail that falls
below the dry scoring floor audible in the factory kit.

Record eight further held velocity-112 strikes with pad level
97 and preamp sensitivity 74 on both inputs. Their peaks stay
below −3.9 dBFS. The capture has zero XRuns and no dropped
events. Normalize the repeats to the original anchor and fit
34,970 frames of HY at 28,900 Hz. The overlap correlates at
0.99940, the first 12,427 frames still match the baseline, and
both ends are zero.

Compare the archived velocity-112 dry takes for indices 310
and 311 and for indices 263 and 308. The first-window
correlations exceed 0.99999. Their largest absolute RMS
differences in 50 ms blocks above −80 dBFS are 0.071 and
0.221 dB. In `e4de64e1`, use Jm for the former Jp layer and
I7 for the former Jg layer. This changes two selections in
the standard factory grid, both velocity 112 on drum pad 7
in programs 93 and 94. The resulting full bank leaves 5,182
bytes free with the longer HY. Other packed records carry
over byte for byte.

Replay five new stock strikes at 44.1 kHz, with zero capture
XRuns or dropped MIDI events. Program 39 drum pad 6 passes
at velocities 48, 80 and 112. Its tail errors drop from
41.406, 83.730 and 109.038 dB to 0.171, 0.204 and 0.274 dB.
Its largest note and band errors are 0.163 and 0.148 dB. The
two pad 7 strikes remain outside the limits. On program 93
the note error rises by 0.010 dB and the tail error falls
from 145.241 to 138.650 dB. On program 94 the tail error rises
from 59.585 to 59.926 dB. The shared records still require
qualification of the full decays on those pads.

#### Programs 93 and 94 drum pad 7

Compare 250 ms and 2,100 ms hardware gates at velocity 112
with the master effects bypassed. The four captures are
usable with zero XRuns and no dropped MIDI events. Each
short strike sustains like its held counterpart, with
maximum decay errors of 0.098 dB in program 93 and 0.116 dB
in program 94. `fca6e2f6` changes only the two Decay bytes
from 0 to 99. On the earlier independent stock schedule,
the note errors improve to 0.884 and 0.161 dB. The tails
still exceed the limit by more than 36 dB on both strikes.
The original hardware is audible through 1,350 ms in
program 93 and 1,400 ms in program 94. With effects bypassed,
the last scored block ends at 1,250 ms in both programs.

Record three more held velocity-112 dry strikes for each of
indices 310 and 263 at preamp sensitivity 60. All six are
usable, with zero XRuns and no dropped MIDI events. The
longer Jm and I7 records in `6629841f` have 6,426 and 6,431
mono frames at 4,450 Hz. They retain their first 3,471 and
4,005 frames respectively. Both end at zero, and the full
bank has 228 bytes free. The independent bypass strikes now
pass both programs, with at most 0.274 dB note, 0.439 dB
tail and 0.010 dB band error. With the stock effects, the
tail errors drop to 1.348 and 1.095 dB. Program 93 retains
0.884 dB note error. Its largest block error is during the
first 50 ms, while the largest block error in program 94
is at 1,350–1,400 ms.

The signed dry attack errors are about −0.42 dB on both
pads. A single level step in the measured firmware table
adds 0.362 dB. `662fbb7c` changes only program 93 pad 7
from level 83 to 84 and program 94 pad 7 from 86 to 87.
The bypassed note errors fall below 0.096 dB, with tail
errors at or below 0.511 dB. The separate velocity-112 stock
take from program 94 now passes with 0.207 dB note,
0.970 dB tail and 0.365 dB band error. Program 93 passes
tail and band at 0.986 and 0.368 dB. Its note error with
the factory effects exceeds the 0.500 dB limit by 0.022 dB.

#### Program 09 drum pad 2

With the master effects bypassed, its velocity-80 short and
held hardware strikes agree within 0.086 dB in the scored
decay blocks. Change only its Decay byte from 0 to 99.
`fd528d8d` passes all three independent stock
strikes at velocities 48, 80 and 112. The largest tail error
on this pad falls from 18.994 to 0.378 dB. The note and band
errors peak at 0.072 and 0.022 dB, respectively.

#### Index 349 at distinct velocities

Align the two longer dry velocity-80 takes to the original
anchor. The 31,600 Hz Ku extension keeps 30,810 frames
bit-identical through the start of the splice. The overlap
correlates at 0.99525. The replacement holds 60,988 frames
and adds 41,958 bytes. The other layer, Kv, retains its
previous 28,029 frames at 16,200 Hz.

Use `0d349cb9` as an isolated replay fixture for programs 22,
47, 74 and 83, with Decay 99 on their drum pad 10. The
fixture makes room by shortening M2, which the replay never
selects. All twelve fresh stock strikes at velocities 48,
80 and 112 are usable, with zero XRuns and no dropped events.
The largest note and tail errors fall from 2.674 and 167.44
dB to 0.870 and 139.63 dB. Every strike still exceeds the
tail limit. At velocities 48 and 80, three kits also miss the
band limit, reaching 2.17 dB. The hardware remains audible
past 2 s on the lower layer in program 47 and past 2.5 s on
the upper layer in program 74. Fit both longer layers and
check the factory processing before selecting the full-bank
packing.

Record three more held dry takes per layer with pad level
97 and preamp sensitivity 60. All six are usable with zero
XRuns and no dropped events. The longer fits retain the first
30,810 Ku frames and 23,166 Kv frames. Their overlaps
correlate at 0.99653 and 0.99820 respectively. Ku now has
71,891 frames at 31,600 Hz and Kv has 43,336 frames at
16,200 Hz. Both end at zero. Together they require 94,378
more bytes than the current full-bank records.

Replay the same twelve stock takes with `ec4b1cac`, a fixture
that uses temporary space from M2 and M3 outside the tested
strikes. The largest tail error falls again, from 139.63 to
2.673 dB. Four strikes meet the tail limit and program 83
drum pad 10 at velocity 48 meets all three audio limits.
Ten strikes still exceed the note limit. The lower layer in
programs 22, 47 and 74 still exceeds the band limit at both
tested velocities. The full-bank fit and the factory level
and spectrum corrections remain open.

#### Full-bank placement of both index 349 tails

Render the existing mono Kz and LG records in the firmware's
integer interpolation model. Fit replacements at 31,250 and
37,750 Hz to their existing output. The source rate was
43,403 Hz for both. In `6876eccf` the two replacements free
100,862 bytes, which fits both longer index 349 sources and
leaves 6,712 bytes available. The program edits set Decay 99
on drum pad 10 in programs 22, 47, 74 and 83. Only the four
specified PCM records change, with identical selections over
the 8,100-target standard grid.

Compare Kz and LG with 13 new hardware stock strikes that
cover all of their affected anchor selections. The baseline
and replacement each pass eleven strikes. The failing Kz
strike is in program 35, whose drum pad 10 still uses Decay
0. The failing LG strike is velocity 112 in program 76. Its
tail error decreases from 25.928 to 3.471 dB. On the eleven
passing strikes, the largest final note, tail and band errors
are 0.299, 0.361 and 0.625 dB, rounded up.

`tools/pcm_storage.py ROM NAME OUTPUT --rate HZ` recreates
these reduced-rate WAVs from the packed PCM. It uses the
firmware's fixed-point playback step and fits the new
record against the existing native-clock output. Regenerating
Kz, LG, La and LO with this command produces the same WAV
hashes as the rate survey. Their factory comparisons remain
the evidence for playback at the new rates.

Measure program 35 drum pad 10 at velocity 112 with 150
and 900 ms gates and the effects bypassed. The physical
tails agree within 0.1563 dB in the scored blocks. Set only
that pad's Decay byte to 99 in `ad06ae93`. The independent
stock strike passes with 0.058 dB note, 0.110 dB tail and
0.046 dB band error. All four factory Kz assignments now
have a passing comparison at the checked velocity.

Replay the earlier twelve index 349 stock strikes on the
complete image. They retain the same scores as the isolated
fixture. Record the same twelve keys and velocities with
the master effects bypassed. All twelve satisfy the tail
and band limits. The eight lower-layer strikes satisfy the
note limit. The four velocity-112 strikes have 0.605–0.606 dB
note errors. The lower layer loses about 2.36 dB at 13–15 kHz
and 2.80 dB at 15–17 kHz in both effect states. The factory
EQ in programs 22, 47 and 74 makes this band dominant,
which exposes the bandwidth loss in the stock score.

#### Wider source fits for index 349

Fit the same six dry strikes at 40,103 Hz for Ku and
24,000 Hz for Kv. Use the level calibration for each dry
anchor and compensate the local interpolation loss. The
new sources contain 91,235 and 64,201 frames. In `3e3c472a`,
the lower storage rate of the stereo La record makes room
for these two fits and the longer LW. Its rate changes from
43,403 to 33,850 Hz. The full image leaves 11,910 bytes free.
Record all 35 standard anchor selections of La with the
factory effects at 44.1 kHz, 512 frames, zero XRuns and
zero dropped MIDI events. Use the same recording and MIDI
timeline for both rates. Both pass all 35 comparisons. The
largest note, tail and dominant-band errors at the lower
rate are 0.396, 0.605 and 1.008 dB, rounded up. The original
rate reaches 0.022, 0.252 and 0.096 dB on the same strikes.

The wider fits pass all twelve bypassed comparisons, and all
twelve stock strikes meet the note and dominant-band limits.
Four stock strikes also meet the tail limit. The remaining
eight excesses are in the late decay. In program 74 at
velocity 80, the left channel at 2,200–2,250 ms measures
−90.91 dBFS on hardware and −91.56 dBFS in firmware with
the effects bypassed. With factory effects, the same block
measures −82.18 and −79.85 dBFS.

Record programs 74 and 83 at velocities 80 and 112 with
three effect settings. All four strikes
miss the tail limit with reverb off and the other effects
on. All four pass with EQ alone and with compression alone.
For program 74 at velocity 80, the same left-channel block
measures −82.21 dBFS on hardware and −79.64 dBFS in firmware
with reverb off. EQ alone measures −88.17 and −85.63 dBFS,
below the −80 dBFS tail scoring floor. Compression alone
measures −90.81 and −91.53 dBFS. Keep the factory effect
settings for stock comparisons.

The tail-fit trial in `0cfbc98e` estimates the coherent
signal across three high-sensitivity dry takes per layer.
It retains the storage rates, frame counts, zero endpoints
and all standard selections from `ad06ae93`. The first
56,144 PCM frames of Ku and 42,720 of Kv are byte-identical.
Only the late signal is refitted. All twelve bypassed
strikes still pass. The stock tail errors fall on all
twelve strikes, with five passing all limits. Program 22
at velocity 112 goes from 1.032 to 0.750 dB tail error.
The largest remaining stock tail error is 2.282 dB, rounded
up, on program 74 at velocity 80. The same twelve stock
strikes meet the note and dominant-band limits.

Use more of the PCM16 range before applying the playback
level. Refit the coherent dry decays with 15.148 dB more
gain for Ku and 23.989 dB more for Kv. Use layer level 62
for Ku and 40 for Kv to compensate, using the level table
from v1.02. Scale the established PCM through the first
56,144 and 42,720 frames, respectively. The packed peaks
are 26,845 and 26,656 PCM16 units. The fixed-point playback
model gives attack level differences below 0.00005 dB.
Image `8184f299` retains the frame counts, storage rates
and exact zero endpoints.

Replay the matched hardware recordings with the original
firmware. At 44.1 kHz all twelve stock strikes and all
twelve bypassed strikes pass. The largest stock note,
tail and dominant-band errors are 0.407, 0.651 and
0.426 dB, rounded up. All four reverb-off strikes from
programs 74 and 83 pass, with a maximum tail error of
0.616 dB.

#### Extend the index 359 tail within its storage budget

Compare gates of 150 and 900 ms at velocity 112 on program
76 drum pad 11 with the master effects bypassed. The two
hardware tails agree within 0.171 dB. The packed pad already
uses Decay 99. In a separate stock strike, the right-channel
RMS remains at −76.81 dBFS from 2,550 to 2,600 ms and reaches
−80.52 dBFS from 2,650 to 2,700 ms. With master effects
bypassed, the same blocks measure −86.05 and −89.53 dBFS.
The existing 37,750 Hz LG record contains 98,149 frames,
about 2.60 seconds.

Capture three dry strikes each at velocity 80 and 112 at
pad level 97 and sensitivity 60. The stereo channels
correlate above 0.99995 when aligned. Refit the original
43,403 Hz attack at 33,260 Hz and phase-align the newly
recorded mono decay from 2,090 to 2,280 ms. The overlap
correlation is 0.99891. The resulting 98,117-frame record
keeps both zero endpoints and extends playback to about
2.95 seconds. The full `787482d3` trial changes only LG,
preserves all 8,100 standard selections and leaves 466
bytes free. Freeze it before recording nine independent
stock strikes covering the three velocities in programs
71, 75 and 76. All nine are usable. The stock effects,
gate tests and new dry recordings use 44.1 kHz and 512
frames with zero XRuns or dropped MIDI events.

The 37,750 Hz control passes eight of the nine stock
strikes. Program 76 at velocity 112 misses the tail limit
with 3.365 dB error. The 33,260 Hz trial reduces that
tail error to 0.349 dB, and all nine tails pass. The three
strikes in program 71 now have note RMS errors of
0.812–0.830 dB. Reject the lower storage rate.

Keep LG at 37,750 Hz and extend its established waveform
from 98,149 to 111,361 frames, retaining the first
78,898 PCM frames verbatim. The new decay aligns with
correlation 0.99862 and ends at zero. This adds 26,424
bytes. Refit E6 from 22,050 to 15,900 Hz to save 29,520
bytes. The resulting full image `adeac101` changes only
LG and E6, preserves all program bytes and all 8,100
standard selections, and leaves 3,498 bytes free. Compare
the nine LG strikes again. The fifteen affected E6 strikes
in programs 57, 59, 61, 63 and 67 are all usable, with zero
XRuns and no dropped MIDI. All nine LG strikes pass.
Their largest note, tail and band errors are 0.304, 0.336
and 0.628 dB, rounded up. The fifteen E6 strikes meet
the note and dominant-band limits at both storage rates.
All fifteen exceed the tail limit at both rates. In the
new dry repeats of index 91, both channels stay coherent
beyond the current record's 1,200 ms end.

#### Index 370 across its factory assignments

Replay fifteen independent velocity-80 stock strikes from
the other programs that use index 370. This complements
the earlier Metal46 measurement. All fifteen miss the tail
limit, and thirteen have Decay 0 in the candidate bank. The
two strikes with Decay 99 have small note errors but still
miss the late decay limit. In program 26, the hardware
right channel reaches −79.47 dBFS at 2,650–2,700 ms, after
the sample ends at about 2,200 ms.

Record the 150 and 900 ms gates with the master effects
bypassed for all sixteen assignments. Eight of the first
32 takes reach the end of their 1,750 ms window while
their tails are still active. Use `pad_gate_bank.py plan`
with `--window-ms 2950` to retake just the four affected
programs. Keep the shorter windows for the other twelve
pads. The gate tool verifies the exact schedule for each
window and uses only complete usable pairs. Across the
combined measurement the maximum note and tail differences
are 0.0062 and 0.761 dB, rounded up. Apply the thirteen
supported Decay changes in `2896ca92`. The three pads with
Decay 99 already use the measured setting.

Capture six longer dry strikes at velocities 80 and 112,
using pad level 97 and sensitivity 60 on the OCTA-CAPTURE.
All six are usable with zero XRuns and no dropped MIDI
events. The measured gain ratio agrees with the velocity
ratio within 0.001 dB. The extended stereo LW record has
47,383 frames at 16,200 Hz and retains its first 24,462
frames in both channels. The splice correlation is 0.99758,
and both channels end at zero.

Replay the original fifteen stock strikes with the longer
LW and the tested Decay settings in `3e3c472a`. Six now
meet all three limits. The maximum tail error falls from
229.180 to 2.949 dB. The five programs using EQ selector 3
still miss the note and dominant-band limits. Their largest
band errors exceed 10.7 dB, and their largest level errors
occur during the first 50 ms. Programs 14, 19, 39 and 53
miss the tail limit only. These comparisons cover velocity
80 and the factory settings of the fifteen programs.

Fit the longer LW at several rates and project the dominant
bands using the captured factory spectra as weights. The
maximum projected error is 11.28 dB at 16,200 Hz and
1.08 dB at 35,500 Hz. Pack the 103,835-frame stereo fit at
35,500 Hz in `17f389fe`. Ten additional records use the
fitted storage rates to make room. The complete bank leaves
402 bytes free and preserves all 8,100 standard selections.
Those ten records affect 83 anchor selections in 29
programs. Record those selections at the factory settings.
Five pad 12 strikes still decay at the end of their
3,100 ms windows. Retake them in 5,650 ms windows. Verify all
83 keys against their original PCM and exact MIDI schedule,
with zero XRuns and no dropped MIDI events at 44.1 kHz and
512 frames. Use these takes to compare `3e3c472a` and
`ad06ae93`. The LW and program 35 changes fall outside
these keys.

In the first 33 stock comparisons at the reduced rates,
16 pass against 19 at the original rates. All three
classification changes are LO strikes on program 25
drum pad 12. The note error rises from 0.174–0.185 dB
to 0.662–0.678 dB, and the largest error is in the first
50 ms. The other fourteen failures already occur on the
control. Six of their affected pads use Decay 0 in
the ROM. Measure short and long physical gates on those
pads before changing the envelope or interpreting the
rate results.

In the next 45 comparisons, 20 passes remain from the
38 passes at the original rates. All eighteen new failures
are also LO strikes, on drum pad 12 in programs 49, 52,
57, 61, 67 and 70. Together with program 25, the 21
new failures all use the factory EQ/compressor selector 3
and their worst block is the first 50 ms. The five
long-window retakes pass at both rates. Across all 83
comparisons, 62 pass at the original rates and 41 pass
at the lower rates. Every change in classification is
an LO strike.

The 150 and 900 ms gates agree within 0.235 dB on
program 03 drum pads 1 and 3, program 23 drum pad 8,
and drum pad 1 in programs 30 and 39. These five pairs
retain audible signal after the short Note Off and
support Decay 99. On program 45 pad 5, the signal
near the short Note Off is too quiet to establish that
setting. Rebuild `9b28d1bf` with the five supported
Decay bytes and verify the unchanged PCM and standard
velocity selections. An independent stock holdout
covers the five pads at all three standard velocities.
All fifteen strikes are usable with no XRuns or dropped
MIDI events at 44.1 kHz and 512 frames.
Three pass after the edits, compared with two on the
control. The note RMS failures fall from three to one.
Program 30 pad 1 improves from 79.556–91.597 dB tail
error to 2.171–2.976 dB. These results motivate longer
dry captures for the remaining abbreviated records.

Refit the full LO decay at 30,650 Hz and correct its
attack response, fading the correction out between 120
and 330 ms. On the native playback grid the first 50 ms
at 11–13 kHz is 0.171 dB below the 38,400 Hz control,
compared with 1.664 dB below at 29,950 Hz. In the
15.2–17.5 kHz band, the excess falls from 5.501 to
0.323 dB. Make room by refitting Kd and JT for the
trial image `a736185a`. It retains all standard selections
and leaves 120 bytes free. Compare fresh stock LO strikes
in programs 04, 23, 25 and 49, and the two affected pads
on program 11. All eighteen takes are usable at 44.1 kHz
and 512 frames with zero XRuns and no dropped MIDI events.
All twelve LO strikes pass at 30,650 Hz, up from six
at 29,950 Hz. All twelve also pass at 38,400 Hz. The
six Kd and JT strikes yield the same two passes at
both rates. Pack the LO, Kd and JT records into
`89dc9284` with the established LG and 349 records
and the measured gates.

With the wider LW, all fifteen stock strikes pass the note
and dominant-band limits at velocity 80. Eleven also pass
the tail limit. Programs 14, 16, 20 and 39 still reach
1.120–1.320 dB tail error in blocks starting at 2,150 ms
or later.
Metal46 percussion pads 7, 8 and 11 retain their passes with
and without master effects. Its pad 11 has 0.032 dB note,
0.226 dB tail and 0.042 dB band error with factory effects.

Record one strike at each of velocities 80 and 112 on the
assignments in programs 14, 16, 20, 26, 39, 46 and 76.
Repeat with the master effects bypassed. All 28 are usable
with no XRuns or dropped MIDI at 44.1 kHz and 512 frames.
All fourteen
bypassed strikes pass. Of the twelve stock LW strikes,
six pass, and all twelve meet the note and dominant-band
limits. The largest tail error is 2.303 dB in program 16
at velocity 112. The six failing LW blocks are quieter
in firmware with the factory effects enabled. Both
Metal46 stock strikes still pass. The stock LG strike
in program 76 at velocity 112 remains open before
replaying the extended LG.

On seven further LW strikes, leave EQ and compression
enabled and switch reverb off. The physical left channel
still reaches −76.08 dBFS at 3,700–3,750 ms on program 16
at velocity 112. The current LW record stops near
2,925 ms. All seven misses are in the tail. With reverb
alone, five of seven pass. A higher precision PCM trial
at the same rate and duration keeps the same pass counts
for stock and reverb-off.

Record six dry strikes of index 370 with 5,100 ms
holds at pad level 97 and sensitivity 60. All six are
usable at 44.1 kHz and 512 frames with zero XRuns and
no dropped MIDI. At 3,700–3,750 ms, the dry signal
reaches −69.14 dBFS in the right channel at velocity
112. Independent means at velocities 80 and 112
correlate above 0.97 in both channels in that block.

Test whether the reader mixes overlapping drum layers
by assigning LW twice at level 87. In the Metal46
bypass replay, the drum engine raises the attack by
0.102 dB on percussion pad 11, as predicted by summing
the two level gains. The three percussion strikes pass
on both images.

Keep the 35,500 Hz stereo attack and fit the overlapping
stereo body at 21,700 Hz. Crossfade from 345 to 540 ms
on a common playback timeline. The body retains the
3,700 ms signal and ends at a zero crossing near
3,890 ms. The fixed-point model reproduces the first
120 ms of the established attack. Pack both layers in
`a3e478be`. It keeps the 48 standard LW assignments
and leaves 1,504 bytes free in the complete bank.
Record independent stock and bypass comparisons in
programs 14, 16, 20, 26, 39 and 46. The 18 factory
strikes and 18 bypassed strikes cover velocities 48, 80
and 112. All 36 are usable at 44.1 kHz and 512 frames,
with zero XRuns and no dropped MIDI events.

Replay program 14 first. Both images meet its note and
dominant-band limits at all three velocities. The split
layer reduces the tail error at velocity 112 from
37.529 to 1.565 dB. At velocity 48, it raises the error
from 0.294 to 17.108 dB in the right channel at 3,850 ms.
The firmware reaches −79.94 dBFS in that block and the
reference reaches −97.04 dBFS. Velocity 80 passes on both
images. Keep the split image as a trial while checking its
late stereo balance against the other stock and bypassed
strikes.

The high-gain dry repeats retain a common stereo signal
at 3,700–3,750 ms. The repeat correlations are close to
zero from 3,800 ms onward. Taper the body starting at
3,790 ms and end at the common zero crossing at 3,804.9 ms.
Trial `900a9248` changes only the body PCM and leaves
8,888 bytes free in the full bank. In program 14, velocity
48 now reports 0.367 dB maximum tail error. Velocity 80
still passes. Velocity 112 retains the extended signal
and still misses the tail limit by 0.565 dB.

Across the full 18-strike factory holdout, the shorter
control passes ten strikes, the 3,890 ms split passes
eight, and the 3,804.9 ms split passes nine. The final
trim restores the program 14 velocity-48 pass. Program
26 at velocity 48 still exceeds the 1 dB limit by
0.041 dB in the 2,400 ms block. The shorter control and
the 3,890 ms split each pass all 18 bypassed strikes.

### Gate checks for 103 factory pads

Use the earlier whole-grid replay to select factory pads
whose firmware tails are too quiet after 250 ms and whose
current Decay value is still 0. Select the five indices
with the most affected pads and add the affected Rock and
Metal assignments. This covers 103 pads in 33 programs
and 270 of the earlier tail failures. The earlier replay
identifies the cases. The new hardware recordings supply
the evidence for each envelope setting.

At velocity 112, record bypassed pairs with gates of 150
and 900 ms. Choose 1,750, 2,850 or 4,450 ms windows per
pad. Check each capture's exact schedule and require
independent usable recordings for both gates. All 206
strikes are usable at 44.1 kHz with a 512-frame period,
zero XRuns and zero dropped MIDI events. All 103 pairs
meet the sustained-tail criterion. The maximum note,
tail and band errors are 0.002, 0.185 and 0.010 dB,
rounded up.

Set Decay 99 on these 103 pads and the earlier five
confirmed pads. Rebuild `164d7061` on the combined
349 and 359 image and compare all bytes. The 108 measured
Decay bytes account for every difference. Record separate
stock takes with 250 ms gates, using velocities 80 and
112. Five independent schedules cover the 103 pads.
All 103 stock strikes are usable, with zero XRuns and
no dropped MIDI events. Across the five comparisons,
the number within all three limits rises from zero to 47.
Note RMS failures fall from 42 to eight, and tail failures
fall from 103 to 55. All 103 strike pairs meet the dominant-band
limit on both images.

### Extending four short factory records

Record six long indexed dry strikes per sound at
44.1 kHz, sensitivity 60, velocities 80 and 112. Compare
independent repeat means from the two velocities. At
1,200–1,250 ms, E6 retains stereo correlation above
0.90. At 1,850–1,900 ms, DE retains correlation above
0.94 on both channels before the mono fit. The existing
records end around 1,200 and 1,666 ms respectively.

Extend CM to 1,057 ms, DE to 2,007 ms, E6 to 1,540 ms
and K5 to 1,060 ms, rounded to milliseconds. For E6,
match the dry decay against the 22,050 Hz source at
350–500 ms, then fit the extension at its current
15,900 Hz storage rate. The splice correlation is
0.99808 and the first 6,083 stored frames match the
previous compact record. CM, DE and K5 splice directly
at their existing rates. All four preserve the packed
attack and end at zero.

The four extensions add 42,144 bytes. Fitting S203V080
at 32,750 Hz and the one-shot bass source V614N052 at
31,250 Hz recovers 39,658 bytes. Trial image `6c3b2775`
leaves 730 bytes free and retains all 8,100 standard
selections. Two independent stock schedules cover the 22
anchor strikes affected by the tails and the 22 affected
by the rate changes. All 44 takes are usable at 44.1 kHz
and 512 frames, with zero XRuns and no dropped MIDI.

On the 22 strikes affected by the longer tails, eleven
meet all three limits, compared with zero on `89dc9284`.
Note and dominant-band failure counts each remain at one.
Program 39 drum pad 1 at velocity 80 improves from
187.867 to 0.533 dB of tail error. Program 59 drum pad 2
still differs by more than 5 dB at 350 ms on all three
velocities. The failures at 350 ms predate the extensions.

The separate comparison of the two rate reductions drops
from 19 to 15 passes across 22 strikes. All four new
failures are on S203V080 in programs 63 and 70. Across
the three velocities in both programs, the reduced-rate
sample misses the note and dominant-band limits. Bass
program 07 at note 52 and velocity 48 misses the tail
limit at both rates. Keep the earlier S203V080 bytes.

Use `IR`, `IS` and `QW` for the storage changes in trial
`ff2be99b`, which includes the extended LW with the 3,804.9 ms
endpoint. Their fitted rates recover 28,930 bytes. The
original S203V080 matches byte for byte, and the whole bank
retains 5,326 free bytes and all 8,100 standard selections.
The three refits affect 29 factory strikes. Trial `ea85a16c`
also incorporates the 63 Decay settings under evaluation.
All 29 independent factory takes are usable at 44.1 kHz
and 512 frames, with zero XRuns and no dropped MIDI events.
The same 18 strikes pass at both storage rates. The other
eleven miss the tail limit, while all 29 pass the note and
dominant-band limits.

### Check existing captures for further factory gates

Search existing bypassed recordings for distinct short
and held takes with the same factory program, pad, note,
velocity and JACK period. The baseline pads still use
Decay 0. Verify the original stereo capture, extracted
clips, preamp settings and MIDI schedule for 79 pairs
from 51 sessions. The physical records support a sustained
tail after the earlier Note Off on nine more pads.

The supported pads are drum pad 9 in program 00, drum
pads 3 and 9 in program 02, drum pad 1 in program 13,
percussion pad 1 in program 29, drum pad 7 in programs
41 and 42, and drum pads 7 and 8 in program 48. Set the
nine Decay bytes to 99 in trial `3f96fe3c` on baseline
`89dc9284`. A byte comparison and the ROM coverage report
verify the unchanged PCM and standard velocity selections.

Record fresh bypassed pairs with 150 and 900 ms gates at
velocity 80, then factory strikes at velocity 112. All
27 takes are usable at 44.1 kHz and 512 frames, with zero
XRuns and no dropped MIDI events.

On the nine stock strikes the candidate reduces every
tail error, and all nine remain above 1 dB. Program 29
percussion pad 1 improves from 16.354 to 1.340 dB. Program
13 drum pad 1 also rises from 0.123 to 0.836 dB in note RMS
error. Its dominant-band error remains 1.729 dB. The
gate result supports a continuing tail on the physical pad.

On the hardware, compare that pad with temporary Decay
edits at velocities 64 and 96 with master effects bypassed.
All 14 takes are usable at 44.1 kHz and 512 frames, with
zero XRuns and no dropped MIDI events. With 950 ms gates,
codes 0 and 99 reproduce the factory tail within 0.033 dB.
Codes 88, 94, 97 and 98 differ by at least 4.458 dB in an
audible tail block. The earlier short-gate result and this
held-note sweep support Decay 99. The remaining stock
level error needs a separate comparison of the PCM and
factory effects.

### Gate checks for the next 54 factory pads

Use the remaining stock tail failures to select 54 pads
across 15 programs, prioritizing the Rock and Metal kits.
Record 150 and 900 ms gates at velocity 112 with factory
effects bypassed. All 108 takes are usable at 44.1 kHz and
512 frames, with zero XRuns and no dropped MIDI events.

Fifty-two pairs retain audible signal after the early
Note Off and meet the sustained-tail criteria. Across
those pairs the maximum note, tail and dominant-band
errors round up to 0.002, 0.314 and 0.012 dB. Drum pad 4 of
program 63 and drum pad 3 of program 64 both fall below
−80 dBFS in the first post-gate check window.
Build `4f644610` from `89dc9284` with just the 52 measured
Decay bytes and verify all packed PCM and standard velocity
selections.

Retest the two quiet pads with 75 and 900 ms gates. Both
retain audible signal after the shorter note, with tail
differences of 0.014 and 0.052 dB. Trial `f416e796` adds
the two Decay bytes supported by these four strikes.
Take separate stock strikes on all 54 pads. Retake program
61 drum pad 9 at velocity 80 in a 5,650 ms window after its
first take reaches the end of the 2,850 ms window. All 54
stock targets now have a usable take at 44.1 kHz and 512
frames, with zero XRuns and no dropped MIDI events.
In the 52-strike comparison for `4f644610`, seven strikes
meet all three limits after the Decay changes, compared
with zero on `89dc9284`. Note RMS failures fall from 19
to five. All 52 meet the dominant-band limit on both
images.

Combine the 54 measured settings and the nine supported by
the archive in trial `73a59702`. All 63 changes from
`89dc9284` are Decay bytes. The packed PCM and all 8,100
standard velocity selections compare exactly.

### Metal46 bass with factory reverb

The 650 ms stock notes on keys 43, 52 and 60 have much
longer audible tails than the matched bypassed notes.
Hold decay at 71 and compare temporary release codes on
key 52. Release 20 reproduces the factory bypass tail
within 0.091 dB. Releases 32–60 exceed 27 dB of error
in at least one audible tail block.

Repeat the three keys with only reverb disabled and
compare them to fresh stock strikes. The note RMS differs
by at most 0.100 dB, and the stock tail is up to 41.567 dB
louder in a comparison block. The long tail therefore
requires a nonzero bass reverb send. Coarse send edits
from 0 through 99 reduce the stock reference error from
38.283 dB at send 0 to 1.474 dB at send 45. In a fresh
sweep from 45 to 50, send 48 gives the closest match at
0.199 dB maximum tail error. The adjacent values give
0.472 and 0.511 dB. Trial `0ce9ccca` sets the Metal46
bass send to 48. The packed comparison isolates the
change to that one byte. On the separate three-key stock
capture at velocity 80, all three firmware strikes meet
the note, tail and dominant-band limits. With send 0,
all three exceed the tail limit. The largest tail error
falls from 141.267 to 0.441 dB.

Freeze the send setting for a nine-strike stock holdout
covering keys 43, 52 and 60 at velocities 48, 80 and 112.
All nine satisfy the note, tail and dominant-band limits.
The largest errors round up to 0.017, 0.485 and 0.042 dB.

### Bass reverb sends in all 100 factory programs

Use `tools/pad_send.py plan DIR --bass --calibration` to
record the 100 send codes on bass sound 600, MIDI key 52.
Isolate the early return at 145 ms and bypass the other
effects. Measure the return at the median delay of the
calibration takes with send codes 20–99. Compare the
projection against the calibration in two windows on each
channel. For the factory survey use `--bass --programs`
with the same probe sound and omit the send edit.

The survey resolves all 100 programs at 44.1 kHz and 512
frames. Programs 22, 81 and 82 needed a second capture
with a 1,500 ms window and resolve to 0. All capture
sessions have zero XRuns and no dropped MIDI events.
Seven programs have nonzero sends.

| Program | Bass send |
| --- | ---: |
| 12 | 50 |
| 15 | 30 |
| 30 | 38 |
| 32 | 38 |
| 34 | 38 |
| 41 | 50 |
| 46 | 48 |

`pad_send_bank.py` packs the survey as `2aba229d`.
Relative to `0ce9ccca`, exactly six bass pad bytes
change. All 8,100 sample selections compare exactly.
Capture key 52 at velocity 80 separately on the six
changed programs with their factory effects. The number
of passing strikes rises from one to three. Programs 15,
30 and 34 meet the audio limits. On 12, 32 and 41 the
note and dominant-band metrics pass, and tail errors of
5.951, 6.399 and 2.210 dB remain. Repeat those three
strikes with only reverb switched off. All three pass
with tail errors below 0.737 dB.

#### Bass hall on programs 12, 32 and 41

On the reference unit, replay the packed hall parameters
while keeping each stock bass sound and its measured send.
With EQ and compressor bypassed, the factory-to-replay
tail errors on programs 12, 32 and 41 are 0.740, 0.279
and 1.706 dB. Apply the filter, comb network and early
reflection controls separately. Each changes the tail by
less than 0.207 dB. Applying only the packed gate changes
program 41 by 1.629 dB. With a longer capture window and
the gate disabled, firmware replay passes on programs 12
and 41, with tail errors of 0.434 and 0.863 dB.

On program 32 the stereo reconstruction reproduces the
shape of the later hall return but it is about 6 dB too
loud. The two channel planes of each `B612` record
correlate above 0.99999. The hardware take with master
effects bypassed has still less side energy. Pack
`B612N043` and `B612N052` as mono while retaining their
loop periods and playback rates. The reconstructed planes
differ from the source by at most 1.663 PCM16 counts RMS.
In image `59a61a9d`, replay of the earlier key-52 test
reduces the tail error from 6.290 to 0.408 dB.

The nine new stock takes across keys 43, 52 and 60 and
velocities 48, 80 and 112 pass eight comparisons. The
remaining tail error is 1.171 dB at key 60, velocity 48.
All nine pass the note and dominant-band comparisons.
Four independent replays of key 60 at velocity 48 all
pass, with a maximum tail error of 0.561 dB.
The mono records reclaim 93,904 PCM bytes. Restore all 18
shortened one-shots from the base bank byte for byte in
`df94e490`. All 8,100 standard selections still compare
exactly.

Sweep the gate threshold during firmware replay against
the original measured bass strikes. The −70 dB trial
on program 12 and the −73 dB trial on 41 give maximum
tail errors of 0.634 and 0.596 dB. These thresholds
compensate the simulated detector level at one key and
velocity. Pack them in separate diagnostic presets in
`63a96bee` and leave the shared R12 preset intact. Record
fresh takes on three keys and three velocities per kit
to test the settings beyond the original comparison.
On program 12, five of the nine new strikes pass. All
nine meet the note and dominant-band limits. Four tail
errors remain, with the largest at key 52, velocity 112
(8.456 dB). The control passes three strikes. The
single-threshold adjustment is provisional.
Program 41 also passes five strikes from nine, compared
with one for the control. The remaining errors include
all three velocities at key 43, which is about 1.06 dB
too loud in the first 50 ms. Key 52 at velocity 48 has
a 1.140 dB release error.
All four strikes pass a fresh check with the master
effects bypassed. The stock-case discrepancy therefore
requires the active effect chain.

### Rock01 percussion and factory EQ

Confirm the pad levels with dry hardware edits at velocity
80. Pads 5, 7 and 8 use levels 79, 67 and 64. Firmware
replay passes all three with the master effects bypassed.
Repeat the three pads while switching EQ, compressor and
reverb independently. The failures follow EQ and are also
present with EQ as the sole enabled effect.

Isolate the four EQ bands on Rock01 and the reference
program 13 with a broadband pad. Both give a low shelf
near +6 dB at 160 Hz, boosts of +6 dB near 4,500 Hz and
+3 dB near 7,500 Hz, and a neutral high shelf. The dry
firmware spectra already show deficits in the upper bands
of all three pads. Their two stored sounds, `Mx` and `MO`,
are mono fits at 7,700 and 10,800 Hz. EQ increases the
contribution of the affected bands to the note RMS.

Record three dry repeats at each of velocities 48, 80
and 112 for indices 409 and 434. Fit `MO` at 19,300 Hz
and `Mx` at 26,000 Hz with aligned zero endpoints. Trial
`4f3fa6e9` packs these fits within the original ROM
size by shortening only the quiet ends of 12 other
one-shots. The removed frames have magnitudes of at
most two PCM16 counts. All 8,100 standard selections
still compare exactly. The shortened records need
separate audio qualification.

In a fresh nine-strike Rock01 holdout, all note and
dominant-band metrics pass. The maximum note error is
0.311 dB. The trial passes six strikes and the control
passes zero. Pads 7 and 8 pass every comparison in the
trial. Pad 5's
150–200 ms block remains 1.562–1.636 dB low across the
three velocities. In the EQ-only replay the largest
deficit in this block is below 300 Hz.

Refit `Mx` using an 8 Hz capture high-pass cutoff and
the zero crossing near 265 ms. Its stock tail error at
velocity 80 falls to 0.101 dB. All three pads pass with
factory effects and again with EQ alone.

Repeat the nine stock strikes on a new 44.1 kHz capture
at 512 frames with the combined image `52193591`. There
are zero XRuns and no dropped MIDI events. All nine
pass. The maximum note, tail and band errors round up
to 0.312, 0.328 and 0.055 dB.

### Indexed sounds outside the factory kit grid

The packed bank `ea85a16c` includes all 583 playable drum
and percussion indices and all 50 bass request indices.
The factory programs use 557 of those pad indices and 49
bass indices. Record the remaining 26 pad indices at
velocities 48, 80 and 112. Check bass request 634 at the
same velocities on keys 43, 52 and 60. All 87 fresh takes
are usable at 44.1 kHz and 512 frames with zero XRuns or
dropped MIDI events.

At velocities 48 and 80 firmware replay meets all three
limits on 25 of the 26 pad indices. At velocity 80, index
580 exceeds the tail limit by 4.018 dB in the block
beginning at 1,050 ms, before Note Off. Its note RMS and
dominant-band errors are 0.004 and 0.281 dB. Six repeats
recorded at a higher preamp
sensitivity support a longer tail. Fit record `QR` at its
existing 4,450 Hz rate and crossfade into the measured
decay. The splice correlates above 0.9998 and keeps the
first 4,117 packed frames. The trial `0a2f55ea` adds
1,704 bytes and stores 1,296.6 ms ending at zero. Reserve
three separate 44.1 kHz captures to compare the change.
All three velocities still miss the tail limit on the
extended record. The largest tail error in each is
5.045–5.175 dB and occurs in the 1,050 ms block. A further
trial stores `QR` at 12.511 dB higher PCM amplitude
and compensates with layer level 69. The same three
strikes still exceed 5 dB of error in that block.

The preserved waveform reveals a timing error in this
comparison. Moving the playback alignment about 12.5 ms
earlier brings the waveforms into agreement through the
tail. If the initial alignment in `stock_replay.py` has
low correlation, search neighboring windows and require
correlations of at least 0.995 in both attack windows
before using a wider offset. Replay the independent three-
velocity holdout with the original QR record in `ea85a16c`.
All three strikes now pass, with a maximum tail error of
0.141 dB.

Re-score all 87 held-out strikes using the wider onset
search. The pad strikes pass 70 of 78 comparisons. All
26 pass at velocities 48 and 80. At velocity 112 eight
indices still exceed the tail limit. The bass request
passes three of nine comparisons. Every strike meets the
note and dominant-band limits.

Record 48 new dry strikes at higher preamp sensitivity
to fit the eight remaining pad decays. Trial `77b23d61`
extends `E3`, `IP`, `Ih`, `QO`, `QP`, `QQ` and `QT` at
their existing PCM rates using a phase-matched join.
Every replacement ends at zero and all 8,100 standard
factory selections compare exactly. Replaying the 26
previously held-out velocity-112 strikes raises the
passing count from 18 to 24. Indices 107 and 279 still
exceed the tail limit by 5.957 and 4.009 dB.

Fit `EW` from the full stereo decay, matching gain in
the shared band with the previous record. Extend `Ih`
to 1,505 ms at the existing rate. All six independent
strikes on these two indices pass at velocities 48, 80
and 112 in `d36e3792`. The largest note, tail and band
errors round up to 0.008, 0.258 and 0.318 dB.

Combine the eight indexed refits and both Rock01 refits
in `52193591`. To fit the 32 MiB window, reclaim 37,462
bytes from the ends of 18 one-shots. Each retained PCM
prefix is byte-identical and ends at a zero crossing.
The discarded samples are at most two PCM16 counts in
magnitude. The complete selection grid, program and
effect data, and loops compare exactly to `2aba229d`.
All nine affected Rock01 strikes in the original factory
archive also pass. Stop the remaining shortened-record
replays after `df94e490` restores the 18 original tails
byte for byte.

### Metal46 residual pad tails

Repeat 11 previously failing Metal46 pad targets using
250 ms gates. With reverb off one strike passes. With
all master effects bypassed five pass, five retain tail
errors and one exceeds the note limit. For percussion
pads 2, 6, 7 and 8, the firmware's worst block occurs
near the end of the packed PCM and falls below −125 dBFS
on the failing channel while the hardware is still above
−80 dBFS.

Record 24 indexed dry takes at higher preamp sensitivity,
three per source. All are usable at 44.1 kHz and 512
frames with no XRuns or dropped MIDI events. In `8c2c7670`
join measured decays to `LR`, `Gr`, `KB`, `JD` and `JS`
at their existing rates. The splice correlations are all
above 0.9965. The prefixes before the overlap compare
byte for byte. All five records end at zero, and the
8,100 standard selections compare exactly.

On the five fresh stock strikes of the affected pads,
the control passes zero and `8c2c7670` passes two.
Percussion pads 2 and 8 pass. Drum pad 12 and percussion
pads 6 and 7 still exceed the tail limit. A second trial
`646eca45` uses the measured source for `Ll` and `MB`
and extends `LR` and `JD` farther. The alignment uses
the band shared by the source and packed PCM. The four
joined records end at zero, with the same standard
selection grid as the first trial.

Record four independent stock strikes on the amended
pads. Drum pad 12 and percussion pads 7 and 10 pass on
`646eca45`, with maximum tail errors of 0.663, 0.391
and 0.678 dB respectively. The control passes zero of
four. The drum pad 11 recording still has measurable
right-channel energy in the block ending at 4,150 ms.
The original PCM in this trial ends near 3,910 ms.
Encode the longer hardware source, preserving stereo, at
14,400 Hz for 4,445 ms. The new `Ll` record in `282bd11c`
ends at a zero crossing and passes that strike with a
0.362 dB maximum tail error. At velocities 107, 112 and
127 with a 550 ms gate, all three independent stock
strikes also pass. The largest note, tail and band
errors round up to 0.149, 0.362 and 0.469 dB.

The complete 81-strike Metal46 replay on `282bd11c`
passes 71. Three strikes exceed the note RMS limit and
seven exceed the audible tail limit. All pass the
dominant-octave check. With effects bypassed, compare
the factory levels of drum pads 4 and 6 with neighboring
explicit property-40 settings. The matches at codes 67
and 47 differ by less than 0.003 dB RMS. The adjacent
settings differ by at least 0.36 dB.

Repeat drum pad 2 and percussion pad 1 at velocities 80
and 112, with both compressor and EQ bypassed, with
both compressor and reverb bypassed, and with all
effects bypassed. The three schedules pass two, two and
four of four strikes respectively. All twelve pass the
note and dominant-octave limits. For drum pad 2 with
reverb alone, the left channel is about 6.1 dB too loud
at 300–350 ms at both velocities. In the estimated
reverb return from 250–300 ms at velocity 112, dry
waveform subtraction yields about 5.6 dB of excess on
both channels. Its correlations with the hardware return
are 0.973 left and 0.960 right.

On the physical SR-18, repeat both pads in a reverb-only
schedule with the factory send and explicit sends of
32, 25, 23, 20 and 0. All 14 strikes are usable at
44.1 kHz and 512 frames. At 32 the whole-note comparison
to factory differs by less than 0.001 dB and the worst
audible block by less than 0.14 dB on both pads. At 25
the isolated reverb return drops by about 3.54 dB on
both pads in the 250–350 ms window. This confirms the
same physical send code of 32 on both pads.

Replay those exact property edits through the firmware.
Drum pad 2 has a tail error of about 6.1 dB with the
factory send and with an explicit send of 32. With
send zero, its largest audible block error is 0.768 dB.
Setting the physical pad levels explicitly to 99 and
82 and writing either value of property 50 while EQ
and compressor are disabled preserves the hardware
note RMS within 0.001 dB on both pads. The matching
firmware replay still exceeds the same drum pad decay
limit with either routing value.

Use the single early reflection from the send survey
on both target pads. Record each original factory
sound and sound 191, each with its measured send and
with send zero. All ten takes are usable at 44.1 kHz
and 512 frames. The first reflection is about 6 dB
too loud in both channels for the factory sound 97
on drum pad 2. With sound 191 substituted on the same
pad, the corresponding gain differences are under
0.35 dB. On the percussion pad, the original sound
agrees within 0.06 dB and the sound-191 substitution
within 0.30 dB. The isolated reflection puts the
excess in the path through sound 97 on that pad.

Cross both sounds over the drum and percussion pads
at tunings 0 and +2, with level 85 and centered pan.
All 16 takes are usable. With sound 97 the fitted
reflection exceeds the hardware by 5.90–6.02 dB
across both channels, pads and tunings. With sound
191 the corresponding differences are below 0.41 dB.
The 6 dB excess follows the sound in this test.
A separate trial scales the packed sound-97 PCM by
2.148 and compensates with multisample layer level
85. In the same drum-pad replay, both the dry and
reflection-enabled comparisons change by less than
0.002 dB in their maximum block error.

For an independent stock holdout, replay six strikes
on drum pad 2 and three on percussion pad 1. Use an
isolated ROM trial, `04719ac7`, with only the drum
pad's send changed from 32 to 21. Its largest drum
tail error falls from 6.175 to 4.782 dB, with the
strongest underrun in the right channel. All six
drum strikes still exceed the limit. The three
percussion results differ from the control by
less than 0.003 dB across all three metrics.

### Compressor ratio control on programs 03, 46 and 54

At 44.1 kHz and 512 frames, record 24 hardware strikes
with the factory compressor and 24 with property 24 set
to unity. Both runs keep factory EQ and bypass reverb.
All strikes are usable with zero XRuns and no dropped
MIDI events. Across the 15 drum pairs, including the
Rock01 pads 4 and 6, whole-note RMS differs by less than
0.001 dB and the worst audible 50 ms block differs by
less than 0.29 dB. Across the nine bass pairs, whole-note
RMS differs by less than 0.005 dB. At the lowest bass
level on programs 03 and 46, the first block after
release differs by 2.52 and 3.75 dB respectively.
That observation applies to the first release block
in these two pairs and calls for repeat takes.

### Rock01 remaining pad tails

Record the eight remaining target strikes first with
reverb off and then with all master effects bypassed.
One strike passes with reverb off and six pass with all
master effects off. Percussion pad 10 exceeds the tail
limit at both velocities even in the dry run.

Record 21 high-sensitivity dry strikes for seven
index/velocity combinations. All are usable at 44.1 kHz
and 512 frames. In `9a397b4a`, extend `IL`, `OQ` and `OR`
at their existing rates. Fit longer samples for `LT` and
`N2` at 12,100 Hz and 15,100 Hz to fit the ROM window.
The five edits add 748 bytes in total. They end at zero
and all 8,100 standard selections compare exactly. Keep
`Fv` and `Gg` while their new dry captures are investigated.
The first independent stock replay passes four of five
strikes. Drum pad 10 at velocity 112 still has a 1.148 dB
tail error near 2,750 ms. The other four tail errors are
at most 0.227 dB.

Apply a smooth 0.72 dB boost to the measured late part
of `LT`, beginning at 2,500 ms. In `99998f50`, all
three new stock strikes with a 450 ms gate pass at
velocities 48, 80 and 112. Their maximum tail error
is 0.851 dB. The control passes two of the three.

The raw index-205 capture has a repeatable low-frequency
pulse near 1,150 ms after the much louder first portion.
It appears at velocities 48, 80 and 112. On the
velocity-112 repeats, over 97% of coherent pulse energy
is below 45 Hz on each channel. Keep the existing
`Gg` PCM identical and add a 210 Hz one-shot pulse in
`90135bf0`. Only the index-205 layer selections change.
Its stock replay compares the shared sound with both
short and long decay settings. Five of nine fresh
strikes pass. All three short-decay strikes pass. On
Rock01, velocities 48 and 80 pass, and at velocity 112
the 750–800 ms portion of the preceding decay still
falls short. The pulse remains a diagnostic layer.

A separate trial, `89dfb37f`, splices the measured
stereo decay into a single 32,400 Hz record with a
zero endpoint at 1,235 ms. It also fits the two index-317
records at lower storage rates to recover ROM space.
On the same nine independent index-205 strikes, the
continuous decay reduces the largest tail error from
46.171 to 1.713 dB. All nine exceed the 0.5 dB note
limit with the lower storage rate. The three independent
index-317 strikes in program 23 pass the note and band
checks on both images and all three still miss the tail
limit. Keep the continuous decay as a local trial.

At the original storage rate of 38,800 Hz, preserve
the first 580 ms of `Gg` byte for byte and splice the
same longer stereo capture. For this isolated test,
temporarily shorten `M2`, which is unused by the
programs in the test schedule. In `25e7de9e`, all nine
note and dominant-octave comparisons pass again. Four
strikes also pass the tail check. For the other five,
the maximum tail errors lie between 1.47 and 13.81 dB.
The largest excess occurs on program 03 drum pad 5
at velocity 112, in the 1,150–1,200 ms block.

Repeat the dry index-205 strikes at higher preamp gain
with 250 ms and 550 ms gates. All fourteen strikes are
usable. Compare drum pad 6 with its factory decay and
explicit decay codes 30 and 0, and compare the factory
pad 5 of program 03. On both programs, code 0 retains
the long-decay waveform while the key is held. At
300–350 ms its left-channel RMS drops by about 31 dB
after the 250 ms gate and stays within 0.002 dB with
the 550 ms gate. Code 30 is about 33 dB quieter in the
same window with either gate. This gives a physical
reference to test the short decay separately from the
extended PCM.

Replay all fourteen dry strikes on the 38,800 Hz
extended trial. The analog captures use sensitivity 51
instead of 28. Normalize both aligned signals by
11.5 dB before applying the same −80 dBFS audibility
threshold. With the factory settings and explicit
Decay 30, all ten comparisons meet the tail limit.
They have maximum note and tail errors of 0.114
and 0.842 dB. With explicit Decay 0, both 550 ms
gates have a release block at 550–600 ms with about
16 dB too little audio in the firmware replay.
The corresponding note RMS errors are below 0.112 dB.

Repeat the 550 ms release test with the unedited
Release byte and with property 45 set to 0, 1, 2,
4, 8 and 12. All fourteen analog takes are usable.
After preamp normalization, all replay errors still
peak in the first 50 ms block after Note Off, ranging
from 15.554 to 17.525 dB. In the original two-gate
test, align the held and released waveforms on the
attack. The component shared with the held note
falls to a relative gain of about 0.08 in the first
4–8 ms after Note Off on both paths. The additional
hardware waveform from 11 ms onward correlates
above 0.996 on the left across both gate lengths
and both programs after a local delay fit.

Keep the pad fixed and substitute indices 191 and
97. In the 11–42 ms block after Note Off, the
index-205 release at sensitivity 51 measures
−69.5 to −71.6 dBFS left. The substitutes are at
least 9 dB quieter in this block. Two level-zero
controls contain no detectable strike and stay
below −86 dBFS. The extra release is strongest
on sound 205 in this comparison.

With only one early reflection enabled, compare the
205 pads on programs 03 and 54 at velocities 80 and
112. All twelve hardware takes are usable. For the
six pairs of sends with their zero-send controls,
the fitted gain differences from the firmware
replay are below 0.44 dB in both channels. The
reflection delay is 6,335 frames in both paths.

Pack the 38,800 Hz continuous `Gg` decay in
`3a9d2e45` with the full `M2` intact. Five lower
storage rates on programs 23, 48 and 78 provide
the additional bytes. The complete 8,100-target
routing grid is identical and the `Gg` PCM matches
the isolated native-rate trial byte for byte.
On nine independent strikes across those
three programs, the trial and control pass the
same four. All nine meet the note and band limits.
The largest change to any maximum tail error
is 0.389 dB, on a strike that exceeds the limit
in both images.

Replay factory sound 205 on program 03 drum pads 5
and 6 and Rock01 drum pad 6 at velocity 112 with a
450 ms gate. All twelve independent takes are usable.
The dry, EQ-only and reverb-only comparisons all
pass on `3a9d2e45`. With the stock effects together,
the respective maximum tail errors are 15.902,
1.683 and 1.466 dB. All twelve pass note RMS and
dominant-band checks.

With EQ and compressor on and reverb off, the same
three pads still miss the decay limit. Their maximum
errors are 16.356, 1.676 and 1.394 dB. With
compressor alone or compressor and reverb, all six
strikes pass. Reverb and EQ together miss once, on
program 03 drum pad 6, at 1.159 dB. Writing the
three factory enable flags explicitly reproduces
the stock failures.

A fresh 12-strike sweep with reverb bypassed keeps
EQ active and compares the factory compressor to
explicit unity-ratio settings.
The short pad on program 03 still has 16.010 dB
of tail error with the factory makeup and
14.081 dB with an explicit 8 dB makeup. The
comparisons at 0, 4 and 12 dB makeup pass the
1 dB tail limit on this pad. In the 1,150–1,200 ms
block, the firmware left channel is about −80 dBFS
at 8 dB makeup and about −82 dBFS at 0, 4 and
12 dB makeup. The corresponding hardware blocks
stay below −93 dBFS. Caching and recompiling the
native code produce identical 44.1 kHz stereo PCM
on the first stock-makeup strike, including this block.
A local build with 16-instruction native blocks
produces the same 290,107 PCM frames as the standard
96-instruction build on that strike.

Repeat the isolated comparison at sensitivity 54
and normalize both paths to sensitivity 28. On
program 03 drum pad 5, the 1,150–1,200 ms window
with EQ alone measures about −98 dBFS on the
hardware and −83.2/−81.9 dBFS left/right in the
emulator. Its excess is present below the normal
−80 dBFS comparison threshold. With makeup 8,
the firmware left channel crosses that threshold
at −79.9 dBFS. The hardware stays near −98 dBFS
and the firmware dry comparison is below −200 dBFS
in the same window.

Repeat the isolated band comparison at sensitivity
54 on pads 5 and 6. Reverb is off and compressor
makeup is fixed at 8 dB. Normalize the recordings
to sensitivity 28 before applying the comparison
threshold. On the short-decay pad, the low shelf
alone reproduces 16.330 dB of tail error. The flat
setting and each other individual band stay below
0.252 dB. On the long-decay pad, the low shelf alone
gives 2.793 dB of tail error. Each other band alone
stays below 0.580 dB. Fits to the early response
place the hardware and firmware shelf near 90.3 Hz,
with gains of about 9.95 and 9.75 dB respectively.

Trial `9b5ed62a` reduces incoherent high-frequency
energy in the quiet portion of `Gg`, retaining the
late low-frequency waveform. It increases the tail
error on program 03 drum pad 6 from 1.683 to
12.936 dB with stock effects. Keep the preceding
native-rate reconstruction.

Force the same stored record to silence after
410 ms while retaining its frame count. The
late EQ output disappears on the short-decay pad.
In two separate precision trials, keep the
38,800 Hz storage rate and fit the measured
tail at higher PCM gain, with a compensating
layer level of 52 or 64. On the same short-decay
pad, all four comparisons pass with both
layer levels. The 52 trial has a maximum tail
error of 0.389 dB and the 64 trial has a
maximum of 0.441 dB. Their shared capture
includes stock, dry, EQ-only and reverb-only
takes.

The combined rock trial `a5cecc20` uses
the level-52 fit for sound 205 and the updated
decays for 270 and 277. The packed effect and
program records and the 8,100 standard selections
compare exactly to the prior isolated rock trial.
On the 12-strike effect isolation set, all six dry
and EQ-only comparisons pass, as do all three
reverb-only comparisons and the short stock strike.
The two long stock strikes still exceed the tail
limit by reaching 1.551 dB on program 03 and
1.764 dB on program 54. Their respective EQ-only
tail errors are 0.406 and 0.179 dB.
An independent stock capture covers all 15 factory
pad assignments of 205 at velocities 48, 80 and 112.
All 45 strikes meet the note and dominant-band limits,
with maxima of 0.460 and 0.613 dB. Fourteen meet
the tail limit. The largest tail error is 17.906 dB.
Some failures are still in the 1,100–1,200 ms window
where the hardware is below −95 dBFS and the
firmware output rises above −80 dBFS with stock effects.
The control passes 23 of the same 45 strikes. The trial
gains three velocity-48 passes on pad 6 and loses twelve
passes on pad 5 across programs 09, 57, 59 and 61.
Keep the control record and layer level for sound 205
in the next combined stock image.

### Shared sounds in Rock02

The complete 81-strike factory comparison for program
55 on `282bd11c` passes 51. Retake drum pads 4,
6–10 at velocity 112, with a 450 ms gate, both
in stock mode and with the master effects bypassed.
All twelve captures are usable. On `3a9d2e45`,
the two pad assignments of sound 270 pass dry with
maximum tail errors of 0.103 and 0.077 dB. In stock
mode their respective tail errors are 30.155 and
22.505 dB. For sound 277 on pad 9, the tail error
is 2.703 dB dry and 52.265 dB stock. The extended
sound 368 on pad 10 passes with either effect state.

Record three new held, dry repeats at each standard
velocity for indices 270 and 277. All eighteen
takes are usable. Sound 270's last coherent blocks
above −80 dBFS occur before its existing PCM ends
at all three velocities. Sound 277 shows coherent
decay continuing below −80 dBFS past all three
packed endpoints. In `5da26080`, extend `Ia`,
`Ib` and `Ic` at the original 4,450 Hz rate to
2,188.1 ms, 2,223.1 ms and 2,239.3 ms. The splice
correlations exceed 0.99989 and the prefixes
before the overlaps are byte-identical. All three
PCM records end at zero and the 8,100 standard
selections compare exactly.

Reproduce all three replacements with a held dry
capture generated by `tools/sample_capture.py`.
The batch verifies the capture receipt, MIDI
schedule, sample bytes and stock routing.

```sh
python3 tools/pad_tail_batch.py BASELINE MANIFEST OUTPUT \
    277:48:2190 277:80:2225 277:112:2240
```

On the separate 450 ms Rock02 strike, the trial
reduces the stock tail error from 52.265 to 0.245 dB
and the dry error from 2.703 to 0.148 dB. All nine
new stock strikes on programs 54, 55 and 64 pass,
with a maximum note difference of 0.080 dB and
maximum tail difference of 0.558 dB. The separate
image `ab6dda4a` applies the three replacements to
`282bd11c`, with the previously checked storage
fit for `S306V112` providing room. The standard
selection grid is identical.

On the same nine strikes, the control passes the
six on programs 54 and 64 and misses all three on
program 55. Their stock tail errors are 52.232
to 57.229 dB. The trial brings all three below
0.238 dB.

Complete the four other factory assignments with
12 fresh stock strikes and repeat the storage-control
strike on program 48. On `ab6dda4a`, ten of the
twelve new sound-277 strikes pass. At velocity 112,
programs 70 and 74 still exceed the tail limit by
0.907 and 1.163 dB. Their largest errors are on
the right channel in the 2,200–2,250 ms block.
The program 48 strike also passes.

A separate four-strike retake covers programs 70
and 74 at velocity 112, once stock and once dry.
In `7bd58f2f`, shorten the reconstructed `Ic`
endpoint to about 2,220 ms at its original rate.
The program 74 stock tail error drops from 1.904
to 0.462 dB. The other three comparisons already
pass and keep their scores to the reported precision.

Trial `1ecf0d2a` also fits the long dry recordings
of sound 270 into `IL`, `IM` and `IN` at
4,450 Hz. Below −80 dBFS, all three recordings
retain a coherent tail beyond the PCM endpoints
on `282bd11c`. The three splice correlations
exceed 0.99996 and the packed endpoints are zero.
The trial preserves all 8,100 standard selections.
On the independent velocity-112 Rock02 takes,
both affected pads pass with their stock effects
and with the effects bypassed. The stock tail
errors fall from 30.155 and 22.505 dB to 0.093
and 0.086 dB. The same three PCM extensions
also fit on the isolated `282bd11c` line in
`71ca8dd6`, using the verified storage refit
for `S557V112` to recover the additional space.
The combined image changes the six tail records
and the two storage refits. All packed program
headers, pad bytes, effect bytes and 8,100
standard selections compare exactly to `282bd11c`.
The separate 12-strike stock holdout for both pads
in Rock01 and Rock02 passes on `1ecf0d2a`. Its
largest note, tail and band errors are 0.084,
0.346 and 0.061 dB respectively.
A new stock holdout on the combined `2c934df7`
image covers the seven other program-pad assignments
of sound 270 at velocities 48, 80 and 112. Twenty
of those 21 comparisons pass. Program 74 drum pad 8
at velocity 112 reaches 1.535 dB in the left channel
at 1,050–1,100 ms. Its note and dominant-band
errors are 0.039 and 0.004 dB. The same capture
repeats the two sound 277 strikes on programs 70
and 74 with a 600 ms gate. Their stock tail errors
are 0.253 and 0.386 dB.
The corresponding control passes 15 of these 23
strikes. The updated records add seven passes.

Another retake tests sound 270 on program 74 with
450 and 600 ms gates. The stock tail error remains
about 1.61 dB. The dry, EQ-only and reverb-only
errors all stay below 0.168 dB. The corresponding
600 ms control on program 70 passes in all four states.

On drum pad 11 of programs 55 and 64, collect 16
strikes in stock, dry, EQ-only and EQ-plus-compressor
states. The control passes 11. All five failures occur
with EQ on in program 55. The dry attacks there have
less energy in the 12–15 kHz band, which carries about
40–45% of the attack power after the program's EQ.
In `730e6fef`, apply a small response correction to
the head of the 33,000 Hz `Ld` PCM. Fade the correction
from 130 to 240 ms. The record after frame 7,920 is
byte-identical. The same 16 strikes now pass, with
maxima of 0.052 dB for note, 0.455 dB for tail and
0.162 dB for the dominant band.
The cross-kit session records 39 new stock strikes
of the shared `Ld` on 13 further factory pads at the
three standard velocities. It also repeats the
unfinished velocity-50 strike of sound 277 in program
55 with a 5 s window. All 40 takes are usable, with
zero XRuns and no dropped MIDI events. The comparison
image combines the `Ld` head and the measured tom
ranges with the control record for sound 205.

On `9fd06ba0`, 34 of 39 `Ld` stock strikes pass.
The right-channel tails of programs 59 and 67 at
velocity 112 reach 1.694 and 1.719 dB. All three
strikes of program 00 miss the note limit by reaching
about 9.73 dB. Replaying the same hardware captures
with program 10 selected before the recorded schedule
reduces those note errors to at most 0.174 dB. Two
strikes pass and the velocity-112 tail reaches 1.368 dB.
The added program change is a diagnostic for the
startup effect state. On program 55, the longer retake
at velocity 50 of sound 277 passes with a 0.182 dB
tail error.

A second hardware session selects program 10 before
program 00. With the same transitions in the firmware
replay, all three stock note errors stay below 0.176 dB.
At velocity 112 the stock tail remains at 1.267 dB and
the dry tail is 0.211 dB. Program 59's stock retake
passes at 0.952 dB in the tail. Program 67 reaches
1.437 dB with stock effects and stays below 0.612 dB
with dry, EQ-only or reverb-only settings. The two
stock velocity-127 retakes of sound 277 on program
55 pass at 0.343 and 0.327 dB in the tail.

### Drum and percussion velocity coverage beyond the three anchors

Run `tools/program_coverage.py PLAN --zero-crossings --all-velocities`
to enumerate velocities 1–127 for each drum and percussion pad
and for the three bass notes in the stock grid. `25f3501f`
has 252,778 packed selections and 90,122 missing layers across
342,900 targets. The gaps are 62,124 drum, 22,940 percussion
and 5,058 bass targets. Rock01 has 1,488 gaps and Metal46 has
744. Of the 557 drum and percussion indices assigned to factory
pads, 224 have only the three anchor velocities. These are
ROM routing counts. Their audio acceptance uses independent
hardware takes.

#### Tom sounds 270 and 277 across MIDI velocities 1–127

Sweep both indices dry at 44.1 kHz and 512 frames.
All 254 strikes have a measurable attack, with no
clipping, XRuns or dropped MIDI events. The 200 ms
gate targets the attack and the first part of the decay.
The depth-8 pitch model brings all 66 strikes in
43–50, 77–84 and 111–127 into agreement with their
independent references at 48, 80 and 112. Both 60 ms
windows correlate above 0.99985. After the preamp
gain measured at the anchors and velocity scaling,
each gain error
is below 0.005 dB.

In `8a112e3c`, set these three velocity ranges and
apply the depth-8 pitch control. Offset the pitch
setting of each layer so its original anchor tuning
stays exact. The full image differs only in the
six affected layer slots, adds 540 selections across
18 factory pads, and preserves the 8,100 anchor
selections and all PCM. Of the 24 new stock strikes
on programs 54 and 55, 23 have complete tails in the
first capture. Twenty-two pass. The only measured
failure is program 55 drum pad 9 at velocity 127.
Its right-channel tail error is 1.399 dB at
2,600–2,650 ms. The note and dominant-band errors
are below 0.004 dB on that strike.

For the gaps between those ranges, compare strikes
on either side of each predicted depth-15 start change.
After applying the pitch model and allowing a wider
alignment, both windows correlate above 0.996 at all
13 tested changes on sound 270, and at 11 of 13 on
sound 277. The larger steps are consistent with a
storage rate near 22 kHz. The two quietest changes
on sound 277 remain unresolved in this sweep. Long
dry retakes at velocity 127 provide material to fit
the source before the firmware's start offset.
The long session records 30 usable dry strikes at
velocities 8, 43, 77, 112 and 127. Compare the dense
sweep against the averaged 127 strikes with a shared
alignment across two windows. Both windows exceed
0.99 correlation for 125 of 127 strikes of sound 270
and 123 of 127 of sound 277. The inferred effective
rates at 127 are 22,990 and 23,039 Hz. The p95 start
residual is below 24 frames for both fits. The compact
replay fixture uses one 23,000 Hz record per sound
with start depth 15 and pitch depth 8.
Its first firmware replay (`a96695bf`) covers fourteen
dry strikes from the two sessions. Both aligned windows
correlate above 0.998 on thirteen strikes. Sound 270
at velocity 8 gives 0.855 and 0.972. The note gain
is about 5.2 dB high for both sounds. Use the prior
mono calibration in the next replay to check the levels
and tails on the same strikes.
The calibrated fixture `e4947475` passes eleven of
the fourteen strikes. All fourteen meet the note and
dominant-band limits. The remaining tail errors are
1.346 and 1.296 dB at velocities 8 and 17 of sound
270, and 2.848 dB at velocity 68 of sound 277.
The fixture uses a temporary placeholder for `M2`
to fit the two larger tom records. `M2` is unused
by the replay. A complete ROM still needs the space
for all three records.

Screen paired PCM records at a common 22,050 Hz
analysis rate in two windows, allowing pitch and start
alignment. Both pairs `J8`/`J9` and `J9`/`JA` of sound
291 correlate above 0.9988 in both windows. All three
pairs from `J5`, `J6` and `J7` of sound 290 correlate
above 0.9978. These are candidates for reconstructing
shared source recordings. Keep the release and routing
measurements separate from this PCM screen.

Sweep sounds 290 and 291 dry with the same gate,
sample rate and JACK period. All 254 takes are usable,
with zero XRuns and no dropped MIDI events. Compare
each strike to the earlier held velocity-112 take
of its sound. Two aligned windows exceed 0.995 at
126 of 127 velocities for each sound with pitch depths
10 and 5 respectively. The best alternative depth
accounts for at most 64 velocities for either sound.
Sound 290 has no measurable start steps. Its fitted
start offsets stay within a p95 residual of 30 frames
after removing one common delay. Sound 291 shows
large start steps near the predicted depth-25
boundaries. The held velocity-127 reference confirms
the depth-25 model in both windows at 122 of 127
velocities. The effective rate at velocity 127 is
45,423 Hz, with a p95 start residual of 31 frames.
Build one 45,420 Hz stereo record for sound 291 with
start depth 25 and pitch depth 5, using three held
velocity-127 repeats. In fixture `12778a43`, six of
seven dry strikes meet all limits. Both comparison
windows correlate above 0.996 on every strike. The
remaining 1.222 dB tail error on velocity 17 begins
after the 200 ms Note Off. The fixture uses temporary
placeholders for `Le` and `M2`, which this schedule
does not select. A complete bank still needs those
records and room for the native-rate source.

In `fe6a09dc`, retain `J7` byte for byte, select it
at all velocities for sound 290 and compensate for
the depth-10 pitch at velocity 112. Retire `J5` and
`J6`. Use the calibrated single records and start
controls for sounds 270 and 277. This fits both
sources into the complete 32 MiB image, retains
`M2`, and leaves 34,940 bytes after the last record.
All other PCM records, factory program and effect
records are identical to `9fd06ba0`. The 8,100
standard targets preserve their pad, sound and
mapping status. Across the full velocity grid the
image adds 2,064 mapped selections across 21 pads.
All 127 nonzero velocities select PCM for each of
the three sounds.
Replay the 23 usable stock strikes from programs 54
and 55 through the complete image. All 23 pass, with
maxima of 0.382 dB for note, 0.835 dB for tail and
0.382 dB for the dominant band. The formerly failing
velocity-127 strike on program 55 drum pad 9 falls
from 1.399 to 0.503 dB in the tail.

Measure the gain from preamp sensitivity 28 to 54
using archived and fresh dry takes with the same
controls. Nineteen paired comparisons across sounds
270, 277, 290 and 291 give 12.621–12.634 dB in
the first 60 ms. Use 12.625 dB in `c4a22d02`
for the two new PCM records. The other changes
and the ROM space match `fe6a09dc`.
All 23 stock strikes in the Rock01 and Rock02 range
holdout still pass. With the measured gain, the worst
note and dominant-band errors fall below 0.021 and
0.022 dB. The worst tail error is 0.512 dB.

On the same 14 dry strikes of sounds 270 and 277,
`c4a22d02` passes eleven. All note and band errors
meet their limits. The two tail failures at velocity
17 of 270 and velocity 68 of 277 start in the first
block after the 200 ms gate. On sound 290 the five
held dry strikes at velocities 8, 48, 80, 112 and 127
pass, with a largest tail error of 0.368 dB. The two
200 ms strikes of 290 meet the note and band limits.
Their tail errors are 4.352 and 13.789 dB in the first
block after Note Off. The waveform remains correlated
above 0.998 in the interval from 10 to 5 ms before
Note Off. The firmware begins to attenuate earlier
on these two strikes. Short and
sustained paired takes can isolate the release timing.
Collect three short and held pairs at velocities 17
and 68 for each of 270, 277 and 290. The two measurable
pairs at velocity 17 and all three at 68 for sound 270
have release crossing errors below 0.250 ms. All six
pairs for 277 have errors below 0.205 ms. On the
complete image with `J7`, the three confirmed sound
290 pairs at velocity 68 release 5.0–5.9 ms early.

At velocity 127, slow the dry waveform of sound 290
by 50 cents and align it to the dry waveform of 291.
Both windows correlate above 0.997 and 291 is about
5.2 dB louder. The firmware level-89 value is
5.196 dB below level 99. A shared-source fixture
uses the native `JA` record for both sounds, preserves
their separate pitch and start controls, and stores
the level difference in the layer for sound 290.
On `ee79b061`, all seven tested dry strikes of sound
290 pass. The largest note, tail and dominant-band
errors are 0.017, 0.593 and 0.013 dB. This includes
the two short-gate velocities that missed the tail
limit with `J7`.

The complete `c4a22d02` image with `J7` fails the tail
limit on all 18 independent stock strikes of sound
290 across programs 14, 19 and 50. Note errors reach
1.567 dB. On program 14 at velocity 17, the hardware
right channel still reaches −66.4 dBFS at 2.0 s,
while the firmware output is below −190 dBFS. All
three program records currently have pad 9 decay set
to 0. The shared native source still needs the same
stock check, and a separate dry gate probe tests the
factory decay behavior.

On the hardware, compare 150 and 2,100 ms gates at
velocity 112 on drum pad 9 of programs 14, 19, 20
and 50 with factory effects bypassed. Every short note
sustains through the longer note's decay. The largest
tail difference between the two hardware gates is
0.164 dB. In `5c3351a3`, set those four pads to decay
99 on the shared native fixture. All other bytes and
all 8,100 standard mappings stay identical to
`ee79b061`. The same complete stock MIDI schedule
tests this volume envelope at the three sound-290
pads.

The native source with the old decay fails the tail
limit on all eighteen sound-290 strikes. With the
measured decay, ten pass. All eighteen meet the note
and dominant-band limits, with maxima of 0.028 and
0.047 dB. The worst remaining tail error is 14.880 dB.
On program 20, one of seven new stock strikes of
sound 291 passes with the same source and measured
decay. All seven meet the note and band limits.

Check the late stereo signal across three independent
held velocity-127 takes of 291. In the 2,250–2,275 ms
block the minimum pairwise correlations are 0.620 and
0.850. The following block is uncorrelated at that
level. In `4f250558`, keep the common source through
2,275 ms and taper the last 4 ms to zero. This saves
28,988 PCM bytes. On the same seven program-20
strikes, three pass. The largest tail error drops from
11.182 to 2.262 dB.
On the eighteen sound-290 stock strikes, the trimmed
fixture passes fourteen. Four tails remain above
1 dB, at velocities 63 on programs 14 and 19, and 89
and 127 on program 50. The worst error is 6.042 dB.

Retake velocity 112 on programs 14, 19, 20 and 50
in stock, dry, EQ-only and reverb-only states. The
four dry tails stay within 0.155 dB. The four
reverb-only tails stay within 0.436 dB. Programs 14,
19 and 20 exceed the tail limit with EQ-only and
with stock effects. The note and band scores meet
their limits in all sixteen comparisons.

### Additional shared drum sources

Record 48 dry strikes of 272, 273, 295 and 296 across
twelve velocities at 44.1 kHz. In the paired waveforms
for 272 and 273, the first two windows are above 0.9999
without tuning across the eight observed velocities
through 95. The three observed upper strikes at 111,
112 and 127 need 20 or 30 cents of pitch correction
and about 4.71 dB of gain compensation. The 295 and
296 pairs at 111, 112 and 127 correlate above 0.9997
with the same pitch and a 1.808 dB gain difference.
Earlier starts still need to be fitted at lower
velocities before sharing the source throughout
the velocity range.

The dense hardware sweep of 272 and 273 yields 254
usable strikes at 44.1 kHz and 512 frames with zero
XRuns and dropped MIDI. In both windows, the voices
match directly through velocity 100 and switch at 101
to the common upper waveform with distinct gains and
tunings. The three lowest cross-voice comparisons are
inconclusive. The lower source matches a depth-5 start
model in 198 of 200 comparisons against a held take.
The effective fitted rate is 22,166 Hz and the p95
start residual is below 28 frames. On the upper layer,
sound 272 is 20 cents higher through velocity 126 and
30 cents higher at 127. Sound 273 is 4.713 dB louder.

In `bdbe6d4f`, fit the shared lower sample at 22,170 Hz
from four held velocity-95 takes. Assign it through
velocity 100 with the measured start depth 5. Above
100, use the same upper sample at levels 78 and 91,
which differ by 4.7129 dB in the firmware table.
Keep the measured upper tuning separate for each
sound. The two records replace four and save 39,122
PCM bytes. The factory program records are unchanged.

The complete `8792e3ae` trial combines these shared
mono records with the coherent native stereo record
for 290 and 291. It retains the full `Le` and `M2`
records. The four measured factory decay bytes carry
over. Refit ten other samples so the complete bank
fits in 32 MiB with 9,638 bytes after the last record.
The decode checks zero endpoints on all 1,172 PCM
planes and the crossing direction on all 79 loop
planes. Each of 270, 272, 273, 277, 290 and 291
has a packed selection at every nonzero velocity.
The ten rate changes have their own independent
stock comparison because they affect 208 selections
at the three standard velocities.

Compare 28 new factory strikes of the ten refits with
their original-rate counterparts, using the same
capture hash, MIDI schedule and score in each pair.
Fifteen pass at both rates and twelve miss the tail
limit at both rates. Program 63 drum pad 6 at velocity
80 passes at the original rate. Its note, dominant-band
and tail errors go from 0.429, 0.879 and 0.511 dB to
0.877, 1.803 and 1.112 dB with the 32,750 Hz version
of `S203V080`. The rate reduction stays provisional
pending a ROM budget that preserves this pad.

Program 20's seven-strike full-bank replay and
the smaller trimmed-source fixture produce identical
WAV bytes. Record another 27 stock strikes around
the start steps and the velocity-101 switch for
272 and 273. All 27 meet the note and dominant-band
limits in `8792e3ae`, with maxima of 0.047 and
0.016 dB. Eleven also meet the tail limit. The excess
is on both program-48 pads. Sound 273 on program 60
passes at all nine tested velocities.

The lower source loses repeatable phase after about
975 ms in four held takes. The upper source loses
repeatable phase after about 925–950 ms. In trial
`0049f4bc`, keep the packed records through shared
zero frames near 987 and 930 ms respectively. The
two retained PCM prefixes are byte-identical and
save another 11,418 bytes. All 27 independent stock
strikes keep their previous result. The same 11 pass
all three limits and the same 16 miss the tail limit.
The worst tail windows on the program-48 pads often
concentrate their residual below 70 Hz. A separate
15-strike recording covers stock, reverb alone, EQ
alone, compressor alone and dry at velocity 51 on
program 48 pads 7 and 8 and program 60 pad 7. It uses
a 635 ms gate and has zero XRuns or dropped MIDI.
The trimmed ROM passes 13 of those 15 takes. Both
misses are the stock settings of program 48, with
tail errors of 14.232 and 12.757 dB. The single-effect
and dry tail errors on those pads are at most 0.191 dB.
All 15 pass note and dominant-band limits.

Trial `8398b5db` retains the first 360 ms of both PCM
records byte for byte. It then fades in suppression
of the late component below 55 Hz by 540 ms, with a
cosine transition from 55 to 105 Hz. The record lengths
and factory controls stay identical. The same 15 takes
all pass with this change. Program 48's stock tail
errors fall to 0.160 and 0.114 dB. The same edit fits
with the 295–296 source and Decay trial in `f73a5af7`.
On the full 27-strike holdout, 15 additional takes pass,
for 26 total. All nine program-60 takes still pass and
17 of 18 program-48 takes now pass. The remaining miss
is drum pad 7 at velocity 127, with 1.522 dB tail error
at 700–750 ms. That block also contains a residual in
the 1–5 kHz range.
The effect-pair session records 20 usable takes with
zero XRuns and dropped MIDI. It covers each pair of
effects and two stock controls on program 48 pads 7
and 8 and drum pad 6 in programs 63 and 70.
With the unfiltered source, the program-48 pad 7 tail
miss persists at 15.176 dB with EQ and compressor enabled
and reverb bypassed. Both pairs that retain reverb on
that pad pass. On programs 63 and 70, note and band
errors with reverb and compressor active are at most
0.209 dB and 0.208 dB. The conditions that include EQ
exceed the note and band limits. This comparison uses
the 32,750 Hz `S203V080` record.

Record ten additional held strikes of sound 291
at OCTA-CAPTURE sensitivity 62 to improve late-tail
signal to noise. The two input peaks remain below
−3.25 dBFS. The measured gain relative to sensitivity
54 is 3.863 dB. The median correlation after 2,275 ms
remains near zero, which confirms the existing end.
In `24ce1636`, replace only the late part of `JA`
with the average of these phase-aligned recordings.
The prefix through frame 84,934 stays byte-identical.
The independent twelve-strike session on programs 14
and 20 covers the full EQ, a flat EQ and each band in
isolation. The original record passes eight strikes.
The lower-noise record passes ten. On program 14 the
full EQ tail error falls from 1.354 to 0.680 dB and
the isolated low band falls from 1.390 to 0.706 dB.
On program 20 those two settings still exceed the
1 dB tail limit at 1.760 and 1.740 dB. Both versions
pass the note and dominant-band limits on all twelve
strikes. These comparisons isolate the EQ settings.

For sounds 295 and 296, a second dense dry sweep
contains 253 usable strikes. Velocity 1 of 296 has
no detectable attack in that capture. In both
windows, all 126 measurable 296 strikes match the
held 127 reference with a start depth of 12. The
fitted rate is 22,162 Hz. The 48 matching strikes
of 295 span velocities 80–127, with no start step
and about 1.808 dB more gain. The lower waveform
of 295 matches its own reference in both comparison
windows through velocity 79. Six new held velocity-79
recordings at sensitivity 62 peak near −10.9 dBFS.
The 25 ms block at 1,600 ms is still coherent at
0.996. By 1,775 ms the median repeat correlation is
near zero. The current lower record stays in the ROM
while the longer capture is evaluated for a new fit.

Six additional dry strikes of 296 at velocity 127
use sensitivity 62. Both input peaks remain near
−7.87 dBFS. The 25 ms block from 2,050 ms has median
repeat coherence of 0.980 at about −83.7 dBFS. The
next block has coherence near zero at −100.3 dBFS.
Fit the coherent portion at 22,162 Hz and retain
45,892 mono frames with exact zero endpoints.

Full ROM trial `7ec9cd50` retains the existing lower
sample for 295 through velocity 79 and shares the
new record between 295 at 80–127 and 296 at 1–127.
Sound 295 uses level 99 and no velocity start step.
Sound 296 uses level 98 and a velocity start depth
of 12. The firmware table separates the levels by
1.803 dB. To fit the full bank, remove 2,374 bytes
of exact terminal zeros from the non-looped `HY`
and `LW` records. Every retained PCM16 word in those
records is identical. This shortens their silent
voice occupancy, so the change is a ROM sizing trial.
The 32 MiB image leaves 544 bytes after the last
record. Decode all 971 records, check all 1,169 PCM
plane endpoints and match the crossing direction on
all 79 loop planes. All 8,100 standard factory targets
retain their instrument assignments.

At velocity 112, compare 150 ms and 1,800 ms Note
Off on drum pads 7 and 8 of programs 06, 08 and 37.
The hardware records 12 usable takes with EQ,
compressor and reverb bypassed, zero XRuns and zero
dropped MIDI. All six pairs agree within 0.001 dB
note RMS, 0.002 dB in the dominant band and 0.152 dB
in the tail. Their stored Decay is zero. Trial
`7955ba2f` sets these six pads to 99. Binary comparison
isolates the change to the six Decay bytes. The gate
replay of `7955ba2f` passes all twelve takes, with at
most 0.016 dB note, 0.015 dB dominant-band and 0.259 dB
tail error. The stock comparison uses separate receipts.
The stock session records 36 usable takes from all
nine pads using these sounds, at velocities 40, 79, 80
and 112, with three note lengths. It has zero XRuns
and zero dropped MIDI at 44,100 Hz and 512 frames.
The Decay trial and its source-only control keep the
same 12 passes. The Decay trial adds 12 passes at the
upper layer of 295. Twelve lower-layer strikes at
velocities 40 and 79 still miss the tail limit, on both
drum pads in programs 06, 08 and 37. Program 05 passes
all eight takes on 296. On the 12 bypassed gate takes,
the Decay trial improves eleven failures to passes.

On three affected lower-layer pads, record six stock
strikes, six with all effects bypassed, and six with
effects bypassed and Decay explicitly set to 99. Each
setting uses 150 and 1,800 ms gates at velocity 79.
All 18 takes are usable, with zero XRuns and dropped MIDI.
All nine hardware gate pairs pass. The tail of the
factory and explicit-99 dry takes agrees to within
0.299 dB at the same gate.

In `023ce0bc`, fit the six held lower-layer strikes
on the existing 4,450 Hz grid. Preserve the exact first
720 ms of `JF` and blend to the measured tail through
1,030 ms. The fitted and existing attack correlation
after alignment is 0.99995. The record retains 7,856
frames through about 1,765 ms, with zero endpoints.
Pack the multisample bodies in 51,856 bytes, recovering
2,534 bytes. Each placement preserves every live slot,
the zero first byte of each inactive sample name, and
the complete trailer. Independently decode and compare
all active slots, program records and 8,100 standard
selections. `JF` is the only PCM change and the full
ROM has 1,884 unused bytes after the last record.
An isolated 22,162 Hz comparison fixture `ba1303f4`
retains 39,012 frames. Its three temporary placeholders
are outside the factory kit grid.

The compact trial passes all 18 lower-layer mode takes
with the original firmware. The largest note error is
0.112 dB, the largest dominant-band error is 0.024 dB,
and the largest tail error is 0.570 dB, rounded up.
This covers stock and both dry Decay settings, each
with the 150 and 1,800 ms gates.
The control with the previous lower-layer PCM misses
the tail limit on all 18 takes, reaching 40.453 dB.
The higher-rate fixture also passes all 18, with a
maximum tail error of 0.528 dB. It retains slightly
closer note levels in this comparison.

The independent 36-strike stock test now passes on all
five programs. All twelve lower-layer tail misses from
`7955ba2f` pass with the extended lower source. The other
24 strikes retain their passes, including all eight for
sound 296 on program 05.

#### Stereo source for indices 203 and 204

After the factory rate comparison flags `S203V080`,
record both indices dry at velocities 80 and 112 with
3,500 ms holds. The four pilot takes at sensitivity 28
and sixteen held takes at sensitivity 59 all pass the
capture checks at 44,100 Hz and 512 frames. The high-gain
recordings peak at −5.17 dBFS across both channels. The
measured gain relative to sensitivity 28 is 15.048 dB.
Left and right have correlation near −0.065 in the first
200 ms. Across 203 and 204, the attack correlations are
above 0.9994 after alignment, with gain differences below
0.001 dB at both velocities. Both channels of the 203
velocity-112 take remain coherent through the 2,400–2,450
ms block across four repeats. Keep the stereo decay in
the source fit.

With input energy below 45 Hz attenuated for the coherence
calculation, the repeat correlation on 203 at velocity 112
is 0.805 at 2,550–2,575 ms and 0.660 at 2,600–2,625 ms.
The 2,600 ms block is about −80.1 dBFS at sensitivity 59.
Capture a separate dense dry sweep of 203 and 204. All
254 strikes are usable at 44,100 Hz and 512 frames, with
zero XRuns and dropped MIDI.

Measure the residual of the firmware's linear interpolation
fit in two windows per index at velocity 112. The narrow
minimum is at 32,097 Hz, with mean normalized residual
0.0968, compared with 0.1655 at 32,000 Hz and 0.1623 at
32,200 Hz. Fit the source phase as well as the PCM on this
grid. The full-bank trial `806ca5ce` changes only the
shared `S203V080` record and retains 81,684 stereo frames,
about 2,545 ms. It leaves 1,316 bytes after the last record.
A separate tail fixture `7ecbfed4` retains 94,522 stereo
frames, about 2,945 ms, and uses three temporary
placeholders outside the factory kit grid. Both PCM planes
start and end at zero. Replay the stock and effect-pair
receipts to compare the two lengths with the existing bank.

Screen the fitted PCM using the decoded interpolation step
and independent repeats of 203 at velocity 80 and 204 at
velocities 80 and 112. The two new PCM lengths give the
same results within 0.001 dB in this dry model. Compared
with the preceding 32,750 Hz record, the worst tail error
drops from 1.46 to 0.114 dB, rounded up. The two new lengths are still
under input and effect replay with the original firmware.

In the recorded effect-pair replay on programs 63 and 70,
the compact and long PCM fits give the same band and tail
errors. With the stock controls, the compact fit reduces
the dominant-band errors from about 1.8 dB to 0.67 dB.
Both programs retain about 0.63 dB of note error and
1.12–1.13 dB of tail error. The two modes with EQ off
also have lower playback levels than hardware. Make a
linked +0.6 dB level trial in `271bdcff` using program 63
as calibration. This changes only the two PCM planes of
`S203V080`. A separate 32-strike session covers its seven
factory assignments and the related sound on program 11
at multiple velocities and with effects bypassed. All
32 captures are usable with zero XRuns and dropped MIDI.
The level trial passes all 20 effect-pair takes. The ten
takes on programs 63 and 70 now pass, and the ten on
program 48 retain their passes. Across 63 and 70 the
largest note, dominant-band and tail errors are 0.032,
0.1421 and 0.536 dB, rounded up. The independent
32-strike replay passes 29 takes with the level trial and
two with the unadjusted bank on the same MIDI schedule.
Two program-11 stock tails still fail. That kit uses the
separate source for sound 209. The third miss is the
velocity-80 dry strike on program 45.

Full ROM `ca78cef0` combines the compact `S203V080`
and `JF` trials. Both records match their separate
trial byte for byte. Every other PCM record matches
`f73a5af7`. The image leaves 2,656 bytes after the last
record. It retains all 8,100 standard selections and
passes the zero and phase checks on all 1,169 PCM
planes and 79 loop crossings.

#### Testing shared tails before merging source records

Screen long one-shots in the packed bank for related waveforms.
Compare the proposed pairs with newly recorded held dry strikes
at velocities 48, 80, 112 and 127. The two sessions have 56
usable strikes at 44,100 Hz and 512 frames with zero XRuns or
dropped MIDI. The 203 and 209 pair shares the late decay, but
differs in the first 30 ms. The 333 and 334 pair likewise has
distinct first 30 ms waveforms. Keep the source attacks separate.

Sound 389 matches the velocity-127 reference at all four measured
velocities. The 55–230 ms correlations are at least 0.99925 and
the gain agrees with the velocity ratio within 0.005 dB. Its
stereo side is only 3.9 dB below the mid signal in a block near
1,900 ms, where repeat correlation is 0.893. Keep both channels.
This decay extends past the existing longest 1.84 s record.

The short alignment initially separates the 48 and 80 strikes
of sound 392. With the larger start search, the same decay
matches at an offset of 2,864 capture frames in two windows,
with a minimum correlation of 0.99953. Across the separate dense
sweep, 99 of the first 100 velocities match this lower source
above 0.988. All 27 strikes from 101 through 127 match a separate
upper source. Both groups fit a velocity-to-start depth of 20.
The effective fitted rates are 32,063 and 32,501 Hz, with p95
residuals of 43.5 and 5.4 capture frames. Velocity 1 remains below
the match threshold. Record a longer reference at velocity 100
to include the earliest accessible portion of the lower source.
Four held takes at each of velocities 100 and 127 are all usable.
In the 50 ms block from 5,400 ms, correlations between two means
of independent repeats are 0.55 for the lower layer and 0.87 for
the upper layer, averaged across channels. The upper layer is
still near −70.7 dBFS at sensitivity 75 in that block. These
captures extend beyond the existing source records.

The inverse interpolation residual has a narrow minimum at
32,004–32,005 Hz for both held sources. The two header values
produce the same firmware phase step. At 32,004 Hz the
normalized residual is 0.0674 for the lower source and 0.0597
for the upper source, using separate short fit windows.
Six pairs at sensitivities 28 and 75 give 22.633 dB of preamp
gain with less than 0.003 dB variation.

The isolated ROM `87dea7f4` fits the two source phases and PCM
at 32,004 Hz, with 178,800 and 188,644 mono frames. Use start
depth 20 and assign velocities 1–100 and 101–127 respectively.
The lower record includes 347 zero frames before the first
frame addressed at velocity 100. Each source starts and ends
at zero. Increase PCM precision and compensate at layer level
48 using the firmware gain table. Keeping the measured lengths
adds 263,404 bytes to the PCM records. The fixture substitutes
16 records outside the factory grid to make room. All 8,100
standard instrument assignments retain their IDs.

In the dry interpolation model, compare six independent held
strikes at velocities 48, 80 and 112. The new sources have at
most 0.048 dB note error, 0.082 dB dominant-band error and
0.345 dB tail error. The preceding records reach 80.232 dB of
tail error in those comparisons. A separate 16-strike session
on program 34 drum pad 11 covers both sides of the velocity
switch, with the factory effects enabled and bypassed. All
takes are usable at 44,100 Hz and 512 frames with zero XRuns
and dropped MIDI. Both stock gate pairs and the dry 112 pair
pass the hardware-to-hardware comparison. The dry velocity-80
pair differs in its first 50 ms, before either Note Off.
Trial `8392bb71` changes only the Decay byte on that pad
to 99. It passes all eight independent stock takes and
seven of eight bypassed takes under firmware 1.02. The
remaining bypassed failure is the short velocity-80 strike.
It differs in the same first window as the hardware gate
comparison. The stock tail error is at most 0.717 dB.
With that Decay byte at 0, the same two-source fixture
passes none of the 16 takes on the same MIDI schedule.

Trial `77910a1b` shares a single stereo source across the three
standard velocities of 389. Combine eight held takes at their
measured relative gains. Keep the previous attack with a linked
gain increase for PCM precision and compensate with layer level
60 using the firmware's level table. Blend to the new stereo
decay between 950 and 1,180 ms. The fit retains 51,668 frames at
18,400 Hz, about 2.81 s, and both endpoints are zero. The full
bank has 2,720 bytes free. Only `Lz` and `M0` change and all
8,100 standard instrument assignments are retained.

Average four strikes per velocity from 1 through 15 at
sensitivity 95 with dry pad level 99. At velocity 1, three
windows have correlations of 0.985, 0.971 and 0.978 against
velocity 15 after alignment. The gain is within 0.182 dB of
the velocity ratio. For 2–15 the minimum window correlation is
0.994. For 16–127, every dense strike matches the velocity-127
reference above 0.988 in one of the two window placements.

The full-bank plan `6e03fd27` maps velocities 1–127 to the
same stereo sound, adding 1,240 selections across its ten
factory assignments. The packed PCM bytes and the 8,100
standard selections match `77910a1b`. The first stock capture
had one XRun. Its repeat yields all 30 planned independent
strikes with zero XRuns and dropped MIDI. Bank `fb597299`
combines the expanded 389 range with the calibrated 203/204
source level and retains 2,720 bytes after the last record.
The stereo tail trial passes four of the 30 stock takes.
Programs 50, 52 and 87 share EQ/compressor selector 3 and
have roughly 10 dB of attack-band error across velocities.
Record dry, stock and isolated master effects on programs
14, 50, 66 and 89. All 20 takes are usable with zero XRuns
and dropped MIDI. The original PCM control also uses the
same recorded stock MIDI schedule and passes none of the
30 takes. In program 50 at velocity 80, the stereo tail trial
has 10.12 dB less power above 11.2 kHz during the first
60 ms. The hardware power in that range is about 70% of
its attack power. A separate diagnostic fixture `952d0531`
keeps 122,570 stereo frames at 43,403 Hz, the firmware player
reference rate. It uses 16 temporary PCM placeholders for
instruments outside the factory grid.
In the isolated hardware takes on program 50, dry audio
has 29% of its first-60-ms power above 11.2 kHz. The EQ-only
and stock takes both have about 73% in that band. For the
compressor-only and reverb-only takes the fraction stays at
29%. Replay the 20 isolated-effect takes through the
full-band fixture. Fourteen pass. Program 50's stock
dominant-band error is 0.127 dB, rounded up, and its
13–15 kHz attack power is within 0.005 dB. Its worst tail
block, after Note Off, still differs by 2.120 dB. The five
program-89 takes all miss at least one limit. The pad is
transposed by one semitone. Its 13–15 kHz attack power
is about 2.6 dB low in every effect mode, including dry.

Record three held dry strikes each at −1, 0, +1 and +2
semitones. All twelve are usable at 44,100 Hz and 512
frames. Fit a stereo source from the untuned captures
and predict the other three settings using the firmware
interpolator. The inverse residual has a local minimum of
0.0679 at 32,004–32,005 Hz, where both headers produce
the same playback step. At +1 semitone the 13–15 kHz
error in the dry model is 0.07 dB at 32,004 Hz and
2.64 dB at 43,403 Hz. The 32,004 Hz model also stays
within 0.28 dB in that band at −1 and +2 semitones.
Fixture `a61c795c` uses the fitted phase and 90,541 stereo
frames, with seven temporary PCM placeholders. It retains
the complete 392 records and the calibrated 499 source.
The same 20-take replay passes 13 takes for the shorter-attack
control, 14 for the 43,403 Hz fixture and 15 for the 32,004 Hz
fixture. On program 89 the 32,004 Hz fixture passes the stock,
dry, EQ-only and compressor-only takes. The stock note,
dominant-band and tail errors are at most 0.134, 0.281 and
0.606 dB, rounded up. The reverb-only tail still fails.
Programs 14 and 50 have low attack correlation on the stock
and EQ-only takes at the automatically selected offset.
In a diagnostic alignment with a wider window, the stock
and EQ-only offsets on each program agree within 0.06 frames.
The band errors then fall below 0.351 dB. Program 50's stock
tail error is still 1.746 dB in that diagnostic.

At velocities 48, 80 and 112, dry recordings of sound
367 match 368 in both comparison windows above 0.9997.
A separate long hold measures a 5.639 dB difference.
Both channels remain above 0.994 correlation in the
50 ms block from 1,800 ms. Retain the longer stereo
record `LT` and assign 367 at firmware layer level 88.
The table gives 5.557 dB of attenuation.

The same three velocities of 403 match 406 above
0.9995 in both windows. Separate long holds agree
within 0.006 dB of the 6.279 dB difference expected
from levels 86 and 99 in the early body. The common
waveform remains correlated above 0.989 at 2,300 ms.
Scale `S404V080` by 6.279 dB and compensate at level 86
for 404 and 406. Assign 403 to the same source at level 99
using the existing velocity-to-filter setting of 99.

Full-bank trial `0f4ec7a6` recovers 240,336 bytes from
the two redundant records. The native 389 stereo record
adds 155,492 bytes and matches the fixture byte for byte.
The trial has 106,322 bytes free, preserves all 8,100
factory assignments and uses reconstructed audio in every
PCM record.
All 1,158 PCM planes have zero endpoints and all 79 loop
planes have phase-matched crossings.
The full-bank trial passes 14 of 30 independent stock takes
across the ten programs using sound 389. The earlier stereo
tail trial passes four on the same schedule. All 30 note RMS
errors in the full-bank trial are at most 0.132 dB, rounded
up. All three velocities pass on programs 66, 77 and 89.
The remaining failures are band or tail errors.

Record independent stock strikes for the shared sources
on programs 12, 18, 40, 79 and 91. The initial 3,050 ms
windows yield ten usable strikes. All five shorter captures
with unfinished tails are replaced by usable 7,200 ms takes
with the same velocities and gates and zero dropped MIDI or
XRuns. The full-bank trial resolves all 15 attacks. Its
dominant-band errors are at most 0.142 dB. Tail errors remain
above 1 dB. Three affected pads on programs 18, 40 and 91
store Decay 0. Local diagnostic bank `f94d2fba` changes
those three bytes to 99 and retains every PCM record.

Six new held strikes per sound at velocity 127 extend
the source measurements for 368 and 403. All twelve
are complete, with zero XRuns and dropped MIDI. Sound
368 still has repeat coherence of 0.526 at 3,300 ms.
Sound 403 has coherence of 0.984 at 3,050 ms and
reaches the capture noise floor by the 3,300 ms block.
The current records in the trial run for 2.435 s
and 2.9 s respectively.

#### Packing the measured 368 and 403 decays

Three additional strikes at OCTA-CAPTURE sensitivity 28
measure the gain to the held references. The channel mean
is 14.568 dB for 403 at sensitivity 58 and 19.679 dB for
368 at sensitivity 69. The calibrated 403 inverse fit has
its local minimum at 22,050–22,051 Hz, which share a
playback step. Replace `S404V080` with 71,323 mono frames
at 22,050 Hz and keep all three voice assignments and
levels. The 3.235 s record reaches the measured end and
saves 66,154 bytes. Bank `0b5122f8` passes all ten
independent program-12 bypass takes at velocities 32–127.
The maximum note, dominant-band and tail errors are 0.090,
0.176 and 0.199 dB, rounded up.

Separate dry tuning sessions for 368 at −1, +1 and +2
semitones give nine usable strikes. The joint rate survey
has a local minimum near 32,100 Hz. The refined root window
selects the playback step shared by 32,098 and 32,099 Hz.
Fit the held stereo mean with its measured phase. The 123,589
frames at 32,098 Hz retain about 3.85 s and add 336,568
bytes to `LT`. Repeated captures show a stereo side signal
close in level to the mid signal through the decay.

At velocity 112 the high source of 349 also matches 351
and 352. At 48, 80 and 112, 352 matches the 112 strike of
351 with a minimum two-window correlation of 0.99972,
after accounting for velocity. Independent velocity-127
holds again match 352 above 0.99996 in the early body on
both 349 and 351. Applying the measured preamp offsets
gives level differences of about 14.01 and 5.20 dB. Use
levels 65, 89 and 99 for the three assignments, retaining
each voice's existing velocity boundaries. The 101,976-frame
mono source fits at 32,004 Hz and saves 152,554 bytes across
the three records.

The 357 sweep selects start depth 25. In the dry interpolation
model, the 32,006 Hz mono source passes six independent held
takes at 48 and 80. Their largest note, dominant-band and
tail errors are 0.035, 0.077 and 0.153 dB, rounded up. The
2.284 s record replaces three shorter records and saves 34,292
bytes. At sensitivity 95, the follow-up records 40 of 54
usable strikes at velocities 1–18. The missing attacks were
in the 1–5 range.

Bank `41d0c4b3` fits the full reconstructed 367/368 stereo
decay, the longer 403/404/406 mono record, the shared 349/351/352
source and the 357 source in 32 MiB. It retains the tested 389,
392 and 499 records, leaves 22,818 bytes free and preserves all
8,100 standard assignments. All 1,154 PCM planes have zero
endpoints. All 79 loop planes have phase-matched crossings.

The capture audit resolves all 8,100 stock targets across
the 100 programs with verified MIDI events and WAV hashes.
The audio replay remains a separate comparison.

Record 150 ms and 1,900 ms gates with effects bypassed on
programs 18, 40, 41, 79 and 91. All ten takes are usable.
After gain and fractional alignment, each hardware pair has
at most 0.002 dB of note RMS error and 0.126 dB of tail
error. The hardware tails continue past the short Note Off.
Trial `e6e0041c` changes four Decay bytes from 0 to 99 on
programs 18, 40, 41 and 91. It keeps the PCM and all
assignments. Nine strikes pass in the calibrated firmware
replay. The long program-40 strike has an attack correlation
of 0.113 at the selected offset, 25.75 ms from the same
pad's short-strike offset.
The earlier bank passes three of the same ten strikes.
In stock program 79, the full stereo decay in `41d0c4b3`
passes all three independent velocities. The biggest
note, band and tail errors are 0.024, 0.068 and 0.415 dB,
rounded up. The six captures on programs 40 and 79 used
the same ROM and their original stock MIDI schedule.

The dry sweep of 351 selects the common 352 waveform
from velocity 110 upward. Velocity 109 still plays the
quieter source. At 110 playback starts about 118 capture
frames farther into the upper waveform than at 111. This
fits depth 15 and a source rate of 32,004 Hz. The shifts
on the quieter source favor the same depth. All 18 strikes
sampled across 352's range match the held waveform above
0.99959, including velocity 1.

Six held velocity-109 strikes resolve the quieter 351
source. They agree above 0.99984 after fractional alignment.
That source has measurable decay into the 2,650 ms block
and reaches the noise floor in the following block. The
inverse fit selects 32,004–32,005 Hz and retains 86,498 mono
frames. The first 86 frames are zero because velocity 109
already skips them. Boost the stored source and compensate
at layer level 40 to preserve low-level PCM precision.
Bank `4cd6fe43` selects this record at velocities 1–109
and the shared 352 source at level 89 at velocities 110–127.
It saves a further 72,138 bytes and leaves 94,972 bytes free.
All 1,153 PCM planes have zero endpoints and all 79 loop
crossings match their phase.
The independent factory holdout of `4cd6fe43` passes ten
of eleven new strikes, including velocity 109 and 110
on both programs 42 and 65 and all three strikes on
program 46. On program 42 at velocity 80, the selected
alignment has attack correlation 0.181 and a 3.192 dB
block error. The direct dry interpolation screen for
velocity 80 has an attack correlation of 0.995 and a
maximum block error of 0.136 dB on its separate recording.

In `4cd6fe43`, every one of the 583 playable indexed drum
and percussion voices and all 50 bass voices has PCM
coverage. At key 64, 372 drum and percussion voices have
layers for every velocity from 1 through 127. At bass notes
43, 52 and 60, 25 bass voices have layers for that full
velocity range at all three notes.

Record another ten short and held pairs on programs 00,
03 and 05 with master effects bypassed. All 20 takes are
usable. On program 03 drum pads 7, 8 and 9, program 05
drum pad 10, and program 00 percussion pads 4, 8, 10 and
11, the audible post-gate signal agrees across both gates.
The maximum tail error on those pairs is 0.538 dB,
rounded up. The other two pads have post-gate levels below
the scoring floor in the comparison window. Trial `22fca9e2`
sets the eight measured Decay bytes to 99 and retains all
PCM records and assignments.

Replay the 16 affected takes with both ROMs. The maximum
short-versus-held change in the 60–190 ms interval after
the short gate drops from at least 71 dB on each pad to
0.055 dB or less. The hardware changes by at most 0.052 dB
in the same interval. Several individual decays still exceed
the full-tail limit, including program 00 percussion pads
10 and 11, where the packed sample ends early.

#### Kick, snare and tom layer boundaries in the Rock kits

Capture 51 dry survey strikes on indices 21, 75 and 276, then
62 more around their apparent layer changes. The dense sweep
and another 16 long holds at normal pitch and down an octave
are usable at 44,100 Hz with zero XRuns and zero dropped MIDI
events. Both passes use OCTA-CAPTURE inputs 5 and 6 at
sensitivity 58 with attack zero and master effects bypassed.

Compare three attack and early-body windows with a common
fractional delay per strike. Index 21 changes waveform at
velocities 90 and 111. Index 75 changes at 91 and 106. Index
276 changes at 113. The minimum correlation to the matching
waveform is 0.99988 across the dense sweep. In particular,
the two middle layers of 21 and 75 are missing from the
legacy 48/80/112 anchor grid. The upper layer of 276 begins
one velocity above that grid. The three voices are assigned
to 39 factory pads in total.

The octave captures retain all audible decays. At normal
pitch the last active 50 ms bins end by 400 ms on 21, by
350 ms on 75 and by 1,500 ms on 276. The stereo outputs of
21 and 276 closely match between channels. Retain both
channels for 75, where the early-body left/right correlation
ranges from 0.915 to 0.929. The octave traces show a strong
interpolation minimum near a 44.1 kHz source rate for the
eight measured waveforms. Record 26 independent Rock kit
strikes on presets 01, 44 and 72, both dry and with stock
effects, with tuned snare and tom pads and strikes adjacent
to all five boundaries. All 26 captures meet the post-gate
window requirement and pass the hardware receipt checks.

In the previous bank, 23 of these 26 strikes have no
playable layer at the selected velocity. Two 32 MiB trials
retain all 8,100 assignments and the other PCM records.
Trial `f7a7f72f` adds the complete kick and snare maps
with 2,226 bytes free. All 16 kick and snare strikes play,
and nine pass the level, band and tail limits. All 16 pass
the note and dominant-band limits. The remaining errors
include audible tails beyond the original cuts on the
kick and the +5-semitone snare.

Trial `1501a177` adds the two tom layers with 10,352 bytes
free. All ten tom strikes pass, including the -3-semitone
pad. The maximum note, band and tail errors are 0.311,
0.314 and 0.466 dB, rounded up. A local phase-slope
comparison of the main sustained partial measures a worst
pitch error of 0.032 cent.

In trial `448756fb`, fit the longer kick and snare tails
and allocate the 32 MiB across all eight waveforms. Use
8–9 kHz for the kick, 16–20 kHz for the stereo snare and
9 kHz for the tom. These are compact reconstruction rates.
All 8,100 assignments remain and 1,158 bytes are free.
The 1,156 PCM planes start and end at zero, and all
79 loop planes cross zero with matching entry and wrap
direction. The bank provides every velocity on 375 of the
583 playable drum and percussion indices.

All 26 independent strikes play with trial `448756fb`.
All pass note RMS and dominant-band comparison, with
maximum errors of 0.328 and 0.317 dB, rounded up. The
largest sustained tom pitch error is 0.007 cent. The
tail score passes on 25 strikes. On program 01 drum pad 2
at velocity 106 with effects bypassed, the left channel's
300–350 ms block is 1.058 dB below the hardware capture.

Record twelve additional dry strikes of the upper snare
layer and 28 factory strikes with 350 and 850 ms gates.
The independent dry factory pairs at five velocities on
program 01 differ by at most 0.060 dB in the 300–350 ms
window. With Decay 0, the equivalent firmware pairs differ
by up to 0.897 dB. The 350–400 ms window is also effectively
unchanged on hardware. Averaging the twelve dry strikes
cleans up the measured PCM tail. The gate discrepancy
persists until program 01 drum pad 2 is set to Decay 99.

Trial `0a93f725` passes both sets, all 26 combined Rock
strikes and all 28 upper snare strikes. The maximum note,
band and tail errors across the 54 strikes are 0.331,
0.317 and 0.620 dB, rounded up. The largest sustained tom
pitch error remains 0.007 cent.

Seven nearly identical stereo bass loops can free 318,122
PCM bytes in a separate trial, `99766439`. Their stored
side signals are below −85 dBFS. The trial averages their
planes at the existing rates and keeps their loop indices,
periods and phase-matched zero crossings. The largest
per-loop PCM change is 1.768 LSB RMS, rounded up. All
8,100 factory assignments are identical. The affected
factory replay covers 46 strikes with 1,300 ms holds. Both
banks pass the note, band and tail limits on the same 44
strikes. The program 47 note-43 tails at velocities 48
and 80 fail in both banks. Program 33 note 43 still
exceeds 0.5 cent in the second held window at all three
velocities. The stereo-to-mono change in measured pitch
is at most 0.011 cent. The aligned held residual is below
−86.8 dBFS and the largest onset displacement is 0.185 ms,
rounded up.

Use the recovered space in trial `ee8fac52`. Store the
kick layers at 20 and 22.05 kHz, the lower stereo snare
and lower tom at 32 kHz, and the two upper stereo snare
layers and upper tom at 44.1 kHz. All 54 Rock strikes
still pass, with maximum note, band and tail errors of
0.236, 0.183 and 0.464 dB, rounded up. The largest sustained
tom pitch error is 0.019 cent. The 32 MiB image retains the
8,100 assignments and has 1,722 bytes free. All 1,149 PCM
planes have zero endpoints and all 72 loop planes have
matching phase at entry and wrap.

For program 33 note 43, the current loop is close to the
early measured pitch and about 0.65 cent sharp in the
later held window. Set the stored playback rate from
43,413 to 43,405 Hz in `228a4207`. The PCM and phase
seam stay byte-identical. On three new hardware strikes at
velocities 56, 91 and 117, the worst held error falls from
0.674 to 0.357 cent, rounded up. The tail error stays below
0.555 dB on all three. Eight fresh control strikes on
program 47 note 43 pass the tail limit with both ROMs.
The two earlier tail misses remain open.

#### Four more Rock voices through the full velocity range

Capture a coarse survey, adjacent boundary strikes and
long dry holds on indices 111, 116, 354 and 386. All 35
long takes and 20 additional strikes around the lower
boundary of 111 are usable. Acquisition is at 44,100 Hz
on OCTA-CAPTURE inputs 5 and 6, with centered pan, minimum
attack and master effects bypassed.

The two switches of 111 are at velocities 71 and 101.
The waveform at 68 is the same lower layer as at 67,
with the source start about 520 capture frames later at
67. The shifts near 93–94 and 101–102 are about 348 and
174 frames. Together these match start depth 15 on a
22,050 Hz record. For the lower two layers, capture the
highest playable velocity and prepend the corresponding
number of source frames so the firmware selects the
measured waveform at the intended offset.

For 354, the shifts between velocities 80, 86 and 114
match depth 15 on a roughly 32 kHz source. The upper
waveform starts at 115. Index 116 uses ranges 1–100,
101–112 and 113–127. Index 386 switches at 106. Both of
these latter voices keep the same waveform start within
each layer after the capture timing offset is removed.

Trial `b322f1c9` adds the four ranges with 1,926 bytes
free in 32 MiB. All 8,100 assignments remain and 379 of
the 583 drum and percussion indices carry a layer at
every playable velocity. All 1,150 PCM planes have zero
endpoints, with 72 phase-matched loop planes. Capture
34 independent strikes around the layer changes with
stock effects and with master effects bypassed. Only
one of those velocities plays on the previous ROM.

All 34 strikes play with `b322f1c9`. Eleven pass the
original audio screen, including all six strikes of 116.
The remaining comparisons include short cymbal tails and
an onset detector that can choose a later transient in
one path. Check for a common lag across audible 10 ms
windows when the onset match is weak. Require at least two
corroborating windows and a distinct correlation peak. Save
the detector delta alongside the lag used for audio scoring.
The separate onset and rise checks retain the MIDI schedule.

The short and long dry pairs on program 01 drum pads 10
and 12 confirm natural release. For the three paired
velocities, the hardware levels in the 60–190 ms interval
after the short gate differ by at most 0.024 dB. Decay 0
in the firmware replay changes the same interval by at
least 78 dB. Set both pads to Decay 99.

The repeat-aligned dry recordings show that signal from
354 and 386 remains coherent beyond the capture threshold
used for the shorter fits. The two-waveform pairs extend
to 1,900 and 2,500 ms on 354 and to 1,900 and 2,550 ms on
386. Carry those intervals into the sample reconstruction.

An additional mono trial for B619N060 frees 46,874 bytes
with its loop position, period and playback rate preserved.
Six programs provide 16 independent held strikes. Both
versions pass the note, band and tail checks on the same
13 strikes. The three tail misses belong to program 08.
The largest change in the tail score is 0.033 dB and the
largest change in held pitch is 0.003 cent, rounded up.
The aligned residual is below −82.7 dBFS. The largest
absolute pitch error is about 0.819 cent in both versions.

Trial `af3fe1b7` uses this loop, extends the four cymbal
waveforms through their coherent decays and applies the
two measured Decay changes. It reuses the previously
tested compact tom sources to fit in 32 MiB with 2,666
bytes free. The 54 earlier kick, snare and tom comparisons
still pass at 44.1 kHz. The worst note, band and tail
errors are 0.315, 0.317 and 0.467 dB, rounded up.

On the independent 27-strike replay of the extended
bank with corroborated body alignment, 23 comparisons
pass. All six strikes of 354 and all four strikes each of
386, 116 and 276 pass. Five of nine strikes of 111 pass.
The four misses have tail errors of 1.24–2.64 dB. Two
also exceed the note limit at velocities 102 and 104.

#### A shared mono source for 211 and 213

Capture ten held dry strikes per index at sensitivity 58.
After fractional alignment, 211 at velocities 112 and 127
matches 213 in two attack windows above 0.9998 with a
7.004 dB level difference. The wider dense sweep of both
indices records 254 strikes with no XRuns or dropped MIDI.
At the 0.988 correlation threshold, 123 of 127 strikes on
211 and all 127 on 213 match the reference. The 211 offsets
fit start depth 10. Sound 213 lacks the stepped offset.
The firmware level table gives the measured gain difference
between levels 84 and 99.

Average ten aligned 213 strikes. The side signal is more than
42 dB below the mid signal through the first 1.5 s. The mono
decay remains coherent through the 2,400 ms block with
correlation 0.879. The inverse playback fit has its narrow
minimum at 22,052 Hz. Use the measured fractional phase in
the two-tap fit and retain 55,505 mono frames with zero
endpoints. Assign 211 to the source at level 84 and depth
10. Assign 213 at level 99 with no start modulation.

The complete trial `2e442379` replaces four records with
one and recovers 185,230 PCM bytes. It leaves 187,998 bytes
free and preserves all standard instrument assignments.
This reduces the space still needed for both 392 sources to
about 75 kB. The new 211/213 source has its own independent
18-strike factory-pad comparison. Both banks pass all six
strikes on program 46 and miss the limits on programs 35 and
37. The shared source resolves all 18 attacks. The earlier bank
resolves 12, reflecting its limited velocity selections.

#### Sound 185 shares the source used by 211 and 213

Twenty usable dry strikes on 185 from velocity 8 through
127 match the waveform of 213. The minimum correlation
after fractional alignment is 0.99970 across the four
attack and body windows. The level difference, corrected
for velocity, is approximately 7.004 dB. The offsets
stay within the recording jitter and show no stepped
start modulation. The velocity 127 decay still correlates
above 0.9995 in the 1.50–1.75 s block and above 0.983
in the 2.00–2.25 s block. Velocity 1 is below the dry
capture detector floor.

Trial `8420a1a2` assigns the common 22,052 Hz source to
185 with level 84 and zero start depth throughout the
velocity range. It removes 79,640 redundant PCM bytes,
leaves 82,334 bytes free and preserves all 8,100 program
targets. All 14 new program 37 percussion pad 5 strikes
pass at 44,100 Hz with stock effects or with master
effects bypassed. The worst note, band and tail errors
are 0.125, 0.250 and 0.639 dB, rounded up. With the
previous ROM, three dry strikes pass, one stock strike
fails the tail limit and ten have no firmware attack.

#### Sample origins for the three layers of sound 111

Dry strikes that start further into the sample retain the
same waveform as the highest-velocity strike in each
layer after the initial transient. Compare the aligned
attacks at the measured depth-15 offsets. The
fit removes 613, 241 and 423 leading PCM frames from
the lower, middle and upper layer respectively. The
upper-layer cut also fits both repeats at velocity 104
and keeps the early waveform at velocities 111 and 127
intact. The three records retain their playback rates
and zero endpoints. The velocity split and depth stay
at the previously measured values.

Trial `6cea9efc` leaves 87,442 bytes free. All 1,148 PCM
planes have zero endpoints, including 71 phase-matched
loop planes. All 27 strikes in the Rock replay now pass,
including all four previous misses on 111. On the nine
strikes of 111, the largest note, band and tail errors are
0.033, 0.039 and 0.296 dB, rounded up.

Record a further 22 strikes from program 07 with stock
effects and program 05 with master effects bypassed.
Vary the velocities and note lengths from the first
capture. The previous ROM passes 12 strikes. All 22
pass with the corrected origins at 44,100 Hz. The largest note,
band and tail errors are 0.034, 0.059 and 0.324 dB,
rounded up. Acquisition has zero XRuns and zero dropped
MIDI events with the 512-frame JACK period.

#### Three velocity layers for sound 95

Record the adjacent dry strikes around both waveform
changes. Sound 95 switches at velocities 31 and 61. The
offset steps at 77, 89 and 102 match start depth 10 on
the upper waveform. Fit the starting sample positions
against the other velocities in each band. Trial
`1717dd67` uses 22,050 Hz for the lower two waveforms
and 22,052 Hz for the upper one. It leaves 53,462 bytes
free and retains zero endpoints and phase-matched
loops throughout the bank.

The previous ROM has no attack at the velocities used
for the 24 independent strikes on drum pad 2 of programs
07, 32, 60 and 71. The new ROM plays all 24 and 23 pass.
All 24 stay within 0.105 dB of note RMS and 0.076 dB in
the tested band, rounded up.
Program 71 at velocity 25 exceeds the tail limit by
0.086 dB in the 200–250 ms window. The left channel
measures −76.87 dBFS on hardware in that window. The
capture has zero XRuns and dropped MIDI events.

Repeat program 71 with all effects on, all bypassed,
EQ alone and reverb alone. Both stock velocity-25 strikes
exceed 1 dB in the 200–250 ms window. The five dry strikes
stay within 0.096 dB in every scored tail window. With EQ
alone the maximum is 0.166 dB, and with reverb alone it is
0.072 dB, rounded up.

One reverb-only take crosses the hardware onset detector
about 13 ms before the musical attack. At the body lag,
the matching point falls before the firmware clip. When
the hardware-centered body search fails, try the same
window check centered on the firmware onset. This recovers
the lag with correlation 0.99765 and leaves the original
detector delta in the report. The largest tail error on
that strike falls from 1.690 to 0.017 dB. The two stock
velocity-25 misses remain after the replay.

#### Common upper waveform for 457 and 458

The dry boundary sweep finds the change in sound 457
at velocity 65. The upper waveform matches sound 458
above 0.9991 correlation, with 457 about 10.84 dB lower
after velocity normalization. Three aligned holds on
458 preserve its coherent tail through about 2.65 s.
Fit it at 22,050 Hz in mono. In trial `788ec0bf`, use
it across the velocity range of 458 and from 65 upward
on 457. Keep the prior low-velocity PCM for 457.

All ten upper-layer 457 strikes and all six 458
strikes pass independent factory comparisons. Five
of eight lower-layer 457 strikes pass. The other three
miss the tail limit with stock effects. The trial
retains the existing factory program bytes.

#### Sound 499 and full-bank placement of sound 392

The dry velocity sweep yields 123 usable strikes in 127
attempts. Long-window matches against separate held
references at 48, 80, 96, 112 and 127 identify a common
waveform. The measured shifts for 48, 80 and 96 agree
with depth 15, which advances the source by 1,736, 520
and 173 frames respectively. The inverse playback fit has
its narrow minimum at 22,052 Hz. At matched velocities,
the gain difference between OCTA-CAPTURE preamp indices
28 and 80 is 25.067 dB from three earlier dry strikes.

Six held strikes at sensitivity 80 agree above 0.99999
over the early body after fractional alignment. At 50 ms
the stereo side is 59 dB below the mid signal. The
mean has measurable decay in the 1,700–1,750 ms block
and reaches the input noise floor in the following block.
Bank `83e3d310` uses one mono record of 38,812 frames
with zero endpoints for velocities 1–127. It recovers
96,822 PCM bytes. The dry playback model passes all
13 independent usable held strikes. The largest note,
dominant-band and tail errors are 0.097, 0.041 and
0.463 dB, rounded up.

Bank `c9a29100` incorporates both complete 392 source
records byte for byte and the program-34 Decay setting
of 99. The 32 MiB image retains all 8,100 standard
instrument assignments, the original PCM bytes for
every unaffected record, and 21,464 bytes of free space.
All 1,161 PCM planes in its 964 records start and end
at zero. The 79 loop planes have phase-matched crossings.
No placeholder PCM is needed in this bank. A fresh
independent comparison for 499 records 14 usable stock
strikes across its two factory assignments in programs
07 and 93, with zero XRuns and dropped MIDI.
The combined bank reproduces the 392 fixture's 15 passes
and the same dry velocity-80 miss on the recorded schedule.
All eight stock takes pass.

The first stock replay puts the note RMS about 5.1 dB
above the hardware on both programs. Apply the established
−5.201 dB source calibration to the 499 PCM. Bank `e0135164`
changes only record `Oa` and retains the same free space.
It passes all twelve stock takes from velocity 24 to 127.
The largest note, dominant-band and tail errors on those
takes are 0.212, 0.308 and 0.456 dB, rounded up. At
velocity 8, program 07 has 1.150 dB of tail error and program
93 is below the scoring threshold at sensitivity 28.

Repeat both assignments at 8, 16, 24 and 112 at sensitivity
75. All 16 takes are usable with zero XRuns and dropped MIDI.
At 112, the measured preamp increment is 22.621–22.635 dB
across channels and repeats. Align the higher-gain captures
and refer both signals to sensitivity 28 for scoring.
Thirteen takes pass, including both velocity-8 takes on 07.
On 93, both velocity-8 takes are below the note scoring floor.
One velocity-24 take has 2.434 dB of block error. The other
velocity-24 take has 0.243 dB, rounded up.

#### Simultaneous head and tail playback

In a local probe, split the existing mono `JF` record into
an attack and delayed tail whose PCM16 sum matches the
original sample exactly. Keep both records at the original
rate and layer level. Assign overlapping velocity ranges
so both play through firmware 1.02. Replay single hits and
closely spaced hits with and without the factory effects.
Across three windows the largest RMS difference is less
than 0.00004 dB, and the largest RMS residual is 76.7 dB
below the original signal. This establishes playback of
both drum layers. Dense voice-allocation comparisons are
open before using this layout for shared factory tails.

### Programs 62 and 66 with recorded effect initialization

Record `10 → 00` before selecting the measured kit
to initialize EQ and compression in the hardware and
firmware replay. Both programs use selector 2, as does
program 00. Capture all 27 drum, percussion and bass
targets per kit at velocity 112 with the same gates
as the archive. All 54 new strikes are usable at
44,100 Hz and 512 frames with zero XRuns or dropped
MIDI. Against the previous hardware takes, 51 meet
the note, dominant-band and tail limits. Percussion
pad 1 in both kits and percussion pad 11 in 66 miss
only the tail limit. Keep the new MIDI lead-in with
each receipt for the complete firmware comparison.
On the `8792e3ae` firmware replay, program 62 passes
24 of 27 takes and program 66 passes 16 of 27. Across
both kits four miss the note limit, one misses the
dominant-band limit and thirteen miss the tail limit.
These counts include takes that miss multiple limits.

#### Indices 349 and 359 across MIDI velocities 1–127

Sweep both indices dry at 44.1 kHz and 512 frames. The three
sessions record 424 strikes with zero XRuns and no dropped
MIDI. Compare the first two 60 ms windows to independent
repeats at the standard velocities. On index 349, all
usable repeats at 86 select Ku and all repeats at 87
select Kv, with two-window correlations above 0.99969.
Index 359 retains the same waveform across the sweep.

At sensitivity 62, estimate the onset of the quietest
strikes by fitting the first 50 ms to the velocity-8
reference. Use that delay to compare the following 50 ms.
The minimum second-window correlations across the five
velocity-1 strikes round to 0.9933 on index 349 and
0.9831 on index 359.
The corresponding quiet-window correlations stay within
0.085 in magnitude. The second-window gain differs from
the linear velocity ratio by at most 0.292 dB at velocity 1.

In `3c610755`, route index 349 to Ku at velocities 1–86
and Kv at 87–127. Route index 359 to LG throughout 1–127.
Verify the PCM, factory program bytes, effect records and
8,100 standard selections against the coherent-tail
baseline. The revised ranges add 868 mapped pad velocities
across seven factory programs. Freeze this image for 25
independent stock strikes at velocities 64, 86, 87, 96
and 124 as applicable. All 25 are usable, with zero
XRuns and no dropped MIDI events. Score against the keys
in the holdout plan so that missing keys remain in its
denominator.

The first image passes 15 of 25 stock strikes. All 25
meet the note and dominant-band limits. Combine the
higher precision Ku and Kv records with the extended
37,750 Hz LG in `c9965889`. Run the same 25 takes and
MIDI bytes through the original firmware. All 25 pass.
The largest note, tail and band errors are 0.404, 0.648
and 0.634 dB, rounded up. Program 76 at velocity 124
improves from 26.369 dB of tail error to 0.109 dB,
rounded up.

#### Cymbal 360 in Rock01 and fourteen other kits

The archived dense dry sweep and the depth-20 start model give
three groups that share the start position of a stored anchor.
Using the original controls and gate, compare velocities 45–50,
77–82, and 111–114 to their respective anchors 48, 80 and 112.
All 16 physical strikes have correlation above 0.9989 in both
60 ms windows. Their gains follow the velocity ratios within
0.0017 dB. `c22f4ab6` expands only the three velocity bounds and
preserves all PCM and existing anchor mappings byte for byte.

In a compact offline fixture with the same drum selection,
dry controls and 250 ms gates, all sixteen strikes play. Each
note and dominant-band error meets its limit. The 45–50 group
also meets the tail limit, with a maximum error of 0.616 dB.
The other two groups retain an error in the first post-release
block. Their largest tail errors exceed 19 dB, including at
the original 80 and 112 anchors.

Fit the measured start model into the complete ROM in `85d5336d`.
Use the two earlier interpolation fits at 31,940 Hz. Their stereo
side levels peak below −96 dBFS in 10 ms windows before the plan
gain, so test their mono means. Cut both at zero crossings near
2.67 s. Use depth 20, with the lower source at velocities 13–110
and the upper source at 111–127. The 15 factory pads gain 1,680
packed velocity selections. Velocities 1–12 remain open.

Replace the level-84 alias of LH in index 388 with the new lower
sample at the same measured level. Add 1,041 zero frames to Lx and
86 to Ly, corresponding to the depth-20 starts at 80 and 112.
Every packed PCM value after the calculated starts matches the
previous records. The full image retains 11,704 free bytes and
preserves all program bytes and effect parameters. All 1,190 PCM
planes have zero endpoints and all 81 loop planes retain their
phase-matched crossings.

Replay nine independent, dry 3.2 s holds of index 360 across
velocities 48, 68, 80, 105, 110, 111, 114, 115 and 127. All
meet the note, tail and dominant-band limits. The respective
maxima are 0.261, 0.437 and 0.254 dB. The separate dry index 388
hold at velocity 48 gives 0.035, 0.182 and 0.125 dB respectively.
Verify the affected stock kits with their original program,
gate and effect state before carrying this packing forward.

The first stock comparison uses Rock01 drum pad 11 at velocity
48 from the archived gap schedule. With `85d5336d`, the note and
band errors are 10.046 and 8.412 dB. The largest tail discrepancy
is 130.047 dB at 1,350–1,400 ms, when hardware is still audible
and the rendered signal is effectively silent. The `74611541`
schedule on the identical hardware take also fails all three
checks. This keeps the dry source fit open for stock qualification.
The effect startup state and note-off response require separate
comparisons in this kit.

On the same velocity-48 hardware take, preselect kit 10 in the
emulator so Rock01 reloads EQ/compressor selector 2. This is a
diagnostic because the old hardware capture lacks that lead-in.
The band error falls from 8.412 to 0.142 dB. Note error remains
1.998 dB and tail error remains 58.678 dB. On the same replay,
change Rock01 drum pad 11 from Decay 0 to 99. Note and tail
errors fall to 0.019 and 0.082 dB, with the same band error.

Repeat with the independent velocity-80 bypass take from the
same pad, using the recorded effects-bypassed schedule on both
paths and leaving the startup sequence alone. Changing Decay
from 0 to 99 reduces note error from 1.745 to 0.076 dB and
tail error from 152.281 to 0.182 dB. Band error stays at
0.158 dB. The repack `d6ed304b` changes only this Decay byte
relative to `85d5336d` and retains all 8,100 anchor mappings.

Record Rock01 drum pad 11 with the explicit kit 10, 00 and 01
reload before the first strike. Capture velocities 48, 80 and 112
with 250 and 3,050 ms gates, once with stock effects and once
with master effects bypassed. At 44.1 kHz and 512 frames both
sessions have six usable takes, zero XRuns and zero dropped MIDI
events. Their raw capture hashes start with `2403680f` and
`9487ab19`. The earlier 64-frame attempt had 24 XRuns and is
excluded. After recording, verify 64 frames, the four original
JACK routes and sensitivity index 28 on inputs 5 and 6.

On the hardware alone, the short and long strikes differ by at
most 0.126 dB in the audible tail with effects bypassed and
0.127 dB with stock effects. Both paths retain the right-channel
tail above −69 dBFS in the second 50 ms block after the short
Note Off. This directly confirms the one-shot pad behavior at
all three velocities independently of the firmware render.

Replay the recorded MIDI bytes through `d6ed304b` with no extra
emulator preselection. Both gate lengths at velocities 48 and 80
meet the three audio limits in the stock replay. At velocity 112,
note RMS error is 0.505 and 0.506 dB, with tail error at most
0.827 dB and band error at most 0.277 dB. The emulator is about
0.81 dB quieter in the first 60 ms of the velocity-112 strikes.
All six bypassed strikes pass. Their maximum note, tail and
band errors are 0.286, 0.615 and 0.190 dB, respectively.

Widen the lower layer temporarily to velocity 1 and replay the
original dense sweep through velocity 20. Each comparison at
13–20 meets the limits. Velocity 11 also meets them, with a
0.126 dB tail error. The measurements at 1–10 and 12 lack a
usable attack or complete comparison window at the original
capture gain. Keep the verified mapping at 13–127 pending
repeatable low-velocity captures.

Repeat velocities 1–13, 20 and 48 twice at sensitivity index 56.
Relative to the earlier two-window velocity-48 response, the
gain increase is 13.592 dB left and 13.581 dB right. The standard
onset detector accepts all 18 strikes from velocity 7 upward and
misses both strikes at each of velocities 1–6. The raw clips still
carry repeatable signal. A 250–3,900 Hz comparison in a 55–190 ms
window after the transmitted Note On gives minimum correlation
0.882 at velocity 1 and at least 0.960 from 2–6 against the
velocity-6 reference. The largest gain residual after scaling
by the velocity ratio is 0.541 dB at velocity 1. This locates
low-velocity signal while leaving calibrated onset and firmware
acceptance open for those strikes.

#### Kick 6 changes layer at velocity 101

The dry survey contains two strikes at every velocity from 80
through 112. Relative to the two sources at 80 and 112, all 66
attacks resolve to C9 at 80–100 and CA at 101–112, with minimum
same-layer correlation 0.99998. `2d193480` changes only these
two ranges and preserves the separate velocity-48 selection.
This adds 62 packed selections across kits 34 and 77.

Replay four independent dry strikes at velocities 100 and 101
with their 95 ms gate. Note RMS error is at most 0.015 dB. At
100, the largest tail and band errors are 3.086 and 1.065 dB.
At 101, they reach 13.100 and 2.003 dB. The largest tail errors
in both groups occur in the first block after Note Off. On the
hardware, the short gate cuts these tails by up to 28.179 and
25.123 dB compared with 520 ms holds of the same velocities.
The measured switch and one-shot PCM alone leave the release
mismatch open. Velocities outside the measured interval still
need coverage.

### Combined Rock01 core replay

Build the SR-18 consumer with Blackfin `6b19f77` and perform the
ten-second Rock01 replay from an empty AOT cache. It builds 3,465
blocks and reproduces the same SPORT trace byte for byte. The
separate trial with grouped single stack transfers and the RAM
notification opt-out also matches that trace.

A new trial shares one aligned RAM bounds check for consecutive
word loads with the same base pointer and constant offsets. If
the span misses mapped RAM, retry the individual instructions so
the external read or fault sees the expected retired prefix. A
microbenchmark with four word loads and five million laps matches
the final registers, 35 million guest instructions and 55 million
guest cycles. Its overlapping-window callback and misalignment
cases also agree. Two matched runs retire 675.4–675.6 million host
instructions on the control and 549.2 million with the trial.
The trial matches the complete ten-second SPORT trace. In a
separate, warm A/B/B/A comparison of 5,512 dense PCM periods,
all four runs reproduce the same PCM and guest progress and
compile zero new blocks.
The controls retire 105.950 billion host instructions in both
runs. The trial retires 105.956–105.957 billion. The control
medians are 1.691–1.693 ms and the trial medians are 1.694–1.700 ms.
Keep the existing read path for the firmware workload.

Pairing the two RAM transfers for LINK and UNLINK also matches
the complete SPORT trace and all 5,512 warmed dense periods.
The trial preserves a completed word when the following write
faults. Alternating warm runs retire 105.804 billion host
instructions against 105.950 billion, a 0.14% reduction. The
trial medians are 1.636–1.641 ms against 1.642–1.654 ms. Its
p99 range is 2.623–3.005 ms against 2.580–2.712 ms. Leave this
trial outside the production core pending a larger live gain.

### System interrupt mask lookup during dense playback

Keep the system interrupt mask in a dedicated board register
alongside the PLL divider. Firmware reads and writes use the
same MMIO address and width. Peripheral interrupt forwarding
reads the register value directly.

Pin four warm Rock01 runs to CPU 1 in A/B/B/A order with the
stock replays suspended. All four runs reproduce the same
guest progress and stereo PCM over 5,512 periods, with zero
new native compilations. The controls retire 105.950 billion
host instructions and the new path retires 105.467 billion,
a reduction of 0.456%. The median time goes from 1.669–1.673 ms
to 1.649–1.655 ms. The p99 ranges overlap at 2.495–2.589 ms for
the control and 2.414–2.579 ms for the new path. The runs still
exceed the 1.451 ms deadline in 5,289–5,291 periods.

### Longer native blocks in the Rock01 replay

Compare consumer block limits of 96, 128 and 192 instructions
with the system interrupt mask change enabled in each build.
Cold starts at 128 and 192 compile 3,425 and 3,388 blocks.
They reproduce the same PCM and guest progress as the control
over 5,512 periods. Run the warmed builds twice on logical CPU
1 in A/B/C/C/B/A order. The warm runs compile zero new blocks
and reproduce the same PCM and period-by-period guest state.

| Block limit | Retired host instructions, mean (billions) | Median period range (ms) | p99 period range (ms) |
| ---: | ---: | ---: | ---: |
| 96 | 105.467 | 2.029–2.839 | 4.058–5.874 |
| 128 | 103.639 | 2.095–2.417 | 4.549–4.599 |
| 192 | 103.454 | 3.049–3.584 | 5.308–5.837 |

The 128- and 192-instruction limits reduce retired host
instructions by 1.73% and 1.91%. Other workloads were active
on the host during timing. More than 5,300 periods exceed
1.451 ms in each trial. Use an isolated comparison of wall
time and memory use before selecting a larger limit.

### Store the verified bytes of each native block

Allocate the byte snapshot when a cache slot receives a
prepared block. Keep only the decoded source span in that
snapshot. Cache hits and RAM-write invalidation still compare
the same byte range whenever the bank version needs checking.

Compare four warm runs in A/B/B/A order at the 96-instruction
limit. All 5,512 dense Rock01 periods have identical PCM and
guest progress and compile zero new blocks. The inline controls
peak at 548,880–549,500 KiB RSS. The per-span allocation
peaks at 543,596–543,684 KiB, about 5.4 MiB lower. All runs
retire 105.467 billion host instructions when rounded to three
decimal places. Wall times vary on the shared host, and the
64-frame deadline remains open.

An additional trial skips the watched-range stores when both
the previous and next native entries have an empty SDRAM
instruction window. DMA writes into instruction RAM still use
the separate instruction-RAM invalidation path. Four warmed
runs reproduce the same 5,512 PCM periods and guest progress.
The two controls retire 105.467 billion host instructions and
the trial retires 105.603 billion, about 0.129% higher. The
branch adds work to this firmware workload.

### Check both hardware-loop bottoms together

In a local Blackfin AOT trial, compare both loop-bottom
registers against the guarded instruction span in two lanes.
Use the existing per-loop counter checks when a bottom falls
inside the span. On the cold Rock01 replay and all four warm
runs, the candidate reproduces the same PCM and guest state.

Pin the warm A/B/B/A comparison to CPU 1 while the local stock
replays are suspended. All four runs cover 5,512 periods at
44,100 Hz and compile zero new blocks. The control retires
105.467 billion host instructions and the trial retires
105.805 billion, an increase of 0.32%. Median period times are
1.653–1.658 ms for the control and 1.678–1.702 ms for the trial.
Keep the existing guard. The 1.451 ms period deadline remains
open on the dense workload.

### Memory DMA interrupt forwarding

Check the board interrupt controller after an MDMA transfer
beat can raise a completion or error interrupt. An ordinary
word transfer or successful descriptor fetch leaves the
interrupt status on the existing path. Register writes still
forward status changes, including clearing latched DMA flags.

In a warm A/B/B/A replay on CPU 1, all 5,512 Rock01 periods
produce the same PCM and guest progress with zero new AOT
compilations. Retired host instructions fall from 105.467 to
104.134 billion per run, a reduction of 1.26%. Median times
overlap at 1.629–1.650 ms for the control and 1.634–1.641 ms
with the change. The warm replay still misses the 1.451 ms
period deadline in 5,289 periods with the change.

### Guarded Blackfin instruction runs

In a local Blackfin AOT trial, extend the regular guarded span
from 8 to 12 instructions and the repeated multiply span from
12 to 20. The cold replay builds 3,487 native objects. The
trial and control give identical guest progress and PCM over
all 5,512 warm Rock01 periods. The representative kernel
checks in both modes and the stack and transfer-prefix checks
also pass.

Pin four warm runs to CPU 1 in A/B/B/A order with the stock
replays suspended. Host instructions fall from 104.134 to
103.454 billion per run, about 0.65%. Median time falls from
1.669–1.672 ms to 1.649–1.657 ms. The p99 rises from
2.817–2.947 ms to 3.083–3.212 ms, with more than 5,290 periods
above the 1.451 ms deadline in each replay. Keep the current
Blackfin span lengths for live playback.

## v0.1 preview bank and playback

The preview uses the original v1.02 application loader. The loader SHA-256
is `52488e8dd5e2cf06f917bc309edf5eea95fe93270535f7bd6382dfa02f706805`.
The reconstructed 32 MiB sound ROM SHA-256 is
`3f64087c7886660fa80a61b913c9fff4fe2b7803816f024be421f75638a77ffb`.
The bank builder verifies byte equality for all 958 sample records,
including the frame offsets and PCM of 71 looped records. It also verifies
the original program settings and all 8,100 existing selection rows.

| Check | Result |
| --- | --- |
| Drum and percussion selection | 583 playable indices. 74,041 nonempty index and velocity combinations checked in the ROM. |
| Bass selection | 50 playable indices over MIDI notes 36–71. 228,600 nonempty index, note and velocity combinations checked in the ROM. |
| MIDI factory program selection | 100 of 100 confirmed by observing the firmware's selected drum and bass programs and the corresponding voice starts at velocities 1 and 127. |
| MIDI sound selection | All 633 playable indices started the intended firmware voice at every velocity from 1 to 127. 80,391 scheduled attacks were checked. |
| Stereo WAV replay | DarkKit2 (013) and Rock14 (067) produced distinct 44.1 kHz stereo channels with zero clipped samples. |
| JACK stereo playback | Open. An isolated run at 44.1 kHz and 512 frames received all 62 MIDI events with zero XRuns and zero dropped UART bytes. The renderer missed 905 audio periods. A repeat received all 62 MIDI events with two client XRuns and 902 missing audio periods. |

### Live scheduler and render reserve

Live qualification uses 64-frame periods at 44.1 kHz. Each period has
1.451 ms available. The render p99 target is about 0.73 ms for roughly
twofold throughput. The host benchmark uses DarkKit2 and Rock14 at their
factory settings.

An instrumented run at 512 frames spent an average of 13.11 ms of thread CPU
time in the guest and about 0.07 ms in PCM conversion after program selection.
The 512-frame deadline is 11.61 ms. The load increase preceded the first
Note On.

With the 64-frame hardware clock, the kernel reported `SCHED_RR` priority 1
for rendering and 20 for the JACK callback. The client stayed active through
frame timestamp discontinuities and received all 61 MIDI events with zero
JACK input or UART drops. The run recorded 68 client XRuns, 19 frame
discontinuities and 7,211 missing audio blocks. Render p99 was 3.017 ms.
The live playback and reserve targets remain open.

Replay the same two kits offline with `tools/live_replay.py`. Recompile the
32 hottest native entry points in separate caches. The direct RAM view
trial and the larger LLVM optimization pipeline both reproduce the complete
timestamped SPORT stream with SHA-256
`01096d6561b04971c4f136fc29ca5945dce80c7feaa9fb2a7a81fa011b113d41`.
The warm control runs use 14.79–14.98 seconds of thread CPU time. The trials
use 14.69 and 14.61 seconds respectively. An additional board memory copy
trial uses 15.11 seconds. Keep the existing lowering and copy path.

After boot, the board records 44.37 million slices due only to memory DMA,
1.01 million with another due peripheral and 0.76 million without a due
event. All 51.25 million RAM-to-RAM beats in this replay use linear
transfers between SDRAM and L1 data SRAM. Another 0.62 million beats
copy from the sound ROM.

The single-column fast path reduces the retired host instruction count
from 140.58 to 137.85 billion. The warm CPU times overlap at 15.20–15.32
seconds for the controls and 15.12–15.22 seconds for the trial. Delaying
linear transfers behind guarded RAM accesses and copying due bytes in
contiguous runs preserves the SPORT trace. That trial uses 15.89 seconds
of CPU time. Keep the existing DMA path.

In a JACK graph control at 44.1 kHz and 64 frames, a silent stereo client
received all 61 replay messages. It used real-time callback priority 20.
The source and recorder used priority 15. The client and recorder reported
zero XRuns, and the recorder captured 485,056 frames with no scheduling
errors. This establishes the clock and routing control for that session.

An exact-deadline trial called the board from the Blackfin execution loop
for each scheduled event. It preserved the timestamped SPORT stream and
used 15.48 seconds of CPU time for the two-kit replay, which was slower
than the board-driven control.

A separate prototype kept direct native RAM accesses and intercepted
accesses to RAM ranges with pending DMA. It coalesced linear transfers
while preserving the same byte-for-byte timestamped SPORT output. With
warm native caches, the prototype used 13.84 seconds of CPU time compared
with 14.84–14.96 seconds for the controls.

In one 64-frame JACK run with the prototype, the render p99 was 1.967 ms
and all 61 MIDI events arrived. The run recorded 78 client XRuns, eight
frame discontinuities and 7,024 missing audio periods. This measurement
also used different host CPU affinity from the baseline. The live
playback and reserve targets remain open.

### DMA synchronization through mapped RAM

The branch adds a Blackfin RAM observer that synchronizes due DMA bytes
before overlapping guest loads and stores. On the board, linear SDRAM
and L1 data SRAM transfers can run up to their completion deadline. An
instruction fetch into a pending SDRAM destination restores per-beat
execution for the transfer. The board test verifies visibility after
each of two writes to the source between beats, and exercises the return
to per-beat execution before code fetch.

Both directions preserve the reference timestamped SPORT stream and stop
at the same guest cycle and PC. In an A/B/B/A sequence with warm native
caches and other profiling work on separate physical cores, the `main`
binary used 15.10–15.55 s of thread CPU time. The bidirectional build used
13.64–13.70 s. Retired host instructions decreased from 140.58 to 117.87
billion and host cycles from 56.03–57.66 to 50.48–50.72 billion. An earlier
pair of runs shared the CPU core with a linter and was discarded.

At 44.1 kHz and 64 frames, both JACK runs used the same CPU placement and
the same 3,562-entry warm-up set. Render p99 fell from 2.277 to 1.872 ms.
The control reported 68 client XRuns and 7,248 missing audio periods, and
the trial reported 65 client XRuns and 6,946 missing audio periods. The
sender transmitted all 61 MIDI events in each run. The control received
61 and the trial received 60. Both live qualification and the 0.73 ms
reserve target remain open.

### Native transfer profile

Count resolved block transitions after the two-second firmware boot in the
same two-kit replay. The 64 most frequent ordered pairs account for 116.37
million of 139.38 million transitions. Several of the hottest pairs cross
between SDRAM and L1 instruction RAM. The most frequent pair returns from
an integer shift routine and accounts for 6.43 million transitions.

A private native compiler trial joins five groups of discontiguous spans
in separate generated host functions. Its output and guest stop match the
reference. The trial uses 24.97 s of thread CPU time, including compilation
of the joined functions, and retires 170.53 billion host instructions. A
single three-span group still uses 15.46 s, including 0.46 s to compile that
group. Its instrumented control without a joined group uses 15.26 s.

A separate trial allows forward conditionals inside guarded instruction
runs and retires the prefix when a branch transfers control. Recompiling
96 frequently executed blocks keeps the SPORT stream byte-identical. In
warm A/B/B/A runs, the trial uses 14.11–14.23 s of thread CPU time compared
with 13.93–14.16 s for the controls. Host instructions rise from 117.87 to
118.39 billion. An instruction-watch shortcut reduces host instructions to
116.45 billion, with overlapping CPU timings of 13.72–14.28 s for the trial
and 14.06–14.20 s for its controls. The render branch retains the current
compiler and block lookup.

A follow-up 64-frame JACK run pinned the server processing thread and
the renderer to separate physical cores. All 61 MIDI messages reached
the emulator. It still recorded 96 client XRuns and 6,727 missing audio
periods, with a 2.211 ms render p99. The server affinity was restored after
the run. This placement does not qualify live playback.

### Native RAM page lookup

The SR-18 build selects an eligible Blackfin RAM window with a lookup
indexed by the high 16 bits of the guest address. The native path still
checks permissions, alignment, the access width and pending DMA ranges.
The scalar bus handles ambiguous pages. Blackfin's default compilation
mode keeps the linear lookup.

The complete two-kit replay loads 3,562 native artifacts and produces the
reference timestamped SPORT stream. With the page lookup enabled for
96 hot blocks, two runs used 13.25–13.46 s of thread CPU time, compared with
14.01–14.44 s for the DMA-optimized controls. Enabling it for all blocks
used 13.10–13.17 s in two prototype runs and 13.12 s in the integrated
build. The integrated build retired 20.67 billion host branches against
21.99 billion in the controls and stopped at the same guest cycle and PC.

The integrated build was exercised again with all 100 factory Program
Changes and 1,899 voice starts across all 633 instruments at velocities
1, 80 and 127. The same ROM rebuild verified 74,041 drum and percussion
selections, 228,600 bass selections and all 71 authored loops. The preview
uses the verified firmware and ROM hashes above.

At 44.1 kHz and 64 frames, the integrated build received all 61 MIDI events.
It reported 265 client XRuns, 5,094 missing audio periods, and a 2.070 ms
render p99. The backlog peaked at 19 periods. The offline SPORT cadence
and boot resampler phase predict at least one surplus frame per 64-frame
deadline throughout the 11-second replay, including the activation carry.

An instrumented repeat timestamps each completed stereo block and the JACK
callback where it is due. Of 4,962 missing audio periods, 4,960 finished after
their callback had started and two did not finish during the recording. The
audio queue never filled. Median publication slack was −310 µs. The nominal
period is 1,451 µs, while the measured callback intervals had a median of
1,040 µs and a first percentile of 953 µs. All 61 MIDI events arrived. The
run had 432 client XRuns and the live qualification remains open.

### DMA comparison and native compiler trials

The Blofeld board owns the DSP DMA channels, uses tables for address layouts,
and updates request routes when programmed. It services requests with direct
RAM access and advances the channel only after both operands succeed. The
DSP56300 core tests the visibility of externally initialized memory. CPU12
checks the time budget once per native block or group of loop turns, then
uses an exact tail at the deadline. The SR-18 board owns its DMA scheduling
and batches eligible RAM transfers up to the next observable deadline. Its
mapped memory callbacks synchronize intermediate reads and writes. Reaching
executable DMA destinations restores per-beat service. The SR-18 MDMA deadline
follows its system clock. A regression test checks that a batched prefix stays
within its deadline, the final beat sees an intervening CPU write to the
source, and the completion interrupt arrives with that final beat.

A trial reused the cached MDMA deadline after register writes that did not
change the DMA schedule. It used 13.72–13.85 s of thread CPU time compared
with 13.16–13.22 s for its paired controls. The board keeps the existing
deadline calculation.

Two user-space cycle profiles of the current build reproduce the reference
SPORT stream and collect 11,554 and 11,344 samples. The MDMA implementation
and its board callbacks account for 3.53% and 3.44% of sampled cycles. These
figures cover the named functions and callbacks. Generated RAM guards and
time spent returning from native blocks are attributed to their own symbols.
The Blackfin run loop and the board's native lookup callback together
account for 23.90% and 23.38%.

Direct native block chaining increased thread CPU time. Guarded arithmetic
regions and regions with direct RAM access improved CPU time by about 1–2%
when applied to 96 hot entries. Deferring cycle-counter writes regressed CPU
time. Keeping the PC in generated code until runtime callbacks and exits used
13.23–13.25 s with all 3,562 artifacts rebuilt. Its warm A/B/B/A controls used
13.13–13.47 s. Each trial reproduced the timestamped SPORT stream and reached
the reference guest cycle and PC. The branch keeps the existing native code
generation. The most recent integrated 64-frame result is above.

### Parallel Blackfin MAC lanes

Compare two vector lowerings and a scalar change in the same complete
two-kit replay with 3,562 warm AOT artifacts. Disassembly confirms packed
host multiplication in the first vector lowering. The second also packs
40-bit accumulator updates and saturation when neither lane writes back
to a data register.

| Lowering | Thread CPU time (s) | Retired host instructions (billions) |
| --- | ---: | ---: |
| Control, four runs | 12.98–13.81 | 117.003 |
| 32-bit scalar products, two runs | 13.26–13.70 | 115.547 |
| Packed products, four runs | 13.03–13.22 | 115.755 |
| Packed products and accumulators, two runs | 12.94–12.99 | 116.365 |

Every run reaches the same guest cycle and PC and reproduces the reference
timestamped SPORT stream. An additional differential check compares 124,416
input states for dual MAC operations, including signed, unsigned and mixed
operands. The scalar and packed product trials match the reference register
state and retired cycles in every case.

Thread CPU timings overlap. Keep the narrower scalar products and omit the
40-bit saturation check for an assigned halfword product, whose scaled
result fits in 33 bits. The change reduces retired host instructions by
1.24% in the replay. Add and subtract still saturate against the 40-bit
accumulator limits.

The integrated build reproduces the reference SPORT stream with all 3,562
artifacts rebuilt and loaded. It uses 13.061 s of thread CPU time and
115.547 billion host instructions. In one JACK run at 44.1 kHz and 64
frames, the renderer ran with `SCHED_RR` priority 1 and the callback with
priority 20. All 61 MIDI events arrived, with zero dropped UART bytes.
The run recorded 207 client XRuns, 5,288 missing audio periods, and a
1.950 ms render p99. Live qualification remains open.

### Exhaustive velocity replay for the v0.1 preview

Run the original firmware with the preview ROM and observe its voice start
routine. First verify every velocity for a five-sound pilot. Then use four
independent boots to cover all 583 drum and percussion indices and all 50
bass indices. Write each sound to the selected pad and replay Note On and
Note Off over the emulated MIDI UART with four milliseconds between
attacks. Match the firmware's descriptor and velocity to the scheduled
time window. The four runs verify 20,193, 20,066, 20,066 and 20,066 attacks
respectively, covering all 80,391 distinct sound and velocity pairs.

The preview package records the firmware and ROM hashes and the checksums
of the MIDI streams, expected voice windows and observed voice logs. This
replay qualifies MIDI response across the preview bank. The hardware audio
comparison and 64-frame JACK playback have their own acceptance results.

### Native block transfers and mapped stack frames

In a 1,997 Hz user-cycle profile of the warm two-kit replay, `Core` block
dispatch accounts for 13.6% of sampled cycles. The SR-18 lookup callback
accounts for another 8.3%. The most frequent edges enter arithmetic
routines, scan voice state, or move between stages of voice processing.

Each trial matches the full timestamped SPORT stream and ends at the same
guest cycle and PC. Thread CPU time is grouped with the controls for each
trial. All runs load 3,562 artifacts without new compilation.

| Trial | Control CPU time (s) | Trial CPU time (s) | Trial host instructions (billions) |
| --- | ---: | ---: | ---: |
| Recent-entry cache keyed by board epoch | 13.92–14.17 | 14.21–14.36 | 115.786 |
| Packed address and variant key in Blackfin's primary block lookup | 14.08–14.39 | 14.04–14.16 | 116.181 |
| Shared scalar register-read fallback, 256 hot objects | 13.98–14.41 | 13.68–13.95 | 115.352 |
| Full-page flag in indexed RAM accesses | 13.21–13.48 | 14.98–15.64 | 119.738 |
| Single mapped span for the two words in `LINK` and `UNLINK` | 13.21–13.48 | 13.04–13.28 | 114.503 |

The unchanged control retires 115.547 billion host instructions. The
scalar register-read trial shrinks the selected artifacts by 2.7%. A
second trial also outlines guarded register reads and retires 116.075
billion instructions while other compilation jobs are active. The branch
uses the shared stack mapping check for `LINK` and `UNLINK`. It retains
word order for mapped accesses and the scalar path for partial faults,
device accesses and observed writes. The change reduces the replay's
retired instruction count by 0.90%.

At 44.1 kHz and 64 frames, a separate instrumented run of the control records
wall and thread CPU time for 7,705 renders. The wall and CPU p99 are
1.909 ms and 1.911 ms, respectively. CPU p99 is 1.787 ms in the DarkKit2
section and 2.048 ms in the Rock14 section. The CPU alone spends more than
the nominal 1.451 ms period in 928 renders. This run receives all 61 MIDI
events and records 313 client XRuns and 4,775 missing audio periods.
CPU p99 is 1.915 ms for renders within 30 ms of a scheduled MIDI event
and 1.909 ms for the other renders.

A separately linked control and the integrated stack build use 13.066 s
and 12.710 s of thread CPU time in the warm replay, respectively. Both
produce the reference SPORT stream and load 3,562 cached artifacts.
In the following consecutive JACK runs, both clients receive all 61 MIDI
events at 44.1 kHz and 64 frames. Render and callback run with `SCHED_RR`
priorities 1 and 20.

| Build | Render p99 (ms) | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: |
| Control | 2.020 | 533 | 4,425 |
| Mapped stack frames | 1.897 | 386 | 4,471 |

An earlier integrated run received 60 of 61 sent events during 362 client
XRuns. The paired runs still miss audio periods and exceed the reserve
target of about 0.73 ms. Live qualification remains open.

### Native instruction profiling and retirement trials

Map sampled host instruction addresses to the entry points and symbol
sizes of their AOT objects. Over the two-kit replay after the first two
host seconds, generated code accounts for 62.6% of sampled user cycles.
The 32 most sampled objects account for 42.5% of all samples. Within the
generated code, memory instructions and comparisons account for 23.4%
and 14.5% of all samples, respectively. Several of the most sampled sites
compare an effective address with the selected RAM window's bounds.

The first four trials rebuild 256 hot AOT objects each. All reproduce the
timestamped SPORT stream and reach the reference guest cycle and PC.

| Trial | Control CPU time (s) | Trial CPU time (s) | Trial host instructions (billions) |
| --- | ---: | ---: | ---: |
| Publish relative cycle progress at callbacks and native exits | 12.77–13.00 | 12.52–12.68 | 115.308 |
| Linear pointer updates when the circular length is zero | 12.77–13.00 | 12.64–12.80 | 114.550 |
| Cache ASTAT in native code | 12.66–13.17 | 12.79–12.92 | 114.418 |
| Cache ASTAT and R0–R7 in native code | 12.66–13.17 | 14.10–14.11 | 125.526 |

The controls retire 114.504 billion host instructions. Flushing and
reloading the full data register set around observable operations increases
both CPU time and retired instructions in this workload.

### Stack frames inside guarded instruction runs

The direct RAM table trial indexes 4 KiB pages with separate read and
write permissions. It keeps the live DMA access bounds and sends partial
pages through the scalar memory path. The alternative includes `LINK`
and `UNLINK` in guarded instruction runs. A stack access that requires
the scalar path retires the preceding instructions before retrying the
frame operation. A fault test observes the completed prefix at its exact
guest PC and cycle and verifies the first stored word.

| Trial | Thread CPU time (s) | Retired host instructions (billions) |
| --- | ---: | ---: |
| Control, two runs | 13.12–13.22 | 114.504 |
| Direct RAM page table, all artifacts rebuilt | 13.10–13.22 | 120.562 |
| Guarded stack frames, 248 hot artifacts rebuilt | 12.20–12.43 | 110.886 |

All six runs load 3,562 artifacts, reproduce the timestamped SPORT stream
byte for byte, and stop at the same guest cycle and PC. The branch keeps
guarded stack frames. The replay uses 3.16% fewer retired host instructions
in the trial.

Rebuild all 3,562 AOT artifacts and link the candidate into the release
build. The paired replay uses 13.024 s of thread CPU time and 114.505 billion
host instructions for the control, and 12.425 s and 110.748 billion for the
candidate. That is 4.6% less thread CPU time and 3.3% fewer retired host
instructions. Both binaries reproduce the full timestamped SPORT stream and
reach guest cycle 5,400,000,008 at the same PC.

In consecutive JACK replays at 44.1 kHz and 64 frames, both builds receive
all 61 MIDI events with zero client input or UART drops. The renderer uses
`SCHED_RR` priority 1 and the callback uses priority 20.

| Build | Render p99 (ms) | Renders over 1.451 ms | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: | ---: |
| Control | 1.925 | 985 | 267 | 4,864 |
| Guarded stack frames | 1.876 | 643 | 420 | 4,238 |

The candidate misses fewer audio periods and has more client XRuns in this
pair. Both runs exceed the approximately 0.73 ms render p99 reserve target.
Live qualification remains open.

### Stack register transfers and cycle guards

Compile the 256 most sampled native blocks with scoped alias metadata for
guest RAM and CPU state. The compiler emits identical objects. Combining
the core and timer deadlines into a single bound changes the native code
but uses the same CPU time in the complete replay.

Another trial groups stack pushes and pops with neighboring instructions.
It admits ordinary register transfers and checks the full mapped range for
a register-list transfer. Observed accesses and faults use the scalar path
after the completed prefix retires. A single pop may use a stable register
view only while its deadline covers the cycle of the pop. A regression test
places the expiry exactly after the first instruction of the group. A
second case checks that a register-list push retains its first word and
faults at the correct PC and cycle when the second word is unmapped.

| Trial | Thread CPU time (s) | Retired host instructions (billions) |
| --- | ---: | ---: |
| Control, two runs | 12.113–12.301 | 110.748 |
| Combined cycle bounds, 256 hot artifacts rebuilt | 12.206–12.309 | 111.581 |
| Grouped stack register transfers, 256 hot artifacts rebuilt | 11.883–11.888 | 108.627 |

All six runs load 3,562 artifacts and reproduce the timestamped SPORT
stream, guest stop cycle and PC. The paired trial with stack register
transfers uses about 2.6% less CPU time on average.

With both release binaries linked from source and all 3,562 candidate
artifacts rebuilt, the control uses 12.057 s of thread CPU time and
110.748 billion host instructions. The candidate uses 11.738 s and
108.617 billion. Thread CPU time falls by 2.6% and retired instructions by
1.9%. The complete timestamped SPORT output and guest stop match.
After sharing stack lowering between the scalar and guarded paths, rebuild
all 3,562 artifacts again. Every ELF payload matches the measured build,
and the replay reproduces the reference SPORT output and guest stop.
A second paired run uses 12.729 s of thread CPU time for the control and
12.413 s for the final build, a reduction of 2.5%.

At 44.1 kHz and 64 frames, both JACK runs receive all 61 MIDI events with
zero client input or UART drops. Both use renderer priority 1 and JACK
callback priority 20 under `SCHED_RR`.

| Build | Render p99 (ms) | Renders over 1.451 ms | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: | ---: |
| Control | 2.033 | 574 | 316 | 4,333 |
| Grouped stack register transfers | 1.847 | 239 | 335 | 3,994 |

The candidate reduces the count of renders above the period budget and
the count of missing audio periods. This run has more client XRuns. The
render p99 exceeds the 1.451 ms period and the approximately 0.73 ms reserve
target. Live qualification remains open.

A repeat with the final build receives all 61 MIDI events and records zero
client input or UART drops. It measures 2.031 ms render p99, 1,071 client
XRuns and 3,986 missing audio periods. The variation in p99 and XRuns
persists across runs with identical generated code. A subsequent control
with a silent stereo JACK client receives the same 61 MIDI events, with
zero XRuns in the client and recorder and zero recorder errors.

A separate warm run with no MIDI input reaches the same requested cycle
limit in 8.860 s of thread CPU time and retires 89.907 billion host
instructions. Its 998,264 post-boot SPORT records contain zero sample
words with nonzero values. The two-kit replay adds about 2.88 s of CPU
time. Starting from the two-kit AOT cache, the first silent run compiles
30 additional native blocks.

Sample user-mode cycles after the first two host seconds in each workload.
Generated code accounts for 55.7% of samples in the silent run and 62.2%
in the two-kit replay. The two most sampled native entries in the silent
run account for 15.6% of its samples and 8.3% in the two-kit replay.
Both hot entries execute during silence and playback.

### Native branch targets and transfer event checks

Give known conditional and direct branch targets their own guarded entries.
Control can reach these entries from within an existing native block or
when execution resumes at the target. The scalar path still handles shorter
cycle and instruction budgets and observable memory accesses.

A separate prototype guards a larger region with forward branches and
commits guest progress at its exits. Its extra native instructions cost
more than the smaller guarded entries in this replay. It uses the same
scalar retry contract for memory accesses that require callbacks.

When Blackfin resolves an uncovered native entry, the resolver path already
checks pending interrupts and the timer. The native entry can use that
check. The core still checks entries already covered by an installed image,
honors a resolver's yield, and handles timer wakeups after IDLE.

| Trial | Control CPU time (s) | Trial CPU time (s) | Control host instructions (billions) | Trial host instructions (billions) |
| --- | ---: | ---: | ---: | ---: |
| Guarded branch targets, 256 hot artifacts rebuilt | 12.18–12.81 | 11.94–12.32 | 108.617 | 107.802 |
| Larger regions with forward branches, 256 hot artifacts rebuilt | 12.18–12.81 | 12.52–13.01 | 108.617 | 111.736 |
| One event check on resolved transfers | 12.17–12.46 | 12.21–12.28 | 108.617 | 107.182 |

Every replay loads 3,562 artifacts, reproduces the timestamped SPORT
stream, and reaches the same final guest cycle and PC. The event-check
trial reuses the control's generated artifacts.

Link both changes into the release build and rebuild all 3,562 native
artifacts. In the paired full replay the control uses 12.328 s of thread CPU
time and retires 108.617 billion host instructions. The candidate uses
12.077 s and retires 106.665 billion, reductions of 2.0% and 1.8%. Both
produce the reference SPORT stream and stop at guest cycle 5,400,000,008
with the same PC.

Both builds receive all 61 MIDI events with no client input or UART drops
in the paired JACK run at 44.1 kHz and 64 frames. The renderer and callback
use `SCHED_RR` priorities 1 and 20.

| Build | Render p99 (ms) | Renders over 1.451 ms | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: | ---: |
| Control | 1.749 | 606 | 611 | 3,959 |
| Guarded targets and one event check | 1.784 | 456 | 586 | 3,938 |

Live qualification remains open. The render p99 exceeds both the period
budget and the approximately 0.73 ms reserve target.

On a separate JACK server with a software clock at the same rate and
period, the candidate receives all 61 MIDI events and records 218 client
XRuns, 938 missing audio periods and 1.749 ms render p99. The renderer
uses real-time priority 1 and the JACK callback uses the normal scheduler
on this server. This run measures the software-clock graph separately from
the playback device.

Repeat the playback-device run with the JACK engine, emulator callback,
capture clients, and renderer pinned to four separate physical cores.
All 61 MIDI events arrive with no client input or UART drops. The run
records 670 client XRuns, 3,841 missing audio periods and 1.817 ms render
p99. The JACK engine's original affinity is restored after the run.

### Callback windows and block publication

Record callback entry, MIDI publication, render start, PCM completion
and queue disposition with a monotonic host clock. The playback-device
tests use 44.1 kHz and 64 frames, with the JACK engine, emulator callback,
capture clients and renderer on separate physical cores. All three runs
receive all 61 MIDI events. The engine's original CPU affinity is restored.

| Run | Callback interval p1 / p50 (µs) | Render p99 (ms) | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: | ---: |
| Regular playback, first run | 950 / 1,183 | 1.955 | 668 | 3,906 |
| One extra output period, diagnostic | 932 / 1,034 | 1.961 | 435 | 374 |
| Regular playback, second run | 940 / 1,023 | 1.853 | 380 | 4,122 |

In the regular runs, 3,282 and 3,509 blocks took less than the nominal
1.451 ms to render but exceeded the actual window between MIDI publication
and the next callback's audio check. The PCM tail after guest execution
takes a median of 16 µs in both runs. The audio queue never fills.

The delay trial shifts only presentation by 64 frames. It measures the
effect of an extra output period with the same render schedule and MIDI
timestamps. Audio gaps and client XRuns still occur. Live qualification
continues to use the regular playback timing.

A separate trial defers the renderer's short real-time watchdog sleeps
to idle periods when possible. It moves the count of sleeps before a
render from 220 to 7 and records 198 sleeps while waiting for a period.
The two runs measure 2.036 and 2.122 ms render p99, respectively. The
trial receives 60 of the 61 sent MIDI events and records 1,068 XRuns.
These results give no basis for changing the watchdog schedule.

Use the two recorded callback traces to estimate the required CPU margin.
Model a single renderer starting as soon as its input and the previous
render allow. Scale only the recorded guest execution durations and keep
the PCM tail and callback timestamps fixed. With the measured durations,
the model counts 3,894 and 4,111 late blocks. At 1.25 times guest throughput
it counts 1,357 and 1,486, and at twice guest throughput it counts 79 and 83.
The estimate isolates render deadlines on those traces. JACK XRuns are
separate runtime measurements.

### Native mapped-memory branch layout

Favor mapped RAM on a successful page lookup and the direct-access path
when a load or store falls outside the live observer range. The same
permission, bounds and observation checks run before a direct access.
Keep the existing layout for selecting among the linear RAM windows.

| Trial | Thread CPU time (s) | Retired host instructions (billions) |
| --- | ---: | ---: |
| Control, three runs | 11.783–12.128 | 106.665 |
| Mapped-memory branch layout, two runs | 11.423–11.686 | 106.310 |
| Additional LLVM global value numbering | 12.412 | 106.868 |
| Aggressive LLVM machine code generation | 12.251 | 106.665 |

Each trial rebuilds the 256 most sampled native objects. All runs load
3,562 artifacts and reach the reference guest stop with byte-identical
timestamped SPORT output. In the final pair the layout trial uses 2.7%
less thread CPU time.

Rebuild all 3,562 objects and run the complete replay with the release
binaries. The control uses 11.859 s of thread CPU time and the candidate
uses 11.342 s, a reduction of 4.4%. Retired host instructions are 106.665
and 106.377 billion, respectively. Both reproduce the reference SPORT
stream and reach the same guest cycle and PC.

In the paired playback-device test at 44.1 kHz and 64 frames, both builds
receive all 61 MIDI events with zero client input or UART drops. The JACK
engine, emulator callback, recorder and renderer use separate physical
cores. The renderer uses real-time priority 1 and the emulator callback
uses priority 20.

| Build | Render p99 (ms) | Renders over 1.451 ms | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: | ---: |
| Control | 1.846 | 487 | 431 | 4,089 |
| Mapped-memory branch layout | 1.703 | 292 | 531 | 3,827 |

The candidate misses fewer audio periods and records more XRuns in this
pair. Live qualification and the approximately 0.73 ms reserve target
remain open. The JACK engine's original CPU affinity is restored.

An instrumented release replay samples one in 1,024 attempts to enter
native code. The architectural cycle counter and core timer are both
enabled in all 143,648 post-boot samples. The interrupt latch intersects
the interrupt mask in 623 of those samples. The instrumented run also
reproduces the reference SPORT stream and guest stop.

### Deferred architectural cycle counter

Test a Blackfin build that represents the active architectural counter as
an offset from nominal cycle progress for the duration of a core run.
Guest `CYCLES` reads still latch the high word. The trial publishes the
counter before external callbacks and on return. Core tests check that a
native lookup sees the wrapped count and that a mapped write callback sees
the count at the write. The 21 Blackfin and 13 SR-18 release tests pass.

| Build | Thread CPU time (s) | Retired host instructions (billions) |
| --- | ---: | ---: |
| Control | 11.413–11.582 | 106.377 |
| Deferred counter | 11.569–11.734 | 106.420 |

The paired two-kit replay loads all 3,562 native objects without compiling.
Both builds reach cycle 5,400,000,008 at `0xffa0a184` and produce an identical
timestamped SPORT stream. Deferral increases mean CPU time by 1.3%. Keep the
current counter updates.

Repeat with four smaller changes. Each trial recompiles the 256 hottest
native objects from the same control set. The replay loads all 3,562 objects
and matches the guest stop and the full SPORT stream in every run.

| Trial | Control CPU time (s) | Trial CPU time (s) | Trial host instructions (billions) |
| --- | ---: | ---: | ---: |
| Favor the enabled counter path | 11.254–11.693 | 11.301–11.460 | 106.368 |
| Favor the timer path with no expiry | 11.254–11.693 | 11.520–11.858 | 106.847 |
| Update the upper word only on carry | 11.470–11.508 | 11.550–11.689 | 106.434 |
| Select a zero increment when the counter is disabled | 11.470–11.508 | 11.474–11.534 | 106.177 |

The branch layout and zero-increment results overlap the controls. The
timer and carry trials increase mean CPU time. Keep the current lowering.

### Live cost after program selection

Use the release control build at 44.1 kHz and 64 frames. Pin the JACK
engine, emulator callback, capture clients and renderer to four physical
cores. The renderer uses `SCHED_RR` priority 1 and the emulator callback
uses priority 20. Filter the same replay to measure idle operation, the
SysEx that enables Program Change (property 60), and the bank and program
messages for the drum and bass channels. The single-kit runs send the
selection at the same frame. Every scheduled MIDI message reaches the
emulator, with zero client input drops and zero dropped UART bytes.

| Messages sent | Received | Render p99 (ms) | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: | ---: |
| Idle | 0 | 1.607 | 251 | 429 |
| Enable Program Change only | 1 | 1.605 | 407 | 483 |
| Bank and Program Change without enable | 12 | 1.403 | 247 | 230 |
| Enable and select DarkKit2 (013), no notes | 7 | 1.616 | 474 | 3,776 |
| Enable and select Rock14 (067), no notes | 7 | 1.718 | 253 | 3,891 |
| Enable and select both kits, no notes | 13 | 1.788 | 196 | 3,971 |
| Full two-kit stereo replay | 61 | 2.142 | 846 | 3,832 |

Each enabled kit selection reproduces thousands of missed render deadlines
with no Note On messages. The full replay produces nonzero audio in both
recorded channels. Capture discontinuities leave digital equivalence
unverified. JACK returns to its original CPU affinity at the end of each
run. The live acceptance criteria remain open.

### Factory effect load with silent voices

Select each factory kit with the same bank and program messages as the
single-kit JACK tests. Send only bank, program and effect controls. In
separate offline runs, bypass each master effect with its firmware
property or bypass all three. Run
each case to guest cycle 2,400,000,000 with a warm native cache. The
measurements include the same two-second guest boot in every case.

| Control | DarkKit2 host instructions (billions) | Rock14 host instructions (billions) |
| --- | ---: | ---: |
| Factory | 46.795 | 47.031 |
| Reverb bypassed | 43.919 | 43.944 |
| Compressor bypassed | 46.802 | 46.996 |
| EQ bypassed | 45.656 | 45.865 |
| All master effects bypassed | 42.621 | 42.662 |

The idle control retires 41.965 billion host instructions. The reverb
accounts for 60% of the increase on DarkKit2 and 61% on Rock14. EQ
accounts for a smaller increase in each kit. Bypass is a diagnostic
condition. Live qualification uses the factory settings.

Count guest instructions and sample host cycles from guest cycle
1,200,000,000 until the requested stop. The instrumented build also
produces the reference timestamped SPORT stream in the two-kit replay.

| Control | Retired guest instructions (millions) | Host cycles estimated from samples (billions) |
| --- | ---: | ---: |
| Idle | 610.058 | 6.753 |
| DarkKit2 factory | 703.547 | 9.160 |
| DarkKit2 reverb bypassed | 664.171 | 7.206 |
| DarkKit2 all master effects bypassed | 610.058 | 6.652 |
| Rock14 factory | 711.771 | 9.490 |

Native spans starting at `0xffa0a4e0` and `0xffa0a612` account for 334
million sampled host cycles on DarkKit2 and 452 million on Rock14. With
reverb bypassed, the sampler attributes zero cycles to those spans. Their
Blackfin code uses `LSETUP` and repeated fixed-point MACs over the effect
buffers.

Recompile 256 hot AOT objects in each trial. Compare runs of up to 40
guarded instructions within local hardware loops, the same limit for
blocks with multiple standalone DSP products, loop-invariant code motion,
and a single mapped range check for consecutive stack transfers.

| Trial | Thread CPU time (s) | Retired host instructions (billions) |
| --- | ---: | ---: |
| Controls | 11.136–11.849 | 106.377 |
| Longer groups inside hardware loops | 11.271 | 106.103 |
| Longer groups in DSP blocks | 11.179–11.407 | 105.727 |
| Loop-invariant code motion | 11.196 | 106.389 |
| One mapped range for consecutive stack transfers | 11.057–11.094 | 106.344 |

Each full replay loads 3,562 objects, reproduces the complete timestamped
SPORT stream, and stops at cycle 5,400,000,008 at `0xffa0a184`. In the
silent DarkKit2 replay, two runs with longer DSP groups retire 46.594
billion host instructions compared with 46.795 billion for the controls.

Run both the stack-range and longer-DSP candidates over the full stereo
replay at 44.1 kHz and 64 frames, bracketed by two controls. Every run
receives all 61 MIDI events with zero client input or UART drops.

| Build | Render p99 (ms) | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: |
| Control, first run | 1.502 | 187 | 3,911 |
| One mapped range for consecutive stack transfers | 1.544 | 311 | 3,879 |
| Longer groups in DSP blocks | 1.630 | 271 | 3,923 |
| Control, last run | 1.491 | 178 | 3,935 |

Both trials increase render p99 and client XRuns in this sequence. Keep
the existing renderer and Blackfin compiler for the preview. The live
acceptance gate remains open.

### JACK callback wake-up and audio deadlines

Time the JACK callback through its final clock publication, including any
notification of the renderer. Replay both kits at 44.1 kHz and 64 frames
without routing the test playback to the monitor
outputs. All runs below receive all 61 MIDI events with zero input and
UART drops.

| Handoff | Callback p99 (µs) | Client XRuns | Missing audio periods |
| --- | ---: | ---: | ---: |
| Wake inside the callback, first control | 1,316 | 529 | 3,757 |
| Wake inside the callback, engine on the USB interrupt core | 1,330 | 624 | 3,824 |
| Renderer polls with short sleeps | 7 | 6 | 3,893 |
| Renderer polls continuously | 4 | 8 | 4,061 |
| Wake inside the callback, last control | 1,384 | 898 | 4,628 |
| Wake after signaling the JACK graph | 8 | 19 | 2,874 |

With the engine on the USB interrupt core, frame publication and wake-up
take more than 500 µs in 830 periods. Both polling runs keep callback
times below 500 µs. The JACK server log attributes the errors to unfinished
graph clients. The trial that moves the wake out of the graph uses JACK's
process thread API and calls `jack_cycle_signal` before waking the renderer.
[JACK process thread API](https://jackaudio.org/api/group__NonCallbackAPI.html)

Use the short sleep in the renderer and publish with one atomic store
from the callback. Two release runs at `SCHED_RR` priorities 1 and 20
record 17 and 43 client XRuns and 4,035 and 3,429 missing audio periods,
respectively. All 13 release tests pass. The complete offline replay
loads 3,562 native objects, reaches the reference guest stop and
reproduces the timestamped SPORT stream byte for byte. The live
benchmark uses one output period.

Additional output periods reduce the number of blocks that miss their
presentation time. Polling with two output periods records two XRuns
and 21 missing periods. Polling with three records 67 XRuns and zero
missing periods. Waking after the graph signal with two output periods
records zero XRuns and 156 missing periods. The two-period experiments
also put several isolated kit attacks beyond 5 ms at the JACK output,
at a −80 dBFS detection threshold. These trials leave the one-period
output timing in the release build.

The synchronous JACK trial at the original 64-frame rate and depth
records two XRuns and 3,285 missing periods. The measured p99 render
time is 2.292 ms. Restore the original engine mode after the run.

A deadline model reuses the callback timestamps and PCM processing times
from the short-sleep trial and scales only guest execution durations.
It predicts 20 late blocks at 1.5 times guest throughput and three at
twice throughput. The model estimates audio deadlines on that recorded
timeline. The live test still requires a fresh stereo replay.

### Native arithmetic flags and saturation

Test how Blackfin lowers signed overflow and unsigned carry to host flags.
For saturation, express the permitted result as one unsigned interval.
Compare a branch that sends out-of-range values to the clamp with a
conditional selection of the clamped value. Each trial recompiles 256
hot blocks and runs the complete factory-kit replay at the original guest
clock. Both kits retain their factory effects.

| Trial | Thread CPU time (s) | Host instructions (billions) |
| --- | ---: | ---: |
| Control during the first compilation batch | 13.690–13.891 | 106.377 |
| Overflow intrinsics for arithmetic flags | 13.641 | 106.102 |
| Saturation with one range check and conditional selection | 13.617 | 106.098 |
| Saturation with a branch to the clamp | 13.437 | 105.482 |

Repeat the saturation branch after compilation has finished. Compare
two other changes in the same sequence. The board trial skips watch
updates for consecutive L1 spans with an empty SDRAM instruction
window. The native entry trial uses a private caller-saved register
convention and rebuilds all 3,562 objects.
[Clang calling conventions](https://releases.llvm.org/19.1.0/tools/clang/docs/AttributeReference.html#preserve-none)

| Trial | Thread CPU time (s) | Host instructions (billions) |
| --- | ---: | ---: |
| Control | 11.416–11.479 | 106.377 |
| Skip redundant instruction-watch updates | 11.413–11.512 | 106.414 |
| Saturation with a branch to the clamp | 11.335–11.497 | 105.482 |
| Caller-saved native entry convention | 11.548–11.595 | 104.809 |

Combine the overflow intrinsics and the branch to the clamp. After
rebuilding all 3,562 objects, the two control runs use 11.376–11.574 s
of CPU time and retire 106.377 billion host instructions. The combined
build uses 11.238–11.359 s and retires 105.097 billion instructions.
Mean CPU time falls by 1.5%, and retired host instructions fall by 1.2%.
Every replay produces the reference timestamped SPORT stream byte for
byte and stops at guest cycle 5,400,000,008 at `0xffa0a184`.

Repeat the comparison on JACK at 44.1 kHz and 64 frames. Capture both
stereo float outputs and the actual JACK timestamp and bytes of each MIDI
packet. Compare each recorded period with the offline render at its frame
number. All four runs receive 61 MIDI messages with zero JACK input or
UART drops and zero preparation periods.

| Run | XRuns | Missing periods | Render p99 (ms) | Differing periods | Silent differences | Capture clock discontinuities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 58 | 3,143 | 1.678 | 3,061 / 7,552 | 3,059 | 51 |
| Combined | 8 | 4,218 | 1.893 | 5,241 / 7,576 | 3,906 | 5 |
| Combined repeat | 16 | 3,985 | 1.820 | 3,721 / 7,575 | 3,720 | 16 |
| Control repeat | 37 | 3,574 | 1.601 | 3,336 / 7,567 | 3,335 | 35 |

The combined build misses more audio periods and raises render p99 in both
comparisons. Keep the current arithmetic lowering. Clock discontinuities
also break the correspondence between some recorded frames and the offline
timeline. The bitwise comparison is a strict continuity check and cannot
assign a cause to those sample differences.

The checked-in `sr18-jack-probe` and `sr18-jack-reference` now accept the
two-kit replay. A separate run with these tools sends and receives all 61
messages with zero MIDI and UART drops. The emulator reports 51 XRuns and
4,317 missing periods at a render p99 of 1.940 ms. The verifier flags 6,125
of 7,711 recorded periods, 4,053 of them silent, and 34 discontinuities on
the capture clock. Live qualification remains open.

The verifier accepts a contiguous reference capture of 7,800 periods and
flags one differing period after flipping one sample bit. All 13 CTest
checks pass, including firmware boot and memory DMA.

### Native transfer lookup and code bank versions

The user-cycle profile samples the dependent loads of the installed image,
its first variant and its entry address on Blackfin's transfer path. The
SR-18 lookup callback also follows each cached block's version pointer.
Try a single unsigned range check for the primary span and then a separate
trial that embeds the primary variant in the native image. On the board
side, read the version directly from the code bank. Only the SDRAM
prefix and L1 instruction RAM can carry a verified version. Deferred DMA
writes to SDRAM start above that prefix. The final variant selects the
bank using the PC and uses a separate resolver when a stop PC is set.

Compare each variant in an A/B/B/A sequence. All runs load 3,562 artifacts
with no new compilation and reproduce the complete timestamped SPORT
stream at guest cycle 5,400,000,008 and PC `0xffa0a184`.

| Trial | Control CPU time (s) | Trial CPU time (s) | Trial host instructions (billions) |
| --- | ---: | ---: | ---: |
| Unsigned range check for the primary span | 11.274–11.769 | 11.405–11.553 | 107.816 |
| Primary variant stored inline | 11.331–11.392 | 11.469–11.609 | 106.543 |
| Direct code bank version | 11.377–11.474 | 11.221–11.328 | 105.816 |
| Select the bank from the PC and specialize the stop check | 11.428–11.431 | 11.255–11.292 | 105.586 |

The first three comparisons use controls with the current lookup and
106.377 billion retired host instructions. The final comparison uses the
direct code bank version as its control. Both Blackfin layout trials add
host instructions and show no CPU-time improvement.

Compare the PC-based code bank lookup with the current build on JACK at
44.1 kHz and 64 frames. Use renderer priority 1, JACK callback priority 20,
and the same thread placement in all four runs. The emulator receives all
61 MIDI messages in each run with zero input drops, dropped UART bytes or
on-demand preparations. Restore the JACK engine's original CPU affinity
after the run.

| Run | Client XRuns | Missing periods | Render p99 (ms) | Differing periods | Silent differences | Capture clock discontinuities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 34 | 3,810 | 1.735 | 6,747 / 7,566 | 3,542 | 29 |
| PC-based version lookup | 9 | 4,138 | 1.857 | 6,407 / 7,575 | 3,874 | 7 |
| PC-based version lookup repeat | 32 | 3,769 | 1.851 | 3,508 / 7,567 | 3,506 | 31 |
| Control repeat | 51 | 3,510 | 1.899 | 3,426 / 7,559 | 3,425 | 55 |

The candidate reduces client XRuns in this sequence. Render p99 overlaps
the controls, and the mean missing-period count rises by about 294. The strict
stereo comparison fails every run. Keep the current lookup for live use.

### Publishing stereo PCM before the end of the render period

Keep the JACK period at 64 frames. For a delay of less than one period,
prepend that many silent PCM frames to the stream after activation. Split
each firmware render at the point where it can fill the next output block.
Convert and publish the available PCM there, then render the rest of the
period. Keep MIDI timestamps, firmware clock and the order of SPORT samples.
The offline comparison inserts the same fixed PCM delay. The reported
render p99 covers both parts of the firmware work.

Replay DarkKit2 and Rock14 using DIN MIDI timing. All four runs receive
61 MIDI events with zero input drops, dropped UART bytes and on-demand
preparations.

| Extra output frames | Client XRuns | Missing periods | Render p99 (ms) | Differing periods | Silent differences | Capture clock discontinuities |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 92 | 2,369 | 1.771 | 2,155 / 7,543 | 2,150 | 98 |
| 32 | 53 | 233 | 1.782 | 3,065 / 7,566 | 238 | 75 |
| 48 | 85 | 87 | 1.896 | 88 / 7,547 | 84 | 84 |
| 64 | 13 | 209 | 1.853 | 208 / 7,575 | 208 | 10 |

Repeat the two-kit test with virtual MIDI packet timing on an isolated
synchronous JACK dummy server. Both captures have continuous frame stamps.
With 28 extra frames, the emulator reports nine XRuns and 381 unavailable
periods. All 342 differing captured blocks are silent. With 48 extra
frames, it reports ten XRuns and 50 unavailable periods. All 26 differing
captured blocks are silent. Both runs receive all 61 messages and drop
zero UART bytes. Stereo samples in the other blocks match bit for bit.

Run the 64-offset dry-pad fixture on the physical JACK server with packet
timing and 28 extra frames. All 132 MIDI events arrive with zero host and
UART drops. The emulator records 14 XRuns, 110 unavailable periods and a
1.374 ms render p99. The capture has 12 clock discontinuities. In windows
with continuous timestamps and a quiet pre-roll, 61 attacks are detected
between 209 and 217 frames after Note On. The remaining windows prevent a
live p99 measurement. The uninterrupted offline reference detects all 64
attacks, including one at 244 frames, and its p99 is 5.147 ms.

Alternatively, convert stereo PCM in four-frame input batches during a
single uninterrupted firmware render per JACK period. This makes PCM
available before the end of the render without an intermediate guest
cycle deadline. Repeat the two-kit packet replay with the physical JACK
engine and emulator callback on the same host CPU. All four runs receive
all 61 events with zero input drops, dropped UART bytes and preparations.

| PCM publication | Extra output frames | Client XRuns | Missing periods | Render p99 (ms) |
| --- | ---: | ---: | ---: | ---: |
| Split firmware render | 28 | 8 | 403 | 1.771 |
| Four-frame PCM batches | 28 | 9 | 520 | 1.827 |
| Four-frame PCM batches | 16 | 30 | 1,290 | 1.902 |
| Split firmware render repeat | 28 | 25 | 435 | 1.731 |

The additional PCM delay reduces deadline misses. Four-frame batching
misses more periods at the same delay. The live acceptance gate remains
open. The JACK engine's CPU affinity is restored after the trials.

### Shared RAM checks and cached L1 transfers

Use one mapped RAM check for nearby loads from the same unchanged base
register in a guarded run. The check covers alignment, the full address
span, and any DMA observer. When it fails, execution resumes with scalar
loads at the first instruction of the span after retiring the preceding
instructions. In the full two-kit replay, the trial rebuilds 256 artifacts.
It changes 45 artifacts and shrinks them by 19,896 bytes in total. The
original artifact inventory is held fixed across the comparisons.

Also cache resolved Blackfin entries in the L1 instruction banks. A hit
requires the same memory revision and a clean board deadline and code
state. Writing L1 instructions or replacing a prepared image invalidates
the cache. The core still checks interrupt eligibility at transfers, and
the board still resolves targets outside L1. A second variant rejects
addresses outside L1 before the cache check and derives the primary span
from the cached variant.

| Trial | Control CPU time (s) | Trial CPU time (s) | Trial host instructions (billions) |
| --- | ---: | ---: | ---: |
| Shared RAM check | 11.374–11.408 | 11.438–11.520 | 106.185 |
| Cached L1 transfers | 11.640–11.706 | 11.501–11.523 | 108.913 |
| Cached L1 transfers with address filter | 11.498–11.513 | 11.343–11.597 | 107.134 |

All runs load the same 3,562-entry working set with zero compilation,
produce the byte-for-byte SPORT stream and end at guest cycle
5,400,000,008 at `0xffa0a184`. The controls retire 106.378 billion host
instructions. The shared RAM check reduces code size without improving
CPU time in this comparison. The first L1 variant saves about 1.4% of
thread CPU time in its paired runs. The address-filter variant overlaps
its controls.

The first L1 variant passes all 26 loader and board tests, including the
test that writes already executed code via DMA in both L1 and SDRAM.
Compare that variant with the control at 44.1 kHz and 64 frames. All four
runs receive 61 MIDI messages with zero input drops, dropped UART bytes,
or on-demand preparations. The renderer runs at priority 1 and the JACK
callback at priority 20.

| Run | Client XRuns | Missing periods | Render p99 (ms) | Differing periods | Silent differences | Capture clock discontinuities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 33 | 3,824 | 1.808 | 6,296 / 7,572 | 3,579 | 45 |
| Cached L1 transfers | 20 | 3,897 | 1.838 | 3,627 / 7,576 | 3,627 | 21 |
| Cached L1 transfers repeat | 21 | 3,981 | 1.779 | 4,347 / 7,575 | 3,707 | 24 |
| Control repeat | 24 | 4,031 | 1.878 | 5,147 / 7,569 | 3,783 | 22 |

The cache variant reduces the client XRun count in this sequence. The
missing-period counts and render p99 overlap the controls. All four runs
have capture clock discontinuities and fail the strict stereo comparison.
These results give no basis for adopting the additional lookup cache. The
JACK engine's original CPU affinity was restored.

### Blackfin hardware loop grants

Blackfin can execute several complete turns of a straight-line hardware
loop with one deadline and instruction-budget check. Direct RAM accesses
still check their addresses. An observed or unmapped access retires the
completed turns and the preceding instructions, then resumes at the exact
guest PC. The emulator uses the public Core and Memory interfaces.

Rebuild all 3,562 AOT artifacts for firmware 1.02 and replay DarkKit2 and
Rock14 in two alternating pairs. All runs load the 3,562 artifacts with
zero on-demand compilation, reproduce the timestamped SPORT stream byte
for byte and reach cycle 5,400,000,008 at `0xffa0a184`.

| Build | Thread CPU time (s) | Host instructions (billions) |
| --- | ---: | ---: |
| Control | 11.326 | 106.377 |
| Hardware loop grants | 11.346 | 105.882 |
| Hardware loop grants repeat | 11.430 | 105.882 |
| Control repeat | 11.288 | 106.377 |

The full firmware replay retires 0.47% fewer host instructions. Mean
thread CPU time rises 0.71% in these pairs. On the standalone core, FIR,
FFT, checked copy and FIR with interrupts take 21–30% less time.

Repeat the two-kit replay over JACK at 44.1 kHz and 64 frames with
`SCHED_RR` renderer priority 1 and callback priority 20. Every run receives
all 61 messages with zero MIDI input drops, UART drops or on-demand
preparations. Compare the captured stereo periods against the offline
reference using the recorded MIDI timestamps.

| Run | Client XRuns | Missing periods | Render p99 (ms) | Differing periods | Silent differences | Capture clock discontinuities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 26 | 3,971 | 1.832 | 6,750 / 7,570 | 3,690 | 22 |
| Hardware loop grants | 21 | 3,901 | 1.794 | 6,753 / 7,573 | 3,643 | 24 |
| Hardware loop grants repeat | 27 | 3,790 | 1.565 | 6,750 / 7,571 | 3,523 | 25 |
| Control repeat | 20 | 3,868 | 1.778 | 6,755 / 7,575 | 3,616 | 22 |

Both candidate runs exceed the 1.451 ms render budget at p99. The stereo
comparison fails in all four runs. The live gate remains open. JACK
returns to its original CPU affinity at the end of the comparison.

### Direct RAM views across hardware loop turns

The private Blackfin trial binds a host RAM view for the complete address
range of a hardware-loop grant. The compiler derives the range from
linear pointer updates. For a DAG index with a circular buffer, the
grant requires that the admitted turns stay before the wrap. Unmapped,
unaligned or observed accesses take the existing precise path.

The second variant keeps the ordinary mapped loop as a fallback for
short grants or when a direct view cannot be used. After proving both
accesses direct, it can also execute a parallel packet with a store
followed by a load. The third variant recognizes runs of zero word
stores and clears the proven RAM views in four-word chunks. This uses
the same guest loop count, instruction count and cycle progress.

Rebuild the 384 most frequently sampled AOT artifacts for each variant.
In each alternating pair, pin the replay to logical CPU 3. Every run
loads 3,562 artifacts with zero on-demand compilation, reproduces the
timestamped SPORT stream byte for byte and stops at guest cycle
5,400,000,008 at `0xffa0a184`.

| Variant | Control CPU time (s) | Trial CPU time (s) | Control host instructions (billions) | Trial host instructions (billions) |
| --- | ---: | ---: | ---: | ---: |
| One RAM view per access range | 11.215–11.414 | 11.438–11.565 | 105.879 | 106.613 |
| Views with a fallback to checked loops | 11.112–11.252 | 11.148–11.161 | 105.879 | 105.743 |
| Four-word clear added to the second variant | 11.099–11.617 | 11.308–11.354 | 105.743 | 105.705 |

The first variant lowers the standalone checked copy from 14.52 to
10.04 ms and FIR from 63.88 to 60.41 ms. Its firmware replay uses more
CPU time. The second variant lowers the standalone FIR from 64.55 to
59.10 ms. The narrower firmware trials retire fewer host instructions,
with CPU times inside their paired control ranges. The full kernel
checks reproduce output and progress for all three variants, including
13,209 interrupts in K6.

Run the four-word clear variant and the release control over JACK at
44.1 kHz and 64 frames with the same MIDI schedule and CPU affinity.
The renderer uses `SCHED_RR` priority 1 and the callback priority 20.
Each run receives all 61 MIDI events with zero input drops, UART drops
or on-demand preparations. The stereo comparator uses the recorded
MIDI timestamps and the release build as the reference.

| Run | Client XRuns | Missing periods | Render p99 (ms) | Differing periods | Silent differences | Capture clock discontinuities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Release control | 7 | 4,037 | 1.783 | 6,754 / 7,575 | 3,740 | 8 |
| Four-word clear | 4 | 3,989 | 1.745 | 6,757 / 7,578 | 3,768 | 5 |
| Four-word clear repeat | 25 | 3,833 | 1.762 | 6,753 / 7,570 | 3,640 | 21 |
| Release control repeat | 20 | 3,803 | 1.490 | 6,754 / 7,575 | 3,552 | 24 |

Both candidate runs exceed the 1.451 ms render budget at p99 and fail
stereo continuity. Their render p99 and missing-period counts fall
within the control ranges. Keep these variants as private trials. JACK
returns to its original CPU affinity after the comparison.

### Linked native regions from MIDI preparation

Join the most frequent firmware transfers into disjoint native spans.
Branches within a region share one native entry and the same guest cycle
and instruction budgets. Check the firmware bytes against the instruction
bank versions when entering a region, and request a yield if a write
invalidates its code.

In the private comparison, the five largest regions cover 50 entries.
Compiling them once takes 10.44 s. Warm runs load their native objects
in 4.25–4.33 ms. The prototype control uses the same executable and
region lookup with an empty plan. The release control uses the original
single-block path.

| Prepared regions | Thread CPU time (s) | Host instructions (billions) |
| --- | ---: | ---: |
| Release control | 11.248 | 105.879 |
| Prototype control | 11.480–11.617 | 108.419 |
| One region, 3 entries | 11.457 | 108.596 |
| Three regions, 8 entries | 11.291–11.328 | 107.329 |
| Five regions, 50 entries | 10.561–10.704 | 101.302 |

The five-region runs use 5.5% less CPU time on average than the release
control. All runs reach cycle 5,400,000,008 at `0xffa0a184`, reproduce the
timestamped SPORT stream byte for byte and compile zero firmware blocks
during warm execution.

The integrated JACK preparation records transfers during the MIDI
rehearsal and selects groups before activation. It uses the Blackfin
compile and load interfaces for linked spans. Region artifacts are cached
separately from the single-block artifacts. The rebuilt core reproduces
the same complete offline SPORT stream both with individually compiled
blocks and when loading all five regions. The final single-block replay
retires 105.170 billion host instructions with all 3,562 blocks loaded
from the cache.

At 44.1 kHz and 64 frames, compare the regular executable with and
without MIDI rehearsal. Both rehearsal runs form five regions. The
second run reuses the same five AOT files without rewriting them. All
four runs receive the 61 MIDI events with zero input drops, UART drops
or on-demand preparations. The JACK engine returns to its original CPU
affinity after the comparison.

Recompute the stereo comparison using the emulator's reported first JACK
frame as the cycle origin. The capture probe starts later. Its first
frame caused a time offset in the original comparison.

| Run | Client XRuns | Missing periods | Render p99 (ms) | Differing periods | Silent differences | Capture clock discontinuities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 3 | 4,047 | 1.742 | 3,791 / 7,578 | 3,791 | 3 |
| Rehearsal regions | 18 | 3,465 | 1.613 | 4,292 / 7,574 | 3,331 | 15 |
| Rehearsal regions, warm cache | 18 | 3,528 | 1.430 | 3,351 / 7,576 | 3,350 | 23 |
| Control repeat | 11 | 3,962 | 1.756 | 5,711 / 7,574 | 3,755 | 10 |

The linked regions reduce the mean render p99 and missing-period count
by about 13% in this comparison. Client XRuns increase, and both stereo
captures with linked regions still fail the live continuity check.

A final run of the committed build prepares the same five regions and
receives all 61 MIDI events with zero drops or preparation periods. It
records five client XRuns, 3,481 missing periods and a 1.666 ms render
p99. The comparator reports 3,334 differences in 7,576 stereo periods.
All differing periods are silent in the capture. The capture has three
clock discontinuities. The live gate remains open.

### Blackfin accumulator bounds and vector MAC loops

Compare Blackfin `ee6a5d0` with `7e6c5df` in alternating Release
pairs on logical CPU 3. Both builds load all 3,562 prepared firmware
artifacts without compiling during replay. All four runs stop at guest
cycle 5,400,000,008 at `0xffa0a184`. The entire timestamped SPORT
stream matches byte for byte.

| Build | Thread CPU time (s) | Host instructions (billions) |
| --- | ---: | ---: |
| Control | 11.521 | 105.170 |
| Accumulator bounds and vector MAC | 11.441 | 103.687 |
| Accumulator bounds and vector MAC repeat | 11.298 | 103.687 |
| Control repeat | 11.531 | 105.170 |

The mean thread CPU time and retired host instructions fall by 1.4%.
The same instruction-count reduction occurs in the accumulator-bound
trial without vector reduction. The larger FIR speedup is measured
in the standalone Blackfin benchmarks.

Repeat the replay through JACK at 44.1 kHz and 64 frames with the
same rehearsal. The renderer uses `SCHED_RR` priority 1 and the
callback uses priority 20. Every run receives all 61 MIDI events
without MIDI input or UART drops and compiles no blocks during JACK
playback.

Compare captures against the original core's offline stereo reference.
Use the recorded MIDI timestamps and the emulator's first JACK frame
in each run.

| Build | Client XRuns | Missing periods | Render p99 (ms) | Differing periods | Silent differences | Capture clock discontinuities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 22 | 3,651 | 1.702 | 3,477 / 7,567 | 3,474 | 24 |
| Accumulator bounds and vector MAC | 70 | 2,631 | 1.750 | 2,699 / 7,537 | 2,569 | 64 |
| Accumulator bounds and vector MAC repeat | 12 | 3,173 | 1.670 | 4,367 / 7,575 | 3,037 | 16 |
| Control repeat | 22 | 3,440 | 1.753 | 6,316 / 7,572 | 3,278 | 21 |

The revised runs miss fewer periods and their render p99 overlaps
the control range. Client XRuns, missing periods and stereo
differences leave live qualification open. The JACK engine returns
to its original CPU affinity after the runs.

### Flush when the next stereo block is ready

Before each render, give the live PCM converter the number of frames still
needed by the next JACK block. The converter uses its rational phase to
flush on the first complete SPORT frame that can fill that block. Remaining
samples are converted at the end of the render. The PCM test checks that
the callback fires at the predicted input frame and that the streamed float
samples match the ordinary conversion byte for byte.

Compare the normal output timing at 44.1 kHz and 64 frames on the same
Blackfin build. Both runs receive all 61 two-kit MIDI messages with zero
input drops, UART drops or on-demand preparations.

| PCM publication | Client XRuns | Missing periods | Render p99 (ms) |
| --- | ---: | ---: | ---: |
| At the end of the firmware render | 17 | 3,183 | 1.649 |
| As soon as the block is ready | 8 | 2,680 | 1.678 |

### Callback timing trials with 20 extra output frames

Repeat the two-kit DIN replay with a diagnostic 20-frame prebuffer and
early PCM publication. The two wake methods preserve the same guest MIDI
schedule. All four runs receive 61 MIDI messages with zero input drops,
UART drops or preparation periods.

| Renderer wake | Client XRuns | Missing periods | Render p99 (ms) |
| --- | ---: | ---: | ---: |
| Short sleep | 12 | 420 | 1.782 |
| After JACK graph signal | 17 | 514 | 1.723 |
| After JACK graph signal repeat | 8 | 328 | 1.547 |
| Short sleep repeat | 8 | 487 | 1.698 |

Run the dry-pad fixture with packet timing and waking after the graph
signal. The emulator receives all 132 events without MIDI drops.
The independent capture contains 22,997 periods, three clock
discontinuities and 63 measurable onsets between 201 and 209 frames.
The uninterrupted reference yields 4.739 ms at p99 across all 64 offsets.
The emulator records six XRuns and 91 missing periods. The live p99
and stereo continuity gates remain open.

Separately, let the audio callback check the queue for up to 96 µs when
the requested block is late. Keep the same 20-frame diagnostic prebuffer
and use the regular short-sleep renderer in all four runs.

| Callback queue check | Recovered late blocks | Client XRuns | Missing periods | Render p99 (ms) |
| --- | ---: | ---: | ---: | ---: |
| Immediate | 0 | 3 | 187 | 1.476 |
| Up to 96 µs | 104 | 8 | 217 | 1.630 |
| Up to 96 µs repeat | 106 | 19 | 200 | 1.623 |
| Immediate repeat | 0 | 9 | 249 | 1.606 |

The extra polling recovers some blocks. Its higher XRun counts keep the
repeated check in the diagnostic build.

### Sustained DarkKit2 and Rock14 load

Generate the dense replay with `tools/live_replay.py --dense`. Each kit
alternates four-note groups at 24 ms intervals and holds notes for 45 ms.
The schedule includes 1,200 note pairs, eight overlapping MIDI notes
and setup messages. The UART rehearsal serializes every byte at the
DIN rate. The original 61-event replay is also available.

Rehearse all 7,244 UART bytes and repeat at 44.1 kHz and 64 frames.
Both builds use phase-based early PCM publication and an immediate
audio queue check. Both receive all 2,413 JACK MIDI events with zero
input drops, dropped UART bytes or live preparations.

| PCM prefill | Client XRuns | Missing periods | Render p99 (ms) |
| ---: | ---: | ---: | ---: |
| 0 frames | 22 | 4,391 | 1.997 |
| 20 frames | 10 | 1,588 | 1.862 |

Use the 20-frame prefill for the 64-frame playback profile and its
offline reference. It reduces deadline misses in both replay workloads.
JACK continuity and the render reserve still require qualification.

### Verification of the 64-frame output profile

Run the regular Release executable with the early PCM flush and 20-frame
prefill. The renderer reports `SCHED_RR` priority 1 and the JACK callback
reports priority 20. Each cell in the MIDI column gives received and
scheduled events. The client reports zero input drops, UART drops and
live preparations in all three runs.

| Workload | MIDI | Client XRuns | Missing periods | Render p99 (ms) | Differing stereo periods | Silent differences | Capture clock discontinuities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DarkKit2 and Rock14 | 61 / 61 | 17 | 232 | 1.573 | 205 / 7,575 | 204 | 22 |
| Dense DarkKit2 and Rock14 | 2,413 / 2,413 | 16 | 1,086 | 1.819 | 1,055 / 7,574 | 1,054 | 15 |
| Dry pad at every frame offset | 132 / 132 | 7 | 83 | 1.261 | 3,290 / 22,995 | 72 | 5 |

The 63 measurable dry-pad attacks take 201 to 209 frames from MIDI to
PCM. A missing or discontinuous observation window prevents the all-offset
live p99 calculation. The independent uninterrupted reference measures
4.739 ms at p99. The live acceptance gate remains open.

### Rendering within the reserved MIDI interval

A JACK callback publishes the first free cycle of the virtual MIDI wire
along with the frame count. The renderer starts at most one period early
when queued messages reserve the wire through the period and the existing
one-frame margin. UART timestamps, PCM frame tags and the 20-frame prefill
use the same values as the callback-paced renderer.

Compare two alternating dense DIN pairs at 44.1 kHz and 64 frames with
the same Blackfin build and cached artifacts. The source sends 2,413
events in each run. The emulator reports zero input-queue and UART drops.
The receive counts and the capture clock still reflect JACK XRuns.

| Renderer | Ahead periods | MIDI received | Client XRuns | Missing PCM periods | Render p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Callback paced | 0 | 2,409 | 21 | 1,849 | 2.048 |
| MIDI wire reservation | 453 | 2,413 | 26 | 1,867 | 2.034 |
| MIDI wire reservation | 451 | 2,409 | 22 | 2,151 | 2.212 |
| Callback paced | 0 | 2,409 | 26 | 1,854 | 2.064 |

### Repeated JACK timestamps

A repeated clock position reuses the period's PCM if available. The next
distinct position resumes the same guest clock. The clock test covers two
consecutive repeats, a 32-bit wrap, a forward skip and a backwards reset.

Using Blackfin `9018f4c`, the two-kit capture starts two periods ahead,
receives 60 of 61 messages and records 29 client XRuns, 449 missing
PCM periods and a 1.790 ms render p99. The dense capture starts 432 periods
ahead, receives 2,401 of 2,413 messages and records 35 client XRuns,
1,781 missing PCM periods and a 2.099 ms render p99. Both runs report
zero input-queue drops and zero UART drops. Against the uninterrupted
reference, the two-kit capture differs in 836 of 7,571 periods and the
dense capture differs in 5,225 of 7,565 periods. The live stereo and timing
gates remain open.

### More linked firmware regions for dense MIDI

Use the same firmware 1.02, ROM and dense DarkKit2 and Rock14 MIDI capture
on logical CPU 3 with Blackfin `9018f4c`. The old rehearsal ranks 96 edges
and links up to five regions. The expanded rehearsal ranks 192 edges and
links up to twelve regions of at most twelve spans each. All four replays
produce identical float PCM across 494,208 stereo frames and match all
7,722 guest state samples. No native blocks compile during measurement.

| Rehearsal plan | Total render time (s) | Offline render p99 (ms) | Renders above 1.451 ms |
| --- | ---: | ---: | ---: |
| Five regions | 9.699 | 1.986 | 1,178 |
| Twelve regions | 9.030 | 1.983 | 513 |
| Twelve regions repeat | 9.219 | 2.173 | 735 |
| Five regions repeat | 9.627 | 2.154 | 1,078 |

Trials with sixteen or twenty-four spans per region use 9.086 and 9.035
seconds respectively. Keep the twelve-span bound for native code size.

In a single live pair at 44.1 kHz and 64 frames, the five-region build
receives 2,409 of 2,413 MIDI events and records 31 XRuns, 1,505 missing
PCM periods and a 2.077 ms render p99. The twelve-region build receives
all 2,413 MIDI events and records 41 XRuns, 1,365 missing PCM periods and
a 2.102 ms render p99. Both runs have zero queue drops, UART drops and
live preparations.

Two control runs use the same stereo capture graph and a minimal JACK
client with real-time callback priority 20. The client writes a short
PCM pulse at each received MIDI offset. Its receives are 2,389 and 2,385
events, and it records 136 and 94 XRuns. The source's JACK output buffer
accepts all 2,413 events in each run. The controls show MIDI losses in the
host graph even when the firmware renderer is absent.

An instrumented twelve-region build stores the UART delivery cycle and
value of each accepted input byte in a preallocated buffer and writes the
trace after capture.
The source sends 2,413 events. The emulator receives 2,409 and schedules
7,232 bytes. The offline replay using the sender timestamps differs in
2,533 of 7,561 captured periods. Replaying the actual accepted bytes at
their recorded guest cycles leaves 898 differences, all silent. Every
captured non-silent period matches bit for bit in this comparison.
The capture has 42 clock discontinuities; MIDI delivery and uninterrupted
stereo playback still fail live qualification.

The regular twelve-region build receives all 61 two-kit messages with
zero input-queue and UART drops. It measures a 1.849 ms render p99,
41 XRuns and 549 missing PCM periods. Of 7,568 captured periods, 497
differ from the reference and 496 of those differences are silent.

### MIDI recovery and lead before the JACK deadline

With the twelve-region renderer and a 20-frame prefill, a dense capture
sent 2,413 MIDI events and the emulator accepted 2,417. The JACK clock
repeated at a period with four simultaneous Note On messages. Preserve
the accepted offsets, payloads and occurrence counts for any repeated
callback. The unit test covers distinct new packets, legitimate repeated
strikes within one callback, reordered packets and SysEx payloads.

A separate timing trace records callback entry, renderer work and the
time each complete PCM block is offered to JACK. In the dense 20- and
28-frame runs, the callback p99 is 8 µs. Renderer p99 wall and thread
CPU times agree to 0.01 ms at 2.11 and 2.04 ms respectively. Millisecond
delays accumulate while the renderer still has previous periods to finish.

Compare both leads with MIDI repeat handling active, using the same
firmware, ROM, cache and dense DIN replay at 44.1 kHz and 64 frames.
The source sends 2,413 MIDI events in every run. Queue drops, UART
drops and preparation periods are zero throughout the series.

| Prefill (frames) | MIDI received | Repeated MIDI filtered | XRuns | Missing PCM periods | Render p99 (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 20 | 2,401 | 0 | 42 | 890 | 2.017 |
| 28 | 2,413 | 0 | 27 | 778 | 2.012 |
| 28 | 2,405 | 0 | 55 | 587 | 1.959 |
| 20 | 2,401 | 4 | 99 | 840 | 1.950 |

Eight additional prefill frames add 0.181 ms of presentation delay.
The 28-frame uninterrupted reference detects all 64 dry-pad offsets
at 4.921 ms p99. The physical JACK capture detects 54 offsets with
continuous onset windows. It receives all 132 input events and records
31 XRuns and 150 missing PCM periods. The live p99 remains unverified.

The Release binary with the new prefill receives all 61 events in the
two-kit replay at 44.1 kHz and 64 frames. The run records 45 XRuns,
380 missing PCM periods and a 1.898 ms render p99. Of 7,567 captured
periods, 371 differ from the reference and 367 of those differences are
silent.

### Blackfin linked span index

Build the JACK renderer against the indexed Blackfin core and create a
fresh AOT cache for its compiler identity. Two dense offline replays
match all 494,208 stereo frames and all 7,722 guest state samples of the
reference, with zero native compilations during the measured intervals.
The second replay uses 9.188 seconds of render time and a 2.151 ms render
p99. [Blackfin span index and benchmark comparisons](https://github.com/Weichwolf/blackfin/pull/247)

At 44.1 kHz and 64 frames the renderer uses `SCHED_RR` priority 1. The
capture source sends all expected events and the live renderer performs
no native preparation. The two-kit DIN replay uses DarkKit2 (013) and
Rock14 (067).

| JACK replay | MIDI received | XRuns | Missing PCM periods | Over-budget renders | Render p99 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Two kits | 61 / 61 | 38 | 472 | 391 | 1.947 |
| Dense | 2,410 / 2,413 | 49 | 905 | 807 | 2.096 |

The emulator receives every event in the two-kit run. Both captures
fail the live continuity requirement, and the dense capture reports
three dropped MIDI events. The period budget is 1.451 ms.

The separate 64-offset probe uses JACK packet input. All 132 MIDI events
arrive, and 58 of 64 onset windows remain continuous. The emulator records
45 XRuns and 117 missing PCM periods. The uninterrupted offline reference
finds all 64 onsets at 4.921 ms p99. The live p99 remains unverified. Of the
captured comparison periods, 83 differ from the reference and 80 of those
are silent.

Sample host CPU cycles during the identical dense offline replay. Among
763 sampled renders above budget, the largest increase in cycles per
period is in the native function starting at guest address `ffa086a0`,
followed by the core dispatch loop and the native function starting at
`ffa0b4e8`. Runtime dispatch, the board's native lookup and the memory DMA
copy callback also contribute. The instrumented run reproduces all
494,208 stereo frames and 7,722 guest state samples.
