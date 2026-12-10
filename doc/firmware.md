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
application code in SDRAM. This verifies the application entry for a preloaded
machine. Cold boot through the Alesis loader remains unverified.

## Factory samples

Alesis specifies a 32 MB sound set. The device identifies its sound ROM
independently of the application version. The decoded LDR has about 320 KiB of
code and data and has no separate sample-bank image. Searches found recordings
and one-shot WAV libraries, with no verified raw factory image. Authentic audio
emulation needs a readout from a physical unit and identification of its
sample-storage device and revision. MIDI-triggered recordings from the
OCTA-CAPTURE provide a separate comparison reference. [Alesis product overview](https://www.alesis.com/rscdn/919/documents/sr_18_2008_alesis_product_overview.pdf) · [Sound ROM version readout](https://www.alesisdrummer.com/index.php?topic=9193.0)
