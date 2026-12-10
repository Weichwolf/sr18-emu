// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <array>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace sr18 {

class Dma2 {
public:
  struct Read {
    std::uint32_t address;
    blackfin::MemoryWidth width;
  };

  [[nodiscard]] static bool contains(std::uint32_t address) noexcept;
  [[nodiscard]] std::optional<std::uint32_t> read(std::uint32_t address,
                                                  blackfin::MemoryWidth width) const noexcept;
  bool write(std::uint32_t address, blackfin::MemoryWidth width, std::uint32_t value) noexcept;

  [[nodiscard]] std::optional<Read> next_read() const noexcept;
  void prefetch(std::uint32_t value) noexcept;
  void fail() noexcept;
  [[nodiscard]] std::optional<std::uint32_t> front() const noexcept;
  void pop() noexcept;
  [[nodiscard]] blackfin::MemoryWidth width() const noexcept;
  [[nodiscard]] bool done() const noexcept;
  [[nodiscard]] bool error() const noexcept;

private:
  void configure(std::uint16_t value) noexcept;
  [[nodiscard]] bool active() const noexcept;

  std::uint32_t start_address_{};
  std::uint32_t current_address_{};
  std::uint32_t current_x_{};
  std::uint32_t current_y_{};
  std::uint16_t config_{};
  std::uint16_t x_count_{};
  std::uint16_t x_modify_{};
  std::uint16_t y_count_{};
  std::uint16_t y_modify_{};
  std::uint16_t status_{};
  std::uint16_t peripheral_map_{0x2000};
  std::array<std::uint32_t, 4> fifo_{};
  std::size_t fifo_front_{};
  std::size_t fifo_size_{};
};

}
