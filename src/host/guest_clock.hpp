// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstdint>

namespace sr18::host {

inline constexpr std::uint64_t core_rate = 400'000'000;
inline constexpr std::uint64_t boot_cycles = 2 * core_rate;

inline std::uint64_t guest_cycles(std::uint64_t frame, unsigned rate) noexcept {
  const auto whole_seconds = frame / rate;
  const auto remaining_frames = frame % rate;
  return (whole_seconds * core_rate) + (remaining_frames * core_rate / rate);
}

}
