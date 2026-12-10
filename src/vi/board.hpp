// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <array>
#include <blackfin/decode.hpp>
#include <blackfin/execution.hpp>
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
  blackfin::Bus bus() noexcept;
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
  bool write(blackfin::BusOperation operation, std::uint32_t address, std::uint32_t value);
  bool read(blackfin::MemoryWidth width, std::uint32_t address, std::uint32_t &value);
  void trace_access(char direction,
                    blackfin::MemoryWidth width,
                    std::uint32_t address,
                    std::uint32_t value);

  std::array<Region, 5> memory_;
  std::array<Register, 13> registers_;
  std::ostream *trace_;
  bool pll_pending_{};
};

std::uint32_t read_little(std::span<const std::byte> buffer);

}
