// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#include <thread>

namespace sr18::host::jack {

// One callback publishes completed MIDI input periods to one renderer.
// Only the renderer waits. The callback publishes without entering the kernel.
class PeriodClock {
public:
  [[nodiscard]] std::uint64_t frames() const noexcept {
    return frames_.load(std::memory_order_acquire);
  }

  void publish(std::uint64_t frames) noexcept { frames_.store(frames, std::memory_order_release); }

  void wait(std::uint64_t observed, std::chrono::nanoseconds period) const noexcept {
    constexpr auto poll_interval = std::chrono::microseconds(12);
    if (frames() == observed) {
      std::this_thread::sleep_for(period < poll_interval ? period : poll_interval);
    }
  }

private:
  static_assert(std::atomic<std::uint64_t>::is_always_lock_free);
  std::atomic<std::uint64_t> frames_;
};

}
