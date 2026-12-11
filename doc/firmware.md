# SR-18 v1.02 firmware and boot

## Processor and boot stages

The LD32 main-board bill of materials lists the Analog Devices ADSP-BF531,
Samsung K4S641632E SDRAM and M25PE80 serial flash. The M25PE80 has a capacity
of 1 MiB. The board revision and fitted parts of the reference unit still need
physical confirmation. [Alesis service manual, p. 74](https://www.manualslib.com/manual/2857290/Alesis-Sr-18.html?page=74) · [M25PE80 data sheet](https://media.digikey.com/pdf/Data%20Sheets/ST%20Microelectronics%20PDFS/M25PE80.pdf)

- The BF531 has an on-chip boot ROM at `0xef000000`. Boot straps select the source
  at reset. The family documentation specifies how the CPU reads 10-byte block
  headers, loads or zeroes memory and jumps to the reset vector. Analog Devices
  lists source for related BF533 silicon revisions. [EE-240](https://www.analog.com/media/en/technical-documentation/application-notes/ee-240_rev4.pdf) · [ADI BootROM source archive](https://sourceforge.net/projects/adiopshw/files/BootROM%20Source/)
- The SR-18's diagnostics report a separate Alesis bootloader version, `BootVers
  1.00`, and its power-on update mode is available when the application cannot boot.
  The application update starts at storage offset `0x020000`, so the first 128 KiB
  are outside its coverage. The bootloader's exact placement and the physical
  unit's boot straps remain unverified. [SR-18 diagnostics](https://www.alesisdrummer.com/index.php?topic=9193.0)

## Application update

The official v1.02 update contains 1,707 SysEx frames. Within each frame, groups
of eight seven-bit values encode seven bytes, most significant bit first. A full
frame contributes 192 bytes of loader data and the last contributes 80. The
eleven-byte trailer includes the little-endian destination offset and ends in an
eight-bit XOR checksum over the unpacked frame. Every frame's checksum and
contiguous offset were verified. [Alesis firmware archive](https://www.alesis.com/rscdn/919/downloads/sr18_v1.02.zip)

| Field | Value |
| --- | --- |
| Update storage offsets | `0x020000`–`0x06ffcf` inclusive |
| Extracted loader stream | 327,632 bytes, 260 Blackfin loader records |
| Record types | 132 copy, 127 zero-fill, 1 ignored global header |
| Loaded SDRAM range | `0x00000004`–`0x0042f893` inclusive, with gaps |
| Loaded L1 data range | `0xff804000`–`0xff807fb3` inclusive |
| L1 instruction ranges | `0xffa08000`–`0xffa0bfb3` and `0xffa10000`–`0xffa13fb3` |
| Application reset vector | `0xffa08000` |
| Loader SHA-256 | `52488e8dd5e2cf06f917bc309edf5eea95fe93270535f7bd6382dfa02f706805` |

`python3 tools/firmware.py --extract` reproduces the image from the pinned SysEx
file. In an offline GNU Blackfin 14.2 probe, preloading the LDR blocks and
starting at `0xffa08000` executed the original startup code in L1 and reached
application code in SDRAM. The native runner reaches the reset-to-IVG15
transition, PLL wake and external bus setup. It then executes the original
720-byte buffer initialization and the first heap allocations, including a
write of `0x200` to `0x00800000` from the parallel instruction at `0x0001e098`.
The earlier native and GNU BF531 traces with PF9 low matched 1,155 reads and
545 writes in order, plus 14 event vector writes up to `0x000023a6`, after
the GPIO initialization.
The GNU probe loads the two L1 instruction windows independently and places L1
data at `0xff804000`. Separate calls to the original fill routine confirmed 99
stores across 24 zero-length and nonzero-fill cases, with all four destination
alignments. Cold boot through the Alesis loader remains unverified.

The application writes `0x0001` to `EBIU_SDBCTL`, enabling a 16 MiB SDRAM
address window from `0x00000000` through `0x00ffffff`. The heap table at
`0x00405140` declares pools starting at `0x00800000` and `0x00c00000`. The
emulated board backs the application-visible window. The capacity of the fitted
SDRAM in the reference unit is still unverified. [BF533 family hardware reference, table 17-6](https://www.analog.com/media/en/dsp-documentation/processor-manuals/ADSP-BF533_hwr_rev3.6.pdf#page=744)

The application sets GPIO input enable to `0xc3e0`, direction to `0x3c1f`,
and edge, both-edge and interrupt mask A to `0x0040`. It reads `CHIPID` at
`0xffc00014` between GPIO accesses. Analog Devices gives this register address
in anomaly 05000283. Its boundary-scan model gives the family ID with a version
field of 2. The board model uses the same family ID bits with version zero,
matching the GNU BF531 probe, and starts with clear GPIO output latches. Pin
wiring and the fitted silicon revision remain to be checked on the physical
unit. [ADSP-BF531 family data sheet, GPIO](https://www.analog.com/media/en/technical-documentation/data-sheets/adsp-bf531_bf532_bf533.pdf#page=10), [Analog Devices anomaly 05000283](https://www.analog.com/media/en/dsp-documentation/integrated-circuit-anomalies/adsp-bf531_bf532_bf533_anomaly.pdf#page=14), [Analog Devices boundary-scan model](https://www.analog.com/media/en/simulation-models/bsdl-model-files/ADSP_BF533_mbga.bsdl.txt)

Startup masks bit 9 of the flag data register and stores the inverted value
at `0x0042ebe4`. The display routine at `0x3864` uses this byte to select the
product banner. The SR-18 board model supplies a high level on PF9 when the
pin is configured as an input with its buffer enabled. The unmodified
application stores zero and sends `Alesis` and `SR18` over SPI. Earlier traces
with PF9 low selected the shared firmware's XR20 path. The PF9 level comes
from the firmware's product selection, pending electrical confirmation.
[BF533 family hardware reference, GPIO input enable](https://www.analog.com/media/en/dsp-documentation/processor-manuals/ADSP-BF533_hwr_rev3.6.pdf#page=616)

Startup sets the Timer 2 period to `0x208d5` and its configuration to `0x0019`.
The parallel instruction at `0x000151d4` stores the entry value `4` to
`TIMER_ENABLE` while clearing `R0`. GNU BF531 stores `0` on this instruction
because its packed subtract updates `R0` before the memory slot reads it.
Through `0x0001563a` the traces captured with PF9 low agree on the remaining
transactions, including 1,183 reads, 574 writes and 14 event vectors. The
firmware has configured SPI select and baud registers and set the UART divisor
access bit at this point.
[BF533 family hardware reference, timer registers](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=623) · [UART register aliases](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=579)

The original startup continues through the DAG-backed copy routines, disables
the SPORT0 transmit DMA channel by writing zero to `DMA2_CONFIG`, and programs
the SPORT0 and SPORT1 control and divider registers. The SPORT0 transmit clock
values match the [output sample clock reconstruction](sound-rom.md#output-sample-clock).
The native and GNU traces agree on 3,532 reads, 4,274 writes and 14 event vectors
through `0x0001ae70`, with the previously recorded `TIMER_ENABLE` difference.
The firmware then polls `CYCLES` and `CYCLES2` until the counter reaches at
least 400,000 cycles. Both runs advance by 11 cycles per pass and leave the loop
at `0x0001ae90`. The native run takes 34,478 passes and the GNU run takes
34,123. The first native counter value is 3,907 cycles below GNU because the
native probe wakes immediately from the PLL `IDLE` and GNU charges 3,908
cycles for it. [BF533 family hardware reference, DMA configuration](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=369) · [DMA peripheral mapping](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=386)

The firmware proceeds to the SPI readiness routine and reads `SPI_STAT` at
`0x00012bec`. Both the native and GNU runners read `0x0001` for the idle port.
The application runs the accumulator-based delay and sends 158 SPI values in
the same order in the native and GNU runs. At `0x00002d86` it writes
`0x0007ffff` to `SPORT1_TX`. The startup test checks the sequence through this
write and separate fixtures exercise the SPI timing and SPORT FIFO status.
[BF533 hardware reference, SPI status](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=447) · [SPORT transmit FIFO](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=527)

At `0x00012f06` the native application starts configuring the SPORT0 DMA
buffer at `0xff804d4c`. DMA2 fetches four 32-bit columns spaced 32 bytes
apart across eight rows. A signed Y stride of `-92` advances the next
row's base by four bytes. The transmitter accepts interleaved primary
and secondary words. The IVG10 handler at `0xffa0b1c8` acknowledges
completion and alternates between the 128-byte buffers. The startup
regression checks the register sequence and first buffer reads. A separate
test sends two nonzero buffers and checks the transmitted pairs, cadence
and completion interrupts.

## Factory samples

Alesis specifies a 32 MB sound set. The device identifies its sound ROM
independently of the application version. The v1.02 update contains the reader
for the separate bank. The [sound ROM notes](sound-rom.md) document the
sample and multisample tables recovered from that reader. The factory ROM
contents and revision of the reference unit remain to be verified. Stereo
recordings from the OCTA-CAPTURE supply the waveform material for local
reconstruction as well as separate comparison takes. [Alesis product overview](https://www.alesis.com/rscdn/919/documents/sr_18_2008_alesis_product_overview.pdf) · [Sound ROM version readout](https://www.alesisdrummer.com/index.php?topic=9193.0)
