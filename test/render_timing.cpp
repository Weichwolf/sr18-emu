// SPDX-License-Identifier: GPL-3.0-only
#include "host/linux/jack/render_timing.hpp"

#include <chrono>
#include <cstddef>
#include <cstdlib>
#include <iostream>

namespace {

using sr18::host::jack::RenderTiming;
using std::chrono::microseconds;
using std::chrono::nanoseconds;
constexpr auto budget = std::chrono::duration<double>(64.0 / 44'100.0);

bool check_render_timing() {
  constexpr auto half_us = 500U;
  constexpr auto whole_us = 1451U;
  constexpr auto first_peak = 20'000U;
  constexpr auto second_peak = 30'000U;
  RenderTiming timing;
  if (timing.summary().periods != 0 || timing.summary().p99_us != 0) { return false; }

  // Both truncate to 1451 us. Only the second exceeds 64 frames at 44.1 kHz.
  timing.record(3, microseconds{whole_us}, budget);
  timing.record(0, microseconds{whole_us} + nanoseconds{half_us}, budget);
  const auto pair = timing.summary();
  if (pair.periods != 2 || pair.late_starts != 1 || pair.max_backlog != 3 ||
      pair.over_budget != 1 || pair.p99_us != whole_us || pair.max_us != whole_us) {
    return false;
  }

  constexpr std::size_t hundred = 100;
  for (std::size_t i = 2; i < hundred - 1; ++i) {
    timing.record(0, std::chrono::milliseconds{1}, budget);
  }
  timing.record(0, microseconds{first_peak}, budget);
  const auto first = timing.summary();
  if (first.periods != hundred || first.p99_us != whole_us || first.max_us != first_peak ||
      first.over_budget != 2 || first.late_starts != 1) {
    return false;
  }
  timing.record(1, microseconds{second_peak}, budget);
  const auto next = timing.summary();
  return next.periods == hundred + 1 && next.p99_us == RenderTiming::overflow_us &&
         next.max_us == second_peak && next.late_starts == 2 && next.max_backlog == 3 &&
         next.over_budget == 3;
}

}

int main() {
  if (!check_render_timing()) {
    std::cerr << "Unexpected JACK render timing summary\n";
    return EXIT_FAILURE;
  }
  return EXIT_SUCCESS;
}
