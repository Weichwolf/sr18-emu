// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "peripheral_clock.hpp"
#include "serial_flash.hpp"

#include <cstdint>
#include <limits>
#include <span>

namespace sr18 {

class Spi {
public:
  static constexpr auto status_address = 0xffc00508U;

  explicit Spi(std::span<const std::byte> flash_image = {});

  [[nodiscard]] static constexpr bool contains(std::uint32_t address) noexcept {
    return address >= control && address <= shadow && (address - control) % register_stride == 0;
  }

  [[nodiscard]] std::uint16_t read(std::uint32_t address, PeripheralClock clock) noexcept {
    if (address != status_address) { return read_register(address, clock); }
    if (clock.cycles >= complete_at_) { advance(clock); }
    return static_cast<std::uint16_t>(status_);
  }

  [[nodiscard]] const std::uint32_t &status_value() const noexcept { return status_; }

  [[nodiscard]] const std::uint64_t &status_deadline() const noexcept { return complete_at_; }

  void write(std::uint32_t address, PeripheralClock clock, std::uint16_t value) noexcept;
  [[nodiscard]] std::span<const std::byte> flash_image(PeripheralClock clock) noexcept;

private:
  static constexpr auto control = 0xffc00500U;
  static constexpr auto shadow = 0xffc00518U;
  static constexpr auto register_stride = 4U;

  [[nodiscard]] std::uint16_t read_register(std::uint32_t address, PeripheralClock clock) noexcept;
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
  static constexpr auto inactive = std::numeric_limits<std::uint64_t>::max();
  std::uint64_t complete_at_{inactive};
  bool transfer_active_{};
  bool read_queued_{};
};

}
