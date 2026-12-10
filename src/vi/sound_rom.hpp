// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <span>

namespace sr18 {

class SoundRom {
  static constexpr auto bank_size = std::size_t{1024} * 1024;
  static constexpr std::size_t bank_count = 32;

public:
  static constexpr std::size_t size_bytes = bank_count * bank_size;

  explicit SoundRom(std::span<const std::byte> image) noexcept;
  bool
  read(std::uint32_t address, blackfin::MemoryWidth width, std::uint32_t &value) const noexcept;
  bool write(std::uint32_t address, blackfin::MemoryWidth width, std::uint32_t value) noexcept;

private:
  std::span<const std::byte> image_;
  std::size_t bank_{};
  bool query_mode_{};
};

}
