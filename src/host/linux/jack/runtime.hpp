// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "host/midi_clock.hpp"
#include "host/render_timing.hpp"
#include "vi/boot.hpp"

#include <chrono>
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
  std::uint64_t frame_discontinuities{};
  std::uint64_t missing_audio_periods{};
  std::uint64_t midi_events{};
  std::uint64_t dropped_midi_events{};
  std::uint64_t dropped_midi_bytes{};
  std::uint64_t preparation_periods{};
  RenderStats render;
};

std::expected<RunStats, std::string> run(std::span<const std::byte> loader,
                                         BootOptions options,
                                         aot::Cache *cache,
                                         std::span<const MidiByte> rehearsal,
                                         MidiTiming midi_timing,
                                         std::chrono::seconds startup_watchdog);

}
