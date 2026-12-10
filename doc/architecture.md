# Architecture

The project follows the source boundaries used by `blofeld-emu`.

| Path | Responsibility |
| --- | --- |
| `src/app/` | Executable, configuration and coordination of the instrument and host. |
| `src/vi/` | Planned SR-18 machine model, firmware loading, device bindings and timing. |
| `src/host/` | Planned host audio, MIDI and file integration. |
| `tools/` | Development tools for acquiring and verifying inputs. |

The SR-18 service parts list identifies the ADSP-BF531. The [firmware notes](firmware.md)
describe the decoded application image, its initial execution and the evidence
for the separate bootloader and sample storage. The Blackfin instruction set
belongs to the standalone core. Board boot storage, memory layout, devices and
timing belong to this project.
