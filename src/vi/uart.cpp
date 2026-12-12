// SPDX-License-Identifier: GPL-3.0-only
#include "uart.hpp"

#include "midi.hpp"
#include "peripheral_clock.hpp"

#include <cstdint>
#include <optional>

namespace sr18 {
namespace {

constexpr auto data = 0xffc00400U;
constexpr auto interrupt_enable = 0xffc00404U;
constexpr auto interrupt_identification = 0xffc00408U;
constexpr auto line_control = 0xffc0040cU;
constexpr auto modem_control = 0xffc00410U;
constexpr auto line_status = 0xffc00414U;
constexpr auto scratch = 0xffc0041cU;
constexpr auto global_control = 0xffc00424U;
constexpr auto divisor_access = 0x80U;
constexpr auto clock_enable = 0x01U;
constexpr auto loopback = 0x10U;
constexpr auto word_length = 0x03U;
constexpr auto extra_stop = 0x04U;
constexpr auto parity_enable = 0x08U;
constexpr auto receive_available = 0x01U;
constexpr auto transmit_empty = 0x02U;
constexpr auto receive_error = 0x04U;
constexpr auto overrun_error = 0x02U;
constexpr auto holding_empty = 0x20U;
constexpr auto transmitter_empty = 0x40U;
constexpr auto no_interrupt = 0x01U;
constexpr auto transmit_pending = 0x02U;
constexpr auto receive_pending = 0x04U;
constexpr auto error_pending = 0x06U;
constexpr auto error_source = 1U << 6U;
constexpr auto receive_source = 1U << 14U;
constexpr auto transmit_source = 1U << 15U;
constexpr auto word_length_minimum = 5U;
constexpr auto uart_prescale = 16U;
constexpr auto start_and_stop_bits = 2U;
constexpr auto max_divisor = 65536U;

}

bool Uart::contains(std::uint32_t address) noexcept {
  switch (address) {
    case data:
    case interrupt_enable:
    case interrupt_identification:
    case line_control:
    case modem_control:
    case line_status:
    case scratch:
    case global_control: return true;
    default: return false;
  }
}

bool Uart::enabled() const noexcept {
  return (global_control_ & clock_enable) != 0;
}

unsigned Uart::data_bits() const noexcept {
  return word_length_minimum + (line_control_ & word_length);
}

std::uint64_t Uart::frame_cycles(PeripheralClock clock) const noexcept {
  auto divisor = (static_cast<unsigned>(divisor_high_) << 8U) | divisor_low_;
  if (divisor == 0) { divisor = max_divisor; }
  const auto bits =
      start_and_stop_bits + data_bits() + ((line_control_ & parity_enable) != 0 ? 1U : 0U);
  auto ticks = bits * divisor * uart_prescale;
  if ((line_control_ & extra_stop) != 0) {
    ticks += divisor * (data_bits() == word_length_minimum ? uart_prescale / 2U : uart_prescale);
  }
  return clock.core_cycles(ticks);
}

void Uart::schedule_shift(PeripheralClock clock) noexcept {
  if (enabled() && holding_ && !next_event_) { next_event_ = clock.cycles + clock.core_cycles(1); }
}

std::uint32_t Uart::interrupts() const noexcept {
  if (!enabled()) { return 0; }
  return (((interrupt_enable_ & receive_error) != 0 && overrun_) ? error_source : 0U) |
         (((interrupt_enable_ & receive_available) != 0 && data_ready_) ? receive_source : 0U) |
         (((interrupt_enable_ & transmit_empty) != 0 && transmit_request_) ? transmit_source : 0U);
}

std::uint8_t Uart::read(std::uint32_t address) noexcept {
  switch (address) {
    case data:
      if ((line_control_ & divisor_access) != 0) { return divisor_low_; }
      data_ready_ = false;
      return receive_buffer_;
    case interrupt_enable:
      return (line_control_ & divisor_access) != 0 ? divisor_high_ : interrupt_enable_;
    case interrupt_identification: {
      const auto pending = interrupts();
      if ((pending & error_source) != 0) { return error_pending; }
      if ((pending & receive_source) != 0) { return receive_pending; }
      if ((pending & transmit_source) == 0) { return no_interrupt; }
      transmit_request_ = false;
      return transmit_pending;
    }
    case line_control: return line_control_;
    case modem_control: return modem_control_;
    case line_status: {
      const auto status = (data_ready_ ? receive_available : 0U) | (overrun_ ? overrun_error : 0U) |
                          (!holding_ ? holding_empty : 0U) |
                          (!holding_ && !shift_ ? transmitter_empty : 0U);
      overrun_ = false;
      return static_cast<std::uint8_t>(status);
    }
    case scratch: return scratch_;
    case global_control: return global_control_;
    default: return 0;
  }
}

bool Uart::write(std::uint32_t address, PeripheralClock clock, std::uint8_t value) noexcept {
  switch (address) {
    case data:
      if ((line_control_ & divisor_access) != 0) {
        divisor_low_ = value;
      } else {
        holding_ = value;
        transmit_request_ = false;
        schedule_shift(clock);
      }
      return true;
    case interrupt_enable:
      if ((line_control_ & divisor_access) != 0) {
        divisor_high_ = value;
      } else {
        if ((interrupt_enable_ & transmit_empty) == 0 && (value & transmit_empty) != 0 &&
            !holding_) {
          transmit_request_ = true;
        }
        interrupt_enable_ = value & (receive_available | transmit_empty | receive_error);
      }
      return true;
    case line_control: line_control_ = value; return true;
    case modem_control: modem_control_ = value & loopback; return true;
    case scratch: scratch_ = value; return true;
    case global_control:
      global_control_ = value;
      if (!enabled() && next_event_) {
        paused_cycles_ = *next_event_ - clock.cycles;
        next_event_.reset();
      } else if (enabled() && paused_cycles_ != 0) {
        next_event_ = clock.cycles + paused_cycles_;
        paused_cycles_ = 0;
      }
      schedule_shift(clock);
      return true;
    default: return false;
  }
}

void Uart::receive(std::uint8_t value) noexcept {
  if (!enabled() || (modem_control_ & loopback) != 0) {
    ++dropped_;
    return;
  }
  if (data_ready_) { ++dropped_; }
  overrun_ |= data_ready_;
  receive_buffer_ = static_cast<std::uint8_t>(value & ((1U << data_bits()) - 1U));
  data_ready_ = true;
}

std::optional<std::uint64_t> Uart::deadline() const noexcept {
  return next_event_;
}

std::optional<MidiByte> Uart::service(PeripheralClock clock) noexcept {
  if (!next_event_ || *next_event_ > clock.cycles) { return std::nullopt; }
  clock.cycles = *next_event_;
  std::optional<MidiByte> completed;
  if (shift_) {
    if ((modem_control_ & loopback) != 0) {
      overrun_ |= data_ready_;
      receive_buffer_ = *shift_;
      data_ready_ = true;
    } else {
      completed = MidiByte{.cycle = clock.cycles, .value = *shift_};
    }
  }
  shift_.reset();
  next_event_.reset();
  if (holding_) {
    shift_ = static_cast<std::uint8_t>(*holding_ & ((1U << data_bits()) - 1U));
    holding_.reset();
    transmit_request_ = true;
    next_event_ = clock.cycles + frame_cycles(clock);
  }
  return completed;
}

}
