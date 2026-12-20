// SPDX-License-Identifier: GPL-3.0-only
#include "vi/timers.hpp"

#include "vi/peripheral_clock.hpp"

#include <blackfin/memory.hpp>
#include <cstdint>
#include <cstdlib>
#include <iostream>

namespace {

using blackfin::MemoryWidth;
using sr18::PeripheralClock;

constexpr auto timer2_config = 0xffc00620U;
constexpr auto timer2_period = 0xffc00628U;
constexpr auto timer2_width = 0xffc0062cU;
constexpr auto enable = 0xffc00640U;
constexpr auto disable = 0xffc00644U;
constexpr auto status = 0xffc00648U;
constexpr auto timer2 = 4U;
constexpr auto timer2_running = 0x4000U;
constexpr auto timer2_error = 0x40U;
constexpr auto timer2_sic = 1U << 18U;

PeripheralClock clock(std::uint64_t cycles) {
  return {.cycles = cycles, .pll_divider = 3};
}

bool check_periodic_timer() {
  sr18::Timers timers;
  constexpr auto halfword = MemoryWidth::halfword;
  constexpr auto word = MemoryWidth::word;
  constexpr auto period = 16U;
  constexpr auto buffered_period = 20U;
  constexpr auto configure_at = 90U;
  constexpr auto enable_at = 100U;
  constexpr auto buffer_at = 110U;
  constexpr auto pwm_period_interrupt = 0x19U;
  constexpr auto first = enable_at + (3U * (3U + period));
  constexpr auto second = first + (3U * buffered_period);
  constexpr auto third = second + (3U * buffered_period);

  if (!timers.write(timer2_config, halfword, pwm_period_interrupt, clock(configure_at)) ||
      !timers.write(timer2_period, word, period, clock(configure_at)) ||
      !timers.write(timer2_width, word, period, clock(configure_at)) ||
      !timers.write(enable, halfword, timer2, clock(enable_at)) ||
      !timers.write(timer2_period, word, buffered_period, clock(buffer_at)) ||
      timers.read(timer2_period, word, clock(buffer_at)) != period || timers.deadline() != first) {
    return false;
  }
  timers.advance(clock(first - 1));
  if (timers.interrupts() != 0 ||
      timers.read(status, halfword, clock(first - 1)) != timer2_running) {
    return false;
  }
  timers.advance(clock(first));
  if (timers.interrupts() != timer2_sic || timers.deadline() != second ||
      timers.read(timer2_period, word, clock(first)) != buffered_period ||
      timers.read(status, halfword, clock(first)) != (timer2_running | timer2_error | timer2) ||
      !timers.write(status, halfword, timer2_error | timer2, clock(first))) {
    return false;
  }
  timers.advance(clock(second));
  if (timers.interrupts() != timer2_sic ||
      timers.read(status, halfword, clock(second)) != (timer2_running | timer2) ||
      !timers.write(disable, halfword, timer2, clock(second)) ||
      timers.read(enable, halfword, clock(second)) != 0 || timers.deadline() != third) {
    return false;
  }
  timers.advance(clock(third));
  return !timers.deadline() && timers.read(status, halfword, clock(third)) == timer2;
}

bool check_next_deadline_after_stopping_a_timer() {
  sr18::Timers timers;
  constexpr auto halfword = MemoryWidth::halfword;
  constexpr auto word = MemoryWidth::word;
  constexpr auto timer0_config = 0xffc00600U;
  constexpr auto timer0_period = 0xffc00608U;
  constexpr auto timer0 = 1U;
  constexpr auto timer0_sic = 1U << 16U;
  constexpr auto pwm_period_interrupt = 0x19U;
  constexpr auto fast_period = 10U;
  constexpr auto slow_period = 20U;
  constexpr auto start = 100U;
  constexpr auto stop = start + 1U;
  constexpr auto fast_deadline = start + (3U * (3U + fast_period));
  constexpr auto slow_deadline = start + (3U * (3U + slow_period));

  if (!timers.write(timer0_config, halfword, pwm_period_interrupt, clock(start)) ||
      !timers.write(timer0_period, word, slow_period, clock(start)) ||
      !timers.write(timer2_config, halfword, pwm_period_interrupt, clock(start)) ||
      !timers.write(timer2_period, word, fast_period, clock(start)) ||
      !timers.write(enable, halfword, timer0 | timer2, clock(start)) ||
      timers.deadline() != fast_deadline || !timers.write(disable, halfword, timer2, clock(stop)) ||
      timers.deadline() != fast_deadline ||
      !timers.write(status, halfword, timer2_running, clock(stop)) ||
      timers.deadline() != slow_deadline) {
    return false;
  }
  timers.advance(clock(fast_deadline));
  if (timers.interrupts() != 0) { return false; }
  timers.advance(clock(slow_deadline));
  return timers.interrupts() == timer0_sic &&
         timers.deadline() == slow_deadline + (3U * slow_period);
}

}

int main() {
  if (!check_periodic_timer() || !check_next_deadline_after_stopping_a_timer()) {
    std::cerr << "Incorrect BF531 timer period, interrupt, or rollover state\n";
    return EXIT_FAILURE;
  }
  return EXIT_SUCCESS;
}
