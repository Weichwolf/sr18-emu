// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <algorithm>
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>

namespace sr18::host::jack {

struct RenderStats {
  std::uint64_t periods{};
  std::uint64_t late_starts{};
  std::uint64_t max_backlog{};
  std::uint64_t over_budget{};
  std::uint64_t max_us{};
  std::size_t p99_us{};
};

// Only the rendering thread touches the histogram. A period already requested
// beyond the current one means the callback has passed this block's play time.
class RenderTiming {
public:
  static constexpr std::size_t overflow_us = 16'384;

  void record(std::uint64_t backlog,
              std::chrono::steady_clock::duration elapsed,
              std::chrono::duration<double> budget) noexcept {
    ++stats_.periods;
    if (backlog != 0) { ++stats_.late_starts; }
    stats_.max_backlog = std::max(stats_.max_backlog, backlog);
    if (elapsed > budget) { ++stats_.over_budget; }
    const auto us = static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::microseconds>(elapsed).count());
    stats_.max_us = std::max(stats_.max_us, us);
    ++counts_[std::min<std::uint64_t>(us, overflow_us)];
  }

  [[nodiscard]] RenderStats summary() const noexcept {
    auto result = stats_;
    // Nearest rank, expressed without multiplying the sample count by 99.
    constexpr std::uint64_t percent = 100;
    auto rank = result.periods - (result.periods / percent);
    while (rank > counts_[result.p99_us]) {
      rank -= counts_[result.p99_us];
      ++result.p99_us;
    }
    return result;
  }

private:
  RenderStats stats_;
  std::array<std::uint64_t, overflow_us + 1> counts_{};
};

}
