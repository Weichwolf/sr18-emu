// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace sr18::host::jack {

template <std::size_t Capacity> class MidiPeriod {
public:
  enum class Event : std::uint8_t { fresh, repeated, unknown };

  void begin(bool repeated) noexcept {
    repeated_ = repeated;
    first_unseen_ = 0;
    if (repeated) {
      for (auto &event : std::span(events_).first(count_)) { event.seen = false; }
    } else {
      used_ = 0;
      count_ = 0;
      complete_ = true;
    }
  }

  [[nodiscard]] Event classify(std::uint32_t offset, std::span<const std::uint8_t> bytes) noexcept {
    if (!repeated_) { return Event::fresh; }
    // An unchanged input buffer matches in order, even for a large event batch.
    while (first_unseen_ < count_ && events_[first_unseen_].seen) { ++first_unseen_; }
    for (auto &event : std::span(events_).first(count_).subspan(first_unseen_)) {
      if (!event.seen && event.offset == offset &&
          std::ranges::equal(std::span(data_).subspan(event.first, event.size), bytes)) {
        event.seen = true;
        return Event::repeated;
      }
    }
    return complete_ ? Event::fresh : Event::unknown;
  }

  void accepted(std::uint32_t offset, std::span<const std::uint8_t> bytes) noexcept {
    if (count_ == events_.size() || bytes.size() > data_.size() - used_) {
      complete_ = false;
      return;
    }
    std::ranges::copy(bytes, std::span(data_).subspan(used_).begin());
    // A fresh event in a repeated callback belongs to that callback's batch.
    events_[count_++] = {.first = used_, .size = bytes.size(), .offset = offset, .seen = true};
    used_ += bytes.size();
  }

private:
  struct Packet {
    std::size_t first;
    std::size_t size;
    std::uint32_t offset;
    bool seen;
  };

  std::array<Packet, Capacity> events_{};
  std::array<std::uint8_t, Capacity> data_{};
  std::size_t count_{};
  std::size_t used_{};
  std::size_t first_unseen_{};
  bool complete_{true};
  bool repeated_{};
};

}
