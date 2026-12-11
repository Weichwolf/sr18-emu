// SPDX-License-Identifier: GPL-3.0-only
#include "vi/spi.hpp"

#include "vi/peripheral_clock.hpp"
#include "vi/serial_flash.hpp"

#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <initializer_list>
#include <iostream>

namespace {

using sr18::PeripheralClock;
using sr18::SerialFlash;
using sr18::Spi;

constexpr std::uint8_t erased = 0xff;
constexpr std::uint8_t last_byte_of_page = 0xff;

bool identify_flash_with_queued_receive() {
  constexpr auto control = 0xffc00500U;
  constexpr auto flags = 0xffc00504U;
  constexpr auto status = 0xffc00508U;
  constexpr auto transmit = 0xffc0050cU;
  constexpr auto receive = 0xffc00510U;
  constexpr auto baud = 0xffc00514U;
  constexpr auto shadow = 0xffc00518U;
  constexpr std::uint64_t word_cycles = 144;
  constexpr auto read_triggered_master = 0x5c2cU;
  constexpr auto pf2_selected = 0xfb06U;
  constexpr auto identify = 0x9fU;
  constexpr auto density_8_mbit = 0x14U;
  Spi spi;
  const auto clock = [](std::uint64_t cycles) {
    return PeripheralClock{.cycles = cycles, .pll_divider = 3};
  };
  spi.write(control, clock(0), read_triggered_master);
  spi.write(flags, clock(0), pf2_selected);
  spi.write(baud, clock(0), 3);
  spi.write(transmit, clock(0), identify);
  static_cast<void>(spi.read(receive, clock(0)));
  spi.write(transmit, clock(1), 0);
  static_cast<void>(spi.read(receive, clock(1)));
  if (spi.read(status, clock(word_cycles - 1)) != 0x08 ||
      spi.read(status, clock(word_cycles)) != 0x20 ||
      spi.read(shadow, clock(word_cycles)) != erased) {
    return false;
  }
  return spi.read(receive, clock(2 * word_cycles)) == 0x20 &&
         spi.read(receive, clock(3 * word_cycles)) == 0x80 &&
         spi.read(receive, clock(4 * word_cycles)) == density_8_mbit;
}

std::uint8_t
exchange(SerialFlash &flash, std::uint64_t cycles, std::initializer_list<std::uint8_t> bytes) {
  std::uint8_t result{};
  flash.select(true, cycles);
  for (const auto byte : bytes) { result = flash.exchange(static_cast<std::byte>(byte), cycles); }
  flash.select(false, cycles);
  return result;
}

bool write_and_erase_flash() {
  constexpr auto page_write_cycles = 4'400'000U;
  constexpr auto page_program_end = page_write_cycles + 320'000U;
  constexpr auto page_erase_end = page_program_end + 4'000'000U;
  constexpr std::uint8_t end_value = 0x55;
  constexpr std::uint8_t wrap_value = 0xaa;
  constexpr std::uint8_t program_mask = 0xf0;
  constexpr std::uint8_t erase_page = 0xdb;
  SerialFlash flash;
  const auto send = [&flash](std::uint64_t cycles, std::initializer_list<std::uint8_t> bytes) {
    return exchange(flash, cycles, bytes);
  };
  send(0, {0x0a, 0x01, 0x20, last_byte_of_page, end_value});
  if (send(0, {0x03, 0x01, 0x20, last_byte_of_page, 0}) != erased) { return false; }
  send(0, {0x06});
  if (send(0, {0x05, 0}) != 0x02) { return false; }
  send(0, {0x0a, 0x01, 0x20, last_byte_of_page, end_value, wrap_value});
  if (send(page_write_cycles - 1, {0x05, 0}) != 0x01 || send(page_write_cycles, {0x05, 0}) != 0 ||
      send(page_write_cycles, {0x0b, 0x01, 0x20, last_byte_of_page, 0, 0}) != end_value ||
      send(page_write_cycles, {0x03, 0x01, 0x20, 0, 0}) != wrap_value) {
    return false;
  }
  send(page_write_cycles, {0x06});
  send(page_write_cycles, {0x02, 0x01, 0x20, last_byte_of_page, program_mask});
  if (send(page_program_end, {0x03, 0x01, 0x20, last_byte_of_page, 0}) !=
          (end_value & program_mask) ||
      send(page_program_end, {0x03, 0x01, 0x20, 0, 0}) != wrap_value) {
    return false;
  }
  send(page_program_end, {0x06});
  send(page_program_end, {erase_page, 0x01, 0x20, 0x08});
  if (send(page_erase_end, {0x03, 0x01, 0x20, last_byte_of_page, 0}) != erased ||
      send(page_erase_end, {0x03, 0x01, 0x20, 0, 0}) != erased) {
    return false;
  }

  constexpr std::uint8_t erase_sector = 0xd8;
  constexpr std::uint8_t last_page_of_sector = 0xff;
  constexpr auto sector_data_ready = page_erase_end + 320'000U;
  constexpr auto adjacent_data_ready = sector_data_ready + 320'000U;
  constexpr auto sector_erase_end = adjacent_data_ready + 400'000'000U;
  send(page_erase_end, {0x06});
  send(page_erase_end, {0x02, 0x01, last_page_of_sector, last_byte_of_page, end_value});
  send(sector_data_ready, {0x06});
  send(sector_data_ready, {0x02, 0x02, 0, 0, wrap_value});
  send(adjacent_data_ready, {0x06});
  send(adjacent_data_ready, {erase_sector, 0x01, 0x20, 0});
  return send(sector_erase_end - 1, {0x05, 0}) == 0x01 &&
         send(sector_erase_end, {0x03, 0x01, last_page_of_sector, last_byte_of_page, 0}) ==
             erased &&
         send(sector_erase_end, {0x03, 0x02, 0, 0, 0}) == wrap_value;
}

}

int main() {
  if (!identify_flash_with_queued_receive()) {
    std::cerr << "Queued SPI reads did not return the flash JEDEC ID\n";
    return EXIT_FAILURE;
  }
  if (!write_and_erase_flash()) {
    std::cerr << "Serial flash write enable, timing or data differ from the expected behavior\n";
    return EXIT_FAILURE;
  }
  return EXIT_SUCCESS;
}
