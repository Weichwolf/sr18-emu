// SPDX-License-Identifier: GPL-3.0-only
#include "sound_rom.hpp"

#include "little_endian.hpp"

#include <bit>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>

namespace sr18 {
namespace {

using blackfin::MemoryWidth;

constexpr std::uint32_t window_base = 0x20000000;
constexpr std::uint32_t bank_select = 0x20100000;
constexpr auto bank_shift = 8U;
constexpr auto bank_low_mask = (1U << bank_shift) - 1;
constexpr auto cfi_enter_offset = 0xaaU;
constexpr auto cfi_enter = 0x98U;
constexpr auto cfi_reset = 0xf0U;
constexpr auto cfi_signature_start = 0x20U;
constexpr auto cfi_size_offset = 0x4eU;

std::optional<std::uint32_t> query_word(std::uint32_t offset) noexcept {
  switch (offset) {
    case cfi_signature_start: return 'Q';
    case cfi_signature_start + 2: return 'R';
    case cfi_signature_start + 4: return 'Y';
    case cfi_size_offset: return static_cast<std::uint32_t>(std::countr_zero(SoundRom::size_bytes));
    default: return std::nullopt;
  }
}

}

SoundRom::SoundRom(std::span<const std::byte> image) noexcept : image_(image) {}

bool SoundRom::read(std::uint32_t address, MemoryWidth width, std::uint32_t &value) const noexcept {
  if (image_.empty() || address < window_base || address >= bank_select) { return false; }

  const auto offset = address - window_base;
  if (query_mode_) {
    const auto result = query_word(offset);
    if (width != MemoryWidth::halfword || !result) { return false; }
    value = *result;
    return true;
  }

  const auto length = static_cast<std::size_t>(width);
  if (length > bank_size - offset) { return false; }
  const auto bank_start = bank_ * bank_size;
  value = read_little(image_.subspan(bank_start + offset, length));
  return true;
}

bool SoundRom::write(std::uint32_t address, MemoryWidth width, std::uint32_t value) noexcept {
  if (image_.empty() || width != MemoryWidth::halfword) { return false; }
  if (address == bank_select) {
    const auto bank = value >> bank_shift;
    if (bank >= bank_count || (value & bank_low_mask) != 0) { return false; }
    bank_ = bank;
  } else if (address == window_base && value == cfi_reset) {
    query_mode_ = false;
  } else if (address == window_base + cfi_enter_offset && value == cfi_enter) {
    query_mode_ = true;
  } else {
    return false;
  }
  return true;
}

}
