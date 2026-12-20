// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <array>
#include <atomic>
#include <cstddef>

namespace sr18::host {

template <typename Item, std::size_t slots> class SpscQueue {
public:
  bool push(const Item &item) noexcept {
    return produce([&](Item &slot) noexcept { slot = item; });
  }

  bool pop(Item &item) noexcept {
    return consume([&](const Item &slot) noexcept {
      item = slot;
      return true;
    });
  }

  template <typename Write> bool produce(Write write_item) noexcept {
    const auto write = write_.load(std::memory_order_relaxed);
    const auto next = (write + 1) % slots;
    if (next == read_.load(std::memory_order_acquire)) { return false; }
    write_item(items_[write]);
    write_.store(next, std::memory_order_release);
    return true;
  }

  // Leave the front item queued when the reader declines to take it.
  template <typename Read> bool consume(Read read_item) noexcept {
    const auto read = read_.load(std::memory_order_relaxed);
    if (read == write_.load(std::memory_order_acquire)) { return false; }
    if (!read_item(items_[read])) { return false; }
    read_.store((read + 1) % slots, std::memory_order_release);
    return true;
  }

  // Initialize slot storage before either thread starts using the queue.
  template <typename Prepare> void prepare(Prepare prepare_item) {
    for (auto &item : items_) { prepare_item(item); }
  }

private:
  static_assert(slots >= 2);
  static_assert(std::atomic<std::size_t>::is_always_lock_free);
  std::array<Item, slots> items_{};
  std::atomic<std::size_t> write_;
  std::atomic<std::size_t> read_;
};

} // namespace sr18::host
