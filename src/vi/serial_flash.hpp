// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>
#include <vector>

namespace sr18 {

class SerialFlash {
public:
  static constexpr std::size_t size_bytes = std::size_t{1024} * 1024;

  explicit SerialFlash(std::span<const std::byte> image = {});
  void select(bool selected, std::uint64_t cycles) noexcept;
  [[nodiscard]] std::uint8_t exchange(std::byte transmitted, std::uint64_t cycles) noexcept;
  [[nodiscard]] std::span<const std::byte> image(std::uint64_t cycles) noexcept;

private:
  enum class Command : std::uint8_t {
    ignored = 0,
    program_page = 0x02,
    read = 0x03,
    disable_write = 0x04,
    read_status = 0x05,
    enable_write = 0x06,
    write_page = 0x0a,
    fast_read = 0x0b,
    identify = 0x9f,
    erase_sector = 0xd8,
    erase_page = 0xdb,
  };

  struct PendingWrite {
    Command command;
    std::size_t address;
    std::uint64_t complete_at;
  };

  [[nodiscard]] std::uint8_t read(std::uint8_t transmitted) noexcept;
  void receive_address_or_data(std::uint8_t transmitted) noexcept;
  void finish_command(std::uint64_t cycles) noexcept;
  void advance(std::uint64_t cycles) noexcept;

  static constexpr auto erased = std::uint8_t{0xff};
  static constexpr std::size_t page_size = 256;
  static constexpr std::size_t sector_size = std::size_t{64} * 1024;
  static constexpr std::size_t address_bytes = 3;
  std::vector<std::byte> bytes_ = std::vector<std::byte>(size_bytes, std::byte{erased});
  std::array<std::optional<std::uint8_t>, page_size> page_data_{};
  std::optional<Command> command_;
  std::optional<PendingWrite> pending_write_;
  std::size_t phase_{};
  std::size_t address_{};
  bool selected_{};
  bool write_enabled_{};
};

}
