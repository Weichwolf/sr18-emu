// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "vi/boot.hpp"

#include <cstddef>
#include <cstdint>
#include <expected>
#include <span>
#include <string>

namespace sr18::host::aot {
class Cache;
}

namespace sr18::host::jack {

struct RunStats {
  std::uint32_t first_frame{};
  std::uint64_t periods{};
  std::uint64_t xruns{};
  std::uint64_t missing_audio_periods{};
  std::uint64_t midi_events{};
  std::uint64_t dropped_midi_events{};
  std::uint64_t preparation_periods{};
  std::uint64_t over_budget_periods{};
  std::uint64_t max_render_us{};
};

std::expected<RunStats, std::string>
run(std::span<const std::byte> loader, BootOptions options, aot::Cache *cache);

}
