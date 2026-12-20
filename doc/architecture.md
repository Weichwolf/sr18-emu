# Architecture

The project follows the source boundaries used by `blofeld-emu`.

| Path | Responsibility |
| --- | --- |
| `src/app/` | Executable, configuration and coordination of the instrument and host. |
| `src/vi/` | SR-18 application loader, board memory and early initialization through the native Blackfin core. |
| `src/host/aot/` | Optional private disk storage for native Blackfin blocks. |
| `src/host/audio/` | SPORT0-to-PCM conversion and stereo WAV output. |
| `src/host/linux/jack/` | MIDI input and stereo PCM output against the JACK clock. |
| `src/host/macos/` | CoreMIDI input and stereo CoreAudio output against the default device clock. |
| `tools/` | Development tools for acquiring and verifying inputs. |

The SR-18 service parts list identifies the ADSP-BF531. The [firmware notes](firmware.md)
describe the decoded application image, its initial execution and the evidence
for the separate bootloader and sample storage. The Blackfin instruction set
belongs to the standalone core. This project links `blackfin::core` and uses
its public `blackfin/core.hpp` and `blackfin/memory.hpp` headers. Board boot
storage, memory layout, devices and timing belong to this project.

An application session loads SDRAM and the split L1 banks from the Blackfin
loader records. The board lends fixed RAM window descriptors to Blackfin.
This allows native loads within the primary SDRAM window to read its backing
bytes directly. The board supplies register I/O callbacks. Tracing routes RAM
through those callbacks to record each access. The session supplies code
bytes to `Core::compile` and keeps a bounded
cache with 4,093 sets of four blocks. If the primary set is full, the
runner looks for an empty slot in a second set selected from the quotient
of the halfword address and the set count. A lookup probes that set only
on a primary miss. When both sets are full the primary set evicts blocks
in round-robin order. Installed images stay in place during native execution.

For transfers within a CPU slice, the board remembers the last exact block
start at each of 8,192 indices selected by the low bits of the halfword
address. Each hint points to a fixed cache slot. The board checks the
slot's current address on every hit and still validates its instruction
bytes or bank version. A collision or a reused slot falls back to the normal
cache lookup. Interior entries use the continuation index. A restart
discards the hints even when the prepared images survive.

The instruction-only L1 banks and writable SDRAM use extended
blocks of up to 96 instructions. These follow conditional fallthrough and scan
toward forward branch targets. SDRAM and L1 entries with
matching low address bits can stay cached together. Before installing an entry,
the runner checks the backing bytes for the span reported by
`NativeImage::prepared_span_size`. Two counters allow reuse of a successful
comparison. One covers both instruction-only L1 banks. The other covers
the first 128 KiB of SDRAM, where most observed application code resides.
An SDRAM span must fit entirely within that prefix to use the counter.
All other SDRAM spans require a byte comparison at every entry. Restart
clears saved versions. If a counter wraps, its bank falls back to byte
comparisons for the rest of the board's lifetime.

During a native transfer, the runner checks the most recent exact
entry for that slot. A matching address and nonzero bank version let
it update the active write window and return the image directly.
Each slot stores the exclusive end of its SDRAM window alongside the
entry address. Preparation and restart derive it from the actual prepared
span. L1 uses zero as the end, leaving no overlapping CPU data stores.
A slot collision, a continuation or an unverified span goes through
the full lookup or byte comparison. The runner checks the stop address
and peripheral deadline before either path.

Loader writes, memory DMA and CPU stores advance the corresponding
counter. The mapped write notification range covers the SDRAM prefix
even while executing L1. For higher SDRAM blocks the range extends to
the end of the active span. The board ignores stores in the intervening
gap. Writes to the active instruction window and DMA writes to either
instruction-only bank request a yield. A store to dormant SDRAM code
only requires revalidation on entry. When an instruction budget expires
inside a valid block, the next call resumes it
with the retained CPU and device state.

