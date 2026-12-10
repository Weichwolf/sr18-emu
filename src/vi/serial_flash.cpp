// SPDX-License-Identifier: GPL-3.0-only
#include "serial_flash.hpp"

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>

namespace sr18 {
namespace {

constexpr std::array<std::uint8_t, 3> jedec_id{0x20, 0x80, 0x14};
constexpr auto write_in_progress = 1U;
constexpr auto write_enable_latch = 2U;

// Typical M25PE80 timings with the SR-18 application's nominal 400 MHz CCLK.
constexpr auto cycles_per_microsecond = 400ULL;
constexpr auto page_program_cycles = 800ULL * cycles_per_microsecond;
constexpr auto page_write_cycles = 11'000ULL * cycles_per_microsecond;
constexpr auto page_erase_cycles = 10'000ULL * cycles_per_microsecond;
constexpr auto sector_erase_cycles = 1'000'000ULL * cycles_per_microsecond;

}

SerialFlash::SerialFlash(std::span<const std::byte> image) {
  if (image.size() == size_bytes) { std::ranges::copy(image, bytes_.begin()); }
}

std::span<const std::byte> SerialFlash::image(std::uint64_t cycles) noexcept {
  advance(cycles);
  return bytes_;
}

void SerialFlash::select(bool selected, std::uint64_t cycles) noexcept {
  advance(cycles);
  if (selected_ == selected) { return; }
  if (!selected && !pending_write_) { finish_command(cycles); }
  selected_ = selected;
  command_.reset();
  phase_ = 0;
  address_ = 0;
}

std::uint8_t SerialFlash::exchange(std::byte transmitted, std::uint64_t cycles) noexcept {
  advance(cycles);
  if (!selected_) { return 0; }
  const auto value = std::to_integer<std::uint8_t>(transmitted);
  if (!command_) {
    const auto command = static_cast<Command>(value);
    command_ = pending_write_ && command != Command::read_status ? Command::ignored : command;
    return erased;
  }
  if (*command_ == Command::read_status) {
    return static_cast<std::uint8_t>((pending_write_ ? write_in_progress : 0U) |
                                     (write_enabled_ ? write_enable_latch : 0U));
  }
  if (pending_write_) { return erased; }
  switch (*command_) {
    case Command::identify:
      if (phase_ < jedec_id.size()) { return jedec_id[phase_++]; }
      break;
    case Command::read:
    case Command::fast_read: return read(value);
    case Command::write_page:
    case Command::program_page:
    case Command::erase_page:
    case Command::erase_sector: receive_address_or_data(value); break;
    default: ++phase_; break;
  }
  return erased;
}

std::uint8_t SerialFlash::read(std::uint8_t transmitted) noexcept {
  if (phase_ < address_bytes) {
    receive_address_or_data(transmitted);
    return erased;
  }
  if (phase_ == address_bytes && command_ == Command::fast_read) {
    ++phase_;
    return erased;
  }
  const auto value = std::to_integer<std::uint8_t>(bytes_[address_]);
  address_ = (address_ + 1U) & (size_bytes - 1U);
  return value;
}

void SerialFlash::receive_address_or_data(std::uint8_t transmitted) noexcept {
  if (phase_ < address_bytes) {
    address_ = ((address_ << 8U) | transmitted) & (size_bytes - 1U);
  } else if (command_ == Command::write_page || command_ == Command::program_page) {
    if (phase_ == address_bytes) { page_data_.fill(std::nullopt); }
    const auto index = (address_ + phase_ - address_bytes) & (page_size - 1U);
    page_data_[index] = transmitted;
  }
  ++phase_;
}

void SerialFlash::finish_command(std::uint64_t cycles) noexcept {
  if (!command_) { return; }
  if (phase_ == 0 && (command_ == Command::enable_write || command_ == Command::disable_write)) {
    write_enabled_ = command_ == Command::enable_write;
    return;
  }
  if (!write_enabled_) { return; }
  if (phase_ == address_bytes &&
      (command_ == Command::erase_page || command_ == Command::erase_sector)) {
    const auto delay = command_ == Command::erase_page ? page_erase_cycles : sector_erase_cycles;
    pending_write_ =
        PendingWrite{.command = *command_, .address = address_, .complete_at = cycles + delay};
  }
  if (phase_ > address_bytes &&
      (command_ == Command::write_page || command_ == Command::program_page)) {
    const auto delay = command_ == Command::write_page ? page_write_cycles : page_program_cycles;
    pending_write_ =
        PendingWrite{.command = *command_, .address = address_, .complete_at = cycles + delay};
  }
  if (pending_write_) { write_enabled_ = false; }
}

void SerialFlash::advance(std::uint64_t cycles) noexcept {
  if (!pending_write_ || cycles < pending_write_->complete_at) { return; }
  const auto [command, address, complete_at] = *pending_write_;
  if (command == Command::erase_page || command == Command::erase_sector) {
    const auto size = command == Command::erase_page ? page_size : sector_size;
    const auto start = address & ~(size - 1U);
    std::fill_n(bytes_.begin() + static_cast<std::ptrdiff_t>(start), size, std::byte{erased});
  } else {
    const auto start = address & ~(page_size - 1U);
    for (std::size_t index = 0; index < page_data_.size(); ++index) {
      if (const auto data = page_data_[index]) {
        auto &stored = bytes_[start + index];
        stored = command == Command::write_page ? std::byte{*data} : stored & std::byte{*data};
      }
    }
  }
  pending_write_.reset();
}

}
