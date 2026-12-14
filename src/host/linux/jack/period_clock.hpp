// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#include <optional>
#include <thread>

namespace sr18::host::jack {

class PlaybackClock {
public:
  struct Period {
    std::uint64_t start;
    bool first;
    bool discontinuity;
    bool repeated;
  };

  [[nodiscard]] Period observe(std::uint32_t frame, std::uint32_t frames) noexcept {
    if (!previous_) {
      previous_ = frame;
      return {.start = start_, .first = true, .discontinuity = false, .repeated = false};
    }
    const auto delta = frame - *previous_;
    previous_ = frame;
    if (delta == 0) {
      return {.start = start_, .first = false, .discontinuity = true, .repeated = true};
    }
    // Preserve aligned forward skips and keep an unexpected clock reset on whole periods.
    constexpr auto half_range = std::uint32_t{1} << 31;
    const bool aligned = delta >= frames && delta < half_range && delta % frames == 0;
    start_ += aligned ? delta : frames;
    return {.start = start_, .first = false, .discontinuity = delta != frames, .repeated = false};
  }

private:
  std::optional<std::uint32_t> previous_;
  std::uint64_t start_{};
};

// One callback publishes completed MIDI input periods to one renderer.
// Only the renderer waits. The callback publishes without entering the kernel.
class PeriodClock {
public:
  [[nodiscard]] std::uint64_t frames() const noexcept {
    return frames_.load(std::memory_order_acquire);
  }

  void publish(std::uint64_t frames, std::uint64_t wire_free_cycle) noexcept {
    wire_free_cycle_.store(wire_free_cycle, std::memory_order_release);
    frames_.store(frames, std::memory_order_release);
  }

  [[nodiscard]] bool wire_reserved_through(std::uint64_t cycle) const noexcept {
    return cycle < wire_free_cycle_.load(std::memory_order_acquire);
  }

  void wait(std::uint64_t observed, std::chrono::nanoseconds period) const noexcept {
    constexpr auto poll_interval = std::chrono::microseconds(12);
    if (frames() == observed) {
      std::this_thread::sleep_for(period < poll_interval ? period : poll_interval);
    }
  }

private:
  static_assert(std::atomic<std::uint64_t>::is_always_lock_free);
  std::atomic<std::uint64_t> frames_;
  std::atomic<std::uint64_t> wire_free_cycle_;
};

}
