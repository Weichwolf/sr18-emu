// SPDX-License-Identifier: GPL-3.0-only
#include "sport.hpp"

#include "peripheral_clock.hpp"

#include <algorithm>
#include <array>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace sr18 {
namespace {

using blackfin::MemoryWidth;

constexpr auto base = 0xffc00800U;
constexpr auto stride = 0x100U;
constexpr auto transmit_data = 0x10U;
constexpr auto status_register = 0x30U;
constexpr std::array offsets{0x00U, 0x04U, 0x08U, 0x0cU, 0x20U, 0x24U, 0x28U, 0x2cU};
constexpr std::size_t transmit_control = 0;
constexpr std::size_t transmit_format = 1;
constexpr std::size_t transmit_clock_divider = 2;
constexpr std::size_t transmit_frame_divider = 3;
constexpr auto enable_transmit = 1U;
constexpr auto internal_clock = 1U << 1U;
constexpr auto internal_frame_sync = 1U << 9U;
constexpr auto frame_sync_required = 1U << 10U;
constexpr auto secondary = 1U << 8U;
constexpr auto stereo = 1U << 9U;
constexpr auto word_length = 0x1fU;
constexpr auto halfword_bits = 16U;
constexpr auto fifo_full = 1U << 3U;
constexpr auto underflow = 1U << 4U;
constexpr auto overflow = 1U << 5U;
constexpr auto hold_empty = 1U << 6U;

}

std::optional<std::size_t> Sport::port(std::uint32_t address) noexcept {
  const auto index = (address - base) / stride;
  if (index >= port_count) { return std::nullopt; }
  return index;
}

std::uint16_t *Sport::configuration(std::uint32_t offset) noexcept {
  const auto *const found = std::ranges::find(offsets, offset);
  if (found == offsets.end()) { return nullptr; }
  return &configuration_[static_cast<std::size_t>(found - offsets.begin())];
}

std::size_t Sport::word_slots() const noexcept {
  const auto bits = (configuration_[transmit_format] & word_length) + 1U;
  return bits > halfword_bits ? 2U : 1U;
}

bool Sport::transmit_enabled() const noexcept {
  return (configuration_[transmit_control] & enable_transmit) != 0;
}

std::uint32_t Sport::pop_word() noexcept {
  const auto pop_halfword = [this] {
    const auto halfword = transmit_fifo_[fifo_front_];
    fifo_front_ = (fifo_front_ + 1) % transmit_fifo_.size();
    --fifo_size_;
    return static_cast<std::uint32_t>(halfword);
  };
  const auto size = word_slots();
  const auto low = pop_halfword();
  return size == 2U ? low | (pop_halfword() << halfword_bits) : low;
}

void Sport::load_hold() noexcept {
  const bool dual = (configuration_[transmit_format] & secondary) != 0;
  const auto needed = word_slots() * (dual ? 2U : 1U);
  if (held_words_ || !transmit_enabled() || fifo_size_ < needed) { return; }
  held_words_ = {.primary = pop_word(), .secondary = std::nullopt};
  if (dual) { held_words_->secondary = pop_word(); }
}

void Sport::start_word(PeripheralClock clock) noexcept {
  load_hold();
  const auto control = configuration_[transmit_control];
  const bool use_frame_sync =
      (control & frame_sync_required) != 0 || (configuration_[transmit_format] & stereo) != 0;
  if (transmit_ || !held_words_ || (control & internal_clock) == 0 ||
      (use_frame_sync && (control & internal_frame_sync) == 0)) {
    return;
  }
  const auto bits = (configuration_[transmit_format] & word_length) + 1U;
  const auto frame_bits = static_cast<unsigned>(configuration_[transmit_frame_divider]) + 1U;
  const auto clocks = 2ULL * (configuration_[transmit_clock_divider] + 1U) *
                      (use_frame_sync ? std::max(bits, frame_bits) : bits);
  transmit_ = {.completion = clock.cycles + clock.core_cycles(clocks), .words = *held_words_};
  held_words_.reset();
  load_hold();
}

void Sport::advance(PeripheralClock clock) noexcept {
  while (transmit_ && clock.cycles >= transmit_->completion) {
    complete_transmit({.cycles = transmit_->completion, .pll_divider = clock.pll_divider});
  }
}

std::optional<std::uint64_t> Sport::transmit_deadline() const noexcept {
  if (!transmit_) { return std::nullopt; }
  return transmit_->completion;
}

std::optional<Sport::Words> Sport::complete_transmit(PeripheralClock clock) noexcept {
  if (!transmit_ || clock.cycles < transmit_->completion) { return std::nullopt; }
  const auto words = transmit_->words;
  transmit_.reset();
  start_word(clock);
  if (!transmit_ && (configuration_[transmit_control] & frame_sync_required) == 0) {
    errors_ |= underflow;
  }
  return words;
}

bool Sport::can_transmit(MemoryWidth width) const noexcept {
  const auto slots = word_slots();
  return transmit_enabled() && static_cast<std::size_t>(width) == slots * sizeof(std::uint16_t) &&
         slots <= transmit_fifo_.size() - fifo_size_;
}

void Sport::enqueue(std::uint32_t word, PeripheralClock clock) noexcept {
  const auto push_halfword = [this](std::uint16_t halfword) {
    transmit_fifo_[(fifo_front_ + fifo_size_) % transmit_fifo_.size()] = halfword;
    ++fifo_size_;
  };
  push_halfword(static_cast<std::uint16_t>(word));
  if (word_slots() == 2U) { push_halfword(static_cast<std::uint16_t>(word >> halfword_bits)); }
  start_word(clock);
}

std::optional<std::uint16_t>
Sport::read(std::uint32_t address, MemoryWidth width, PeripheralClock clock) noexcept {
  if (width != MemoryWidth::halfword) { return std::nullopt; }
  const auto offset = (address - base) % stride;
  if (offset == status_register) {
    advance(clock);
    const auto full = transmit_fifo_.size() - fifo_size_ < word_slots() ? fifo_full : 0U;
    return static_cast<std::uint16_t>(errors_ | full | (held_words_ ? 0U : hold_empty));
  }
  if (const auto *reg = configuration(offset)) { return *reg; }
  return std::nullopt;
}

bool Sport::write(std::uint32_t address,
                  MemoryWidth width,
                  PeripheralClock clock,
                  std::uint32_t value) noexcept {
  const auto offset = (address - base) % stride;
  if (offset == transmit_data) {
    const auto size = word_slots();
    if (static_cast<std::size_t>(width) != size * sizeof(std::uint16_t)) { return false; }
    advance(clock);
    if (size > transmit_fifo_.size() - fifo_size_) {
      errors_ |= overflow;
      return true;
    }
    enqueue(value, clock);
    return true;
  }
  if (width != MemoryWidth::halfword) { return false; }
  advance(clock);
  if (offset == status_register) {
    errors_ &= static_cast<std::uint16_t>(~value);
    return true;
  }
  auto *const reg = configuration(offset);
  if (reg == nullptr) { return false; }
  *reg = static_cast<std::uint16_t>(value);
  if (offset == offsets[transmit_control] && !transmit_enabled()) {
    errors_ = 0;
    held_words_.reset();
    transmit_.reset();
  }
  start_word(clock);
  return true;
}

}
