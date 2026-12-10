# Quickstart

## Build

Use CMake 3.25 or newer, Ninja and Clang 19. The strict preset compiles with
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
