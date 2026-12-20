// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "boot.hpp"
#include "dma2.hpp"
#include "mdma.hpp"
#include "panel.hpp"
#include "peripheral_clock.hpp"
#include "sound_rom.hpp"
#include "spi.hpp"
#include "sport.hpp"
#include "timers.hpp"
#include "uart.hpp"

#include <algorithm>
#include <array>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <iosfwd>
#include <optional>
#include <span>
#include <vector>

namespace blackfin {
class Core;
}

namespace sr18 {

inline constexpr std::uint32_t application_entry = 0xffa08000;

class Board {
public:
  [[nodiscard]] std::uint64_t dropped_midi_bytes() const noexcept { return uart_.dropped_bytes(); }

  explicit Board(const BootOptions &options);
  std::span<std::byte> loader_memory(std::uint32_t address, std::size_t size);
  // Instruction storage has a fixed address and size for the lifetime of the board.
  [[nodiscard]] std::span<const std::byte> instructions(std::uint32_t address) const noexcept;
  // Versioned spans are outside every deferred DMA destination.
  [[nodiscard]] const std::uint64_t *instruction_bank_version(std::uint32_t address,
                                                              std::size_t size) const noexcept;

  // Only SDRAM is writable through CPU data mappings. DMA writes to
  // instruction RAM invalidate execution separately, so its window is empty.
  [[nodiscard]] static std::uint32_t instruction_window_end(std::uint32_t address,
                                                            std::size_t size) noexcept {
    return address < sdram_size ? address + static_cast<std::uint32_t>(size) : 0;
  }

  void watch_instructions(std::uint32_t address, std::uint32_t end) noexcept {
    instruction_window_ = {.first = address, .end = end};
    // Blackfin exposes one contiguous range. Writes in the gap between
    // the prefix and a higher block are filtered by observe_instruction_write.
    watched_.end = std::max<std::uint64_t>(code_prefix, instruction_window_.end);
  }

  [[nodiscard]] bool deferred_dma_writes(std::uint32_t address, std::uint64_t end) const noexcept;
  void prepare_instruction_fetch(std::uint32_t address, std::uint64_t end);

  [[nodiscard]] bool deadline_is_current() const noexcept {
    return !peripheral_deadline_dirty_ && !instruction_write_;
  }

  [[nodiscard]] bool take_instruction_write() noexcept {
    const auto written = instruction_write_;
    instruction_write_ = false;
    return written;
  }

  [[nodiscard]] blackfin::Memory memory_binding() const;
  [[nodiscard]] blackfin::Io io() noexcept;
  void set_core(blackfin::Core &core) noexcept;
  [[nodiscard]] bool queue_midi(std::span<const MidiByte> bytes);
  [[nodiscard]] std::optional<std::uint64_t>
  execution_deadline(std::optional<std::uint64_t> stop_cycle) noexcept;
  void advance_peripherals();
  bool wake_from_idle();
  [[nodiscard]] std::span<const std::byte> flash_image() noexcept;
  void write_memory_snapshot(std::ostream &output);

private:
  struct Region {
    std::uint32_t base;
    bool code;
    bool data;
    std::vector<std::byte> bytes;
  };

  struct Register {
    std::uint32_t address;
    blackfin::MemoryWidth width;
    std::uint32_t value{};
  };

  struct AccessRange {
    std::uint32_t address;
    std::size_t size;
  };

  std::span<std::byte> memory(AccessRange range, bool loader);
  std::span<std::byte> dma_memory(std::uint32_t address, blackfin::MemoryWidth width);
  void invalidate_instructions() noexcept;
  void observe_instruction_write(blackfin::MemoryWidth width, std::uint32_t address) noexcept;
  Register *find_register(std::uint32_t address, blackfin::MemoryWidth width);
  [[nodiscard]] PeripheralClock peripheral_clock() noexcept;
  [[nodiscard]] std::uint16_t read_flags(std::size_t group) noexcept;
  [[nodiscard]] std::uint8_t read_panel_columns() noexcept;
  [[nodiscard]] std::optional<std::uint64_t> midi_deadline() const noexcept;
  [[nodiscard]] std::optional<std::uint64_t> peripheral_deadline() noexcept;
  void update_mdma_deadline() noexcept;
  void advance_uart();
  void advance_audio();
  void advance_mdma();
  void sync_dma_memory(std::uint32_t address, blackfin::MemoryWidth width);
  [[nodiscard]] static bool can_copy_dma(Mdma::RamCopy copy) noexcept;
  void advance_timers();
  void pump_audio(PeripheralClock clock);
  [[nodiscard]] std::uint32_t peripheral_interrupts() const noexcept;
  void forward_peripheral_interrupts();
  bool write_timer(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t value);
  bool write_audio(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t value);
  bool write_mdma(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t value);
  bool read_mdma(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t &value);
  bool write_uart(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t value);
  bool read_uart(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t &value);
  void write_register(Register &reg, std::uint32_t value);
  bool write(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t value);
  bool synchronize(blackfin::Synchronization kind);
  bool read(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t &value);
  void trace_access(char direction,
                    blackfin::MemoryWidth width,
                    std::uint32_t address,
                    std::uint32_t value);

  static constexpr std::size_t register_count = 19;
  std::array<Region, 5> memory_;
  Register pll_divider_register_;
  Register sic_mask_register_;
  std::array<Register, register_count> registers_;
  SoundRom sound_rom_;
  std::array<std::uint16_t, 3> gpio_flags_{};
  Timers timers_;
  std::uint8_t panel_data_{};
  std::uint8_t panel_scan_{};
  std::array<std::uint8_t, panel_rows> panel_contacts_{};
  std::span<const PanelContact> panel_input_;
  Uart uart_;
  std::deque<MidiByte> midi_input_;
  Spi spi_;
  Dma2 dma2_;
  Mdma mdma_;
  std::uint32_t forwarded_interrupts_{};
  std::array<Sport, Sport::port_count> sport_;
  std::vector<blackfin::Ram> ram_;
  std::ostream *trace_;
  std::ostream *sport_out_;
  std::ostream *midi_out_;
  MidiOutput midi_output_;
  SportOutput sport_output_;
  blackfin::Core *core_{};
  // The application selects EBIU_SDBCTL.EBSZ = 0, which addresses a 16 MiB window.
  static constexpr std::size_t sdram_size = std::size_t{16} * 1024 * 1024;
  // Most application code in SDRAM resides in the first 128 KiB. Watch
  // this prefix across transfers, including those into L1.
  static constexpr std::uint32_t code_prefix = 128 * 1024;
  blackfin::MappedWriteRange watched_{.end = code_prefix};
  blackfin::MappedWriteRange instruction_window_{};
  blackfin::MappedRange dma_sdram_{};
  blackfin::MappedRange dma_sram_{};
  blackfin::MappedRange deferred_code_write_{};
  std::optional<std::uint64_t> dma_first_beat_;
  // A wrap disables version reuse for the lifetime of this board.
  std::uint64_t instruction_bank_version_{1};
  std::uint64_t sdram_version_{1};
  std::optional<std::uint64_t> next_peripheral_;
  std::optional<std::uint64_t> next_non_mdma_;
  // Device access and service invalidate the deadline before modifying their state.
  bool peripheral_deadline_dirty_{true};
  bool exact_code_dma_{};
  bool pll_pending_{};
  bool instruction_write_{};
};

}
