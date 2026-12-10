# Architecture

The project follows the source boundaries used by `blofeld-emu`.

| Path | Responsibility |
| --- | --- |
| `src/app/` | Executable, configuration and coordination of the instrument and host. |
| `src/vi/` | SR-18 application loader, board memory and early initialization through the native Blackfin core. |
| `src/host/` | Planned host audio, MIDI and file integration. |
| `tools/` | Development tools for acquiring and verifying inputs. |

The SR-18 service parts list identifies the ADSP-BF531. The [firmware notes](firmware.md)
describe the decoded application image, its initial execution and the evidence
for the separate bootloader and sample storage. The Blackfin instruction set
belongs to the standalone core. Board boot storage, memory layout, devices and
timing belong to this project.

The native runner preloads the application's SDRAM and split L1 banks from the
Blackfin loader records. The board supplies scratchpad and data-memory accesses
and the startup register bindings. A PLL control change arms the wakeup. When
the core executes `IDLE`, the board checks `SIC_IWR` and advances directly to
the enabled PLL lock event in one step.
The core owns interrupt vector accesses. [BF533 hardware reference, PLL programming](https://www.analog.com/media/en/dsp-documentation/processor-manuals/ADSP-BF533_hwr_rev3.6.pdf#page=343)
