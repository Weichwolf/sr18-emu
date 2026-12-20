// SPDX-License-Identifier: GPL-3.0-only
#include "timers.hpp"

#include "peripheral_clock.hpp"

#include <blackfin/memory.hpp>
#include <cstdint>
#include <optional>

namespace sr18 {
namespace {
using blackfin::MemoryWidth;

// ADSP-BF531/532/533 Hardware Reference, chapter 15.
constexpr auto base = 0xffc00600U;
constexpr auto stride = 16U;
constexpr auto count_offset = 4U;
constexpr auto period_offset = 8U;
constexpr auto width_offset = 12U;
constexpr auto enable_address = base + 0x40U;
constexpr auto disable_address = base + 0x44U;
constexpr auto status_address = base + 0x48U;
constexpr auto mode_mask = 3U;
constexpr auto pwm_mode = 1U;
constexpr auto capture_mode = 2U;
constexpr auto period_irq = 0x08U;
constexpr auto irq_enable = 0x10U;
constexpr auto external_clock = 0x80U;
constexpr auto error_type_mask = 0xc000U;
constexpr auto period_error = 0x8000U;
constexpr auto width_error = 0xc000U;
constexpr auto overflow_shift = 4U;
constexpr auto running_shift = 12U;
constexpr auto startup_ticks = 3U;
constexpr auto timer_sic_shift = 16U;
}

bool Timers::contains(std::uint32_t address) noexcept {
  return address >= base && address <= status_address;
}

void Timers::Timer::reload() noexcept {
  period = next_period;
  width = next_width;
}

std::uint32_t Timers::Timer::count(PeripheralClock clock) const noexcept {
  if (!running || (config & (mode_mask | external_clock)) != pwm_mode || interval() == 0) {
    return counter;
  }
  const auto elapsed = started.system_cycles(clock.cycles - started.cycles);
  return elapsed < period_start ? 1U : static_cast<std::uint32_t>(elapsed - period_start) + 1U;
}

std::uint32_t Timers::Timer::interval() const noexcept {
  return (config & period_irq) != 0 ? period : width;
}

std::uint64_t Timers::Timer::next_tick() const noexcept {
  return period_start + interval();
}

void Timers::update_deadline() noexcept {
  deadline_.reset();
  for (const auto &timer : timers_) {
    if (!timer.running || (timer.config & (mode_mask | external_clock)) != pwm_mode ||
        timer.interval() == 0) {
      continue;
    }
    const auto event = timer.started.cycles + timer.started.core_cycles(timer.next_tick());
    if (!deadline_ || event < *deadline_) { deadline_ = event; }
  }
}

std::uint32_t Timers::interrupts() const noexcept {
  constexpr auto timer_mask = (1U << timer_count) - 1U;
  return (status_ & timer_mask) << timer_sic_shift;
}

void Timers::advance_timer(Timer &timer, unsigned index, PeripheralClock clock) noexcept {
  if (!timer.running || (timer.config & (mode_mask | external_clock)) != pwm_mode ||
      timer.interval() == 0) {
    return;
  }
  const auto elapsed = timer.started.system_cycles(clock.cycles - timer.started.cycles);
  const auto interrupt = 1U << index;
  const auto overflow = interrupt << overflow_shift;
  while (timer.running && timer.interval() != 0 && elapsed >= timer.next_tick()) {
    if ((timer.config & period_irq) == 0) {
      timer.counter = timer.width;
      timer.enabled = false;
      timer.running = false;
      if ((timer.config & irq_enable) != 0) { status_ |= interrupt; }
      return;
    }
    timer.period_start += timer.period;
    timer.counter = timer.period;
    const bool invalid_width = timer.width >= timer.period;
    if (invalid_width) {
      timer.config = (timer.config & ~error_type_mask) | width_error;
      status_ |= overflow;
    }
    if ((timer.config & irq_enable) != 0 && ((timer.config & period_irq) != 0 || invalid_width)) {
      status_ |= interrupt;
    }
    timer.running = timer.enabled;
    timer.reload();
    if (timer.running && timer.period < 2) {
      timer.config = (timer.config & ~error_type_mask) | period_error;
      status_ |= overflow;
      if ((timer.config & irq_enable) != 0) { status_ |= interrupt; }
    }
  }
}

void Timers::advance(PeripheralClock clock) noexcept {
  if (!deadline_ || clock.cycles < *deadline_) { return; }
  for (unsigned index = 0; index < timers_.size(); ++index) {
    advance_timer(timers_[index], index, clock);
  }
  update_deadline();
}

void Timers::control(bool enable, std::uint32_t mask, PeripheralClock clock) noexcept {
  for (unsigned index = 0; index < timers_.size(); ++index) {
    auto &timer = timers_[index];
    const auto bit = 1U << index;
    if ((mask & bit) == 0 || timer.enabled == enable) { continue; }
    timer.enabled = enable;
    if (!enable) {
      if ((timer.config & (mode_mask | external_clock)) != pwm_mode || timer.interval() == 0) {
        timer.running = false;
      }
      continue;
    }
    if (timer.running) { continue; }
    timer.running = true;
    timer.started = clock;
    timer.config &= ~error_type_mask;
    const bool pwm = (timer.config & mode_mask) == pwm_mode;
    timer.counter = pwm ? 1U : 0U;
    timer.period_start = startup_ticks;
    if (!pwm) { continue; }
    timer.reload();
    if ((timer.config & period_irq) != 0 && timer.period < 2) {
      timer.config |= period_error;
      status_ |= bit << overflow_shift;
      if ((timer.config & irq_enable) != 0) { status_ |= bit; }
    }
  }
  update_deadline();
}

std::optional<std::uint32_t>
Timers::read(std::uint32_t address, MemoryWidth width, PeripheralClock clock) const noexcept {
  if (address == enable_address || address == disable_address || address == status_address) {
    if (width == MemoryWidth::byte) { return std::nullopt; }
    std::uint32_t enabled{};
    std::uint32_t status = status_;
    for (unsigned index = 0; index < timers_.size(); ++index) {
      if (timers_[index].enabled) { enabled |= 1U << index; }
      if (timers_[index].running) { status |= 1U << (running_shift + index); }
    }
    return address == status_address ? status : enabled;
  }
  const auto offset = address - base;
  if (offset / stride >= timers_.size()) { return std::nullopt; }
  const auto &timer = timers_[offset / stride];
  if (offset % stride == 0 && width == MemoryWidth::halfword) { return timer.config; }
  if (width != MemoryWidth::word) { return std::nullopt; }
  switch (offset % stride) {
    case count_offset: return timer.count(clock);
    case period_offset: return timer.period;
    case width_offset: return timer.width;
    default: return std::nullopt;
  }
}

void Timers::clear_status(std::uint32_t value, PeripheralClock clock) noexcept {
  status_ &= ~value;
  for (unsigned index = 0; index < timers_.size(); ++index) {
    auto &timer = timers_[index];
    if (!timer.enabled && timer.running && (value & (1U << (running_shift + index))) != 0) {
      timer.counter = timer.count(clock);
      timer.running = false;
    }
  }
  update_deadline();
}

bool Timers::write(std::uint32_t address,
                   MemoryWidth width,
                   std::uint32_t value,
                   PeripheralClock clock) noexcept {
  if (address == enable_address || address == disable_address || address == status_address) {
    if (width == MemoryWidth::byte) { return false; }
    if (address == status_address) {
      clear_status(value, clock);
    } else {
      control(address == enable_address, value, clock);
    }
    return true;
  }
  const auto offset = address - base;
  if (offset / stride >= timers_.size()) { return false; }
  auto &timer = timers_[offset / stride];
  // Configuration writes while stopped and buffered period/width writes
  // leave the current event unchanged. Starting or reloading a timer
  // updates the cached deadline.
  if (offset % stride == 0 && width == MemoryWidth::halfword) {
    if (!timer.running) {
      timer.config = (timer.config & error_type_mask) | (value & ~error_type_mask);
    }
    return true;
  }
  if (width != MemoryWidth::word) { return false; }
  switch (offset % stride) {
    case count_offset: return true;
    case period_offset:
      if ((timer.config & mode_mask) != capture_mode) {
        timer.next_period = value;
        if (!timer.running) { timer.period = value; }
      }
      return true;
    case width_offset:
      if ((timer.config & mode_mask) != capture_mode) {
        timer.next_width = value;
        if (!timer.running) { timer.width = value; }
      }
      return true;
    default: return false;
  }
}

}
