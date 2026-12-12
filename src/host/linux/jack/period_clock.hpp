// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#ifdef __linux__
#include <ctime>
#include <linux/futex.h>
#include <sys/syscall.h>
#include <unistd.h>
#else
#include <thread>
#endif

namespace sr18::host::jack {

// One callback publishes completed MIDI input periods to one renderer.
// Only the renderer waits. The frame count remains authoritative after
// a timeout, an interrupted syscall or multiple publications.
class PeriodClock {
public:
  [[nodiscard]] std::uint64_t frames() const noexcept {
    return frames_.load(std::memory_order_acquire);
  }

  void publish(std::uint64_t frames) noexcept {
    frames_.store(frames, std::memory_order_release);
#ifdef __linux__
    if (std::atomic_ref(waiting_).exchange(0, std::memory_order_acq_rel) != 0) {
      static_cast<void>(::syscall(SYS_futex, &waiting_, FUTEX_WAKE_PRIVATE, 1));
    }
#endif
  }

  void wait(std::uint64_t observed, std::chrono::nanoseconds period) noexcept {
#ifdef __linux__
    // Acquire a publication that raced with arming, then recheck its frame
    // count. A later publisher clears the futex word before waking us, so
    // a wake between the recheck and the syscall cannot be lost.
    const std::atomic_ref waiting(waiting_);
    waiting.exchange(1, std::memory_order_acq_rel);
    if (frames() == observed) {
      const timespec timeout{.tv_sec = 0, .tv_nsec = static_cast<long>(period.count())};
      static_cast<void>(::syscall(SYS_futex, &waiting_, FUTEX_WAIT_PRIVATE, 1, &timeout));
    }
    waiting.exchange(0, std::memory_order_acq_rel);
#else
    constexpr auto poll_interval = std::chrono::microseconds(50);
    if (frames() == observed) {
      std::this_thread::sleep_for(period < poll_interval ? period : poll_interval);
    }
#endif
  }

private:
  std::atomic<std::uint64_t> frames_;
#ifdef __linux__
  static_assert(std::atomic_ref<std::uint32_t>::is_always_lock_free);
  alignas(std::atomic_ref<std::uint32_t>::required_alignment) std::uint32_t waiting_{};
#endif
};

}
