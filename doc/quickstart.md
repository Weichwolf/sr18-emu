# Quickstart

## Build

Use CMake 3.25 or newer, Ninja, Clang 19 and the LLVM 19 development package.
The tests use Python 3.11 or newer. CMake uses the sibling `../blackfin` source
checkout by default. Set `SR18_BLACKFIN_SOURCE_DIR` to select a different
checkout, or set it to an empty value and make the installed `blackfin` CMake
package available through `CMAKE_PREFIX_PATH`. The strict preset enables
AddressSanitizer and UndefinedBehaviorSanitizer.

```sh
cmake --preset strict
cmake --build --preset strict
ctest --preset strict
build/strict/sr18-emu --version
```

Use `release` in place of `strict` for the optimized build.
Install the `libsamplerate` development package and `pkg-config` to enable
direct WAV export.

## Local references

Use Python 3.11 or newer to fetch the Alesis update and documentation and
verify them against [downloads.json](downloads.json).

```sh
python3 tools/references.py --fetch
python3 tools/references.py --verify
```

The tool stores all references under `build/local/downloads/` and extracts
`ld32-app-1.02.syx` and the Trigger I/O User backup from the verified archives.
`--verify` works offline. The reference manual includes the MIDI implementation
chart. Alesis also documents
[transfer of song and pattern data](https://support.alesis.com/support/solutions/articles/69000856472-alesis-sr18-how-to-transfer-song-pattern-data-between-two-sr18-s).

Inspect a raw `.syx` backup offline and print its User kit and file inventory as JSON.

```sh
python3 tools/inspect_backup.py 'build/local/downloads/SR18 TIO dump Version 1.0.syx'
```

This Alesis archive describes its own Trigger I/O User kits. See
[backup format and qualification](qualification.md#user-memory-backups).

Inspect the update and extract the original loader stream for offline analysis.

```sh
python3 tools/firmware.py --extract
```

The LDR file is written to `build/local/firmware/`. See [firmware.md](firmware.md)
for the update's address range, entry point and hardware evidence.

## Application startup

```sh
build/strict/sr18-emu --firmware build/local/firmware/sr18-v1.02.ldr --stop-at 0x0001ae70 --trace
```

The emulator starts the preloaded firmware and stops before the instruction at
`0x0001ae70` after startup has configured GPIO, Timer 2, SPI, UART and both
SPORTs.
Omit `--stop-at` to get the first native execution diagnostic.
`--trace` prints board reads and writes, synchronization, the PLL wake, and the
populated core interrupt vectors. DMA reads are marked `D`. Each `TX0`
line contains a core-cycle timestamp and the raw primary word with the
secondary word when enabled. Use `--sound-rom build/local/sr18-sound.rom`
with a local 32 MiB sound image to continue through the flash probe at
`0x000025a2`. Supply the same local `.ldr` to CMake to run the original
startup through the probe, interrupt setup and DMA enable with a generated
test image. The regression also checks the SR-18 product flag and the SPI
banner sent by the instruction sequence at `0x00003864`.

For offline MIDI replay, use `--midi-in FILE`. Each line contains a decimal
core-cycle timestamp followed by a decimal byte from 0 to 255. The timestamp
marks the end of that byte's serial frame. Keep timestamps in ascending order.
Use `--midi-out NEW_FILE` to record outgoing bytes in the same two-column
format. Timestamps mark the end of each UART transmit frame. The output can
be used with `--midi-in` on a separate run, with a timestamp offset if needed.
With `--trace`, each `MIDI-TX` line contains a decimal core-cycle timestamp
and a hexadecimal byte.

Use a cycle limit and a new output path to capture the firmware's digital audio
from a finite MIDI replay.

```sh
build/release/sr18-emu --firmware build/local/firmware/sr18-v1.02.ldr \
  --sound-rom build/local/sr18-sound.rom --midi-in build/local/notes.txt \
  --stop-cycle 610000000 --sport-out build/local/sport0.txt --wav-out build/local/sport0.wav
```

`--stop-cycle` takes an absolute decimal timestamp from boot. The run stops at
the first instruction boundary it reaches at or after that cycle and prints the
actual stopping cycle. An earlier `--stop-at` address can end the run first.
Choose a limit after the last scheduled MIDI byte with time for the release.
`--sport-out` writes only the `TX0` lines, with decimal cycle timestamps and
unsigned raw words in transmission order. It keeps the native timing and
amplitude for offline comparison. The SR-18 output clock and the 44.1 kHz
hardware capture rate are documented in [sound-rom.md](sound-rom.md).
`--wav-out` writes 24-bit stereo PCM at 44.1 kHz with unity gain and the
original slot order and polarity. The two output options can be used independently.

Use Python with NumPy and `libsamplerate` to convert a continuous firmware
1.02 trace to a new 24-bit stereo WAV at 44.1 kHz.

```sh
python3 tools/render_sport.py build/local/sport0.txt build/local/sport0-from-trace.wav \
  > build/local/sport0.json
```

The converter pairs consecutive primary words in transmission order and
checks the 4,608-cycle interval between words. An unpaired final word is
counted in the JSON report. The report also records the first word cycle,
resampling ratio, file hashes and any samples clipped during PCM conversion.
The default is unity gain and the original slot order and polarity. Apply
measured calibration with `--swap-channels`, `--invert` and `--gain-db`.

Use `--flash-out NEW_FILE` to export the 1 MiB serial flash at a requested
stop. Pass that file as `--flash-in FILE` on the next boot. Supply the
application loader and sound ROM as usual. A run without `--flash-in`
starts with erased serial flash. Each export uses a new path and includes
only operations that completed by the stop cycle.

Use `--panel-in FILE` for timestamped switch contacts. Each line lists the
core cycle, row (0–5), column (0–7) and contact state (1 for closed or 0 for
open), in decimal. Contacts start open. List the
changes in ascending cycle order. A line `0 2 7 1` holds SAVE/COPY from
power-on. A later line with state 0 releases it.

```sh
cmake --preset strict -DSR18_TEST_FIRMWARE="$PWD/build/local/firmware/sr18-v1.02.ldr"
cmake --build --preset strict
ctest --preset strict
```
