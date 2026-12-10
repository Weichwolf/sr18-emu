// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "peripheral_clock.hpp"
#include "serial_flash.hpp"

#include <cstdint>
#include <optional>
#include <span>

namespace sr18 {

class Spi {
public:
  explicit Spi(std::span<const std::byte> flash_image = {});
  [[nodiscard]] static bool contains(std::uint32_t address) noexcept;
  [[nodiscard]] std::uint16_t read(std::uint32_t address, PeripheralClock clock) noexcept;
  void write(std::uint32_t address, PeripheralClock clock, std::uint16_t value) noexcept;
  [[nodiscard]] std::span<const std::byte> flash_image(PeripheralClock clock) noexcept;

private:
  void begin_word(PeripheralClock clock) noexcept;
  void advance(PeripheralClock clock) noexcept;
  void select_flash(PeripheralClock clock) noexcept;

  SerialFlash flash_;
  std::uint16_t control_{};
  static constexpr std::uint16_t reset_flags = 0xff00;
  std::uint16_t flags_{reset_flags};
  std::uint16_t transmit_{};
  std::uint16_t active_transmit_{};
  std::uint16_t receive_{};
  std::uint16_t baud_{};
  std::uint32_t status_{1};
  std::optional<std::uint64_t> complete_at_;
  bool read_queued_{};
};

}
