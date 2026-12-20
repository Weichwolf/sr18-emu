// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "peripheral_clock.hpp"

#include <array>
#include <blackfin/memory.hpp>
#include <cstdint>
#include <optional>

namespace sr18 {

class Timers {
public:
  [[nodiscard]] static bool contains(std::uint32_t address) noexcept;
  [[nodiscard]] std::optional<std::uint32_t>
  read(std::uint32_t address, blackfin::MemoryWidth width, PeripheralClock clock) const noexcept;
  bool write(std::uint32_t address,
             blackfin::MemoryWidth width,
             std::uint32_t value,
             PeripheralClock clock) noexcept;
  void advance(PeripheralClock clock) noexcept;

  [[nodiscard]] std::optional<std::uint64_t> deadline() const noexcept { return deadline_; }

  [[nodiscard]] std::uint32_t interrupts() const noexcept;

private:
  struct Timer {
    std::uint32_t config{};
    std::uint32_t counter{1};
    std::uint32_t period{};
    std::uint32_t width{};
    std::uint32_t next_period{};
    std::uint32_t next_width{};
    PeripheralClock started{};
    std::uint64_t period_start{};
    bool enabled{};
    bool running{};

    [[nodiscard]] std::uint32_t count(PeripheralClock clock) const noexcept;
    [[nodiscard]] std::uint32_t interval() const noexcept;
    [[nodiscard]] std::uint64_t next_tick() const noexcept;
    void reload() noexcept;
  };

  void clear_status(std::uint32_t value, PeripheralClock clock) noexcept;
  void control(bool enable, std::uint32_t mask, PeripheralClock clock) noexcept;
  void advance_timer(Timer &timer, unsigned index, PeripheralClock clock) noexcept;
  void update_deadline() noexcept;

  static constexpr auto timer_count = 3U;
  std::array<Timer, timer_count> timers_{};
  std::optional<std::uint64_t> deadline_;
  std::uint32_t status_{};
};

}
