// SPDX-License-Identifier: GPL-3.0-only
#include "spi.hpp"

#include "peripheral_clock.hpp"

#include <cstddef>
#include <cstdint>
#include <span>

namespace sr18 {
namespace {

constexpr auto flags = 0xffc00504U;
constexpr auto transmit = 0xffc0050cU;
constexpr auto receive = 0xffc00510U;
constexpr auto baud = 0xffc00514U;

constexpr auto finished = 1U;
constexpr auto transmit_full = 1U << 3U;
constexpr auto receive_overrun = 1U << 4U;
constexpr auto receive_full = 1U << 5U;
constexpr auto sticky_errors = 0x56U;
constexpr auto enabled = 1U << 14U;
constexpr auto master = 1U << 12U;
constexpr auto software_select = 1U << 10U;
constexpr auto wide_word = 1U << 8U;
constexpr auto enabled_master = enabled | master;
constexpr auto flash_select_enable = 1U << 2U;
constexpr auto flash_select_level = 1U << 10U;
constexpr auto mode_mask = 3U;
constexpr auto start_on_read = 0U;
constexpr auto start_on_write = 1U;
constexpr auto send_zero = 1U << 2U;
constexpr auto overwrite_receive = 1U << 3U;

}

Spi::Spi(std::span<const std::byte> flash_image) : flash_(flash_image) {}

std::span<const std::byte> Spi::flash_image(PeripheralClock clock) noexcept {
  advance(clock);
  return flash_.image(clock.cycles);
}

void Spi::begin_word(PeripheralClock clock) noexcept {
  if (transfer_active_ || (control_ & enabled_master) != enabled_master || baud_ < 2) { return; }
  const auto bits = (control_ & wide_word) != 0 ? 16U : 8U;
  complete_at_ = clock.cycles + clock.core_cycles(2ULL * baud_ * bits);
  transfer_active_ = true;
  active_transmit_ = (status_ & transmit_full) != 0 || (control_ & send_zero) == 0 ? transmit_ : 0;
  status_ &= ~(finished | transmit_full);
}

void Spi::select_flash(PeripheralClock clock) noexcept {
  constexpr auto manual_select = enabled_master | software_select;
  const bool selected =
      (control_ & manual_select) == manual_select &&
      (flags_ & (flash_select_enable | flash_select_level)) == flash_select_enable;
  flash_.select(selected, clock.cycles);
}

void Spi::advance(PeripheralClock clock) noexcept {
  while (transfer_active_ && clock.cycles >= complete_at_) {
    const auto completion = complete_at_;
    complete_at_ = inactive;
    transfer_active_ = false;
    std::uint16_t shifted_in{};
    if ((control_ & wide_word) != 0) {
      const auto high = flash_.exchange(static_cast<std::byte>(active_transmit_ >> 8U), completion);
      shifted_in = static_cast<std::uint16_t>(static_cast<unsigned>(high) << 8U);
    }
    shifted_in |= flash_.exchange(static_cast<std::byte>(active_transmit_), completion);
    if ((status_ & receive_full) == 0 || (control_ & overwrite_receive) != 0) {
      receive_ = shifted_in;
    }
    if ((status_ & receive_full) != 0) { status_ |= receive_overrun; }
    status_ |= finished | receive_full;
    const auto mode = control_ & mode_mask;
    const bool queued = mode == start_on_read
                            ? read_queued_
                            : mode == start_on_write && (status_ & transmit_full) != 0;
    read_queued_ = false;
    if (queued) { begin_word({.cycles = completion, .pll_divider = clock.pll_divider}); }
  }
}

std::uint16_t Spi::read_register(std::uint32_t address, PeripheralClock clock) noexcept {
  advance(clock);
  switch (address) {
    case control: return control_;
    case flags: return flags_;
    case transmit: return transmit_;
    case baud: return baud_;
    case receive:
      status_ &= ~receive_full;
      if ((control_ & mode_mask) == start_on_read) {
        if (transfer_active_) {
          read_queued_ = true;
        } else {
          begin_word(clock);
        }
      }
      return receive_;
    case shadow: return receive_;
    default: return 0;
  }
}

void Spi::write(std::uint32_t address, PeripheralClock clock, std::uint16_t value) noexcept {
  advance(clock);
  switch (address) {
    case control:
      if ((value & mode_mask) != (control_ & mode_mask)) { read_queued_ = false; }
      control_ = value;
      if ((control_ & enabled_master) != enabled_master) {
        complete_at_ = inactive;
        transfer_active_ = false;
        read_queued_ = false;
        status_ |= finished;
      }
      select_flash(clock);
      break;
    case flags:
      flags_ = value;
      select_flash(clock);
      break;
    case status_address: status_ &= ~(value & sticky_errors); break;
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
