// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <array>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <iosfwd>
#include <span>
#include <vector>

namespace sr18 {

inline constexpr std::uint32_t application_entry = 0xffa08000;

class Board {
public:
  explicit Board(std::ostream *trace);
  std::span<std::byte> loader_memory(std::uint32_t address, std::size_t size);
  [[nodiscard]] std::span<const std::byte> instructions(std::uint32_t address) const;
  [[nodiscard]] blackfin::Memory memory_binding() const;
  [[nodiscard]] blackfin::Io io() noexcept;
  bool wake_from_idle();

private:
  struct Region {
    std::uint32_t base;
    bool code;
    bool data;
    std::vector<std::byte> bytes;
  };

  struct Register {
    std::uint32_t address;
    blackfin::MemoryWidth width;
    std::uint32_t value{};
  };

  struct AccessRange {
    std::uint32_t address;
    std::size_t size;
  };

  std::span<std::byte> memory(AccessRange range, bool loader);
  Register *find_register(std::uint32_t address, blackfin::MemoryWidth width);
  bool write(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t value);
  bool synchronize(blackfin::Synchronization kind);
  bool read(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t &value);
  void trace_access(char direction,
                    blackfin::MemoryWidth width,
                    std::uint32_t address,
                    std::uint32_t value);

  static constexpr std::size_t register_count = 19;
  std::array<Region, 5> memory_;
  std::array<Register, register_count> registers_;
  std::array<std::uint16_t, 3> gpio_flags_{};
  std::vector<blackfin::Ram> ram_;
  std::ostream *trace_;
  bool pll_pending_{};
};

std::uint32_t read_little(std::span<const std::byte> buffer);

}
