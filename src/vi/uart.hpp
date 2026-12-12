// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "midi.hpp"
#include "peripheral_clock.hpp"

#include <cstdint>
#include <optional>

namespace sr18 {

class Uart {
public:
  [[nodiscard]] static bool contains(std::uint32_t address) noexcept;
  [[nodiscard]] std::uint8_t read(std::uint32_t address) noexcept;
  [[nodiscard]] bool
  write(std::uint32_t address, PeripheralClock clock, std::uint8_t value) noexcept;

  [[nodiscard]] std::uint64_t dropped_bytes() const noexcept { return dropped_; }

  void receive(std::uint8_t value) noexcept;
  [[nodiscard]] std::optional<std::uint64_t> deadline() const noexcept;
  [[nodiscard]] std::optional<MidiByte> service(PeripheralClock clock) noexcept;
  [[nodiscard]] std::uint32_t interrupts() const noexcept;

private:
  [[nodiscard]] bool enabled() const noexcept;
  [[nodiscard]] unsigned data_bits() const noexcept;
  [[nodiscard]] std::uint64_t frame_cycles(PeripheralClock clock) const noexcept;
  void schedule_shift(PeripheralClock clock) noexcept;

  std::uint8_t divisor_low_{1};
  std::uint8_t divisor_high_{};
  std::uint8_t interrupt_enable_{};
  std::uint8_t line_control_{};
  std::uint8_t modem_control_{};
  std::uint8_t scratch_{};
  std::uint8_t global_control_{};
  std::uint8_t receive_buffer_{};
  std::uint64_t dropped_{};
  bool data_ready_{};
  bool overrun_{};
  bool transmit_request_{true};
  std::optional<std::uint8_t> holding_;
  std::optional<std::uint8_t> shift_;
  std::optional<std::uint64_t> next_event_;
  std::uint64_t paused_cycles_{};
};

}
