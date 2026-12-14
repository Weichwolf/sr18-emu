# SR-18 v1.02 sound ROM

The addresses in the evidence column refer to BF531 application code in the
v1.02 loader image. All storage offsets below are byte offsets into a flattened
sound ROM. Multi-byte fields use little-endian order.

## Flash window and directory

| Finding | Firmware evidence |
| --- | --- |
| 32 logical banks of 1 MiB, 32 MiB total | `0x23b4` converts the incoming word index to bytes and bounds both the byte offset and bank index. |
| Data window `0x20000000` and 16-bit bank selector `0x20100000` | `0x23cc`–`0x240c` writes `bank << 8` and returns the window address plus the low 20 address bits. `0x242c` splits reads at bank boundaries. |
| 16-bit CFI probe | `0x24b4`–`0x251a` writes `0xf0` at window offset `0x00` to reset the flash, then `0x98` at offset `0xaa` to enter query mode. It reads `Q`, `R`, `Y` at `0x20`, `0x22`, `0x24` and the size exponent `25` at `0x4e`, then resets the flash to array mode. |
| Directory at `0x80000`, length `0xb4` | `0x147be`–`0x147ce` copies it into RAM at `0x42effc`. |
| Sample table offset field at `0x80084`, directory limit 1,000, playback limit 999 | `0x147d2`–`0x147e6` and `0x13c1a` accept 1,000. The sample loader at `0x14f7c`–`0x14f84` requires a count below 1,000. |
| Multisample table offset field at `0x80054`, capacity 1500 | `0x147f2`–`0x1480e`, `0x13c1a` and `0x14b24`–`0x14b58`. |
| Preset pattern table offset field at `0x80064`, capacity 200 | `0x14830` loads the directory and `0x1436e` reads a record. |
| Compressor, EQ and reverb preset tables at fields `0x80024`, `0x80044` and `0x80074`, capacity 50 each | `0x148b0`–`0x14938` loads these tables through `0x13cc2`. |
| Drum and percussion program table field at `0x80034`, bass program table field at `0x80014`, and special program table field at `0x80004` | `0x141d2`–`0x142ac` loads the three tables. `0x14308`–`0x14356` selects the first two by bank. |

For each of these tables, add the `u32` directory field to the byte address
of that field. The result points to a `u32` entry count followed by 16-byte
entries. Each entry holds a `u32` data offset relative to the beginning of
that entry at `+0x00`, an unidentified `u32` at `+0x04`, and an eight-byte
name at `+0x08`. The firmware adds offsets with 32-bit arithmetic, so a
sample entry can point to an even address before its table or directory.
Sample names are strictly ascending under an eight-byte `strncmp`.
See `0x13c30`–`0x13c72`, `0x14f30`–`0x14f52` and `0x15006`–`0x15022`.

The directory has further tables. At `0x800a4` it references a single record
partly read at `0x14874`–`0x148a0`. A separate variable-length record loader at
`0x13cc2` follows fields at `0x80024`, `0x80044`, `0x80074` and `0x80094`.

## Preset pattern records

The reader at `0x1436e` copies a 48-byte header and reads the record's total
length from the 32-bit field at `0x18`. The header stores tempo in tenths of
a BPM at `0x10`, the time-signature numerator and denominator at `0x12` and
`0x13`, and a 32-bit bar count at `0x14`. The importer at `0x8ff8`–`0x903a`
loads these fields and `0x75f0` derives the duration in ticks. Twelve
consecutive track blocks follow.
Each starts with an opaque 16-bit value and a 16-bit event count, followed by
that many six-byte events. The first two bytes of each event hold its tick.
For note records, the importer at `0x90f2` copies the tick, then reads the
note data, velocity and a final 16-bit word at `0x919e`–`0x91b8`. The other
event types and the mapping of all twelve tracks still need verification.

A build plan can supply a `patterns` list. Each entry has a `name`,
`header_hex` with 48 bytes, and twelve `tracks`, each with a `header_word`
and an `events` list. An event has a `tick` and four bytes in `payload_hex`.
The builder writes the record length and preserves the other header bytes.
The inventory reports the raw header and the track and event fields.

The importer at `0x909e` indexes the twelve part and variation pairs
at `0xff8078a4`. The order is drum A, B, Fill A, Fill B, then percussion
A, bass A, percussion B, Fill A, Fill B, and bass B, Fill A, Fill B.
The User `World 2` backup groups its four drum tracks, four percussion
tracks and four bass tracks consecutively. Convert the tagged User
timing words to plain ticks and reorder the tracks before using them
in this Preset record.

The importer checks the six-byte `HIDDEN` prefix at `0x8fc4`.
At `0x920c` it parses the decimal suffix and adds 100 to address
the firmware's 592-byte runtime pattern slots. User 00 is slot
125. To test loading a User default from ROM, install the three-note
`TIMING` fixture as `HIDDEN25` with an empty Preset 00 and erased
serial flash. Select User 00 and send the archived MIDI clock
schedule. The result matches the Preset 00 control byte for byte
over 280,157 timestamped SPORT0 words. The first nonzero word is
at cycle 900,344,420 in both runs. The trace SHA-256 is
`2c200fe29f72eb290985a26db3c3e5e605f89ebeab831407d1dd5089632de523`.
This exercises a ROM-provided default without a User backup.
The same trace results from placing `TIMING` at directory ordinal 100
under the name `USERDEF`, with 100 empty Preset entries before it. The
importer adds 25 to ordinals starting at 100, skipping the slots between
Preset 99 and User 00.

Repeat the User 00 playback with `World 2` already saved in serial
flash. Compare two ROMs that differ in one directory character,
with the diagnostic record named `HIDDEN24` or `HIDDEN25`. Both boots
play the same saved pattern byte for byte and re-export the input
flash unchanged. The common SPORT0 trace has SHA-256
`b8659a344d215d89d8ef3f37849f84f7d404208ddc418f66dcab89a144d688d3`.

For a pattern copied to a known User slot, `preset_pattern.py` emits one
descriptor for the build plan's `patterns` list. Supply the target drum
and bass program names from that plan. Keep a record of the original
Preset slot when placing the descriptor in the list. The converter
checks the backup and supports note events with timing tag 1. A User
transpose or an event requiring another encoding raises an error.

```sh
python3 tools/preset_pattern.py build/local/copied-patterns.syx 0 KIT00 BASS26
```

As a conversion probe, use the `World 2` header's 109 BPM, 4/4 and
four bars, and the program selections observed in firmware after
loading its User flash record. Those resolve to reconstructed drum
kit `KIT00` and bass program `BASS26` in this run. With the same
external MIDI clock, replay four bars and the beginning of the
next repetition. Both runs return Start, 400 clocks and Stop.
Of the 942,050 timestamped SPORT0 words in each run, 10,860
differ, all during the first percussion event at tick 23.

Remove that event from the Preset fixture and render the same
input again to isolate the strike by subtraction. Its User
render starts eight native stereo frames (0.18432 ms) after
the Preset render. After aligning the attack, 5,415 of the
5,422 overlapping stereo frames match exactly. Both versions
end at the same core cycle. Keep the converted record as a
diagnostic fixture pending verification of the event timing.

Copy the converted Preset 00 to User 00 on the emulated panel and
export a User backup with the firmware's MIDI sender. The 78 data
packets decode to the same 768 events across all twelve tracks,
including every timing tag and payload byte. Of the 34 User header
bytes, only byte 19 changes, from `0x00` to `0x80`. This sets bit 15
of the drum kit reference when using reconstructed Preset kit 00.
The re-exported 4,666-byte file has SHA-256
`7e15ae894ef183b8f289943ee55b6d6adc0beddeb42e6beeb6f46aa302f8cd35`.
Converting the same pattern with `preset_pattern.py` produces the exact
same packed 32 MiB image as the manual conversion.

With a built 114-byte diagnostic pattern, firmware 1.02 accepted MIDI Start
and 120 BPM MIDI Clock. Its three authored notes at ticks 0, 96 and 192
produced SPORT0 audio frames 500.06 and 499.88 ms apart. This matches the
quarter-note spacing at the manual's 96 ticks per quarter note.
[Alesis reference manual, Step Edit](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf)

Send Start, 120 MIDI clocks and Stop to the one-bar fixture. Compare
with a reproduction of the earlier diagnostic ROM, which stores 384
in the bar-count field. The outputs match for the first 367,042
SPORT0 words. At cycle 1,700,366,948 the corrected pattern plays
the first note of the next bar and the earlier fixture is silent.
Both replays return the same transport and clock bytes.

## Sample record

| Offset | Field |
| --- | --- |
| `0x00` | `u32` sample frames per channel |
| `0x04` | `u16` source sample rate in Hz |
| `0x06` | `u8` channel count, one or two |
| `0x07` | `u8` bytes per sample, required value two |
| `0x08` | `u32` loop frame index, or `0xffffffff` to disable looping |
| `0x0c` | Signed little-endian 16-bit PCM, one contiguous plane per channel |

Channel `c` starts at `record + 12 + 2 * frames * c`. The first channel's end
and loop positions are built at `0x14faa`–`0x14fbc`. The channel loop at
`0x1503a`–`0x15070` adds the frame count for each successive plane. The loader
checks that the loop index is at most the frame count. Cache setup at `0x33a`
requires an enabled loop to lie strictly before the end of its plane. The mixer
loads the halfwords and interpolates them with signed arithmetic at
`0xffa0be1c`–`0xffa0be2c`. The sample player stores
`(source_rate_hz << 15) / 43403` at `0x14fbe`–`0x14fcc`.
**43,403 Hz** is the firmware's integer playback reference for that calculation.

### Pitched playback step

Firmware 1.02 first truncates the sample rate to the unsigned Q15
base step above. The pitched path then applies a separate integer
multiplier. At `0x1b5c0` and `0x1b5d6` the voice holds the tuning in
cents and the base step. The call at `0x1b5f2` enters `0xffa12318`.
For the dry notes here, velocity-to-tune and additional modulation
are zero.

At `0xffa121dc` the firmware limits pitch to ±4,800 cents. It reduces
the interval to an octave and a nonnegative index into the unsigned
halfwords at `0x42d5e4`. All 1,200 entries equal
`floor(32768 × 2^(index / 1200))`. The positive branch shifts left
by one plus the octave count. The negative branch compensates with
right shifts. The caller then drops four low bits at `0xffa1232c`,
multiplies the low unsigned halfwords and shifts right eleven bits
at `0xffa12336`. Steps above 262,144 are halved repeatedly. For a
combined pitch from −4,800 through +4,799 cents the calculation is

```text
octave, index = divmod(cents, 1200)
factor = table[index] >> (3 - octave)
base = (sample_rate_hz << 15) // 43403
step = (base * factor) >> 11
while step > 262144:
    step >>= 1
```

The mixer at `0xffa0be66`–`0xffa0be76` adds the voice step to the
fractional phase. The low 16 bits remain in the accumulator and the
upper half advances the source index. The complete step therefore
has 16 fractional bits. At zero pitch the factor is 4,096 and the
step is twice the Q15 base. Changing the playback header and applying
the inverse tuning can preserve this exact root step while changing
rounding at another key.

`tools/bass_step.py` searches ±100 cents of shared tuning for one
untuned looped bass record mapped to two exact keys. For each tuning
it solves for a base that preserves the root, then checks that the
header rate reproduces that base. It uses the measured repeat of the
transposed note in 44.1 kHz frames and the loop length after PCM
alignment. Confirm the same musical repeat at both keys before fitting.
A high autocorrelation peak can represent a single waveform cycle or
a multiple of the full repeat. The tool leaves the WAV rate unchanged
and verifies byte equality of the packed sample outside the playback
rate field.

```sh
python3 tools/bass_step.py build/local/plan.json build/local/step.json \
  --sample B610N052 --note 43 --period 153728.537662
python3 tools/build_sound_rom.py --zero-crossings build/local/step.json build/local/step.rom
```

See the [hardware and mixer comparisons](qualification-log.md#bass-610-pitched-playback).

## Output sample clock

The LD32 parts list specifies an 8 MHz crystal. Startup writes `PLL_DIV = 3`
and `PLL_CTL = 0x6400` at `0x674`–`0x68e`, giving a multiplier of 50 and an
`SCLK` divisor of three. The SPORT0 setup at `0x12dc4`–`0x12dec` sets
`TCLKDIV = 23`, `TFSDIV = 31` and stereo framing. `0x12f88`–`0x12f94` enables
transmission. Each left/right frame takes two sets of 32 serial clock cycles.
This gives a nominal output rate of `8000000 × 50 / (3 × 48 × 64)`, or
**43,402.777… frames/s**, consistent with the integer sample-player reference.
This is derived from the configured clock, pending a measurement on the
physical unit. Acquisition and hardware qualification through OCTA-CAPTURE both
use **44,100 Hz**. [Alesis LD32 parts list, p. 74](https://www.manualslib.com/manual/2857290/Alesis-Sr-18.html?page=74) · [Blackfin hardware reference, clock and stereo serial operation](https://www.analog.com/media/en/dsp-documentation/processor-manuals/ADSP-BF533_hwr_rev3.6.pdf#page=550)

## Multisample record

`0x14b4c`–`0x14b58` reads 292 bytes. The record begins with 16 slots of 18
bytes. Each slot refers to a named sample using the first eight bytes
(`0x14b7a`–`0x14b9a`, `0x13bbe`). The firmware looks the names up in the
sample directory. It copies the controls into RAM at `0x14e08`–`0x14e4c` and
checks their limits at `0x14d54`–`0x14d80`.

| Offset in slot | Field |
| --- | --- |
| `0x00`–`0x07` | Sample name |
| `0x08` | Unidentified, skipped when the loader copies the slot to RAM |
| `0x09` | Layer level. The loader accepts 0–100. Playback uses 0–99. |
| `0x0a`–`0x0b` | Inclusive low and high velocity bounds, 0–127 |
| `0x0c`–`0x0d` | Inclusive low and high MIDI note bounds |
| `0x0e`–`0x0f` | Signed 16-bit tuning in cents, absolute value at most 3600 |
| `0x10` | Root MIDI note for pitched playback |
| `0x11` | Velocity-to-tune, 0–100 |

The voice engine at `0x1bac0`–`0x1baf6` and `0x1bcb2`–`0x1bcd2` counts
the channels from each sample whose note and velocity both fall within the
slot's ranges. The drum and percussion caller supplies note 64 for this
selection. The bass caller supplies the played key (`0x1bd74`–`0x1bdac`).
Voice initialization passes the layer level to the gain lookup at
`0xffa1218c`. The lookup returns its highest level for 99 and reaches a
firmware assertion for 100. Use 0–99 for reconstructed layers intended to play.
The pitched branch computes `100 * (played_key - root_key)` at
`0x1bbc0`–`0x1bbdc`. Slot tuning contributes at `0x1b5aa`–`0x1b5c0`.

The record ends with four bytes at `0x120`–`0x123`. The first two are
velocity-to-start and velocity-to-filter controls. The record reader accepts
0–100 for both. Voice initialization requires filter depth 0–99. The firmware
uses the third byte as an instrument class marker. It counts zeros in that
field at `0x13f1a`–`0x13f7c` to find the first bass index. The sound selector
at `0x15fce`–`0x1604e` restricts drum and percussion indices to the slots before
that boundary and bass indices to the slots at or beyond it. The fourth byte's
meaning remains open.

## Factory programs and pad assignments

The program reader at `0x13fac` loads 504 bytes. The 24-byte header begins with
the drum or bass level at `0x00` and the percussion level at `0x01`.
The loader copies these into the runtime program at `0xa48c`–`0xa49c`, and
voice initialization selects one at `0x1b572`–`0x1b588`. The program name comes
from its directory entry. The header also contains `MonoPoly` at `0x12`,
`PercSynth` at `0x13`, the MIDI program number at `0x14` and the active pad
count at `0x15`. `0x142d6`–`0x1434e` passes each entry's table index
to the preset program manager. `0x14286`–`0x142ac` passes the first record from
the special table with program ID −1 for the metronome.

Byte `0x16` selects the reverb preset. Byte `0x17` selects the EQ and
compressor presets together. Zero selects off and positive values index the
corresponding tables starting at one. The program reader checks the indices
at `0xa494`–`0xa4bc`. Program changes apply the selected presets at
`0xa894`–`0xa8d6`. The effect table entries use the directory entry's second
word as a byte length. `0x13d34`–`0x13d84` reads that many bytes from the
entry-relative record address. `0x13772` recognizes the SysEx framing and
hands the payload to the firmware's property handler.
The Alesis property packets are 62 bytes for EQ, 37 for compression and
102 for reverb. The legacy packets accepted by `0x146d8`–`0x14766` are
121, 66 and 209 bytes, respectively. The next record starts on an even
address. The directory length excludes any padding after the packet.
With authored test presets, firmware 1.02 selected the 102-byte reverb
packet from header byte `0x16`. Header byte `0x17` selected the 62-byte
EQ packet followed by the 37-byte compressor packet. This verifies the
table and selector layout.

A program `29` replay kept the PCM and MIDI fixed while adding the effect
tables. With the master effects bypassed, the original and extended ROM
images produced the same 714,185 timestamped SPORT0 words, including the
audible percussion strikes. Direct MIDI writes to enable reverb and set
the pad send changed the rendered waveform. Direct writes to enable EQ
and set the coefficients exercised a saturating 32-bit shift in the
firmware. With that instruction implemented, the first 60 ms RMS rose
by 4.00 dB in both channels against the bypassed replay. The tests use
authored effect parameters.

With the same PCM, MIDI and pad controls, enabling an authored reverb
through the program's ROM selector changed 289,591 of the 714,185 SPORT0
words and kept their timestamps.

The EQ and compressor records played through after Blackfin gained
packed `ABS (V)` support. In the same program `29` percussion replay,
selecting the paired records with both enables cleared gave identical
SPORT0 output to the original bypassed image. Enabling EQ in the ROM
raised first-60-ms RMS by 4.00 dB in each channel. Enabling the compressor
alongside EQ raised it by a further 10.00 dB with the authored makeup
gain. With EQ disabled, toggling the compressor in the same records left
the output unchanged.

The firmware's compressor property table at `0x4018f0` lists enable,
threshold, attack, release, ratio and makeup gain as IDs 20–25.
The setters at `0xc9d6` and `0xcb0e` constrain threshold to −90 through
0 and ratio to 1 through 50. At a threshold of −60 dB with zero makeup
gain, ratio values 2 and 8 reduced the first strike's RMS by up to
8.14 and 14.17 dB, respectively, in 20 ms windows against the EQ-only
replay. Both retained all 714,185 SPORT0 timestamps. The factory effect
values and their audio comparison remain open.

Up to 24 pad slots follow at `0x18`, with a stride of 20 bytes. The first
12 combined-program slots are drum pads and the next 12 are percussion pads.
The bass engine uses the one active `PercSynth` slot. The program loader
copies the slots at `0xa4c0`–`0xa50e`. Multisample resolution at `0xa3b6` and
`0x13e60` uses the NUL-terminated slot name. Pad lookup for the current layer
adds 12 for percussion or uses slot zero for bass at `0xa6c0`–`0xa734`.

| Offset within a pad slot | Field |
| --- | --- |
| `0x00`–`0x08` | Multisample name, eight characters plus the terminator |
| `0x09`–`0x0d` | Level, pan, attack, decay, release |
| `0x0e` | Signed tuning |
| `0x0f`–`0x13` | Filter frequency, assignment mode, output, EQ, effect send |

`0x140d0`–`0x14120` checks the pad controls. The inventory reports both the MIDI
program number in the header and the program table index, and preserves the
raw header and slots for fields that need further tracing.

In a ROM build plan, each program can apply decoded `header` and `pads`
fields to its 504-byte `record` template. Supply only measured controls and
known multisample names. The builder retains the other bytes from the template.
Pad edits use the one-based slot in the record. In a combined drum and
percussion program, slots 1–12 are drum pads and slots 13–24 are percussion pads.
Keep the bass slot active in every bass program. To leave an unmeasured slot
silent, set the pad level to zero. In firmware 1.02, changing just one bass
record's pad count from one to zero silenced a known-good bass replay, even
with the selected bass program and PCM untouched. The packer catches a zero
pad count in the bass table.
The optional `effect_presets` object lists named SysEx `record` files under
`eq`, `compressor` and `reverb`. Set `eq_compressor_preset` and `reverb_preset`
in a program's `header` to select the corresponding records. The EQ and
compressor tables must have the same names in the same order. The firmware
checks those pairs at `0x14a6e`–`0x14aee`.

```json
{
  "name": "TESTDRUM",
  "record": "drum-percussion.bin",
  "header": {"drum_bass_level": 98, "percussion_level": 99},
  "pads": [
    {"slot": 1, "multisample_name": "MD000001", "level": 95, "pan": 50}
  ]
}
```

### Layer levels from dry comparisons

The MIDI property directory exposes the temporary pad controls. The three
property export calls at `0x16644`, `0x16654` and `0x16664` select the
`FX_EQ`, `FX_COMPRESSOR` and `FX_REVERB` prefixes. Kit layer levels can be
inferred from the dry waveform matches and the gain lookup used at
`0x1b588`. The lookup at `0xffa1218c` reads the table at `0x42d450`.

```sh
python3 tools/fit_kit_levels.py build/local/firmware/sr18-v1.02.ldr \
    build/local/preset-matches.json > build/local/kit-levels.json
```

The fitter groups measurements by the reference kit and layer, then checks
every possible reference level against the observed median gains. The
default fit tolerance is 0.05 dB. The output keeps all surviving tables and
uses a 0.10 dB tolerance to eliminate waveform candidates whose gains differ
from every fitted table. Candidates with genuinely similar gains remain open.

The dry drum and percussion comparisons for kits `00`–`03` fit one table.
These values describe the two leading bytes of the drum/percussion program
header. The bass comparisons support nine tables for the separate bass
programs in those kits.

| Factory kit | Drum level | Percussion level |
| --- | ---: | ---: |
| `00` | 98 | 99 |
| `01` | 98 | 84 |
| `02` | 99 | 80 |
| `03` | 89 | 75 |

Across the four kits, the gain check narrowed seven additional assignments to
one candidate. Eight fresh hardware takes at velocity 112, one drum and one
percussion strike per kit, agreed with the fitted gain ratios within 0.020 dB.
The original firmware reproduced the eight ratios within 0.023 dB per
channel in a test ROM using a common stereo tone. The replay enabled MIDI
Program Change with property 60 and sent bank and program selection on the
drum and bass channels before the strikes.
These estimates cover dry layer gain. The stock pad level, pan, tuning and
effects still need comparison against the physical device.

For kits `04`–`09`, 162 dry captures at velocity 80 cover every drum
and percussion pad and bass notes 43, 52 and 60. Combining the three bass
notes as one assignment per kit gives 150 assignments. The waveform
screen found 84 single candidates. The layer gain fit raises the count
to 99, with 43 assignments retaining multiple candidates and eight with
an empty intersection. The recovered drum/percussion header levels are
95/75, 97/80, 97/88, 98/99, 92/99 and 86/73 in program order.

### Pad level and pan from paired captures

Use `tools/preset_capture.py --profile bypass` to retain the selected kit's
pad controls with the reverb, compressor and EQ master enables cleared. Pair
these takes with a `preset-dry` session at the same note, velocity and preamp
settings. Both profiles restore the selected factory kit at the end of a
session. The [stock pass](qualification-log.md#sample-capture) supplies the
reference for the complete effects-enabled sound.

For factory kit selection, enable `PRG CHNG` and send Bank Select MSB 0,
LSB 0, followed by the kit's Program Change number. The capture and replay
use that bank for programs `17` (Ethno01) and `18` (EthnoTek).
[Alesis reference manual, p. 48](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=48)

```sh
python3 tools/fit_pad_mix.py build/local/firmware/sr18-v1.02.ldr \
    --dry build/local/preset-dry/extracted/manifest.json \
    --observed build/local/preset-bypass/extracted/manifest.json \
    > build/local/pad-mix.json
```

The panel exposes separate layer and pad volumes from 0 to 99, with volume
set per layer for bass, and seven selectable pan positions.
[Alesis reference manual, pp. 24–25](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=24)

The firmware generates 101 unsigned Q15 pan coefficients at `0x42f580`
during startup. Reading the table after `0xffa12664` confirmed
`floor(32768 * cos(pi * pan / 200))` for all stored pan codes. Playback at
`0xffa120ec` uses the code for the left output and its complement for the
right output. The reconstructed bank stores the firmware's pan codes.

The fitter aligns stock or effects-bypassed audio to the dry attack and
compares each audible channel over the same two 60 ms windows. It checks
pad levels and pan codes against the measured gains with a 0.12 dB tolerance.
Differences in the waveform, including changes from filter or tuning,
can leave a pad unresolved.

Pass `--fit-tune` to fit tuning, level and pan jointly against an
untransposed dry take. Firmware 1.02 clamps the signed pad tuning byte to
−12 through +12 at `0x1646c`–`0x1647a` and multiplies it by 100 cents at
`0x1b5b4`–`0x1b5bc`. For each of the 25 settings, the fitter stretches
the faster take to the slower pitch before applying the same per-channel
gain and correlation limits. The two windows and the alignment shift are
in the slower take's timebase. The report keeps every compatible setting.

The effects-bypassed captures of programs `00`–`03` at velocity 80 produced
74 single control pairs across 96 drum and percussion pads. The other 22
pads remain unresolved at these settings. Two fresh effects-bypassed takes
per pad reproduced the inferred level and pan of program `00`'s drum pad 1
(`95`, `50`) and percussion pad 1 (`99`, `37`).
The original v1.02 firmware then played those settings in a diagnostic ROM
using separate indexed source recordings for sounds 1 and 413. Against the
four fresh hardware takes at 44.1 kHz, the RMS difference over the first
120 ms stayed below 0.015 dB per channel. The effects-enabled sound and
full tails still need comparison.

The builder also packed the recovered drum pad 3 and percussion pad 3 for
programs `02` and `03` into two numbered programs in the same diagnostic
ROM. With MIDI program selection and the three master effects bypassed,
firmware 1.02 played drum multisample 114 for `02` and 119 for `03`;
both programs used percussion multisample 427 at their own levels and pan.
Across eight fresh hardware takes at 44.1 kHz, the aligned first 120 ms had
per-channel RMS errors below 0.10 dB and waveform correlations above 0.999
in both 60 ms windows. This checks those attacks and program settings.

For drum pads 1 and 2 of `17` and `18`, the dry and effects-bypassed pairs
gave one level and pan combination per pad across velocities 48, 80 and 112.

| Kit | Pad | Multisample | Pad level | Firmware pan code |
| --- | ---: | ---: | ---: | ---: |
| `17` Ethno01 | 1 | 47 | 98 | 50 |
| `17` Ethno01 | 2 | 473 | 92 | 49 |
| `18` EthnoTek | 1 | 33 | 95 | 50 |
| `18` EthnoTek | 2 | 123 | 83 | 50 |

The diagnostic ROM used a separate dry source take per multisample and
velocity. Firmware 1.02 played the two kits from that ROM with the master
effects bypassed. The ROM and MIDI stimulus were frozen before recording two
fresh hardware takes per pad and velocity. The 24 independent 44.1 kHz takes
had zero xruns and zero dropped MIDI events. In both aligned 60 ms windows,
the per-channel RMS difference stayed below 0.189 dB and the stereo waveform
correlation stayed above 0.99872. The comparison covers the first 120 ms.
The complete tails and effects-enabled playback still need verification.

The tuning search found ten additional pad settings in the archived
programs `00`–`03` and `77`. Nine pads also had a single multisample
candidate. Two fresh effects-bypassed velocity-80 strikes per pad compared
against firmware 1.02 at 44.1 kHz. The largest RMS error in the two
aligned 60 ms windows was 0.092 dB, with a minimum correlation of
0.99930. The zero-decay diagnostic ended long sounds at the 250 ms
Note Off. Firmware initializes decay code 99 with zero envelope decay
step at `0x1b70c`–`0x1b72c`. A second image changes only those nine
decay bytes to exercise the full PCM tails after Note Off.

With decay code 99, all six strikes on three pads of `77` met the
1 dB decay tolerance. On the remaining six pads, the first mismatching
window began 350–1,600 ms after the aligned attack. The first mismatching
window for each of those pads was below −71 dBFS on the hardware. The
factory pad's level, pan and tuning change which part of a dry take
remains above the audibility floor.

For those six pads, extending each PCM cut by up to 250 ms within the
original dry key-down recording preserved the missing tail. Replaying
one strike per pad against the same hardware references brought every
audible 50 ms window within 0.830 dB. The pad controls, gain and source
rates were identical to the decay-99 diagnostic.

For `77` Studio03, matching the dry and effects-bypassed takes at velocity 80
gave one level and pan pair for 14 of 24 pads. Nine waveforms differed beyond
the fit threshold and one other pad yielded no compatible pair. The diagnostic
ROM used four pads with a single multisample candidate and a packed velocity-80
anchor. Its kit header used drum and percussion levels 99 and 75. The selected
PCM anchors were normalized by −5.201 dB to the measured level-98 drum
reference, then cut with zero crossings.

| Layer | Pad | Multisample | Pad level | Firmware pan code |
| --- | ---: | ---: | ---: | ---: |
| Drum | 2 | 75 | 86 | 50 |
| Drum | 3 | 111 | 74 | 50 |
| Drum | 4 | 184 | 44 | 33 |
| Percussion | 5 | 429 | 83 | 54 |

Firmware 1.02 replayed the frozen program against two fresh effects-bypassed
takes per pad. The 44.1 kHz sessions at 1,024 frames reported zero xruns and
zero dropped MIDI events. The eight strikes differed by at most 0.250 dB RMS
in the first 60 ms and 0.685 dB in audible 50 ms windows through the decay.
Drum pad 2 reached 0.636 dB in the second 60 ms window.

A second diagnostic image rebuilt only the pad 2 velocity-80 stereo anchor
from the same indexed hardware take, raising the stored rate from 11,025 Hz
to 16,000 Hz. The first and last PCM values are zero in both channels of
the 4,640-frame record. The 32 MiB image holds 642 sample records and has
974 bytes free. Both images were frozen before two new effects-bypassed
hardware strikes at 44.1 kHz. The 1,024-frame session reported zero xruns and zero
dropped MIDI events. In the second 60 ms window the worst per-channel RMS
error fell from 0.636 to 0.258 dB and the lowest stereo waveform correlation
rose from 0.92970 to 0.97113. The revised render stayed within 0.068 dB in
the first 60 ms and 0.284 dB across audible 50 ms decay windows. The
dominant octave-band error was at most 0.016 dB in both transient windows.
Other velocities and the effects-enabled mix still need verification.

Kit `04` yielded 17 single level, pan and tuning settings from 27
effects-bypassed targets at velocity 80. For drum pad 8, the fit gave
multisample 316, tune −2, level 88 and pan 50. The diagnostic also used
decay code 99. A separate 4.8-second hardware capture contained the
pad's complete tail. Firmware 1.02 reproduced that strike within
0.004 dB RMS in both aligned attack windows and within 0.437 dB over
the audible 50 ms decay windows.

## Build a local bank

```sh
python3 tools/build_sound_rom.py --zero-crossings build/local/bank-plan.json build/local/sr18-sound.rom
```

The JSON plan has a `samples` list, a `multisamples` list and a `programs`
object. Paths are relative to the plan. The output is a new 32 MiB file.
Set the optional top-level boolean `"compact": true` to share identical
multisample records and maximize use of the space before the directory
when the bank would otherwise overflow. Omit it to reproduce older images.
See [compact packing](#compact-packing) for the firmware replay checks.
For more space, compact plans can also set `"overlap_empty_slots": true`
to [share unused slots](#overlapping-unused-slots) between drum records.
Add `"pack_sparse_multisamples": true` to try a denser placement of
the live layers and retain the smaller of the two layouts. It requires
unused-slot overlap.

Use `--zero-crossings` when finishing reconstructed sample cuts. The option
requires NumPy and applies to the packed PCM16, including any resampling or
gain specified in the plan. It sets the first and final frames to zero on
every channel. The short endpoint tapers cover at most 0.125 ms before
rounding to the sample grid.

For loops, the writer moves the start and end together and keeps the same
integer period. It looks for a shared stereo cut where the waveform on each
channel crosses in the direction of its surrounding slope. The search can
move the cut by up to 16 ms. When the channels lack a shared natural crossing
in that range, a short common taper brings both to zero at the selected seam.
Edge alignment preserves the rate and the timing between channels.

Set `"match_loop_entry": true` on a looped sample to require the same
crossing direction on first entry and on each wrap. This enables edge
alignment for that sample even without the global option. Each channel
must pass independently at the same frame. The builder rejects a missing
crossing and checks the signs again after all tapers. A wrap alone can
look correct even if the first pass touches zero and turns back, as in
the initial B622N060 cut with values −5, 0, −6.

- Each sample has a `name`, a `wav` path and a `sha256` of the complete WAV.
  Use mono or stereo 16-bit or 24-bit PCM. `frames` gives the first frame and
  the exclusive end frame in the WAV. `loop_frame`, if supplied, is a frame
  index in the same WAV. The writer stores the original rate, puts each
  channel into a contiguous plane and keeps the upper 16 bits of 24-bit PCM.
  Optional `channels: 1` averages both planes of a stereo WAV. Optional
  `sample_rate_hz` sets the PCM rate by band-limited resampling. These
  conversions require NumPy, and rate conversion also requires `libsamplerate`.
  Supply looped samples as WAVs prepared at the target rate so the loop period
  and seam remain under explicit control.
  Optional `playback_rate_hz` overrides only the unsigned 16-bit rate field
  in the final record. Use an integer from 1 to 65,535. By default the player
  uses the PCM rate. A playback override changes pitch and duration for
  every layer sharing that record. The frame count, edge search, loop
  indices and PCM remain unchanged.
  Optional `source_gain_db` applies a measured correction to the selected
  PCM before rounding to 16 bits. The WAV hash still identifies the unmodified
  take. The writer rejects PCM that would clip after applying gain or conversion.
- Each multisample has a `name`, a `kind` of `drum` or `bass`, and a `layers`
  list. The list of multisamples is in firmware index order, with bass after
  drums. An entry with empty `layers` reserves an unmeasured index. Each layer
  names a `sample` and sets inclusive `velocity` and `keys` pairs and a `root`
  key. Optional `level`, `tuning_cents` and `velocity_to_tune` default to 99,
  0 and 0. `velocity_to_start` and `velocity_to_filter` apply to the entire
  multisample and default to 0.
- Under `programs`, each of `drum_percussion`, `bass` and `metronome` accepts
  an ordered list of objects with `name` and `record`. `record` points to the
  complete 504-byte program including the header and pad fields described
  above. The writer preserves those bytes and checks the active pad links.

The writer checks the table counts, source hashes, loop bounds, flash size
and directory links. Capture alignment, velocity boundaries, channel count,
sample rate and loop choices come from the reconstruction evidence. Inspect
the generated layout with `python3 tools/sound_rom.py FILE.rom`.

At one velocity (80) per sampled drum and percussion index, the 583 dry
stereo takes total about 60.7 MiB of 16-bit sample records at 44.1 kHz after
the provisional lead-in trim. This excludes bass, additional layers and the
directory. The 32 MiB image therefore requires measured choices for source
rates, channel counts, shared samples or other aspects of the reconstruction.

To isolate a playback-rate change, compare the rebuilt image with the
complete baseline ROM. Use the same zero-crossing option in both builds.

```sh
python3 tools/program_coverage.py --zero-crossings --rate-baseline "$local/baseline.rom" \
    "$local/candidate.json" > "$local/coverage.json"
```

The check requires at least one changed rate. It replaces only the
two-byte rate fields in a copy of the baseline and requires byte equality
with the candidate. The `playback_changes` report lists the baseline
hash, changed records and all explicit grid positions using those
records. Check every listed key, including roots shared with other
programs. See the [shared bass trial](qualification-log.md#shared-bass-playback-rates).

## Local verification

`python3 tools/sound_rom.py build/local/sr18-sound.rom` inventories a flat ROM
image. It prints a SHA-256 hash, factory program assignments, resolved layer
links, loop and channel offsets, and the unidentified bytes. Run
`python3 -m unittest discover -s tools` to
check the inventory against synthetic records. A separate GNU Blackfin 14.2
probe ran the original flash read helpers against a synthetic window. It read
the directory entry and a block spanning the 1 MiB boundary and observed the
selector write of `0x0100`. The simulator supplied the next bank's bytes at
the window base for that test. A second probe ran the original program reader
at `0x13fac` with a synthetic directory entry and confirmed the callback's
directory name, program number, pad count, multisample name and tuning byte.
A third probe ran the sample loader at `0x14f30` and the multisample loader at
`0x14b22` with synthetic ROM records and a prepared RAM state. It verified the
PCM bus reads for a stereo sample with a loop and a mono sample without a loop,
the 32,000 and 44,100 Hz playback ratios, and both sample-name links. The probe
provided a fixed allocation for the multisample record. Ten cases in the
original voice engine checked both ends of the note ranges and the velocity
layer transition. Six pitched cases confirmed −100, 0 and +100 cents around
two different root keys.

Pass `--sound-rom FILE.rom` to attach a local 32 MiB image to the emulator.
The boot regression runs the unmodified application through the CFI probe
with a synthetic image. A separate assembly fixture checks byte, halfword
and word reads, the first two and last banks, and the return to array mode
after the reset command. The model implements the startup query fields and
read-only array access.

### Playback through firmware 1.02

A local 32 MiB diagnostic ROM combines two stereo, 16-bit PCM records derived
from 44.1 kHz OCTA-CAPTURE recordings (drum index 1 and bass index 585) with
minimal drum, bass and metronome programs. The recorded strikes used velocity
80. The ROM uses layer level 99 and the bass record has an estimated loop.

The unchanged application booted with this ROM and accepted a Drum Note On
(channel 10, note 36, velocity 100) and a Bass Note On (channel 1, note 43,
velocity 100). Both notes activated two voices at `0x1b3a6`, one for each PCM
channel. The drum note's local trace logged reads from both PCM planes, then
the first nonzero SPORT0 word 195,300 core cycles after its last MIDI byte
(0.488 ms at the configured 400 MHz). The combined trace captured 37,978
SPORT0 words at 4,608-cycle intervals, of which 24,847 were nonzero.
A separate bass-only run read both bass PCM planes and logged 13,578 nonzero
words, starting 191,780 core cycles (0.479 ms) after the last MIDI byte.
All words captured before the bass Note On were zero.

These are offline observations at the emulated serial port. The diagnostic
PCM retains about 40 ms from the MIDI timestamp to the attack in the source
recording. A second local ROM trims 1,671 frames from the drum and 1,759 from
the bass, preserving the PCM past the trim and shifting the bass loop by the
same number of frames. With the same MIDI replay, the attack begins in the
2 ms bin for both sounds. The original ROM first reaches this threshold in the
40 ms drum and 42 ms bass bins. The measurement uses 1 ms RMS windows and the
first three consecutive bins within 30 dB of the peak RMS in the first 60 ms.

The [offline SPORT0 export](quickstart.md#application-startup) reproduced all
37,978 primary words and their timestamps from the instrumented diagnostic
run over their common interval. The 44.1 kHz listening copies use sample-rate
conversion and peak normalization. A calibrated hardware comparison is still
needed to determine attack and release error, stereo assignment and levels.

### Multi-instrument test bank

A larger local image contains 26 stereo PCM records for drum indices 1–24 and
bass index 585. The unfilled multisample entries preserve the firmware indices.
The test program assigns the captured sounds to known pads. The original
voice initializer at `0x1b4d4` created two voices per note and selected the
expected PCM addresses for the drum indices 6, 1 and 5, percussion pad 1
assigned index 13, and bass index 585. At velocities 100 and 101 on note 36,
index 6 selected the two respective PCM records.

Applying one fixed polarity and channel order to the primary SPORT stream,
the early waveform of each layer matches an unused repeat from the same dry
hardware sweep with correlation above 0.9999 after timing alignment. This
checks the selected attack waveform. The waveform scores for indices 1 and 13
in the combined run were 0.72 and 0.83. Isolated runs are needed to assess the
effects of overlapping decays. Gain, full decays and the original factory kit
assignments still need independent comparison.

The [stereo renderer](quickstart.md#application-startup) converted 103,186
complete SPORT0 frames from this run to 104,844 frames at 44.1 kHz. Both
channels used the fixed swap and inversion from the earlier test, with unity
gain and zero clipped samples. Two new OCTA-CAPTURE takes per velocity at
index 6 confirmed the attack over a 60 ms window. The correlation after
alignment exceeded 0.9999 for all corresponding pairs and stayed below 0.637
for cross-velocity pairs. The render's attack level was 23.4–23.5 dB below the
recordings. At velocity 101 the render's following 60 ms was below the
comparison's −80 dBFS floor, so the attack score alone covers that layer.

### Reversing dry playback gain

A separate diagnostic ROM used a 311 Hz tone in the left PCM plane and a
677 Hz tone in the right plane at the firmware's 43,403 Hz playback reference
rate. With pad level 72, center pan and multisample level 99, the original
firmware's measured digital gain was −29.90 dB at MIDI velocity 48,
−25.46 dB at velocity 80, −23.53 dB at velocity 100 and −23.44 dB at velocity
101. The gain was proportional to MIDI velocity from 48 to 127 for this
drum program. Repeating velocity 100 with a quarter of the source amplitude
returned the same transfer within 0.001 dB. The corresponding percussion
and bass probes at velocity 100 measured −29.03 and −24.17 dB with their
respective program settings. Use the transfer for the controls and route
that produced the recording when applying a source correction.

A take recorded through the voice engine already contains that engine's
attenuation. Applying the inverse gain to the source before packing allows
the same firmware controls to recover the recorded level on playback. With
unity output gain, the corrected index 6 render had less than 0.024 dB RMS
error in either channel in the first 60 ms against four unused takes at
velocities 100 and 101. The following 60 ms agreed within 0.39 dB. The
independent stereo kick at index 1 and velocity 80 showed that the original
SPORT slot order and an inversion of both channels give the matching phase.
Its attack correlation was 0.99999 in the original order and 0.77884 with
the channels swapped. Index 6 had nearly identical channels and produced
practically the same scores in both orders.

The measured transfer is digital. The converter, main-output level and
interface input gain still require independent analog calibration. A direct
inversion of the drum transfer would exceed nominal PCM full scale for 692
of the 1,759 indexed dry drum takes, by up to 10.93 dB. A bank-wide headroom
and output calibration must be established before building the complete bank.

### Note length and sample lead-in

Use Attack 0 and Decay 0 for the indexed dry capture, with the filter at
99 and effects bypassed. The SR-18 holds the voice while the note remains
on at Decay 0. Keep each drum or percussion note on until the full
waveform has decayed. Keep bass notes on through repeatable sustain for
loop fitting. The panel Attack and Release controls apply to bass.
[Alesis reference manual, p. 26](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=26)

The archive has a dry take for each of the 1,749 combinations of indexed
drum and percussion sounds `1`–`583` and velocities 48, 80 and 112 with
at least 50 ms between the final audible 50 ms window and Note Off.
An audit recalculated the endpoint of each of the 955 selected source
takes from its 44.1 kHz WAV after a 20 Hz high-pass at the fixed
−80 dBFS threshold. All 955 met the same 50 ms margin and had Attack 0
and Decay 0 in their capture plans.

For index `21`, the selected velocity-80 and velocity-112 source notes
were held for 1,550 ms. Their last audible windows ended at 400 ms.
With the same dry settings, fresh 250 ms gates attenuated the 350–400 ms
window much more than 1,000 ms holds. The factory-pad comparison for
programs `75` and `76` recovered that tail by applying the pad's Decay
setting in the firmware. The two program edits preserved the indexed PCM.
See [factory pad comparisons](qualification-log.md#sample-capture).

An isolated index 1 replay with the same 250 ms gate as the hardware stayed
within 0.022 dB per channel for the first 120 ms. With attack alignment and
the qualification 20 Hz high-pass, the first 100 ms after the nominal gate
had 8.2 dB less RMS on the left and 6.7 dB less on the right. The hardware
remained above −80 dBFS in that window. The gain correction alone leaves
the release outside the 1 dB limit.

An interleaved dry hardware session repeated the index 1 kick at velocity
80 with notes held for 95, 250 and 1,100 ms. The two short takes still had
audible signal in the last active 50 ms window ending 150 ms after the
scheduled Note On. That window ended at 300 ms for both 250 ms takes and at
550–600 ms when held past the natural decay. The held recordings preserve the
sample tail that the dry voice would attenuate after an earlier Note Off.
[Alesis reference manual, p. 26](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf)

In the original firmware replay, the raw stereo output matched the held
case until 0.402 ms after the last MIDI byte of the 95 ms Note Off and
0.415 ms after the 250 ms Note Off. The following 10 ms reduced the early
release by about 38 dB relative to the held sample. These digital timings
are relative to the emulated UART and need an independent hardware
transport measurement for gate qualification.

A second diagnostic image removed 44 quiet source frames before the
index 1 attack. The attack moved from 1.97 to 0.98 ms after the final Note On
byte at the same detection threshold. Against the two fresh 95 ms hardware
takes, the worst per-channel RMS difference in the first 100 ms after the
nominal gate dropped from 5.49 to 1.68 dB with the qualification high-pass.
The right channel still exceeds the 1 dB limit. At 250 ms, the same window
agreed within 0.84 dB, with both sides below −80 dBFS. The held takes kept
attack correlation above 0.9996. Each reconstructed sound still needs its
own lead-in measurement.

### Channel count and source-rate candidates

Five dry drum indices at velocity 80 were built as stereo records at
44.1 kHz and as mono records. The mono ROM kept index 6 at 44.1 kHz and used
32 kHz for 26, 22.05 kHz for 445, and 11.025 kHz for 40 and 556. Their five
records, including sample headers, shrank from 301,448 to 85,382 bytes.
The unchanged firmware played both representations. Against two new stereo
hardware takes per index at 44.1 kHz, the mono renders showed at most 0.081 dB
per-channel RMS error and 0.041 dB dominant octave-band error across the first
two 60 ms windows after attack alignment. The lowest stereo waveform
correlation in those windows was 0.99928. The stored rates are measured
reconstruction choices. The factory rates remain unknown.

The original selection for index 6 shortened its natural tail in both ROMs.
Extending the archive selections for 6 and 445 by 100 ms using the
qualification noise floor restored their tails in a second mono replay.
Across the five sounds, the worst RMS error in any audible 50 ms window of
the held notes was then 0.147 dB per channel. The final mono records use
98,612 bytes. The tested notes were held through their decay. Earlier
Note Off, other velocities and pitch still need their own comparisons.

The initial velocity-80 screen across 583 indexed drum and percussion sounds
estimated 42.3 MiB for sample records. It flagged 66 takes with activity near
or past Note Off. Re-recording those sounds with a 6.5-second gate showed
that 63 decayed at least 50 ms beyond the old gate. Their attacks matched the
archive with correlations above 0.9975. Index `392` had the longest measured
decay, with the last active bin ending 3.95 seconds after Note On.
Two nine-second holds confirmed the 2.05-second endpoint for index `342`,
whose first take had a borderline raw tail level. All four sessions recorded
zero xruns and zero dropped MIDI events at 44.1 kHz and 512 frames.

The updated estimate is 46.5 MiB for velocity-80 sample records at a −30 dB
upper-band energy limit. It applies a 20 Hz high-pass and a −80 dBFS threshold
to locate the final active 50 ms bin and keeps an extra 50 ms where available.
At a −20 dB upper-band energy limit, the projection is 40.5 MiB.
These estimates cover one velocity per drum or percussion index. The directory,
bass, additional velocity layers and programs add to the required capacity.

Twelve of the sounds flagged at both velocities 48 and 112 were held for
at least 6.5 seconds with the dry controls. At each of the 24 combinations,
the selected take had audible activity at least 50 ms beyond the original
recording's Note Off. The attacks matched the archive above 0.99929.
Index `392` reached 4.55 seconds
at velocity 112. The first velocity-48 take of `392` failed the raw tail
check. Two longer retakes passed and matched above 0.99967 in both aligned
60 ms windows. The three sessions recorded zero xruns and zero dropped
MIDI events at 44.1 kHz and 512 frames.

Against the held velocity-80 takes, both 60 ms windows correlated at least
0.98 in 18 of the 24 comparisons. Keep separate sources for index `378` at
112, `365` at 48, and `360` and `392` at both tested extremes. The two
extremes of `360` and `392` also differed from each other, with attack
correlations below 0.16. For the other 18 pairs, aligning the attack and
applying one gain factor from the first 60 ms held the RMS difference
below 0.381 dB in every audible 50 ms window
through the decay. This screens for PCM reuse at the measured velocities.
Velocity boundaries and replay through the firmware still need verification.

An additional 16 index and velocity pairs had raw activity near or after their
original Note Off. They were retaken with a 6.5-second hold at velocity 48 or
112. With the 20 Hz high-pass and −80 dBFS threshold, index `211` at velocity
112 was the only pair with activity at least 50 ms past its original gate.
Its last active bin ended at 1.80 seconds, 200 ms beyond the original gate.
Fifteen attacks matched their archived takes above 0.99819. The archived
attack for `393` at velocity 48 could not be aligned above the pre-roll level.
Two fresh repeats matched the new attack above 0.99951. The three sessions at
44.1 kHz and 512 frames recorded zero xruns and zero dropped MIDI events.

### Testing discrete bass velocities

Use `tools/bass_velocity.py` to propose additional velocity layers at one
measured MIDI key. Supply dry indexed manifests for the existing anchor
and the requested velocities. The output plan goes beside the original
so relative sample paths still resolve. For example, with the local
recordings for index 600, run the following from the repository root.

```sh
c=build/local/captures
python3 tools/bass_velocity.py build/local/bank-plan.json build/local/bass-trial.json \
  --index 600 --note 60 --anchor 80 --velocity 48 --velocity 112 \
  --manifest "$c/sr18-indexed-bass-note60-for-kits-00-02/extracted/manifest.json" \
  --manifest "$c/sr18-dry-bass-note60-extended-v48/extracted/manifest.json" \
  --manifest "$c/sr18-dry-bass-note60-extended-v112/extracted/manifest.json" \
  > build/local/bass-trial-evidence.json
```

The screen checks the MIDI selection and gate, event and WAV hashes, dry
controls and preamp settings. It aligns each attack to the anchor within
6 ms at 1/16-frame resolution. Every pair must reach 0.995 stereo
correlation in both 60 ms windows. In each window, the RMS gain of each
channel after mean removal must agree with the velocity ratio within
0.5 dB. The new layers reuse the anchor's PCM and tuning at exactly the
requested key and velocities. The tool rejects overlaps, ambiguous
anchors and plans that would exhaust the 16 slots before all additions
fit. No intermediate velocities are inferred.

To screen multiple keys together, put the input manifests for each key
in a JSON list. Paths are relative to the list file. For example, place
`requests.json` in the capture directory defined above with this content.

```json
[
  {"index": 600, "note": 60, "velocities": [48, 112],
   "manifests": ["sr18-indexed-bass-note60-for-kits-00-02/extracted/manifest.json",
                 "sr18-dry-bass-note60-extended-v48/extracted/manifest.json",
                 "sr18-dry-bass-note60-extended-v112/extracted/manifest.json"]}
]
```

```sh
python3 tools/bass_velocity.py build/local/bank-plan.json build/local/bass-batch.json \
  --anchor 80 --batch "$c/requests.json" > build/local/bass-batch-evidence.json
```

Use one request per distinct index, key and set of new velocities.
Programs sharing the same mapping need only one proposal. To use
different anchors in the same batch, omit `--anchor` and specify an
integer `anchor` in every request. For example, index 602 uses velocity
112 to test 48 and 80, while index 619 uses 48 to test 80. See the
[hardware comparison](qualification-log.md#bass-velocities-from-different-anchors).

The tool resolves every anchor against the original plan. It checks
overlap and the 16-slot limit against the accumulated output. A proposed
layer can neither supply an anchor nor be overwritten during the batch.
Each comparison records the index, note, anchor, tested velocity and both
audio hashes. A rejected request prevents the entire plan from being
written. Keep the request list and evidence with the local captures.

Freeze the rebuilt image before comparing independent preset captures.
The screen cannot establish sustain, release, stock effects or the
original factory velocity boundaries.

### Adding bass sources at the measured velocity switches

The 997-record bank has no unreferenced sample names or identical sets
of PCM planes. Five additional records would exceed the firmware limit.
The following procedure uses three new sources and retires one old
record. All five sources were checked at the recorded key with 7,400 ms
gates. See the [preset comparisons](qualification-log.md#firmware-playback-on-both-sides-of-five-bass-switches).

Use the original dry indexed WAV at 44,100 Hz with its manifest. For
each new source, run the following from the repository root, substituting
the SHA-256 of the extracted take. The example fits index 596 at velocity
112. The output JSON is one sample specification for the local ROM plan.

```sh
python3 tools/bass_source.py "$manifest" "$digest" "$local/V596N060.wav" \
    --lead 80262 --period 29161.87 --gain-db 11.183242317256187
```

The lead begins one 44-frame bin before the detected attack. For a
one-shot it specifies the entire retained length. Supply a measured
period in capture frames for loops. The period search for these two
takes used the largest late autocorrelation peak near the observed
repeat, followed by fractional refinement against 3–6 seconds of the
held waveform. The tool selects the integer source rate between 43,000
and 43,403 Hz that minimizes repeat error after Q15 step truncation on
the SPORT clock. It fits the mono mean on the integer player grid using
linear interpolation and a squared penalty of 0.01 against the
band-limited resampling estimate. The normal equations are symmetric
tridiagonal because each observation uses two adjacent samples.
Use `build_sound_rom.py --zero-crossings` for the final cuts.

| Source | Input velocity | Lead | Period | Gain dB | Stored Hz | Packed loop start | Loop frames |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V596N060 | 112 | 80,262 | 29,161.87 | 11.183242317256187 | 43,295 | 78,467 | 28,629 |
| V598N060 | 112 | 24,696 | 36,231.03 | 11.183242317256187 | 43,025 | 23,866 | 35,347 |
| V614N060 | 48 | 12,348 | — | 19.271127023148075 | 43,403 | — | — |

The low-velocity 614 sound fell below the audible floor after its
initial decay. Treat it as a one-shot on this key. The faint later
signal in the held recording does not establish an audible loop.
On the previous velocity-80 takes at note 60, 614 and 615 agreed within
0.044 dB in aligned 50 ms windows over 7.1 seconds. Reuse the shorter
B615N060 loop for both. Remove B614N060. Raise B615N060 by
`20 * log10(gain[99] / gain[93])` using the firmware level table.
Set the existing 615 layers to level 93 and the existing 614 layers
to level 95 to retain the previous program gain correction.

Add the following discrete layers at their played root keys with zero
tuning and zero velocity-to-tune. Each velocity gets its own slot.

| Index | Note | Velocities | PCM record | Layer level |
| ---: | ---: | --- | --- | ---: |
| 596 | 60 | 111, 112 | V596N060 | 99 |
| 598 | 60 | 111, 112 | V598N060 | 99 |
| 614 | 60 | 48, 75 | V614N060 | 99 |
| 623 | 43 | 111, 112 | B624N043 | 99 |
| 632 | 43 | 111, 112 | B633N043 | 93 |

At note 43, the velocity-112 attacks of 623 and 632 matched indexed
velocity-80 takes of 624 and 633 respectively. Correlations exceeded
0.99987 in both windows. The measured gains were +2.925 and −0.701 dB.
Subtracting the linear velocity change of +2.923 dB gives the two
level choices above. These are measured reconstructions. The original
directory names, sample boundaries and rates remain unknown.

### Testing discrete bass transpositions

Start with the [five-switch image](#adding-bass-sources-at-the-measured-velocity-switches).
At velocity 80, indices 608 and 632 on key 43 agreed within 0.013 dB
in aligned 50 ms windows over 8.7 seconds. Keep B608N043 for both.
Change only the three B632N043 references (velocities 48, 80 and 110)
and remove that record. Retain B633N043 for the upper velocity layer.

Use the freed slot for index 600. At keys 43 and 52 the indexed attacks
agree after transposition. Using key 60 instead produced correlations
around 0.77. Leave its layers unchanged. Fit the velocity-80 indexed
capture at key 52 with an 8.8 second gate. A repeat of 29,840.565
capture frames follows the initial transient. The selected length and
rate below are reconstruction parameters. The original ROM is unavailable.

```sh
python3 tools/bass_source.py "$manifest" "$digest" "$local/B600N052.wav" \
    --lead 28665 --period 29840.565 --minimum 41200 --maximum 41500 \
    --gain-db 14.105803030820947
```

Append the resulting record. Add separate root-52 slots at key 52,
level 99, for velocities 48, 80 and 112 after checking linear velocity
gain against 80. The aligned record uses 54,648 frames at 41,307 Hz.
The loop starts at frame 26,698 and crosses upwards at both ends.
Capture and rendered audio remain at 44,100 Hz.

For each proposed transposition provide paths to the dry indexed
manifests relative to the request list. Include both keys at the same
velocity. For example, a single request for key 43 looks like this.

```json
[{"index":600,"source":52,"note":43,"velocity":80,
  "manifests":["key52/extracted/manifest.json","key43/extracted/manifest.json"]}]
```

```sh
python3 tools/bass_keys.py "$local/base.json" "$local/requests.json" \
    "$local/candidate.json" > "$local/evidence.json"
python3 tools/program_coverage.py --zero-crossings "$local/candidate.json" \
    > "$local/coverage.json"
```

The tool checks MIDI selection, Note On and Note Off, controls, take
hashes and capture quality. It resamples the source at the equal-tempered
ratio `2 ** ((source - note) / 12)`. Both 60 ms windows must reach
0.995 correlation and stay within 0.5 dB on each channel at one common
fractional alignment strictly inside the search interval. No level
correction is fitted. Every supplied matching pair must pass. The new
layer copies a unique playable root from the input, with one key and
one velocity. Existing mappings cannot be overwritten or new layers
used as anchors during the same batch.

| Indices | Root | Added keys | Velocities |
| --- | ---: | --- | --- |
| 585, 601, 609, 612, 621 | 52 | 60 | 48, 80, 112 |
| 586, 598, 610 | 60 | 52 | 48, 80, 112 |
| 587, 600, 611 | 52 | 43 | 48, 80, 112 |
| 591, 595, 605, 617, 618 | 60 | 43, 52 | 48, 80, 112 |
| 608 | 43 | 52, 60 | 48, 80, 112 |
| 611 | 52 | 60 | 80, 112 |
| 630 | 52 | 43, 60 | 48, 80, 112 |
| 632 | 43 | 52, 60 | 48, 80 |

The first build used the unchanged PCM gain. For the calibrated build,
set `source_gain_db` to +0.36 on B608N043 and −0.72 on B617N060. These
corrections use preset recordings and affect every key sharing those
records. Keep the root-60 B600N060 record and upper B633N043 layers
unchanged.

These tests establish an attack match only. Check sustained pitch,
level and release separately using [firmware playback](qualification-log.md#bass-key-transposition).

### Sharing the key-60 bass source

Start from the eight-velocity image beginning `8bbec9e7`. In dry
programs 01, 06 and 08, key 60 has a common waveform over the measured
holds. Use a single stereo record and keep the distinct layer gains.
This procedure tests one reconstruction. It does not establish the
sample names or loop positions in the original ROM.

1. Keep B619N060 and remove B602N060 and B606N060. On B619N060 set
   `source_gain_db` to `20 * log10(gain[99] / gain[95]) + 0.08` using
   the firmware level table. The 0.08 dB adjustment centers the earlier
   dry attack residuals. Retain the original WAV, rate and loop.
2. Point the existing key-60 layers of 602, 619 and 606 at B619N060.
   Set level 95 on 602 and 619 and level 93 on 606. The difference
   between 93 and 95 is about −0.717 dB, close to the previous
   −0.715 dB source correction on B606N060.
3. Keep all program settings and discrete velocities. Use 48 and 80
   on 619, and 48, 80 and 112 on 602 and 606. Leave 619 at 112 open.
   Rebuild with zero crossings and verify all assignments by sample
   name after the directory indices move.

Compare matched notes from a dry preset capture against the coverage
report of its planned ROM. For example, use the long velocity-80 session.

```sh
python3 tools/bass_sustain.py "$local/coverage.json" "$capture" \
    --program 1 --program 6 --program 8
```

The tool checks the capture against its MIDI, original raw windows and
coverage. It compares pairs at equal key and velocity. It uses the two
60 ms attack windows for the initial match and fixes the offset and
gain for the entire comparison. After the 20 Hz high-pass, interpolate
the first signal at that offset. Compare both channels separately in
complete 50 ms windows, stopping at least 50 ms before scheduled Note
Off. The report gives the weakest waveform correlation and the largest
gain deviation from the attack, with their window starts. A silent
channel leaves the comparison unresolved. Use the separate
[firmware comparison](qualification-log.md#shared-bass-source-at-key-60)
to assess the actual bank.

### Low bass repeats at keys 43 and 52

Record dry index 602 at velocity 80 with an 8,800 ms gate on each key.
For each indexed WAV, use its extracted manifest and digest to compare
the interval from 4.5 through 8.5 seconds after onset with earlier audio.

```sh
python3 tools/bass_period.py "$manifest" "$digest" --start 198450 --end 374850
```

The tool averages both channels, subtracts the mean of the entire input
and computes normalized correlation over equal-length windows. It ranks
strict local maxima at integer lags, then interpolates each peak with a
three-point parabola. A strong peak can span multiple cycles.

| Key | Strongest lag (44.1 kHz frames) | Correlation | Chosen period | Lead (frames) | ROM Hz | Packed frames | Loop index |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 43 | 40495.23136569268 | 0.999980 | lag / 5 | 50715 | 34713 | 46135 | 39760 |
| 52 | 61015.86434750948 | 0.999959 | lag × 9 / 114 | 55125 | 34561 | 46833 | 43058 |

These shorter repeats fit the available space. They are reconstruction
choices. The original sample rates and loop addresses remain unknown.
Use the source fitter with 34,500–35,200 Hz and 17.14579291086116 dB.
The packed loop lengths are 6,375 and 3,775 frames after zero-crossing
alignment. Both ends of each seam cross zero in the same direction.

For each key use its own root and assign only velocities 48, 80 and 112
to indices 602 and 606 at levels 95 and 93 respectively. Index 619 uses
level 95 at velocities 48 and 80. Its velocity-112 attacks differed by
over 6 dB from the velocity-scaled reference on both keys and remain open.

The new image has 999 records and 4,174 unused bytes. All 997 existing
sample records match the prior image byte for byte when resolved by name.
A second build reproduced SHA-256
`39d77d36f3fbdbbf389832b0f0d7f2708c22940a8964bb86513ecd9e42c3e026`.
See the [independent comparison](qualification-log.md#low-bass-comparison-at-keys-43-and-52).

### Shared percussion at indices 408 and 411

The earlier bank stored two short versions of the same measured sound.
Replace D408V080 and D411V080 with S408V080. Use the long dry take from
index 408 at velocity 80, SHA-256
`ba4a363204c7d63ff6da4d2308a2d9adccb1d2e9e7685c438e3736adb7f9f934`.
Start at frame 2,112, 44 frames before the measured onset. Use
`bass_source.encode` with 8.264416361832138 dB gain, 24,000 Hz and 24,960
mono frames. The resulting 1.04 s one-shot has zero endpoints. The rate
is a reconstruction choice within the ROM budget. All recordings and
output comparisons use 44,100 Hz.

Keep separate multisample indices. Give each three single-velocity
layers at 48, 80 and 112, key and root 64, level 99. Use 408 as the
representative for percussion pad 7 (slot 19) with Attack 0, Decay 99
and Tune 0. The fitted program, level and pan values follow in that order.

```text
39 60 50    41 66 42    42 77 37    45 84 37    48 62 50    49 82 39
50 82 39    53 63 41    62 65 39    70 84 40    71 40 41    72 62 40
73 70 44    74 82 40    75 77 39    76 56 42    77 65 41    85 62 50
89 76 50    93 80 50    95 68 39    98 65 40
```

The plan records each ambiguity in the optional `shared_pcm_pads` array.
An entry looks like
`{"program":39,"layer":"percussion","pad":7,"candidates":[408,411]}`.
`program_coverage.py` requires a unique explicitly assigned pad, at least
two distinct drum indices including its representative, and byte-identical
packed multisample records across all candidates. This checks the rebuilt
bank. The original factory selection remains unknown.

The aligned bank has 998 samples, 710 unused bytes and SHA-256
`24fe28431c49687c5b52bc905ed5546d192568e622c6342f0c2b001e281cc0cd`.
All 997 retained sample records match by name and bytes. The coverage
report keeps 5,929 mapped cases and lists 66 as `shared_pcm`, 1,941 without
an explicit assignment and 164 with missing layers. Select provisional
cases separately with `preset_capture.py --shared-from REPORT`.
`--mapped-from` continues to select only mapped cases.
See the [hardware comparison](qualification-log.md#percussion-pad-7-at-indices-408-and-411).

### Five further pairs of pad sounds

Start with the 998-record bank above. Keep both multisample numbers of
each pair and the existing single-velocity layers at 48, 80 and 112.
Replace their twelve D records with the six one-shots below. Use the
lower index as a provisional representative in `shared_pcm_pads`.
The separate velocity-112 take for 437 and 439 matters. On index 437
the dry velocity-80 and velocity-112 attack correlations were only
0.776 and 0.818 across the two windows.

Use `tools/pad_source.py` on the indexed dry WAVs. It starts 44 capture
frames before the detected onset and reads only the held interval.
It fits the SR-18 linear interpolation model, sharing one onset across
stereo channels. The default averages left and right before fitting.
For S203V080 pass `--stereo` to preserve both channels. Use 36,000 Hz
for these fitted sources and gain 8.264416361832138 dB for velocity
80 or 5.341612341406989 dB for velocity 112. The storage rate fits
the available ROM space. Capture and output remain at 44,100 Hz.

| PCM | Indices | Frames per channel | Extracted WAV SHA-256 |
| --- | --- | ---: | --- |
| S149V080 | 149, 150 | 11,160 | `68043d91593e2deeeac5ea57a51b30a2569898599de434d1a1a3999525e6cf1a` |
| S203V080 | 203, 204 | 90,000 | `b6ca015fefb6a3cc445c2f1c6ff7362b7a1bc1797459e1f0e829d40b87039113` |
| S216V080 | 216, 218 | 44,280 | `4485437845a0c2b68fec97b8234677518a4255e509a2bf900bdb7d23a29aa528` |
| S404V080 | 404, 406 | 97,920 | `ae2dd0e4c306518e0e8482e61355919239923634fb5584508883eaebc2c6b30b` |
| S437V080 | 437, 439 | 20,880 | `4dd8d706e7476e46ec65ba02d3da4cfece0dc0e4f7c3e77b11adce42e16ff540` |
| S437V112 | 437, 439 | 20,880 | `f48600a170776951dd70c7c26e42b6c559fefdfaadd0c76bf507aaa674a1d341` |

For example, use the full S203V080 digest in the second argument.
The tool prints a sample entry for the local build plan.

```sh
python3 tools/pad_source.py "$manifest" "$digest" build/local/S203V080.wav \
    --rate 36000 --frames 90000 --gain-db 8.264416361832138 --stereo
```

Use pad Attack 0, Decay 99, filter frequency 99, output 0, EQ 0 and
effect send 0. The rows below give the fitted level, pan and tune for
each program. Drum and percussion pad numbers start at one.

| Pair | Layer | Pad | Program / level / pan / tune |
| --- | --- | ---: | --- |
| 149, 150 | Drum | 9 | 84/80/50/0 |
| 203, 204 | Drum | 6 | 45/44/45/0, 62/39/33/0, 63/48/24/0, 70/54/33/0, 73/40/50/0 |
| 216, 218 | Drum | 6 | 74/81/50/0, 85/88/24/0 |
| 404, 406 | Drum | 11 | 47/80/59/0, 80/75/61/0 |
| 437, 439 | Percussion | 5 | 99/93/50/0 |
| 437, 439 | Percussion | 6 | 47/92/50/0, 48/97/50/0, 53/99/50/0, 71/75/50/0, 72/90/50/−2, 76/89/50/0, 77/97/50/−2 |
| 437, 439 | Percussion | 12 | 45/99/68/0, 73/80/67/0, 74/99/63/0 |

Build with zero-crossing alignment. All six packed samples retain
the listed lengths and zero endpoints with no loop. All 986 retained
records match by name and bytes, including the original loop data.
The 992-record image has 16,168 unused bytes and SHA-256
`5d66ad1efe0d68ee09fa9ba62dba0ffd470e3d8c0c2fdf230fdede45d35ff1c8`.
The 8,100 targets include 5,929 mapped, 129 provisional, 1,878 without
an explicit assignment and 164 missing layers. See the
[comparison with hardware](qualification-log.md#five-additional-pad-pairs).

### Tuned percussion pad 8

The untuned dry attacks of percussion pad 8 in 27 programs had a peak
near 923 Hz. With master effects bypassed the peak moved to 978 Hz
in program 39 and 733 Hz in the other 26. The pitch ratios suggested
+1 and −4 semitones. Directly measuring those settings on the SR-18
avoids the interpolation error of stretching an attack after capture.

For example, prepare a reference for program 54 with

```sh
python3 tools/preset_capture.py build/local/captures/tuned-54 54 \
  --layer percussion --pad 8 --velocity 80 --profile dry --dry-tune -4 \
  --pad-gate-ms 450 --window-ms 1300
```

This sends signed property 42 with the dry pad controls and retains
the factory sound selection. The default remains zero. Use
`fit_pad_mix.py` with the resulting dry manifest and the effects-bypassed
take at the same velocity. The report records the supplied `dry_tune`
and carries it into matching candidates. The independent `--fit-tune`
search requires a zero-tuned reference.

For each program, both 60 ms windows at velocity 80 agreed on one
level and pan pair within 0.12 dB. The lowest channel correlation was
0.99604. Use multisample 409, the single compatible indexed reference
in the original dry comparison, for slot 20. Set attack 0, decay 99,
filter 99, main outputs, send 0 and mix EQ 0 for the playback test.

| Tune in semitones | Program / level / pan |
| ---: | --- |
| +1 | 39/60/21 |
| -4 | 43/71/65, 44/60/21, 54/64/66, 55/62/59, 56/65/63, 57/64/60 |
| -4 | 58/60/58, 59/59/61, 60/63/54, 61/65/62, 63/59/61, 64/65/57 |
| -4 | 65/68/21, 66/58/61, 67/60/60, 68/63/57, 69/63/63, 79/66/62 |
| -4 | 80/66/59, 81/52/58, 84/56/21, 87/68/61, 89/75/21, 92/65/59 |
| -4 | 95/68/60, 96/56/63 |

Rebuild mono `D409V080` with `pad_source.py` from indexed dry take
`52527fff3c66c190c2f71307869da1adf6081fc0776d0b73806647abcc1171db`
using 8.264416361832138 dB gain. The replacement stores 12,000 frames
at 12,000 Hz in place of 3,984 at 5,200 Hz. These are reconstruction
settings. Capture and playback comparisons use 44,100 Hz. The aligned
record has zero endpoints and no loop. All 991 other packed samples
are byte-identical. The resulting image has 136 bytes free and SHA-256
`25b1af635fb9829c3cd60feb60a68f1ff4bfe8407a29c7289f4b019912c541cd`.
Of 8,100 targets, 6,010 are mapped, 129 have provisional shared PCM,
1,797 lack an explicit assignment and 164 lack a matching layer.
See the [independent comparison](qualification-log.md#tuned-percussion-pad-8).

### Tuned percussion pad 12

The dry sound and kit gain comparisons point to index 457 for slot
24 in seven more programs. The untransposed and bypassed attacks
suggest +1 semitone. Record velocity 80 dry with that tuning and
again with factory pad controls and master effects bypassed. Repeat
programs 48, 53 and 77 with a second gate and include velocity 112.
Keep the same preamp settings. Use the original firmware level table
and the 0.12 dB gain tolerance.

```sh
python3 tools/fit_pad_mix.py "$firmware" --consensus \
  --dry "$dry80" --dry "$dry80_112" \
  --observed "$bypass80" --observed "$bypass80_112"
```

The optional consensus groups by profile, program, layer, pad and
note. For each observed WAV hash, collect all settings compatible
with any dry reference at the same velocity. Intersect the nonempty
sets across distinct observed WAVs. A conflict means that matched
takes have no common setting. Inspect the unmatched hashes separately.
A single compatible setting estimates the controls only for matched
takes. It does not establish a sound ID or validate the other velocities.

| Program | Level | Pan | Tune | Matched / observed |
| ---: | ---: | ---: | ---: | ---: |
| 48 | 86 | 23 | +1 | 2/3 |
| 53 | 89 | 29 | +1 | 2/3 |
| 71 | 71 | 26 | +1 | 1/1 |
| 72 | 85 | 29 | +1 | 1/1 |
| 76 | 70 | 28 | +1 | 1/1 |
| 77 | 88 | 19 | +1 | 1/3 |
| 94 | 88 | 29 | +1 | 1/1 |

All four unmatched observations missed the 0.995 waveform correlation
threshold in at least one attack window. Only velocity 112 matched
for program 77. Assign these seven slots to MD000457 with attack 0,
decay 99, filter 99 and output, EQ and send 0 for the bypass test.
Leave programs 08 and 27 at tune 0 and decay 0. The resulting image
with the previous PCM has SHA-256
`008fadd7f63445136be7484da875ed59e7eadecd6a8b6a4514bc6f6184b4c2ff`.

The [independent gate tests](qualification-log.md#percussion-pad-12-with-index-457)
showed that the existing PCM ended too early. Fit two longer mono records
with `tools/pad_source.py`. Keep the name D457V080 for the second slot,
which serves velocities 80 and 112. Its new source is a louder velocity-112
strike. Remove the previous `source_gain_db` from both records since the
fit includes the gain. Use the following parameters before aligning the
zero crossings.

| Record | Source velocity | Rate Hz | Frames | Gain dB |
| --- | ---: | ---: | ---: | ---: |
| D457V048 | 48 | 22,050 | 9,261 | 12.70126156657738 |
| D457V080 | 112 | 21,000 | 38,850 | 5.341612341406989 |

Use the original indexed dry velocity-48 WAV
`d46bf026863d673ae9da381bb4407786c590010c9a4367a3737625e9b41ed82f`.
For the upper layer, record three dry strikes with a 3,000 ms gate and
3,750 ms window on program 00, drum pad 1, MIDI channel 10, note 36.
Use the first take
`8c338130f65de11df5945d793014ecaa28e806a79b4cfd64cc9fcc32c1115baf`.
Also set decay 99 on slot 24 in programs 08 and 27. The aligned result
has SHA-256
`18b6064705782dcff8a5b767d8870e9173fda852b7a70fcdd7569e101549172c`.
The rates above are storage choices for this reconstruction. The
factory PCM rates remain unknown.

For the low-frequency noise trial add `--highpass-hz 70` only when
fitting D457V080. The optional filter operates on the held 44.1 kHz
segment before downmix and resampling. It applies the same real gain
`f^4 / (f^4 + cutoff^4)` to both channel spectra with at least one
second of zero padding. The cutoff is the half-amplitude point. The
default leaves both channels unfiltered. This trial changes only one
packed sample relative to the unfiltered image and has SHA-256
`9849f9852291934ace432e6f4dd00a35b116323d6d5abe56d2217ea725dbd646`.

Keep the filtered image for further work. Of the 993 sample records,
only D457V048 and D457V080 changed relative to the previous bass image.
The packed endpoints and loop entries are zero. The 32 MiB image has
2,400 bytes free. The 100-program grid gains 21 mapped targets and
now has 6,033 mapped, 129 provisional, 1,776 without an explicit
assignment and 162 without a matching layer.

### Tuned drum pad 2

Start with the [compact bank](#compact-packing). Indexed dry comparisons
suggest MD000091 for drum slot 2 in programs 57, 59, 61, 63 and 67.
On channel 10, note 38, record a dry strike tuned up one semitone and
a factory strike with master effects bypassed for each program. Use
velocity 80, a 650 ms gate and a 1,700 ms window. Run
`tools/fit_pad_mix.py` with `--consensus` and the 0.12 dB tolerance.
Each pair admits one setting. Levels in program order are 78, 82, 81,
84 and 85. All five use pan 50 and tune +1. Set attack 0, decay 99,
filter 99, output 0, EQ 0 and send 0 for this bypass comparison.

Keep the three velocity selectors on D091V080. Replace its 6,368 stereo
frames at 8,300 Hz with a fit from the indexed velocity-112 dry strike
held for 1,550 ms. Remove the old source gain since the fit applies it.

```sh
python3 tools/pad_source.py "$manifest" \
  fb8d526165c81027e57ad8c091d6e94d921d804d33bc131e8ec0c694eeb7cfad \
  D091V080.wav --stereo --frames 8060 --rate 7000 \
  --gain-db 5.341612341406989 --compensate
```

The optional correction compares the captured and predicted stereo
power in complete 25 ms windows on the root-key player grid. Use one
gain for both channels, interpolated between window centers. Limit
the boost to 2 dB and use unity for source blocks below −80 dBFS or
silent predictions. This can recover level lost to interpolation.
Frequencies outside the stored bandwidth remain missing.

Build with zero-crossing alignment. The image has SHA-256
`6d942e42964eb71696416613b6ea93afa66cb17805a33d3fc00b2d16829179ab`
and 200 bytes free. All 992 other sample bodies match the compact bank.
All 993 records have zero endpoints and zero at each declared loop
start. The [hardware comparison](qualification-log.md#drum-pad-2-with-index-91)
covers the 15 newly mapped cases. The 8,100 targets now include 6,048
mapped, 129 provisional shared PCM, 1,761 without assignments and 162
missing a layer.

### Tom levels and decay

Firmware 1.02 initializes a voice with Attack 0 and Decay 1–98 at
`0x1b6f0`–`0x1b72c` and `0x1b87e`–`0x1b88a`. The routine at
`0xffa12354` uses an integer divisor of `max(1, floor(code² / 2))`.
The envelope update at `0xffa0b5be` moves the current value toward
zero by a fraction of the remaining amplitude. Estimate the slope
before rounding using one update per eight native stereo frames.
The update interval is inferred from the hardware slopes and tested
by replay. Codes 0 and 99 use separate paths.

```text
step = floor((65000 × 32768) / divisor)
loss_dB_per_second = −20 × log10(1 − step / 2³¹) × (400000000 / 9216) / 8
```

Compare a dry kit strike at level 72, pan 50, tune 0, Attack 0 and
Decay 0 to a strike with factory controls and master effects bypassed.
Use equal preamp settings, a 250 ms gate and velocity 80.

```sh
python3 tools/fit_pad_mix.py "$firmware" --dry "$dry" --observed "$bypass" \
  --fit-tune --fit-decay --consensus
```

Check waveform correlation in both 60 ms windows at each tuning. Fit
the stereo gain change over 22 consecutive 10 ms bins using the
observed time scale. Require both channels above the analysis floor.
Use the intercepts to estimate level and pan. Take the nearest decay
slope within 0.2 dB/s of the channel mean. Require the gain errors
at onset and the RMS residual across bins to fit the 0.12 dB tolerance.
Neighboring codes can be closer than the slope tolerance. Treat the
code as an estimate and check the complete tail independently.

| Code | Predicted loss dB/s | Measured loss dB/s |
| ---: | ---: | ---: |
| 82 | 13.904 | 13.899–13.910 |
| 84 | 13.250 | 13.208 |
| 95 | 10.360 | 10.267–10.395 |
| 98 | 9.734 | 9.730–9.830 |

The dry gain comparisons give one compatible sound index per slot.
The largest RMS fit residual is 0.032 dB. Start from the
[higher-rate index 91 image](#overlapping-unused-slots). Each cell
lists index, level, pan, tune and decay in order. Use Attack 0,
filter 99, output 0, EQ 0 and effect send 0.

| Program | Drum 7 | Drum 8 | Drum 9 |
| ---: | --- | --- | --- |
| 44 | 273, 74, 23, 0, 82 | 276, 71, 50, 0, 82 | 276, 73, 76, −3, 84 |
| 54 | 270, 77, 23, 0, 98 | 270, 77, 50, −2, 98 | 277, 76, 76, −3, 98 |
| 58 | 273, 75, 23, 0, 95 | 276, 75, 50, 0, 95 | 276, 75, 76, −3, 95 |
| 60 | 273, 70, 23, 0, 95 | 276, 70, 50, 0, 95 | 276, 70, 76, −1, 95 |
| 62 | 270, 71, 24, 0, 95 | 277, 71, 50, 0, 95 | 282, 71, 78, 0, 95 |
| 64 | 270, 86, 23, 0, 98 | 270, 86, 50, −2, 98 | 277, 92, 76, −3, 98 |

The aligned image has SHA-256
`6254621cbd5431d90fa339415cac4497d5ebe741df07def543078c6f96996514`.
Exactly 54 target rows gain assignments. The 8,100 cases include 6,102
mapped, 129 provisional shared PCM, 1,707 without assignments and 162
missing a layer.

The [hardware comparison](qualification-log.md#drum-pads-7-to-9-with-active-decay)
found an excess gain on the shared velocity-48 recording J0034992.
The older record had no source trim. As a diagnostic set the layer
level to 89 instead of 99 at velocity 48 on indices 272 and 273. The
firmware gain table gives −5.196 dB. Only two bytes change. SHA-256 is
`7103be98945d96fc603cc46e39b78ded34334e5eb65b4ee341861189ed3fc74b`.

For the longer version start again at layer level 99. Use
`tools/pad_source.py` with `--rate 18000 --frames 19800` on each
indexed dry WAV below. Use the default mono fit. The two channels
of the previous shared stereo record correlated at 0.999997.
The first two 60 ms windows of the velocity-48 dry attacks on 272
and 273 correlated at 1.000000 and 0.999999 after alignment. Keep
their shared name and use the strike from 273. Retain distinct
upper records. The two velocity-112 attacks differ by 4.71 dB and
their second windows correlate at only 0.7284.

| Record | Gain dB | Extracted WAV SHA-256 |
| --- | ---: | --- |
| J0034992 | 12.70126156657738 | `7a97fb127997269414f350490ade9b884ffc9377a0b9cc3d73b961fa3b33d015` |
| D272V080 | 8.264416361832138 | `267a1b80ae3f03538449796a98a192f2599c4e751382cd74437825734a96481e` |
| D272V112 | 5.341612341406989 | `8db0b4a8f390e81dc2056ce827d5f4acc8db32f0c90512ae7fa309dc288d979d` |
| D273V080 | 8.264416361832138 | `8102c08a16305b688e9ba947852b175973ce4e4797b93161e47e3342d71b3223` |
| D273V112 | 5.341612341406989 | `dbd65d3d3f755f4752f23362927e4d4f1761a9e9bd4e3e0a63882fecddf21d43` |

Remove the old source gains and align the zero crossings. The new
image has 6,286 bytes free and SHA-256
`22fa0a00813deceba497b6596170a8d7365d4b9263449c35d22bf48b39aac4e1`.
The other 988 sample records are byte-identical. All endpoints and
declared loop starts have zero values on every channel.


### Six more tom groups

Start from the extended index 272/273 image above. Pass the velocity-80
dry and bypass manifests for each program to the same fitter. Restrict
both the search and the resulting consensus to drum pads 7–9. Without
the selectors, the tool still reports every observed take.

```sh
python3 tools/fit_pad_mix.py "$firmware" --dry "$dry" --observed "$bypass" \
  --layer drum --pad 7 --pad 8 --pad 9 --fit-tune --fit-decay --consensus
```

Each pad has one compatible dry index and one control solution. The
maximum RMS residual over the 220 ms envelope fit is 0.061 dB or less.
Use the same fixed controls as above. Cells give index, level, pan,
tune and decay. Programs 57 and 67 play the same index on pad 9 with
a one-semitone difference. Programs 45 and 73 share all three indices
and tunings but differ in decay and stereo placement.

| Program | Drum 7 | Drum 8 | Drum 9 |
| ---: | --- | --- | --- |
| 43 | 304, 75, 33, −2, 95 | 307, 75, 50, −5, 95 | 305, 75, 76, −5, 95 |
| 45 | 266, 90, 39, +1, 90 | 275, 84, 50, +2, 90 | 281, 86, 65, +2, 90 |
| 56 | 304, 84, 23, −2, 95 | 307, 84, 50, −5, 95 | 305, 84, 76, −5, 95 |
| 57 | 284, 90, 23, 0, 97 | 288, 90, 50, −2, 97 | 286, 88, 76, −3, 97 |
| 67 | 284, 95, 23, 0, 97 | 288, 95, 50, −2, 97 | 286, 93, 76, −4, 97 |
| 73 | 266, 86, 50, +1, 93 | 275, 86, 50, +2, 93 | 281, 86, 50, +2, 93 |

Aligned image SHA-256 is
`46aec39173b86158952b9491865321fbb0cf305bda506446cc22e64fa66df68d`.
All 993 PCM records are byte-identical to the preceding image and
6,286 bytes remain free. Exactly 54 previously unassigned targets gain
mappings. Across 100 programs, 6,156 targets are mapped, 1,653 have no
assignment, 162 lack a velocity layer and 129 have provisional shared PCM.
See the [independent replay](qualification-log.md#six-more-tom-groups) for
the separate audio checks.

### Mixed factory programs with active decay

Start from the [six-group image](#six-more-tom-groups). Include the
final level fits for programs 00–09, 10–18 and 19–28 when looking up
dry indices. The capture manifests can include other programs and
velocities. Select the required pairs before comparing attacks or
forming a consensus. Repeat a selector for a union within one field.
Different fields must all match.

```sh
python3 tools/fit_pad_mix.py "$firmware" --dry "$dry" --observed "$bypass" \
  --program 9 --velocity 80 --layer drum --pad 1 --pad 7 --pad 8 --pad 9 \
  --fit-tune --fit-decay --consensus
```

The 28 matching observations yield one control solution for each of
26 pads across 14 factory programs. Program 01 has two observations
each on pads 7 and 9. The maximum envelope fit residual is below
0.107 dB. Reuse Attack 0, filter 99, output 0, EQ 0 and send 0.
Program 05 illustrates why the sound index alone is insufficient.
Pads 7 and 8 both use index 296 and level 84, with different pitch,
pan and decay.

| Program | Drum pad | Index | Level | Pan | Tune | Decay |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 01 | 7 | 273 | 75 | 43 | 0 | 98 |
| 01 | 8 | 276 | 75 | 67 | 0 | 98 |
| 01 | 9 | 276 | 75 | 84 | −3 | 98 |
| 05 | 7 | 296 | 84 | 24 | +4 | 80 |
| 05 | 8 | 296 | 84 | 50 | 0 | 85 |
| 05 | 9 | 298 | 76 | 78 | −3 | 90 |
| 09 | 1 | 2 | 71 | 50 | 0 | 88 |
| 09 | 7 | 270 | 74 | 23 | 0 | 82 |
| 09 | 8 | 270 | 74 | 50 | −2 | 82 |
| 09 | 9 | 277 | 80 | 76 | −3 | 82 |
| 15 | 5 | 244 | 77 | 33 | 0 | 55 |
| 21 | 7 | 273 | 71 | 43 | 0 | 98 |
| 21 | 8 | 276 | 77 | 67 | 0 | 98 |
| 21 | 9 | 276 | 83 | 84 | −3 | 98 |
| 40 | 1 | 43 | 99 | 50 | 0 | 85 |
| 40 | 8 | 63 | 85 | 50 | +2 | 89 |
| 40 | 9 | 531 | 80 | 50 | 0 | 85 |
| 44 | 2 | 75 | 88 | 50 | 0 | 85 |
| 45 | 1 | 15 | 90 | 50 | 0 | 88 |
| 58 | 11 | 360 | 61 | 61 | 0 | 92 |
| 63 | 1 | 44 | 97 | 50 | −1 | 77 |
| 72 | 1 | 470 | 99 | 50 | −3 | 74 |
| 84 | 7 | 517 | 89 | 53 | −1 | 94 |
| 96 | 8 | 69 | 59 | 50 | 0 | 81 |
| 98 | 1 | 32 | 89 | 50 | 0 | 95 |
| 98 | 3 | 441 | 95 | 50 | 0 | 95 |

The aligned image has SHA-256
`b537ecd58ac41a3bf5107562121e7125c49ecf9aded74a6971a8420f2074a130`.
Compared with the preceding image, all 993 sample records match byte
for byte. Every channel begins and ends at zero and has a zero value
at any declared loop start. The image still has 6,286 free bytes.
Of 8,100 targets, 6,234 are mapped, 1,575 have no assignment, 162 lack
a layer and 129 use provisional shared PCM. Only the 78 new mappings
change. The [hardware measurements](qualification-log.md#mixed-factory-programs-with-active-decay)
evaluate audio quality separately.

#### Corrections from longer windows

In program 40 set pad 8 Decay to 85. The initial estimate of 89
matches the first 220 ms but the emulator is up to 1.58 dB louder
at the end. The rise is about 1.1 dB/s across all three velocities.
The decay model predicts a difference of about 1.1 dB/s between 89
and 85. Pad 1 loses energy in the window starting at 800 ms, where
the old 3,632-frame sample at 4,450 Hz ends. Rebuild D043V080 from
the dry recording below. This intermediate image has 3,150 bytes
free and SHA-256
`8232fd1bcf3041fac5fc8286631cb63344340bb1d6577727085e8a479116020a`.

The initial layer levels also leave a consistent excess gain on two
shared PCM records. Change all three index 470 levels from 99 to 89
(−5.196 dB) and only the velocity-112 layer of index 441 from 89 to
75 (−5.093 dB). Preserve the levels of other indices using those
records. The two channels of J0060240 correlate at 0.999996. Store
their rounded arithmetic mean at the same 43,403 Hz and 13,590
frames to recover space for the tails. Keep J0056912 in stereo.

Use the following held dry recordings with the default mono fit in
`tools/pad_source.py`. Use the same three velocity gains as for
[indices 272 and 273](#tom-levels-and-decay), remove previous source
trims and align zero crossings at build time.

| Record | Hz | Frames before alignment | Dry WAV SHA-256 |
| --- | ---: | ---: | --- |
| D043V080 | 5,200 | 5,200 | `558612caab52ea3d51ad67c8805d78f7146f8520a2ad86ed96643dec5b4cd712` |
| D441V080 | 5,200 | 2,080 | `549da5ae4095305bd6007a1e64bf76c1590d143a79ccec76b548ca3e2babfb84` |
| D069V048 | 11,500 | 13,110 | `bcd4a495642123a7ea66b6fc788dbfbad80703beb46d00cafa643b695fc3db29` |
| D069V080 | 11,500 | 13,110 | `37dd7b1a8f3f93ad5fbd6fce2db11399ddf0ca74fd16e669b6c6c343ee0fba4a` |
| D069V112 | 11,500 | 13,110 | `29e212c787e8135309ec187916a141da07258c339f04d64385b5ca5c09c42af6` |

This trial yields SHA-256
`965052db3f9952b4b33f754ae28680d612cda2223313bec671fc29f677a548a8`.
It leaves an excess gain of 5.19 dB on index 471, which also plays
J0060240. The 470/471 dry attacks correlate above 0.9999 and their
level difference of 1.798 dB agrees with the factory layer difference
between 99 and 98. Restore those levels and rebuild J0060240 in mono
from index 470 velocity 80 with 12,800 frames at 32,000 Hz and
8.264416361832138 dB of gain. The extracted WAV SHA-256 is
`b1c97990db8a25464f4908789dfbd9fcdb5e97de3b3c105cf3d382549ac3ca73`.
The longer sample covers the 350 ms window at tune −3 in program 72.

For D069V048 the 11,500 Hz trial increases whole-note error on
program 96 pad 8 from 0.690 to 0.963 dB. Return to its original
9,001 frames at 9,825 Hz and reduce the source gain by 0.7 dB to
−5.900579569706381 dB. Keep the new upper layers. This correction
depends on the two measured pad settings.

The resulting image has SHA-256
`0b9b6fa5857a411ef5a49674735bfb2585a489215ef0f057953356c5ab4cd4fe`
and 13,162 bytes free. The 78 new assignments remain in place. Six
sample records differ from the initial image. The other 987 match
byte for byte. All channels retain zero endpoints and every declared
loop starts at zero.

### Bass roots for programs 33, 35 and 36

Start with the corrected mixed-program image above. Record each dry indexed
source at velocity 80 with a 9 s gate and 4 s release allowance. Compare
the attacks against the indexed archive at 48, 80 and 112. All 32 velocity
comparisons pass. Use one PCM record per index and key with three explicit
velocity assignments at level 99. Keep separate recordings for 628 and 629
even where the periods agree.

Run `tools/bass_period.py` on the stereo mean with `--start 200000
--end 380000 --max-lag 1500` at 44,100 Hz. The bound applies to integer
local maxima before ranking and interpolation. Repeat without the bound
to estimate the period across many cycles. Multiply the long lag by the
ratio below to obtain the target loop duration in output frames.

| Program | Index | Key | Short lag | Long lag | Ratio | Stored Hz | Frames | Loop start |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 33 | 613 | 60 | 1349.1541 | 183484.9746 | 1/136 | 21215 | 10195 | 9546 |
| 35 | 628 | 60 | 337.0264 | 101782.0263 | 4/302 | 21820 | 10486 | 9819 |
| 36 | 629 | 43 | 899.9412 | 122392.0341 | 4/136 | 22383 | 20852 | 19025 |
| 36 | 629 | 60 | 337.0263 | 101782.0257 | 4/302 | 21820 | 10486 | 9819 |

Use `bass_source.prepare` with 37,485 lead frames for key 43 and
19,845 for key 60, a 20,900–22,500 Hz search range and
14.105803030820947 dB gain. These rates describe the reconstruction.
Each new loop returns to zero in the same crossing direction as the
source at loop start. All channels in the image have zero endpoints
and every declared loop starts at zero.

Set channels to one on S126V080, S126V112, S128V080 and S128V112.
Their channel correlations exceed 0.99998 and their level differences
are below 0.004 dB. None is selected by the 8,100 factory targets.
Keep the stereo originals locally. With compact layout, overlapping
empty slots and aligned PCM the image has 997 records, 11,696 bytes free
and SHA-256 `3d1bed30f0868d568309d5d311325641cb8a884a5dc6a780013704c0b6dd3f5b`.
The other 989 existing sample records are byte-identical.

### Two bass roots for programs 11 and 46

Start with the 997-record image for programs 33, 35 and 36. Record
dry indexed bass notes at velocity 80 with a 9 s gate and 4 s release
allowance. Use keys 52 and 60 for index 624 and 52 and 43 for index
626. For each index, check linear velocity gain at key 52 against the
indexed archive and run `bass_keys.candidate` for the second key at
velocities 48, 80 and 112. All 16 velocity comparisons and 12 attack
transpositions pass. Use exact layers at level 99 with root 52.

Run `tools/bass_period.py` with `--start 200000 --end 380000 --check-sustain`
on both key-52 sources. For each candidate lag, compare the held signal
from onset to a linearly interpolated copy one period later. Remove the
mean in each 50 ms window. Require both sides above the −80 dBFS floor,
correlation at least 0.995 and absolute RMS difference at most 0.2 dB.
Report the first complete window after the last failure if at least
100 ms and a whole period remain verified. A null result leaves the
period unresolved. The start is a lower bound for trimming the attack.
Leave two more windows before the loop for these sources.

| Index | Lag at 44.1 kHz | Stable from frame | Windows | Minimum correlation | Maximum error (dB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 624 | 40664.356133 | 30870 | 139 | 0.99830 | 0.057 |
| 626 | 72328.985178 | 24255 | 128 | 0.99874 | 0.050 |

Use `bass_source.prepare` on the first peak with the following parameters.
These are fitted source rates. The final ROM has zero endpoints on every
channel. Both new loops cross upwards at their starts and ends.

| Index | Lead frames | Search Hz | Gain dB | Stored Hz | Frames | Loop start |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| 624 | 35280 | 23500–25500 | 14.105803030820947 | 24857 | 42805 | 19885 |
| 626 | 28665 | 20400–22000 | 16.272803030820947 | 21996 | 50372 | 14297 |

For 626 include the 2.167 dB correction already measured for
[program 46](qualification-log.md#packed-bass-programs-2999).
Set tuning to +1 cent for key 43 only. Keep the existing key-60 layers.
Set channels to one for B625N052 and S306V112. Stereo correlations are
0.999942 and 0.999983 with level differences under 0.003 dB. Preserve
the original stereo files locally. The remaining 995 existing records
are byte-identical.

Keep compact layout with overlapping empty slots and aligned PCM.
The final SHA-256 is
`fd4ed953972445ea24114aceb14751650fd4b253e3f7f5cc5a2e059ba0322301`.
The image has 14,952 bytes free and all 999 usable sample entries filled.
Adding a new source now requires freeing a directory entry.

Index 610 remains unresolved at key 43. Transposing the indexed
key-52 recording passes the attack screen at 48, 80 and 112. The
existing key-52 layer itself plays a key-60 root. Direct transposition
of that root to 43 fails all three comparisons. Avoid chaining the
two attack matches. A fresh key-52 recording has a 91,403.969-frame
repeat with a stable suffix from frame 33,075.

### Sharing four drum records and fitting bass 610

Run `tools/drum_pairs.py` on the 999-entry image above. The screen
considers only unlooped samples used exclusively by drum multisamples.
It groups records by stored rate and channel count, linearly interpolates
each plane to 44,100 Hz and compares full-record energy including any
unmatched tail. Require at most 0.1 dB difference per channel and
correlation of at least 0.999 on every channel at one common offset
within 1 ms. A positive lag means the first signal trails the second.
This approximate screen identifies nine pairs for audition. Only
the four substitutions below enter the image.

| Removed | Retained | Absolute lag in frames | Minimum correlation |
| --- | --- | ---: | ---: |
| D038V112 | D040V080 | 2 | 0.999938 |
| D272V080 | D273V080 | 39 | 0.999982 |
| D381V048 | D300V048 | 9 | 0.999092 |
| D381V080 | D300V080 | 9 | 0.999261 |

Replace those names in the layers and keep each layer's velocity, level
and tuning. Preserve all source WAVs. Average the channels on B609N043
(correlation 0.999984 and 0.0008 dB level difference). Use one freed
entry for B610N052. Check the previously captured indexed key 52 at
velocity 80 against the archive. Eight velocity comparisons and six
direct attack transpositions to key 43 pass. Replace only the key-52
layers on 610 with the new root at level 99 and add key 43 at velocities
48, 80 and 112 using that same root. Keep key 60 unchanged.

Use `bass_source.prepare` with 37,485 lead frames, period 91,403.968818,
rate range 21,000–22,400 and 14.105803030820947 dB gain. This gives
65,028 mono frames at 22,251 Hz with provisional loop start 18,912.
With aligned PCM, compact layout and overlapping empty slots, the first
image has SHA-256
`bee1a3861135929ac4340324086a8e15bc5d0a866c42b953d8cd4189f2e02044`.

The [hardware comparison](qualification-log.md#shared-drums-and-bass-610)
exposed a short tail on D300V080. Refit indexed dry sample 300 at
velocity 80 with `pad_source.prepare` using 5,200 mono frames at 4,450 Hz
and 8.264416361832138 dB gain. Source SHA-256 is
`8227aa7d7447548d751c3e63b2b3d2c81051f534f4fd576ac6de60b09b83c690`.
The existing PCM trails the new fit by 18 stored frames. Keep the first
4,432 stored frames, crossfade linearly over 89 frames and continue
the aligned fit up to 4,900 frames total. Clear the source gain since
the PCM already contains it.

At B610N052 frame 18,843 replace +5 with −2 between −5 and the aligned
loop zero. The first traversal and the wrap now both cross upwards at
18,844. The loop remains 46,116 frames. All channels have zero endpoints
and each declared loop starts at zero. The final image has 996 entries,
3,030 bytes free and SHA-256
`13025254f7895972c45f8b40de523a6c70ac3783bcf5239743d26e6cbb6c2208`.
All 993 other surviving records are byte-identical to the starting bank.

### Three key 60 bass roots

Start from the [bass 610 pitch correction](qualification-log.md#bass-610-pitched-playback)
image `4c4d4f7c7e31c3d52da70d0d6311f5a35134cb09ca93ba0f32dd544b465001d2`.
Set `channels` to 1 on B587N052, B616N052 and B622N052. Their stereo
channels correlate above 0.9999 with less than 0.004 dB RMS difference.
Use `match_loop_entry` on these records and the three new ones below.

Record each dry indexed source at key 60 and velocity 80 with a 9 s
gate and 4 s tail at 44.1 kHz. Run `bass_source.py` with the indicated
lead and period in capture frames, rate bounds 37500 and 39800 and
gain 14.105803030820947 dB. Keep the entire fitted WAV, including the
1 ms guard. Apply the additional gain via `source_gain_db` before
packing with `--zero-crossings`. Set root and key to 60, level to 99
and add individual layers at velocities 48, 80 and 112.

| Program | Sample | Lead | Period | Gain dB | Header Hz | Packed frames | Loop start |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 04 | B616N060 | 33075 | 3708.135147 | +0.354 | 39723 | 32962 | 29622 |
| 09 | B622N060 | 17640 | 674.297608 | −0.716 | 39438 | 16337 | 15734 |
| 17 | B587N060 | 24255 | 5057.910888 | +0.716 | 39568 | 26106 | 21568 |

The local 32 MiB image has 999 records, 12,940 bytes free and SHA-256
`486d1e9570a0c0568305b5fbddb86360770e614135201235883d9a6428fa848d`.
The rates and levels describe this reconstruction. See the
[hardware comparisons](qualification-log.md#three-key-60-bass-roots).

### Screening the remaining drum pairs

Run `tools/drum_pairs.py` on the [999-record bass image](#three-key-60-bass-roots).
The `worst_window` field reports the largest absolute level difference
after aligning each pair at the common lag. Delay the earlier signal
with zeros and extend the shorter aligned signal with silence. Keep
both overhangs and measure the last partial window at its actual length.
Use 50 ms windows at 44,100 Hz and the −80 dBFS audibility threshold
on either signal. Channel and frame indices start at zero. Levels are
in pair order with a numerical floor of −300 dBFS. A null window means
both signals stayed below threshold throughout.

All five full-record matches have at least one window above 1 dB.
For example, D264V080 still measures −75.41 dBFS in the final 747
frames while D292V048 has already ended. This screen uses unpitched,
unscaled PCM. The [program comparisons](qualification-log.md#additional-drum-and-percussion-pairs)
measure both alternatives through the firmware against the same hardware
strikes, including pad tuning, gain and decay.

Change every layer referring to D292V048 to use D264V080 and
D489V048 to use D488V048. Remove the two unused records, then
pack with `--zero-crossings`. The 997 remaining sample records are
byte-identical by name to those in the starting image. The resulting
SHA-256 is `f24031636b7c7d64e91fda9ac55c507577c687cc0cb3cdacc7cac8550879e85f`
with 28,424 bytes free.

For D312V080, record dry index 312 on drum pad 1 at note 36 and
velocity 80 with a 2,800 ms gate in a 4,200 ms window. The extracted
take has SHA-256
`e4a877d437d83d6f0a09caa7a4639c32516d85ddb1a1c37333180b1a452526a4`.
Use the generated entry in place of the old sample spec. The fitted
PCM already includes the gain.

```sh
python3 tools/pad_source.py "$manifest" "$digest" build/local/D312V080.wav \
    --rate 7400 --frames 13320 --gain-db 8.264416361832138 --stereo --highpass-hz 14
```

The 14 Hz zero-phase high-pass is a correction to the analog recording.
It does not specify a firmware filter. Both channels have zero endpoints.
The 997-record result leaves 5,640 bytes and two sample slots free.
SHA-256 is `1c44355e0b01f7500604870996ce15aaa20f723efb5a3f0f5027911317318b3a`.

### Matched tuning for program 13

Use the preceding 997-record image with SHA-256 starting `1c44355e`.
The indexed dry level fits give one compatible multisample per drum pad
in this kit. To choose pitches for new dry captures, compare untransposed
dry recordings to the effects-bypassed program at velocity 80.

```sh
python3 tools/fit_pad_mix.py "$firmware" --program 13 --layer drum \
  --velocity 80 --dry "$untuned" --observed "$bypass" --rank-tune
```

Repeat the manifest arguments to include retakes. The screen normalizes
each common audible channel by its attack RMS. It slows the faster take
by linear interpolation around the detected onset for each semitone
from −12 through +12. It ranks the two strongest tunings by correlation
in the first 60 ms and reports the second 60 ms at the same alignment.
These suggestions are excluded from control consensus. The lowest
winning attack score was 0.911 across the 18 comparisons of pads 2–12.
Every winner exceeded the next score by at least 0.515.

Record each suggested pitch on the device with `preset_capture.py`
using `--profile dry --dry-tune` and a signed semitone value. Compare
against a new bypass recording at velocity 80. Use a 1,050 ms gate
and 3,000 ms window. Group pads with the same dry tune in one manifest.

```sh
python3 tools/fit_pad_mix.py "$firmware" --program 13 --layer drum \
  --velocity 80 --dry "$tuned" --observed "$new_bypass" --consensus
```

Both 60 ms windows on each channel correlated at least 0.9992. Each
pad gave a single level and pan at 0.12 dB tolerance. The bypass
recordings for pads 9 and 12 still had audible tails at three seconds.
Use those takes only for the attack fit. Set Attack 0, Decay 99,
filter 99, output 0, EQ 0 and send 0 for the one-shot comparison.

| Drum pad | Firmware index | Level | Pan | Tune |
| ---: | ---: | ---: | ---: | ---: |
| 2 | 135 | 96 | 50 | −1 |
| 3 | 145 | 95 | 50 | −10 |
| 4 | 224 | 83 | 42 | −2 |
| 5 | 252 | 83 | 42 | −4 |
| 6 | 247 | 83 | 42 | −2 |
| 7 | 333 | 83 | 75 | +1 |
| 8 | 334 | 83 | 20 | −3 |
| 9 | 335 | 83 | 50 | −7 |
| 10 | 399 | 74 | 29 | −7 |
| 11 | 402 | 92 | 59 | −1 |
| 12 | 398 | 80 | 59 | −1 |

The zero-crossing build preserves all 997 sample records byte for
byte and leaves 5,640 bytes free. SHA-256 is
`effa64f747694d5cb5acaa8e75567d522eb3c48ca6b910a16c6d2154a9331ada`.
Exactly 33 drum targets gain assignments. All 12 drum pads in program
13 now have explicit mappings at velocities 48, 80 and 112. Across
100 programs there are 6,306 mapped targets, 1,542 without assignments,
123 missing layers and 129 provisional shared PCM cases. See the
[independent comparison](qualification-log.md#program-13-drum-holdouts)
for audio accuracy.

#### Extending two short sounds

Use `tools/pad_source.py` on the indexed mono captures below. They
have a 1,600 ms gate. Pass the rate, frame count and gain from the
table to `--rate`, `--frames` and `--gain-db`. The fitted samples
already include gain. Replace the previous specs with the emitted ones.
Build with zero crossings and retain all layer selectors.

| Record | Hz | Frames | Gain dB | Dry WAV SHA-256 |
| --- | ---: | ---: | ---: | --- |
| D224V048 | 31,600 | 4,582 | 12.70126156657738 | `02e07d44e62532e7407ee91468f9f59776906558c6be28e19bb61af2b63faabd` |
| D252V048 | 30,800 | 6,591 | 12.70126156657738 | `8a0c79c4822b128c28993da6a0635e509a04789cfdba55f22eb737822e391c81` |
| D252V080 | 30,800 | 6,591 | 8.264416361832138 | `847d780182f0e970c2ff84f9eb50a9eba649393dcb4f498e8d8612f5c015cb48` |

The two index 252 records use 30,800 Hz in place of 34,200 Hz to fit
the longer waveform. These rates describe local PCM storage. The
captures and audio comparison stay at 44.1 kHz. The final image has
SHA-256 `9943d5f488c159bda17c85e5ea96230504cabc8affe38180347040e315f78a18`
and 174 bytes free. The other 994 sample records and all 8,100 target
selections are unchanged.

### Stereo decays for program 13 pads 7 to 12

Start from the 997-record image beginning `9943d5f4`. Only program
13 drum pads 7–12 select indices 333, 334, 335, 399, 402 and 398 on
the factory grid. Capture all six indices dry on program 00, drum pad
1, MIDI channel 10, note 36 at velocities 48, 80 and 112. Use 2,700 ms
gates and 3,600 ms windows for 333–335. Use 4,500 ms gates and 5,400 ms
windows for 399, 402 and 398. Capture the analog outputs at 44.1 kHz.

Compare the first two 60 ms windows with fractional alignment. At index
402 the velocity-48 and velocity-112 strikes correlate at 0.9996 in
both windows. The first window differs by 7.360 dB. The velocity-80
and velocity-112 strikes correlate above 0.9997 in both windows on
indices 399, 402 and 398. In contrast the first-window correlations
between velocities 48 and 112 on 399 and 398 are 0.308 and 0.467.

Keep separate layers and let the player apply the velocity response.
Remove D402V048 and select D402V080 for all three velocities on index
402. Use the velocity-112 source to rebuild D402V080 and the upper
records of 398 and 399. The record suffix remains the previous lookup
name. Retain separate lower samples for 398 and 399 and all nine
sources for 333–335. Keep all program controls unchanged.

Fit each stereo pair on one playback grid with a linked gain correction
and a 14 Hz high-pass for analog rumble. Use gains of 12.70126156657738,
8.264416361832138 and 5.341612341406989 dB for source velocities 48, 80
and 112 respectively. The PCM includes this gain. Remove the earlier
`source_gain_db` from the replaced specs.

```sh
python3 tools/pad_source.py "$manifest" "$digest" "$out/$name.wav" \
  --rate "$hz" --frames "$frames" --gain-db "$gain" \
  --stereo --highpass-hz 14 --compensate
```

| Record | Source velocity | Stored Hz | Frames per channel | Extracted WAV SHA-256 |
| --- | ---: | ---: | ---: | --- |
| D333V048 | 48 | 7000 | 15750 | `ffcc3e008a6810194a50bd96bad297e62238ee1ee4f8ed61fbf497e7cececaa2` |
| D333V080 | 80 | 9800 | 22050 | `9ef48e7c83258df1cc7d76afca555520b806770590f1de8ce608404bf1bf9a7d` |
| D333V112 | 112 | 9800 | 22050 | `4eff7b94b58ae03efd065d01b03d23875736be82b30c0f33b69e362cb9b68846` |
| D334V048 | 48 | 7000 | 15750 | `712b8492c6cd9261b5213b5979d260251132a66b1c023c4c3223b048c1d60606` |
| D334V080 | 80 | 9800 | 22050 | `ecde73287fe7dcf7a8e11a5d0305b5938e1f0437b05b5a4dc4c0d06a92d87fea` |
| D334V112 | 112 | 9800 | 22050 | `849d16f684b0532217bf5513928e57cda73487509b470c50b5fe77deb6d1c1a3` |
| D335V048 | 48 | 7000 | 15750 | `9c62c4e72fc2ac5397e392edab72888e64a444baac8eb61b974d41dd8bdd3106` |
| D335V080 | 80 | 9800 | 22050 | `51c17d50bdde514823284b7ed2c726c9ac36430b30691c7a56a8fbf82238ceb2` |
| D335V112 | 112 | 9800 | 22050 | `52f05f45b994cdb8a9ffc8f22f750eae064d15d70e967ba563a4d59d5235bcda` |
| D399V048 | 48 | 18500 | 27380 | `259a628c726d6b4a1ad99720f2efdbf53e37670efda25d59b29e98e6d2ac6492` |
| D399V080 | 112 | 18500 | 32930 | `32928371e0914c069888a3e6274c6945bd26255450d6a957850c67e1346bc928` |
| D402V080 | 112 | 16800 | 54600 | `e3a933b916335f31ecbd3a31b6a45aabbd98a4aa33fa7158f0f623d322c2ffa0` |
| D398V048 | 48 | 15100 | 47565 | `c65e5eb97684f997dbcfdefa159923673ffbf61769685ec1b2dea7382a6a0645` |
| D398V080 | 112 | 15100 | 57380 | `930492da81e4d3763df818d4968fa8206f5d56d57742c2c03ef508fbbf370146` |

These local storage rates trade bandwidth for duration within the
32 MiB window. They do not establish the original factory rates. The
zero-crossing build contains 996 records with 18,882 bytes free.
Both channels of each replacement start and end at zero. SHA-256 is
`d32b765f8796af7fba83abcc3f1f9cfd8d335575e779446524a1b8f959faecf7`.

```sh
python3 tools/program_coverage.py "$new_plan" --zero-crossings \
  --sample-baseline "$previous_plan" --capture "$toms" --capture "$cymbals"
```

Both plans are built relative to their respective directories with
the same alignment setting. The sample comparison matches names and
checks each header and all channel bytes independently of offsets and
directory indices. It reports changes to the records or their selection
on the requested grid. It does not audit control-only changes such as
pan or envelope settings. The stricter `--rate-baseline` still takes
a binary image and rejects any change outside playback rate fields.

Fourteen records changed, 982 remain byte-identical and one was removed.
The only changed selection by name is pad 11 at velocity 48. The
[paired comparison](qualification-log.md#program-13-stereo-decay-comparison)
covers all 18 affected targets. Coverage remains 6,306 mapped, 1,542
unassigned, 123 missing layers and 129 provisional shared PCM cases.

### Shared pad sources at indices 529 and 530

Starting with the [index 142 and 524 revision](#program-13-percussion-tails-at-indices-142-and-524),
rebuild only the two mono sources below. Each firmware index has
one common PCM record for velocities 48, 80 and 112. Retain the
existing record names and sample rates. The V080 suffix identifies
the record. Both new sources use velocity 112, with a gain of
5.341612341406989 dB, high-pass frequency 14 Hz and no envelope
compensation in `pad_source.prepare`. Apply zero-crossing alignment
when building the ROM.

| Record | Rate (Hz) | Previous frames | Revised frames | Revised duration (ms) |
| --- | ---: | ---: | ---: | ---: |
| D529V080 | 31,600 | 9,989 | 11,692 | 370 |
| D530V080 | 27,800 | 12,958 | 16,402 | 590 |

The first aligned image has SHA-256
`ebfff78889f6b0ffacd2e92cb75d1bcde86dd77f32b32bd979c3bc31108166d8`.
The [gate comparison](qualification-log.md#gate-comparison-for-indices-529-and-530)
led to five subsequent Decay edits from 0 to 99. For index 529 change
program 40 percussion pad 6, program 41 percussion pad 2 and program
83 drum pad 12. For index 530 change program 84 drum pad 11 and
program 86 percussion pad 1. Program 13 percussion pads 7 and 8
already use 99 and play one octave up. These controls are fitted to
hardware playback under master bypass.

The resulting aligned image has SHA-256
`a992d7dc09042dceab4fc44961018de9f44ba600371d7a04b0ada6143689adb5`.
Exactly five bytes differ from the first image. There are 188 bytes
free. The 996 records and all program mappings retain their indices.
Of 8,100 targets, 6,333 are mapped, 129 use provisional shared PCM,
1,515 lack assignments and 123 lack matching layers.

#### Scheduling the affected targets

Use `--changed-from` with a report produced by `--sample-baseline`.
It selects playable mapped and provisional shared targets that changed
sample selection or reference a modified record. Removed layers cannot
be played. A control edit alone does not select a target. Compare both
images above with the same earlier plan to obtain the same 21 targets.

```sh
python3 tools/program_coverage.py "$plan" --zero-crossings \
  --sample-baseline "$earlier" > "$report"
python3 tools/preset_capture.py "$session" 13 40 41 \
  --changed-from "$report" --profile bypass --layer drum --layer percussion \
  --pad-gate-ms 250 --pad-gate-ms 750 --window-ms 1650
```

Repeat with a separate output directory for programs 83, 84 and 86.
The capture plan carries the current ROM digest. Use the same coverage
command with `--capture` for each recorded directory to check the
recordings and scheduled events.

### Program 13 percussion tails at indices 142 and 524

Start from the [percussion assignments](#program-13-percussion-assignments)
and preserve every program, multisample and velocity mapping. The revised
aligned ROM has SHA-256
`3749f061e22d3fd4ad413d17ca9315d07393d4786058e79d8c0d1fdc9b04522f`
and 10,482 bytes free. Only four of 996 sample records change. Their
six mapped targets are program 13 percussion pads 1 and 10 at velocities
48, 80 and 112.

For index 142 keep the original 9,807 frames at 19,000 Hz. Set the
source gain to −5.400579569706381 dB, a reduction of 0.2 dB, and
set `tail_fade_frames` to 950. This optional one-shot field applies
a raised cosine over the last 50 ms of this source. The firmware plays
it an octave down on pad 10, doubling the duration. The first frame
of the fade has full weight and the last has zero weight. Count frames
after rate conversion. Apply identical weights to each PCM plane
before zero-crossing alignment. Omitting the field retains the previous
edge treatment. Looped samples reject the field.

For index 524 use three independent indexed dry sources. Fit each
with `pad_source.prepare` in mono at 22,600 Hz for 3,390 frames
with a 20 Hz high-pass and no envelope compensation. Use gains
12.70126156657738, 8.264416361832138 and 5.341612341406989 dB in
velocity order. The new 150 ms selection retains more of the quiet
ending after transposition by nine semitones. The [comparison](qualification-log.md#program-13-percussion-tail-recheck)
still finds a spectral mismatch on pad 1. These settings describe
the reconstructed image only.

### Program 13 percussion assignments

Starting from the stereo drum bank below, add nine percussion slots
to MIDI program 13. Leave pads 6, 9 and 12 and both level headers
at their previous values. These are working settings for the bypassed
comparison. Attack 0, decay 99, filter 99, main output, EQ routing 0
and send 0 are reconstruction choices.

| Pad | Firmware index | Level | Pan | Semitones |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 524 | 99 | 14 | +9 |
| 2 | 525 | 70 | 68 | +12 |
| 3 | 526 | 74 | 88 | +9 |
| 4 | 527 | 89 | 74 | +11 |
| 5 | 528 | 91 | 33 | +7 |
| 7 | 529 | 80 | 58 | +12 |
| 8 | 530 | 95 | 41 | +12 |
| 10 | 142 | 90 | 50 | −12 |
| 11 | 144 | 75 | 50 | −9 |

Pad 1 was ambiguous at neutral pitch. Slow down both the factory
pad and the candidate in the same temporary kit. For the factory
plan omit the reference option. Repeat the indexed plan with 525
in a separate directory as a negative control.

```sh
python3 tools/preset_capture.py build/local/captures/p13-index524 13 \
  --layer percussion --pad 1 --profile dry --dry-tune -12 \
  --reference-index 524 --velocity 48 --velocity 80 --velocity 112 \
  --pad-gate-ms 550 --window-ms 1400
```

Check the transmitted index and dry controls against the plan before
comparing with the same-program matcher. Only 524 of these two indices
passed at all three velocities. Minimum correlations across channels
and both 60 ms windows were 0.99583, 0.99957 and 0.99914. This test
distinguishes the two candidates at half speed. It leaves a discrepancy
at the [factory tuning](qualification-log.md#program-13-percussion-comparison).

The aligned image SHA-256 is
`e16d02765e531aa1c1db0d0ff020a44dd71729b3c8babde21afc44c3eddaa0f9`.
All 996 sample records are unchanged and 18,882 bytes remain free.
The 27 changed targets bring the 100-program grid to 6,333 mapped,
1,515 without explicit assignments, 123 missing layers and 129 with
provisional shared PCM. Program 13 has all drum and percussion slots
assigned. Bass remains open.

### Longer source for index 409

The [program 01 gate sweep](qualification-log.md#release-of-percussion-index-409)
supports decay 99 for this one-shot. Apply it to the 56 remaining
untransposed pads with decay 0. Program 20 already uses 99. Verify that
exactly 56 bytes change from 0 to 99 and that the image SHA-256 is
`78a8faca13d54ba1a4412e659c8ec0f52e44f33602b9ba4502d63fc9d486f81a`.
The 27 transposed pads retain their settings.

With the one-second source, 166 of the 171 untransposed velocity cases
passed the 1 dB tail test at a 250 ms gate. The right channel remained
audible beyond one second in program 16 at velocities 80 and 112 and
in programs 49, 50 and 70 at velocity 112. The loudest of these tails
reached −78.36 dBFS in the 1,050–1,100 ms window in program 16.

Use the higher-level dry recording at velocity 112 for the replacement.
Keep the 12,000-frame allocation and use a stored rate of 10,800 Hz
for about 1.111 seconds of audio. This trades some attack bandwidth
for tail length within the same space. Capture and comparison stay at
44,100 Hz. The original factory PCM rate for this sample remains unknown.

```sh
python3 tools/pad_source.py "$manifest" \
  cbe87b626d9be111de6a2608b36d0c7cbd4d31bf959ab62951580af8348229b2 \
  "$out/D409V112.wav" --rate 10800 --frames 12000 --gain-db 5.34161234140699
```

Replace `D409V080` in place with the returned entry. Point all three
velocity layers of `MD000409` at `D409V112`. With zero-crossing alignment
the mono record has zero endpoints and no loop. The remaining 991 sample
records are byte-identical. The image has 136 bytes free and SHA-256
`ee21e4f20696c2e3a251b03f19f2cc929226bcc2a7e3a83714473e2f483de813`.
These edits preserve the 6,010 mapped targets and the provisional
and missing counts.

### Upper bass keys of index 632

Start with the [longer index 409 source](#longer-source-for-index-409).
At notes 52 and 60, verify velocities 110 and 111 against 80 and 112
using `bass_velocity.screen_transition`. The switch at 111 matches
the earlier result for note 43. The first note-60 comparison against
the opposite anchor reached the 264-frame alignment boundary. A fresh
four-velocity session resolved the ambiguity. Both notes passed the
positive and negative waveform checks. Positive correlations were at
least 0.99985 with at most 0.012 dB channel error.

Use the dry indexed manifests for the same key at both indices.
For example, with `tools` on the Python import path, check

```python
from bass_velocity import screen_shared

rows = screen_shared(paths, index=632, note=60, velocities=[111, 112],
                     source_index=633, anchor=80, source_level=99,
                     level=93, firmware=loader_bytes)
```

The screen verifies MIDI selection and gates for each index and checks
for matching capture controls across both. It predicts the gain from
the velocity ratio times the firmware level-table ratio. Across ten
reference pairs at notes 52 and 60 the lowest attack correlation
was 0.99994 and the largest channel error was 0.141 dB.

For both keys, copy the existing velocity-80 layer at 632 to velocity
110. For 111 and 112 use the corresponding root at 633 with level 93.
Keep each velocity distinct. Retain B633N052 and add B633N060 as a
level-99 root for note 60 at velocity 80 on 633. Fit the latter with
`bass_source.py` from the indexed 8,950 ms hold at velocity 80
(`76ef56055e995b24a1d1498af1b5822992ee8af55020853b09808bd9dcf0adda`).
Use a lead of 26,460 capture frames, gain 14.105803030820947 dB and
a rate search from 43,000 to 44,000 Hz. The late signal from frame
200,000 to 375,000 gave a lag of 163,153.1446 frames at 0.999946
correlation. Use four of its 242 repeats. At 43,893 Hz, alignment moves
the loop from 26,335 to 26,134 and the end from 29,019 to 28,818,
preserving the 2,684-frame period.

To make room, average the two channels of S306V080 (correlation
0.99999897) and retain stereo for S306V112. Apply the existing
[kit gain correction](#transferring-packed-anchors-to-a-factory-program)
to both. For S306V112, take frames [2112, 68262) of indexed dry WAV
`c0f23070064bcd3381e2572bc64667d3318b46414028d920d15c08302c74418f`
at 44,100 Hz. Set the stored rate to 45,744 Hz and the combined
source gain to 5.341612341406989 dB. This extends the record from
62,309 to 68,616 frames. Keep the velocity-to-start depth at 5.

The aligned image has SHA-256
`591595a019074931b71b8db580545f1764cb0e4703072aa2a9094fdd87be0bc9`.
Of 993 sample records, 990 remain byte-identical by name. All endpoints
and loop starts are zero. The image has 55,584 bytes free. Program 15
adds two mapped positions at velocity 112, leaving 6,012 mapped, 162
missing layers, 129 provisional and 1,797 without assignments.
See the [playback measurements](qualification-log.md#upper-bass-keys-of-index-632).

### Checking the bass capture pre-roll

Some fitted bass WAVs start one onset bin before the measured attack.
That bin holds 44 frames at 44.1 kHz. The firmware can play the recorded
lead-in as part of the note while Note Off still arrives on the original
MIDI schedule. Use this trial only on sources known to include that bin.

```sh
python3 tools/bass_preroll.py build/local/bank-plan.json build/local/cut-plan.json \
  --sample B600N060 --sample B612N043 > build/local/cuts.json
python3 tools/build_sound_rom.py --zero-crossings build/local/cut-plan.json build/local/cut.rom
```

The tool accepts untrimmed looped PCM16 records used only by bass layers.
By default it searches at most the duration of the guard at the source rate. In
either channel, a magnitude above 16 counts (about −66 dBFS) stops the
search about 0.125 ms before that frame. The last sign change or zero
shared by all channels selects one cut. Without such a crossing the
selection stays unchanged.

For a separate trial, `--onset-bin` includes the first detected 44-frame
bin in the search. The detector timestamps the start of the bin, so
some of its first frames can still be quiet. Stop at the first frame
above 16 counts in either channel and require both sides of the crossing
to be quiet. If the search finds no such loud frame, keep the original
guard limit. Reject cuts with insufficient pre-loop data by returning
zero. Compare multiple gate lengths before adopting a cut. See the
[bass 610 release trials](qualification-log.md#bass-610-release-and-sustain-drift).

Only the first frame of the WAV selection moves. Its end and absolute
loop frame remain fixed. The tool checks both packed records with
zero-crossing alignment enabled, including any gain and downmix. It
rejects a loud packed prefix, a shifted loop relative to the waveform,
nonzero endpoints or a change to any retained frame after the initial
zero. Keep the original plan for comparison. Identical loop PCM alone
does not guarantee the same attack or sustain after firmware playback.
See the [hardware trial](qualification-log.md#bass-capture-pre-roll).

### Reusing PCM across velocity layers

The Alesis manual describes changes in timbre with playing strength and
specifies MIDI velocities 1–127. To screen for shared PCM, compare the
captured velocities using the same dry settings and align the first two
60 ms windows to fractional frames. Hearing the same attack alone leaves the
rest of the sample unverified. For the decay comparison, use the 20 Hz
high-pass and −80 dBFS audibility floor. Require a quiet 50 ms window before
Note Off and compare each audible 50 ms window in both channels. At the
measured anchors, the same source can cover two velocities when the expected
velocity gain gives at most 0.5 dB attack error and 1 dB in each decay window.
[Alesis reference manual, pp. 5 and 7](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=7)

At velocities 48, 80 and 112, 1,031 of 1,749 pairs across 583 drum and
percussion indices met this screen. A single measured source covers the
three anchors for 310 indices and two sources cover them for 113 indices.
The other 160 indices retain three sources in the estimate, including
cases with insufficient evidence for reuse. Among the selected sources,
113 recordings end too close to their Note Off to verify the natural decay.
The 1,016-source estimate already exceeds the directory limit of 1,000 entries
before bass and reuse between different indices. An aligned comparison at
the recorded rate found nine cross-index candidate pairs among the 903
selected sources with a complete tail. Their onset and level still need
checking through the firmware before sharing a record.

Applying the mono and source-rate screens to those 903 sources estimates
69.9 MiB at the −30 dB upper-band energy limit and 59.7 MiB at −20 dB. These
projections exclude the remaining 113 sources, bass, programs and the
directory. The 32 MiB bank still needs further reduction even if the
projected conversions pass their independent audio comparisons.

For the same 903 sources, an ideal low-pass screen picked the lowest tested
rate that retained attack RMS, the dominant octave-band levels and audible
50 ms decay-window levels within the qualification tolerances. With the
existing mono candidates, this projected 31.32 MiB. Simulating a band-limited
conversion, 16-bit PCM quantization and the firmware's fixed-point linear
interpolation raised the rate for 473 sources and the projection to 44.45 MiB.
Fitting the source PCM through that interpolation before quantization let
466 of the sources use a lower rate again. The resulting records project to
32.02 MiB, already 25,006 bytes above the flash capacity before the omitted
sources, bass and tables. Adding the earlier 0.98 attack-correlation screen
raised the rate for another 226 sources and the projection to 36.22 MiB.
The rate conversion compares against the recordings used as inputs and
carries forward 674 mono candidates from the earlier screen. Mono routing,
firmware gains and independent hardware comparisons still need verification
for these selections.

The 121 long holds allowed 81 affected indices to be checked again with
the same velocity-gain and decay tolerances. After resolving the remaining
gate-limited comparisons with verified full decays, 1,107 of 1,749 pairs
met the PCM reuse screen. This reduces the estimated drum and percussion
requirement from 1,016 sample records to 955 at the measured velocities.
With the 59 bass anchors in the current diagnostic bank, the combined
estimate is 1,014 records against the firmware's 1,000-entry table. The
resulting selections still require independent firmware playback checks.

A 32 MiB test image packs one of those anchors for every recorded drum and
percussion index `1`–`583`. It uses velocity 80 for 580 indices and velocity
48 for `71`, `267` and `299`. Each layer is enabled at its recorded velocity.
The image uses 29,850,822 bytes for PCM, the tables and existing diagnostic
programs, including the single bass sample carried over from the earlier
probe. The inventory checks each index, velocity, rate, frame count and
channel count. Two records needed lower gain to stay within the 16-bit PCM
range. The packed drum and percussion records use 451 mono and 132 stereo
sources at five stored rates between 11,025 and 43,403 Hz. In the mono screen,
all selected mono sources matched at zero frame delay between channels.

In firmware 1.02, a MIDI sweep selected each of the 583 indices and played
its recorded velocity. An emulator probe observed 715 voice starts. Every
instrument name, velocity, voice channel and PCM address matched the image
inventory. The sweep used the first pack's layout.

Two archived mono strikes exposed an extra gain of about 3 dB in the first
pack. That pack had added a compensation term for centered pan. The revised
image uses the measured dry transfer gain for both mono and stereo sources.
Its PCM fits at those gains for all records. The inventory verifies the same
record addresses and sizes in both images.

Fresh velocity-80 strikes checked indices `45`, `291`, `292`, `355`, `366`
and `374` through firmware 1.02. This covers mono and stereo at stored rates
from 11,025 to 43,403 Hz. The comparison used the same fixed output gain for
every sound. Its largest first-60-ms RMS error was 0.163 dB, and the largest
dominant octave-band error was 0.060 dB. The largest error in an audible
50 ms window was 0.248 dB, and the weakest attack correlation was 0.98899.
The last active window ended 3.10 seconds after the aligned attack. Both
hardware sessions ran at 44.1 kHz and 512 frames with zero xruns and zero
dropped MIDI events. The two images produced byte-identical SPORT0 for the
three stereo strikes at 22,050, 32,000 and 43,403 Hz.

The velocity-80 screen flagged two outstanding decays at indices `267`
and `299`. New 6.5-second holds confirmed that both decayed by the 1.55-second
bin. There is now a usable decay capture at velocity 80 for every one of
the 583 native drum and percussion indices in the corpus.

### Bass anchors in the packed bank

A second 32 MiB test image replaces the single provisional bass record with
29 stereo anchors at velocity 80. It covers 20 requested bass indices, with
13 anchors at MIDI note 43 and 16 at note 52. The 583 drum and percussion
records retain byte-identical PCM and layer settings. The tables and PCM use
32,646,206 bytes, leaving 908,226 bytes of address space.

The bass reconstruction uses dry 44.1 kHz takes with decay set to sustain
and minimum release. The Alesis manual describes those envelope controls on
page 26. A repeated segment had to match successive periods above 0.995
correlation and within 0.5 dB before Note Off. Each PCM record keeps the
original attack, the measured lead-up to periodic sustain and one fitted
loop period. Its source rate uses the firmware's integer playback step to
keep the inferred period within 0.011 of a 44.1 kHz output frame. The test
layers select only the recorded pitch and velocity. The actual factory
source rates, loop boundaries and layers still require evidence.
[Alesis reference manual, p. 26](https://www.alesis.com/rscdn/919/documents/sr18_reference_manual_reve.pdf#page=26)

A MIDI sweep through firmware 1.02 selected the expected PCM address on
both channels for each of the 29 anchors. The probe logged 58 voice starts
with the expected instrument names and velocities.

The ROM and firmware runner were frozen before independent recordings of
indices `585`, `621` and `633` at both pitches. Each velocity-80 note was
held for 2.4 seconds. Both hardware sessions recorded zero xruns and zero
dropped MIDI events at 44.1 kHz and 512 frames. With firmware 1.02 and
attack alignment, the largest first-60-ms RMS error was 0.009 dB, and the
largest RMS error in the four 100 ms sustain windows was 0.013 dB. The
weakest correlation across those sustain windows was 0.99996. The largest
first-window dominant octave-band error was 0.013 dB. Comparing the
repeating waveform from 650 to 2,350 ms gave a maximum pitch deviation of
0.0063 cent.

The first 50 ms window after Note Off exceeded 1 dB on four of the six
notes, with a maximum error of 6.41 dB. Both sides fell below −80 dBFS in
the subsequent 50 ms windows. An envelope estimate using each note's
preceding loop put the aligned −6 dB release crossing up to 1.56 ms
apart. The gate timing criterion still requires an independent measurement
of the hardware MIDI and audio transport.

A separate sustain screen compared all 150 dry takes at MIDI note 60.
Of those, 24 at velocity 48, 24 at velocity 80 and 26 at velocity 112
passed the same repeat-correlation and gain criteria. These cover 28
requested indices. Eight indices lacked an anchor in the previous pack.

A follow-up image adds one note-60 anchor for each of those eight indices.
It uses velocity 80 when that take passes the loop screen and the shortest
qualifying take for the remaining indices. The 37 bass
records now cover 28 requested indices. All 612 earlier drum, percussion
and bass PCM records remain byte-identical. The tables and PCM use
33,460,270 bytes, leaving 94,162 bytes of address space. The assembled
records cover only their original note and velocity.

Three independent 1.75-second notes at velocities 48, 80 and 112 checked
indices `619`, `588` and `602` respectively. The 44.1 kHz session had
zero xruns and zero dropped MIDI events at 512 frames. Using firmware
1.02, the first-60-ms RMS and dominant octave-band errors were within
0.009 dB. The worst sustain-window RMS error was 0.354 dB. The repeating
waveform of `588` deviated by 0.600 cent. The other two stayed within
0.007 cent. The first 50 ms after Note Off exceeded the 1 dB limit on all
three cases, with a maximum error of 17.22 dB. The aligned −6 dB
release crossings differed by up to 4.41 ms.

The revised `588` record fits a later loop from its original source across
both halves of the remaining held note. A new independent 1.9-second take
at velocity 80 measured 0.0011 cent of repeat-period deviation and at most
0.0051 dB RMS error in the sustain windows. Its first 50 ms after Note Off
still differed by 10.38 dB. The other seven note-60 PCM records remain
byte-identical. The revised image uses 33,470,426 bytes of the 32 MiB space.

### Space recovered from quiet drum tails

The source take and the corresponding packed drum record were screened in
both channels with a 20 Hz high-pass and 10 ms RMS windows. The cut keeps
20 ms after the last window above −86 dBFS in either signal, then applies
a 20 ms fade. It requires evidence of natural decay before the reference
Note Off. An additional check bounds the high-passed change to the
packed source below −86 dBFS in those windows.

This changed the ends of 448 drum and percussion records and freed
2,182,074 bytes. The images match byte for byte before each fade and
across every other sample record. The revised diagnostic bank uses 31,288,352 bytes and
keeps the existing 37 bass anchors.

Firmware 1.02 played indices `191`, `249`, `393` and `394` at velocity
80 from both images using identical MIDI timing. Across the two 44.1 kHz
renders, all audible 50 ms per-channel windows had identical RMS.
The largest RMS difference signal in any 50 ms window was −87.22 dBFS.

A fresh hardware session at 44.1 kHz and 512 frames recorded those four
indices with zero xruns and zero dropped MIDI events. Compared with the
shortened-bank firmware renders, the worst RMS error was 0.257 dB in the
first 60 ms and 0.370 dB in an audible 50 ms window. The worst dominant
octave-band error was 0.118 dB. Index `394` gave the weakest attack
correlation at 0.97975 in both images.

For the 22 requested bass indices still absent from the test bank, new
hardware takes held MIDI note 60 at velocity 80 for 7.2 seconds. The four
sessions were recorded at 44.1 kHz and 512 frames with zero xruns and
zero dropped MIDI events. All 22 stayed audible through the last analyzed
window before Note Off. Five exhibited a repeatable sustain segment when
checked in six windows spanning the held note. These are indices `607`,
`614`, `615`, `618` and `620`. Their lowest held-window correlation
was 0.99979 and their largest RMS error was 0.097 dB in the fit.

The trimmed bank has room for all five new stereo anchor records.
It now uses 32,891,828 bytes and contains 42 bass anchors at 33 requested
indices. Each new layer selects only MIDI note 60 at velocity 80. A
firmware 1.02 voice probe observed ten starts and checked the expected
instrument, velocity and PCM address on both channels for all five
anchors. Independent waveform comparisons still need to cover those
anchors across gates, pitches and velocities.

A second screen over periods from 300 to 1,900 ms found candidates for
16 of the 17 remaining captures. Index `595` still needs a sustain model.
At index `600`, the 414.76 ms period begins after 4.5 seconds in the
capture. The test layout therefore has a substantial lead-in. A
32,048 Hz inverse-interpolation fit keeps its stereo record and table
entry to 625,192 bytes. The simulated playback fit predicted at most
0.002 dB RMS error in an audible 50 ms window within the source interval.
The separate pilot bank that includes it uses 33,517,020 bytes.

Unmodified firmware 1.02 played the frozen pilot at MIDI note 60 and
velocity 80. Two fresh hardware takes held that note for 5.8 and 6.7 seconds
at 44.1 kHz with zero xruns and zero dropped MIDI events. After attack
alignment, the first-60-ms RMS error was at most 0.003 dB and the dominant
octave-band error was at most 0.005 dB. The held 50 ms windows differed by
at most 0.466 dB per channel, including the repeated section. The inferred
repeat rate differed by at most 0.00020 cent.

The first 100 ms after the scheduled Note Off differed by 3.55 and
12.59 dB respectively, with subsequent measured release windows below
−80 dBFS on both sides. The emulator's −6 dB envelope crossing led the
hardware's by 1.66–1.79 ms after attack alignment. The minimum-release
comparison remains outside the acceptance limit. Absolute gate timing
requires a separately measured MIDI and audio transport offset.

A gate sweep for `600` crossed four JACK frame offsets for Note On with
four offsets for Note Off. Thirty-two hardware strikes fitted the model and
16 strikes in a separate capture checked it. The accepted 44.1 kHz, 512-frame
captures had zero xruns and zero dropped MIDI events. The phase model's
holdout RMS error was 0.636 ms, versus 0.440 ms for a single offset fitted on
the same 32 strikes. With attack alignment, the median −6 dB release crossing
on the hardware holdout was 0.52 ms after the scheduled gate. On four offline
firmware controls it was 0.82 ms before the scheduled gate. The virtual MIDI
mirror measured a Note On/Off differential of at most 0.114 ms and neither
hardware recording returned DIN echoes. Independent DIN timing and the
absolute gate comparison remain pending.

For 14 of the 16 long-period candidates, a denser search found an earlier
start for the same repeat period. Repeating the selected segment against
the original held-note take gave at most 0.379 dB stereo-channel RMS error
and at least 0.9952 correlation across the audible 50 ms windows. The
earlier starts remove a combined 24.43 seconds of lead-in, or about 3.13 MB
at 32,048 Hz with two 16-bit channels. This screen compares the source
waveforms before firmware interpolation. The complete set of 16 stereo
records would still use about 6.55 MB at that common storage rate.

A separate 32 MiB pilot image applies the shorter lead-ins to `604`, `610`
and `626` at MIDI note 60 and velocity 80. The three records and their table
entries use 515,892 bytes and leave 146,712 bytes in the image. Existing PCM
records and loop offsets are byte-identical. A voice probe with unchanged
firmware 1.02 found the expected PCM base address and both voice channels
for each of the three sounds. The new records need independent waveform
comparisons.

### A diagnostic bank covering all bass indices

Extending the period search on index `595` found a 1,975.51 ms candidate
with a 500 ms lead-in. In ten comparison windows from the source hold, its
lowest stereo-channel correlation was 0.99506 and its largest RMS error was
0.035 dB. For `599`, a 4,737.07 ms candidate from the same lead-in replaced
the shorter period. It had at least 0.99985 correlation and at most 0.092 dB
RMS error in the comparison windows. The two long periods are reconstructions
from the sampled waveforms. The factory loop points remain unknown.

A conversion screen emulated the firmware's fixed-point interpolation on
the source takes. It fit 16 additional bass records at 11,025 Hz in mono.
Index `600` uses the existing stereo pilot unchanged. Converting ten earlier
bass anchors to mono at their existing rates made room for all 17 additions.
The revised 32 MiB image uses 33,518,334 bytes and retains 36,098 bytes free.
It contains 59 bass anchors across indices `585`–`634` and an anchor for every
drum and percussion index `1`–`583`. All drum/percussion PCM and the other
32 existing bass PCM records are byte-identical. The ten converted records
keep their original rates, frame counts and loop positions. Each layer
still selects its recorded note and velocity.

An unmodified firmware 1.02 sweep played one recorded note and velocity
for each of the 50 bass indices. The voice probe matched the selected
instrument name, sample address and channel count for all 50. It observed
75 voice starts across the mono and stereo records.

With the bank frozen, independent hardware takes of `595` and `599` held
MIDI note 60 at velocity 80 for 15 seconds. Both sessions reported zero
xruns and zero dropped MIDI events at 44.1 kHz and 512 frames. Compared with
firmware 1.02, the largest RMS error in an audible 50 ms held window was
0.218 and 0.458 dB respectively. The first-60-ms RMS errors stayed within
0.007 dB, the worst dominant octave-band error was below 0.004 dB, and the
strongest sustained partials differed by 0.032 and 0.020 cent.

For `599`, the first 100 ms after the scheduled Note Off differed by 2.27 dB.
The later release windows for `599` and all measured release windows for
`595` fell below −80 dBFS. Gate timing and independent tests across other
notes and velocities remain pending.

Building the same bank with `--zero-crossings` gave exact zero first and
final PCM frames for all 642 records. All 59 loops also start at zero on
every stored channel. The nonzero flanks around each seam cross in the same
direction on each channel, and all 59 loop periods are unchanged. The
largest seam move was 14.21 ms. The 583 one-shots kept their original
lengths and changed at most five frames at their endpoints. Multisample
assignments, program records and patterns matched the preceding image.
The cut bank leaves 46,786 bytes free in 32 MiB.

Firmware 1.02 replayed the same MIDI inputs with both banks. For drum
indices `191`, `249`, `393` and `394`, the digital difference peaked below
−109 dBFS. For bass indices `595` and `599`, the cut changed audible 50 ms
windows by at most 0.014 dB. The 15-second hardware holdouts still differed
from the firmware by at most 0.458 dB while held. The measured first release
window of `599` still differed by 2.27 dB.

Fresh dry hardware takes checked the frozen cut bank at 44.1 kHz with
firmware 1.02. The three 512-frame recording sessions reported zero xruns
and zero dropped MIDI events. At velocity 48, drum indices `267` and `299`
agreed within 0.046 dB RMS in the first 60 ms and 0.123 dB in audible 50 ms
windows through the decay. Bass indices `604`, `610`, `620` and `626` were
held for 3.6 seconds at MIDI note 60 and velocity 80. Their first-60-ms RMS
errors stayed within 0.021 dB and their audible 50 ms held windows within
0.401 dB. Repeat rate and strongest-partial pitch differed by under 0.050
cent. In the first 100 ms after the scheduled Note Off, all four exceeded
the 1 dB release limit with errors of 2.88–8.01 dB. The measured later
release windows fell below −80 dBFS. These recordings were attack-aligned
for waveform comparison. Gate timing still requires separate calibration.

Percussion index `392` at velocity 80 matched the attack shape with 0.99670
correlation. Its aligned first-60-ms RMS and worst audible decay window
were 7.36 dB and 7.61 dB apart in the original diagnostic program. The
stored anchor was built from the same sound played on the drum layer.
Changing only the diagnostic percussion level from 69 to 89 used a
7.315 dB gain step from the firmware table. With that image frozen,
three fresh percussion strikes at velocity 80 covered `392`, `393` and
`394`. The 44.1 kHz, 512-frame session had zero xruns and zero dropped
MIDI events. The first-60-ms RMS error was at most 0.251 dB and the worst
audible 50 ms window differed by 0.364 dB. The PCM records and loop
boundaries are identical in the two images. This level calibrates the
diagnostic program. Stock kit levels have their own comparisons.

The earlier velocity screen found compatible takes at velocities 48, 80 and
112 for 309 packed drum and percussion anchors. A diagnostic image extends
their selection range from 48 through 112 by changing the two bounds in each
multisample. All PCM and loop data remain byte-identical. Fresh dry hardware
strikes at velocities 64 and 96 checked indices `108`, `176`, `294` and `469`
through the drum layer. The 44.1 kHz session at 512 frames reported zero xruns
and zero dropped MIDI events. The eight matched firmware renders differed by at most
0.189 dB RMS in the first 60 ms, 0.033 dB in the dominant octave band and
0.448 dB in any audible 50 ms window through the decay. This verifies the
eight tested strikes. Other indices and velocity settings still need
independent comparisons.

The same frozen image was used for a new holdout with 14 of the indexed
drum and percussion strikes acquired with a 6.5-second gate. Three tested
velocity 48, nine tested 80 and two tested 112. At 44.1 kHz, the maximum
first-60-ms RMS and dominant octave-band errors were 0.167 and 0.169 dB.
The largest error across all audible 50 ms windows during the hold was
0.595 dB. The windows evaluated through 750 ms after Note Off were below
−80 dBFS on both paths. The ROM was frozen before the hardware recordings.

### Sharing PCM across native sound indices

A new comparison of the 955 selected drum and percussion sources found
nine candidate pairs across indices. Five groups with less than 1 ms of
source-alignment shift were packed both with separate records and with a
shared record per group. The shared image uses six fewer PCM entries and
655,504 fewer bytes in this diagnostic layout. Both images use the same
program settings and were frozen before 11 fresh 44.1 kHz hardware takes
at the recorded anchor velocities. All three sessions ran at 1,024 frames
with zero xruns and zero dropped MIDI events.

With the shared records, firmware 1.02 matched the hardware within 0.0053 dB
RMS and 0.0054 dB in the strongest octave band over the first 60 ms. The
largest error in any audible 50 ms decay window was 0.282 dB. Compared with
the separate records, the onset change was at most 0.146 ms. The 10–90% rise
error stayed within 0.516 ms with the MyWS envelope measurement. The two
candidate pairs with larger onset offsets still require a timing solution.

The existing bass bank was also rebuilt with index `634` referencing the
two PCM records from `633` for notes 43 and 52. The rebuilt image uses 640
records, two fewer than the frozen control image. All retained audio and
program bytes are identical. Eight independent 44.1 kHz takes exercised
both indices at velocity 80 with a 3.8-second hold. The shared image stayed
within 0.015 dB in audible held RMS windows and 0.006 cent in the strongest
partial. The largest release-window errors were 3.48 dB for the shared
image and 3.72 dB for the separate image. Both still exceeded the 1 dB
release tolerance. The −6 dB release crossing, measured with a 10 ms RMS
window, moved by at most 0.032 ms between the two firmware renders. The two
recording sessions had zero xruns and zero dropped MIDI events at 1,024
frames.

### Matching the firmware's playback reference

Two diagnostic ROMs played the same source captures with the same firmware
controls and MIDI events. One stored the sources at 44.1 kHz. The other
resampled the PCM to the firmware's 43,403 Hz integer reference before
packing it. Both renders were measured at 44.1 kHz. For index `360` at
velocities 48, 80 and 112, the largest first-window RMS error fell from
1.490 to 0.051 dB per channel. For the following 60 ms, it fell from 0.799
to 0.019 dB. The weakest attack correlation rose from 0.97702 to 0.99590.
Index `45` at velocity 80 stayed within 0.001 dB in both versions. These
figures use the original source captures for calibration.

A frozen test bank stored both sounds at 43,403 Hz. A single source recorded
at velocity 80 covered index `45` in two fresh tests at 64 and 96. Index
`360` used separate sources at 48, 80 and 112 for its three measured ranges.
Fresh hardware and firmware replays at 44.1 kHz agreed within 0.055 dB per
channel across the first two 60 ms windows for all five strikes. The largest
error across audible 50 ms decay windows was 0.263 dB. The lowest attack
correlation was 0.99598 and the dominant octave-band errors stayed below
0.007 dB. All notes were held through the measured decay.

### Separating source changes from changes in sample start

The hardware sweep recorded MIDI velocities 1–127 for index `360`. Alignment
over a wider interval in the 200–4,000 Hz band revealed stepped shifts
within the velocity ranges below and above the change at 111. The firmware
copies the first multisample trailer byte at `0x14c32`–`0x14c3a` and passes
it to the start-offset routine at `0xffa1238c` from `0x1b628`–`0x1b63e`.
The routine quantizes `(127 - velocity) × depth / 127`, squares and halves
the result, and scales it by 434/10 before bounding the start within the
sample. Fitting the corresponding stepped offsets to 112 measured strikes
gave depth 20 with a p95 residual of 17 frames at 44.1 kHz. The waveform
changed at velocity 111 even after allowing the wider alignment.

Two longer takes each at velocities 110 and 127 captured the earliest
measured starts in the respective ranges and their natural decays. Repeats
matched above 0.99941 in the attack and above 0.99952 in the next 60 ms.
A local candidate ROM uses those two sources and `velocity_to_start = 20`.
The candidate stores PCM at 31,940 Hz based on the measured offset scale.
The ROM inventory verifies the two references and the start control.

A second ROM recovers the two PCM sources by fitting the recorded output
through the firmware's linear interpolation step of 24,113/32,768 at the
43,403 Hz reference. The fit is regularized toward the directly resampled
sources. Both ROMs keep the same velocity ranges, sample rate, gain and
start depth. With the original recordings used for calibration, the largest
first-window RMS error across eight velocities fell from 2.18 to 0.41 dB.
The weakest attack correlation rose from 0.87014 to 0.89062, both at the
velocity-111 changeover.

Both ROMs were frozen before new 44.1 kHz hardware recordings at velocities
20, 48, 64, 80, 105, 110, 111 and 127. The firmware 1.02 renders used the
same MIDI events and fixed output gain. With the interpolation fit, the
maximum first-window RMS error fell from 2.181 to 0.406 dB and the maximum
dominant octave-band error was 0.257 dB. The weakest attack correlation was
0.89070 at velocity 111. Repeated hardware strikes at that velocity matched
at 0.99956.

Only velocities 20, 48 and 64 met the 1 dB limit across all measured
50 ms decay windows. The first failed window was 2.30 seconds after the
attack at velocity 80 and 2.35 seconds at the four highest velocities.
Hardware levels at these first failures ranged from -80 to -77 dBFS, with
the firmware render 2.59 to 8.13 dB quieter. At velocities 105, 110, 111 and
127 a later window still reached the -80 dBFS threshold on the hardware
after the render had become effectively silent.

The source session's extraction thresholds were about -75.6 dBFS, so the
first two-source bank cropped both records to approximately 2.36 seconds.
In the full recordings at velocities 110 and 127, the two takes per velocity
still correlated above 0.979 in both channels from 2.50 to 2.55 seconds.
At 3.00 seconds, their correlation was within 0.05 of zero and the level was
about -97 dBFS. A follow-up ROM kept 3.05 seconds of the same two records,
with a raised-cosine fade from 2.85 seconds. It used the same interpolation
fit, source gain and multisample controls. The first 2.30 seconds of both
packed PCM records were byte-identical. The extra PCM used 175,768 bytes.
The decay comparison applies the fixed -80 dBFS criterion to both takes
independently of the capture marker.

Eight fresh 44.1 kHz hardware recordings tested velocities 48, 68, 80, 105,
109, 110, 111 and 127 with a 3.2-second gate. Both ROMs were frozen before
recording. Both capture sessions recorded zero xruns and zero dropped MIDI
events at 512 frames. Using the same MIDI events with firmware 1.02, the
shorter ROM exceeded 1 dB in at least one active 50 ms window at six of the
eight velocities. The extended ROM kept every active window through 2.55
seconds within 0.426 dB. From 150 ms onward, the largest error was 0.163 dB.
Across the first 60 ms, the maximum RMS and dominant octave-band errors were
0.406 and 0.256 dB, respectively. Velocity 111 still had the weakest attack
correlation at 0.89073.

Within the upper source range, the start formula at depth 20 selects frame
86 for velocities 111–114 and frame zero for 115–127. After time alignment,
the 250–3,800 Hz correlation of hardware strikes at velocities 111–114
against a velocity-127 strike was below 0.90 in the 5–21 ms window, and
above 0.98 in the 100–116 ms window. A joint calibration fit using the
same PCM for both starts improved the first 10 ms at velocity 111, with a
corresponding loss of correlation at velocity 127.

A diagnostic ROM instead uses a PCM record from an earlier velocity-111
take for 111–114. It prefixes 86 frames so the existing start control lands
at the beginning of that capture. Velocities 115–127 keep the same source.
The extra record uses 390,040 bytes. This tests the waveform of the two
start positions independently. The number of records in the factory bank
for this sound remains unknown.

Both ROMs were frozen before new 44.1 kHz recordings at velocities 111,
114, 115 and 127. The session recorded zero xruns and zero dropped MIDI
events at 512 frames. On firmware 1.02, the separate record raised the
first-5-ms correlation from about 0.727 to 0.980 at velocities 111 and 114.
Their first-60-ms correlations rose from about 0.892 to 0.954. The maximum
first-60-ms RMS error across the four strikes was 0.4674 dB, and the maximum
error in any audible 50 ms window through 2.50 seconds was 0.4869 dB.

The original narrow alignment screen flagged 601 anchor pairs with different
attacks. A wider search across those pairs found 41 stable start-offset
candidates across 27 native indices, including `360`. A candidate had to
correlate at least 0.98 in the 200–4,000 Hz band in two 60 ms windows before
Note Off, with the two recovered shifts agreeing within eight frames.
Thirty-seven of the candidate pairs had decay evidence on both takes.
This screen identifies sounds for a velocity sweep. Their full-band
waveforms, gain and sample-start controls still need verification before
sharing PCM records or revising the storage estimate.

Fresh velocity sweeps gave additional start-offset candidates for `92`, `357`
and `557`. For `92`, nine accepted offsets fit depth 15 with a p95 residual
of 3.03 frames at 44.1 kHz. For `357`, ten fit depth 25 with a p95 residual
of 4.69 frames. The offset scales imply source rates near 22.05 and 32 kHz,
respectively. `557` fit depth 10 at roughly 22.1 kHz, with a p95 residual of
39.63 frames across twelve offsets. The sweep used two short pre-release
windows in the 200–4,000 Hz band. Full-band and decay comparisons in firmware
are still needed for the sweep-derived fits.

The complete-decay archive supports a separate start-control test at the
three captured velocities. For nine candidates, a positive start offset
determined a depth and stored rate for a pair of velocities. The diagnostic
ROM pads the earlier source and uses the firmware's start control to select
the later position. The remaining anchor retains its own source. The bank
was frozen before 27 new hardware strikes at velocities 48, 80 and 112.
All six sessions at 44.1 kHz and 1,024 frames had zero xruns and zero dropped
MIDI events.

Indices `92`, `126`, `128`, `306`, `317` and `557` met the measured anchor
tolerances with two records each. Across those 18 strikes the largest RMS
error was 0.255 dB in the first 60 ms and 0.221 dB over the key-down interval.
The largest audible 50 ms decay-window error was 0.603 dB. The 10–90% rise
error was at most 2.016 ms. Within each sound, the onset error varied by
at most 0.735 ms across the three velocities. The other three instruments
exceeded the attack RMS limit. The fitted depth and rate pairs describe
these anchor tests. Continuous velocity ranges still need separate tests.

The six cross-index drum savings and six start-control savings bring the
estimated drum and percussion requirement to 943 records at the measured
anchors. Combining this with the 59 separate bass anchors gives 1,002
records. With the two bass aliases validated during the held portion, the
estimate is 1,000 records. The v1.02 playback limit requires another
source saving. The bass release comparison also remains open.

### Measured-anchor ROM budget

The reconstruction plan resolves 1,749 drum and percussion assignments
across 583 indices at velocities 48, 80 and 112. It also resolves 59 bass
note anchors at velocity 80 across 50 indices. The plan uses 1,000 PCM
records, including 17 drum and 57 bass records taken byte-for-byte from
the previous firmware comparisons. There are 926 measured sources to
encode. The blank prefix before the directory, the directory itself,
the 635 multisample records and the three diagnostic program records use
737,628 bytes. The preserved records use another 7,948,538 bytes,
including their sample headers. Their bass loops keep the existing start,
end and loop frames and PCM values.

The conversion screen models the firmware's Q15 source-rate step and
linear interpolation, quantizes to signed PCM16 and compares the result
at 44.1 kHz. It tests both stereo and mono while checking each measured
channel separately. The level checks use the first 60 ms, the dominant
octave in each of the first two 60 ms windows and every audible 50 ms
window through the measured decay. The waveform screen additionally
requires 0.98 correlation in each channel over both the first 5 and
60 ms. The screen compares each encode with the recording it came from.
The full firmware path and independent strikes require separate checks.

With the quiet margin retained, the cheapest passing level conversions
project to 36,188,970 bytes. The waveform screen raises that to
47,272,140 bytes. Testing the end of the measured decay against the
full reference including its quiet margin reduces those figures to
34,599,818 and 45,440,776 bytes. Each accepted cut keeps the comparisons
within the same limits through the end of the original window.

Two 32 MiB diagnostic images allow firmware tests with the initial
waveform selections. The first covers drum and percussion indices 1–350
and uses 26,928,208 bytes with 634 PCM records. The second covers indices
351–583 and uses 26,834,254 bytes with 423 PCM records. Both retain all
50 bass indices. The PCM starts, ends and retained loop points
are zero in every stored channel.

Twelve independent dry reference strikes from the two images agreed with
firmware 1.02 within 0.182 dB attack RMS, 0.489 dB in audible 50 ms decay
windows and 0.522 dB in the strongest near-attack octave. The smallest
first-60-ms and first-5-ms correlations were 0.983 and 0.978 respectively
when rounded. The comparisons align the attacks. Relative MIDI
onset still needs separate calibration.

A finer integer-rate search allows a source gain correction within
0.75 dB and tests the same audible windows after PCM16 quantization.
This brings the level-screen estimate to 30,797,770 bytes. The estimate
with the additional waveform criterion is 43,053,396 bytes. Upgrading
the least expensive records from the level solution to the waveform
solution uses 33,551,250 bytes and meets the extra correlation screen
for 741 of the 926 newly encoded sources.

That 1,000-entry image produced silence after boot. The first firmware
assertion at cycle 388,446,337 came from the sample loader at
`0x15098`, with diagnostic text `tbl->NSamples < numberof(tbl->Sample)`.
The loader accepts at most 999 entries for playback. The initial
directory reader and inventory tool accept 1,000. The ROM builder
enforces the playback limit.

A 999-entry candidate uses drum and percussion index `40`'s PCM record
for index `39` at all three measured velocities. The v1.02 layer level
table provides −14.388 dB of gain at level 64, within 0.007 dB of the
gain fit from the aligned reference attacks. The candidate retains
the other anchor assignments and the 57 packed bass loops. It occupies
33,549,760 bytes and leaves 4,672 bytes free.

Firmware 1.02 played the 999-entry image. Twelve new dry hardware
strikes at 44.1 kHz exercised indices `39` and `40` at all three anchor
velocities. The OCTA-CAPTURE session used reference sensitivity index 28
on inputs 5 and 6 and recorded zero xruns and zero dropped MIDI events
at 1,024 frames. The maximum first-60-ms RMS error was 0.0043 dB and the
maximum audible decay-window error was 0.094 dB. The smallest first-5-ms
correlation was 0.99979. The paired onset residual between the two
indices was at most 0.302 ms.

Six other independent strikes exercise the compact rate selections. The
largest first-60-ms RMS and strongest-octave errors were 0.492 dB and
0.791 dB. Index `342` reached 1.0064 dB in an audible decay window, just
above the 1 dB limit. Index `360` reached a first-5-ms correlation of
0.756. The three programs in this image serve the dry diagnostics. The
100 factory kits, patterns, bass releases and full timing qualification
remain open.

### Transferring packed anchors to a factory program

The indexed drum gain calibration used a diagnostic program with header
level 84. The factory-kit level fits use kit `00` at level 98. Both levels
use the same firmware gain table. Their ratio gives a −5.20058 dB change
when transferring the PCM between those reference levels.

The diagnostic bank for programs `81`–`88` applies the correction to 900
previously uncorrected drum and percussion records. These records come
from the original packed conversion and the tail extensions made with the
same gain calibration. Across 56 paired diagnostic renders, the median
signed attack error moved from +5.056 to −0.147 dB. After the correction,
48 records were within 0.5 dB in both aligned attack windows. Eight records
exceeded that limit in at least one window. All 997 PCM records
start and end at zero. The 57 looped records are byte-identical to the
prior bank and keep the phase of their zero-crossing joins.

A follow-up applies the same −5.20058 dB correction to the three extended
records for index `443`. The velocity-80 and velocity-112 records for
index `171` retain the original attack and use the aligned tail of a
longer held capture. Each record grows from 6,919 to 14,430 frames at
26 kHz. The five changes preserve exact zero endpoints. All 57 looped
records are byte-identical to the preceding image.

A diagnostic program for kit `29` retains the packed PCM for indices `51`,
`64`, `443` and `518` and applies the recovered pad and layer controls.
Eight new velocity-80 hardware takes with master effects bypassed gave
first-60-ms waveform correlations of at least 0.985. The uncorrected
firmware output was approximately 5.2 dB louder in the attack windows.
The packed anchors had been calibrated through the diagnostic drum
header at level 84. The indexed capture reference had level 98. The
firmware level table predicts a gain correction of −5.20058 dB when
moving those stored anchors to the recovered factory program.

Applying this fixed factor to the first replay's output gave at most
0.321 dB RMS error and 0.091 dB dominant-octave error over the two 60 ms
attack windows. The decay comparison met the 1 dB limit on six of the
eight takes. Percussion pad 1 reached a 6.15 dB difference in a 50 ms
decay window.

A revised ROM applies the factor to the stored drum and percussion PCM
before 16-bit quantization. All eight packed records retain zero starts,
ends and loop points in each stored channel. The ROM and test sequence
were frozen before 12 new hardware takes at velocities 48, 80 and 112.
Across both 60 ms attack windows, the largest RMS and dominant-octave
errors were 0.322 dB and 0.092 dB. The lowest first-window correlation
was 0.985. Nine takes had decay errors at most 0.410 dB. Percussion pad 1
was too quiet in the decay by up to 3.36, 5.07 and 6.15 dB at the three
velocities. The largest errors appeared between 200 and 300 ms after the
aligned onset. All 12 hardware takes were usable at 44.1 kHz with zero
xruns and zero dropped MIDI events at 512 frames.

### Decay after applying the factory pad gain

On kit `29` percussion pad 1, both 120 ms and 1,000 ms Note On lengths
produced audible decay through 300 ms. The bypassed pad was about
11.4 dB louder than the dry pad in the attack. Part of the decay was
below the dry reference threshold and became audible at the factory
level.

Retaining the extra 50 ms from each of the three archived takes of
index `443` added 1,336 bytes. The samples are still mono PCM16 at
4,450 Hz and have zero endpoints. The 999-entry image uses 33,551,096
bytes and leaves 3,336 bytes free. Firmware 1.02 loaded this image and
played the three revised records through SPORT0.

The preceding and extended images were frozen before six new
effects-bypassed hardware takes at velocities 48, 80 and 112, each with
120 ms and 1,000 ms Note On lengths. The largest audible 50 ms decay
error went from 6.275 to 0.208 dB. All six comparisons met the 1 dB
decay limit with the extended records. Attack RMS and dominant-octave
errors stayed within 0.027 and 0.022 dB, respectively. The six hardware
takes ran at 44.1 kHz and 1,024 frames with zero xruns or dropped MIDI
events.

A cutoff calculation applied the recovered pad and header gains from
kits `29`–`36` to 324 untuned note and velocity combinations. It found
50 packed PCM records where the omitted tail could exceed the 1 dB
limit at factory gain. Keeping those windows at the current rates
would add approximately 208 kB. Those projections need hardware
replays and must be weighed against the ROM budget.

### Compact packing

Keep a separate directory entry for each name. In compact mode, two
multisamples can point to the same read-only 292-byte body when all
16 slots and the four trailer bytes match. Each entry stores its own
relative offset. Edit the plan and rebuild to change either sound.
Patching a shared body in place would affect both indices.

Count each body once before deciding how much PCM must move below
`0x80000`. If any must move, search for the largest even number of
bytes that fits there using whole sample records. This leaves the
largest contiguous space after the final record. No PCM is shortened
or requantized.

Starting from the [filtered index 457 bank](#tuned-percussion-pad-12),
change only the compact flag and rebuild with `--zero-crossings`.
The eight pairs are 0/584, 122/124, 149/150, 203/204, 216/218,
404/406, 408/411 and 437/439. Sharing saves 2,336 bytes. Filling
524,288 instead of 522,056 bytes before the directory moves another
2,232 bytes out of the main area. The trailing space grows from 2,400
to 6,968 bytes. The compact image SHA-256 is
`ddcdcd3a247a2470e2bd9b02b26cd8b08a77e405546630f015191c22a10d815a`.

Compare the bodies by directory index. All 993 samples, 635 multisamples
and 201 programs match byte for byte, including the 348 relocated samples.
All 8,100 coverage rows remain unchanged. Rebuilding without the flag
reproduces the previous image exactly.

Replay the pairs in the order above, four pairs per boot on firmware
1.02 with Blackfin `fe21963`. Use program 00, drum pad 1, channel 10,
note 36 and the indexed dry controls. Strike each index at velocities
48, 80 and 112 with a 400 ms gate and a 700 ms window. The two empty
indices 0 and 584 stay silent. The other 42 windows contain audio.
Across the two runs all 4,857,190 timestamped SPORT0 words and 2,467,608
rendered stereo frames at 44.1 kHz match exactly. These short windows
test the layout change. They do not qualify hardware decay or prove
that the factory image used the same packing.

### Overlapping unused slots

A first trial put the three layers of the second drum at zero-based
slots 13–15 and shared the preceding zeros with the previous record.
It booted to silent SPORT output. With `--stop-at 0x14e7e`, firmware
1.02 stopped at the slot continuity assertion. The loop at
`0x14b7a`–`0x14b9a` resolves all 16 sample names. The following loop at
`0x14bae`–`0x14bc6` checks the first byte of each name. For each nonempty
name after slot 0, the previous lookup must have succeeded. The copy
at `0x14c60`–`0x14c70` skips unresolved names. Keep active slots in
their original positions, starting at slot 0.

With `"compact": true` and `"overlap_empty_slots": true`, the builder
first checks for an identical complete body. For a new body it can
advance by 154 bytes instead of 292. The previous body must have
zero bytes from slot 8 through its trailer. The incoming body must
have zeros from slot 7 through its trailer. Both are drum records.

- The next record starts at byte 10 of the preceding slot 8. The
  eight-byte name there stays empty.
- The name in each preceding slot 9–15 starts at byte 8 of the
  corresponding incoming slot 0–6. Require this byte to be zero.
  The firmware's string comparison sees an empty name even if the
  following bytes contain controls.
- The preceding trailer occupies incoming offsets 134–137, all zero.
  A third record starts beyond the end of the first.

Inactive fields can contain bytes of a neighboring record. Edit the
plan and rebuild before adding layers. The original factory packing
remains unknown.

Enable this option on the [index 91 bank](#tuned-drum-pad-2) and keep
zero-crossing alignment. The 627 distinct bodies include 560 steps
of 154 bytes and 66 of 292 bytes. This recovers 77,280 bytes, leaving
77,480 bytes free. SHA-256 is
`430b067c72dc7eaeeab7c5299c5e59f16eed2dc48cb1bf6e7128c6f6cb37afe3`.
The 993 sample records retain their bytes and addresses. All 635 voices
retain their resolved layers, slot indices and trailers. All 201 program
bodies and 8,100 target rows match. Disabling the option restores the
previous image exactly.

Use firmware 1.02 with Blackfin `fe21963` and SR-18 `3e4a056`. Replay
two sequences of dry indexed drum strikes on program 00, channel 10,
pad 1, note 36 at velocities 48, 80 and 112. Use indices 1, 2, 90, 91,
92 and 93, then 457, 458, 581, 582, 583 and 584. Use a 350 ms gate and
500 ms window. The two builds match across 3,294,690 timed SPORT0 words
and 1,673,808 rendered stereo frames. Index 584 is empty. These short
probes exercise the layout and do not measure full decays.

Use the additional room to refit D091V080. Repeat the
[index 91 recipe](#tuned-drum-pad-2) with `--rate 22050 --frames 26460`.
Keep the stereo gain correction and source WAV unchanged. Of the 993
sample bodies only D091V080 changes. The new bank has 3,880 bytes free
and SHA-256
`7e74b0a1cbbfb347ab624eab9f1cb1d4d09cf737ec5ebe0d85231bbedb6eede7`.
The [paired hardware comparison](qualification-log.md#higher-storage-rate-for-drum-index-91)
uses the same 15 independent strikes for both images. The storage rate
is a reconstruction choice. The factory rate remains unknown.

### Overlapping inactive bass pads

Enable `"overlap_bass_pads": true` with `"compact": true` to pack one-pad
bass programs. The firmware reads 504 bytes per program. Keep that length
in every directory entry and advance by 44 bytes after an eligible record
(24 header bytes and one 20-byte pad). The next program then starts at
the second, inactive pad. Require all 460 inactive bytes to be zero in
the input. Keep multi-pad records, nonzero tails and the final program
in full. Even the final read remains within the stored program data.
Rebuild from the source plan before editing any inactive slot.

Apply the option to the 996-sample bank from #328, retaining zero-crossing
alignment. The 99 shortened strides recover 45,540 bytes, leaving 45,728
bytes free. The new SHA-256 is
`b5d4e754d1b3464ecacd302d2eccd1e7e263e6a5755aa0341f9bbff26bc5c425`.
Both images have identical sample and multisample data at the same
addresses. All 201 decoded programs agree apart from addresses, as do
all 8,100 target rows. This packing is a reconstruction choice.

Replay firmware 1.02 with Blackfin `7a3be24`. Run one 70-second sweep
each for notes 43, 52 and 60. Set property 60 to one at 2 s. Starting at
4 s, select programs 00 through 99 every 650 ms. Send bank MSB 0, LSB 0
and Program Change on channel 10, then the same on channel 1, spacing
messages 8 ms apart. Send the channel 1 note at 350 ms after the first
bank message with velocity 80 and a 160 ms gate. Allow 128,000 core
cycles per serial byte.

All 18,223,284 timestamped SPORT0 words and 9,258,012 rendered stereo
frames at 44.1 kHz match byte for byte across the three pairs. In the
150 ms windows starting 5 ms after each scheduled Note On, all 254
mapped targets produced nonzero PCM. The 40 missing layers were silent.
Programs 12 and 13 produced nonzero PCM at all three notes despite their
level-zero placeholders. Keep those six targets unassigned. This test
establishes equivalence between layouts only. Independent hardware
comparisons are still required.

### Bass roots 603 and 615 at note 52

Start from the [overlapping bass program bank](#overlapping-inactive-bass-pads).
Use dry indexed MIDI note 52 at velocity 80. The separate velocity 48
and 112 attacks agree with the corresponding anchor to within 0.012 dB
per channel. Both 60 ms correlations exceed 0.99990. Add a single mono
root per index and select it at the three tested velocities only.

The initial 6,615 and 8,820 frame leads preserved the attack but froze
the decay early. A one-cycle level comparison allowed this because each
cycle lasts only about 12 ms. In `tools/bass_period.py`, compare every
50 ms window with the last complete window separated by a whole number
of candidate cycles as well as with the next cycle. Limit both level
errors to 0.2 dB. This screen can reject a candidate even when consecutive
cycles correlate closely. Check the fitted loop against held hardware
notes separately.

Fit both velocity-80 sources with `tools/bass_source.py`, a 35,600-frame
lead at 44,100 Hz and rates from 12,150 through 13,550 Hz. Use the steady
partial after 800 ms for the period. The strongest partial of 615 is the
third harmonic. The rates below are reconstruction parameters. Keep the
source guard, enable `match_loop_entry` and build with `--zero-crossings`.

| Index | Source SHA-256 | Period in capture frames | Gain dB | Stored Hz | Frames | Loop start |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 603 | `69f130f50946d901dc4dea7a094009a2f78a1e27449b582d05c97bc82c2846bd` | 44100 / 82.41255 | 14.212803030820947 | 12775 | 10407 | 10252 |
| 615 | `5f27ad477cfa4de04c96783051ccebd6630c80d1fa4d724be4fb6c4ccb4b1ef8` | 132300 / 247.18432 | 14.449803030820947 | 13184 | 10795 | 10635 |

Check the stored start, loop entry and final frame for exact zeros.
Both the first pass and the wrap cross zero in the same direction.
The two additions leave 3,268 bytes free with 998 samples and SHA-256
`da469c004530a8e23d4063d205a12b911b626ce4e07a89463d3d548e2d8bda68`.
The previous 996 sample records remain byte-identical. See the
[held-note comparison](qualification-log.md#bass-note-52-in-programs-02-and-03).

### Key 43 for bass indices 603 and 615

Start from the [factory envelope image](qualification-log.md#factory-bass-envelopes-in-programs-02-and-03).
Two additional roots require a free directory entry beyond the one
remaining and room for their PCM. Screen the preceding image with
`python3 tools/drum_pairs.py --cross-rate "$ROM"`. This option tests
only unlike stored rates, with equal channel counts and the existing
0.1 dB full-record energy tolerance. Compare interpolated signals on
the 44,100 Hz grid, allowing 300 frames of lag and requiring at least
0.99 correlation on each channel. These relaxed limits propose pairs
for audition. The default same-rate report remains byte-identical.

Of seven candidates, test D285V080 at 5,200 Hz against the longer
D312V080 at 7,400 Hz. The former trails by 158 capture frames, with
minimum correlation 0.99189. The right channel still measures −75.81 dBFS
on 312 in the window beginning at 1.5 seconds, after 285 has ended.
Retain 312 for both drum indices and remove D285V080. This direction
preserves the refitted tail of 312. Keep the program tuning and levels.
Average both planes of B603N060 with `channels: 1` and enable
`match_loop_entry`. Their correlation was 0.999989 and the absolute
level difference was 0.0012 dB.

For the two new mono sources use indexed key 43 at velocity 80.
Check velocities 48 and 112 against those anchors. Fit with
`tools/bass_source.py` at rates from 16,800 through 18,600 Hz with
the original onset guard. Lead and period use 44,100 Hz frames.
Use the following parameters after calibrating on separate program
takes at velocity 80.

| Index | Source SHA-256 | Lead | Period | Gain dB | Stored Hz | Frames | Loop start |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 603 | `75931d1790843b7e0139b32731fd65c49acc9224015ee545a9ab2419356cc1ea` | 46800 | 3597.580938 | 14.231803030820947 | 17763 | 20265 | 18816 |
| 615 | `5a8acee7df6ba94a2cbae4120a20a0fadea2b9c37dcd62037b946d00a6eb13bb` | 37500 | 899.770 | 14.479803030820947 | 16812 | 14657 | 14314 |

Set root and key to 43 and level to 99 for each of the three measured
velocities. Build with matched loop entries and `--zero-crossings`.
All three edited bass records start, loop and end at exact zero with
the same crossing direction on initial entry and wrap. All 996 other
retained sample records match by name and content. The image has
999 records, 10,292 bytes free and SHA-256
`f9d12ad7b8928f673cee8b8d6efbbc2dd70272c79965ef22d7d77aa5f907a9aa`.
These choices apply to the reconstruction. See the
[hardware checks](qualification-log.md#key-43-and-drum-pad-9).

### PCM storage before the directory

Moving the three index `443` records into offsets starting at `0x20000`
preserved all 1,039,706 timestamped SPORT0 words through the three test
strikes. The ROM builder now places whole sample records below `0x80000`
when the records would otherwise exceed the window above the directory.

The extended 999-entry image adds 254,270 bytes to the 50 identified PCM
records. It preserves the original PCM through 10 ms before each former
cutoff and retains the source rates and zero endpoints. The image places
the 390,528-byte bass sample `B614N060` at offset zero and has 273,354
bytes free across both storage areas. The relocated sample retains its
loop and every PCM frame. A six-second hold of MIDI note 60 using index
`614` produced the same 1,126,511 timestamped SPORT0 words before and
after relocation, with audible playback beyond the first loop wrap.

Two factory-program replays compared the compact and extended samples
against 12 new effects-bypassed hardware takes at 44.1 kHz. All three
takes of program `34` drum pad 1 and three takes across program `35`
percussion pads 9 and 10 met the 1 dB decay limit in the extended
image. Across all 12 takes, the largest attack RMS error was 0.295 dB
and the largest dominant-octave error was 0.498 dB. Six decays remain
outside the tolerance, including all three velocities of program `35`
percussion pad 12. The hardware session used 1,024 frames and recorded
zero xruns or dropped MIDI events.

The three program `35` pads were recorded twice more at each velocity.
Six additional recordings of pad 12 used sensitivity index 40 to raise
the tail above the capture noise. After aligning attacks and calibrating
their RMS, the largest audible 50 ms difference between hardware
repeats was 0.187 dB at sensitivity index 28 and 0.333 dB across the two
gain settings. This establishes repeatability of the decay levels that
the extended ROM still needs to reproduce. The OCTA-CAPTURE returned to
sensitivity index 28 on inputs 5 and 6, and JACK returned to 64 frames.

### Refit using the factory pad recordings

The later portions of four PCM records were rebuilt from the program `35`
percussion repeats. The fit aligned and calibrated the repeats against the
original PCM during the attack. It used the best-aligned high-gain repeat
for index `465` when the two alignments differed. The refit
retains the original PCM for at least 350 ms, then blends into the newly
fitted decay over 60 ms. It retains the prior source rates, zero endpoints
and the PCM of the other 995 records. The image uses another 48,642 bytes
and leaves 224,712 bytes free in its 32 MiB address window.

The previous and refitted images were frozen before 12 new effects-bypassed
takes at velocities 48, 80 and 112. The takes cover program `35` percussion
pads 9, 10 and 12, and program `30` drum pad 10, which shares index `465`.
Two comparisons met the 1 dB decay tolerance with the previous image. All
12 met it with the refit, with a largest audible 50 ms error of 0.499 dB.
The largest RMS and dominant-octave errors in the 60 ms attack windows were
0.295 and 0.491 dB. The lowest first-window waveform correlation was
0.738 for program `35` percussion pad 12. The comparison aligns attacks.
Relative onset and stock effects remain open for these pads. The OCTA-CAPTURE
session ran at 44.1 kHz and 1,024 frames with zero xruns or dropped MIDI events.

A verified factory readout would establish the actual offsets, source rates,
names, pad mappings and loop points for that revision. The firmware update
supplies the reader.
When building a bank from line recordings, retain the original takes and record
the provenance of each reconstructed sample, source rate, loop and layer.

### Program 40 with individual pad tunings

Use `preset_capture.py --profile dry --dry-tunes FILE` to select a sparse
set of factory pads. The file contains a JSON array with one record per pad,
for example `[{"program":40,"layer":"drum","pad":2,"tune":1}]`.
Each record selects a drum or percussion pad and a signed semitone offset
from −12 to +12. Property 42 is sent after selecting that pad. The
`preset-tuned` manifest stores it as `dry_tune` on each take. Use
`fit_pad_mix.py` with a separate bypass capture at the same velocity.

For each of six uniquely indexed candidates, record the estimated tuning
at velocity 80 with a 1,050 ms gate and a three-second window. Compare
with the bypassed preset at 0.12 dB tolerance. Five pads give a unique
level and pan with constant gain. Drum pad 7 requires `--fit-decay` and
has a residual of 0.0161 dB RMS. Use decay 99 for the constant-gain pads.

| Layer | Pad | Index | Level | Pan | Tune | Decay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Drum | 2 | 96 | 69 | 50 | +1 | 99 |
| Drum | 3 | 103 | 62 | 47 | +8 | 99 |
| Drum | 7 | 63 | 90 | 50 | +9 | 85 |
| Percussion | 1 | 3 | 99 | 50 | +3 | 99 |
| Percussion | 2 | 469 | 62 | 50 | +8 | 99 |
| Percussion | 3 | 543 | 84 | 58 | +7 | 99 |

The aligned image SHA-256 is
`ab9e01732697d518bf1f06ef66ae665e9da07c1825e61ee02d7407f6344856a7`.
The change from `f9d12ad7` affects 18 targets without changing PCM.
Of 8,100 targets, 6,363 are mapped, 1,497 lack assignments, 111 lack
layers and 129 use provisional shared PCM. Drum pads 5 and 11 and
percussion pads 5, 7 and 11 still lack assignments in program 40.

### Extending the percussion anchors for programs 40 and 97

Use `tools/pad_source.py MANIFEST SHA256 OUTPUT --rate HZ --gain-db DB
--anchor-ms MS` on the original indexed dry WAVs. The interval starts
220 frames before the detected attack, bounded by the MIDI onset, and
must finish before Note Off. Average the stereo channels, use the original
43,403 Hz integer player grid and fit each mono source against the nominal
rate sinc prior. Include the final interpolation neighbour. Set both PCM
endpoints to zero before writing the WAV.

| Record | Source velocity | Gain (dB) | Stored Hz | Interval (ms) | Old frames | New frames |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| D003V048 | 48 | 17.90184113628376 | 4450 | 310 | 740 | 1381 |
| D003V080 | 80 | 13.464995931538521 | 4450 | 310 | 963 | 1381 |
| D543V080 | 112 | 10.54219191111337 | 22050 | 850 | 15790 | 18743 |

Keep the existing −5.200579569706381 dB source gain in the bank plan.
The two index 3 records retain their first 739 and 961 packed frames
exactly. The shared record for index 543 keeps its directory name and
uses the louder dry take at all three velocities. The velocity 80 source
with the same extension still missed three tail limits. In program 97,
percussion pad 9, set decay to 99 so the sample continues past Note Off.
This is the sole program control change.

The aligned image SHA-256 is
`c40033b7bafe83c1c05eac1cfaabbbcbaaf100e510b6eaefd206d27b32eb0b2d`.
It has 2,268 bytes free. Compared with `ab9e0173`, exactly three PCM
records change, affecting eight targets without changing coverage.

### Tuned drum pads in programs 38 through 99

For each unassigned drum pad 2, 3 or 7 with a unique indexed candidate,
require both tuning scan correlations to reach 0.96. Record the 20
selected pads with `preset_capture.py --profile dry --dry-tunes` at
velocity 80, with a 1,050 ms gate and two-second windows. Compare this
single sparse manifest to the archived effects-bypassed captures with
`fit_pad_mix.py --dry-targets-only --consensus`. The option matches the
complete program, layer, pad, note and velocity tuple. It retains all
repeats and flags missing observations, including requests with unusable
dry takes.

Nineteen pads give one level and pan pair within 0.12 dB. For program
96 drum pad 7, repeat the dry and bypass captures at 48, 80 and 112
with 2.4-second windows. Only velocity 112 gives a unique gain fit.
Velocity 48 fails the waveform comparison and velocity 80 gives no
gain candidate. Treat its controls as provisional. Use attack 0 and
decay 99 for this replay.

| Program | Drum pad | Index | Level | Pan | Tune |
| --- | ---: | ---: | ---: | ---: | ---: |
| 38 | 2 | 87 | 99 | 50 | +3 |
| 39 | 2 | 136 | 99 | 50 | +10 |
| 39 | 7 | 477 | 77 | 23 | -4 |
| 46 | 2 | 97 | 99 | 50 | +2 |
| 56 | 2 | 98 | 95 | 50 | +1 |
| 62 | 2 | 78 | 98 | 50 | +1 |
| 65 | 2 | 79 | 92 | 50 | +1 |
| 66 | 2 | 98 | 95 | 50 | +1 |
| 69 | 3 | 120 | 78 | 49 | -1 |
| 72 | 2 | 75 | 99 | 50 | +5 |
| 85 | 2 | 139 | 99 | 50 | -3 |
| 86 | 2 | 134 | 99 | 50 | +2 |
| 87 | 2 | 128 | 99 | 50 | +1 |
| 90 | 2 | 74 | 99 | 50 | +2 |
| 92 | 3 | 155 | 99 | 50 | +1 |
| 94 | 2 | 79 | 90 | 50 | +3 |
| 95 | 3 | 113 | 99 | 50 | -6 |
| 96 | 3 | 159 | 99 | 50 | +7 |
| 96 | 7 | 69 | 57 | 23 | +3 |
| 99 | 7 | 477 | 70 | 50 | +3 |

The aligned image SHA-256 is
`43de6d7227af4df57c25ec3dc9e2f43e2795f636473e9961af6e9d24f7664f35`.
All 999 packed sample records are byte-identical to image `c40033b7`.
The 20 new assignments affect 60 velocity targets. Of 8,100 targets,
6,423 have explicit playable mappings, 1,437 lack assignments, 111
lack a layer and 129 use provisional shared PCM. There are 2,268
bytes free.

The first replay of program 87 revealed that S128V080 and S128V112
still used the diagnostic gain. Apply the same −5.200579569706381 dB
source correction used for the earlier factory assignments to those
two records. The aligned image SHA-256 becomes
`b8c3a8440484ed473e6ebdb01297bef17bcb1dd3e4e1bb7d38fea2f5311186ea`.
The sample comparison identifies only the three velocities of program
87 drum pad 2 as affected. Coverage and remaining space are unchanged.

### Stereo extension of short drum anchors

Use `pad_source.py --anchor-ms` with the original velocity 80 indexed
dry recordings. For indices 97 and 98 add `--stereo`. Both channels
share one onset and resampling grid. Fit the two interpolation sequences
separately and align the planar PCM endpoints together. Use 13.464995931538521
dB before the bank correction, retaining the original additional
0.38107004010391854 dB on index 74. Keep the bank source gain at
−5.200579569706381 dB on these six records.

| Index | Channels | Stored Hz | Source interval (ms) | Prior frames | New frames | Old ending replaced (frames) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 74 | 1 | 7950 | 665 | 3715 | 5288 | 4 |
| 87 | 1 | 11025 | 700 | 4588 | 7718 | 1 |
| 97 | 2 | 11025 | 760 | 4588 | 8380 | 2 |
| 98 | 2 | 11500 | 680 | 4211 | 7821 | 2 |
| 136 | 1 | 9425 | 670 | 2989 | 6315 | 1 |
| 159 | 1 | 14800 | 415 | 3924 | 6143 | 1 |

The old and extended packed samples match bit for bit up to the last
few frames shown. All one-shot endpoints and loop entries are zero.
Every looped record is byte-identical to image `b8c3a844`.

Keep the stereo source for S557V112 and pack its channel average.
The two channels have correlation 0.99999675 and differ in level by
0.00292 dB or less. The RMS difference between the packed mono signal
and the original channels is −88.62 dBFS. This saves 49,544 bytes.

This first extension produces image `be7a02dd`. For the revised bank,
keep the same source lengths and rates. Use velocity 112 at 10.54219191111337
dB for indices 87 and 136, which had excessive energy in the quiet ends
of the velocity 80 recordings. Retain their directory names and layer
selection. Increase the source gain on D074V080 by 0.13 dB to balance
the attack and the loss in the 200–250 ms window. Set the source gain
of both S557 records to −5.200579569706381 dB, removing the previous
diagnostic calibration. Set decay to 99 on program 49 drum pad 3 and
program 78 percussion pad 1 so both samples play through Note Off.

The revised aligned image SHA-256 is
`846ec58cd7c0b29118332144d49567fdcd2964f8a0d5ad58626ac958ac4687dc`.
Eight records differ from `b8c3a844`, affecting 27 mapped targets in
nine programs. There are 1,708 bytes free. The remaining 991 records
are byte-identical. The assignment count stays at 6,423 of 8,100.

Apply a 276-frame raised-cosine fade to the end of D098V080 with
`tail_fade_frames`. This spans 24 ms on both channels at 11,500 Hz.
Increase only S557V112 by 0.36 dB to bring its quiet tail within
tolerance while retaining the note RMS margin. These changes affect
eight targets and leave all 997 other records unchanged. The resulting
image SHA-256 is
`5d6fd6ffb99e467fb6f9cdeea26c6735b53412222cb404bb53571bb050286742`
with 1,708 bytes free.

### Percussion controls from short attacks

For unassigned percussion pads with a unique indexed candidate and
both tuning scan correlations at or above 0.96, capture dry references
at the estimated pitch. Use velocity 80, a 1,050 ms gate and 2,400 ms
windows. Compare both 16-pad sessions against the archived bypass
recordings with `fit_pad_mix.py --dry-targets-only --consensus`.

For rapidly fading percussion, repeat with `--short-attack`. This fits
a constant gain in two consecutive 20 ms windows at the reference pitch.
It retains the fractional alignment search, per-channel threshold,
0.995 correlation requirement and 0.12 dB gain tolerance. A solution
must satisfy both windows. Use it only to propose level and pan. Score
the whole note including the late tail in the independent replay.

The ordinary 60 ms windows give 22 unique fits. All 22 agree with the
short windows, which add nine candidates. Use attack 0 and decay 99.
The first aligned image SHA-256 is
`2298575b499619d5132ea12f026e0e6cb5e54f7408ac65d6b0a0a17fb262a3d9`.

Program 37 percussion pad 5 needs a separate check. The initial dry
onset detector fired 2,420 frames before the onsets in two archived
bypass captures. Aligning both comparisons to the later event suggested
level 87 and pan 56. Two fresh pairs recorded at velocities 80 and 112
with 1,050 ms gates and three-second windows independently confirm
those values with the ordinary 60 ms fit at −2 semitones.

| Program | Percussion pad | Index | Level | Pan | Tune | Gain windows (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 00 | 5 | 430 | 99 | 58 | +0 | 20, 60 |
| 00 | 6 | 412 | 99 | 50 | +0 | 20, 60 |
| 37 | 4 | 210 | 98 | 42 | +0 | 20, 60 |
| 37 | 5 | 185 | 87 | 56 | -2 | retake |
| 37 | 6 | 479 | 86 | 50 | +0 | 20 |
| 38 | 3 | 521 | 94 | 59 | -6 | 20, 60 |
| 38 | 4 | 530 | 99 | 42 | -12 | 20, 60 |
| 38 | 12 | 529 | 62 | 83 | -12 | 20, 60 |
| 41 | 9 | 543 | 80 | 36 | +6 | 20, 60 |
| 47 | 9 | 570 | 94 | 50 | -2 | 20, 60 |
| 47 | 10 | 483 | 74 | 50 | -1 | 20, 60 |
| 50 | 5 | 429 | 91 | 57 | +0 | 20, 60 |
| 56 | 1 | 415 | 80 | 38 | +1 | 20, 60 |
| 58 | 5 | 434 | 65 | 56 | +0 | 20 |
| 61 | 12 | 438 | 55 | 83 | +0 | 20 |
| 62 | 6 | 424 | 94 | 50 | +0 | 20, 60 |
| 63 | 1 | 415 | 72 | 38 | +1 | 20 |
| 66 | 1 | 415 | 67 | 38 | +1 | 20 |
| 66 | 5 | 434 | 66 | 56 | +0 | 20 |
| 66 | 6 | 424 | 87 | 50 | +0 | 20, 60 |
| 67 | 1 | 415 | 77 | 38 | +1 | 20, 60 |
| 71 | 1 | 413 | 68 | 37 | +0 | 20, 60 |
| 72 | 10 | 480 | 80 | 50 | -2 | 20, 60 |
| 77 | 10 | 480 | 88 | 50 | -2 | 20, 60 |
| 81 | 5 | 434 | 61 | 56 | +0 | 20 |
| 82 | 9 | 529 | 94 | 36 | -5 | 20, 60 |
| 86 | 9 | 532 | 63 | 36 | -5 | 20, 60 |
| 90 | 1 | 433 | 89 | 38 | +0 | 20 |
| 90 | 5 | 429 | 71 | 56 | +3 | 20 |
| 91 | 12 | 512 | 77 | 83 | +7 | 20, 60 |
| 93 | 6 | 412 | 99 | 50 | +0 | 20, 60 |
| 99 | 4 | 511 | 99 | 50 | -1 | 20, 60 |

The 32 assignments span 23 programs and 22 distinct multisample indices.
The aligned image SHA-256 is
`957c91f850a3ba498048716ac11a4c6bd1348049c4333ea25d72cee3e008b43e`.
All 999 sample records match image `5d6fd6ff` byte for byte. Of 8,100
targets, 6,519 are mapped, 1,341 lack assignments, 111 lack layers
and 129 have provisional shared PCM.

D412V080 ends early on percussion pad 6 in programs 00 and 93. Refit
the original velocity 80 indexed dry source with `pad_source.py` using
`--anchor-ms 206 --rate 9425 --gain-db 13.464995931538521`. Preserve
the −5.200579569706381 dB source correction. The mono record grows
from 1,105 to 1,943 frames. This changes only six velocity targets.
The aligned image SHA-256 becomes
`a26205ab5206411879a7140a2fe3ac15f5beac199c6d0e801e604efaa1102648`
with 32 bytes free.

### Extending six percussion sounds in the full image

Compare against `a26205ab` with `program_coverage.py --sample-baseline`.
For each longer one-shot with the same name, channel count and stored
rate, `sample_changes.extensions` reports the old and new frame counts
and the number of consecutive identical frames from the start across
all PCM planes. A difference in either byte on any channel ends the
prefix. This check uses the packed records after gain and alignment.

Fit the original indexed dry sources with `pad_source.py --anchor-ms`.
The digits following V give the source velocity. Use gains of
17.90184113628376, 13.464995931538521 and 10.54219191111337 dB for
48, 80 and 112 respectively. Retain the additional 0.6841696038876753
dB on D185V080. Keep the existing −5.200579569706381 dB source correction
in the plan and use `--stereo` for all three index 570 sources.

| Record | Stored Hz | Interval (ms) | Old frames | New frames | Identical prefix |
| --- | ---: | ---: | ---: | ---: | ---: |
| D185V080 | 22000 | 1810 | 36654 | 39820 | 36651 |
| D430V080 | 4450 | 280 | 963 | 1247 | 962 |
| D430V112 | 4450 | 280 | 963 | 1247 | 961 |
| D433V080 | 4450 | 235 | 740 | 1047 | 739 |
| D480V080 | 28900 | 380 | 9135 | 10982 | 9131 |
| D511V080 | 30300 | 275 | 5033 | 8333 | 5030 |
| D570V048 | 12500 | 525 | 4577 | 6564 | 4575 |
| D570V080 | 17600 | 570 | 7324 | 10033 | 7321 |
| D570V112 | 12000 | 660 | 5594 | 7921 | 7918 |

Pack the channel means of S557V048 and D131V080 while keeping the stereo
recordings locally. Their channel correlations are 0.999978 and 0.999991.
The RMS differences from the original packed stereo channels are −86.95
and −87.93 dBFS respectively. This saves 56,396 bytes. The trial image
SHA-256 is `2d1920695adc4022cdd2ac7cc48854ef4d93cd050fbde3e2022039232788c7db`.
It has 9,960 bytes free and 988 unchanged sample records, including every
loop. All sample endpoints and loop entries are zero.

The retained image restores D131V080 in stereo and preserves the drum
settings of programs 15 and 16. Keep S557V048 in mono. Set decay from
0 to 99 for percussion pad 5 in programs 10, 17, 28, 73 and 98,
percussion pad 10 in 53, 71 and 76 and drum pad 12 in 79 and 80.
The resulting SHA-256 is
`43909c844be48ba7f31307cbe8353114a7d65125c610392a0afdeaf9c9ad5d65`.
The image has 262 bytes free. The nine extensions retain all but the
last one to four frames of each original one-shot exactly. The other
989 sample records are unchanged after accounting for the mono mix.

### Drum assignments with a short decay search

Start with `43909c84`. Select unassigned drum pads with one indexed
candidate and correlations of at least 0.90 in both tuning scan windows.
Re-record these 46 pads at the estimated tuning with velocity 80, a
1,050 ms gate and dry controls. Group them by the last active 50 ms
bin of the archived bypass strike. Use windows of 1,950, 2,200, 3,400
and 8,300 ms for bin ends up to 500, 1,250, 2,600 and 8,000 ms.

Use `fit_pad_mix.py --dry-targets-only --layer drum --consensus` on
the four dry manifests and corresponding archived bypass observations.
Run it separately at the default window, with `--short-attack`, with
`--fit-decay` and with `--short-decay`. Preserve every candidate.
Take a pad only when the union of the four consensus lists contains
one distinct set of level, pan, tune and decay controls. Leave seven
pads with no fit and three with conflicting or multiple fits open.
In particular, program 62 pad 4 admits both decay 49 and 50.

The 220 ms decay search estimates a slope after checking for a common
waveform. A fast decay can already change the first 60 ms enough to
fail that check. The short decay search first aligns dry and observed
strikes at their recorded pitch with 1/16-frame resolution. Apply
each active code from 1 to 98 to the aligned dry signal at Attack 0,
using the existing firmware loss model. Remove each window's mean
after applying the envelope. Require both channels in both 60 ms
windows to reach −80 dBFS, correlation at least 0.995 and gain within
0.12 dB of the same level and pan pair.

The method column gives the duration of each of two constant-gain
windows in ms. “120 decay” denotes the full short decay interval.
Use decay 99 for constant-gain candidates. This choice requires a
separate check after Note Off. All added pads use attack 0, filter
frequency 99, main output, no mix EQ and no effect send.

| Program | Drum pad | Index | Level | Pan | Tune | Decay | Method |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 00 | 10 | 369 | 78 | 41 | -1 | 99 | 60, 20 |
| 38 | 5 | 196 | 89 | 24 | +2 | 99 | 60, 20 |
| 39 | 11 | 390 | 80 | 61 | +1 | 99 | 60, 20 |
| 41 | 4 | 184 | 42 | 23 | +0 | 99 | 20 |
| 41 | 11 | 373 | 62 | 77 | +0 | 99 | 20 |
| 45 | 4 | 186 | 65 | 40 | +0 | 99 | 20 |
| 45 | 12 | 377 | 72 | 63 | +1 | 99 | 60, 20 |
| 46 | 11 | 380 | 77 | 65 | +0 | 99 | 20 |
| 48 | 4 | 184 | 35 | 33 | +1 | 99 | 20 |
| 48 | 10 | 351 | 63 | 39 | +0 | 99 | 20 |
| 50 | 4 | 217 | 77 | 23 | +0 | 25 | 120 decay |
| 57 | 5 | 205 | 74 | 24 | +0 | 35 | 120 decay |
| 61 | 5 | 205 | 71 | 24 | +0 | 35 | 120 decay |
| 61 | 11 | 374 | 37 | 61 | +0 | 99 | 20 |
| 64 | 5 | 205 | 85 | 24 | +0 | 35 | 120 decay |
| 66 | 11 | 389 | 90 | 61 | +0 | 99 | 20 |
| 68 | 10 | 343 | 74 | 29 | -1 | 99 | 60, 20 |
| 73 | 12 | 377 | 65 | 50 | +1 | 99 | 60, 20 |
| 77 | 4 | 184 | 44 | 33 | +0 | 99 | 60, 20 |
| 77 | 5 | 210 | 75 | 33 | +0 | 99 | 60, 20 |
| 78 | 7 | 539 | 99 | 23 | +1 | 99 | 60, 20 |
| 78 | 8 | 529 | 99 | 50 | -3 | 99 | 60, 20 |
| 78 | 9 | 575 | 99 | 76 | +12 | 99 | 60, 20 |
| 78 | 12 | 576 | 82 | 60 | -3 | 99 | 60, 20 |
| 79 | 2 | 124 | 70 | 50 | +2 | 99 | 60, 20 |
| 82 | 2 | 127 | 99 | 50 | +1 | 99 | 60, 20 |
| 85 | 8 | 534 | 68 | 35 | -4 | 99 | 60, 20 |
| 85 | 11 | 526 | 90 | 50 | +4 | 99 | 60, 20 |
| 86 | 11 | 401 | 99 | 61 | +1 | 99 | 60, 20 |
| 88 | 8 | 527 | 94 | 50 | -12 | 99 | 60, 20 |
| 88 | 9 | 549 | 65 | 76 | -1 | 99 | 20 |
| 88 | 11 | 521 | 68 | 46 | +1 | 99 | 60, 20 |
| 94 | 6 | 207 | 46 | 33 | +2 | 99 | 60, 20 |
| 94 | 10 | 347 | 80 | 39 | -1 | 99 | 60, 20 |
| 94 | 12 | 354 | 84 | 59 | -2 | 99 | 60, 20 |
| 98 | 6 | 459 | 80 | 24 | +0 | 99 | 20 |

The new assignments span 23 programs and 31 multisample indices.
The aligned image SHA-256 is
`321fd01d927fd3e43db541fc8fb2e4b0928d70981a5e731a94a5314c6b222eeb`.
All 999 sample records are unchanged. The image has 262 bytes free.
Across 100 programs, 6,627 targets are mapped, 1,233 have no explicit
assignment, 111 lack a layer and 129 have provisional shared PCM.
These counts describe mapping coverage only.

### Lead-in and level checks on three reused records

With `program_coverage.py --sample-baseline`, inspect
`sample_changes.shortenings` for one-shots whose frame count falls
without a change of name, rate or channel count. Align the packed
records at their ends. Report the exact number of matching trailing
frames across all channels. The absolute PCM16 peak before that
suffix in the old record includes any frames touched by the new
zero crossing. This comparison can distinguish a quiet lead-in edit
from a change throughout the waveform. It does not infer which
end the editor intended to cut.

Use the [short decay bank](#drum-assignments-with-a-short-decay-search)
as the baseline. A pad's envelope runs through the recorded lead-in.
For the two fast envelopes, estimate the expected level change from
the elapsed player frames removed at tune zero. With a Q15 step of
`floor(rate * 32768 / 43403)`, choose cuts close to whole player
frames so the interpolation phase barely changes. Keep the end
positions, source rates, channels and gains. Rebuild with
`--zero-crossings` and compare both packed planes where present.

| Record | Start frame | Q15 step | Player frames removed | Decay | Predicted gain (dB) | New frames | Exact suffix | Old prefix peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D205V080 | 211 | 29292 | 236.039 | 35 | 0.416 | 25634 | 25630 | 9 |
| D217V080 | 141 | 22875 | 201.980 | 25 | 0.698 | 30616 | 30615 | 6 |

The start frames are zero-based positions in the original WAV files.
Use the existing `decay_loss` estimate before rounding the envelope to
its eight-frame updates. Pads with decay zero provide a control for
the same edits without the falling envelope.

For J0015952, used by both indices 122 and 124, apply the diagnostic
to factory header correction from firmware 1.02. The ratio of gain
table entries 84 and 98 is 14630/26624. Set `source_gain_db` to
−5.200579569706381 without changing the sample interval.

The trial SHA-256 is
`b6347e661a8c8b6472257ea1e46e0a1c0a86674aa1d19cd272606d06951500b7`.
It leaves 1,388 bytes free. Only three of 999 sample records change.
All loops remain byte-identical. Every channel starts and ends at zero
and every loop entry is zero. The program tables in the plan and all
8,100 coverage rows are unchanged.

For the second trial, extend both held sources using `pad_source.py`
and the same indexed dry velocity 80 references. Set
`--gain-db 13.464995931538521` on both and preserve the existing
−5.200579569706381 dB plan correction and the new start frames.
Fit D205V080 with `--anchor-ms 745 --rate 38800 --stereo` and
D217V080 with `--anchor-ms 1250 --rate 30300`. Use the entire new end
of each file. Keep the four fast decay pads. Change drum pad 6 from
decay 0 to 99 for index 205 in programs 03, 54, 55, 57, 59, 61, 64
and 67 and index 217 in 14, 19, 20, 24, 50 and 66.

| Record | First trial frames | Extended frames | Exact prefix | Changed earlier frames | Maximum change (PCM16) |
| --- | ---: | ---: | ---: | ---: | ---: |
| D205V080 | 25634 | 28695 | 25593 | 8 | 12 |
| D217V080 | 30616 | 37733 | 30612 | 4 | 15 |

Store J0015952 as the channel mean and preserve its original stereo
WAV locally. The first trial's two channels correlate at 0.999999.
The RMS difference between the packed mono and stereo signals is
−90.11 dBFS. The additional space covers both tail extensions.
The aligned image has 2,004 bytes free and SHA-256
`ec30b6d099fd4c0423a9725da4555d3586adf5e73133d4c11b8b410188a5e9fc`.

### Restoring early drum and percussion assignments

Start from `ec30b6d0`. For programs 00–09, 10–18 and 19–28, rerun
`fit_kit_levels.py` on the final dry index matches with firmware 1.02.
Check the match digest in each level report. The three reports reproduce
all gain-compatible assignments with 0.05 dB table tolerance and
0.10 dB assignment tolerance. Of 137 open drum and percussion pads,
39 have no compatible index, 32 have two, two have three and 64 have one.
For the 64 single-index pads verify both WAV hashes in every contributing
match. There are 49 pads with one match, three with two and twelve with
three. One matching index alone does not establish the pad controls.

Use `tools/fit_pad_mix.py --all-windows --dry-targets-only --consensus`
on the new tuned dry references and the archived bypass captures.
The method field distinguishes constant gain in two 60 ms or two 20 ms
windows and active decay over 120 or 220 ms. Each mode retains its
own rejected comparisons. Pool the options from all windows for each
observed WAV digest before intersecting across matched observations.
A repeated analysis of one strike contributes one observation.

There are 67 bypass observations for 64 pads, including second takes of
05 percussion 11, 06 drum 10 and 12 drum 10. All 268 comparisons match
the four individual runs. Sixteen pads have no fit. Program 07 percussion
12 admits decay codes 68 through 72 at level 83, pan 31 and tune +1.
Leave those seventeen pads unchanged in this image.

For the other 47 pads require a single control tuple. Both fixed gain
methods agree on 24 pads. The 20 ms method adds 20 pads and the short
decay fit adds three. Use attack zero, decay 99 for constant gain and
the measured code for active decay. Keep all other pad fields as in the
[previous assignment pass](#drum-assignments-with-a-short-decay-search).
The table lists window lengths in milliseconds.

| Program | Layer and pad | Index | Level | Pan | Tune | Decay | Method |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 01 | drum 4 | 184 | 34 | 32 | +0 | 99 | 20 |
| 01 | percussion 1 | 413 | 99 | 38 | +0 | 99 | 60, 20 |
| 02 | drum 4 | 174 | 50 | 24 | +0 | 99 | 20 |
| 02 | percussion 1 | 413 | 99 | 34 | +0 | 99 | 20 |
| 03 | drum 4 | 172 | 80 | 23 | +0 | 99 | 20 |
| 03 | drum 5 | 205 | 80 | 24 | +0 | 30 | 120 decay |
| 03 | percussion 1 | 415 | 71 | 38 | +1 | 99 | 20 |
| 03 | percussion 8 | 409 | 65 | 21 | -4 | 99 | 20 |
| 04 | drum 4 | 175 | 88 | 23 | +0 | 99 | 20 |
| 04 | percussion 5 | 434 | 74 | 56 | +0 | 99 | 20 |
| 04 | percussion 8 | 409 | 65 | 21 | -4 | 99 | 60, 20 |
| 05 | drum 5 | 210 | 84 | 33 | +0 | 99 | 20 |
| 05 | percussion 10 | 481 | 96 | 50 | -3 | 99 | 60, 20 |
| 06 | drum 6 | 192 | 75 | 24 | -1 | 99 | 60, 20 |
| 06 | drum 10 | 343 | 71 | 29 | -1 | 99 | 60, 20 |
| 06 | drum 11 | 375 | 68 | 61 | +1 | 99 | 20 |
| 06 | drum 12 | 355 | 68 | 60 | +4 | 99 | 60, 20 |
| 06 | percussion 8 | 409 | 68 | 58 | -4 | 99 | 60, 20 |
| 08 | percussion 8 | 458 | 74 | 21 | +2 | 99 | 60, 20 |
| 09 | drum 5 | 205 | 78 | 24 | +0 | 30 | 120 decay |
| 09 | percussion 5 | 434 | 86 | 56 | +0 | 99 | 20 |
| 09 | percussion 8 | 409 | 62 | 21 | -4 | 99 | 60, 20 |
| 10 | drum 6 | 248 | 89 | 50 | -3 | 99 | 60, 20 |
| 10 | drum 10 | 344 | 98 | 50 | +3 | 99 | 60, 20 |
| 11 | drum 7 | 338 | 99 | 50 | +3 | 99 | 60, 20 |
| 11 | drum 10 | 365 | 92 | 33 | +3 | 99 | 60, 20 |
| 12 | drum 10 | 350 | 83 | 29 | -5 | 99 | 60, 20 |
| 12 | percussion 1 | 413 | 97 | 38 | +0 | 99 | 20 |
| 12 | percussion 8 | 409 | 76 | 60 | -4 | 99 | 60, 20 |
| 14 | percussion 8 | 460 | 84 | 61 | -4 | 99 | 60, 20 |
| 15 | drum 4 | 227 | 75 | 33 | +0 | 99 | 20 |
| 17 | drum 6 | 463 | 88 | 41 | -8 | 99 | 60, 20 |
| 18 | drum 9 | 539 | 87 | 50 | -6 | 99 | 60, 20 |
| 19 | percussion 8 | 409 | 65 | 65 | -4 | 99 | 60, 20 |
| 20 | drum 3 | 110 | 68 | 50 | +0 | 99 | 20 |
| 20 | percussion 1 | 415 | 65 | 38 | +1 | 99 | 20 |
| 20 | percussion 8 | 409 | 68 | 63 | -4 | 99 | 60, 20 |
| 20 | percussion 12 | 438 | 55 | 83 | +0 | 99 | 20 |
| 21 | drum 1 | 21 | 95 | 50 | +0 | 37 | 120 decay |
| 21 | percussion 5 | 429 | 71 | 56 | +0 | 99 | 20 |
| 22 | percussion 8 | 409 | 57 | 60 | -4 | 99 | 60, 20 |
| 24 | percussion 1 | 415 | 77 | 38 | +1 | 99 | 20 |
| 24 | percussion 8 | 409 | 67 | 21 | -4 | 99 | 60, 20 |
| 27 | drum 2 | 121 | 92 | 50 | +2 | 99 | 60, 20 |
| 28 | drum 2 | 140 | 89 | 50 | +2 | 99 | 60, 20 |
| 28 | percussion 3 | 429 | 74 | 59 | +0 | 99 | 20 |
| 28 | percussion 12 | 464 | 80 | 29 | +0 | 99 | 20 |

This change covers 23 drum pads and 24 percussion pads across 22
programs and 32 indices. All 999 packed sample records and all 635
multisamples are unchanged. The bank leaves 2,004 bytes free and has
SHA-256 `11a610fb2b53b21f2e60861d26a516b1b05ad8acd04481feaed21bc3b92e6097`.
Of 8,100 targets, 6,768 are mapped, 1,092 have no explicit assignment,
129 use provisional shared PCM and 111 lack a bass layer.

#### Distinguishing adjacent decay codes

Use the [hardware comparison](qualification-log.md#direct-decay-comparisons)
to resolve two ambiguous assignments. Set attack zero on both and
retain the other fields from the preceding pass.

| Program | Layer and pad | Index | Level | Pan | Tune | Decay |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 07 | percussion 12 | 499 | 83 | 31 | +1 | 70 |
| 62 | drum 4 | 186 | 65 | 33 | +0 | 50 |

The resulting bank has SHA-256
`670f35b5f54bce2cef255580aefaccc965e7abfcf7e5227bc6465a3536c56bc5`.
These two pads account for all six mapping changes from `11a610fb`.
The grid now has 6,774 mapped targets and 1,086 without an explicit
assignment. Shared PCM and missing layer counts are unchanged.

#### Recovering seven one-shot tails

Start with `670f35b5`. Store the rounded channel mean of `J0056912` at
the original 43,403 Hz for all 37,419 frames. Keep the stereo source.
The two packed channels correlate at 0.9999982. With
`program_coverage.py --sample-baseline`, inspect
`sample_changes.mono_reductions` for replacements with matching length,
rate and loop position. Here the maximum difference from the original
mean is 0.5 PCM16 counts. Across both channels the peak error is 8
counts and RMS error is 1.7053 counts (−85.67 dBFS). This frees 74,838
PCM bytes for the longer tails.

Rebuild the following mono anchors with `pad_source.py --anchor-ms`.
Use the velocity in the name and the existing dry take except for
458. Its old 1,600 ms gate is too short. Record 458, 192, 460, 401
and 338 dry at velocity 80 with a 3,200 ms gate and a 4,550 ms window.
Use only take 458, SHA-256
`b29eb5dc53df58e270b3cbe2eac7375ad7ec5fb308cc99e7d94c3c544eb38052`.
Its aligned attack correlations with the earlier recording are 0.999917
and 0.999766.

| Anchor | Hz | Anchor ms | Preparation gain dB | Old frames | New frames |
| --- | ---: | ---: | ---: | ---: | ---: |
| D192V080 | 31600 | 1510 | 13.464995931538521 | 40009 | 47716 |
| D192V112 | 22000 | 2040 | 10.766307587721378 | 42486 | 44880 |
| D338V080 | 13500 | 950 | 13.464995931538521 | 11666 | 12826 |
| D343V048 | 22000 | 1090 | 18.165294640658687 | 21276 | 23980 |
| D350V080 | 22000 | 3170 | 13.590578704725887 | 54254 | 69739 |
| D458V080 | 16200 | 1900 | 13.544816934832528 | 23751 | 30780 |
| D460V080 | 5200 | 910 | 13.786954274309991 | 2944 | 4732 |

Keep the plan gain at −5.200579569706381 dB. The intermediate image
has SHA-256 `36883866ebe082930dccbebc69e22dcc330b1fc23611030de3fb5daeccf3a1a4`.
For the six reused sources the old packed prefix matches up to the
last zero to six frames. Retain the original programs and layers for
the [gate comparisons](qualification-log.md#one-shot-tails-at-three-gate-lengths).

For the final image raise the plan gain of D192V112 by 0.45 dB.
Set the J0056912 layers of 442 to level 75 and those of 444 to 89.
Keep 441 at 75 and D444V112 at 99. Change decay from 0 to 99 on
percussion pad 7 in programs 06, 12, 14 and 69, percussion pad 11 in
18, percussion pad 2 in 29 and 85, drum pads 7 and 12 in 51 and drum
pad 12 in 99. This lets those hits ring after a short MIDI note.

The result has SHA-256
`4a5040aa62c731e05b254a86b04684a171a247e983bf75f5c9259a635e8192d2`
and 308 bytes free. All 999 records have zero endpoints on each
channel. Loop starts are zero and looped records are unchanged.
All 8,100 mapping rows match the starting image.

### Combining sound and pad evidence for programs 29–36

Start from `4a5040aa`. Rebuild the dry index matches with
`match_preset_audio.py` using the velocity-80 identification takes and
all available velocity-48 and velocity-112 dry checks for these eight
programs. Use the 0.995 waveform threshold and feed the combined report
to `fit_kit_levels.py` with the original firmware and 0.05 dB table
tolerance. This gives a 0.10 dB assignment tolerance.

For each open drum and percussion pad, rank the tuning using the dry
and longest usable effects-bypassed velocity-80 takes. Of 62 open pads,
60 exceed 0.75 attack correlation. Use this screen only to choose which
tunings to record. Leave percussion pad 11 in programs 32 and 34 out.
Fit each new tuned take at its recorded pitch with the four fixed
windows and 0.12 dB gain tolerance.

Pass the level report to `fit_pad_mix.py` with `--kit-levels`,
`--all-windows --dry-targets-only --consensus`. The report records
the SHA-256 of the level evidence. Both reports must use the same
firmware. Join by program, layer and pad. The `assignment_candidates`
list requires one compatible sound index and one common set of controls
across all observed bypass strikes. A missing fit for any strike excludes
the pad. Stock observations and bass assignments do not enter this list.

| Program | Layer and pad | Index | Level | Pan | Tune | Decay | Method |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 29 | drum 5 | 227 | 60 | 50 | +0 | 99 | 20 |
| 29 | drum 8 | 534 | 94 | 50 | -7 | 99 | 60, 20 |
| 29 | percussion 6 | 424 | 98 | 50 | +0 | 99 | 20 |
| 30 | percussion 8 | 409 | 64 | 21 | -4 | 99 | 60, 20 |
| 31 | drum 2 | 141 | 99 | 50 | +1 | 99 | 60, 20 |
| 31 | drum 11 | 361 | 90 | 61 | +1 | 99 | 20 |
| 31 | percussion 5 | 429 | 79 | 56 | +0 | 99 | 20 |
| 31 | percussion 8 | 409 | 71 | 21 | -4 | 99 | 60, 20 |
| 32 | percussion 8 | 409 | 50 | 21 | -4 | 99 | 60, 20 |
| 32 | percussion 12 | 464 | 60 | 83 | +0 | 99 | 20 |
| 33 | drum 4 | 175 | 85 | 23 | +0 | 99 | 20 |
| 33 | percussion 5 | 434 | 83 | 56 | +0 | 99 | 20 |
| 33 | percussion 8 | 409 | 82 | 21 | -4 | 99 | 60, 20 |
| 34 | percussion 8 | 409 | 64 | 64 | -4 | 99 | 60, 20 |
| 34 | percussion 12 | 464 | 77 | 24 | +0 | 99 | 20 |
| 35 | drum 4 | 181 | 54 | 33 | +1 | 99 | 20 |
| 36 | percussion 12 | 457 | 75 | 24 | +0 | 99 | 60, 20 |

The method column gives the successful constant-gain windows in ms.
Use decay 99 for these 17 pads. Set attack to 0, filter frequency to 99
and output, mix EQ and effect send to 0 throughout both tables. Only
the effects-bypassed signal was measured. The intermediate image has
SHA-256 `49a1818f79886dfd27c18f9d7b4cbc9b13d10b226bc8cb15df722992ccfcf648`.

Use `tools/pad_decay_capture.py OUTPUT 32 --pad 7 97 --pad 8 98 --pad 9 98`
to generate the first test plan. The two arguments after each
`--pad` give the pad number and the center decay code.

For 16 other pads, the fit identified a single sound, level, pan and
tuning, with several possible decay codes. For each pad, play the
effects-bypassed factory setting at velocities 64 and 96. Select the
pad with properties 37 and 38, temporarily set property 44 to each
test value and repeat the pair. Center the search on the 220 ms fit
and include adjacent codes in the variable decay range up to 98.
Use a 950 ms gate and 2,450 ms recording window. Store the code under
`test_decay` in each `preset-decay-test` manifest row, with JSON null
for the unedited pair.

Run `tools/compare_pad_decay.py` on each extracted manifest. Align
attacks and compare the first ten 50 ms stereo blocks, keeping channel
levels at or above −65 dBFS in the factory recording. Require at least
four channel measurements. Select the same code at both velocities
with attack correlation at least 0.995 and RMS level error below
0.03 dB and below one quarter of the next best error at each velocity.
Program 32 drum pad 8 stays open. At velocity 64, codes 98 and 97
gave 0.01597 and 0.06088 dB respectively.

| Program | Drum pad | Index | Level | Pan | Tune | Decay | Tested range |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 32 | 7 | 268 | 69 | 43 | +0 | 98 | 96–98 |
| 32 | 9 | 280 | 72 | 84 | -2 | 98 | 97–98 |
| 33 | 7 | 314 | 83 | 50 | +0 | 98 | 97–98 |
| 33 | 8 | 316 | 83 | 50 | +0 | 98 | 97–98 |
| 33 | 9 | 313 | 85 | 50 | +0 | 98 | 97–98 |
| 34 | 7 | 295 | 78 | 43 | +0 | 73 | 72–74 |
| 34 | 8 | 297 | 98 | 67 | +0 | 81 | 80–82 |
| 34 | 9 | 298 | 70 | 84 | -2 | 85 | 83–85 |
| 35 | 7 | 314 | 82 | 50 | +0 | 94 | 93–95 |
| 35 | 8 | 316 | 86 | 50 | +0 | 94 | 93–95 |
| 35 | 9 | 313 | 82 | 50 | +0 | 94 | 93–95 |
| 36 | 1 | 5 | 89 | 50 | -3 | 85 | 84–86 |
| 36 | 7 | 273 | 72 | 43 | +0 | 90 | 89–91 |
| 36 | 8 | 276 | 72 | 67 | +0 | 93 | 92–94 |
| 36 | 9 | 276 | 72 | 84 | -2 | 95 | 94–96 |

The resulting image has SHA-256
`e5f22d86bd52cafce9c25809ac334b676f1ac1268b645fa68c83142cecdb79f9`
and 308 bytes free. The 32 assignments change 96 of 8,100 mapping
rows across 100 programs, all previously unassigned. Of these pads,
22 have one dry index match and ten have three. Index 297 still uses
a single velocity range from 1 through 127. All 999 sample records,
loops and existing multisample definitions are unchanged. The grid
has 6,870 mapped rows, 990 without an explicit assignment, 129 with
provisional shared PCM and 111 missing a layer. See the
[independent comparisons](qualification-log.md#independent-pad-checks-for-programs-2936).

### Checking reference gain and short records in programs 31 and 34

Run `tools/audit_drum_gain.py` with firmware 1.02, the extended
index 297 diagnostic ROM (`79b3fd46`) and `e5f22d86`. Compare the
packed kit 00 headers. The drum reference changed from 84 to 98,
corresponding to 14,630 and 26,624 in the firmware gain table. The
tool reports layers with identical slot settings, voice modulation
controls and packed sample records across the two images. It ignores
directory relocation and excludes bass voices.

The 17 matching drum records are candidates for investigation.
An unchanged record alone does not establish its calibration history.
For D297V080 the earlier velocity-to-start experiment used the old
reference and the independent program 34 comparison measured a
5.10 dB excess. Set its `source_gain_db` to
`20 log10(14630 / 26624)`, or −5.200579569706381 dB. Preserve the
22,255 Hz source, all 34,939 frames and start depth 6.

Refit D141V080 and D361V080 from the original velocity-80 dry sources
with `pad_source.py --anchor-ms` and 13.464995931538521 dB before
applying the plan gain. Use mono and aligned zero crossings.

| Record | Rate Hz | Anchor ms | Frames | Plan gain dB |
| --- | ---: | ---: | ---: | ---: |
| D141V080 | 19000 | 295 | 5606 | −5.200579569706381 |
| D361V080 | 32900 | 1340 | 44086 | −5.380579569706381 |

For 361 the first trial at 38,800 Hz retained the first 37,466
frames of the previous sample. Its first 50 ms exceeded the measured
level by 0.74–0.76 dB. The final fit uses 0.18 dB attenuation across
the source to reduce the note error while preserving the envelope.
The lower rate also fits the extended record without reducing any
mapped stereo sample to mono.

Set `channels` to 1 for D225V048 and D226V048. Both are absent from
the current preset grid. The channel correlations before conversion
were 0.999896 and 0.999968. Averaging saves 9,394 and 8,622 bytes.
In the intermediate image `d1e1bb0f`, the
conversion alone produced nearly identical planes.
The maximum difference from either original plane is seven PCM16
units and the RMS error is below 1.96 units for both records.

Three direct comparisons of 226 showed a repeatable 0.505 dB excess
in both the initial stereo image and the intermediate mono image.
Subtract a further 0.505 dB from the plan gain for D226V048 alone.
The combined channel and level change gives a maximum difference of
219 units and an RMS difference of 27.224 units from the stereo image.

The aligned image has SHA-256
`53bb7fde9aad0f4d2d74d111fcca3f59d27e57f2fa928b3bbe969d742466ce52`
and 306 bytes free. Only the five named records changed. All looped
records are byte-identical, all 999 records retain zero endpoints and
the 8,100 mapping rows are unchanged. Nine rows now use revised PCM.

### Adding 36 pads in programs 37–99

Start with the aligned image from #364. Of 205 unassigned drum and
percussion slots in this range, 189 had enough signal to rank tuning
using archived dry and bypassed strikes at velocity 80. Keep 176 with
attack correlation above 0.75. Filter to the 50 with a unique index
under the archived kit gain constraints.

Recompute the 12 contributing kit level reports from firmware 1.02
and their original match reports. Check the source hashes. Repeat the
sound search on the 54 archived dry strikes for these pads against
the current indexed recordings at a minimum correlation of 0.995.
With the same gain tables and 0.10 dB tolerance all 50 indices agree.

Record each pad dry again at its estimated tuning with a 1,050 ms gate.
Fit level and pan over 60 and 20 ms and test decay over 220 and 120 ms
against the bypassed presets. Ten pads have no solution and four have
multiple solutions. Excluding two additional short observations of
drum pad 10 in programs 69 and 95 leaves the same 36 assignments.
Both programs have complete longer recordings.

Use the selected kit assignments and firmware hash as the levels file.
Run `fit_pad_mix.py` with `--dry-targets-only --all-windows --consensus`
and `--kit-levels`. Keep a copy of the input plan in the output directory
so its relative paths still resolve.

```sh
python3 tools/assign_factory_pads.py base.json fits.json levels.json rom-plan.json
```

The tool checks the levels digest and reconstructs the consensus and
assignment list. It packs both plans with aligned PCM and requires
exactly three newly mapped velocities per edit across the 100 programs.
It rejects existing slots and changes to packed sample records.

Here 25 drum and 11 percussion slots use 29 indices across 22 programs.
Method lists matching window lengths in milliseconds. A gain fit alone
leaves the bypass plan at decay 99. Only program 59 drum pad 5 has
a measured decay in this group.

| Program | Layer and pad | Index | Level | Pan | Tune | Decay | Method |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 39 | drum 4 | 175 | 91 | 23 | +0 | 99 | 20 |
| 47 | percussion 11 | 421 | 62 | 67 | +2 | 99 | 60, 20 |
| 48 | drum 6 | 202 | 35 | 33 | +1 | 99 | 60, 20 |
| 48 | percussion 10 | 480 | 99 | 50 | +1 | 99 | 60, 20 |
| 51 | drum 8 | 550 | 79 | 50 | +0 | 99 | 60, 20 |
| 53 | percussion 11 | 478 | 94 | 50 | +2 | 99 | 60, 20 |
| 59 | drum 5 | 205 | 80 | 24 | +0 | 35 | 120 decay |
| 68 | drum 6 | 192 | 89 | 24 | -1 | 99 | 60, 20 |
| 68 | drum 11 | 375 | 68 | 61 | +1 | 99 | 60, 20 |
| 69 | drum 10 | 343 | 74 | 29 | -1 | 99 | 60, 20 |
| 69 | drum 11 | 375 | 68 | 61 | +1 | 99 | 60, 20 |
| 69 | drum 12 | 355 | 77 | 60 | +4 | 99 | 60, 20 |
| 74 | drum 11 | 388 | 84 | 50 | +1 | 99 | 60, 20 |
| 74 | drum 12 | 356 | 89 | 50 | +1 | 99 | 60, 20 |
| 77 | percussion 11 | 422 | 90 | 69 | +2 | 99 | 60, 20 |
| 80 | drum 2 | 126 | 95 | 50 | +3 | 99 | 60, 20 |
| 80 | drum 4 | 227 | 62 | 46 | +1 | 99 | 20 |
| 82 | drum 12 | 567 | 83 | 38 | +1 | 99 | 60, 20 |
| 82 | percussion 6 | 550 | 80 | 50 | +0 | 99 | 60, 20 |
| 82 | percussion 8 | 526 | 53 | 21 | -4 | 99 | 60, 20 |
| 83 | percussion 11 | 422 | 94 | 39 | +0 | 99 | 60, 20 |
| 84 | drum 10 | 400 | 99 | 29 | -1 | 99 | 60, 20 |
| 86 | drum 9 | 539 | 74 | 83 | +3 | 99 | 60, 20 |
| 86 | percussion 2 | 529 | 76 | 23 | -4 | 99 | 60, 20 |
| 88 | drum 12 | 530 | 99 | 60 | -4 | 99 | 60, 20 |
| 89 | drum 11 | 389 | 85 | 61 | +1 | 99 | 20 |
| 91 | drum 2 | 122 | 90 | 50 | +8 | 99 | 60, 20 |
| 91 | percussion 8 | 529 | 61 | 21 | -4 | 99 | 60, 20 |
| 91 | percussion 10 | 539 | 90 | 70 | +2 | 99 | 60, 20 |
| 92 | drum 2 | 125 | 86 | 50 | +2 | 99 | 60, 20 |
| 92 | drum 12 | 539 | 98 | 60 | -2 | 99 | 60, 20 |
| 94 | percussion 10 | 480 | 89 | 50 | +2 | 99 | 60, 20 |
| 95 | drum 5 | 255 | 69 | 34 | -3 | 99 | 60, 20 |
| 95 | drum 10 | 350 | 84 | 29 | -5 | 99 | 60, 20 |
| 95 | drum 12 | 405 | 63 | 59 | +3 | 99 | 60, 20 |
| 96 | drum 10 | 259 | 45 | 29 | -2 | 99 | 60, 20 |

The aligned ROM has SHA-256
`fce9326ef155bc152cabea3f723e41342fde50e7fae5e4935654edd4c95aea81`
with 306 bytes free. All 999 sample records are unchanged.
The grid now has 6,978 mapped rows, 882 without explicit assignments,
111 missing velocity layers and 129 with shared PCM.

#### Correcting the two sources for index 126

Program 80 drum pad 2 exceeded the hardware attack by 5.14–5.27 dB
on both channels across all three velocities. This is consistent with
the earlier reference gain discrepancy for index 297. Apply the same
`source_gain_db` of −5.200579569706381 dB to S126V080 and S126V112.
The first record serves velocities 48 and 80 and the second serves 112.
No other slot in the current grid selects these two records.

The updated image has SHA-256
`84225a1c345c04d79fc7160f6693fab7b1146eab03652abe5cbd0fa436e937fa`.
Only those two packed samples changed. All 8,100 mapping rows and
the 306 bytes of remaining space are unchanged.

### Extending six drum sounds in programs 68–89

The aligned `84225a1c` bank left 306 bytes free. Extending the 13
one-shots below at their previous rates would cost about 396 kB.
Use `program_coverage.py --sample-baseline` to compare the packed
recordings and mapped rows. The new `one_shot_rate_changes` list
reports both rates, frame counts, duration change in milliseconds
and signed PCM bytes saved, including all channels. It excludes looped
sources and directory overhead. A lower rate can still cost space
when retaining a longer tail.

Record indices 192, 355, 356, 388, 389 and 400 dry in kit 00 on
drum pad 1 at velocities 48, 80 and 112. Use a 3,600 ms gate and
4,700 ms window. At the 13 source velocities the first 60 ms correlate
with the original dry recordings at 0.9964 or better. The second 60 ms
reach 0.9718 or better. The absolute attack level differences stay
below 0.012 dB.

Refit with `pad_source.py --anchor-ms`. Use the new takes wherever
the previous gate leaves less than 10 ms after the requested interval.
Keep the channel count, the plan gain and the velocity assignments.
Estimate initial gain from the RMS of the previous source WAV over
a 250 ms fit excluding its last 50 frames. After comparing with the
250 ms gate recordings, adjust the fit gains for indices 355, 356,
388 and 389. The table gives final gain before the plan adjustment.

| Record | Input | ms | Hz | Frames | Gain dB |
| --- | --- | ---: | ---: | ---: | ---: |
| D192V080 | new | 1850 | 31600 | 58460 | 13.467292955146707 |
| D192V112 | archive | 2370 | 22000 | 52140 | 10.766355225590114 |
| D355V048 | new | 1870 | 20500 | 38334 | 18.35865013057548 |
| D355V080 | archive | 2550 | 22000 | 56100 | 13.66731243091259 |
| D356V048 | new | 1730 | 23200 | 40136 | 18.55761098651471 |
| D356V080 | new | 2070 | 23200 | 48024 | 14.178503416631736 |
| D356V112 | archive | 2420 | 23200 | 56144 | 10.961367309039884 |
| D388V048 | new | 2070 | 22000 | 45540 | 17.97788589329275 |
| D388V080 | archive | 2400 | 25600 | 61440 | 13.480434562255882 |
| D388V112 | archive | 2570 | 25600 | 65792 | 11.149154006134102 |
| D389V048 | archive | 970 | 18400 | 17849 | 19.001841136283762 |
| D389V080 | new | 1840 | 18400 | 33856 | 14.260514865104986 |
| D400V080 | new | 1900 | 22000 | 41800 | 13.689447534126755 |

The extended records cost 328,714 bytes. Four other sources save
338,326 bytes at new rates without changing their channel counts.
Use the same source WAVs and set the plan rates as follows.

| Record | Previous Hz | New Hz | PCM bytes saved |
| --- | ---: | ---: | ---: |
| S306V080 | 45744 | 22740 | 69570 |
| S306V112 | 45744 | 15000 | 92232 |
| S317V080 | 44318 | 22095 | 81772 |
| S317V112 | 44318 | 19697 | 94752 |

For both 317 sources use the reference gain correction of
−5.200579569706381 dB. The earlier 250 ms comparison measured a
5.19–5.27 dB excess in the first 60 ms. Set the first selected frame
of S317V080 to 173. Retain the original end frame.

The velocity-dependent start is quantized. Estimate the number of
steps for velocity `v` and depth `d` using `q = (127-v)*d // 127`
and `steps = q*q // 2`, with about 43.4 source frames per step.
For 306, reducing the depth from 5 to 4 changes the predicted
difference between velocities 48 and 80 from four steps to two.
For 317, reducing depth from 9 to 5 changes it from eight to four.
The 173-frame trim compensates for the original four steps at
velocity 80. These settings target the sampled velocities only.

Set decay from 0 to 99 on drum pad 11 of programs 19, 20, 21, 32,
43, 50, 77 and 87, drum pad 7 of program 23 and drum pad 9 of
program 48. With decay 0 those recordings lost the release after
note-off. The [paired hardware comparison](qualification-log.md#paired-tests-of-the-six-extended-drum-sounds) tests the
new settings with longer gates.

The resulting aligned image has SHA-256
`f4640e760bf6a1624a74d40bfe4d3b6b8ce1c80f8c8e7e9bba2efe23fb0d9393`
with 9,918 bytes free. All 8,100 mapping rows remain identical.
The 17 modified records affect 57 mapped rows. All 999 records have
zero endpoints and all looped records are unchanged.

#### Linked gain curves for index 389

Use the fitted gains above, followed by the adjustments below. Supply
one `--gain-point MS DB` argument per column to `pad_source.py` in
increasing order. The first point must be at 0 ms. Interpolate in dB
on the stored frame grid, hold the last value through the end and
apply the same gain to both channels. Check for PCM16 overflow before
writing. The original plan gain still applies when building the ROM.

| Source | 0 ms | 30 ms | 80 ms | 130 ms | 180 ms | 280 ms | 480 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D389V048 | 1.65 | 1.65 | 0.45 | −0.25 | −0.55 | −0.80 | −0.95 |
| D389V080 | 1.95 | 1.95 | 0.75 | 0 | −0.25 | −0.45 | −0.72 |

Rebuilding these two WAVs from the dry takes with the CLI reproduced
both hashes exactly. The resulting ROM has SHA-256
`cdecde6ae545802f4be81677238e5ddabc1f5d0012522423f8f7504d9b97ed1e`.
Only these two packed records changed relative to `f4640e76`.

### Drum pad 11 in programs 53, 55, 57, 67 and 73

Compare dry note 51 with indexed strikes in the same program and
slot at velocities 48, 80 and 112. Lower tuning by 12 semitones and
hold for 3 s to separate decay differences. Use the following options
on each dry manifest with the matching indexed takes in the corpus.

```sh
python3 tools/match_preset_audio.py "$CORPUS" "$DRY" --layer drum \
    --same-program --require-index 371 --require-index 376
```

The command retains the best score per required index for every
strike, including scores below the normal 0.995 cutoff. It fails if
either comparison is absent. Keep the rejected comparison in program
57 at velocity 48. Index 371 scored 0.993668 on decay versus 0.995175
for 376. Three fresh factory strikes with repeated indexed controls
then matched both indices. Across the 18 factory strikes, aligned
50 ms audible windows differed from the corresponding indexed takes
by at most 0.188 dB. Neither candidate consistently led.

Keep both IDs in `shared_pcm_pads` and use 376 for playback. Fit
level, pan and tuning on the bypass recording at velocity 80 with a
0.12 dB tolerance, including a separate dry +1 take for program 73.

| Program | Level | Pan | Tune |
|---:|---:|---:|---:|
| 53 | 74 | 59 | 0 |
| 55 | 77 | 61 | 0 |
| 57 | 77 | 61 | 0 |
| 67 | 87 | 61 | 0 |
| 73 | 60 | 50 | +1 |

Start from `cdecde6a`. Copy all three layers of 376 to 371 and omit
D371V080 from the packed image. Retain the source takes locally.
Rebuild D376V080 from indexed take SHA-256
`6f1a91dcd4fabc6f36e9b5a0ccdb88528cd09b7b65ccda10dc2b1ab282c4062a`
using `pad_source.py --stereo --rate 33000 --anchor-ms 1540 --gain-db 13.52437339826203`.
Add `--gain-point 0 0 --gain-point 1375 0 --gain-point 1450 -0.65`
to trim the late tail equally on both channels. Set decay to 99 for
all seven programs including 15 and 59, previously at 0. Keep the
plan gain of −5.200579569706381 dB. The fitted stereo sample
grows from 35,182 to 50,821 frames per channel. The aligned ROM
`4afc9ff5cbf25b659572638ae861472e2069423518c993aa79fbd135c0a807e6`
has 71,216 bytes free. Its coverage report lists 6,978 mapped cases,
144 shared PCM cases, 867 unassigned cases and 111 missing layers.

### Paired controls for the remaining single-index pads in programs 37–99

From the aligned `4afc9ff5` bank, select the 29 unassigned drum and
percussion pads with one gain-compatible index in the archived search.
Record note velocity 112 twice, first with the preset mix and then
with dry controls at the estimated tuning. Disable master effects in
both sessions. Use a 1,300 ms gate and 2,550 ms window. Repeat the
observation for program 63 with 5,100 ms to retain its tail. Repeat
ten pairs at velocity 80 with an 850 ms gate and 1,700 ms window.

For fast decays the second 60 ms window can fall below the analysis
floor. Keep the full attack for alignment and compare adjacent shorter
intervals on the same stereo grid. Run each duration separately.

```sh
for ms in 20 30 40
do
  python3 tools/fit_pad_mix.py "$firmware" --dry "$dry" --observed "$bypass" \
    --short-decay --decay-window-ms "$ms" --consensus --kit-levels "$levels" \
    > "$local/decay-$ms.json"
done
```

Combine the takes with the four standard fits from `--all-windows`
before applying `pad_consensus`. Keep alternative fits for the same
observed WAV together. Intersect the results across distinct strikes.
Sixteen pads have unique controls and no unmatched observations.

For drum pad 4 in programs 59 and 61, the shorter comparisons recover
level and pan but leave six decay candidates per pad. On hardware,
reload each program, bypass master effects and strike once unedited.
Then select the same pad and change only property 44 before each
strike, from 47 through 53. Use velocity 112 and a 550 ms gate.
Align each override to the unedited take. Compare channel RMS in four
20 ms windows, retaining reference levels above −70 dBFS. Decay 50
has RMS errors of 0.0061 and 0.0052 dB respectively. The next closest
values have errors of at least 0.0579 dB.

For percussion pad 12, sweep 65–73 at velocity 112 with a 1,250 ms
gate. Compare the first sixteen 20 ms windows. Program 93 gives
0.0018 dB at 70 and at least 0.0976 dB for other codes. Program 85
has poor attack correlation at 69 and 72 on the initial pass. Reload
the program and test 68, 69, 70, 69, 68, 70. Both strikes at 69
give at most 0.005 dB error and both adjacent settings exceed 0.10 dB.

Program 64 drum pad 11 has only 376 in the archived gain search.
On repeating the same-program index comparison, both 371 and 376
pass at velocities 80 and 112. At velocity 48, both attacks exceed
0.998 but the decay scores fall to 0.956 and 0.977. Mark this pad as
shared PCM with both possibilities, using the existing shared layers
and 376 for playback. The original ID remains unresolved.

Build the following intermediate ROM with attack 0, filter frequency
99, main output, mix EQ 0 and effect send 0. The slots are in panel
order within each layer. Preserve all packed PCM from `4afc9ff5`.

| Program | Layer | Pad | Index | Level | Pan | Tune | Decay |
|---:|---|---:|---:|---:|---:|---:|---:|
| 38 | percussion | 8 | 539 | 88 | 21 | 5 | 99 |
| 43 | drum | 6 | 207 | 39 | 24 | 0 | 99 |
| 46 | drum | 6 | 207 | 47 | 40 | 0 | 99 |
| 51 | percussion | 12 | 464 | 79 | 46 | 0 | 99 |
| 52 | drum | 12 | 364 | 44 | 72 | 0 | 99 |
| 59 | drum | 4 | 172 | 80 | 23 | 0 | 50 |
| 61 | drum | 4 | 172 | 71 | 23 | 0 | 50 |
| 63 | drum | 12 | 379 | 82 | 60 | 0 | 99 |
| 64 | drum | 11 | 376 | 89 | 61 | 0 | 99 |
| 64 | percussion | 11 | 422 | 99 | 39 | 0 | 99 |
| 79 | drum | 4 | 220 | 72 | 23 | 0 | 30 |
| 79 | percussion | 11 | 422 | 78 | 69 | 0 | 99 |
| 81 | drum | 3 | 130 | 94 | 47 | 0 | 99 |
| 82 | drum | 8 | 539 | 74 | 60 | 1 | 99 |
| 85 | percussion | 12 | 465 | 99 | 50 | 0 | 69 |
| 89 | drum | 10 | 368 | 73 | 29 | -2 | 99 |
| 92 | percussion | 11 | 422 | 84 | 39 | 0 | 99 |
| 93 | percussion | 12 | 499 | 80 | 50 | 1 | 70 |
| 98 | drum | 11 | 462 | 92 | 61 | 1 | 99 |
| 98 | percussion | 11 | 422 | 83 | 76 | 0 | 99 |

The aligned intermediate ROM has SHA-256
`c67124bf5569e3feb1768275b43613da4ffad414eb62878592e50cf216cd0211`.

Confirm the two short drum decays and two percussion decays at velocities
64 and 96. Include both pads with unresolved decay in program 58. Use
the following plans with separate local output directories.

```sh
python3 tools/pad_decay_capture.py "$local/c58" 58 --pad 10 95 --pad 12 94 --radius 2
python3 tools/pad_decay_capture.py "$local/c59" 59 --pad 4 50
python3 tools/pad_decay_capture.py "$local/c61" 61 --pad 4 50
python3 tools/pad_decay_capture.py "$local/c85" 85 --layer percussion --pad 12 69
python3 tools/pad_decay_capture.py "$local/c93" 93 --layer percussion --pad 12 70
```

Run `compare_pad_decay.py` on the extracted manifests. For programs
59 and 61 the default 50 ms windows yield only two audible channel
measurements per velocity. Use `--short` to compare ten 10 ms windows
starting at the attack. Interpolate the unedited reference at the
measured sixteenth-frame offset. Keep the original −65 dBFS floor,
four-measurement minimum and both velocity checks.

| Program | Pad | Decay | RMS error at 64 (dB) | RMS error at 96 (dB) |
|---:|---:|---:|---:|---:|
| 58 | 10 | 95 | 0.0022 | 0.0021 |
| 58 | 12 | 95 | 0.0024 | 0.0072 |
| 59 | 4 | 50 | 0.0054 | 0.0057 |
| 61 | 4 | 50 | 0.0083 | 0.0076 |
| 85 | 12 | 69 | 0.0034 | 0.0086 |
| 93 | 12 | 70 | 0.0135 | 0.0029 |

### Extended tails for indices 172 and 379

Start from `c67124bf`. Restore the later stereo frames from the dry
captures below with `pad_source.py --stereo`. Use the specified
`--rate`, `--anchor-ms` and `--gain-db` values. Both intervals end
before note-off. Apply zero-crossing alignment at build time.

| Record | Rate (Hz) | Anchor (ms) | Fit gain (dB) | Frames per channel | Plan gain (dB) |
|---|---:|---:|---:|---:|---:|
| D172V080 | 40103 | 375 | 13.464995543880836 | 15040 | −4.820579569706381 |
| D379V080 | 16200 | 3550 | 13.513633575162132 | 57509 | −5.200579569706381 |

The dry WAV hashes in table order are
`38e4da2eb2e06ccccc9d0be7986d9470e2d68d8ec32d51ee3dce81b6eeedf23f`
and `da230d7ea29976c547d9cc430f40d9098c5c3054d398ecd5525ec10a27def734`.
For D220V080 retain the existing source and set plan gain to
−4.740579569706381 dB.

For 379 the velocity 48 and 80 dry takes have attack and decay
correlations of 0.99990 and 0.99977 with an attack gain difference
of −4.426 dB. After alignment and gain adjustment, the first 1,500 ms
differ by at most 0.365 dB per channel in 50 ms windows. Use the
longer velocity 80 source in all three layers. Omit D379V048 from
the packed ROM, retaining its local capture. Set decay 99 on all
eleven drum pads using 379. The aligned image has SHA-256
`6a112f94da0f7ddcce27cc6dff093883728e6f34882b946e108bfd911091be39`.

Finally add program 58 drum pads 10 and 12 with decay 95, tuning 0
and the other common controls above. Use index 347, level 85, pan 29
for pad 10 and index 354, level 77, pan 60 for pad 12. This changes
only that program in the plan. The resulting aligned ROM has SHA-256
`047696836617dc4cf5e6a25677bf77b0d90aecfd8628568cd3716f9977a8623d`
and 30,232 bytes free. Across 8,100 cases there are 7,041 mapped,
147 shared PCM, 801 without an explicit assignment and 111 missing
velocity layers. All 66 newly assigned cases were previously unassigned.

### Shared drum records in five additional programs

Start with aligned ROM `04769683`. Select the five unassigned pads with
two gain-compatible indices in the all-velocity kit level report
`62d2fe732eb076b2992a477ece91462a95e7558e4738d2d25ccbe5c0ee0701ed`.
Capture the effects-bypassed preset and the dry pad at the indicated
tune at velocity 112 with a 2,100 ms gate and a 3,600 ms window.

| Program | Drum pad | Possible indices | Level | Pan | Tune |
|---:|---:|---|---:|---:|---:|
| 38 | 6 | 216, 218 | 70 | 24 | 2 |
| 47 | 12 | 404, 406 | 80 | 59 | 3 |
| 78 | 11 | 404, 406 | 88 | 61 | 1 |
| 88 | 10 | 404, 406 | 78 | 29 | 3 |
| 95 | 11 | 404, 406 | 73 | 33 | 0 |

Each pad has one control fit. Set attack 0, decay 99, filter frequency
99, main output, mix EQ 0 and effect send 0. Keep the input and output
plans in the same directory.

```sh
python3 tools/fit_pad_mix.py "$FIRMWARE" --dry "$TUNED" --observed "$BYPASS" \
    --dry-targets-only --all-windows --consensus --kit-levels "$LEVELS" > fits.json
python3 tools/assign_factory_pads.py base.json fits.json "$LEVELS" rom-plan.json --include-shared
```

The default still requires a single ID. With `--include-shared`, keep
every candidate ID and use the lowest for playback. The packed records
must match byte for byte, including tuning and all layers. The tool
rejects the entire update on a mismatch. The new aligned ROM has SHA-256
`9b9890adffbbc58195c9db112376e82a6c49990c899a0d5bb2d0def68dca7ac8`
with unchanged sample records and 30,232 bytes free. The 8,100 cases
include 7,041 mapped, 162 shared, 786 unassigned and 111 missing layers.

### Bass layers from a second indexed voice

Begin with aligned image `9b9890ad`. In a `bass_velocity.py --batch`
request, an optional `source_index` selects an existing bass layer on a
different voice at the same key. The tool compares the indexed dry
recordings at the expected velocity gain without adjusting the layer
level. The source and destination may have the same velocity when
their indices differ. The original plan must already contain each
source. The destination must have an empty slot at the requested key
and velocity. An earlier addition in the batch cannot serve as a source.

Use four requests with `anchor` 80. Supply the matching indexed
manifest for each key. The last column identifies the retained sample.

| Index | Source index | Note | Velocities | Manifest SHA-256 prefix | Sample |
|---:|---:|---:|---|---|---|
| 614 | 615 | 43 | 80, 112 | `4eb1eff8` | B615N043 |
| 614 | 615 | 52 | 80, 112 | `4507a2f2` | B615N052 |
| 623 | 624 | 52 | 112 | `4507a2f2` | B624N052 |
| 623 | 624 | 60 | 112 | `68b21c43` | B624N052 |

For example, the first request in the JSON array uses this form.

```json
{"index":614,"source_index":615,"note":43,"anchor":80,"velocities":[80,112],"manifests":["note43/extracted/manifest.json"]}
```

Run the batch next to the input plan and retain its observation hashes.

```sh
python3 tools/bass_velocity.py base.json layers.json --batch requests.json > evidence.json
```

Across both 60 ms windows the lowest correlation is 0.99877 and
the maximum channel gain error is 0.0233 dB. The velocity-48 takes
of 614 fail on both keys. Velocities 48 and 80 of 623 fail on both
keys. Leave all six lower-velocity slots open. Keep the original
root 52 for B624N052 on key 60. The three mono records retain exact
zeroes at their starts, loop entries and ends. Entry and wrap cross
zero in the same direction at frames 14,314, 10,635 and 19,736
respectively.

The aligned image has SHA-256
`5ea92a8e84ec12e13f91d16bf75b894943b96f988ed2b43f58fd5c1a16a70cc8`.
Apply decay 60 and release 18 to bass program 07, decay 64 and release
17 to bass program 10. Only those four envelope bytes change. The
result has SHA-256
`8306bb084eb742d3ae3893f1e420a0cc95823758b6e9bc91e7e6523d956643c3`.
All 997 packed sample records match the initial image by name and
content, with 30,232 bytes free. The 8,100 cases include 7,047 mapped,
162 shared, 786 unassigned and 105 missing layers.

For program 07 key 60, set `source_gain_db` to −1.15 on V614N060
and change the three B615N060 layers of index 614 from level 95
to 93. Keep index 615 intact. Comparing the complete images permits
only three layer level bytes and the mono plane of V614N060 to differ.
The one-shot retains 12,153 frames and zeroes at both ends. The
resulting image has SHA-256
`305c80878a69f0a0fba7dfdbf678445648bb4489b1398e227133fc9d94d7216b`.
The factory coverage rows and free space remain unchanged.

### Shared drum and percussion records in programs 00 through 36

Begin with aligned ROM `305c8087`. Fit the four original batches
separately because each estimates its own reference levels. Supply the
following match reports in order to `fit_kit_levels.py`.

| Programs | Match report SHA-256 | Pad and bass entries |
|---|---|---:|
| 00–09 | `0baecc89e21f9cc9810e24374d47484dd98982ccb6bdcadb7391386ad654de2e` | 250 |
| 10–18 | `1c8fb82bd08d12dbc75dc99c6ef711fd4e16c2455f0bc2671f548b951722c0c7` | 225 |
| 19–28 | `fec6bade0872aa82bacd377b11b16bcde56bb2a393b61e953ac9aac81fe58597` | 250 |
| 29–36 | `426b89d00f82c556bc03a505f015c31639e6ed4805964cea1c5242893620ed2d` | 200 |

```sh
python3 tools/fit_kit_levels.py "$FIRMWARE" "$M00" "$M10" "$M19" "$M29" > levels.json
```

The combined report lists each input digest and its programs under
`batches`. Overlapping program sets fail. For a single input the
original `matches_sha256` field remains. The combined report has
SHA-256 `d4847cbed808411c649755e05032b1a223f9a44dc8dc32ec9dc5104fcfc6ed87`.
All 925 assignments and eight reference fits match the separate runs.

Of 63 previously unassigned pads with at least one gain-compatible
index, four have candidates with distinct layer definitions. Exclude
those four. For each remaining pad use velocity 80 and the longest
usable effects-bypassed observation. Prefer a tuned dry take. Use
the original dry take at zero tuning if the estimated tune is zero.
Five pads lack the needed tuned recording. Of 54 comparisons, 32
yield a single set of controls and identical packed records across
all candidate indices. Retain both IDs on each of those pads.

Use the four fixed windows of `fit_pad_mix.py --all-windows` with
a 0.12 dB gain tolerance. Keep 128 comparison rows for the 32 pads,
regenerate their consensus with the combined kit levels, then apply
`assign_factory_pads.py --include-shared`. Use the lower index for
playback, attack 0, decay 99, filter 99, main output, mix EQ 0 and
effect send 0. Slots below count from one within each layer.

| Program | Layer | Pad | Possible indices | Level | Pan | Tune |
|---:|---|---:|---|---:|---:|---:|
| 0 | drum | 6 | 203, 204 | 48 | 41 | 0 |
| 0 | percussion | 7 | 408, 411 | 70 | 39 | 0 |
| 0 | percussion | 12 | 437, 439 | 99 | 66 | 0 |
| 1 | percussion | 7 | 408, 411 | 63 | 50 | 0 |
| 2 | percussion | 7 | 408, 411 | 68 | 38 | 0 |
| 5 | percussion | 6 | 437, 439 | 99 | 50 | 0 |
| 5 | percussion | 7 | 408, 411 | 64 | 39 | 0 |
| 7 | percussion | 7 | 437, 439 | 74 | 38 | 0 |
| 7 | percussion | 8 | 437, 439 | 71 | 59 | 0 |
| 10 | percussion | 7 | 408, 411 | 86 | 41 | 0 |
| 10 | percussion | 12 | 437, 439 | 99 | 74 | 0 |
| 11 | percussion | 7 | 408, 411 | 68 | 39 | 0 |
| 11 | percussion | 12 | 437, 439 | 99 | 73 | 0 |
| 15 | percussion | 7 | 408, 411 | 77 | 43 | 0 |
| 16 | percussion | 7 | 408, 411 | 91 | 40 | 0 |
| 17 | percussion | 7 | 408, 411 | 86 | 42 | 0 |
| 17 | percussion | 12 | 437, 439 | 99 | 63 | 0 |
| 21 | percussion | 7 | 408, 411 | 65 | 40 | 0 |
| 23 | drum | 6 | 203, 204 | 57 | 33 | 0 |
| 23 | percussion | 7 | 408, 411 | 77 | 42 | 0 |
| 24 | drum | 11 | 371, 376 | 80 | 61 | 0 |
| 25 | percussion | 7 | 408, 411 | 74 | 39 | 0 |
| 26 | percussion | 7 | 408, 411 | 65 | 39 | 0 |
| 30 | drum | 11 | 404, 406 | 78 | 61 | 1 |
| 30 | percussion | 7 | 408, 411 | 64 | 50 | 0 |
| 31 | drum | 6 | 216, 218 | 90 | 24 | 0 |
| 31 | drum | 10 | 404, 406 | 90 | 29 | 0 |
| 31 | percussion | 7 | 408, 411 | 71 | 50 | 0 |
| 32 | percussion | 7 | 408, 411 | 56 | 50 | 0 |
| 34 | percussion | 7 | 408, 411 | 66 | 41 | 0 |
| 35 | percussion | 7 | 408, 411 | 58 | 40 | 0 |
| 36 | percussion | 7 | 408, 411 | 52 | 41 | 0 |

The aligned image has SHA-256
`44d3404777e26570085b557ebdce446112de22652e4c76174ef14d768021e278`.
All packed sample records are unchanged. Across the 8,100 cases there
are 7,047 mapped, 258 shared, 690 unassigned and 105 missing layers.
The 96 changed cases were previously unassigned. The original IDs
remain unresolved.

### Correcting the end of S408V080

The dry 24 kHz mono source
`74eebc96fb2aec41c7267210b3e3776f51590ecec54b154685ae46ba1ac032db`
has a drifting local mean near the end (−6.47 signed PCM units over
1,010–1,020 ms). For this sample only, subtract a centered local mean
with a 20 ms fade starting at 950 ms. Reproduce from the 24,960 mono
frames in the original WAV using NumPy.

```python
x = np.frombuffer(frames, dtype="<i2").astype(float)
mean = np.convolve(np.pad(x, 120, mode="reflect"), np.ones(241) / 241, "valid")
mix = np.clip((np.arange(len(x)) - 22800) / 480, 0, 1)
pcm = np.rint(x - mean * mix).astype("<i2")
```

With the original WAV parameters the resulting SHA-256 is
`cf265624df639c2bd67786e6ff9e3fa994d0324fb50fa747d575acc680d9a8fd`.
Repack the same plan with aligned PCM to obtain
`5ccd2a5086fca439e5dc616a65bd73b27cf28ecbb200f273eecd79751ca49451`.
Only 1,297 PCM values changed, within zero-based frames 23,259–24,958.
Both endpoints remain zero. All directory entries, lengths, assignments
and other sample records are byte-identical to the preceding image.

### Paired controls for 27 pads in programs 00 through 36

Start from aligned image `5ccd2a50` and the four independent kit
level fits above. Use the 27 remaining pads with compatible indexed
gain and either one index or identical packed alternatives. Record
each at velocity 112, once at its proposed tuning with dry controls
and once with factory controls and master effects bypassed. Keep the
gate and observation window equal within each pair.

| Prior tail at velocity 80 | Pads | Gate (ms) | Window (ms) |
|---|---:|---:|---:|
| Through 600 ms | 12 | 850 | 1,700 |
| Above 600 through 1,200 ms | 7 | 1,150 | 2,300 |
| Above 1,200 through 2,900 ms | 8 | 1,650 | 3,700 |

Use `fit_pad_mix.py` with all three pairs of manifests, the combined
kit levels and `--dry-targets-only --all-windows --retry-short-decay
--consensus`. Keep the 0.12 dB tolerance. Retry only unmatched strikes
with adjacent windows of 20, 30 and 40 ms. Count each distinct strike
once across all fits. Fifteen pads have one fit. Nine have no fit,
including drum pad 4 in programs 06, 16, 17, 28 and 31. Leave them
unassigned. The remaining three have several compatible decay codes.

The 220 ms fit now offsets the dry signal by the measured fractional
delay in the frequency domain with zero padding. Linear interpolation
attenuated the higher frequencies. For program 28 pad 11 it suggested
level 95 and decay 85 with 0.1048 dB residual. The phase shift gives
level 91 and decay 95 with 0.0123 dB residual. Check these estimates
against direct hardware edits before resolving the ambiguity.

Use `pad_decay_capture.py` on program 28 with `--pad 11 95 --pad 12 95`
and on program 32 with `--pad 8 98 --radius 2`. The factory strikes and
temporary edits at velocities 64 and 96 identify 95 on both pads in
program 28 and 98 on program 32 pad 8. Pass these two extracted
manifests to `assign_factory_pads.py` with repeated `--decay-test`
and enable `--include-shared`. This checks the unmodified report first,
then removes only controls inconsistent with the measured decay for
the same program, layer, pad and MIDI note.

| Program | Layer | Pad | Possible indices | Level | Pan | Tune | Decay |
|---:|---|---:|---|---:|---:|---:|---:|
| 0 | drum | 11 | 371, 376 | 89 | 59 | 1 | 99 |
| 5 | percussion | 11 | 422 | 96 | 68 | 2 | 99 |
| 9 | drum | 11 | 376 | 78 | 61 | 0 | 99 |
| 10 | drum | 11 | 404, 406 | 88 | 50 | 2 | 99 |
| 12 | drum | 1 | 46 | 95 | 50 | 0 | 99 |
| 12 | drum | 2 | 137 | 94 | 50 | 0 | 99 |
| 12 | drum | 3 | 143 | 94 | 67 | -2 | 99 |
| 12 | drum | 9 | 149, 150 | 97 | 50 | -6 | 99 |
| 12 | drum | 11 | 404, 406 | 92 | 33 | 0 | 99 |
| 14 | drum | 10 | 370 | 80 | 29 | 0 | 99 |
| 17 | drum | 11 | 395 | 88 | 50 | 0 | 99 |
| 20 | drum | 10 | 370 | 68 | 29 | 0 | 99 |
| 27 | drum | 11 | 404, 406 | 90 | 61 | 1 | 99 |
| 28 | drum | 11 | 404, 406 | 91 | 61 | 1 | 95 |
| 28 | drum | 12 | 404, 406 | 98 | 60 | 0 | 95 |
| 30 | drum | 12 | 510 | 77 | 60 | 0 | 99 |
| 32 | drum | 8 | 274 | 72 | 67 | 0 | 98 |
| 36 | percussion | 6 | 550 | 75 | 50 | 0 | 99 |

The aligned trial ROM has SHA-256
`ad0c40f94164b28b22cf3e30014e749c5f2b2978c4ff7f0679dd82436db8c24a`.
The 997 sample records are unchanged. Eleven new assignments have
one compatible index and seven retain multiple identical alternatives.
The resulting grid has 7,080 mapped, 279 shared, 636 unassigned and
105 missing layer cases. These counts describe available playback.
See [hardware comparisons](qualification-log.md#paired-controls-and-extended-tails)
for the remaining audio differences.

Refit the two mono sources below with `pad_source.py` in anchor mode
at gain 13.464995931538521 dB. Use the full resulting frame ranges
in the plan. Both sources come from indexed dry velocity 80 takes.

| Sample | Rate (Hz) | Anchor (ms) | Frames | Dry take SHA-256 |
|---|---:|---:|---:|---|
| D143V080 | 16,900 | 235 | 3,973 | `88bde823f99a60787d2a9e60778908eec7fc317a58bcc8615676befd0011d3ca` |
| D395V080 | 28,900 | 790 | 22,831 | `b7000a619ba9456889811b10e94c36ed5be9acdf9e4ba14ee6c35255eb0e84cb` |

Repacking with aligned PCM gives SHA-256
`7c65f5106b93a6c1f4e7fe87f010670553e644cdfb19e8c20e31dbcc8da36f72`
with 13,780 bytes free. Only six targets use the changed records.
The mapping grid remains identical.

### Velocity-dependent pad filter in program 12

Firmware 1.02 copies the multisample byte at offset `0x121` into
runtime byte `0x0a` at `0x14c40`–`0x14c48`. At `0x1b694`–`0x1b6a8`
the voice initializer passes pad byte `0x0f`, velocity and the runtime
byte to `0xffa124be`. The function asserts on a filter code or depth
of 100, or a velocity above 127. For valid inputs it looks up a 32-bit
coefficient at `0x42f64c + 4 * index`. Integer division truncates.

```python
index = min(99, filter_frequency + velocity_to_filter * velocity**2 // 16129)
```

Use `tools/pad_filter.py plan` to create a temporary sweep for one
factory drum or percussion pad. After capture and extraction, repeat
with `compare` in place of `plan` and the same arguments. This verifies
the event list and recording digests. The first strike at each velocity
uses factory controls with effects bypassed. Subsequent groups change
only property 46 on that pad. The final program changes reload kit 00.

```sh
python3 tools/pad_filter.py plan "$curve" 12 11 20 30 40 50 60 70 80 90 99 --velocity 80
python3 tools/pad_filter.py plan "$fine" 12 11 34 35 36 37 38
```

At velocity 80, code 60 and higher agree with the fully open filter
over ten 50 ms stereo windows. Code 60 gives 0.0033 dB RMS error
and 0.99954 attack correlation. Code 50 differs by 0.757 dB.
Only depth 99 adds the required 39 steps at this velocity. The fine
sweep uniquely matches filter frequency 36 at both 48 and 80, with
0.0085 and 0.0041 dB RMS error. The effective indices at 48, 80 and
112 are 50, 75 and 99. This explains why a fit at 112 alone missed
the filter.

Starting with `7c65f510`, set program 12 drum pad 11 filter frequency
to 36. Set velocity-to-filter to 99 for both provisional alternatives
404 and 406. The measurement identifies the behavior of this pad.
The underlying factory index remains ambiguous. The other twelve
assignments use fully open filters and cannot distinguish the depths.

Extend S404V080 from 97,920 to 104,400 mono frames using the same
dry indexed take as the original shared sample. Use the local mean
correction only on this noisy tail. A centered 361-frame mean with
reflected boundaries fades in over 720 frames from 2,680 ms. Verify
the corrected WAV against SHA-256
`e854b2e03096f54feb9aa4f65c26ee4d3a88a01f82093b0e19f19de618cddea5`.

```sh
python3 tools/pad_source.py "$manifest" \
  ae2dd0e4c306518e0e8482e61355919239923634fb5584508883eaebc2c6b30b \
  "$local/S404V080.wav" --rate 36000 --frames 104400 \
  --gain-db 8.264416361832138 --tail-dc-ms 2680
```

Use the full frame range and aligned packing. Keeping three separate
velocity slots gives image
`d6a22b82e9ab1e185ad286d18a96b43184009ea938b3b34689a5d8da1ba2cdeb`.
For 404 and 406 only, replace the identical slots at 48, 80 and 112
with a single layer spanning velocities 1–127, retaining key and root
64, level 99 and the same source. This produces
`c3f321ebb47a27a5087d2bb3e3fc407fff08dd3439162c64724ca2c146066b4c`
with 544 bytes free. The 8,100 standard targets have unchanged mappings.

### Continuous velocity trial for identical drum layers

Start from the local plan for `c3f321eb`. Keep both plans in the same
directory so that relative PCM references resolve identically.

```sh
python3 tools/drum_velocity.py "$local/rom-plan.json" "$local/wide.json" \
  --dry-root build/local/captures > "$local/velocity-audit.json"
```

The audit checks the event schedule, dry controls, WAV hashes and
comparable settings for 981 strikes. The 327 selected drum records have
identical layer fields at velocities 48, 80 and 112 except for the
velocity bounds. They use fixed key 64 without velocity modulation of
start, filter or tuning. Collapse these three slots into one covering
1–127. Verify the entire aligned image against the expected slot edits,
including packed aliases, and compare all 8,100 anchor mappings.

The result is
`13efd34d809546ec514a102735d97c7f8e8deac5b3ebb19cc4720b0455900e36`.
Across the 100 programs, 299 of the indices occur on 519 drum and 778
percussion pads. This makes 160,828 additional pad and velocity pairs
addressable. Equality at three anchors cannot exclude an intermediate
switch or a different response at the extremes.

### Program level and tail trial

The program 01 percussion 4 strike at velocity 96 exposed a 5.21 dB
excess on J0055376. Apply the firmware level ratio for 84 versus 98,
`20 log10(14630 / 26624)` or −5.200579569706381 dB, to J0055376 and
D465V080. For J0055376 return to the dry 432 velocity 80 recording
`40484302913ad944114f654b86eab41ef03dbb5f982dd858f333ff619ee2bb32`.
Use frames [2112, 35187), mono, rate 43403 and net gain
8.26441636183214 dB. The two recorded channels correlate at 0.9999994.
Using their mean makes room for longer tails. Retain the separate
upper layer of 432.

For each row below run `tools/pad_source.py` on the original velocity 80
take with the indicated `--anchor-ms` and `--rate`, adding `--stereo`
for two channels. Use `--gain-db 13.464995931538521` and retain the
plan gain of −5.200579569706381 dB. Use the whole prepared file.

| Index | Anchor ms | Rate Hz | Channels | Frames | Dry SHA-256 prefix |
|---:|---:|---:|---:|---:|---|
| 1 | 850 | 4450 | 2 | 3783 | be0249964607e266 |
| 34 | 530 | 4450 | 1 | 2359 | be9db4a9d0f51fec |
| 58 | 685 | 4450 | 1 | 3049 | 0c135641f3bd0d7a |
| 76 | 370 | 11500 | 1 | 4256 | ccfe3e1bfcbcf8ee |
| 83 | 490 | 12500 | 2 | 6126 | 23d2827e0f84482e |
| 104 | 1000 | 22000 | 1 | 22000 | 2c00ada171cb0699 |
| 114 | 530 | 11500 | 2 | 6096 | e5cdc89e0532e904 |
| 201 | 470 | 22050 | 1 | 10364 | 2e2de4b6a71fcc18 |
| 472 | 580 | 9825 | 1 | 5699 | e8405bd80152e99b |
| 475 | 425 | 4450 | 1 | 1892 | 8f099d7743f3b040 |
| 478 | 470 | 30000 | 1 | 14100 | bd72446eed45734c |
| 554 | 585 | 4450 | 1 | 2604 | b645f17daa1007a6 |

In 69 programs using J0055376, archived velocity 80 strikes with a
250 ms gate still have audible energy from 300 to 350 ms. Set decay
to 99 on percussion pad 4 of these programs. Program 25 already uses
99. A byte comparison against the repacked trial before envelope edits
confirms exactly 68 changes from 0 to 99 and no other differences.
This setting models the measured response after Note Off. The original
factory value remains unknown.

The aligned image
`f238c711e58c14e4687dac5f025073e4c948674ce817bf80532225b14acc47de`
has 818 bytes free. The 14 modified PCM records affect 310 anchor
targets. The decay edits also affect velocity 112 on programs 18 and
98. See [qualification](qualification-log.md) for the hardware comparison.

### Drum tail and Note Off reconstruction

Start from `f238c711`. When rebuilding an indexed anchor, pass the
previous fitted WAV to `tools/pad_source.py --preserve-attack`.
After all corrections and before creating the output file, this
compares both 60 ms attack windows byte for byte at the storage rate.
The check includes both channels for stereo samples. A trial with the
velocity 80 gain applied to D432V112 changed 910 PCM values in the
attack and increased the rendered level by 2.93 dB. Use the gain
derived from the measured velocity 112 transfer instead.

Fit the following anchors from the dry take with the indicated SHA-256
prefix. Use `--anchor-ms` and `--rate` as listed. Pass `--stereo` for
1 and 83. Use `--gain-db 13.464995931538521` at velocity 80 and
`--gain-db 10.54219191111337` at 112. Keep the existing plan gain
of −5.200579569706381 dB and use the full prepared file.

| Index | Velocity | Dry SHA-256 prefix | Duration ms | Rate Hz |
|---:|---:|---|---:|---:|
| 1 | 80 | be0249964607e266 | 1110 | 4450 |
| 58 | 80 | 0c135641f3bd0d7a | 685 | 4450 |
| 83 | 80 | 23d2827e0f84482e | 490 | 12500 |
| 104 | 80 | 2c00ada171cb0699 | 1220 | 22000 |
| 432 | 112 | 10d92e19578f3bb3 | 660 | 7600 |
| 472 | 80 | e8405bd80152e99b | 500 | 9825 |
| 475 | 80 | 8f099d7743f3b040 | 400 | 4450 |
| 478 | 80 | bd72446eed45734c | 530 | 30000 |

Supply the following linked `--gain-point` pairs in ms and dB.
These are empirical corrections to the reconstructed decay envelope.
They do not identify the original ROM coefficients.

| Index | Points |
|---:|---|
| 1 | (0, 0), (792, 0), (810, −1.1), (846, −1.1), (865, −2), (889, −2), (907, −0.2) |
| 58 | (0, 0), (490, 0), (510, −0.8), (545, −0.8), (565, 0) |
| 83 | (0, 0), (365, 0), (400, −0.35), (438, −0.35), (455, 0.2) |
| 104 | (0, 0), (1035, 0), (1060, −1.45), (1150, −1.3) |

Set the channel count of D131V080 and D152V080 to one. Retain their
source files. The standard deviations of the original packed channels
relative to their mean are −88.2 and −88.9 dBFS respectively. This
reclaims 19,092 bytes. The first trial used 510 ms on index 472 and
the original pad decays. Its SHA-256 is
`dfcf8efac1f961679de5236db0cb7c534bf95d7ebcb9305eed97870f84f09ded`.

Apply decay 99 to the following pads. Each previously had decay 0 and
stopped early when tested with a 100 ms MIDI gate. The hardware still
had audible energy at least 150 ms after Note Off. The change models
this response without claiming the original parameter value.

| Program | Drum pads | Percussion pads |
|---:|---|---|
| 00, 02 | 1 | — |
| 24 | 1, 2 | — |
| 29 | — | 4 |
| 34 | 3 | — |
| 39 | 8 | 12 |
| 51 | 11 | — |
| 85 | — | 4, 5 |
| 89 | — | 3, 4 |
| 95 | 1 | — |
| 98 | 8, 12 | — |
| 99 | 10, 11 | — |

Verify these 18 byte edits independently before shortening 472 to
500 ms. The final aligned image is
`d4081faf873686add46ba0c946d76845afce0f3c7ff36047310efbec1dd3a0a8`
with 2,386 bytes free. All ten modified sample records have zero first
and last frames on every channel. Relative to `f238c711` they affect
74 standard targets without changing any of the 8,100 mappings.

### Preserving the tails of 368 and 574

Start with `d4081faf`. Use the original velocity-80 indexed dry take of
368 recorded with a 6.5 second gate. Fit both channels at 16,200 Hz with
`pad_source.py --stereo --anchor-ms 2435` and the original gain of
13.464995931538521 + 0.20255971051211963 dB. The first 35,000 frames
match the old source WAV before gain shaping. Keep 574 at 30,000 Hz
and use its existing mono source. Apply linked gain in dB at the
following stored times in ms, interpolating linearly between points
and holding the last value. Preserve the plan gain of −5.200579569706381 dB.

| Record | Gain points (ms, dB) | Frames before | Frames after | Identical packed prefix |
|---|---|---:|---:|---:|
| D368V080 | (0, 0), (125, 0), (180, 0.55), (1450, 0.55), (1680, 0.35) | 36,694 | 39,447 | 2,035 |
| D574V080 | (0, 0), (394, 0), (397, 1.5), (401, 1.5), (405, −2.45) | 12,483 | 12,483 | 11,831 |

With `program_coverage.py --sample-baseline`, use
`sample_changes.one_shot_refits` for changed PCM at the same length,
rate and channel count. It reports the first frame where either byte
differs on any packed plane. The extension list uses the same comparison.
Both records retain the first 120 ms exactly after gain and alignment.

To fit the extra 11,012 bytes, average the channels of D566V080 at the
original 38,453 Hz. The packed input correlation is 0.99999358. Each
mono frame differs from the previous stereo mean by at most half a
PCM16 unit. The largest difference from either channel is five units,
with RMS error 1.272 units. This saves 8,932 bytes.

Change decay from 0 to 99 for drum pad 10 in programs 02, 03, 04, 09,
23, 24, 43, 54, 55, 59, 61, 63, 64, 66, 67, 79 and 92. Program 89
already uses 99. Also change percussion pad 10 in 29 and 97 and drum
pad 11 in 90. Rebuild the PCM-only variant and verify that the final
image differs from it at exactly these 20 envelope bytes.

The aligned image is
`66db179f9ea7d2b871398ca8004d8689d830c7f5941e44da96b58d0e89aa5910`.
It leaves 306 bytes free. The three edited records start and end at
zero on every channel. They affect 93 standard targets and preserve
all 8,100 routing results.

### Short drum sample names and three overlapping bodies

The compact builder can fit three multisample bodies over the same
region when `overlap_empty_slots` is enabled. This is a packing choice
for the reconstruction. The firmware still reads 292 bytes per record.
Keep the original directory order and share identical bodies. Place
the eligible bodies first, then pack the rest using the two-body rule
above, starting in a separate region.

The first four slots may be live. Require zero bytes from slot 4
through the trailer, plus zeros at offsets 4, 8 and 14 in each live
slot. Byte 4 is zero for sample names of at most four characters.
Byte 8 follows the name field and byte 14 is the low byte of tuning.

Advance by 94, 100, 112 and 100 bytes cyclically. Each body is
halfword aligned. The first byte of every earlier inactive name that
falls inside a later live layer lands on one of the required zeros.

| Distance to later body | Position within its 18-byte slot | Earlier trailer starts at |
|---|---|---|
| 94 or 112 | 14 | 194 or 176 |
| 100 | 8 | 188 |
| 194 or 212 | 4 | 94 or 76 |

The earliest trailer therefore falls beyond the 72 live bytes.
Any three consecutive advances span at least 294 bytes.

For the image following the 368 and 574 refits, rename each drum
sample and its references to `D` plus three uppercase hexadecimal
digits. Encode four times the numeric sound ID plus the zero-based
position of the velocity in (48, 80, 96, 112). This preserves the
sorted indices. Keep bass names and all multisample names unchanged.
Remove the mono override from D566V080. Rebuild with aligned PCM.

The 626 distinct bodies now occupy 76,172 bytes, down from 105,926.
Restoring stereo costs 8,932 bytes, leaving 21,128 bytes free.
The image SHA-256 is
`f2d449a50ecead3bb651754ef4abe700e7b25288451fcfd60534a2257f293581`.
All 635 decoded voices retain their live slots, sample indices and
controls. Compare the packed headers and PCM by sorted index. The
996 unaffected records match the preceding image exactly. Sound 566
matches its stereo record from before the mono override.

### Extending percussion 464 in the short-name bank

Start from the stereo restoration image. The velocity 80 source
D464V080 has directory name D741 (4 × 464 + 1 in hexadecimal).
Recreate it from the original held dry capture with `pad_source.py`,
`--anchor-ms 500`, 40,103 Hz mono and gain 13.464995931538521 dB.
Keep the plan gain of −5.200579569706381 dB. Rebuild the complete
image with aligned zero crossings. Leave the programs untouched.

Use `program_coverage.py --zero-crossings --sample-baseline` with the
previous short-name plan. Only D741 changes. The record grows from
15,239 to 20,051 frames, retaining the first 15,218 frames exactly.
Its first and last PCM values are zero. The 9,624 extra bytes leave
11,504 free. The candidate SHA-256 is
`51b0cbab7651a49f21a58a8a864e120117c3c13a5a84d84c1fa072c343914521`.

For the second build, set decay to 99 on percussion pad 12 in
programs 01 and 30. Both previously used 0. Verify with
`--envelope-baseline` that exactly those two bytes differ from
the extended image. All 8,100 standard selections stay unchanged.
The resulting SHA-256 is
`f5ff18ceeb94f9cb7d0781144eff78109192ccb38267fe9a0ea22201b2ea1188`.

The 150 ms Note Off check identifies a third affected pad. Starting
from the second build, change percussion pad 12 in program 52 from
decay 0 to 99. Against the extended PCM image the only differences
are the three decay bytes in programs 01, 30 and 52. The SHA-256 is
`9d4dfd8a68efe610cffd657d656065d7cd5d73b70a8fe31ac16a337ac01a8ab0`.

### Five overlapping voices with two-byte names

Use the three-edit 464 bank as the starting point. Sort the 899 D
and five J directory names together and number them from zero. Use
the ASCII character C plus the quotient on division by 62 for the
first byte. For the second byte index the digits, uppercase letters
and lowercase letters in ASCII order by the remainder. Rename every
layer reference consistently. This maps D585 to L1. The directory
retains its sorted indices, including the B, S and V entries.

With compact packing and empty-slot overlap enabled, compare the
earlier layouts with this additional layout and select the smallest.
Group distinct bodies with at most three active layers and zero
bytes from slot 3 through the trailer. Require bytes 2–8 of each
slot to be zero. Group three bodies with at most two layers each,
followed by two bodies with at most three layers each. Reuse any
surplus short bodies in the last two positions. Pack the remainder
separately by the existing rules.

Advance by 52, 52, 52, 70 and 70 bytes per group. Any five advances
span 296 bytes. For the previous one through four bodies, inactive
slot names land on bytes 2, 4, 6 and 8 of a layer because each
advance is −2 modulo 18. After four advances the earliest prior
trailer starts at offset 44 or 62 in the new record. These offsets
clear its 36 or 54 active bytes respectively. Pad the last body to
292 bytes. The firmware reads full records at halfword boundaries.

The 626 distinct bodies occupy 53,312 bytes, down from 76,172.
The packing-only SHA-256 is
`4682d46b7ba3a618ed7ecf129b981a05f48c883fbdf3d946271c008dc40a1199`.
All 997 packed sample headers and PCM payloads match by sorted index.
All 635 voices retain their active slots, controls and sample indices.

### Packing around live slots and trailers

The sparse layout treats each live 18-byte layer and all four
trailer bytes as fixed. Each inactive name keeps its zero first
byte. The other inactive bytes can hold part of a neighboring
record. For each successive halfword offset, test the fixed zero
and nonzero bytes of every candidate against the previous placements.
The directory keeps its original order and shares identical bodies.

Compare the same complete sound plan with and without this option.
`31c523e5` leaves 2,544 bytes free, up from 122 in `7ba656f7`.
All PCM records, resolved layers, voice trailers and active
program pads compare exactly. Replay eight drum, percussion and
bass strikes across five factory programs with unmodified firmware
1.02. Both banks produce the same 792,805 stereo frames at 44,100 Hz
with WAV SHA-256
`d3bb0af4b3f07303a6d86cda4cc64637a478e7c3547d57fe5d9d2f516b0ee39f`.

### Joining two held takes of drum 353

Use D585 (now L1) and preserve its 35,900 Hz mono grid. Prepare
two 80-velocity dry recordings with `pad_source.prepare`, gain
13.464995931538521 dB and the anchor lengths below.

| Take SHA-256 | Anchor (ms) |
|---|---:|
| `d7def1dc8e37fc37cfb3c635fe9e4a09480bbcdfe343a16942421166b2353c9c` | 1560 |
| `bbc543d3e3d0d5705c78e6df8ecad90bb60e09fa65c5647964c04f925f601c43` | 1950 |

The second recording holds the note for three seconds. Align the
attacks by cross-correlating the first 14,000 and 13,500 stored
frames respectively. The second attack is 12 frames later. Use
`splice_tail` with offset 12, start 53,132, stop 55,286, end 69,646
and `reject_below_hz=100`. The cutoff removes low-frequency noise
from the second take only. A raised cosine links the takes from
1,480 to 1,540 ms. Keep the intermediate result in floating point.
Apply `apply_gain_curve` at (ms, dB) points (0, 0), (1550, 0),
(1640, −1), (1880, −1) and (1910, 0). Keep the original ROM gain.
The aligned record preserves 29,296 of the previous 29,298 frames
as a bit-identical prefix. Its first and last values are zero.
Set drum pad 12 decay to 99 in programs 05, 37, 71, 75 and 76.

### Adjusting the velocity-controlled start of drum 92

The two sources stay stereo. Set the start depth to 15, drum pad
2 decay to 99 in program 02 and the plan gain on both recordings
to −5.200579569706381 dB. Use the following trial ranges. The
available hardware strikes do not establish the exact low split.

| Source | Velocity | Input frames | Stored Hz | Output frames |
|---|---|---|---:|---:|
| S092V048 | 1–63 | [868, 43497) | 40364 | 42629 |
| S092V112 | 64–111 and 112–127 | [86, 59143) | 21978 | 32156 |

For velocity v and depth d compute q = floor((127 − v) × d / 127).
The skipped frames are floor(floor(q² / 2) × 434 / 10). At velocity
48 the skip falls from 2,604 to 1,736, so remove 868 leading frames.
At velocities 80 and 112 it changes from 1,041 and 86 to 520 and 0.
Remove the common 86-frame prefix. The new upper rate is the nearest
integer to 40,364 × 520 / (1,041 − 86). This keeps the relative
start time of the two anchors and recovers space for drum 353.

The combined image SHA-256 is
`0f0eca111c38e18144e55ceb46f48164995b4e1e4308cbb0d04bde62fbd172c7`.
It leaves 65,088 bytes free. The three changed samples keep their
original channel counts. Check the other 994 records byte for byte
against the packing-only image. All 8,100 standard selections match.

### Extending the upper 92 layer

The velocity 124 comparison revealed a truncated final block in
S092V112. Reopen the velocity 112 dry source with SHA-256
`48e1b89e63899ec1062cd459685e24625905379401b938187abe4af00bb4fcbe`.
Use the same onset minus 44 frames and keep the recording up to
Note Off (exclusive). At 44,100 Hz the interval is [2068, 68796).
Resample both channels to 40,364 Hz and prepend the original 86
zero frames. Round through PCM24 and multiply normalized audio by
32,768 × 3.365964998265459 before rounding to signed PCM16. This
reproduces the original gain and preserves the first 58,643 input
frames exactly.

Select [86, 61161) for the upper layer, keeping its new rate and
gain above. Rebuild with aligned endpoints. Only the S092V112
payload changes from the combined image. Both planes retain a
32,116-frame bit-identical prefix and now contain 33,255 frames.
The image SHA-256 is
`a7ab9b9998691d47c158aa3fcc64e61fdc69fb11fda9847548eab4cd55c38af4`.
The remaining space is 60,692 bytes.

### Reconstructing stereo drum 401

Start from the extended 92 bank. Keep the original two planes of
MI at 26,700 Hz and the plan gain of −5.200579569706381 dB. The
first dry take has a 1,600 ms gate. The second has a 3,000 ms gate.
Both use velocity 80 on the same indexed drum. Cross-correlation
of the first 4,000 stored frames independently in each channel puts
the second recording one frame earlier. Use the same offset in both
channels. The second take carries low-frequency drift below 20 Hz.
Remove bins through 45 Hz on that take before mixing.

Use `tools/pad_source.py` to reproduce the input WAV. The variables
below point to the two dry manifests and the previous 401 input WAV.
The output path must be new.

```sh
python3 tools/pad_source.py "$first" \
  132f822084c39afb4fd4a27954daa0d68a57a9596b86999ab547a8036e08097d \
  "$output" --rate 26700 --gain-db 13.464995931538521 --stereo \
  --anchor-ms 1550 --tail-source "$second" \
  b4c3e7ef5ce358a231f0583fd513112b565426c1a14465930ed95d5afeba147c \
  --tail-anchor-ms 2900 --splice-frames -1 14284 16154 54468 \
  --tail-cutoff-hz 45 --gain-point 0 0 --gain-point 900 0 \
  --gain-point 1400 -0.4 --gain-point 1600 -0.75 \
  --gain-point 1770 -1.35 --gain-point 1880 -1.9 \
  --preserve-attack "$previous"
```

The four splice arguments are the signed offset into the second
take, the first and exclusive last frame of the raised cosine and
the exclusive end of the output. The tool checks dry capture hashes,
instrument index, layer, velocity, note, preamp, pad and effect
settings. It reads only held audio. Apply gain in floating point
after joining the fitted anchors and round the result to PCM16.
The WAV SHA-256 is
`699cbd82383520c4d4dabe80c986c3e140475de79eda6ab36ee9dabd611dba9e`.
This interface also reproduces the earlier 353 join using its
published frame coordinates and a zero gain point at 0 ms.

With the original source files and gains, resample the following
two mono records at build time. Preserve the channel counts and
all program, multisample and effect settings. Apply zero crossing
alignment and compare with the extended 92 plan.

| Record | Stored rate before / after (Hz) | Frames before / after | PCM bytes saved |
|---|---|---|---:|
| QX | 43403 / 10851 | 32552 / 8138 | 48828 |
| QY | 43403 / 12208 | 37419 / 10524 | 53790 |
| MI | 26700 / 26700 | 13781 / 54468 | −162748 |

The new Q15 increments for QX and QY are 8192 and 9216. Compare
the common playback interval at the 43,403 Hz player reference
rate using linear interpolation. The correlations with the previous
mono records are 0.999962 and 0.999660. Their duration changes are
under 0.070 ms. This reduces bandwidth and requires separate checks
on hardware. Both MI planes retain their first 13,778 frames
exactly. All changed channels begin and end at zero.

The new image SHA-256 is
`b638bac76f0ac5c6014634571691e48062722b97024e78a0292289998beba59b`.
There are 562 bytes free. All 8,100 standard selections remain
unchanged. The three records affect 226 of these targets.

### Independent decay gains for drum 401

Use the [stereo 401 reconstruction](#reconstructing-stereo-drum-401)
with the same two dry recordings, offset, splice frames, cutoff and
nominal gain. Replace all linked gain points in that command with
the following arguments. The columns are milliseconds on the stored
PCM grid, left gain in dB and right gain in dB.

```sh
--stereo-gain-point 0 0 0 \
--stereo-gain-point 600 0 0 \
--stereo-gain-point 900 -0.5 0 \
--stereo-gain-point 1080 -1.1 -0.144 \
--stereo-gain-point 1200 -1.6 -0.24 \
--stereo-gain-point 1400 -1.76 -0.4 \
--stereo-gain-point 1450 -1.8 -0.4875 \
--stereo-gain-point 1600 -1.83488372093 -0.75 \
--stereo-gain-point 1770 -1.87441860465 -1.35 \
--stereo-gain-point 1880 -1.9 -1.9
```

Interpolate each column in dB before rounding to PCM16. The right
curve follows the previous linked gain at every breakpoint. Check
the resulting 54,468-frame WAV against a separate fit using each
channel's own breakpoints. Both produce SHA-256
`d8db08c72183b06b4dd21a3219d22c20cae4b477d06fbc165f206b0903b816c4`.

Rebuild the aligned image with the updated MI WAV and hash.
The image SHA-256 is
`ae298fdcf683a7b78c4b73ac75da101f50585dc1250c3395fee0cc0a8ef67e09`.
Exactly 4,105 bytes differ from the previous bank. Every changed
byte belongs to the left plane of MI, between zero-based frames
16,767 and 50,003 inclusive. The right plane, all four endpoint
zeros, the other records and all 8,100 standard selections are
unchanged. There are still 562 bytes free.

### Shared bass roots for programs 02 and 19

Start from the aligned image `ae298fdc`. Screen index 590 against
603 with `bass_velocity.screen_shared` at keys 43 and 52 separately.
Use dry indexed takes at velocities 48, 80 and 112, source velocity
80, source level 87 and destination level 99. The lowest correlations
in the two successive attack windows are 0.99906 and 0.99567.
The largest absolute channel error is 0.224 dB.

For each of `B603N043` and `B603N052`, set `source_gain_db` to
`20 * log10(g[99] / g[87])` using the firmware level table
(5.9178258324 dB). Append copies of the six matching layers in
index 603 to index 590 in source order, keeping level 99. Then
lower those six layers in 603 to 87 to compensate for the PCM gain.
Keep both key 60 definitions unchanged. Rebuild with aligned PCM.

The candidate SHA-256 is
`f0a2f4f45e8e5fb02726b1bf37668e0b516dd3ac03c9621133833214658f4e5c`.
It still has 562 bytes free. The 8,100 routing probes give 7,086
direct selections, 279 shared pad selections, 636 without explicit
assignment and 99 missing bass layers.

Only these two records change among the 997 samples. Both retain
zero endpoints and a zero loop entry with matching crossing direction.
The [held-note comparison](qualification-log.md#bass-programs-02-and-19-at-keys-43-52-and-60)
rejects the candidate. Keep the preceding image for playback.

### Detuned bass pairs for program 19

The [single-layer trial](#shared-bass-roots-for-programs-02-and-19)
missed two simultaneous pitches. Record dry bass indices 590 and
603 separately at keys 43 and 52, velocity 80, with a 12 s gate
and 13.75 s window. Use 510,000 frames from onset at 44,100 Hz.
Remove DC, average the channels, discard the first 70,000 frames,
apply a Hann window and zero-pad to 2²¹ points. For each of the
first five harmonics search ±0.7% around the expected frequency.
Interpolate log magnitude around the strongest local peak in 603
and the two strongest in 590. Divide each frequency by the harmonic
number. Compare the corresponding peaks in cents against 603.

| Key | Single (Hz) | Lower (Hz) | Upper (Hz) | Lower (cent) | Upper (cent) |
|---:|---:|---:|---:|---:|---:|
| 43 | 49.03256 | 48.80496 | 49.24695 | −8.0554 | +7.5534 |
| 52 | 82.41264 | 82.02818 | 82.79513 | −8.0956 | +8.0167 |

Frequencies are means over five harmonics. The cents estimates use
the upper harmonics to reduce sensitivity to the FFT bin spacing.
The two lines explain why a single source at twice the amplitude
matches the attack and loses the later beating.

Start again at `ae298fdc`. Use `bass_step.fit_detuned_pair` with
the original playback rate and the two offsets above. The helper
rounds the offsets to whole cents and searches a common tuning
correction within ±100 cents. It minimizes the larger absolute
pitch error while retaining the single voice's exact Q16 step.

| Record | Rate before → after (Hz) | Single tuning | Single step | Pair tuning | Pair steps |
|---|---:|---:|---:|---:|---:|
| B603N043 | 17763 → 17763 | 0 | 26820 | −8, +8 | 26695, 26937 |
| B603N052 | 12775 → 12790 | −2 | 19288 | −10, +6 | 19198, 19378 |

Apply the rate override to the record and single tuning to all
its layers in index 603. For each original layer of 603 at keys
43 and 52 in source order, append two copies to the three existing
layers of 590. Set their tuning to the pair values in ascending
order. Each pair plays the same record twice at level 99. Keep
the exact velocity selections 48, 80 and 112. Set bass program
19 pad 1 to decay 64 and release 23. These are fitted parameters.

With aligned PCM the resulting SHA-256 is
`355a7cee6946e904184680dcd01c3e2d63d0261f297e6ccbf3d9c8257f5c90d6`.

For the velocity range image retain only the velocity-80 pair at
each of the two new keys in 590 and change each of these four
slots to inclusive velocities 48–112. Leave key 60 untouched.
This leaves seven active slots in 590. The SHA-256 is
`6ca7da7fb3a9e945861389f30ea6c0b59443b7eb99c2bc774d65941d6d2160f6`.
Across both images all 997 sample payloads and loop points remain
byte-identical to `ae298fdc`. Only the rate field in B603N052
changes among sample records. Both images have 562 bytes free.

Exactly six of 8,100 standard targets change. Each selects the
same sample index twice, 23 at key 43 and 24 at key 52. Preserve
both entries when auditing playback. There are 7,086 direct
selections, 279 shared pad selections, 636 without explicit
assignment and 99 missing bass layers. The [hardware check](qualification-log.md#two-simultaneous-layers-for-program-19)
samples five velocities in the new range. Intermediate velocities
are inferred and velocities outside that range remain unassigned.

### Measuring doubled voices across harmonics

Start with the aligned `6ca7da7f` bank. Capture 12 s gates at
velocity 80 with 13.75 s windows on dry indexed bass channel 1.
Use indices 590, 603, 592 and 602 at key 60 and indices 592 and
602 at keys 43 and 52. All eight takes have complete releases.
Verify the indexed MIDI selection and gate with
`bass_velocity.indexed_takes`. From each detected onset take
510,000 frames, filter with `attack_audio.audible_capture`, omit
the first 70,000 frames and average the two channels.

Run `bass_sustain.detuned_partials(single, pair, frequency)` on
each pair of mono signals. The helper searches ±2% around the
first five predicted harmonics. Reject ambiguous peaks, components
below −80 dBFS and pairs separated by less than four unpadded FFT
bins. Count local maxima within a factor of two of the strongest
amplitude in each band. Require one peak in the reference and two
straddling that frequency in the candidate. Interpolate the log
magnitudes, then take the median cents offset on each side across
the returned harmonics.

| Pair / single | Key | Search center (Hz) | Harmonics | Lower (cent) | Upper (cent) |
|---|---:|---:|---|---:|---:|
| 590 / 603 | 60 | 130.87 | 1–3 | −7.96142 | 7.88624 |
| 592 / 602 | 60 | 130.82 | 1–5 | −6.03541 | 6.01443 |
| 592 / 602 | 43 | 49 | 2–5 | −6.18044 | 5.63633 |
| 592 / 602 | 52 | 82.4 | 1–4 | −6.02706 | 6.00616 |

### Bass pairs at index 592 and key 60 of 590

Replace the three exact key 60 slots in 590 with a pair using
B603N060. Replace the layers of 592 with three pairs, in key
order 60, 43, 52. For each pair write the lower pitch first.
Use the played key for both bounds and root, velocities 48–112
inclusive, no velocity pitch modulation and the levels below.
Delete B590N060 and B592N060. For the remaining single voices
retain the original velocity and key assignments and levels.
Change their layer tuning at every reference to the corresponding
record. Set `match_loop_entry` on all four records.

| Sample | Playback Hz | Single cents | Pair cents | Pair level | Packed frames | Loop |
|---|---:|---:|---:|---:|---:|---:|
| B603N060 | 24101 | 25 | 17, 33 | 99 | 14462 | 13528 |
| B619N060 | 41279 | 85 | 79, 91 | 94 | 23437 | 18797 |
| B602N043 | 35815 | −54 | −60, −48 | 95 | 46349 | 39974 |
| B602N052 | 32777 | 92 | 86, 98 | 94 | 46833 | 43058 |

For the last three records use `bass_step.fit_detuned_pair` with
the measured offsets and the previous rates 43355, 34713 and
34561 Hz. The respective single steps stay at 65462, 52414 and
52184. Matched entry moves the cut by 330 frames in B619N060
and 214 frames in B602N043. The repeat lengths stay fixed.
Set the program 28 bass pad to level 70, decay 59 and release 30.
Keep program 19 at 72, 64 and 23. These are fitted values.

For B603N060 use the dry indexed velocity-80 recording with WAV
SHA-256 `d82ec9c7aa7c13c1e6bb3cc283613264f065661be5ba5912545155cbedc689b0`.
On the 510,000-frame mono signal, `bass_period.repeat_peaks` with
start 335,000 and maximum lag 18,000 finds 10,109.01091941612
frames. Use one sixth of that interval. Call `bass_source.prepare`
with lead 24,600, both rate bounds 24448 and gain 14.105803030820947 dB.
Write the mono PCM16 WAV with SHA-256
`f478f3e840f722646ef717270e549e4dd3d64fe69fde189ed9d26e5a37c93d22`.
Retain the returned frame count and loop before zero-crossing
alignment. The independent playback rate override gives steps
36745, 36914 and 37082 for lower, single and upper voices.

The [firmware and hardware comparisons](qualification-log.md#doubled-voices-in-programs-19-and-28)
use aligned ROM SHA-256
`61723e8be5c754bcdc166a276811d2354bb068ebd78ad44afca3d2712ab16e82`.
Use this image as the next local baseline. It contains 995 samples
and leaves 166,056 bytes free. All five edited channel planes have
zeros at the start, loop entry and end. On both first entry and
wrap the preceding nonzero frame and first outgoing frame have
opposite signs and the crossing direction agrees.

Compare selections by sample name after removing the two old
records. Of 8,100 targets, twelve change in programs 19 and 28.
Six previously missing selections now play. There are 7,092
direct selections, 279 shared pad selections, 636 without explicit
assignment and 93 missing bass layers. Other velocities within
the fitted ranges are inferred between measured points.

### Joint loop fitting for high-velocity bass voices

Start from aligned ROM `61723e8b`. Record dry indices 619 and 596
at keys 43, 52 and 60 with velocity 112, a 12 s gate and a 13.75 s
window. Use 510,000 frames from onset at 44,100 Hz. On index 619
the transposed key 60 attack agrees with key 43 at 0.99795 and
0.99775 correlation, with 0.041 dB maximum channel error in the
two 60 ms windows. Key 52 reaches only 0.96533 and 0.94961.
Allocate a second sample for it.

Use `bass_period.repeat_peaks` on the channel mean after
`attack_audio.audible_capture`, with start 335,000 and maximum
lag 24,000 frames. The strongest lags for 60, 43 and 52 are
13,142.042258, 16,184.898988 and 5,351.136581 frames.
`bass_period.stable_repeat` reports stable starts at 57,330,
152,145 and 209,475. Normalize the first two lags to three
fundamental cycles each. The measured key interval is −1699.12
cents. Use −1699 cents for key 43 relative to 60.

`bass_step.fit_shared_loop` takes a root period, the inclusive
source rate range and a list of relative tuning and frequency
ratio pairs. For each reachable loop length it keeps the closest
source step. It then searches tuning corrections within ±100 cents
at the same root step, minimizing the worst pitch error over all
the voices. Include the candidate doubled pitches of index 596
from the sustained harmonic measurements in the fit.

```python
from bass_step import fit_shared_loop

period = 13142.042258 / 13
ratio = period / (16184.898988 / 6)
upper = fit_shared_loop(period, 17500, 19900, [
    (-1699, ratio),
    (-1710, ratio * 2 ** (-11.1093 / 1200)),
    (-1690, ratio * 2 ** (8.9865 / 1200)),
])
middle = fit_shared_loop(5351.136581, 10000, 11100, [
    (-10, 2 ** (-10.0165 / 1200)),
    (10, 2 ** (9.9603 / 1200)),
])
```

Fit each mono source from its own indexed velocity-112 recording
with `bass_source.prepare`. Set both rate bounds to the resulting
source rate, gain 11.183242317256187 dB and use the periods above.
Use the entire fitted WAV with the returned loop and enable
`match_loop_entry`. Override the playback rate after alignment.

| Record | Lead | Source Hz | Playback Hz | Packed frames | Loop start | Q16 steps in fit order |
|---|---:|---:|---:|---:|---:|---|
| V619N060 | 58500 | 19282 | 19184 | 25917 | 25475 | 29114, 10911, 10841, 10968 |
| V619N052 | 211000 | 10211 | 10108 | 50054 | 48815 | 15418, 15329, 15507 |

Indexed take SHA-256 values for keys 60 and 52 are
`3500c1e47c3466740c0645bfdb4b9a1f173a06eed60c50bf41f1953acee1d7e0`
and `f92be536872f9d844a5d9401c15b20ca4a49c97c9d12e22d56e1629b59d3c476`.
The fitted WAVs in the same order have SHA-256
`fad186cec8085e991c4f340fc1e0ea42a0365b151471cc68e6b4d55e41c04676`
and `5a97c29addb703c6dcdeb801284d1063cc74a949b227a80ee65527520f193e3d`.

For index 619 keep the six existing layers at 48 and 80. Append
three layers at level 98 for velocities 111–127 in key order
43, 52, 60. Use the key as both
selection bounds. On keys 43 and 60 reference V619N060 with
root 60 and tuning +10 and +9 cents respectively. On key 52
use V619N052 with root 52 and tuning +18 cents. Set the program
06 bass pad to level 72, decay 59, release 23 and filter 29.
Intermediate velocities are inferred. The key 43 boundary remains
provisional in the [hardware comparison](qualification-log.md#bass-velocity-switch-and-filter-in-program-06).

Set `source_gain_db` for both new samples to
`20 * log10(g[99] / g[98])` from the firmware level table,
1.8030024461711425 dB. This compensates for level 98 in 619
and allows a louder upper voice in 596. In index 596 retain
all five existing key 60 layers. Append the following two pairs
in order with the same 111–127 bounds. Use level 93 for the
lower pitch and 99 for the upper pitch in each pair. These
codes differ by 3.757 dB. Set program 23 bass pad level 72,
decay 59, release 24 and filter 29.

| Key | Sample | Root | Lower cents | Upper cents |
|---:|---|---:|---:|---:|
| 43 | V619N060 | 60 | −1 | 19 |
| 52 | V619N052 | 52 | 8 | 28 |

Append V619N060 before V619N052. Rebuild with aligned PCM and
retain the existing compact layout. The resulting SHA-256 is
`1696aa58c34d7c0ade1ab741032976b415c5946758b96140f71eb23ec124e5ec`.

Use this as the next local baseline. The two new records bring
the total to 997 with 14,058 bytes free. All 995 original records
are byte-identical. Both new planes start and end at zero with
matching loop entry and wrap directions. Of 8,100 standard
targets, five change from missing to mapped at velocity 112.
There are now 7,097 direct selections, 279 shared pad selections,
636 without explicit assignment and 88 missing bass layers.
See the [program comparisons](qualification-log.md#comparing-the-two-new-sources-in-programs-06-and-23)
for the remaining timing differences.

### Shared detuning in programs 18, 23 and 28

Use aligned bank `1696aa58`. Repeat the [harmonic measurement](#measuring-doubled-voices-across-harmonics)
at velocity 80 for dry indices 589 and 596, each against the
earlier separate recording of 602. Use 12 s gates at keys 43,
52 and 60. The measured pitch offsets are relative to the single
voice on each key. The three columns of pairs below are ordered
as indices 592, 589 and 596.

| Key | Program 28 (cent) | Program 18 (cent) | Program 23 (cent) |
|---:|---:|---:|---:|
| 43 | −6.18044, +5.63633 | −8.1091, +8.0131 | −10.0397, +9.9239 |
| 52 | −6.02706, +6.00616 | −7.9323, +7.8964 | −9.7930, +10.1524 |
| 60 | −6.03541, +6.01443 | −7.9475, +7.9115 | −9.8620, +10.1156 |

Fit amplitudes separately from pitch. Align 602 to the target
attack with a fractional offset, then sample the channel mean
at `(frame + offset) * 2 ** (cents / 1200)` with linear
interpolation for each measured voice. Solve the two-column
least-squares system against the target mean over frames
10,000–209,999 after onset. At keys 43 and 52 the approximate
coefficients for 589 are 1.000 and 0.659. At key 60 they are
both within 0.001 of unity. All three keys of 596 give two
coefficients within 0.001 of unity. The lowest correlation of
a fitted sum to its dry target is 0.99917.

Use `tools/bass_step.py` function `fit_shared_pairs(rate, tuning, pairs)`
with the existing single voice and the three measured pairs in
each row. Round the relative offsets to ±6, ±8 and ±10 cents.
Search common tuning from −1200 to +1200 cents, preserving the
exact Q16 step of the single voice. Minimize the largest absolute
error across all six pitches and all three pair separations.
The separation controls how quickly each pair beats. Apply the
same tuning correction to every single voice using the record.

| Key | Record | Old rate (Hz) | New rate (Hz) | Old tuning (cent) | New tuning (cent) | Single step |
|---:|---|---:|---:|---:|---:|---:|
| 43 | B602N043 | 35815 | 51091 | −54 | −669 | 52414 |
| 52 | B602N052 | 32777 | 25894 | +92 | +500 | 52184 |
| 60 | B619N060 | 41279 | 32578 | +85 | +495 | 65462 |

These rates encode playback speed in the reconstructed records.
The recording and output rate remains 44,100 Hz. Set the key and
root to the indicated note. For 589 use velocities 48–112 and
lower/upper levels 94/84, 95/85 and 95/95 in key order. For 596
use velocities 48–110 and levels 94/94, 95/95 and 95/95. Preserve
the separate layers starting at velocity 111 for 596. Remove
B589N060 and B596N060. Set bass program 18 to decay 59, release
23 and filter frequency 29. These are measured approximations.

Aligned image
`0d18833b86ce75cbd2a1ce334eb6a058526fb9c581d1438d18446d18e8cc4569`
has 995 records and 183,752 bytes free. Compare retained records
by name against `1696aa58`. Only bytes 4–5 of the three records
above change. Check zero start, loop and end samples with the
same crossing direction at loop entry and wrap. All single
voice root steps are unchanged. Fifteen standard bass selections
change in programs 18 and 23, including ten previously missing
layers. Of 8,100 routes, 7,107 are direct, 279 use shared pad PCM,
636 lack explicit assignments and 78 lack a bass layer across
16 programs. This counts selections independently of audio quality.

### Lower velocity sources for bass programs 07 and 10

Start from aligned image `0d18833b`. Capture dry index 614 at
keys 43 and 52 with velocity 48 and index 623 at keys 52 and
60 with velocity 80. Hold each for 7,400 ms at 44,100 Hz. Capture
the two adjacent velocities in each row again with a 900 ms gate.
Compare both 60 ms windows using the earlier indexed recordings
and the new takes in `bass_velocity.py`. Discard the initial 623
key 52 boundary run after a message buffer warning. The repeat
has no warning.

| Index | Keys | Low anchor | Last low | First high | High anchor |
|---|---|---:|---:|---:|---:|
| 614 | 43, 52 | 48 | 75 | 76 | 80 |
| 623 | 52, 60 | 80 | 110 | 111 | 112 |

Across both keys the within-layer tests give correlation at least
0.99866 and at most 0.0237 dB channel error. The first high
velocity against the low anchor differs by at least 4.78 dB.
These measurements support using inclusive ranges 48–75 and
76–112 for 614, 48–110 and 111–112 for 623 on these keys.
Leave the other key ranges unchanged.

For 623, compare seconds 5–7 against earlier windows of equal
length in the held mono mean. At key 52 the strongest peak up to
50,000 frames occurs at 20,338.2171 frames (38 cycles). At key
60 it is 20,227.7172 frames (60 cycles). The corresponding cycle
lengths are 535.21624 and 337.12862 frames. The stable suffixes
begin at frames 39,690 and 26,460 respectively.

Use `bass_period.compare_transposed` with seven seconds from
onset of the lower key as source. Compare the first four seconds
at key 60 using the measured ratio 535.21624 / 337.12862.
Search ±64 source frames with linear interpolation on a fixed
overlap, then refine to 0.05 frame. The offset is −44.6 frames,
correlation 0.999006 and gain +0.0260 dB over 176,359 frames.
Share the root at key 52. For index 614 compare 210 ms at key
52 against key 43 using the nominal nine-semitone ratio. The
correlation of 0.94915 and −1.4114 dB gain support retaining
separate one-shots at these keys.

Use `fit_shared_loop(20338.2171, 42000, 43403, [(800, 535.21624 / 337.12862)])`.
The 42,517 Hz source with 19,608 loop frames uses a 42,476 Hz
header and +2 cents at both keys. This gives Q16 steps 64,198
and 101,919. Preserve the two existing B624N052 high layers.
Use `bass_source.prepare` on the following dry WAV hashes
(prefixes), setting the minimum and maximum rate to the source
rate. Enable `match_loop_entry` for V623N052 and pack with
zero crossings.

| Record | Input | Lead at 44,100 Hz | Source rate (Hz) | Gain (dB) | Packed frames | Loop entry |
|---|---|---:|---:|---:|---:|---:|
| V614N043 | a8edf21c | 16,000 | 43,403 | 18.121127023148073 | 15,747 | — |
| V614N052 | 83be1238 | 11,900 | 43,403 | 18.121127023148073 | 11,712 | — |
| V623N052 | 89d283bc | 41,900 | 42,517 | 14.105803030820946 | 59,788 | 40,180 |

The first image `318cbed5` has 998 samples and 9,174 free
bytes. At level 99 the two quiet 614 sources miss the hardware
by −0.91 and −0.56 dB over the first 60 ms. At key 43 velocity
75, the hardware is still at −77.6 dBFS in the 350–400 ms
window. The initial cut attenuates that window by 3.15 dB.
Regenerate the two one-shots with the following parameters.

| Record | Lead at 44,100 Hz | Gain (dB) | Packed frames |
|---|---:|---:|---:|
| V614N043 | 18,750 | 19.031127023148073 | 18,454 |
| V614N052 | 13,000 | 18.681127023148075 | 12,794 |

Image `217cf71af12f122ffa247fc4f4a152adbed80585aa0a427ff13c424485348293`
keeps the previous 995 records byte for byte. The three additions
have zero first and last samples. V623N052 also has a zero loop
entry, with falling crossings on first entry and wrap. The bank
has 1,596 bytes free. Check each velocity from 1 to 127 at the
four revised keys for exactly one layer within 48–112 and none
outside. The six new standard routes bring direct selections to
7,113, shared pad selections to 279, missing layers to 72 and
cases without explicit assignment to 636. All other standard
routes retain the same sample names.

### Sustained transposition in bass programs 41 and 48

Start with aligned bank `217cf71a`. Record dry indices 604 and
631 at keys 43, 52 and 60 with velocity 80, a 7,400 ms gate and
2,500 ms after Note Off. Use seven seconds from detected onset.
Compare the new and archived velocity 80 references to the
archived velocities 48 and 112 using `bass_velocity.screen`.
All 28 pairs agree in both attack windows, with minimum
correlation 0.99972 and maximum channel error 0.0198 dB. Use
one layer per tested key over velocities 48–112.

| Index | Key 43 WAV | Key 52 WAV | Key 60 WAV | Root repeat (frames) | Stable from (frames) |
|---|---|---|---|---:|---:|
| 604 | 0ecf1b37 | dc7661bf | bd93902e | 34,351.4255 | 6,615 |
| 631 | 737f27d3 | 0ff7f01c | e19baa86 | 20,227.19385 | 22,050 |

Use key 60 as the root. Compare the final two seconds against
earlier windows up to 140,000 frames away. For 604 the peaks
at 68,702.85105 and 103,054.27567 frames resolve the double and
triple repeat. Check the shorter repeat with `stable_repeat`.
Over 121 windows the minimum correlation is 0.99987 with level
drift below 0.009 dB. For 631 use the strongest peak directly.
Over 120 windows the minimum correlation is 0.99554 and level
drift stays below 0.080 dB.

For 604 divide each lower key's repeat by the root repeat.
For 631 estimate the fundamental over seconds 2–7 with a Hann
window, a 2²¹ point FFT and parabolic interpolation of the
magnitude peak. Use the strongest peak near the fundamental
at each key. Compare the mono means with `compare_transposed`
and a 120-frame search. Use the lower key as source and the
first `round(6.8 * 44100 / ratio)` root frames as target.

| Index | Key | Ratio | Offset (frames) | Correlation | Gain (dB) |
|---|---:|---|---:|---:|---:|
| 604 | 43 | 91719.66242 / 34351.4255 | −57.8 | 0.99745 | +0.0512 |
| 604 | 52 | 54525.06786 / 34351.4255 | −24.9 | 0.99966 | +0.0162 |
| 631 | 43 | 130.814033 / 48.995425 | −65.7 | 0.99444 | +0.1025 |
| 631 | 52 | 130.814033 / 82.392606 | −24.8 | 0.99885 | +0.0170 |

Call `bass_step.fit_shared_loop` with the measured root period
and two voices at −1700 and −800 cents, each targeting the
reciprocal of the corresponding table ratio. Use the source
rates returned by the search as both bounds in
`bass_source.prepare`. Use a gain of 14.105803030820946 dB,
the mono mean of the new stereo root take and the indicated
lead in capture frames. Apply the fitted rate only to the
packed header. Preserve root 60, velocity-to-tune 0 and level
99 across the three keys. Enable `match_loop_entry`.

| Index | Rate search (Hz) | Lead | Source (Hz) | Header (Hz) | Tuning (cent) | Loop frames | Q16 steps at 43, 52, 60 |
|---|---|---:|---:|---:|---:|---:|---|
| 604 | 28100–29900 | 7,250 | 29453 | 30427 | −56 | 22,942 | 16656, 28018, 44472 |
| 631 | 38900–41600 | 22,700 | 39851 | 42222 | −100 | 18,278 | 22537, 37899, 60172 |

Replace only B604N060 and B631N060. Both dry channels of
the 631 root correlate above 0.9998. Replacing its stereo
record with a mono fit allows a longer loop for both records
without displacing any other samples. The worst calculated
pitch error across the six steps is below 0.0043 cent.

Set bass pad decay/release to 50/20 for program 41 and 59/15
for program 48. Preserve both pad levels at 72. Use
`bass_preroll.checked_cut` with `onset_bin=True` after fitting.
Discard 50 frames on B604N060 and 59 on B631N060, retaining
the original loop frame in each WAV's coordinates. Both cuts
are at quiet crossings and preserve every packed sample after
the first retained frame. Verify the following PCM16 edges
after packing the image.

| Record | Frames | Loop entry | Entry neighbors | Final three samples |
|---|---:|---:|---|---|
| B604N060 | 27,717 | 4,775 | 2, 0, −80 | 105, 59, 0 |
| B631N060 | 38,577 | 20,299 | −3, 0, 9 | −7, −6, 0 |

Aligned image
`4cf81c338004ca1a89666d5216587d17fa2a6a19697c1a3f483bdd4bd4271557`
has 998 records and 6,866 free bytes. All 996 other packed
sample records are unchanged. Only twelve of the 8,100
standard selections change, all previously missing bass layers
at keys 43 and 52. The resulting counts are 7,125 direct,
279 shared, 636 without explicit assignment and 60 missing.

For index 631 key 43 change the layer level from 99 to 98.
The only change to the image is byte 33,490,644 (one-based).
The resulting image has SHA-256
`a7adabba7bb364a320968dbb5f1fccc36261cc9a97402776997c8b93f361664b`.
Repeat the edge and routing checks. Both are unchanged.

Reject that level change after the comparison
against hardware. Restore layer level 99 on key 43. Instead,
set `source_gain_db` to −0.05 on B631N060 after choosing its
quiet cut. The resulting bank
`ed418a51b452370102bed3ec116dd5036b4506448e54214376db4f8137e53e2d`
preserves the edge values in the table, available space and
routing counts. The source and playback rates above describe
the reconstructed bank. The output rate remains 44,100 Hz.

### Shared loops for bass programs 44 and 49

Start with aligned bank `ed418a51`. Record indices 627 and 588
dry at keys 43, 52 and 60 with velocity 80, holding for 10,800 ms
and allowing 2,500 ms after Note Off. Use the first ten seconds
from onset at 44,100 Hz. Compare the new and archived velocity
80 takes to velocities 48 and 112 with `bass_velocity.screen`.
All 30 comparisons agree in the first two 60 ms windows, with
minimum correlation 0.99502 and maximum channel error 0.0657 dB.

Before fitting a mono record, check what the channel mean
discards. In `bass_period.py` use `--mono-loss` alongside
`--start 352800 --end 441000 --max-lag 260000 --check-sustain`.
The residual on one channel is half the left minus right
difference. The other channel has the opposite sign. Report
its RMS relative to the channel mean over the take and its
largest absolute RMS over every possible 50 ms window.

| Index | Key | Dry WAV prefix | Channel correlation | Residual / mean (dB) | Maximum residual (dBFS) |
|---|---:|---|---:|---:|---:|
| 627 | 43 | 3f50d92f | 0.9999929 | −54.471 | −98.597 |
| 627 | 52 | 0fb7d582 | 0.9999936 | −54.966 | −98.846 |
| 627 | 60 | 840e09c2 | 0.9999940 | −55.178 | −99.040 |
| 588 | 43 | 5e2c4329 | 0.9999920 | −53.995 | −98.725 |
| 588 | 52 | 41df4fb9 | 0.9999923 | −54.131 | −99.116 |
| 588 | 60 | adc6eefb | 0.9999924 | −54.158 | −98.990 |

Use the mean of the two channels to prepare both key 60 sources.
For 627 the strongest repeat at the root is 35,421.91889 frames.
Use 94,572.46796 and 56,238.38396 frames at keys 43 and 52.
The stable suffix of the root starts at frame 52,920. Over 159
windows the minimum correlation is 0.99965 and maximum level
drift is 0.0173 dB or less.

For 588 the strongest peak at the root is 20,221.97559 frames.
Divide this by five. The resulting six-cycle loop passes
`stable_repeat` from frame 22,050 with minimum correlation
0.99989 and maximum drift below 0.039 dB across 188 windows.
Measure the strongest partial over seconds 2–10 with a Hann
window, 2²¹ point FFT and parabolic magnitude interpolation.
The peaks at keys 43, 52 and 60 are 48.997793, 82.433311 and
130.847728 Hz. The lower partial at half the peak frequency
also repeats over the chosen interval.

Use a 140-frame search with `compare_transposed` against the
first `round(9.8 * 44100 / ratio)` root frames. For 627 divide
each lower key period by the root period. For 588 divide the
root peak frequency by each lower peak frequency.

| Index | Key | Offset (frames) | Correlation | Gain (dB) |
|---|---:|---:|---:|---:|
| 627 | 43 | −6.25 | 0.99809 | +0.0757 |
| 627 | 52 | +17.8 | 0.99970 | +0.0259 |
| 588 | 43 | +0.7 | 0.99707 | +0.0841 |
| 588 | 52 | +20.0 | 0.99965 | +0.0283 |

Use `fit_shared_loop` with the root interval and voices at
−1700 and −800 cents targeting the reciprocal of each ratio.
Prepare the mono root at the returned source rate using
14.105803030820946 dB gain. Apply the fitted playback rate
to the header, enable `match_loop_entry` and set
`checked_cut(..., onset_bin=True)` as the first frame.
Use three distinct keys 43, 52 and 60 with root 60, level 99,
velocities 48–112 and the indicated tuning on each key.

| Index | Rate search (Hz) | Lead at 44,100 Hz | Source (Hz) | Header (Hz) | Tuning (cent) | Cut | Loop frames | Q16 steps at 43, 52, 60 |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 627 | 29900–31800 | 53,600 | 29954 | 29976 | −1 | 26 | 24,059 | 16940, 28487, 45228 |
| 588 | 41100–43403 | 22,800 | 41741 | 42456 | −29 | 37 | 3,828 | 23601, 39706, 63026 |

The first 627 record replaces the previous gain correction
with the common dry conversion. Restore `source_gain_db` of
+2.167 dB after verifying program 44 with the firmware.
The narrow initial peak still exceeds the corresponding
hardware peak by a factor of about four. At key 43 the
calibrated channel reaches roughly 0.091 versus 0.022 on
hardware in the first two milliseconds. Both agree closely
after the peak. Apply this measured approximation only to
the initial lobe of B627N060. Keep the original take locally.

In the fitted PCM16 WAV before trimming, samples 34 and 35
straddle zero and samples 67 and 68 straddle zero in the
opposite direction. Multiply frames 0–45 by 0.25, interpolate
the factor linearly from 0.25 at 45 to 1 at 52, round to
nearest with ties to even and leave frames 52 onward intact.
This compensates the measured onset. The original factory
PCM bytes are unknown. Preserve the cut at 26 and the measured
period. Apply the +2.167 dB correction in the ROM builder.

| Record | Packed frames | Entry | Entry neighbors | Last three samples |
|---|---:|---:|---|---|
| B627N060 | 60,199 | 36,140 | −12, 0, 18 | −55, −45, 0 |
| B588N060 | 25,128 | 21,300 | 24, 0, −36 | 83, 51, 0 |

Both first samples are zero. The loop entry and wrap rise
for 627 and fall for 588. Set the program 44 bass pad to
attack 0, decay 74, release 20 and filter frequency 99.
Use attack 0, decay 69, release 17 and filter frequency 50 for
program 49. Retain pad level 72 on both.

Aligned image
`bc725fc4f09ca8bbbb9d31c97ea7d8f305b9d87642dc9e85c4af16ad8411a90f`
has 998 records and 10,922 free bytes. The 996 other packed
records match the input byte for byte. All twelve changed
standard selections are newly mapped bass layers on keys
43 and 52 in the two programs. Of 8,100 selections, 7,137
are direct, 279 use shared pad PCM, 636 lack an explicit
assignment and 48 lack a bass layer.

### Bass roots for programs 39 and 45

Start with image `bc725fc4`. Key 52 of index 586 already uses
B586N060. Test it together with key 60 and the missing key 43.
Index 620 starts with just key 60. Record the six dry notes at
velocity 80 with 10,800 ms gates and 2,500 ms after Note Off.
Use the first ten seconds after onset at 44,100 Hz. Compare
the new and archived anchors against velocities 48 and 112.
Across 30 comparisons in `bass_velocity.screen`, the minimum
attack window correlation is 0.99992 and the maximum channel
error is 0.0455 dB. The largest discarded side signal in any
sliding 50 ms window is below −95.97 dBFS. Use the mono mean
for each key 60 source.

| Index | Key 43 WAV | Key 52 WAV | Key 60 WAV | Root interval (frames) | Stable suffix from (frames) |
|---|---|---|---|---:|---:|
| 586 | 6e99f769 | 8bf9cf8f | c1c09b91 | 68457.35426 | 4410 |
| 620 | dea155fc | 6369f1d0 | a1fefde3 | 20215.93738 / 3 | 44100 |

Compare seconds 8–10 against earlier windows with lags up to
260,000 frames. The strongest root peak for 586 preserves a
slow beat. The 166 windows after the transient have a minimum
correlation of 0.99896 and drift below 0.187 dB. For 620 use
a third of the strongest lag. Across 176 windows the minimum
correlation is 0.99993 and drift stays below 0.084 dB.

Measure pitch with an eight-second Hann window starting at
second two and a 2²¹ point FFT. Interpolate the three magnitude
bins around each peak with a parabola. For 586 use the sum
of the two resolved upper peaks to track the center of the
pair. The low components nearly coincide in the short windows.
For 620 use the strongest low component. Divide the key 60
measurement by each lower key measurement to get the ratio.

| Index | Key 43 (Hz) | Key 52 (Hz) | Key 60 (Hz) |
|---|---|---|---|
| 586 | 292.353572 + 295.256857 | 491.772146 + 496.610964 | 780.767827 + 788.495290 |
| 620 | 24.505160 | 41.225793 | 65.443393 |

Fit one shared loop per root with offsets −1700 and −800 cents.
Use 14.105803 dB source gain and retain the root Q16 step.
The search uses leads of 5,000 and 44,800 frames and rate
ranges 17,500–19,700 and 30,600–33,300 Hz respectively.

| Index | Source Hz | Header Hz | Tune | Steps 43 / 52 / 60 | Preroll cut | Packed frames | Loop index |
|---|---:|---:|---:|---|---:|---:|---:|
| 586 | 19587 | 19221 | 33 | 11074 / 18627 / 29574 | 13 | 32494 | 2090 |
| 620 | 30733 | 30808 | −4 | 17376 / 29232 / 46404 | 31 | 35779 | 31083 |

Check the packed PCM for zeros at start, loop entry and end
and matching crossing directions at the wrap. Transposing
9.8 seconds of dry audio gives correlations of 0.98017 and
0.99253 for 586 and 0.99467 and 0.99907 for 620 in key order
43, 52. In a separate ten-second dry comparison with a 20 Hz
high-pass, the largest 50 ms differences are 0.753 and
2.048 dB for 586 and 0.866 and 0.391 dB for 620. The 586
key 52 difference exceeds 1 dB after six seconds near a
beat minimum. Keep long holds open for further comparison.

Image `8073cf07` contains 998 records with 7,524 bytes free.
Only B586N060 and B620N060 change among the packed records.
Nine missing layers become direct selections across the 100
programs. Of 8,100 targets, 7,146 are direct, 279 share pad
PCM, 636 lack an explicit assignment and 39 lack a bass layer.

### Preset 45 bass transient

Keep attack 0 on program 45. On key 43 at velocity 80,
`pad_filter.py` with `--parameter attack` and codes 0 through
6 finds only code 0 compatible with the factory recording.
Correlation is 0.999994 for code 0 and 0.978401 for code 3.
Changing the attack to 3 in the emulator reduces the initial
level error but contradicts this independent parameter sweep.

In the dry B620N060 source the first trough reaches −5433
PCM16 counts. Measure the corresponding transient from the
independent bypassed program 45 filter sweep, key 60, velocity
80, code 99, WAV SHA-256
`821d92c63088be14c200721d6e6385f62fbb54a011c655da4cca7611b389513b`.
Read 4,410 stereo frames beginning 88 frames before the detected
onset. Run `bass_source.encode` with 30,733 Hz, 1,000 frames
and 14.105803030820946 dB. For each integer offset from −10
through 89, take the encoded interval [58, 320) shifted by that
offset. Fit a scalar gain by least squares to the untrimmed
dry PCM in [58, 320). The smallest residual occurs at +26 frames
and gain 0.40122643991473667. Round the scaled, aligned values
to the nearest integer. The first trough now reaches −1383.

Starting from `8073cf07`, replace dry frames [35, 57) with these
values. In [57, 77) linearly reduce their weight from 1 to 0
inclusive and round the blend with the original dry PCM. Retain
the 31-frame cut. Check packed start, loop and end zeros and
the wrap direction. Only 61 bytes in B620N060 differ. All 8,100
routing probes and 997 other sample records are unchanged.

Reproduce with `bass_source.splice_attack` on the two PCM16
arrays using `fit=(58, 320)`, `offsets=range(-10, 90)`,
`start=35`, `fade=57` and `stop=77`. The resulting image has
SHA-256 `afecdfbd023f22be88a806f860b1d4a16467a48f2b32db9a889c0da3b821d1a1`.
The cause of the stronger dry transient remains unknown.

### Bass roots for programs 04 and 42

Start with `afecdfbd`. Capture indices 616 and 607 on keys
43, 52 and 60 at velocity 80 with 10,800 ms gates and 2,500 ms
after Note Off. Take ten seconds from detected onset at 44,100 Hz.
Across all six recordings the largest discarded side RMS in any
50 ms window is below −99 dBFS. Screen both attack windows
against the archived velocities 48 and 112. The 26 comparisons
have minimum correlation 0.99913 and maximum channel level
difference 0.0315 dB.

Use `bass_period.strongest_partial` on seconds 2–10 of the
channel mean. Check harmonic identity first. Index 616 has
its strongest peak at the fundamental and 607 at the ninth
harmonic on all three keys. Divide the key 60 frequency by
each lower frequency, using the six decimals below.

| Index | Key 43 WAV | Key 52 WAV | Key 60 WAV | Key 43 Hz | Key 52 Hz | Key 60 Hz |
|---|---|---|---|---:|---:|---:|
| 616 | 48647647 | 8cf3b378 | 8dd38148 | 48.994343 | 82.402511 | 130.820502 |
| 607 | 1d7ee2c8 | 8d30450d | f9f5f9a0 | 441.162508 | 742.181399 | 1178.047596 |

Compare the last two seconds of the root with earlier intervals
at lags up to 260,000 frames. For 616 use 81578.94695 / 2
frames (121 cycles). For 607 use 11791.9691 × 3 / 7 frames
(15 cycles). Stable suffixes start at 30,870 and 48,510.
Over 167 and 175 windows the respective minimum correlations
are 0.99841 and 0.99983 with maximum drift below 0.031 dB.

Use `bass_step.fit_shared_loop` with reciprocal frequency
ratios and offsets −1700 and −800 cents. Use 14.105803030820946 dB
source gain. Trim with `bass_preroll.checked_cut` including the
onset bin and match the loop entry during packing.

| Index | Lead | Search Hz | Source Hz | Header Hz | Cents | Steps 43 / 52 / 60 | Cut | Packed frames | Loop index |
|---|---:|---|---:|---:|---:|---|---:|---:|---:|
| 616 | 33075 | 33500–36800 | 33509 | 33575 | −3 | 18949 / 31870 / 50596 | 35 | 55918 | 24925 |
| 607 | 55000 | 37000–41600 | 37986 | 37019 | 45 | 21479 / 36135 / 57356 | 65 | 51559 | 47206 |

For 607 a second search up to 180 Hz gives 49.017820,
82.464617 and 130.894203 Hz, confirming harmonic nine to
within 0.00005 in the frequency ratio. Compare the first
9.8 seconds of each lower note with the corresponding
shorter root interval and search ±140 source frames. The
43 and 52 correlations are 0.91067 and 0.94614 for 616
and 0.99794 and 0.99964 for 607. In a separate ten-second
dry test, interpolate the root at the measured ratio and
offset and high-pass both signals at 20 Hz. The worst
absolute 50 ms level errors are 0.542 and 0.382 dB for
616 and 0.508 and 0.144 dB for 607. The weaker waveform
agreement for 616 warrants checking the firmware render
on each key.

Reject image `4f02b843` with a shared 616 root. Despite
the dry level results, the firmware misses sustained pitch
by up to 5.9586 cents on key 43 and 1.3067 cents on key 52.
The three attacks at key 60 stay within 0.0185 cent. Keep
the shared 607 root. For 616 fit three independent sources
with `bass_source.prepare` and use the played key as root.
Use 11 periods of the measured fundamental, rate bounds
23,000–25,800 Hz, the same gain and trim policy as above
and a further 0.354 dB via `source_gain_db` before packing.

| Key | Lead | Period | Stable from | Rate Hz | Cut | Packed frames | Loop index |
|---|---:|---:|---:|---:|---:|---:|---:|
| 43 | 30870 | 9901.143077 | 28665 | 24587 | 40 | 22665 | 17145 |
| 52 | 30870 | 5886.956527 | 26460 | 24864 | 41 | 20528 | 17209 |
| 60 | 33075 | 3708.134372 | 30870 | 25737 | 24 | 21266 | 19102 |

Keep one layer per key at velocities 48–112 with level 99.
A separate check of each packed PCM finds zero at the first
frame, loop entry and last frame with matching crossing
directions across the wrap. In program order 04 and 42,
use pad levels 73 and 72, decay 63 and 59, release 20 and
25, attack 0 and filter 99. These are reconstructed values.

Image `8b535b7e6f720a03b3bad0acff49b0390fa29090074acf7cded69fe54d48becd`
has 999 records and 10,496 bytes free. Only B616N052, B616N060
and B607N060 change among existing records. B616N043 is new.
After resolving sample numbers to names, nine missing selections
become direct and all others are unchanged. Across programs
00–99, 7,155 selections are direct, 279 share pad PCM, 636
have no explicit assignment and 30 lack a bass layer.

### Three bass keys and two detuned velocity layers in programs 09 and 25

Start with image `8b535b7e`. Play keys 43, 52 and 60 on dry
indices 622 and 598 at velocity 80 and repeat 598 at velocity
112. Use a 10,800 ms gate and 2,500 ms after Note Off at
44,100 Hz. Exclude the first key 60 velocity 80 take with
one XRun and use the clean repeat.

Index 622 needs distinct recordings. Transposing from 52 to
43 gives only 0.0411 correlation and from 60 to 52 only 0.6601
over the first 9.8 seconds of each lower key. Use the channel
mean and measure the fundamental over seconds 2–10. Divide the
third harmonic by three on key 43. Use seven fundamental cycles
on 43 and 52 and two on 60. At each key fit one mono source
at 37,500–39,800 Hz with gain 14.105803030820946 dB. Trim with
the onset bin included and match the loop entry. Use root equal
to key, layer level 99 and velocity range 48–112. Across 12
comparisons with archived strikes at velocities 48 and 112
the lower attack correlation exceeds 0.99947 and channel level
errors stay below 0.032 dB.

| Key | WAV | Hz | Lead | Source Hz | Cut | Packed frames | Loop index |
|---|---|---:|---:|---:|---:|---:|---:|
| 43 | a7507d4a | 48.994305 | 33075 | 39182 | 38 | 34637 | 29039 |
| 52 | bd341d02 | 82.402786 | 17640 | 38589 | 0 | 18490 | 15212 |
| 60 | 709ec6ca | 130.802690 | 17640 | 37541 | 43 | 15387 | 14813 |

For 598, confirm the transition on every key with
`bass_velocity.screen_transition` against dry velocities 80
and 112. Velocity 110 selects the lower sound and 111 the
upper. All six comparisons exceed 0.99982 correlation in
both attack windows with channel error below 0.0097 dB.

Test a pair of voices drawn from index 623 at velocity 80
and 624 at velocity 112. For the latter use a velocity 80
reference and expect the additional velocity gain. Align
the attack with fractional resolution and compare mono frames
55,000–302,999 after onset with `bass_sustain.detuned_partials`.
Use the median lower and upper offsets across resolved
harmonics. Fit amplitudes over frames 10,000–209,999 by least
squares using the two interpolated copies. Use the same
key order for both sets of measurements.

| Key | Lower sound offsets (cent) | Fit correlation | Upper sound offsets (cent) | Fit correlation |
|---|---|---:|---|---:|
| 43 | −7.9485, +7.9108 | 0.999016 | −7.9338, +7.8982 | 0.993833 |
| 52 | −7.9364, +7.9007 | 0.999443 | −7.9404, +7.9051 | 0.998184 |
| 60 | −8.0982, +8.0322 | 0.999522 | −8.1026, +8.0366 | 0.997715 |

Use `fit_shared_pairs` with the two measured pairs at 52 and
60 and `transpositions=[0, 800]` to test reusing the existing
single voices. Require unchanged Q16 steps for each single
voice on both keys. For V623N052 this gives 49,673 Hz and
−269 cents. For B624N052 it gives 47,333 Hz and −1,115 cents.
The upper pair still misses its target separation by 0.2531
cent at key 52. In firmware, at velocity 112 the worst held
error there is 1.0075 dB. Keep these two original records
unchanged and fit independent 598 sources at root 52.

For key 43 only, use the two measured offsets per source
with `fit_shared_pairs` on B623N043 and B624N043. Retain all
single-voice steps and PCM bytes. Set the first header to
42,793 Hz, single tuning +25, pair +17/+33. Set the second
to 45,239 Hz, single tuning −71, pair −79/−63. Check all
original layers of 623 and 624 for identical steps. Use two
layers for each key and velocity interval in 598, both at
level 99. Use 48–110 for the lower and 111–112 for the upper.

Prepare the separate key 52 recordings using 14.105803030820946
dB gain, onset-bin trimming and matched loop entries. Both
records use +192 and +208 cents at keys 52 and 60.

| Layer | WAV | Repeat | Lead | Source Hz | Header Hz | Cut | Packed frames | Loop index |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| B598N052 | 89d283bc | 20338.2171 | 41900 | 30456 | 27138 | 22 | 42806 | 28760 |
| V598N052 | ccb4feea | 40664.356133 | 35280 | 33438 | 29794 | 44 | 57287 | 26455 |

For the lower pair use the measured frequencies 82.019282,
82.773884, 130.200126 and 131.418962 Hz against 38 cycles per
repeat. For the upper pair use second harmonics 164.087864,
165.596550, 260.475943 and 262.915540 Hz against 152 cycles.
Search source rates 30,000–42,700 Hz. Round the repeat length
at the source Q16 step. For common tunings −1150 through +1150
choose the base step nearest the exact root for that length,
then the lowest integer header rate producing it. Evaluate
the four Q16 steps at offsets −8, +8, +792 and +808 cents.
Minimize the largest absolute individual or separation error.
The lower steps are 45777, 46198, 72668, 73348 and the upper
steps are 50257, 50719, 79779, 80526.

To stay within 999 entries, compare the first eight seconds
of the dry 625 key 52 velocity 80 recording `353def99` against
622 on the same key. The offset is 25.9 frames at unity rate,
correlation 0.99947 and gain difference 0.00471 dB. After
20 Hz high-pass filtering and fractional alignment, the
first 159 complete 50 ms windows differ by less than 0.020 dB.
Map the single 625 layer to B622N052, remove B625N052 and
apply −0.36 dB to the shared source as a compromise between
the two levels. Use −0.716 dB for B622N043 and B622N060.
This dry comparison does not qualify a separate 625 firmware
render.

Reproduce both searches with `bass_step.fit_paired_loop`
using detune 8 and transpositions 0 and 800. Each frequency
ratio is the observed peak times the repeat interval divided
by 44,100 and the corresponding cycle count. The resulting
image `76238efae1bf395925ad27f4dc5f802933a71496ccb70389d62a54ff8e07d675`
uses 999 entries with 13,518 bytes left. Remove B598N060 and
V598N060. Verify the first, loop and last zeros and matching
wrap direction on the five newly fitted sources. Across
8,100 targets, 7,161 are direct, 279 share pad PCM, 636 have
no explicit assignment and 24 lack a bass layer. Six missing
key 43 selections become direct and six previously direct
selections on 25 now use paired voices.

### Bass sources for programs 20, 21, 24 and 27

Start from the image for 09 and 25. Record indices 593, 594,
597 and 599 on keys 43, 52 and 60 at velocity 80 with a
10.8 s gate. Keep ten seconds from onset. Compare the attack
and second window to velocities 48 and 112 before using one
velocity layer. Across the twelve sources the minimum correlation
is 0.99923 and the maximum channel error is 0.026 dB. The loudest
discarded stereo side measures −98.72 dBFS over 50 ms.

Test single sources 615, 616, 622 and 633 respectively. Use the
median offsets of resolved partials after frame 55,000. Keep the
fractional attack alignment fixed and estimate both voice gains
by least squares from frame 10,000 up to frame 210,000 or the end
of the usable interval. Inspect the signs and correlation before
sharing PCM. For each shared record, verify that only the stored
rate changes and that compensating the old layer tuning preserves
the integer phase increment on every previously assigned key.

Ten fits reach correlations of 0.99509 to 0.99993. On 593 the
upper voice has about 0.658 of the lower voice gain on 43 and 52,
with equal gains on 60. The pairs on 594 and 599 have equal gains.
On 597 the lower voice has about 0.532 of the upper voice gain.
Reject the fit on 597 key 52 (negative coefficient, correlation
0.828) and 599 key 60 (alignment at the search boundary, 0.707).
Use the recorded mix directly for both exceptions.

Check the proposed periods against separate 20 s holds. For 597
key 52, the 58,069.37321 frame period at 44.1 kHz passes the
stability test only from 16 s onward. The longer 289,812.407703
frame candidate passes from 1 s. For 599 key 60 the strongest
late peak at 208,904.469451 frames agrees with the fitted
208,904.47397 frame period but fails the stability check.
Both early loop entries remain provisional.

For the two direct sources, use the following packed values.
Frame indices are zero-based after cutting.

| Index | Key | Lead at 44.1 kHz | Stored Hz | Cut | Frames | Loop |
|---|---:|---:|---:|---:|---:|---:|
| 597 | 52 | 130000 | 18864 | 21 | 80407 | 55569 |
| 599 | 60 | 22050 | 14686 | 20 | 76817 | 7252 |

Copy 622 on 43 and 60 separately for 597 without the −0.716 dB
source correction used by 622. Check the first, last and loop
zeros and the direction through the wrap on both copies and
both direct sources. The eight retuned records preserve all 22
existing phase steps. The resulting image
`68d73d9c1af7a80d1fd3a05ec39bc58f8d300ec25d38abdf52ab999728e14dcc`
uses 999 records with 22,652 bytes free. Of 8,100 selections,
7,185 map directly, 279 share pad PCM and 636 have no explicit
assignment. The 24 missing layers now map directly. Nine other
selections change source on key 60 of 20, 21 and 24.

### Bass programs 12 and 13

Start with image `68d73d9c`. Compare fresh recordings of indexed
sounds 625, 633 and 634 with programs 12 and 13 at keys 43, 52
and 60, velocities 48, 80 and 112. Use a 2,150 ms gate.

* Program 12 uses the working candidate 625. Copy the three
  single-key layers of 622 including their tuning, restricting
  each to velocity 80. The earlier dry comparison favored 625
  at velocity 112. The low and high velocities have distinct
  envelopes. For example, on key 43 the 50 ms window at 1 s
  measures −98.4, −45.5 and −82.3 dBFS respectively. Leave those
  outer layers unresolved.
* On 13 the two indexed candidates 633 and 634 match each other
  with minimum correlations 0.999752 and 0.999935 in consecutive
  60 ms windows after fractional alignment. The maximum absolute
  attack gain difference is 0.0158 dB. Both match the bypassed
  preset above 0.99927 in both windows. Extend the three layers
  of 633 to velocity 48–112 and copy them to 634. Select 633
  for playback. Preserve both candidates in `shared_pcm_pads`
  with layer `bass` and a null pad. Require the complete packed
  multisamples to agree, including the bass instrument type.

Set pad level 72 and pan 50. Use program level, decay, release
and filter 99/64/18/29 on 12 and 84/61/25/90 on 13. At key 60
velocity 80, filter 29 alone matched on 12. On 13 the tested
codes 50, 60, 70, 80, 90 and 99 all matched. Code 90 gave the
smallest RMS error among them.

Image `8cc71b1a72bc7db004b3287c18ae3b5faf85890e397995c6c98ddbbada536f9d`
preserves all 999 packed sample records and leaves 22,944 bytes.
Only the 18 previously unassigned bass cases change. There are
7,188 direct and 288 shared selections. Six bass cases lack a
velocity layer and 618 drum or percussion cases lack assignments.

### Short drum and percussion sounds on 36 factory pads

Start with bank `8cc71b1a`. Select dry recordings of the factory
pads below at velocities 48, 80 and 112. Rank indexed sounds by
the first 60 ms of stereo audio after fractional alignment. In
the final comparison use every indexed recording with a detected
attack. Index 393 has no detected attack at velocity 48, leaving
582 comparisons there and 583 at each other velocity.

| Index | Factory pad | Strikes | Minimum attack correlation | Highest competing correlation |
|---|---|---:|---:|---:|
| 179 | Drum 4 | 69 | 0.99578 | 0.71050 |
| 425 | Percussion 5 | 9 | 0.99996 | 0.69630 |
| 434 | Percussion 5 | 30 | 0.99992 | 0.92992 |

The same candidate wins at each velocity. These are attack
rankings only. The quieter second window often disagrees with
the indexed reference recorded in a different kit. Keep those
observations separate from the same-kit tests below.

Use `tools/pad_index_probe.py plan` with one `--pad PROGRAM LAYER
PAD INDEX` per target, grouped by layer. Play the factory pad,
then write only its index with pad selection and play it again
250 ms later. Use velocity 112, 350 ms gates, 1,200 ms windows
and master effects bypassed. No preset is saved. Use the
`compare` command on the extracted manifest to verify the MIDI
timeline, recording hashes and exact stereo excerpts.

Record a separate tuned dry reference at velocity 112 for each
pad. Use `fit_pad_mix.py` with all windows, short-decay retries
and 0.12 dB tolerance. Only the first strike in each pair enters
the factory control fit. All 36 fits give one setting each.
Keep attack 0, decay 99 and filter 99 as working values.

| Index | Pan | Tune | Program and level |
|---|---:|---:|---|
| 179 | 19 | 0 | 75/82 |
| 179 | 23 | 0 | 08/80, 22/62, 32/60, 34/74, 36/74, 37/74, 43/56, 44/68, 56/70, 58/74, 60/66, 65/72, 68/80 |
| 179 | 33 | 0 | 07/59, 42/78, 69/80, 71/53, 72/63, 76/62, 93/60 |
| 179 | 33 | 2 | 94/70 |
| 179 | 40 | 0 | 46/67 |
| 425 | 56 | 0 | 01/80, 34/70 |
| 425 | 62 | -1 | 18/73 |
| 434 | 56 | -2 | 36/75 |
| 434 | 56 | 0 | 03/74, 43/74, 55/72, 56/74, 59/77, 61/74, 64/71, 84/71, 92/77 |

Apply the settings with `assign_factory_pads.extend` and verify
the aligned image with `assign_factory_pads.verify`. The image
`91feb3aab02675c03e9e689c2f998c4aa299069ffffc0720e1ea534f6df75e06`
preserves all 999 sample records. Across 8,100 standard targets
only these 108 selections change. The new grid has 7,296 direct
and 288 shared selections, 510 unassigned drum or percussion
targets and six missing bass layers. These counts include the
provisional mappings with uncertain second windows.

#### Extending the tails of 179 and 425

Only two mono records need longer source audio in this trial.
Use the original indexed dry takes, identified by WAV hash below,
and `pad_source.prepare` with a 220 ms anchor at the original
stored rate and gain 14.105803030820947 dB. Keep the archived
WAV prefix. Scale the longer fit to it by the dot product of
the original and the overlapping fit divided by the energy of
the overlapping fit. The highest correlation in the first half
of each prefix over offsets 0–49 is at zero frames.

| Record | Index | Velocity | Hz | WAV SHA-256 | Fit scale dB |
|---|---:|---:|---:|---|---:|
| G5 | 179 | 112 | 38800 | `c88eb3711fd66082fd31e50ba896eeb7dd20952011b6ba059335f8bda40e13ca` | −3.5636102845500517 |
| Ml | 425 | 80 | 4650 | `06ea27d8db7c74c7a78887e488fdb358008223bcef8dee713ca142a6bb5009a1` | −0.6409091900254746 |

Use `splice_tail` from 106 to 113 ms and stop at 165 ms,
rounding each frame boundary to nearest. Round to signed PCM16
and retain the existing source gain of −5.200579569706381 dB.
After aligned packing both records start and end at zero.
G5 grows from 4,505 to 6,402 frames and first differs at frame
4,303. Ml grows from 536 to 767 frames and first differs at
frame 512. Image
`bb5042ccfd013470fd7f4d04ea7feedf4269f85dd6c61c0af2ab3bac988f0455`
has 18,688 bytes free. The other 997 sample records and the
assignment counts are unchanged.

### Testing consistent attacks across factory velocities

Start with aligned bank `bb5042cc`. Use the dry attacks to
prioritize hardware tests of unassigned pads. The optional
`match_preset_audio.py --attack-leaders` output ranks the two
best **distinct** indexed sounds by correlation over the first
60 ms. Keep the strongest attack take for each index, even when
a different take of that index has the best two-window score.
The second-window correlation and joint score remain attached
to each result. The normal candidate list, pad consensus and
level fitting continue to use both windows.

Pass a dry comparison report to `pad_index_probe.py plan` with
`--attacks` to schedule a same-kit substitution. Require usable
takes at velocities 48, 80 and 112. For every take, including
repetitions, the same index must reach 0.995 while the runner-up
stays below that threshold. Omit incomplete or conflicting pads.
Use explicit `--pad` selections for exploratory measurements.
An attack match alone does not establish a factory mapping.

For the 58-pad trial, 142 existing dry recordings covered all
three velocities on 40 pads and part of the grid on 18. Compare
each with the first indexed dry take per sound at that velocity.
Use indices 1–583, excluding 393 at velocity 48 because no attack
was detected. The original 142 strikes had minimum leading
correlation 0.99515 and maximum competing correlation 0.95235.
Only 45 of those strikes also matched the proposed index as the
highest two-window result at 0.995 or better.

Record the missing 32 strikes. Of 174 dry observations, 71
pass the two-window test and 56 of 58 pads have consistent
attack leaders. Reject percussion pad 11 in programs 38 and 78.
Both fail at velocity 48 and the proposed indices also fail at
112. Test all 58 proposed substitutions at 112 with master
effects bypassed and record each dry pad at its estimated tune.
Require attack correlation ≥0.995 and absolute gain change
≤0.05 dB within the same kit. Fit the controls against the
tuned recording with a 0.12 dB tolerance, including the short
decay search. Use gate/window pairs of 350/1300, 800/1950 and
1450/3100 ms for observed tails up to 400, 900 and 3000 ms.

Repeat five substitutions and tuned references at 80 and two
at 112. Program 40 percussion 11 passes at 80 after missing the
gain limit at 112. For program 64 drum 4, eight additional
strikes at 64 and 96 select decay 35 over 36. Filter codes
25, 30, 35, 40, 45, 50, 60, 75 and 99 do not resolve program
12 drum 5 or 95 drum 4. Leave all nine pads without a unique
control fit unassigned.

Apply the following 47 assignments with unchanged sample
records. Decay defaults to 99 except where shown.

| Program | Layer | Pad | Index | Level | Pan | Tune | Decay |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | percussion | 11 | 422 | 83 | 39 | 0 | 99 |
| 2 | percussion | 12 | 464 | 83 | 27 | 0 | 99 |
| 4 | percussion | 1 | 415 | 77 | 38 | 1 | 99 |
| 6 | drum | 4 | 180 | 58 | 23 | 0 | 99 |
| 9 | drum | 4 | 172 | 78 | 23 | 0 | 99 |
| 9 | drum | 6 | 205 | 78 | 24 | 0 | 99 |
| 14 | drum | 3 | 110 | 86 | 50 | 0 | 99 |
| 21 | percussion | 12 | 464 | 80 | 83 | 0 | 99 |
| 25 | drum | 3 | 164 | 92 | 50 | 0 | 99 |
| 26 | drum | 4 | 187 | 99 | 19 | 0 | 99 |
| 38 | drum | 4 | 177 | 70 | 23 | 2 | 99 |
| 39 | drum | 5 | 228 | 98 | 24 | 0 | 99 |
| 39 | percussion | 11 | 511 | 99 | 39 | 0 | 99 |
| 40 | drum | 5 | 183 | 60 | 55 | 0 | 99 |
| 40 | percussion | 7 | 524 | 99 | 50 | 0 | 99 |
| 40 | percussion | 11 | 466 | 82 | 63 | 0 | 99 |
| 48 | percussion | 11 | 466 | 99 | 75 | 3 | 99 |
| 49 | drum | 4 | 187 | 74 | 19 | 0 | 99 |
| 52 | drum | 4 | 177 | 71 | 28 | 0 | 99 |
| 52 | percussion | 7 | 454 | 80 | 57 | 0 | 99 |
| 54 | drum | 4 | 172 | 92 | 23 | 0 | 99 |
| 59 | percussion | 1 | 415 | 77 | 38 | 1 | 99 |
| 64 | drum | 4 | 172 | 84 | 23 | 0 | 35 |
| 67 | drum | 4 | 172 | 88 | 23 | 0 | 99 |
| 74 | drum | 3 | 164 | 99 | 50 | -5 | 99 |
| 76 | percussion | 11 | 422 | 77 | 75 | 2 | 99 |
| 78 | drum | 4 | 173 | 99 | 23 | 0 | 99 |
| 78 | drum | 5 | 231 | 99 | 24 | 0 | 99 |
| 81 | drum | 4 | 183 | 80 | 46 | 0 | 99 |
| 81 | percussion | 11 | 466 | 99 | 39 | 0 | 99 |
| 82 | percussion | 7 | 524 | 86 | 50 | 0 | 99 |
| 82 | percussion | 10 | 466 | 99 | 53 | 0 | 99 |
| 84 | drum | 2 | 509 | 99 | 50 | 0 | 99 |
| 84 | percussion | 9 | 511 | 99 | 36 | -5 | 99 |
| 85 | drum | 12 | 524 | 99 | 77 | 0 | 99 |
| 85 | percussion | 11 | 422 | 92 | 50 | 0 | 99 |
| 86 | percussion | 11 | 524 | 99 | 76 | -7 | 99 |
| 86 | percussion | 12 | 524 | 99 | 60 | 5 | 99 |
| 88 | percussion | 12 | 572 | 99 | 83 | 0 | 99 |
| 89 | drum | 4 | 173 | 80 | 23 | 0 | 99 |
| 89 | drum | 5 | 231 | 86 | 24 | 0 | 99 |
| 90 | percussion | 4 | 572 | 99 | 42 | 3 | 99 |
| 91 | percussion | 6 | 524 | 99 | 50 | 0 | 99 |
| 94 | drum | 5 | 210 | 77 | 33 | 2 | 99 |
| 98 | drum | 5 | 454 | 74 | 24 | 0 | 99 |
| 99 | drum | 9 | 454 | 67 | 50 | 0 | 99 |
| 99 | percussion | 6 | 466 | 98 | 64 | 0 | 99 |

Image `571543ab518406dbd8206f1732772969bf7d86a7c8cc583dbb6926de10731851`
covers 7,437 direct and 288 shared PCM targets. Of 8,100 targets,
369 still lack an assignment and six lack a velocity layer.

### Recovering the tails of 466 and 231

Start at `571543ab`. Restore the four mono sources below with the
[procedure for 179 and 425](#extending-the-tails-of-179-and-425),
using a 220 ms anchor, the same preparation gain and overlap
normalization. In each case offset zero wins among offsets 0–49
with correlation above 0.99999. Keep the 106–113 ms crossfade,
but extend the fit to 180 ms. These are the source WAV hashes.

| Record | Index | Stored Hz | SHA-256 | Fit scale (dB) |
|---|---:|---:|---|---:|
| Nj | 466 | 31600 | `d8ef4e85d26a04d1c2c1e524ad647309873430d317fa4cb2d06c6c0109c14f6c` | 3.7970287137310086 |
| Nk | 466 | 22050 | `ca412503d796075bfd5fae2987fda108279ea0a542554d3af740fdd703021c5a` | −0.6410850242193568 |
| Nl | 466 | 31600 | `a8a05cdeb835528d1061e53f981bb574917be2b94badb3558df649029e313044` | −3.562605063496384 |
| HD | 231 | 31600 | `642a8bb64a1a75b36a14ef42ecf2b03cbb4fde4543d7f06d0f6d558b8c91414a` | −0.6412428486291142 |

The first trial `2fe7d6f2` overestimates the final audible
interval in five strikes. In the second trial use
`pad_source.apply_gain_curve` before rounding to PCM16. Leave
the gain at 0 dB through 145 ms, interpolate in dB to the value
below at 150 ms and hold it to the end. Retain the existing ROM
gain. After aligned packing all four records start and end at
zero. First differences use zero-based frame numbers.

| Record | Original frames | New frames | First difference | Final adjustment (dB) |
|---|---:|---:|---:|---:|
| Nj | 3606 | 5688 | 3469 | 0 |
| Nk | 2561 | 3969 | 2444 | 0 |
| Nl | 3637 | 5688 | 3493 | −2.55 |
| HD | 3606 | 5688 | 3518 | −1.35 |

Image `27cf969f21032745e39e5ff2103cee69085aa5b53e29833d4f5fea0c99ed24b7`
has 3,442 bytes free. All other 995 records and the assignment
counts are unchanged. The coverage comparison finds 21 affected
targets in programs 40, 48, 81, 82 and 99 for 466 and in 78 and
89 for 231. The 466 layers still cover only velocities 48, 80
and 112.

### Auditioning a continuous drum source on 466

Start at `27cf969f`. The dry sweep at velocities 1–127 does
not establish factory split points. Compare two playback models
under firmware 1.02. In `38531d81`, keep Nj, Nk and Nl and
extend the ranges to 1–63, 64–95 and 96–127 respectively.
These cut points are midpoints between anchors. Verify that
only the range fields in the three slots starting at
`0x1fec02a` change. In the second trial, use Nl alone at 1–127.

To reproduce the second plan, run
`tools/drum_velocity.py ORIGINAL TRIAL --audition 466 112`
with both files in the same directory. This opt-in operation
requires three fixed-key anchors with identical controls. It
selects the requested anchor across the full range and removes
displaced sources only when no voice still references them.
The default expansion still requires identical source names.

The single-source trial produces
`87b7a56b6ccc2c1e56a97a8740b5dc713b815b03f11ce601cb4b007e1ec93ab8`.
It removes Nj and Nk, retains all 997 remaining packed sample
records byte for byte and leaves 22,812 bytes free. The only
selection changes in the 8,100-target grid are the 48 and 80
strikes in each of the five placements of 466. Directory
renumbering is ignored by resolving each record by name. The
slot and byte savings are useful for longer decays. The trial
remains provisional at the softest velocities.

### Extending five more stored drum and percussion fits

Start with `87b7a56b`. Use the mono PCM16 WAV of each original
record as the prefix for `pad_source.py --extend-wav`. Supply
the indexed take below, its original stored rate, a 220 ms
anchor and preparation gain 14.105803030820947 dB. The first
half of each stored fit correlates above 0.99999 with the longer
anchor at offset zero. Fit one gain by least squares over the
full overlap, using the same gain for both channels of stereo
inputs. The tool rejects rate and channel changes, a shortened
interval or an attack correlation below 0.995 on either channel.

| Record | Index | Rate (Hz) | Indexed take SHA-256 |
|---|---:|---:|---|
| Mf | 422 | 40103 | `b7948cc3959388cf274c9c8e620fa5756e805f6e4869e85576e657d80e598fa9` |
| GB | 183 | 31600 | `c6fc8767901636a138856475c157887bc67d54efcc5d33e930182ff07f3174ea` |
| NQ | 454 | 23000 | `322d613907aee8300ba020b751cf80c9b9f362a67bced0a7cafc2f56fdff1408` |
| GI | 187 | 31600 | `d3bb13489468289242233ba83817e2ebecb2194929d25fd3f17505fed3393a2e` |
| Fw | 173 | 30000 | `3afb2fad6e4ed3011700020e229ac8bfd9bc178e9065beaad139a863493c6395` |

Use the four values of `--splice-frames` in the table below.
The last value is exclusive. For nonzero adjustments, supply
`--gain-point` at zero and at the start of the ramp, both at
0 dB, then at the end with the stated adjustment. Hold that
gain through the remaining frames and retain the existing ROM
source gain. Pack with PCM alignment enabled.

| Record | Splice frames | Ramp (ms) | Final dB | Original frames | First packed difference |
|---|---|---|---:|---:|---:|
| Mf | 0 6256 6537 8021 | — | 0 | 6581 | 6418 |
| GB | 0 4930 5151 6320 | — | 0 | 5281 | 5060 |
| NQ | 0 2438 2599 3450 | 96–100 | +0.88 | 2671 | 2229 |
| GI | 0 3350 3571 4740 | 96–100 | +0.15 | 3669 | 3123 |
| Fw | 0 4680 4890 6000 | 146–150 | −0.45 | 4984 | 4439 |

The five CLI outputs match the development WAVs byte for byte.
Image `6b7feeeb989dae19f00cfcdd8dc68672dc46ca8d11a40b0df987df92037e8662`
retains 12,122 free bytes. All five packed records begin and end
at zero. The remaining 992 records are unchanged. The affected
grid contains 81 strikes on Mf, six on GB, 15 on NQ, four on GI
and six on Fw. Index 187 at 112 uses GJ and is unaffected.

### Separating indices 412 and 424 at high velocities

Start with `6b7feeeb`. Search 340 usable dry factory strikes on
120 of 123 unassigned pads against the first dry strike per
index and velocity. Compare indices 1–583 except the missing
attack of 393 at 48. Use a 441-frame alignment margin with
60 ms attack and decay windows. Of 108 pads with all three
velocities, 16 have the same unique attack leader at 0.995.
Another 33, all percussion pad 6, have **both** 412 and 424
above 0.995 at 48, 80 and 112. The lowest correlation of either
leader is 0.99727. No third candidate exceeds 0.61609.

Record dry indices 412 and 424 twice each at 32, 48, 64, 80,
96, 112 and 127 on drum pad 1, level 72, centered, tune 0,
attack 0 and decay 0. Hold for 350 ms with 1050 ms windows.
Up to 112 the cross-index attack correlations exceed 0.9989
and absolute gain differences are below 0.011 dB. At 127 the
correlation drops to 0.9263 and 424 is 0.785 dB quieter.

For each ambiguous pad compare the factory sound with temporary
412 at 112 and temporary 424 at 127. Use
`pad_index_probe.py compare PROBE --dry INDEXED` for the latter.
Check the paired MIDI schedule, indexed sound and control
messages, preamp settings, raw captures and extracted WAVs.
Compare both strikes to the dry references at the same velocity.
Require two or more independent references per index. Every
repeat of a unique winner must reach 0.995 and every repeat of
each rival must fall below 0.995. Withhold the identification
when the replacement does not independently resolve to the
requested index.

The 33 comparisons at velocity 127 separate into two groups.
Replacing the factory sound with 424 in programs 11, 45 and 73
gives correlation 0.92630–0.92633 and a gain change of about
−0.784 dB. Both dry repeats identify the original as 412.
The other 30 originals and all 33 replacements identify as 424.
Those 30 paired strikes stay above 0.99987 correlation with
less than 0.00076 dB absolute gain change.

Use MQ, the extended version of D412V080, for the common
waveform. Remove Mj and Mk from the previous 424 layers.
A trial using only MQ for both indices fails both strikes on
412 at 127. Prepare a new mono Mj from the first dry strike
on 412 at 127, WAV SHA-256
`7fa2cb6da86b9103d3b26e54b7bbe832311188f7c0040ad5e611825fc152b912`.
Use `pad_source.py` at 24,000 Hz with a 225 ms anchor and
9.450721252258255 dB gain (the velocity 80 fit gain plus
20 log10(80/127)). Keep the same −5.200579569706381 dB source
correction as MQ. The new source has 5,400 frames. The second
strike at 127 is independent of this fit.

To locate the switch, play two strikes on each index at every
velocity from 113 through 126 with 250 ms gates and a 650 ms
window. Compare attacks to both pairs of dry references at
127. For 412, all 22 strikes from 113 through 123 select the
common waveform. All six strikes from 124 through 126 select
the harder waveform. For 424 all 28 select the common waveform.
Fit 412 with MQ at 1–123 and Mj at 124–127. Fit 424 with MQ at
1–127. The chosen ranges extrapolate between measured velocities
below 113. The 127-only distinction in the initial trial was
insufficient.

Recheck the 28 original assignments of 412 or 424 with a fresh
bypassed strike at 127. All use centered pan and tune 0. Change
percussion pad 6 from 424 to 412 on 10, 17 and 74 and from 412
to 424 on 93. These changes preserve the lower-velocity
waveform while correcting the hard strike.

For the unassigned pads, use velocity 112 to compare the
original with the proposed sound, and a tuned dry strike for
the control fit. Require attack correlation ≥0.995 and absolute
gain change ≤0.05 dB in the substitution test. Use the fixed
window fits with 0.12 dB tolerance, retrying short decays.
On 45 percussion 6 widen the comparison margin to 441 frames
for the control fit. Ten pads without a unique fit stay open.
The following 39 assignments add 117 grid targets.

| Program | Layer | Pad | Index | Level | Pan | Tune | Decay |
|---:|---|---:|---:|---:|---:|---:|---:|
| 04 | percussion | 6 | 424 | 95 | 50 | +0 | 99 |
| 09 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 10 | drum | 4 | 225 | 89 | 50 | -3 | 99 |
| 10 | drum | 5 | 254 | 89 | 50 | -3 | 99 |
| 11 | percussion | 6 | 412 | 99 | 50 | +0 | 99 |
| 19 | percussion | 6 | 424 | 98 | 50 | +0 | 99 |
| 20 | percussion | 6 | 424 | 83 | 50 | +0 | 99 |
| 21 | percussion | 6 | 424 | 83 | 50 | +0 | 99 |
| 22 | percussion | 6 | 424 | 80 | 50 | +0 | 99 |
| 24 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 25 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 32 | percussion | 6 | 424 | 94 | 50 | +0 | 99 |
| 34 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 35 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 43 | percussion | 6 | 424 | 94 | 50 | +0 | 99 |
| 44 | percussion | 6 | 424 | 96 | 50 | +0 | 99 |
| 45 | percussion | 6 | 412 | 99 | 50 | +0 | 99 |
| 52 | percussion | 6 | 424 | 85 | 50 | +0 | 99 |
| 54 | percussion | 6 | 424 | 98 | 50 | +0 | 99 |
| 55 | percussion | 6 | 424 | 97 | 50 | +0 | 99 |
| 56 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 57 | percussion | 6 | 424 | 94 | 50 | +0 | 99 |
| 59 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 60 | percussion | 6 | 424 | 96 | 50 | +0 | 99 |
| 61 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 63 | percussion | 6 | 424 | 94 | 50 | +0 | 99 |
| 64 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 67 | percussion | 6 | 424 | 98 | 50 | +0 | 99 |
| 69 | percussion | 6 | 424 | 91 | 50 | +0 | 99 |
| 73 | percussion | 6 | 412 | 80 | 50 | +0 | 99 |
| 75 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 79 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 80 | percussion | 6 | 424 | 99 | 50 | +0 | 99 |
| 82 | drum | 4 | 225 | 99 | 46 | +0 | 99 |
| 87 | drum | 5 | 254 | 80 | 39 | +0 | 99 |
| 88 | drum | 4 | 225 | 75 | 23 | +0 | 99 |
| 91 | drum | 5 | 254 | 95 | 55 | +0 | 99 |
| 96 | percussion | 6 | 424 | 89 | 50 | +0 | 99 |
| 98 | percussion | 6 | 424 | 98 | 50 | +0 | 99 |

Image `28c7b5b4bdb615689be2896685c041cf51bc220a7f74077e815574551a254058`
covers 7,554 direct and 288 shared PCM targets, with 252 missing
assignments and six missing layers. The changes to the sample
directory are confined to replacing Mj and removing Mk. All
other packed sample records match the original. The reconstructed
indices describe observed playback. They do not establish the
original physical addresses of the factory waveforms.

### Candidates across velocities

A pair of leaders per strike can hide a third matching index.
Use `match_preset_audio.py --all-attacks` to retain the best
attack correlation for **every** distinct index. Pass this report
to `pad_index_probe.py plan OUTPUT --attacks REPORT --intersect`
to propose substitutions. The default search still requires a
unique leader on each strike.

The intersection must contain one index that scores at least
0.995 on every repeat at 48, 80 and 112. For each rival reaching
that threshold at least once, require a measured score below it
on another strike. A missing reference cannot eliminate a rival.
Reject incomplete score lists and unusable observations.

On the remaining 84 pads, repeat the 441-frame dry search above
with all scores retained. Of 223 usable strikes, 70 are at 48,
81 at 80 and 72 at 112. Fifteen pads lack at least one velocity.
Another 26 have a velocity without a passing index and 16 have
multiple common indices. The remaining 27 are candidates for
further tests, including ten without a unique control fit in
the previous round. None change the image or coverage counts.

### Factory pads distinguished by a subset of velocities

Start from `28c7b5b4`. Of the 27 cross-velocity candidates,
retain the ten unresolved control fits as open. Check the other
17 with same-kit sound substitutions at 112. Record the factory
pad, change only its sound index in the temporary kit, then
record a second strike. Compare the pair with effects bypassed.
Require attack correlation of at least 0.995 and absolute gain
change of at most 0.05 dB. Use a third strike with dry controls
and the estimated pitch for fixed-window fitting, with 0.12 dB
gain tolerance and short decay retries.

Use `pad_index_probe.py plan OUTPUT --attacks REPORT --intersect
--unique-at-probe --velocity 112` on the complete dry scores
to check which candidates have no rival on any repeat at 112.
Only 14 of the 17 meet that condition. The other three require
an additional comparison. Repeat the selection at 48.

| Program | Layer | Pad | Candidates at 112 | Unique at 48 |
|---:|---|---:|---|---:|
| 32 | percussion | 5 | 427, 429 | 429 |
| 54 | drum | 11 | 371, 372, 376 | 371 |
| 84 | percussion | 4 | 108, 119 | 108 |

Repeat the substitutions for these three pads at 48 with
1,450 ms gates and 3,100 ms windows. The minimum correlation
is 0.99898 and the maximum absolute change is 0.01956 dB.
Each of the 17 pads has one control fit at 112. Use decay 99
for a constant gain fit. Only program 84 requires a falling
envelope in this group.

| Program | Layer | Pad | Index | Level | Pan | Tune | Decay |
|---:|---|---:|---:|---:|---:|---:|---:|
| 11 | percussion | 2 | 461 | 91 | 50 | +0 | 99 |
| 11 | percussion | 5 | 430 | 93 | 59 | +0 | 99 |
| 14 | drum | 4 | 176 | 82 | 23 | +0 | 99 |
| 21 | percussion | 1 | 413 | 71 | 38 | +0 | 99 |
| 31 | percussion | 2 | 413 | 99 | 56 | +0 | 99 |
| 32 | percussion | 1 | 413 | 83 | 38 | +0 | 99 |
| 32 | percussion | 5 | 429 | 66 | 56 | +0 | 99 |
| 34 | percussion | 1 | 413 | 93 | 38 | +0 | 99 |
| 38 | drum | 11 | 358 | 74 | 61 | +1 | 99 |
| 42 | drum | 11 | 362 | 71 | 59 | +0 | 99 |
| 45 | percussion | 5 | 430 | 89 | 57 | +0 | 99 |
| 54 | drum | 11 | 371 | 85 | 61 | +0 | 99 |
| 73 | percussion | 1 | 413 | 85 | 39 | +0 | 99 |
| 77 | percussion | 1 | 413 | 90 | 37 | +0 | 99 |
| 80 | percussion | 1 | 413 | 99 | 38 | +0 | 99 |
| 84 | percussion | 4 | 108 | 99 | 50 | +0 | 44 |
| 88 | drum | 2 | 129 | 99 | 50 | +1 | 99 |

Image `ee9796b5dcc6a68c7230374d70d42c8f3ef880720af04653b9975c4453553152`
keeps every packed sample record unchanged. The 51 new targets
bring the total to 7,605 direct and 288 shared PCM selections.
All other entries in the coverage report are identical. The
201 unresolved pad targets correspond to 67 pads. Six bass
layer targets also remain open.

### Longer tails for program 38 drum pad 11

Start from `ee9796b5`. Record index 358 on drum pad 1, key 36,
channel 10, kit 00 with dry controls, 3,400 ms gates and
4,400 ms windows. Capture two repetitions at 48, 80 and 112.
Use the second strike at 80 for LD (48 and 80) and the second
strike at 112 for LE. Keep the assignment and source gain of
−5.200579569706381 dB. Only index 358 references these records.

| Name | Dry WAV SHA-256 | Rate (Hz) | Anchor (ms) | Fit gain (dB) |
|---|---|---:|---:|---:|
| LD | `e9cda9d8b3e620fdfcf1228cccca259c9a6ac59b030c06ad546567c61233a1f9` | 26000 | 1350 | 13.464995931538521 |
| LE | `b4ef9b6cb5e29d98b1e69d361cec57e3e16ea8701ebf815b619dfa3a8373259e` | 24000 | 1900 | 10.54219191111337 |

Run `pad_source.py MANIFEST SHA256 OUTPUT --rate RATE --anchor-ms MS --gain-db GAIN`.
The first trial with just these arguments underestimates the
first 50 ms by 0.92–1.05 dB. For both records append
`--gain-point 0 1 --gain-point 35 0.9 --gain-point 80 0.35 --gain-point 150 0.1 --gain-point 240 0`.
This empirical correction leaves the late decay unchanged.
The CLI reproduced both source WAV files byte for byte.

Build with PCM alignment. The packed mono records have 35,100
and 45,600 frames respectively. Both start and end at zero,
without loops. At the stored pitches the durations increase by
383.91 and 318.83 ms. The internal rates are reconstruction
choices. Acquisition and output remain at 44.1 kHz.

Image `43a917bb97d967dafa55e064f7dea07c9c2148731fcab72af98e26c842088bc6`
saves 1,418 bytes of PCM, leaving 9,628 bytes free. The sample
comparison identifies only LD and LE as changed. Rebuilding
the coverage report reproduces all 8,100 targets, with three
selections of changed audio on program 38.

### Index 129 on program 88 drum pad 2

Start from `43a917bb`. The same late level and octave differences
appear on dry index 129 and on the factory pad transposed up one
semitone. In the hard dry strike the 220–230 ms interval still
measures −83.3 dBFS in the louder channel. The previous F4
source ended after 216 ms. A 225 ms trial at 22,400 Hz passes
the three level and band comparisons but still cuts into this
decay and leaves 730 bytes free.

Record two dry strikes per velocity on drum pad 1, kit 00, key
36, channel 10. Use 550 ms gates and 1,250 ms windows. Take the
second strike at each velocity. Refit all three at 18,000 Hz
with 265 ms anchors. Retain the −5.200579569706381 dB source
gain in the plan. These rates describe the reconstructed bank.

| Record | Velocity | Extracted WAV SHA-256 | Fit gain (dB) |
|---|---:|---|---:|
| F2 | 48 | `822e150818d034a7dc591a076ee9f62b9edacf0468e4d5b1290f62529e2aab83` | 17.90184113628376 |
| F3 | 80 | `9a879f4617e8fe38b8f94462a90eec416c034f248f51ae2a672d52f983e0504b` | 13.464995931538521 |
| F4 | 112 | `dc5ffd3d42cc8539d1bb86418a0048c96c0b60f898ce9813921ef510d5a46579` | 10.54219191111337 |

Run `pad_source.py MANIFEST SHA256 OUTPUT --rate 18000 --anchor-ms 265 --gain-db GAIN`.
To compensate for the observed level drop after the attack, append
`--gain-point 0 0 --gain-point 40 0 --gain-point 85 0.7 --gain-point 180 0.7 --gain-point 250 0`
to all three commands. The same curve preserves the first 40 ms
and the last 15 ms. All three source WAVs reproduce byte for byte.

Build with PCM alignment. Image
`bec14627c18f5b945cac10118c7265bef850ad87d49a161fa8434482ee97be08`
retains 2,350 free bytes. Only F2, F3 and F4 change, each to
4,771 mono frames with zero first and last samples. They grow
by 48.88, 47.90 and 48.88 ms respectively. All 8,100 routing
targets remain identical. Only the three strikes on program
88 drum pad 2 select the changed PCM.

### Six one-shot layers for bass 625

The six remaining missing bass targets in `bec14627` all belong
to program 12. Keep the three existing velocity 80 layers.
For velocities 48 and 112 compare the indexed dry attacks at
43, 52 and 60 to the earlier indexed bass archive. The best
match at each key is 625 at the same velocity (minimum 0.9987
to four decimals). No other index reaches 0.736 on any of the
six. The signals decay during the 2,150 ms gate. Store six
individual one-shots. No interpolation of the velocity ranges
or extrapolation to other keys is implied by this grid.

Use the dry recordings from the program 12 and 13 comparison.
Run `bass_source.py MANIFEST SHA256 OUTPUT --lead FRAMES --minimum HZ --maximum HZ --gain-db DB`.
Give the same rate for both bounds. Use the full source, mono,
without a loop. The calibrated gains are 17.82 dB at 48 and
10.45 dB at 112. These are empirical reconstructions.

| Name | Dry WAV SHA-256 | Lead (44,100 Hz frames) | Stored Hz |
|---|---|---:|---:|
| L625N043 | `a612e39cd350f69bb17c742e4069879713e532ad7f0c6989b272ee22b70d1754` | 12789 | 11500 |
| L625N052 | `b644b3151e99670c2ba74d1149482af12134d09b0496a4539555bf9b32c8d1d7` | 9261 | 13000 |
| L625N060 | `7480e73f7424e451ad6b17faef077b2867debf5a3a466a7942dcb40abcea6d13` | 10584 | 13000 |
| H625N043 | `3e82edfb7d719af59145196de5f7408645d068697812a4bf86016879a5fbe5d9` | 32414 | 16000 |
| H625N052 | `107de62817a9f85a5b82c30b000d2dd3bb2b5630c16ababa0428f7448938b73c` | 21168 | 21500 |
| H625N060 | `af5779328fef70228c8741f49b374ffc7fd668a8d0f1adbf35c5c73e5408459b` | 18522 | 26000 |

Apply the following optional `--gain-point MS DB` pairs in
stored time. Interpolate in dB, then hold the last value.
The corrections reduce excess late energy in the development
renders. The fitter rejects these curves on looped sources.

| Name | Points (ms, dB) |
|---|---|
| L625N052 | (0, 0), (88, 0), (100, −14), (140, −22) |
| H625N052 | (0, 0), (300, 0), (350, −0.9), (390, −1) |
| H625N060 | (0, 0), (275, 0), (300, −10), (350, −20) |

Append the six layers in table order to MB000625. Use level
99, a single key matching the root in the name and a single
velocity, 48 for L and 112 for H.

#### Fitting the six records into the v1.02 directory

There are 996 samples before this change. Free three directory
entries to stay at the firmware limit of 999. Keep every
multisample index and the separate detuned voices in 597.

* B597N043 and B622N043 use the same WAV and frame selection.
  The same holds for B597N060 and B622N060. Both pairs have
  identical packed loop indices, lengths and playback rates.
  The B622 copies are 0.716 dB quieter. Point the 597 layers at
  the corresponding B622 records. Remove the two B597 copies.
  Increase the program 24 bass level from 97 to 98, leave
  the pad at 72 and set B597N052 source gain to −0.521 dB
  to offset this program change on key 52.
* Replace My with Mm on 428 and 435. Keep level 64 on 428.
  Keep Mz for the separate hard strike on 435. Record dry
  indices 426, 428 and 435 twice per velocity, key 36,
  950 ms gate, 1,700 ms window. Relative to 426 at 112, the
  second strike of 428 at 112 measures −14.390 dB, matching
  the firmware level table within 0.002 dB. The lower two
  velocities of 435 match the corresponding attacks of 426.
  The attack at 112 differs by +0.878 dB.
* Refit Mm and Mz with `pad_source.py`, 725 ms anchors and
  the existing source gains. For Mm use 426 at velocity 80,
  repeat 2, WAV SHA-256
  `3e0a2f7130258e0e3c1ee3b6b8ac3404fb9a28759e2db6141958b592ca98959b`,
  11,000 Hz and 13.464995931538521 dB. For Mz use 435 at
  112, repeat 2, WAV SHA-256
  `421b3a7c805c1d1227c768d63632023c3694ea2030d01d49e893edeb058111e8`,
  9,000 Hz and 10.54219191111337 dB. Preserve all eight new
  WAVs locally. Rerunning the two source tools reproduced
  each WAV byte for byte.
* Set decay 99 on the 46 factory pads selecting 426, 428 or
  435. The earlier value 0 stops the sound soon after Note
  Off. Even the longer source with decay 0 fails on the
  hardware comparisons. Decay 99 models the measured tail.
  The original stored control values are unknown.

The development and independent transient measurements both
showed the dominant peak of key 52 at 48 below the hardware
peak. Add +2 cents only to L625N052 in the 625 layer table.
With PCM alignment the image changes in exactly one byte at
decimal offset 33,492,948, from 0 to 2. This is a fitted
correction to the reconstructed source.

Image `e06f5f4d8b67c0dec6d1a2e7f50534f513ffbb7612cb51a06efb7f88a9e1f7ef`
has 999 samples and 3,178 bytes free. Compared with
`bec14627`, six records are added, three removed and three
modified (B597N052, Mm and Mz). The six one-shots, both
percussion records and three affected looped bass records
all start and end at zero. At each loop entry the sample is
zero and both crossings have the same direction. All 900
bass targets have selections, 891 direct and nine shared.
Across all 100 programs 7,611 selections are direct, 288
share PCM and 201 lack an explicit drum or percussion pad.
Coverage records assignments, not audio or timing acceptance.

### Paired gain comparisons on factory drums

Use `tools/pad_index_probe.py resolve-gain FIRST SECOND` with two
verified substitution manifests. For each pad, record the original
and one candidate, reload the kit and repeat with the other candidate.
Keep effects bypassed and use velocity 112, a 450 ms gate and a
1,600 ms window. Require four distinct recordings, matching setup,
and attack correlations of at least 0.995 between originals and
between each original and its substitute. Original gains must agree
within 0.05 dB. Select an index only if it preserves gain within
0.05 dB and the alternative changes gain by at least 0.5 dB.

Of 16 pairs, 14 separated. On those pairs the originals differed by
at most 0.00081 dB, while substitutions differed from the originals
by up to 7.005 dB. Nine pads also had a single consistent control
fit across both originals. Leave the other seven pads open.

| Program | Drum pad | Index | Level | Pan | Tune | Decay |
| --- | --- | --- | --- | --- | --- | --- |
| 18 | 4 | 227 | 71 | 33 | 0 | 99 |
| 18 | 7 | 256 | 65 | 73 | 0 | 99 |
| 29 | 6 | 226 | 84 | 50 | 0 | 99 |
| 47 | 4 | 226 | 59 | 33 | 0 | 99 |
| 47 | 5 | 227 | 53 | 33 | 0 | 99 |
| 82 | 5 | 229 | 99 | 55 | 0 | 99 |
| 84 | 5 | 229 | 89 | 55 | 0 | 99 |
| 86 | 5 | 229 | 75 | 24 | 0 | 99 |
| 88 | 5 | 227 | 75 | 24 | 0 | 99 |

Local image `c308984e0b9c737df32141efa763e21fc8f3f57e1832e202c1f770e494e38b66`
retains every packed sample record from `e06f5f4d`. Only the 27 targets
for these nine pads change in the coverage grid. There are 7,638 direct
and 288 shared selections, with 174 targets still open across 58 pads.

### Short drum filter sweeps

Five pads with a repeatable sound index changed gain substantially
when property 46 was set to 99. Probe 0, 15, 30, 45, 60, 75, 90 and
99 at velocity 112 to locate the factory setting by gain. Code 0
had no detectable attack on any of the five pads. Use these coarse
runs only for choosing the next three codes.

Reload the kit with effects bypassed. Record the factory value and
three adjacent settings at velocities 48, 80 and 112, with a 900 ms
gate and 1,650 ms window. For example, after recording the plan for
program 27, compare the 12 strikes as follows.

```sh
python3 tools/pad_filter.py compare "$folder" 27 4 72 73 74 \
    --velocity 48 --velocity 80 --velocity 112 --window-ms 1650 --short
```

For this pad the default 50 ms windows give only two active channel
measurements at velocity 48. The minimum is four. The short mode
uses fractional alignment and ten 10 ms windows, keeping the same
activity threshold, correlation floor of 0.995 and RMS error limit
of 0.03 dB. Require one common match across all three velocities.
Store the measured code as `controls.filter_frequency` in the input
to `assign_factory_pads.extend`. An omitted filter still defaults to 99.

| Program | Drum pad | Index | Level | Pan | Tune | Filter |
| --- | --- | --- | --- | --- | --- | --- |
| 27 | 4 | 227 | 87 | 23 | 0 | 73 |
| 28 | 4 | 227 | 70 | 23 | 1 | 72 |
| 29 | 10 | 226 | 99 | 50 | 0 | 56 |
| 30 | 4 | 226 | 74 | 23 | 0 | 73 |
| 86 | 4 | 227 | 89 | 23 | 0 | 40 |

Across the 60 independent fine sweep strikes, the largest matching
error was 0.00638 dB and all adjacent errors were at least 0.18729 dB.
Use the paired gain indices above, level and pan from
a temporary change to 72 and center, and the working envelope of
attack 0 and decay 99. The sweeps identify the frequency setting
on the hardware. They do not independently establish the velocity
depth or the envelope bytes.

Image `12509f929b77fc0581084d49c15897fd21ee78e578fb4cb79f5cce2ee1b4ae5d`
retains every packed sample record from `c308984e`. The only coverage
changes are these 15 selections. Of 8,100 targets, 7,653 are direct,
288 share PCM and 159 remain open across 53 pads.

### One continuous velocity range for drum 226

The earlier H4 and H5 records both ended around 117 ms. Replace
them with one longer mono H5. A dry sweep at level 72 covers every
velocity from 1 to 127 on drum pad 1 of program 00. Velocities
3–127 have usable attacks. Relative to a separate velocity 127
strike, correlation is at least 0.99735 and gain follows
20 log10(velocity / 127) within 0.018 dB. The first two attacks
were below the detector threshold. Repeat 1, 2, 3, 4 and 8 five
times each at pad level 99. All 25 attacks are usable and match
the same reference with correlation above 0.9978. Set a single
key 64 layer to cover velocities 1–127 at level 99.

Use twelve independent stereo strikes at velocity 127 and level 72,
350 ms gate, 1,200 ms capture window. The local manifest SHA-256 is
`5a4e140984ad231ee17d860a35c6104f1325c371dca6ea8eba748fb3c84505ea`.
Use the first WAV digest as the positional digest of `pad_source.py`
and supply the remaining eleven in order with repeated
`--average-with SHA256` arguments. Set `--rate 43403 --anchor-ms 200
--gain-db 9.450721252258255`. Align repeats to the first strike
at fractional sample resolution before averaging. Each must have
attack correlation at least 0.999 and absolute gain change at most
0.02 dB. Each aligned interval must correlate with the mean by at
least 0.999. The measured minimum is 0.99925.

The resulting 8,680-frame mono WAV has SHA-256
`130bc12256b497df6815db9b27df82818f6407e38445e621e2bbc57833158ae9`.
Retain the H5 plan gain of −5.200579569706381 dB. The local image
`75628cc23219f09ab5b6a5f6e83feed56522d1d4541b3661d0f6f95e911c97d5`
has 998 records and 1,564 bytes free. All other packed sample
records are unchanged. Compare the coverage grid by sample name
after the directory renumbering. Only index 226 changes source,
with no change to the 7,653 direct or 288 shared selections.

### Factory ties separated at velocity 127

Run `tools/pad_index_probe.py resolve-attacks` on two or more
substitution manifests for the same pads. Compare every unedited
pair and require correlation of at least 0.995 and absolute gain
change of at most 0.05 dB. Require exactly one replacement meeting
both limits and every rival at or below 0.98 correlation. Each
substitution uses two distinct recordings with the kit reloaded
between candidates. The result identifies the winner among the
tested candidates.

At velocity 127, use 450 ms gates and 1,600 ms windows for the
short group and 1,450 ms gates and 3,100 ms windows for the cymbals
on pad 11. Bypass master effects. The lowest correlation between
factory repeats is 0.99843 and their largest gain change is under
0.026 dB. All winning replacements reach 0.99955 correlation and
differ by less than 0.017 dB. The closest rival reaches 0.95345
at most. Compare a dry take of each pad with all unedited repeats
using the 0.12 dB fixed-window fit and short decay retry.

| Program | Drum pad | Candidates | Winner | Level | Pan |
| --- | --- | --- | --- | --- | --- |
| 01 | 3 | 112, 115 | 115 | 77 | 50 |
| 06 | 3 | 112, 115 | 112 | 85 | 50 |
| 03 | 11 | 371, 372, 376 | 371 | 80 | 61 |
| 16 | 11 | 371, 372, 376 | 371 | 74 | 59 |

All four fits give tune 0 with constant gain. Use decay 99. Program
17 drum pad 4 selects 497 over 479 and program 31 drum pad 4
selects 176 over 455. Leave both open pending control verification.

Image `df88b679ef61bde3efaba88f6d99936730883790b5105edd1bccb1c389d0c6fc`
keeps every sample record from `75628cc2`. Only the 12 new grid
selections change. There are 7,665 direct and 288 shared selections,
with 147 open targets across 49 pads.

### Velocity switches on kicks 112 and 115

Starting with `df88b679`, play both indices separately on program 00,
drum pad 1, MIDI channel 10, note 36. Use dry controls, level 72
and tune 0. Sweep velocities 1–111 with a 300 ms gate and 650 ms
capture window. Compare the first 60 ms with both prior dry repeats
of the same index at 80, 112 and 127 using fractional alignment.
Combine this sweep with the previous measurements at 112–127.

Both indices use the same switch positions. Map key 64 at level 99
with `drum_velocity.assign_ranges`. Each pair specifies the first
velocity and the sample name. The next start sets the exclusive
upper bound and the final layer includes 127.

| Index | 1–100 | 101–112 | 113–127 |
| --- | --- | --- | --- |
| 112 | Ee | Ef | Ej |
| 115 | Ee | Ef | Ek |

Initially keep Ee and Ef from 112. Both indices had matching attacks at 48,
80 and 112. Reuse the two former 115 record slots for separate
hard strikes. For each index, use both velocity 127 repeats from
the 72-strike dry sweep with `pad_source.py --average-with` at
11,500 Hz, 240 ms and 9.450721252258255 dB. Retain the plan gain
of −5.200579569706381 dB. Each new mono WAV has 2,761 frames.

| Name | WAV SHA-256 |
| --- | --- |
| Ej | `7e9f674037882e62ad07f2d96c67c4a52eeea8cd73e231e529b03ea1c2fc7210` |
| Ek | `4a4784a11155959cf43bd35b36930d36d2c5f95e9cdc1229c79ab99d2c10c5ed` |

At velocities 48, 80 and 112 all four pairwise comparisons of
the two indices at each velocity have attack correlation above
0.99990 and absolute gain difference below 0.00113 dB. At velocity
127 correlation falls below 0.954 and the gain difference is about
0.951 dB. This supports sharing only the first two records.

The first trial `1ac386c0` truncated the lower layer at about
167 ms. Refit Ee from the two velocity 80 repeats of 115 in the
same 72-strike dry sweep. Average before fitting, use 200 ms at
10,850 Hz and 13.464995931538521 dB, then keep the previous plan
gain. This stores 2,171 frames in place of 2,173. WAV SHA-256 is
`f9e8ac960bc4fe304662bc7b8bf00a786ad652575548dce3192987c1d74ad818`.

Image `7e77061568d7afdb5fe23cd64a6688ef7839188d26843c89382e5abfa70bdb68`
has 34 bytes free. Relative to `df88b679`, only Ee, Ej and Ek
change among the packed samples. Check both endpoints of all four
records for zero. Read back the packed layers and require exactly
one correct sample at key 64 for each of 254 index/velocity pairs.
Other active multisample layers and unrelated preset targets remain
unchanged. Continuous coverage on these two pads adds 248 selections
outside the three-velocity grid.

### Separate filter and decay measurements on drum pad 4

Start with the same-kit index comparisons at 127 on programs 17
and 31. Use the earlier temporary level 72 and centered pan strikes
to fit level and pan. Probe filter and decay separately with
`tools/pad_filter.py`. Each sweep reloads the original program,
bypasses master effects and changes one property on the selected
pad. Use a 900 ms gate and a 1,650 ms window. Screen at velocity
112, then repeat the closest settings at 48, 80 and 112.

For filter, compare ten 10 ms windows with `--short`. For decay,
use `--parameter decay` and inspect `selected_decay`. It requires
the same best code at every requested velocity, attack correlation
at least 0.995 and an RMS error below both 0.03 dB and one quarter
of the next error. A list of matching codes alone can be ambiguous.

For program 17 probe filter 77–79 and decay 75–79. Filter 78
matches within 0.0053 dB. On decay the 10 ms windows leave three
matches and fail the separation test at velocity 48. The standard
50 ms windows separate decay 77 at all three velocities, with
maximum error below 0.0031 dB. The closest rival at any velocity
has at least 0.028 dB error.

For program 31 probe filter 72–74 and decay 98–99. The standard
decay windows have too few active bins at 48. The 10 ms windows
select 99 at all three velocities with at most 0.0083 dB error
against at least 0.439 dB for 98. Use 99 for this constant envelope.
The measurement does not distinguish every equivalent hold setting.

| Program | Drum pad | Index | Level | Pan | Tune | Attack | Decay | Filter |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 17 | 4 | 497 | 99 | 41 | 0 | 0 | 77 | 78 |
| 31 | 4 | 176 | 91 | 23 | 0 | 0 | 99 | 73 |

Read back both records in local image
`86cfa2c3f7dfb0b36faa2d4aeccb3814ee7910650b158c49d2a1c3bbb99e17e8`.
All packed sample records match `7e770615`. Only six grid targets
change, giving 7,671 direct and 288 shared selections. There are
141 open targets across 47 pads.

### Restoring drum 176 and sharing two quiet layers

Begin with `86cfa2c3`. No two packed sample payloads have the
same SHA-256. Compare the mono attacks after resampling to 44,100 Hz.
The records S126V080 and S128V080 have first-window correlations
above 0.99996 with QV after alignment. QV already serves 122 and
124. Check the proposed reuse independently on hardware by playing
122, 126 and 128 twice each at 48, 80 and 112. Use level 72,
center pan, dry effects, 400 ms gates and 1,100 ms windows.

At velocity 80 all four cross-index comparisons per candidate
exceed 0.99996 attack correlation and 0.9997 in the second 60 ms.
Use the mean relative gain and the firmware level table with
`drum_velocity.share_anchors`. Require exactly one layer level
within 0.02 dB of the measurement.

| Index | Relative to 122 | Level | Firmware gain relative to 99 |
| --- | --- | --- | --- |
| 126 | −12.51208 dB | 69 | −12.51123 dB |
| 128 | −14.38895 dB | 64 | −14.38809 dB |

Replace both references to each former source (48 and 80), keeping
velocity-to-start depth 5. At 48 the hardware attack correlation
with 122 drops as low as 0.9667. Check the result in the two actual
kits, including tuning and the start control. At 112 the hardware
attacks differ. Keep both dedicated 112 records. Neither of the
removed records has another user. QV itself remains byte-identical.

For 176, play ten dry strikes at 124 and ten at 127, with 400 ms
gates and 1,050 ms windows. Use drum pad 1 on program 00, channel 10,
note 36, pad level 72, center pan, minimum attack and decay 0.
Within each group all attack correlations exceed 0.99930 and all
gain differences are below 0.001 dB. Average each group with
`pad_source.py --average-with` before fitting a 270 ms mono anchor
at the firmware player rate of 43,403 Hz. Input and host output
remain at 44,100 Hz. Keep −5.200579569706381 dB plan gain.

| Name | Velocities | Fit gain in dB | WAV SHA-256 |
| --- | --- | --- | --- |
| Fz | 1–124 | 9.658361968132692 | `82fc2beebdc7362e1d902ab7a906177fdc0780465a500eb7fc6463ca7c135bde` |
| F~ | 125–127 | 9.450721252258255 | `daea3c2ee998a8a9f57a7a4fc8519e0f4f9e0418669e089f7bcedcd0f87196f1` |

Both records have 11,718 frames and zero endpoints. Select key 64
at layer level 99. Read back all 127 active velocity selections
on 176, requiring a single correct record per strike. The new image
`900fcf2da039fddaa24527c4619e4a67cb70d5954c8294b79562d9dca03c00ff`
contains 997 samples and has 11,278 bytes free. Only Fz changes
among retained sample records. Compare grid selections by name to
account for directory renumbering. The four substitutions on 126
and 128 are the only sample name changes. Direct and shared pad
assignment counts are unchanged.

### Three more occurrences of 368 (#482)

Compare substitutions of 346 and 368 in drum slot 10 at velocity
112. In programs 57, 70 and 78 the unedited repeats correlate above
0.9997 with less than 0.001 dB gain difference. Substitution of 346
gives 0.453–0.512 correlation and adds 5.78–6.64 dB. Substitution
of 368 gives correlation above 0.9997 and less than 0.002 dB
difference. Fit both factory attacks per kit to independently
recorded dry attacks with the measured tuning.

| Program | Sound | Level | Pan | Tune |
| --- | --- | --- | --- | --- |
| 57 | 368 | 70 | 29 | 0 |
| 70 | 368 | 80 | 39 | 0 |
| 78 | 368 | 85 | 29 | +1 |

Image `cdc584fb9bbd242cdebaa1e65c244d9b92781259ca596537c101afd6988db5e2`
retains all sample records from #480. Check every grid entry against
that image. Only the nine new assignments change, bringing the counts
to 7,680 direct, 288 shared and 132 unassigned across 100 programs
and three velocities.

For pads with a single gain candidate, `corroborate_index` requires
independent original and substituted strikes at 48, 80 and 112.
Every pair must match the same index on the same pad with attack
correlation at least 0.995 and gain error at most 0.05 dB. This
checks the candidate against the hardware. Controls and playback
still need separate measurements.

### Isolating adjacent factory filter codes (#484)

Use `tools/pad_filter.py` with a 900 ms gate, 1,650 ms window and
`--short` for drum pad 4. The `selected_filter` field requires
velocities 48, 80 and 112. At each recorded velocity require a
single matching code, correlation at least 0.995 and RMS error
below 0.03 dB. Test the adjacent codes in range and require their
errors to exceed four times the matching error. Reject duplicated
observations of a code at the same velocity and conflicting winners.

| Program | Codes tested | Winner | Largest matching error (dB) | Smallest adjacent error (dB) |
| --- | --- | --- | --- | --- |
| 16 | 63–65 | 64 | 0.0088 | 0.1672 |
| 95 | 70–72 | 71 | 0.0164 | 0.1177 |
| 92 | 58–60 | 59 | 0.0069 | 0.1185 |

Corroborate indices 220, 253 and 223 respectively by combining
the velocity 112 substitutions from #482 with new pairs at 48
and 80. The nine paired attacks all correlate above 0.9991 and
have less than 0.008 dB absolute gain difference.

On drum pad 4 in kit 92, probe decay 30, 45, 55, 65, 75, 85,
95 and 99 at velocity 112, then 31–34 at 48, 80 and 112.
With ten 10 ms windows, code 32 has at most 0.010 dB error.
The nearest alternatives have at least 0.151 dB error. The 50 ms
windows yield too few active measurements on this short sound.

| Program | Layer | Pad | Sound | Level | Pan | Tune | Filter | Decay |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 16 | Drum | 4 | 220 | 73 | 33 | 0 | 64 | 99 |
| 95 | Drum | 4 | 253 | 74 | 34 | −3 | 71 | 99 |
| 92 | Drum | 4 | 223 | 85 | 23 | 0 | 59 | 32 |
| 38 | Percussion | 11 | 514 | 99 | 61 | +10 | 99 | 99 |

Use attack 0 and retain decay 99 as the working full-length value
outside program 92. Compare the grid against #482 after packing
`1fc76639111d435551b76ecea9b89096fa8af49441c5d6138962fd6e93698497`.
Only these twelve selections change. Sample records are unchanged.
There are 7,692 direct selections, 288 shared and 120 unassigned.

### Remove recorded lead-in before the envelope starts on 223

The initial 165 ms average of ten dry strikes at velocity 112
contains nearly silent lead-in. Use `tools/pad_source.py` with
the first extracted digest, nine additional `--average-with`
digests, `--anchor-ms 165 --rate 43403 --gain-db 10.542435217973761
--trim-preroll`. The gain is the velocity 80 calibration plus
20 log10(80/112). Retain the existing plan gain. Capture and host
output remain at 44,100 Hz.

Find the first frame exceeding 0.001 of the peak magnitude on either
channel. Start at the last exact common zero before that frame.
The first active frame is 239 and the cut is at 232, removing
5.35 ms from the front. Gz now has 6,929 frames and zero endpoints.
The CLI reproduced the fitted WAV byte for byte with SHA-256
`54d50010e17f33260ab656db156f63137c2351d369219baa9e01dbd7d1be5564`.

Only Gz changes from the first image in #484. Retain the existing
30,000 Hz Hj record for 253. All 8,100 grid entries are unchanged.
Repacking yields the same final image with 5,726 bytes free and
SHA-256 `e734a51b07b8be372bd6a086f7aa185e3af6e2078abd06dda8a7616efecdbce8`.

### Bracketing filters for three longer drum voices (#486)

At velocity 112, reload the original kit with effects bypassed.
Probe filter codes 35, 45, 55, 65, 75, 85, 95 and 99. Measure the
signed change in attack gain relative to the factory strike using
fractional alignment. The single-velocity report now includes
`suggested_filter_codes`. Interpolate the zero crossing between
neighboring measurements and include one code on either side of
the rounded estimate. Withhold the suggestion for a missing,
nonmonotonic or saturated response, or a bracket already one code
wide. These suggestions only choose the next recording.

Use a 900 ms gate and windows of 2,000 ms for kit 12 and 2,800 ms
for 00 and 98. Reload each program and compare all three proposed
settings against the original at velocities 48, 80 and 112. With
ten 10 ms windows, the largest matching RMS error is below 0.015 dB
and the smallest adjacent error exceeds 0.106 dB.

| Kit | Drum pad | Index | Gain at 65 / 75 (dB) | Filter | Level | Pan | Tune |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 00 | 12 | 377 | −1.01 / +0.21 | 73 | 89 | 59 | +1 |
| 12 | 6 | 247 | −0.86 / +0.73 | 70 | 95 | 42 | −2 |
| 98 | 4 | 462 | −1.35 / +0.50 | 72 | 92 | 23 | 0 |

Combine the original 112 substitutions in #482 with independent
48 and 80 pairs. All nine attack correlations exceed 0.9995 and
absolute gain differences stay below 0.012 dB. Use the level and pan
measurements from #482 with attack 0 and working decay 99. The
image `01f794568380e6fd2f1713f48911b77caca05eca68b511f551b521458b71364c`
retains the sample records from #484. Only these nine grid entries
change, leaving 7,701 direct, 288 shared and 111 unassigned.

In program 12 also measure drum pads 4 and 5 with the same coarse
codes, a 900 ms gate and 1,650 ms window. For pad 4 test 65–67
and select 66. For pad 5 test 71–73 and select 72. Maximum matching
error is below 0.014 dB and every adjacent error exceeds 0.166 dB.
Set pad 4 to 224 at tune −2 and pad 5 to 252 at tune −4. Both
use level 95, pan 42, attack 0 and working decay 99.

Final local image
`187b391b2e20ab0b7c30f3183de4372027bcef54b53261a69d30c4f79a4bd297`
has 7,707 direct, 288 shared and 105 unassigned grid entries.
Check all 8,100 targets against #484. Only the 15 selections above
change. All packed sample records remain byte-identical. See the
[hardware comparisons](qualification-log.md#searching-the-dry-archive-and-testing-kit-12-486)
for unresolved tails on 377 and 462.

### Recovering quiet tails at higher pad levels (#488)

For calibrated indexed drum strikes, `tools/pad_source.py` accepts
`--anchor-firmware` with a local 1.02 loader instead of an explicit
gain when averaging repeated strikes. Require the usual dry settings,
center pan, zero tuning, bypassed effects and both OCTA-CAPTURE inputs
at sensitivity 28 without inversion, low cut or compression.

Let g be the firmware level table, v the MIDI velocity and p the pad
level from the capture manifest. The fitted WAV gain in dB is

```text
13.464995931538521 + 20 log10(80 / v) − 20 log10(g[p] / g[72])
```

Raising the level from 72 to 99 allows another 11.39712747 dB
above the input noise floor. Apply this adjustment before PCM16
quantization and retain the prior plan gain. Use a separate fit
per waveform. This scaling does not predict where the SR-18
switches samples.

The level 72 repeats of 462 at 48 and 377 at 48 failed the
consistency checks across the aligned samples. Keep those recordings
out of the fits. At the higher level use six aligned strikes per
record for Nd, Le and Lf. Ne uses eight level 72 strikes. Retain
Nf at 112. Keep Le and Lf stereo throughout, including during
resampling and alignment. Reproduce the following WAVs with
`--average-with` once per additional digest, `--anchor-firmware`,
`--rate`, `--anchor-ms` and `--stereo` for both 377 records.

| Record | Sound | Velocity | Level | Stored Hz | Source ms | Frames per channel |
| --- | --- | --- | --- | --- | --- | --- |
| Nd | 462 | 48 | 99 | 30,000 | 245 | 7,350 |
| Ne | 462 | 80 | 72 | 31,600 | 285 | 9,006 |
| Le | 377 | 48 | 99 | 29,000 | 1,750 | 50,751 |
| Lf | 377 | 112 | 99 | 25,000 | 3,500 | 87,500 |
| LV | 369 | 112 | 99 | 20,500 | 2,250 | 46,123 |
| Lv | 387 | 112 | 99 | 22,000 | 2,250 | 49,500 |

LV and Lv each use five stereo repeats. Check the schedule hash
and the selected sound, pad settings and effects at both Note On
and Note Off for every repeat before computing the calibrated gain.
All six generated WAVs reproduce byte for byte. Check both endpoints
for zero in each packed channel. The stored rates describe the fits.
The hardware recordings and output comparisons use 44,100 Hz.

For the velocity 48 slots, remove LU, Lj, Lu and Lw and use LV
(369), Lk (380), Lv (387) and LH (388) respectively. Use level 99
for the first three and 84 for LH. Keep the separate velocity 112
record for 380. Across 100 programs at 48, 80 and 112 this changes
the selected names for 4, 1, 3 and 3 strikes respectively. All
other sample selections match #486. The only retained records
with changed audio are the six above.

The 32 MiB image contains 993 records and has 12,074 bytes free.
The assignment counts remain 7,707 mapped, 288 shared PCM and
105 without an explicit assignment (35 pads).

The image with the six rebuilt WAVs has SHA-256
`c5080e14f7f36ac751c2e06a7d9d9ac3b887ff323af977ba0c25dae342febfb9`.
For sound 369 set drum pad 10 to decay 99 in programs 15, 45 and
73. For 387 use decay 99 on drum pad 12 in programs 15 and 16
and drum pad 11 in program 49. These six bytes change from 0 to
99. Program 00 already used 99. The resulting SHA-256 is
`e0f7662b24afa8fc834747c3dca3ecf9c687d4ea5133585e96023f8250329eb1`.
These are fitted settings for the reconstructed bank.

### Four pad assignments in kits 84 and 88 (#490)

Start from the six decay corrections in #488. Use the paired
[hardware substitutions](qualification-log.md#aligning-pitched-substitutions-in-programs-84-and-88-490)
to check the archive candidates. For each pad capture six more
strikes at 112 with cumulative temporary edits. Start with stock
pad controls and effects bypassed, then set level 72 and pan 50
together, tune as below, attack 0, decay 0 and finally filter 99.
Compare the second strike to the first with two 20 ms windows and
a 0.12 dB tolerance against the firmware level and pan ratios.
Each pad has a unique level and pan fit.

| Program | Layer | Pad | Sound | Level | Pan | Tune |
| --- | --- | --- | --- | --- | --- | --- |
| 84 | Drum | 4 | 250 | 99 | 46 | 0 |
| 84 | Percussion | 7 | 516 | 89 | 66 | 0 |
| 84 | Percussion | 11 | 510 | 77 | 39 | 0 |
| 88 | Percussion | 7 | 524 | 99 | 54 | +1 |

Pack with attack 0, decay 99 and filter 99 for the bypass
comparison. These settings are playback hypotheses, as the short
strikes cannot uniquely identify every control. The image SHA-256
is `1ee1523eda34a0e5002ea284de239afd61499fac97a629c02ac7bcdd6a99a008`.
All packed sample records match #488. Only the twelve targeted
entries change in the 100-program coverage grid. There are 7,719
mapped entries, 288 with shared PCM and 93 without explicit
assignments (31 pads).

### Measuring cumulative controls on percussion pads (#492)

Use `tools/pad_controls.py FOLDER PROGRAM LAYER PAD TUNE` to
generate a temporary six-strike MIDI sequence. Use
`--gate-ms 1450 --window-ms 3000` for 465. The defaults for
464 and 466 are 650 and 1,600 ms. After capture, repeat the
command with `--analyze PATH_TO_LOADER`. Supply the same timing
options to reproduce older sequences, for example
`--window-ms 1700` for the short strokes in #490.

At velocity 112 the first strike plays the preset with effects
bypassed. Apply one more temporary edit before each subsequent
strike. First set level 72 and pan 50 together, then the proposed
tune, attack 0, decay 0 and filter 99. Allow 200 ms after pad
selection and another 200 ms after its edit. The last program
change restores preset 00. Regenerate the events and plan and
check each extraction against the raw stereo frames, the strike
metadata and its hash.

Fit the first two strikes using the 1.02 level and pan tables.
Require both 20 ms windows to agree within 0.12 dB. Use the
full fractional alignment grid for the normalized stereo signals.
On program 47 percussion pad 12 a local search gives only 0.807
correlation in the first window. The full search finds a shift
of 40.5625 frames, correlations above 0.9986 in both channels
and windows, and a single fit at level 80 and pan 24. The
remaining four adjacent comparisons report how the strike
changes with each edit. They cannot establish a unique factory
control code when different settings produce the same sound.

For program 99 percussion pad 11, setting filter 99 changes the
centered, retuned attack by +2.192 dB. Test codes 35, 45, 55,
65, 75, 85, 95 and 99 against the original at velocity 112.
The gain crosses zero between 75 (−1.6235 dB) and 85 (+0.1409 dB).
Use `tools/pad_filter.py` with its short windows to compare codes
83–85 to the preset at all three velocities. Code 84 alone
passes, with RMS errors 0.00655, 0.01701 and 0.00670 dB or less
at 48, 80 and 112. Both neighbors exceed 0.159 dB throughout.

Use these percussion assignments in the bypass plan based on
#490. Start with attack 0 and decay 99.

| Program | Pad | Sound | Level | Pan | Tune | Filter |
| --- | --- | --- | --- | --- | --- | --- |
| 04 | 11 | 466 | 99 | 39 | 0 | 99 |
| 41 | 11 | 466 | 99 | 73 | 0 | 99 |
| 47 | 12 | 464 | 80 | 24 | 0 | 99 |
| 78 | 11 | 466 | 99 | 39 | 0 | 99 |
| 89 | 12 | 464 | 98 | 20 | 0 | 99 |
| 90 | 11 | 466 | 99 | 39 | 0 | 99 |
| 99 | 11 | 466 | 99 | 50 | +2 | 84 |
| 99 | 12 | 465 | 97 | 32 | 0 | 99 |

Image SHA-256
`ae0c59389039c83304e0f3a2b5d6818503291ced110c3527b412641e0105f4a8`.
All sample records match #490. The grid differs only in these
24 assignments. Of 8,100 targets, 7,743 are mapped, 288 use
shared PCM and 69 lack an explicit assignment (23 pads).

### Extending the shared mono record Ni for sound 465 (#492)

The 63,361 frames at 40,103 Hz end after 1.580 seconds. Capture
eight dry drum strikes at velocity 112, level 99, tune 0, decay
0, gate 2,400 ms and window 3,300 ms. Use the calibrated gain
from #488 (−0.85469225 dB). Select the reference with the most
aligned strikes at correlation ≥0.999, breaking ties by capture
order. Average repeats 4, 1, 3, 5, 7 and 8 in that order. Keep
the gain and full waveform checks in `average_anchor`.

A full replacement at 34,500 Hz and 2,000 ms left 798 bytes free
but changed the attack too much. Discard that trial. Fit the same
six repeats at 40,103 Hz, still using 2,000 ms. In successive
2,000-frame windows between 34,000 and 62,000 the highest
correlation within ±300 frames consistently places the new
source five frames later. Apply `splice_tail` to the two mono
PCM16 arrays converted to floats. Use offset 5, start 58,000,
stop 62,000 and end 69,300. Round to nearest even and keep
through the last zero. Both endpoints are zero, the first
58,000 samples match the previous Ni and the resulting WAV
has 69,296 frames and SHA-256
`a37dab8b61964c2e8edf7ccccba856e96c958a21cd345b7463985b6d334770da`.

The image SHA-256 is
`9fb4d3e3d5bb34c56061a41a9790af80bbe0ff2529f378df9a7d4819758b189f`.
The 32 MiB bank has 204 bytes left. Only Ni changes in the
sample inventory. All 8,100 coverage targets remain identical
to the eight-assignment image above.

### Release settings on the six uses of Ni (#492)

With the longer sample, change decay 0 to 99 on drum pad 10 of
program 30 and percussion pad 12 of programs 35, 62 and 90.
Leave program 85 at 69 and 99 at 99. These four decay bytes are
the only differences from the splice image. The coverage grid
is unchanged. Final image SHA-256
`99ba012ec9ac3d6eec3b0c8b48ed3d2d2da87f8e75f9c86b110192699666c069`.

### Percussion pad 11 and sound 422 (#494)

Start with the corrected decay image from #492. Use the
[paired recordings](qualification-log.md#comparing-quiet-strikes-on-percussion-pad-11-494)
to verify ten more uses of 422. All velocities select the same
record Mf. Fit the centered comparison at 112 with the firmware
level and pan ratios. Pack attack 0, decay 99 and filter 99 for
the bypass test. These short strikes do not distinguish every
possible decay setting.

| Program | Level | Pan | Tune |
| --- | --- | --- | --- |
| 19 | 89 | 63 | 0 |
| 32 | 77 | 39 | 0 |
| 34 | 92 | 73 | 0 |
| 52 | 90 | 66 | 0 |
| 65 | 94 | 39 | 0 |
| 71 | 73 | 68 | +2 |
| 72 | 97 | 73 | +2 |
| 93 | 97 | 50 | 0 |
| 94 | 88 | 70 | +2 |
| 96 | 87 | 39 | −4 |

The packed image has SHA-256
`c40e2aa0c12cd17ffbcfeab8afaf9cfd68947c5605846aec113a5f003d0ad545`.
All sample records match #492. Exactly 30 targets gain explicit
assignments to 422. The rest of the 100-program grid is unchanged.
There are 7,773 mapped and 288 shared PCM targets, leaving 39
without an explicit assignment (13 pads).

### Multi-velocity substitutions in programs 05 and 25 (#496)

The [comparison grid](qualification-log.md#checking-rival-substitutions-across-velocities-496)
selects 457 for program 05 percussion pad 12 and 187 for
program 25 drum pad 4. The measured level is 89 for both.
Pan is 29 and 19 respectively, with tuning +1 and 0. Use filter
frequency 99 for the bypass comparison.

The local image has SHA-256
`411d8d15c5d31866460fe3f360394b2b1b3ddf16ad304e91c8a8f6697cdcae61`.
All sample records match #494. The six newly mapped targets
are the only coverage changes across all 100 programs. There
are 7,779 mapped targets, 288 shared PCM targets and 33 targets
without explicit assignments (11 pads).

### Stereo tail for sound 391 and shared source for 355 (#498)

Check the indexed dry recordings of 355 before sharing PCM.
Against velocity 48, the first 60 ms of velocities 80 and
112 correlate at 0.99957 and 0.99993. The next 60 ms reach
0.9997 and 0.9998. After velocity normalization the two attack
gains differ from the soft strike by less than 0.001 dB.
Reuse the 2,550 ms stereo record L6 at 22,000 Hz for velocity
48. Remove L5, which stored 1,870 ms at 20,500 Hz. This frees
153,364 bytes including the record overhead. The preliminary
firmware comparison with earlier 650 ms gate recordings of
programs 06 and 69 measures at most 0.176 dB note error,
0.411 dB tail error and 0.267 dB dominant octave error.

Record 391 dry on kit 00 drum pad 1 at level 99 and velocity
112 with a 2,600 ms gate and 3,500 ms window. Ten independent
strikes end between 1,200 and 1,250 ms above the detection floor.
Averaging all ten fails the full waveform check. Compare the
first 60 ms pairwise with fractional alignment and select the
strike with the most correlations of at least 0.99985, breaking
ties by recording order. Use that strike and its matching
neighbors (zero-based order 5, 2, 3, 4, 6, 7, 8).
Apply `pad_source.average_anchor` with stereo enabled, the
unchanged full waveform check, 1,550 ms at 34,400 Hz and a
calibrated input gain of −0.8546922515622093 dB. Keep the plan
gain unchanged. The resulting M3 has 53,319 frames per channel.
Both M3 and L6 start and end at zero in the packed stereo image.

Use the [paired substitutions](qualification-log.md#single-candidate-substitutions-across-six-programs-498)
and separate control runs to recover the following settings.

| Program | Pad | Index | Level | Pan | Tune |
| --- | --- | ---: | ---: | ---: | ---: |
| 14 | drum 5 | 182 | 85 | 24 | 0 |
| 14 | drum 11 | 389 | 95 | 61 | 0 |
| 40 | drum 11 | 391 | 94 | 61 | 0 |
| 40 | percussion 5 | 511 | 99 | 56 | 0 |
| 52 | drum 11 | 389 | 86 | 62 | 0 |
| 69 | drum 6 | 192 | 89 | 33 | −1 |
| 83 | drum 8 | 539 | 99 | 41 | −4 |

Use filter frequency 99 in the bypass render. For program 83,
a separate sweep at 48, 80 and 112 gives short RMS differences
under 0.009 dB at all three codes 90, 98 and 99. These recordings
do not uniquely identify the stored filter code.

The first independent comparison exposed an existing truncation
on 355 at velocity 112. In program 69 the hardware right channel
still reached −79.98 dBFS at 2,100 ms after pitching up four
semitones. The original L6 had already ended. Re-record at
level 99 and velocity 112 with a 3,800 ms gate and 4,900 ms
window. All eight dry strikes have signal above the detection
floor through 3,050 ms. All eight pass the averaging checks.
Use 3,280 ms at the previous 22,000 Hz for 72,160 stereo frames.
The −0.5046922515622093 dB fit gain includes 0.35 dB for
interpolation loss. The plan gain stays unchanged.

Make room by sharing the 1,810 ms mono GF record at 22,000 Hz
for 185 in program 37. The velocity 48 attack correlates at
0.99934 with 80 and 0.99969 with 112, with less than 0.001 dB
normalized level difference. The second 60 ms reach 0.9995 and
0.9997. Remove GE. This change affects the soft strike only.

The packed image has SHA-256
`266b99478e49c7c0ea2c3d35fceddedb7285a7fca6536669fa0d9a9d11f20826`
and 600 bytes free. Compare all 8,100 targets by sample name
after repacking. Besides the seven new pad assignments, only
the velocity 48 references for 185 and 355 change. Only M3
and L6 change among retained sample records. The grid has
7,800 mapped and 288 shared PCM targets. Twelve unassigned
targets remain across programs 42, 45, 63 and 65.

### Routing all standard program targets (#500)

The [repeated substitutions](qualification-log.md#repeated-substitutions-in-programs-42-45-63-and-65-500)
reproduce the four remaining drum pads. Recover level and pan
from the individual control runs of #496 and #498, including
the +1 retune in program 45. Use filter frequency 99 for the
bypass comparison.

| Program | Drum pad | Sound | Level | Pan | Tune |
| --- | ---: | ---: | ---: | ---: | ---: |
| 42 | 10 | 351 | 77 | 39 | 0 |
| 45 | 11 | 376 | 75 | 64 | +1 |
| 63 | 11 | 391 | 91 | 61 | 0 |
| 65 | 10 | 351 | 78 | 29 | 0 |

First extend only the four pad records. Verify the 12 new
targets, all other routes and every packed sample against #498.
Then increase the source gain of Kz (351 at velocity 112)
by 0.32 dB from −5.200579569706381 dB. The earlier development
renders in 42 and 65 lost about 0.21 dB on the attack and up
to 0.99 dB on the tail. On the development strikes the change
reduces note RMS error from 0.563 to 0.243 dB and maximum tail
error to 0.681 dB. Check that only Kz changes in this step,
with zero endpoints and unchanged routing. Include programs
35 and 48 in the independent test because they also use Kz.

Image SHA-256 is
`5c5d366f6b15ed1a090981bc107361033c0fa079c40d1ed3aec053cc862903e5`
with 600 bytes free. All 8,100 standard targets in programs
00–99 resolve at velocities 48, 80 and 112. There are 7,812
direct mappings and 288 shared PCM targets. The latter do
not disambiguate original IDs. The routing grid does not
establish playback fidelity, intermediate velocity boundaries
or the original binary contents of the missing ROM.

### Isolating compressor makeup gain (#502)

The image in #500 has no factory effect banks. Its stock and
bypassed replays in the [switch experiment](qualification-log.md#master-effect-switches-502)
produce identical SPORT output. Hardware measurements give
makeup gains of 9 dB in 42 and 8 dB in 45, 63 and 65 on the
tested pads. Verify the values with property 25 before
building the following diagnostic image.

Use two paired EQ/compressor records named GAIN8 and GAIN9
in that order. Write the values below as integer properties
in increasing ID order with `sample_capture.property_message`.

| Table | IDs | Values |
| --- | --- | --- |
| EQ | 26–36 | 1, 100, 0, 500, 0, 1, 2500, 0, 1, 8000, 0 |
| Compressor | 20–25 | 1, 0, 5, 100, 1, 8 or 9 |

Set the combined program EQ/compressor selector to 2 in 42
and 1 in 45, 63 and 65. Set mix EQ to 1 on drum pad 10 in
42 and 65 and drum pad 11 in 45 and 63. Use flat EQ and
unity ratio to isolate the measured makeup gain. Frequencies,
threshold and time constants are test settings. The factory
bands, gain reduction and reverb remain to be reconstructed.

The local test image has SHA-256
`6d00c3ed62fad0e679cb0cc4c12273d9c0b6f8405d2df4d5940dedd1d6745bc9`
and 328 bytes free. Verify all packed sample records, all
multisample definitions and all 8,100 target selections
against #500. The full bypass SPORT trace remains identical.

### Extending amplified tails (#504)

Start with the #502 diagnostic image. Record ten dry strikes
per row on kit 00 drum pad 1, MIDI channel 10, note 36, level
99, centered, at sensitivities 28/28. Reuse the #498 dry
series for 391. The indices in the last column count from
zero and put the alignment reference first.

| PCM | Index | Velocity | Gate/window ms | Anchor ms | Hz | Channels | Repeats |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Kx | 351 | 48 | 2400/3500 | 1700 | 34200 | 1 | 2,1,3,4,6,7,8,9 |
| Ky | 351 | 80 | 2600/3700 | 1870 | 34450 | 1 | 8,1,2,3,4,5,6,7,9 |
| Kz | 351 | 112 | 3600/4700 | 2940 | 16200 | 1 | 0–9 |
| Ld | 371/376 | 112 | 3200/4300 | 2360 | 33000 | 2 | 0,1,2,3,5,6,7,8,9 |
| M3 | 391 | 112 | 2600/3500 | 2080 | 34400 | 2 | 5,2,3,4,6,7,8 |

Use `pad_source.py --anchor-ms` with the indicated duration,
`--average-with` for each additional digest and
`--highpass-hz 20`. Subtract each channel's pre-roll mean
before zero padding and zero-phase filtering to keep DC at
the recording boundary from producing a false transient.
Filter the complete take before the fractional shift and
crop. Keep the attack, gain and waveform consistency tests.
Use the firmware level table except for Ld, which uses
−0.7946922515622092 dB including the prior 0.06 dB correction.
Increase the plan source gain by 0.21 dB for Kz and 0.18 dB
for M3 to compensate for measured level differences.

To fit the longer sources, use LG, LZ and M2 for velocity 48
of 359, 373 and 390 respectively and remove LF, LY and M1.
Earlier normalized dry comparisons with velocities 80 and
112 give correlations of at least 0.9971 across the first
two windows and level differences up to 0.0202 dB. Check
these substitutions separately on the device.

The packed diagnostic image has SHA-256
`1040bacfe979c2e7e88bee8b62ddadd7b52555c346323a7891c75cfce9579c77`
and 11,010 bytes free. Verify zero endpoints on all channels
of the eight affected records. Only the seven soft selections
in programs 25, 26, 39, 41, 71, 75 and 76 change sample name
among the 8,100 grid targets. All other retained PCM records
outside the five replacements remain byte-identical.

### Estimating factory EQ bands (#506)

Use `tools/pad_eq.py ACTIVE NEUTRAL BAND` with the extracted
manifests from #502. ACTIVE has reverb and compressor off.
In NEUTRAL also set just the indicated gain property to zero.
The tool checks both schedules, the raw audio and the selected
strikes. It fits a single biquad to the stereo power ratio on
a 0.5 Hz FFT grid, grouping 4 Hz bins for property 28 and
40 Hz bins for the other bands. Reduce the weight of bins with
little energy in the neutral reference. Gain estimates below
0.5 dB in magnitude leave center and Q unresolved.

| Program | Low shelf 28 | Peak 30 | Peak 33 | High shelf 36 |
| --- | --- | --- | --- | --- |
| 42 | 78 / 8.13 | 5598 / 3.00 | 8495 / 4.00 | 11105 / 2.99 |
| 45 | 201 / 2.77 | — | — | 9691 / 3.98 |
| 63 | 70 / 4.39 | — | 5496 / 6.01 | 10075 / 11.94 |
| 65 | 76 / 5.06 | — | 5498 / 6.00 | 10086 / 11.95 |

Pairs give estimated Hz and dB. The active peaks have effective
Q near 1 and the high shelves near 1.42. The low shelves vary
even between 63 and 65. Check the low end again using pads with
more bass energy. A spectral fit alone cannot identify raw
property values or the settings of a disabled band.

Start from #504 and replace the paired EQ and compressor
records. Encode the following candidate EQ properties with
`property_message` in ascending order from 26 to 36. Use
matching compressor records with the #502 unity ratio and
makeup gains 9, 8 and 8 dB in that order.

| Selector | Record | Programs | Properties |
| --- | --- | --- | --- |
| 1 | EQ42 | 42 | 1, 75, 9, 5600, 3, 1, 8500, 4, 1, 11100, 3 |
| 2 | EQ45 | 45 | 1, 200, 3, 500, 0, 1, 2500, 0, 1, 9700, 4 |
| 3 | EQ63 | 63, 65 | 1, 70, 6, 500, 0, 1, 5500, 6, 1, 10080, 12 |

The test image has 10,878 bytes free and SHA-256
`4a4c8439e29e083c136e048d36250bf3b975c8f4ad80c0cd0ecd824e26e0694d`.
Verify all PCM records, multisample definitions and 8,100
target selections against #504. The four tested pads retain
their EQ routing. Reverb and compressor dynamics remain open.

### Preserving detail under the factory high shelf (#508)

Use the same dry repeats, order, anchor durations, 20 Hz
high-pass and channel layouts as in #504. In #506 the
17–19 kHz energy in the first 300 ms of program 63 at
velocity 112 is about 4.5 dB low with stock processing
and 4.6 dB low in bypass. Under the high shelf, energy
between 11 and 15 kHz is about 14 dB high at 1,950–2,050
ms. Correct the onset and late noise separately.

Apply `pad_source.py --anchor-shaping FILE` to the aligned
floating-point mean before fitting the playback grid.
The JSON object can specify `response` and `tail_response`
as ordered [Hz, dB] pairs from DC to Nyquist. Interpolate
dB linearly in Hz. Apply the same real FFT multiplier to
both channels with at least one second of zero padding.
Crossfade the two filtered signals linearly over `blend_ms`.
For a gain ramp only, interpolate `tail_gain_db` from zero
over the same interval. Times are relative to the start of
the anchor, including the lead-in.

* Kx and Ky use `{"response":[[0,0],[8500,0],[11000,0.25],[13000,0.7],[15000,1.8],[16500,2.4],[22050,2.4]]}`.
* M3 uses the same response with two additional fields,
  `"tail_response":[[0,0],[5000,0],[7500,-30],[22050,-30]]`
  and `"blend_ms":[650,1300]`. Applying this attenuation
  to Kx and Ky also removed audible energy at 950 ms.
* Kz uses only `{"tail_gain_db":-0.3,"blend_ms":[1500,2100]}`.

Recover PCM precision by attenuating the layer in firmware
and increasing the gain before quantization. Add the prior
source gain, the correction below and 20 log10(32766 / G)
to the calibrated dry gain. G is the firmware level table
entry at the new layer level. Pass the result as `--gain-db`
and reset the ROM plan source gain to zero to avoid rounding
twice.

| Record | Level | G | Correction dB | Final gain dB |
| --- | --- | --- | --- | --- |
| Kx | 48 | 3044 | −0.04 | 21.903839461036334 |
| Ky | 48 | 3044 | −0.04 | 17.466864468709208 |
| Kz | 70 | 8100 | +0.15 | 6.763496339542157 |
| M3 | 48 | 3044 | −0.12 | 14.644303755144447 |

Verify that only these four packed sample records and their
layer levels change relative to #506. Both endpoints on each
plane remain zero. All 8,100 grid targets, effects and program
records are unchanged. The image still has 10,878 bytes free
and SHA-256
`2615b59faa60a4b877eefa1060a037b2a16a713f6f9fbe05b14d7653090c2aaf`.

### High-velocity bandwidth on 351 (#510)

Use `tools/pad_pair.py MANIFEST 374 378` on a fresh dry
schedule from `sample_capture.acquisition` with those two
indices, drum pad 1 in kit 00, channel 10, note 36, level
72, velocities 48, 80 and 112 and two repeats. Hold for
4,000 ms and capture 5,100 ms. Compare every pair within
each velocity. Apply the fractional attack shift once to
the entire stereo recording after subtracting the pre-roll
mean and high-pass filtering at 20 Hz. Include the final
partial 50 ms block and both channels in the audible error.

| Velocity | Minimum full correlation | Worst block dB | Worst attack gain difference dB |
| --- | --- | --- | --- |
| 48 | 0.999539 | 0.1182 | 0.00077 |
| 80 | 0.999649 | 0.0879 | 0.00046 |
| 112 | 0.023669 | 8.7796 | 5.76802 |

The table uses all four cross-index pairs per velocity.
At 112 even the best channel correlation is below 0.061.
Starting from #508 use `drum_velocity.share_anchors` with
the v1.02 level table, index 378, Lg, La and relative gain
0 dB. Only the velocity 48 and 80 layers of 378 change.
Keep Lh at 112. Removing Lg frees 261,044 bytes including
directory and record overhead. The two changed grid selections
belong to program 46 percussion pad 12.

Refit Kz from the same ten dry strikes at 112 used in #504.
Use `pad_source.py --rate 43403 --anchor-ms 2940 --highpass-hz 20
--gain-db 6.093496339542157` with the nine additional digests
in capture order via `--average-with`. Omit the #508 tail
gain ramp and keep layer level 70. This yields 127,604 mono
frames on the firmware playback grid. Verify the zero endpoints
of Kz, La and Lh and all other retained sample records against
#508. The 8,100 targets still resolve with 288 shared PCM
assignments. The local image has 111,968 bytes free and SHA-256
`ce48a43b5d4cea6e6a24f5581b48f6f0993adee8d74b6e57ea76bdc8a2586ec5`.

### Restoring factory decay and shared levels (#512)

Start from #510. Set decay to 99 on drum pad 11 in programs
25, 26, 71, 75 and 76 and percussion pad 12 in 46. Verify
that just six bytes change from 0 to 99. The resulting
diagnostic image has SHA-256
`54a79a1c024c1e037c454495a0e769209c1fe10b4af602f58e17c1a2e828549a`.
Test short and long gates with the original sources before
changing any samples. Also set decay to 99 on drum pad 11 in
02, 04, 23 and 70 after checking those pads separately.

#### Verifying the relative levels

Compare archived dry attacks across sound IDs at fixed
velocity. At 80 the measured gain difference between 373 and
374 is 12.5102 dB. Between 374 and 387 it is −14.3884 dB.
The firmware gain table predicts these differences with
levels 69, 99 and 64 respectively. Test this hypothesis with
a new dry schedule on kit 00, drum pad 1, MIDI channel 10,
note 36 and level 72. Capture IDs 373, 374 and 387 in order
at velocities 48, 80 and 112 twice each with a 3,800 ms gate
and 4,950 ms window. Run the following with local paths.

```sh
python3 tools/pad_pair.py "$manifest" 373 374 387 \
    --levels 69 99 64 --firmware "$loader" --gate-ms 3800 --window-ms 4950
```

The attack gain is measured before correction. For the full
stereo comparison multiply the louder prediction by the
ratio of the two table entries to match the quieter one.
Entries 69, 99 and 64 are 7,760, 32,766 and 6,252. Keep a
single fractional alignment across the whole take. Each row
below includes all twelve cross-index pairs at the three
velocities. Nine additional within-index pairs check repeats.

| Pair | Min attack correlation | Min full channel correlation | Max gain residual dB | Worst 50 ms block dB |
| --- | --- | --- | --- | --- |
| 373 / 374 | 0.999325 | 0.997328 | 0.00307 | 0.1183 |
| 373 / 387 | 0.999180 | 0.994237 | 0.00174 | 0.0667 |
| 374 / 387 | 0.999371 | 0.996196 | 0.00301 | 0.1126 |

Use `drum_velocity.share_anchors` to replace LZ by La for
373 at −12.51 dB and Lv by La for 387 at −14.388 dB.
Remove LZ and Lv. Retain La at level 99 for 374 and for
the existing 48 and 80 layers of 378. Keep Lh at 112.

#### Refitting LG and La

Record eight indexed dry strikes each on 359 and 373 at
level 99 and velocity 112, a 3,700 ms gate and 4,800 ms
window. Keep sensitivities 28/28. Select the reference with
the most first-window correlations ≥0.9995 and keep those
repeats in capture order after the reference. Use
`pad_source.py` with `--average-with`, `--rate 43403` and
`--highpass-hz 20`. Apply no additional ROM source gain.
Repeat indices are zero-based.

| Record | Source | Repeats | Anchor ms | Channels | Gain dB | Frames |
| --- | --- | --- | --- | --- | --- | --- |
| LG | 359 | 0,2,4,5,6 | 2600 | mono | 6.083496339542156 | 112847 |
| La | 373 | 7,0,1,2,3,4,5,6 | 3470 | stereo | 6.45596229195138 | 150609 |

For LG use layer level 70 on all three anchors. The two
gains combine dry level calibration, −5.200579569706381 dB
and compensation for layer level 70 or 69 as in #508.
The 373 reference reconstructs the louder La by undoing
its layer attenuation. Verify shared zero endpoints and all
other retained PCM records. Only the 18 selections on 373
and 387 change sample name across the 8,100 targets.
The image has 3,764 bytes free and SHA-256
`d6b2b3e004229540a47e060ded4f7e41a08c05a085ea6a7c936c403bfe630150`.

### Tuned drum tails and the 380 velocity split (#514)

Starting with image `d6b2b3e0`, record two dry repeats per ID
and velocity at level 72, gate 4,000 ms and window 5,100 ms.
Compare full stereo recordings with `pad_pair.py`. Use 48,
64, 80, 96 and 112 for 380/390, 48, 80 and 112 for 371/372
and 112 and 127 for 364/378. The 380/390 pair diverges at
112. Across the other comparisons the maximum absolute gain
difference is under 0.014 dB and the maximum block difference
is under 0.132 dB.

Run `pad_split.py REFERENCE SWEEP` on the extracted 380/390
pair manifest and an independent dry manifest at level 72,
330 ms gate and 1,150 ms window. Record one strike per ID at
32, 48, 64, 72, every velocity from 80 through 112, then
116, 120, 124 and 127. Compare both 60 ms windows against both
repeats of each ID at 112. Require a unique match after
velocity gain correction. All 41 observations on 390 select
390. On 380 the last match to 390 is 106 and the first match
to 380 is 107. The reconstructed ranges extend through
unmeasured gaps and below 32 by inference.

Use `assign_ranges` to select Lk through 106 and Ll from 107
on 380 and M2 throughout 390. Use `share_anchors` at 0 dB to
replace Lk with M2 on 380, LX with Ld on 372 and Lh with LO
on 378. Set all M2 layers to level 48. Set program 62 drum
pad 11 decay to 99. Preserve all other program controls.

Rebuild stereo M2 from ten dry 390 recordings on kit 00,
drum pad 1, channel 10 note 36, velocity 112, level 99,
4,100 ms gate and 5,200 ms window. Use sensitivities 28/28
and average all ten in capture order with `pad_source.py`,
`--anchor-ms 3740 --rate 42000 --highpass-hz 20 --stereo
--gain-db 14.584303755144447`. Keep ROM source gain at 0 dB.
The 42 kHz source rate is a fit for tuned playback, independent
of the 44.1 kHz recording and output rate. The resulting
157,077 frames have zero endpoints on both channels.

Rebuild with aligned PCM. Only M2 changes among retained
samples. Six of 8,100 selections change name, two on 380,
three on 372 and one on 378. There are 7,812 direct mappings,
288 shared and 102,720 bytes free. Image SHA-256 is
`11e9f424b9c81eab606ffc4aa680396eedcb7cee67a6ddc7356da19896ee7755`.

### Factory EQ candidates from a common excitation (#516)

Use the [kit effect probes](qualification-log.md#separating-routing-and-kit-gain).
Compare the first two 60 ms windows of the same transient at
velocity 112 with reverb and compression disabled. Start with
42, 45 and 63 from #506. In ascending program order, take the
best minimum correlation across both windows, creating another
reference below 0.998. Measure the compressor contribution at
the same setting by restoring compression. All 100 measured
first-window gains lie within 0.015 dB of the indicated integer.
The labels identify representative programs. Table order and
the original ROM selector numbers remain unknown.

| Reference kit | Compressor contribution (dB) | Programs |
| --- | --- | --- |
| 3 | 8 | 03, 30, 40, 43, 73, 75, 80, 92 |
| 5 | 8 | 05, 86, 96 |
| 7 | 7 | 07, 08, 36, 58, 64, 72, 85 |
| 10 | 14 | 10, 97 |
| 11 | 7 | 11, 51, 53, 78, 79, 82, 83, 84, 88, 89 |
| 13 | 7 | 13, 23, 29, 31, 39, 54, 56, 60, 68, 69, 91, 98, 99 |
| 18 | 8 | 18, 26, 27, 46, 55 |
| 42 | 9 | 09, 12, 14, 16, 19, 20, 21, 28, 42, 59, 76, 95 |
| 45 | 8 | 00, 01, 02, 04, 06, 15, 24, 32, 33, 34, 35, 37, 44, 45, 62, 66, 77, 94 |
| 63 | 8 | 17, 22, 25, 38, 41, 47, 48, 49, 50, 52, 57, 61, 63, 65, 67, 70, 71, 74, 87, 90, 93 |
| 81 | 8 | 81 |

For the 51-program test image start from `11e9f424`. Use
selector 1 on the 42 group, 2 on the 45 group and 3 on the
63 group in drum/percussion headers. Use `mix_eq` 1 on all
drum and bass pads in the selected programs. Route percussion
through EQ as well except on 00, 02, 12, 14, 16, 17, 25, 35,
42, 47, 48, 49, 50, 62, 70, 74, 93 and 95, and on pad 11
of 52. Retain the prior setting on the ambiguous pad 12 of
48. Keep all other programs as before. Routing is active on
612 drum, 395 percussion and 51 bass pads in these groups.
All 8,100 sample selections and all PCM records are unchanged.
Test image SHA-256 is
`427a995228a3558b24d2c2bd7363e4a3431e7fc44b2e4c17621bd05e4091748e`.

#### Isolating narrow peaks and extending to 100 programs

Record the eleven reference programs in ascending order with
`kit_effects.py plan` in modes `eq`, `flat28`, `flat30`,
`flat33` and `flat36`. Use `isolate ACTIVE NEUTRAL BAND`
on each pair of extracted manifests. Bin the spectrum in 3 Hz
steps for the two mid bands, search near the strongest
measured change and account for the energy distribution
inside each bin at high Q. On 45 the two small boosts at
4 and 5.5 kHz have effective Q near 100 and 50. This revises
the earlier flat mid bands from #506. On 81 the high shelf
fits −19.83 dB with 0.062 dB residual or less. Limiting the
fit to −18 dB left more than 1 dB residual.

Build a candidate from `11e9f424` with the following paired
effects named EQ followed by the reference number. Use the
table order as one-based selectors and the previous program
groups. Each row gives properties 26 through 36 in order.
For inactive bands the center and Q are placeholders. Use
compressor properties 20–25 of 1, 0, 5, 100, 1 and the
measured integer contribution in the previous table. This
preserves the measured makeup term only.

| Reference | EQ properties |
| --- | --- |
| 42 | 1, 75, 9, 5600, 3, 1, 8500, 4, 1, 11100, 3 |
| 45 | 1, 200, 3, 4000, 2, 100, 5500, 2, 50, 9700, 4 |
| 63 | 1, 70, 6, 500, 0, 1, 5500, 6, 1, 10080, 12 |
| 3 | 1, 90, 10, 4000, 2, 15, 7500, 6, 1, 11000, 5 |
| 5 | 1, 200, 3, 500, 0, 1, 3000, 5, 1, 8000, 0 |
| 7 | 1, 100, 3, 500, 0, 1, 6000, 3, 1, 8000, 0 |
| 10 | 1, 110, 6, 3850, 3, 5, 5500, 4, 1, 9600, 6 |
| 11 | 1, 200, 9, 4000, 3, 1, 7500, 9, 1, 11200, 9 |
| 13 | 1, 160, 6, 4500, 6, 1, 7500, 3, 1, 8000, 0 |
| 18 | 1, 200, 5, 1500, 5, 6, 7000, 3, 88, 11160, 5 |
| 81 | 1, 120, 8, 5600, -5, 1, 2500, 0, 1, 11100, -20 |

Apply the same routing rule across all 100 kits. Enable
`mix_eq` for every drum and bass pad. Enable percussion
except on 00, 02, 07, 10, 12, 14, 16, 17, 18, 23, 25, 35,
42, 46, 47, 48, 49, 50, 51, 62, 70, 72, 74, 75, 85, 89,
93, 95, 99 and percussion pad 11 of 52. Leave bass headers
unchanged. All PCM and sample selections remain identical.
Candidate SHA-256 is
`f11c685584e759b07d97c31d0cfaa36d552c4f44a0e174abf7cb183e3637cbd6`.

#### Extending drum decays for the 51-kit control (#516)

Start with the decay-only image `784856ac` described in
`qualification-log.md`. Use the dry hardware anchors in the table.
The rates refer to the current packed samples. They are
reconstruction choices, not measurements of the missing ROM.
Capture and comparison remain at 44,100 Hz.

Fit the anchor at the existing channel count and rate for the
listed duration plus 40 ms. Match its level to the first half
of the old sample by least squares at zero lag, checking that
correlation exceeds 0.9999 and the gain agrees with the firmware
calibration within 0.001 dB. With N old frames at rate R, use
`pad_source.extend_wav` with offset 0, start N − round(0.065 R),
stop N − round(0.025 R) and end round(duration_ms × R / 1000).
Round to signed 16-bit PCM and run `pcm_edges.zero_crossings`.
Verify both endpoints are zero and the original first 120 ms
are byte-identical on every packed channel.

| Sample | Multisample | Velocity | Rate (Hz) | Duration (ms) | Gain (dB) | Frames |
| --- | --- | --- | --- | --- | --- | --- |
| CA | 6 | 112 | 5200 | 745 | 10.5419011335313 | 3874 |
| CB | 7 | 80 | 6800 | 365 | 13.4651315650853 | 2482 |
| CE | 9 | 112 | 4450 | 635 | 10.5420689255459 | 2826 |
| Co | 35 | 112 | 4450 | 615 | 10.5422337090161 | 2737 |
| Cq | 37 | 80 | 4450 | 890 | 13.4649162932043 | 3960 |
| Cz | 46 | 80 | 22000 | 760 | 13.4649802722567 | 16720 |
| D5 | 51 | 80 | 4450 | 800 | 13.4649796721701 | 3560 |
| D6 | 52 | 80 | 5400 | 720 | 13.465099253678 | 3888 |
| DA | 56 | 80 | 10225 | 900 | 13.4649711707056 | 9202 |
| DB | 57 | 80 | 8000 | 1020 | 13.4649318199206 | 8160 |

These ten replacements affect 40 velocity and pad combinations
in 18 programs. All 8,100 sample selections are unchanged.
The test image retains the three EQ profiles of the 51-kit
control. Its SHA-256 is
`4718603f07397a7ba0ffdba62be07df046de56027282506fb01dc9df69a93211`.

#### Reading the v1.02 effect directories (#516)

Run `python3 tools/effect_directory.py build/local/firmware/sr18-v1.02.ldr`
to follow all 36 editor pages to their property IDs, firmware
names and handler addresses. Append `--record reverb FILE.syx`
to check an authored Alesis record against this order. Repeat
the option with `compressor` and `eq` as needed. This checks
the canonical integer encoding. The legacy format is separate.

Read three pointers starting at `0x401d38`. Each editor holds
its page array at +8 and its count at +12. Follow the page's
widget pointer at +12 and the widget's descriptor pointer at
+4. The descriptor stores the handler at +0, name pointer at
+8 and ID at +12. The pointer chain matters because the 19
reverb descriptors cross between two memory regions. IDs
1–14 start at `0xff807e54` and 15–19 at `0x401870`, both with
24-byte stride. IDs 20–25 start at `0x4018e8` and 26–36 at
`0x401978`. The first compressor name pointer is at `0x4018f0`.

The following ranges come from the property setters. Use 0/1
for switches, which are stored as bytes. For unsigned fields
a negative input may select the maximum. The record decoder
reports the transmitted integer before any firmware clamp.

| Reverb ID | Parameter | Input range | Handler |
| --- | --- | --- | --- |
| 1 | Enable | 0/1 | `0xc1ee` |
| 2 | Input level | −90 to 0 dB | `0xc24c` |
| 3, 5 | High-pass and low-pass enables | 0/1 | `0xc2b8`, `0xc382` |
| 4, 6 | High-pass and low-pass frequency | 50–20,000 Hz | `0xc316`, `0xc3e0` |
| 7–9 | Feedback, damping, width | 0–100 | `0xc44c`, `0xc4b2`, `0xc518` |
| 10 | Predelay | 0–250 ms | `0xc57e` |
| 11 | Early reflection count | 0–2 | `0xc5e4` |
| 12 | Early level | −90 to 0 dB | `0xc648` |
| 13, 14 | Comb and all-pass counts | 0–8 and 0–4 | `0xc6b4`, `0xc718` |
| 15 | Gate enable | 0/1 | `0xc77c` |
| 16 | Gate threshold | −90 to 0 dB | `0xc7da` |
| 17–19 | Gate attack, hold, release | 0–2,000 ms | `0xc846`, `0xc8ac`, `0xc912` |

The eleven EQ and eleven compressor records for `f11c6855`
and the earlier authored reverb probe all decode in this
order. The probe sends +30 for input and +10 for early
level. Both setters clamp to 0 dB. None of these measurements
identifies the original factory reverb settings.

#### Reverb predelay units (#516)

Property 10 at `0xc57e` stores a 0–250 ms word at
`0x42edec + 0xe`. The L1 routine at `0xffa0ace8` reads the
word and multiplies it by 43 at `0xffa0acf0`–`0xffa0acf4`.
At `0xffa0ad1a` it calls `0xffa09fca` with that internal
frame count. The code at `0xffa09fe4`–`0xffa09fee` imposes
a minimum of eight frames. For a setting m, predict the
delay change relative to reference r in OCTA-CAPTURE frames
as follows, using the nominal SPORT clock.

```text
(max(8, 43*m) - max(8, 43*r)) * 44100 * 9216 / 400000000
```

Setting zero therefore leaves roughly eight capture frames
of delay. When a reflection is louder than the dry attack,
using the largest peak as the alignment origin can introduce
a full minimum-delay error. See the two-reference experiment
in [qualification](qualification-log.md#reverb-predelay-516).

#### Early reflection network (#516)

The firmware allocates two mono delay stages for early
reflections. At `0xffa0af4e`–`0xffa0af6e` it initializes
the slots at `0xff80444c` and `0xff804450` with lengths
430 and 989 internal frames. The setup at `0xffa0ad28`
copies the stage count from byte offset 16 of the reverb
state to `0xff804460`. The loop at `0xffa0a3c4`–`0xffa0a43c`
skips both stages for count zero. For each enabled stage
its input x and delayed sample d yield the following signal
flow, ignoring fixed-point rounding and saturation.

```text
write = x + d / 2
output = d - x / 2
```

The output becomes the next stage's input. Before the first
comb delay, an impulse therefore has the following coefficients.
The final column also shows the first combined return, which
can overlap the comb network in a full wet recording.

| Property 11 | 0 | 430 | 860 | 989 | 1419 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | 0 | 0 | 0 | 0 |
| 1 | −0.5 | 1 | 0.5 | 0 | 0 |
| 2 | 0.25 | −0.5 | −0.25 | −0.5 | 1 |

The mixer at `0xffa0a6de`–`0xffa0a774` adds the scaled mono
signal to both channels. The eight left comb lengths at
`0xffa0af72`–`0xffa0affe` are 1116, 1188, 1277, 1356,
1422, 1491, 1557 and 1617. Left all-pass lengths are 556,
441, 341 and 225. The corresponding right lengths are
23 frames longer in both banks. These are allocated delay
lengths. The active counts depend on properties 13 and 14.

#### Comb feedback and stereo width (#516)

The setters write feedback (property 7) to `0x42ee01` and
damping (property 8) to `0x42ee00`. Setup loads them in
reverse order at `0xffa0ab20`–`0xffa0ab24`. The loops at
`0xffa0ac2a` and `0xffa0ac40` populate the coefficient
pairs at offsets 8 and 12 within each 16-byte comb record.
For the left channel see `0xffa0a4f8`–`0xffa0a56a`.
Ignoring fixed-point rounding and saturation, the recurrence
for delayed sample d and input x is

```text
a = 0.005 + 0.993 * damping / 100
b = 0.4 + 0.5999 * feedback / 100
state = d + a * (previous_state - d)
write = x + b * state
output += d
```

The nonzero comb count divides the input gain at
`0xffa0ae6c`–`0xffa0aeb8`. Width (property 9) at
`0x42ee02` gives the same-side weight 0.5 + width/200
and complementary crossfeed. The sum of the stereo signals
is invariant to width and the difference scales by width/100.

#### Diagnostic reverb bank (#516)

Start from the combined EQ and sample image with SHA-256
`c22fabe4a7bdabd68a39888449b73e5f41eadea767bd4190beaf09dee68a9cc3`
and its matching plan and coverage files. Create a new local
directory using

```sh
python3 tools/reverb_bank.py build/local/firmware/sr18-v1.02.ldr BASELINE OUTPUT
```

The builder uses the 21 measured representatives in ascending
program order. It assigns one-based selectors in the drum kit
headers and inserts 102-byte reverb records. This is a local
selector order. The factory order remains unknown. Leave other
kits and pad sends unchanged. On each selected kit use the
measured network controls, predelay and early stage count.
Set the input to 0 dB. Use −90 dB as an experimental early
level for 11, 13, 39 and 95. Leave both input filters and
the gate disabled. The inactive cutoff, threshold and time
fields are placeholders.

Read back each selected record against the firmware property
directory. Compare the packed sample headers and both channel
planes with the input ROM independently of relocation. Check
all 8,100 target assignments against the input coverage.
The resulting image has SHA-256
`414af83ec7c3f627e0cd424f64be57ae1468141e358cf3c66f6787859ea903ca`.
A second build produced the same image byte for byte.

The optional `reverb_bank.py --filters` input supplies measured
high-pass and low-pass cutoffs for all 21 programs. The filter
setup at 0xffa0ada6 uses 43,403 Hz (0x47298b00) for coefficient
calculation. The stereo captures remain at 44,100 Hz. Round
the estimates to integer Hz and treat zero as bypass. Reject
duplicate, incomplete or unresolved measurements. Two builds
with the measured filters gave identical bytes and SHA-256
`639cec1cb22d90c72e778fc6deada768909a29acb3c1733ae6ac90aee9fb5f47`.

With measured filters, `--gates hardware` selects the seven
gate records tested on the device. `--gates detector` keeps
their times and changes only their thresholds to investigate
the internal level of the reconstructed sample bank. The
diagnostic thresholds are estimates from the last detector
crossings at 0xffa09e52. At −40 dB the firmware stored 327
in the enabled gate's threshold word. The external replay
gain correction is applied after this stage. Use the same
options for both `reverb_bank.py` and `reverb_firmware.py`.

| Gate profile | Repeated ROM SHA-256 |
| --- | --- |
| hardware | `11294ca9f4d1606f911a4ff751e08229dff6c5fb283b513c45fe58192254238b` |
| detector | `8e6a52ac54a3fd539d1562528e94aa355e92c8a23ae890f6ecd6e70d3c1dc0de` |

The `--all-kits` option maps all drum/percussion program
headers to 22 records using the assignments verified by
`reverb_assignment.py`. The selector order is local to this
image. Program 85 has the same fields as 00 except for its
disabled reverb switch. The builder verifies all selectors,
the canonical effect packets, all 8,100 pad assignments,
sample headers and both PCM planes. Two builds with
`--filters filters.json --gates hardware --all-kits` produced
SHA-256 `5b688368958e5b9f9832463931e88558d136c6ef53bf1358bde8197b188b7185`.

### Pad send bytes

`pad_send_bank.py` fits the recorded projections against
the four calibration curves again before using any survey
row. Map drum pads to slots 1–12 and percussion to 13–24.
Write byte 19 of each 20-byte pad record after the 24-byte
program header. Compare the complete rebuilt image to an
independent copy with only these bytes changed. Also compare
the full 8,100-entry target list. Against `5b688368`, the
first ten programs changed 239 bytes for 240 measurements.
SHA-256 was
`55102f20dc66876b930a92f1bbaf0f7db8d86a842f0120850fd7fd5adc67cb0b`.

The full factory survey uses one 100-point calibration and 24
pad strikes per program. Reacquire 30 after the wrong direct sound
on percussion pad 1 and 43 after an unfinished tail on percussion
pad 5. Both repeats yielded all 24 usable strikes. The remaining
23 values on 30 matched the earlier measurements. Percussion pad 1
resolved to 14. Use the two replacement kits in their entirety.

| Layer | Addresses | Minimum | Maximum | Zero | Value 32 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Drum | 1,200 | 0 | 66 | 59 | 968 |
| Percussion | 1,200 | 0 | 68 | 12 | 627 |

All 2,500 accepted calibration and pad clips have distinct hashes.
The incremental analysis with replacement kits and a complete
second survey from the original recordings produced identical
reports. Rebuilding from two copies of `5b688368` changed 2,329
bytes in each image. Check the decoded program, layer, pad and send
against every survey row. All 2,400 addresses matched. The two
32 MiB images agree byte for byte with SHA-256
`7d17ee6e13056f1b7c0ceecfde4fb2b0c7f57aa28469b5bc21f2807c5c9d0119`.
This covers send levels. The test signal replaced each stock voice
during the measurement, so qualify ordinary kit playback separately.
