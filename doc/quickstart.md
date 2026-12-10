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

## Local references

Use Python 3.11 or newer to fetch the Alesis update and documentation and
verify them against [downloads.json](downloads.json).

```sh
python3 tools/references.py --fetch
python3 tools/references.py --verify
```

The tool stores all references under `build/local/downloads/` and extracts
`ld32-app-1.02.syx` from the verified update archive. `--verify` works offline.
The reference manual includes the MIDI implementation chart. Alesis also
documents [transfer of song and pattern data](https://support.alesis.com/support/solutions/articles/69000856472-alesis-sr18-how-to-transfer-song-pattern-data-between-two-sr18-s).

Inspect the update and extract the original loader stream for offline analysis.

```sh
python3 tools/firmware.py --extract
```

The LDR file is written to `build/local/firmware/`. See [firmware.md](firmware.md)
for the update's address range, entry point and hardware evidence.

## Application startup

```sh
build/strict/sr18-emu --firmware build/local/firmware/sr18-v1.02.ldr --stop-at 0x0001563a --trace
```

The emulator starts the preloaded firmware and stops before the instruction at
`0x0001563a` after startup has configured GPIO, Timer 2 and SPI and opened the
UART's divisor latches.
Omit `--stop-at` to get the first native execution diagnostic.
`--trace` prints board reads and writes, synchronization, the PLL wake, and the
populated core interrupt vectors. Supply the same local `.ldr` to CMake to
check the ordered buffer writes and the allocator checkpoint.

```sh
cmake --preset strict -DSR18_TEST_FIRMWARE="$PWD/build/local/firmware/sr18-v1.02.ldr"
cmake --build --preset strict
ctest --preset strict
```
