// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <algorithm>
#include <cstdint>
#include <span>

namespace sr18::host::jack {

enum class MidiTiming : std::uint8_t { din, packets };

class MidiClock {
public:
  static constexpr std::uint64_t serial = 400'000'000ULL * 10 / 31'250;
  static constexpr std::uint64_t packet = serial / 4;

  struct Schedule {
    std::uint64_t first;
    std::uint64_t spacing;
  };

  [[nodiscard]] Schedule schedule(std::uint64_t timestamp,
                                  std::span<const std::uint8_t> message,
                                  MidiTiming timing) noexcept {
    const auto start = std::max(timestamp, next_);
    // Retain the wire budget between messages, including simultaneous chords.
    next_ = start + message.size() * serial;
    return {.first = start,
            .spacing = timing == MidiTiming::packets && channel_message(message) ? packet : serial};
  }

  [[nodiscard]] std::uint64_t wire_free_cycle() const noexcept { return next_; }

private:
  static bool channel_message(std::span<const std::uint8_t> bytes) noexcept {
    constexpr auto status = 0x80U;
    constexpr auto system = 0xf0U;
    constexpr auto program = 0xc0U;
    constexpr auto pressure = 0xd0U;
    constexpr auto kind_mask = 0xf0U;
    if (bytes.empty() || bytes.front() < status || bytes.front() >= system) { return false; }
    const auto kind = bytes.front() & kind_mask;
    const auto size = kind == program || kind == pressure ? 2U : 3U;
    return bytes.size() == size &&
           std::ranges::all_of(bytes.subspan(1), [](auto value) { return value < status; });
  }

  std::uint64_t next_{};
};

}
