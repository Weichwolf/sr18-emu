// SPDX-License-Identifier: GPL-3.0-only
#include "dma2.hpp"

#include <bit>
#include <blackfin/memory.hpp>
#include <cstdint>
#include <optional>

namespace sr18 {
namespace {

using blackfin::MemoryWidth;

constexpr auto base = 0xffc00c80U;
constexpr auto register_window = 0x40U;
constexpr auto start_address = 0x04U;
constexpr auto configuration = 0x08U;
constexpr auto x_count = 0x10U;
constexpr auto x_modify = 0x14U;
constexpr auto y_count = 0x18U;
constexpr auto y_modify = 0x1cU;
constexpr auto current_address = 0x24U;
constexpr auto irq_status = 0x28U;
constexpr auto peripheral_map = 0x2cU;
constexpr auto current_x_count = 0x30U;
constexpr auto current_y_count = 0x38U;
constexpr auto map_mask = 0xf000U;
constexpr auto sport0_transmit = 0x2000U;
constexpr auto enable = 1U;
constexpr auto destination_write = 1U << 1U;
constexpr auto transfer_size = 3U << 2U;
constexpr auto halfword_size = 1U << 2U;
constexpr auto word_size = 2U << 2U;
constexpr auto two_dimensions = 1U << 4U;
constexpr auto interrupt_each_row = 1U << 5U;
constexpr auto interrupt_enable = 1U << 7U;
constexpr auto descriptor_fields = 0x7f00U;
constexpr auto completed = 1U;
constexpr auto failed = 1U << 1U;
constexpr auto running = 1U << 3U;
constexpr auto full_count = 0x10000U;

std::uint32_t count(std::uint16_t programmed) noexcept {
  return programmed == 0 ? full_count : programmed;
}

std::uint32_t displacement(std::uint16_t raw) noexcept {
  return static_cast<std::uint32_t>(std::bit_cast<std::int16_t>(raw));
}

}

bool Dma2::contains(std::uint32_t address) noexcept {
  return address - base < register_window;
}

std::optional<std::uint32_t> Dma2::read(std::uint32_t address, MemoryWidth width) const noexcept {
  const auto offset = address - base;
  if (width == MemoryWidth::word) {
    if (offset == start_address) { return start_address_; }
    if (offset == current_address) { return current_address_; }
  }
  if (width != MemoryWidth::halfword) { return std::nullopt; }
  switch (offset) {
    case configuration: return config_;
    case x_count: return x_count_;
    case x_modify: return x_modify_;
    case y_count: return y_count_;
    case y_modify: return y_modify_;
    case irq_status: return status_ | (active() ? running : 0U);
    case peripheral_map: return peripheral_map_;
    case current_x_count: return static_cast<std::uint16_t>(current_x_);
    case current_y_count: return static_cast<std::uint16_t>(current_y_);
    default: return std::nullopt;
  }
}

bool Dma2::write(std::uint32_t address, MemoryWidth width, std::uint32_t value) noexcept {
  const auto offset = address - base;
  if (offset == start_address && width == MemoryWidth::word) {
    start_address_ = value;
    return true;
  }
  if (width != MemoryWidth::halfword) { return false; }
  const auto half = static_cast<std::uint16_t>(value);
  switch (offset) {
    case configuration: configure(half); break;
    case x_count: x_count_ = half; break;
    case x_modify: x_modify_ = half; break;
    case y_count: y_count_ = half; break;
    case y_modify: y_modify_ = half; break;
    case irq_status: status_ &= static_cast<std::uint16_t>(~(value & (completed | failed))); break;
    case peripheral_map:
      if (!active()) { peripheral_map_ = static_cast<std::uint16_t>(value & map_mask); }
      break;
    default: return false;
  }
  return true;
}

void Dma2::configure(std::uint16_t value) noexcept {
  if ((value & enable) == 0) {
    config_ = value;
    current_x_ = 0;
    fifo_front_ = 0;
    fifo_size_ = 0;
    return;
  }
  const bool changes_width = ((config_ ^ value) & transfer_size) != 0;
  if (current_x_ != 0 || (changes_width && fifo_size_ != 0)) { return; }

  config_ = value;
  const auto size = config_ & transfer_size;
  if ((config_ & (descriptor_fields | destination_write)) != 0 ||
      (size != halfword_size && size != word_size)) {
    fail();
    return;
  }
  current_address_ = start_address_;
  current_x_ = count(x_count_);
  current_y_ = (config_ & two_dimensions) != 0 ? count(y_count_) : 1;
}

bool Dma2::active() const noexcept {
  return current_x_ != 0 || fifo_size_ != 0;
}

MemoryWidth Dma2::width() const noexcept {
  return (config_ & transfer_size) == word_size ? MemoryWidth::word : MemoryWidth::halfword;
}

std::optional<Dma2::Read> Dma2::next_read() const noexcept {
  if (current_x_ == 0 || fifo_size_ == fifo_.size() || peripheral_map_ != sport0_transmit) {
    return std::nullopt;
  }
  return Read{.address = current_address_, .width = width()};
}

void Dma2::prefetch(std::uint32_t value) noexcept {
  fifo_[(fifo_front_ + fifo_size_) % fifo_.size()] = value;
  ++fifo_size_;

  --current_x_;
  const bool end_of_row = current_x_ == 0;
  const bool end_of_buffer = end_of_row && current_y_ == 1;
  if ((config_ & interrupt_enable) != 0 &&
      (end_of_buffer || (end_of_row && (config_ & interrupt_each_row) != 0))) {
    status_ |= completed;
  }
  if (end_of_row && !end_of_buffer) {
    --current_y_;
    current_x_ = count(x_count_);
    current_address_ += displacement(y_modify_);
  } else {
    current_address_ += displacement(x_modify_);
  }
}

void Dma2::fail() noexcept {
  current_x_ = 0;
  fifo_front_ = 0;
  fifo_size_ = 0;
  status_ |= failed;
}

std::optional<std::uint32_t> Dma2::front() const noexcept {
  if (fifo_size_ == 0) { return std::nullopt; }
  return fifo_[fifo_front_];
}

void Dma2::pop() noexcept {
  fifo_front_ = (fifo_front_ + 1) % fifo_.size();
  --fifo_size_;
}

bool Dma2::done() const noexcept {
  return (status_ & completed) != 0;
}

bool Dma2::error() const noexcept {
  return (status_ & failed) != 0;
}

}
