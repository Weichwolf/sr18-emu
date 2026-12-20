// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "host/render_timing.hpp"
#include "vi/boot.hpp"

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <optional>
#include <span>
#include <string>

namespace sr18::host::aot {
class Cache;
}

namespace sr18::host::macos {

inline constexpr unsigned default_audio_frames = 48;

struct MidiRoutes {
  std::optional<std::int32_t> source;
  std::optional<std::int32_t> destination;
  std::uint8_t group{};
};

struct RunStats {
  std::uint64_t underruns{};
  std::uint64_t midi_packets{};
  std::uint64_t late_midi_packets{};
  std::uint64_t dropped_midi_packets{};
  std::uint64_t dropped_midi_bytes{};
  std::uint64_t dropped_midi_output{};
  std::uint64_t preparation_periods{};
  unsigned largest_callback{};
  unsigned clock_discontinuities{};
  RenderStats render;
};

std::expected<RunStats, std::string> run(std::span<const std::byte> loader,
                                         BootOptions options,
                                         aot::Cache *cache,
                                         unsigned frames,
                                         MidiRoutes routes,
                                         std::chrono::seconds startup_watchdog,
                                         const char *capture_path);

}