`Application::run_until` advances to an instruction boundary at or after an
absolute core-cycle deadline. Hosts can queue ordered future MIDI serial
completions and receive timestamped SPORT0 words through a typed callback.
The board supplies the earliest UART, SPORT0, timer, memory DMA or host
deadline to `Core::run_until`. Native execution retires the instruction
that crosses the deadline before the board advances the devices. The board
keeps the next device deadline between CPU slices and advances the timed
devices when that deadline is reached. Device accesses that can change a
schedule, service of a due event, a new MIDI input batch, and a PLL divider
change invalidate the cached deadline.
The general-purpose timers cache their earliest transition until a timer
starts, stops or reaches a scheduled event. This preserves the board's
device service order when deadlines coincide.
`Application::restart` loads a fresh board and CPU from the supplied inputs
and retains the native block cache when the stop address stays the same.
Prepared-only execution returns the missing PC and current cycle before
compiling a new block. This lets a host measure execution after preparation
and detect code that still needs preparation.
The one-shot boot and trace command uses the same session. A PLL control
change arms the wakeup. When the core executes
`IDLE`, the board checks `SIC_IWR` and advances directly to the enabled PLL lock
event in one step.
The core owns interrupt vector accesses. [BF533 hardware reference, PLL programming](https://www.analog.com/media/en/dsp-documentation/processor-manuals/ADSP-BF533_hwr_rev3.6.pdf#page=343)

During on-demand preparation the host can look up a persistent artifact using
the current block bytes, entry address and compilation options. The CLI enables
this with `--aot-cache`. The host calls `Core::load` for a candidate and uses
`Core::compile` on a cache miss. It publishes a compiled artifact by renaming a
completed temporary file in the same directory. Prepared-only execution
uses the session's in-memory native blocks.

A score rehearsal under `--prepare --midi` counts transfers between
native blocks during playback and groups the most frequent connected
targets into regions. The AOT cache stores the plan for the loader and
selects matching native artifacts from the current instruction bytes.
Both live hosts install the linked regions before opening playback.
A linked artifact can enter another covered block without returning
through the host lookup. Every span uses versioned instruction storage.
The runner validates the source bytes on a version change and falls back
to the original blocks if any linked span changed.

With `--jack-prepare`, a separate boot first processes a host MIDI
schedule through the emulated UART. The board uses the same loader,
sound ROM, serial flash seed and native preparation callback as the
live session. It has no output sinks. The deadline is 40,000,000
cycles after the final serial completion. An unsuccessful run stops
startup. On success, `Application::restart` creates a fresh CPU and
board with the live sinks and rebinds the native blocks to its memory.
The input queue, PCM converter history and guest writes from the
rehearsal are absent from the live session.

After live boot and before JACK activation, the host enumerates candidate PCs
in the selected compiler cache. It resolves each path again using the
current instruction bytes, entry and options and calls `Core::load`.
This pass skips missing or invalid objects and fills only vacant slots.
It leaves the booted PC, cycles and memory in place.

The session indexes interior instruction boundaries in resident images with
[`NativeImage::accepts_entry`](https://github.com/Weichwolf/blackfin/pull/185).
An exact PC hit takes priority. An interior hit must still pass the current
slot's entry check and the backing byte check for the full prepared span.
The mapped write watch also covers that entire span. Restart clears the
index. A live period first runs with prepared code. On a miss it resumes
at the same PC with normal on-demand preparation and counts the affected
period once.

JACK normally schedules successive received bytes 128,000 guest
cycles apart (320 µs at 400 MHz). A complete JACK event first becomes
eligible one audio frame after its timestamp. This allows the last
guest instruction of the previous period to finish. The option
`--jack-packets` uses a virtual input transport for complete MIDI
channel messages. Their bytes are delivered 32,000 cycles apart
(80 µs) through the same UART and interrupts. Each event still
reserves its full DIN duration before another can start. SysEx,
system messages, fragments and explicit cycle schedules keep their
existing timing. Leave this option off for physical MIDI comparisons.

The UART counts unread bytes overwritten on receipt and external
bytes discarded while disabled or in loopback. Reading the guest
status register clears the hardware error bit without clearing the
session count. A nonzero count fails the live run and the offline
reference. Host queue losses are reported separately.

After handling MIDI and stereo output, the JACK callback publishes the
completed frame count. On Linux it wakes an idle renderer through a private
futex, following the playback design in blofeld-emu. The renderer arms the
wait and rechecks the count before sleeping. The callback clears the wait
word before waking the renderer. A timeout of one period lets the renderer
check for shutdown even if callbacks stop. Other platforms poll at 50 µs.
Only the published count advances the render schedule.

The host audio stream pairs consecutive SPORT0 primary words into stereo frames
and checks their cadence. It retains partial frames and resampler state across
host blocks and converts the [nominal firmware rate](sound-rom.md#output-sample-clock)
to 44.1 kHz. The offline WAV writer drains the libsamplerate best-quality
converter at the end of a finite render.

JACK uses a causal 128-tap minimum-phase FIR. Before activation the host
expands a polynomial per tap into 15,876 rows of float coefficients.
Each output frame advances the input clock by exactly 15,625/15,876 of a
stereo frame. A mirrored ring holds the current input frame and its 127
predecessors, initially zero. Both channels use the same row and accumulate
in double precision. A trace with N complete stereo frames produces
`ceil(N × 15876 / 15625)` frames without lookahead or appended silence.
Use `tools/render_sport.py --resampler live` to reproduce this path offline.
Regenerate the coefficients with
`python3 tools/design_live_filter.py > src/host/audio/live_filter.inc` using NumPy.

On macOS the default output Audio Unit receives interleaved stereo at the
device's 44.1 or 48 kHz rate. At 48 kHz each frame advances the same SPORT
resampler by 3125/3456 of an input frame. CoreAudio requests 48 frames by
default and passes the actual device grant to the renderer. The callback
copies timestamped PCM blocks from a preallocated queue, fills uncovered
frames with silence and publishes the sample and host clock position.
Firmware runs outside the callback and renders three device periods ahead.
CoreMIDI packet timestamps share the host clock and map to guest UART bytes
at DIN spacing. The device buffer handling follows blofeld-emu.

The board provides the SIC mask and three assignment registers with their
hardware reset values. The firmware later installs its IVG7–IVG14 handlers
in the core and writes `0x006fc400` to the SIC interrupt mask and wakeup
enable registers. DMA2 completion and DMA errors update SIC status and use
these assignments to request the corresponding core interrupt.
[BF533 hardware reference, system interrupt controller](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=177)

The SPI controller uses the core's nominal cycle progress and `PLL_DIV` to
time polled master transfers from the configured baud rate and word width.
Reading the receive buffer can queue the next transfer while a word is in
flight. PF2 selects an M25PE80 with an initially erased 1 MiB array. It returns
its JEDEC ID and supports reads, page program and write, and page and sector
erase. Program and erase operations report busy for the nominal data sheet
intervals. An optional 1 MiB file supplies the raw array at power-on. A
requested stop can export the array after advancing flash timing to the
current core cycle. The new instance starts with reset SPI and flash control
state and the bytes from the supplied image.
[BF533 hardware reference, SPI flags and transfer modes](https://www.analog.com/media/en/dsp-documentation/processor-manuals/ADSP-BF533_hwr_rev3.6.pdf#page=442) · [M25PE80 data sheet, timing](https://media.digikey.com/pdf/Data%20Sheets/ST%20Microelectronics%20PDFS/M25PE80.pdf#page=51)

Each SPORT port has an eight-halfword transmit FIFO. A word wider than 16 bits
takes two FIFO slots. Primary and secondary words use the same clock slot
when both data lines are enabled. SPORT0 consumes DMA2 data at intervals
set by the configured divider and word length. DMA2 advances the signed row
and column strides in stop mode, requests the completion interrupt after
the final memory read and preserves queued words when firmware submits the
next buffer. The boot runner advances the device at its scheduled core
cycles. DMA and bus arbitration delays, external clocks and physical audio
output remain pending.
[BF533 hardware reference, DMA refresh](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=397) · [Transmit FIFO ordering](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=527)

The firmware uses memory DMA stream 0 to fetch samples from the sound flash
window. Stream 1 moves halfwords between the contiguous mixer buffer and
voice buffers selected by descriptor arrays. Both streams use the same
interrupt handler, which acknowledges completion on the destination channel.
The board schedules 1D and 2D stop and descriptor-array transfers from SCLK
and exposes completion and error status to the SIC. Transfer timing models
the documented startup delays and nominal bandwidth. FIFO overlap and
contention between buses are approximated.
For a single linear transfer between SDRAM and L1 data SRAM, the board can
schedule its completion and copy the beats that are due as a contiguous
prefix. CPU or SPORT DMA accesses that overlap the pending ranges expose
the due bytes before the access proceeds. MDMA register accesses, competing
streams and instruction fetches synchronize the transfer at the applicable
cycle. Instruction writes retain per-beat visibility and invalidation
while the core can fetch from the destination.
[BF533 hardware reference, memory DMA and descriptor arrays](https://www.analog.com/media/en/dsp-documentation/processor-manuals/ADSP-BF533_hwr_rev3.6.pdf#page=404)

The UART models the receive buffer, transmit holding and shift registers,
and the associated SIC requests. Firmware v1.02 configures 8N1 and routes
UART RX and TX to IVG14 and IVG13. The board schedules transmit completion
from the divisor and SCLK. The input schedule supplies completed serial
bytes. Loading an idle transmit shift register uses a one-SCLK delay.
[BF533 hardware reference, UART](https://www.analog.com/media/en/dsp-documentation/processor-manuals/ADSP-BF533_hwr_rev3.6.pdf#page=575)

The panel data and scan latches accept byte writes at `0x20306000` and
`0x2030a000`. Firmware v1.02 initializes them to `0xff` and `0x00`
before writing the 32-bit Timer 2 pulse width at `0xffc0062c`. Timer 2 runs
from SCLK and raises a period interrupt through SIC source 18. The firmware
acknowledges the interrupt and rollover error in `TIMER_STATUS` and reads the
panel columns at `0x2030c000`. Bits 2–7 of the scan latch select six rows.
Closed contacts on selected rows pull their column bits low. A timestamped
schedule supplies switch edges, and firmware sees the current levels each
time it reads the panel inputs. Physical switch bounce, external timer
capture and changes to SCLK while a timer runs still need hardware
verification and integration.
[BF533 hardware reference, timer registers](https://tvsat.com.pl/PDF/A/adsp-bf533_ad.pdf#page=625)
