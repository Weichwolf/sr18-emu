// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "peripheral_clock.hpp"

#include <array>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace sr18 {

class Sport {
public:
  static constexpr std::size_t port_count = 2;

  [[nodiscard]] static std::optional<std::size_t> port(std::uint32_t address) noexcept;
  [[nodiscard]] std::optional<std::uint16_t>
  read(std::uint32_t address, blackfin::MemoryWidth width, PeripheralClock clock) noexcept;
  bool write(std::uint32_t address,
             blackfin::MemoryWidth width,
             PeripheralClock clock,
             std::uint32_t value) noexcept;

private:
  [[nodiscard]] std::uint16_t *configuration(std::uint32_t offset) noexcept;
  [[nodiscard]] std::size_t word_slots() const noexcept;
  [[nodiscard]] bool transmit_enabled() const noexcept;
  void load_hold() noexcept;
  void start_word(PeripheralClock clock) noexcept;
  void advance(PeripheralClock clock) noexcept;

  std::array<std::uint16_t, 8> configuration_{};
  std::array<std::uint16_t, 8> transmit_fifo_{};
  std::size_t fifo_front_{};
  std::size_t fifo_size_{};
  std::optional<std::uint32_t> held_word_;
  std::optional<std::uint64_t> shift_end_;
  std::uint16_t errors_{};
};

}
