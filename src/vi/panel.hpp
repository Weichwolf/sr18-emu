// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstddef>
#include <cstdint>

namespace sr18 {

inline constexpr std::size_t panel_rows = 6;
inline constexpr std::size_t panel_columns = 8;

struct PanelContact {
  std::uint64_t cycle;
  std::uint8_t row;
  std::uint8_t column;
  bool closed;
};

}
