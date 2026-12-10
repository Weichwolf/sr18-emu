// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <algorithm>
#include <cstdint>

namespace sr18 {

struct PeripheralClock {
  std::uint64_t cycles;
  std::uint32_t pll_divider;

  [[nodiscard]] std::uint64_t system_cycles(std::uint64_t core_ticks) const noexcept {
    return core_ticks * core_divisor() / system_divisor();
  }

  [[nodiscard]] std::uint64_t core_cycles(std::uint64_t system_cycles) const noexcept {
    return ((system_cycles * system_divisor()) + core_divisor() - 1U) / core_divisor();
  }

private:
  [[nodiscard]] unsigned system_divisor() const noexcept {
    return std::max(1U, pll_divider & 0x0fU);
  }

  [[nodiscard]] unsigned core_divisor() const noexcept { return 1U << ((pll_divider >> 4U) & 3U); }
};

}
