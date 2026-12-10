// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstdint>
#include <optional>

namespace sr18 {

class Spi {
public:
  struct Clock {
    std::uint64_t cycles;
    std::uint32_t pll_divider;
  };

  [[nodiscard]] static bool contains(std::uint32_t address) noexcept;
  [[nodiscard]] std::uint16_t read(std::uint32_t address, Clock clock) noexcept;
  void write(std::uint32_t address, Clock clock, std::uint16_t value) noexcept;

private:
  void begin_word(Clock clock) noexcept;
  void advance(Clock clock) noexcept;

  std::uint16_t control_{};
  static constexpr std::uint16_t reset_flags = 0xff00;
  std::uint16_t flags_{reset_flags};
  std::uint16_t transmit_{};
  std::uint16_t baud_{};
  std::uint32_t status_{1};
  std::optional<std::uint64_t> complete_at_;
};

}
