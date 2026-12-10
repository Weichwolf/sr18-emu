// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstdint>

namespace sr18 {

struct MidiByte {
  // Nominal core cycle at the end of the serial frame.
  std::uint64_t cycle;
  std::uint8_t value;
};

}
