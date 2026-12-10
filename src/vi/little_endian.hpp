// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstddef>
#include <cstdint>
#include <span>

namespace sr18 {

inline std::uint32_t read_little(std::span<const std::byte> buffer) noexcept {
  constexpr unsigned bits_per_byte = 8;
  std::uint32_t value{};
  unsigned shift{};
  for (const auto byte : buffer) {
    value |= std::to_integer<std::uint32_t>(byte) << shift;
    shift += bits_per_byte;
  }
  return value;
}

}
