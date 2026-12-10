// SPDX-License-Identifier: GPL-3.0-only
#include "spi.hpp"

#include <algorithm>
#include <cstdint>

namespace sr18 {
namespace {

constexpr auto control = 0xffc00500U;
constexpr auto flags = 0xffc00504U;
constexpr auto status = 0xffc00508U;
constexpr auto transmit = 0xffc0050cU;
constexpr auto receive = 0xffc00510U;
constexpr auto baud = 0xffc00514U;
constexpr auto shadow = 0xffc00518U;
constexpr auto register_stride = 4U;

constexpr auto finished = 1U;
constexpr auto transmit_full = 1U << 3U;
constexpr auto receive_overrun = 1U << 4U;
constexpr auto receive_full = 1U << 5U;
constexpr auto sticky_errors = 0x56U;
constexpr auto enabled = 1U << 14U;
constexpr auto master = 1U << 12U;
constexpr auto wide_word = 1U << 8U;
constexpr auto enabled_master = enabled | master;
constexpr auto mode_mask = 3U;
constexpr auto start_on_read = 0U;
constexpr auto start_on_write = 1U;

}

bool Spi::contains(std::uint32_t address) noexcept {
  return address >= control && address <= shadow && (address - control) % register_stride == 0;
}

void Spi::begin_word(Clock clock) noexcept {
  if (complete_at_ || (control_ & enabled_master) != enabled_master || baud_ < 2) { return; }
  const auto bits = (control_ & wide_word) != 0 ? 16U : 8U;
  const auto system_divisor = std::max(1U, clock.pll_divider & 0x0fU);
  const auto core_divisor = 1U << ((clock.pll_divider >> 4U) & 3U);
  const auto clocks = 2ULL * baud_ * bits * system_divisor;
  const auto duration = (clocks + core_divisor - 1U) / core_divisor;
  complete_at_ = clock.cycles + duration;
  status_ &= ~(finished | transmit_full);
}

void Spi::advance(Clock clock) noexcept {
  while (complete_at_ && clock.cycles >= *complete_at_) {
    const auto completion = *complete_at_;
    complete_at_.reset();
    if ((status_ & receive_full) != 0) { status_ |= receive_overrun; }
    status_ |= finished | receive_full;
    if ((control_ & mode_mask) == start_on_write && (status_ & transmit_full) != 0) {
      begin_word({.cycles = completion, .pll_divider = clock.pll_divider});
    }
  }
}

std::uint16_t Spi::read(std::uint32_t address, Clock clock) noexcept {
  advance(clock);
  switch (address) {
    case control: return control_;
    case flags: return flags_;
    case status: return static_cast<std::uint16_t>(status_);
    case transmit: return transmit_;
    case baud: return baud_;
    case receive:
      status_ &= ~receive_full;
      if ((control_ & mode_mask) == start_on_read) { begin_word(clock); }
      break;
    default: break;
  }
  // Receive data and its shadow are zero until the board supplies an SPI slave.
  return 0;
}

void Spi::write(std::uint32_t address, Clock clock, std::uint16_t value) noexcept {
  advance(clock);
  switch (address) {
    case control:
      control_ = value;
      if ((control_ & enabled_master) != enabled_master) {
        complete_at_.reset();
        status_ |= finished;
      }
      break;
    case flags: flags_ = value; break;
    case status: status_ &= ~(value & sticky_errors); break;
    case transmit:
      transmit_ = value;
      status_ |= transmit_full;
      if ((control_ & mode_mask) == start_on_write) { begin_word(clock); }
      break;
    case baud: baud_ = value; break;
    default: break;
  }
}

}
