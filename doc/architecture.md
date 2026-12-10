# Architecture

The project follows the source boundaries used by `blofeld-emu`.

| Path | Responsibility |
| --- | --- |
| `src/app/` | Executable, configuration and coordination of the instrument and host. |
| `src/vi/` | Planned SR-18 machine model, firmware loading, device bindings and timing. |
| `src/host/` | Planned host audio, MIDI and file integration. |
| `tools/` | Development tools for acquiring and verifying inputs. |

The application update is an Alesis MIDI SysEx transfer. A bootable machine
profile still needs evidence for the board revision, processor and memory map,
boot code, sound ROM and peripheral behavior. Record those sources and image
hashes before choosing CPU or audio emulation dependencies.
