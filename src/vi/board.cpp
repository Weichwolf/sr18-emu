// SPDX-License-Identifier: GPL-3.0-only
#include "board.hpp"

#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <format>
#include <ostream>
#include <span>
#include <vector>

namespace sr18 {
namespace {

using blackfin::MemoryWidth;

constexpr std::uint32_t pll_control = 0xffc00000;
constexpr std::uint32_t pll_divider = 0xffc00004;
constexpr std::uint32_t sic_wakeup = 0xffc00124;
constexpr std::uint32_t pll_wakeup_enable = 1U;
constexpr std::uint32_t pll_ctl_reset = 0x1400;
constexpr std::uint32_t pll_div_reset = 0x0005;
constexpr std::uint32_t pll_clock_selection = 0x7e01;
constexpr std::uint32_t sic_wakeup_reset = 0xffffffff;
constexpr std::uint32_t spi_control = 0xffc00500;
constexpr std::uint32_t dma5_configuration = 0xffc00d48;
constexpr std::uint32_t data_test_command = 0xffe00300;
constexpr std::uint32_t instruction_test_command = 0xffe01300;
constexpr std::uint32_t ebiu_amgctl = 0xffc00a00;
constexpr std::uint32_t ebiu_ambctl0 = 0xffc00a04;
constexpr std::uint32_t ebiu_ambctl1 = 0xffc00a08;
constexpr std::uint32_t ebiu_sdgctl = 0xffc00a10;
constexpr std::uint32_t ebiu_sdbctl = 0xffc00a14;
constexpr std::uint32_t ebiu_sdrrc = 0xffc00a18;

constexpr std::uint32_t data_sram = 0xff804000;
constexpr std::uint32_t instruction_bank_b = 0xffa10000;
constexpr std::uint32_t scratchpad = 0xffb00000;
// The application selects EBIU_SDBCTL.EBSZ = 0, which addresses a 16 MiB window.
constexpr std::size_t sdram_size = std::size_t{16} * 1024 * 1024;
constexpr std::size_t l1_bank_size = std::size_t{16} * 1024;
constexpr std::size_t scratchpad_size = std::size_t{4} * 1024;
constexpr unsigned bits_per_byte = 8;

}

Board::Board(std::ostream *trace)
    : memory_{Region{.base = 0,
                     .code = true,
                     .data = true,
                     .bytes = std::vector<std::byte>(sdram_size)},
              Region{.base = data_sram,
                     .code = false,
                     .data = true,
                     .bytes = std::vector<std::byte>(l1_bank_size)},
              Region{.base = application_entry,
                     .code = true,
                     .data = false,
                     .bytes = std::vector<std::byte>(l1_bank_size)},
              Region{.base = instruction_bank_b,
                     .code = true,
                     .data = false,
                     .bytes = std::vector<std::byte>(l1_bank_size)},
              Region{.base = scratchpad,
                     .code = false,
                     .data = true,
                     .bytes = std::vector<std::byte>(scratchpad_size)}},
      registers_{
          Register{.address = pll_control, .width = MemoryWidth::halfword, .value = pll_ctl_reset},
          Register{.address = pll_divider, .width = MemoryWidth::halfword, .value = pll_div_reset},
          Register{.address = sic_wakeup, .width = MemoryWidth::word, .value = sic_wakeup_reset},
          Register{.address = spi_control, .width = MemoryWidth::halfword},
          Register{.address = dma5_configuration, .width = MemoryWidth::halfword},
          Register{.address = data_test_command, .width = MemoryWidth::word},
          Register{.address = instruction_test_command, .width = MemoryWidth::word},
          Register{.address = ebiu_amgctl, .width = MemoryWidth::halfword},
          Register{.address = ebiu_ambctl0, .width = MemoryWidth::word},
          Register{.address = ebiu_ambctl1, .width = MemoryWidth::word},
          Register{.address = ebiu_sdgctl, .width = MemoryWidth::word},
          Register{.address = ebiu_sdbctl, .width = MemoryWidth::halfword},
          Register{.address = ebiu_sdrrc, .width = MemoryWidth::halfword}},
      trace_(trace) {
  ram_.reserve(memory_.size());
  for (auto &region : memory_) {
    if (region.data) { ram_.push_back({.first = region.base, .bytes = region.bytes}); }
  }
}

std::uint32_t read_little(std::span<const std::byte> buffer) {
  std::uint32_t value{};
  unsigned shift{};
  for (const auto byte : buffer) {
    value |= std::to_integer<std::uint32_t>(byte) << shift;
    shift += bits_per_byte;
  }
  return value;
}

std::span<std::byte> Board::memory(AccessRange range, bool loader) {
  for (auto &region : memory_) {
    const auto offset = static_cast<std::size_t>(range.address - region.base);
    if ((loader || region.data) && offset < region.bytes.size() &&
        range.size <= region.bytes.size() - offset) {
      return std::span(region.bytes).subspan(offset, range.size);
    }
  }
  return {};
}

std::span<std::byte> Board::loader_memory(std::uint32_t address, std::size_t size) {
  return memory({.address = address, .size = size}, true);
}

std::span<const std::byte> Board::instructions(std::uint32_t address) const {
  for (const auto &region : memory_) {
    const auto offset = static_cast<std::size_t>(address - region.base);
    if (region.code && offset < region.bytes.size()) {
      return std::span(region.bytes).subspan(offset);
    }
  }
  return {};
}

Board::Register *Board::find_register(std::uint32_t address, MemoryWidth width) {
  for (auto &reg : registers_) {
    if (reg.address == address && reg.width == width) { return &reg; }
  }
  return nullptr;
}

void Board::trace_access(char direction,
                         MemoryWidth width,
                         std::uint32_t address,
                         std::uint32_t value) {
  if (trace_ != nullptr) {
    *trace_ << std::format(
        "{} {} {:x} {:x}\n", direction, static_cast<unsigned>(width), address, value);
  }
}

bool Board::read(MemoryWidth width, std::uint32_t address, std::uint32_t &value) {
  if (auto bytes = memory({.address = address, .size = static_cast<std::size_t>(width)}, false);
      !bytes.empty()) {
    value = read_little(bytes);
  } else if (const auto *reg = find_register(address, width)) {
    value = reg->value;
  } else {
    return false;
  }
  trace_access('R', width, address, value);
  return true;
}

bool Board::write(MemoryWidth width, std::uint32_t address, std::uint32_t value) {
  if (auto bytes = memory({.address = address, .size = static_cast<std::size_t>(width)}, false);
      !bytes.empty()) {
    auto remaining = value;
    for (auto &byte : bytes) {
      byte = static_cast<std::byte>(remaining);
      remaining >>= bits_per_byte;
    }
  } else if (auto *reg = find_register(address, width)) {
    if (address == pll_control && ((reg->value ^ value) & pll_clock_selection) != 0) {
      pll_pending_ = true;
    }
    reg->value = value;
  } else {
    return false;
  }
  trace_access('W', width, address, value);
  return true;
}

bool Board::synchronize(blackfin::Synchronization kind) {
  if (trace_ != nullptr) {
    *trace_ << (kind == blackfin::Synchronization::core ? "CSYNC\n" : "SSYNC\n");
  }
  return true;
}

blackfin::Memory Board::memory_binding() const {
  return trace_ == nullptr ? blackfin::Memory::mapped(ram_) : blackfin::Memory::external();
}

blackfin::Io Board::io() noexcept {
  return {.owner = this,
          .read =
              [](void *owner, auto address, auto width, auto &value) noexcept {
                return static_cast<Board *>(owner)->read(width, address, value);
              },
          .write =
              [](void *owner, auto address, auto width, auto value) noexcept {
                return static_cast<Board *>(owner)->write(width, address, value);
              },
          .synchronize =
              [](void *owner, auto kind) noexcept {
                return static_cast<Board *>(owner)->synchronize(kind);
              }};
}

bool Board::wake_from_idle() {
  if (!pll_pending_ ||
      (find_register(sic_wakeup, MemoryWidth::word)->value & pll_wakeup_enable) == 0) {
    return false;
  }
  pll_pending_ = false;
  if (trace_ != nullptr) { *trace_ << "WAKE PLL\n"; }
  return true;
}

}
