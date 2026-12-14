// SPDX-License-Identifier: GPL-3.0-only
#include "vi/mdma.hpp"

#include "vi/peripheral_clock.hpp"

#include <algorithm>
#include <array>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>

namespace {

using blackfin::MemoryWidth;
using sr18::PeripheralClock;

constexpr auto destination0 = 0xffc00e00U;
constexpr auto destination1 = 0xffc00e80U;
constexpr auto source1 = 0xffc00ec0U;
constexpr auto start_address = 0x04U;
constexpr auto configuration = 0x08U;
constexpr auto x_count = 0x10U;
constexpr auto x_modify = 0x14U;
constexpr auto descriptor = 0x20U;
constexpr auto irq_status = 0x28U;
constexpr auto address = 0x1000U;
constexpr auto source_samples = 0x1010U;
constexpr auto next_source_samples = 0x1018U;
constexpr auto first_scattered_sample = 0x1020U;
constexpr auto next_scattered_samples = 0x1028U;
constexpr auto gathered_samples = 0x1030U;
constexpr auto array_read = 0x4405U;
constexpr auto array_write = 0x4407U;
constexpr auto stop_read = 0x0005U;
constexpr auto stop_write_with_interrupt = 0x0087U;
constexpr auto done = 1U;
constexpr auto error = 2U;
constexpr auto fetching_and_running = 12U;
constexpr auto stream1_sic = 1U << 22U;
constexpr auto error_sic = 1U << 7U;
constexpr auto halfword = MemoryWidth::halfword;
constexpr auto word = MemoryWidth::word;

PeripheralClock clock(std::uint64_t cycles) noexcept {
  return {.cycles = cycles, .pll_divider = 3};
}

struct Memory {
  std::array<std::uint16_t, 32> values{};
  std::size_t copied_words{};

  [[nodiscard]] static auto index(std::uint32_t guest) noexcept {
    return (guest - address) / sizeof(std::uint16_t);
  }

  [[nodiscard]] static bool
  read(void *owner, std::uint32_t guest, MemoryWidth width, std::uint32_t &value) noexcept {
    auto &memory = *static_cast<Memory *>(owner);
    if (width != halfword || index(guest) >= memory.values.size()) { return false; }
    value = memory.values[index(guest)];
    return true;
  }

  [[nodiscard]] static bool
  write(void *owner, std::uint32_t guest, MemoryWidth width, std::uint32_t value) noexcept {
    auto &memory = *static_cast<Memory *>(owner);
    if (width != halfword || index(guest) >= memory.values.size()) { return false; }
    memory.values[index(guest)] = static_cast<std::uint16_t>(value);
    return true;
  }
};

bool gather_and_scatter() {
  constexpr auto linear_count = 4U;
  constexpr std::array<std::uint16_t, linear_count> expected{11, 12, 31, 32};
  sr18::Mdma dma;
  Memory memory{{source_samples,
                 0,
                 array_read,
                 2,
                 next_source_samples,
                 0,
                 stop_read,
                 2,
                 expected[0],
                 expected[1],
                 0,
                 0,
                 expected[2],
                 expected[3]}};
  const blackfin::Io access{.owner = &memory, .read = Memory::read, .write = Memory::write};
  constexpr auto before = 90U;
  constexpr auto after_gather = 300U;
  constexpr auto after_scatter = 600U;
  constexpr auto stride = sizeof(std::uint16_t);
  const auto start = clock(before);
  if (!dma.write(source1 + descriptor, word, address, start) ||
      !dma.write(source1 + x_modify, halfword, stride, start) ||
      !dma.write(destination1 + start_address, word, gathered_samples, start) ||
      !dma.write(destination1 + x_count, halfword, linear_count, start) ||
      !dma.write(destination1 + x_modify, halfword, stride, start) ||
      !dma.write(source1 + configuration, halfword, array_read, start) || dma.deadline(start) ||
      !dma.write(destination1 + configuration, halfword, stop_write_with_interrupt, start) ||
      dma.read(source1 + irq_status, halfword) != fetching_and_running) {
    return false;
  }
  if (dma.advance(start, access)) { return false; }
  auto *const gathered = memory.values.begin() + Memory::index(gathered_samples);
  if (*gathered != 0 || dma.interrupts() != 0) { return false; }
  const auto fetch = dma.deadline(start);
  if (!fetch || dma.advance(clock(*fetch), access)) { return false; }
  const auto first_beat = dma.deadline(start);
  if (!first_beat || dma.advance(clock(*first_beat), access) || *gathered != expected.front() ||
      dma.interrupts() != 0) {
    return false;
  }
  const auto end = clock(after_gather);
  constexpr auto descriptor_bytes = 16U;
  if (!dma.advance(end, access) || !std::equal(expected.begin(), expected.end(), gathered) ||
      dma.deadline(end) || dma.read(source1 + descriptor, word) != address + descriptor_bytes ||
      dma.read(destination0 + irq_status, halfword) != 0U ||
      dma.read(destination1 + irq_status, halfword) != done || dma.interrupts() != stream1_sic ||
      !dma.write(destination1 + irq_status, halfword, done, end) || dma.interrupts() != 0) {
    return false;
  }

  constexpr std::array<std::uint16_t, 8> scatter_descriptors{first_scattered_sample,
                                                             0,
                                                             array_write,
                                                             1,
                                                             next_scattered_samples,
                                                             0,
                                                             stop_write_with_interrupt,
                                                             3};
  std::ranges::copy(scatter_descriptors, memory.values.begin());
  if (!dma.write(source1 + start_address, word, gathered_samples, end) ||
      !dma.write(source1 + x_count, halfword, linear_count, end) ||
      !dma.write(destination1 + descriptor, word, address, end) ||
      !dma.write(source1 + configuration, halfword, stop_read, end) ||
      !dma.write(destination1 + configuration, halfword, array_write, end)) {
    return false;
  }
  const auto finish = clock(after_scatter);
  return dma.advance(finish, access) &&
         memory.values[Memory::index(first_scattered_sample)] == expected.front() &&
         std::equal(expected.begin() + 1,
                    expected.end(),
                    memory.values.begin() + Memory::index(next_scattered_samples)) &&
         !dma.deadline(finish) && dma.interrupts() == stream1_sic;
}

bool reject_misaligned_source() {
  sr18::Mdma dma;
  Memory memory{};
  const blackfin::Io access{.owner = &memory, .read = Memory::read, .write = Memory::write};
  const auto start = clock(0);
  if (!dma.write(source1 + start_address, word, address + 1, start) ||
      !dma.write(destination1 + start_address, word, gathered_samples, start) ||
      !dma.write(source1 + x_count, halfword, 1, start) ||
      !dma.write(destination1 + x_count, halfword, 1, start) ||
      !dma.write(source1 + configuration, halfword, stop_read, start) ||
      !dma.write(destination1 + configuration, halfword, stop_write_with_interrupt, start)) {
    return false;
  }
  constexpr auto after_transfer = 100U;
  const auto end = clock(after_transfer);
  return dma.advance(end, access) && !dma.deadline(end) &&
         dma.read(source1 + irq_status, halfword) == error &&
         dma.read(destination1 + irq_status, halfword) == 0U && dma.interrupts() == error_sic &&
         dma.write(source1 + irq_status, halfword, error, end) && dma.interrupts() == 0U;
}

bool linear_transfer_boundaries() {
  constexpr std::array<std::uint16_t, 4> samples{11, 12, 31, 32};
  constexpr auto stride = sizeof(samples.front());
  constexpr auto changed_sample = std::uint16_t{73};
  const auto start = clock(90);
  sr18::Mdma dma;
  if (!dma.write(source1 + start_address, word, source_samples, start) ||
      !dma.write(destination1 + start_address, word, gathered_samples, start) ||
      !dma.write(source1 + x_count, halfword, samples.size(), start) ||
      !dma.write(destination1 + x_count, halfword, samples.size(), start) ||
      !dma.write(source1 + x_modify, halfword, stride, start) ||
      !dma.write(destination1 + x_modify, halfword, stride, start) ||
      !dma.write(source1 + configuration, halfword, stop_read, start) ||
      !dma.write(destination1 + configuration, halfword, stop_write_with_interrupt, start)) {
    return false;
  }

  const auto copy = [](void *owner, sr18::Mdma::RamCopy transfer) noexcept {
    auto &memory = *static_cast<Memory *>(owner);
    const auto words = transfer.bytes / stride;
    memory.copied_words += words;
    std::ranges::copy_n(memory.values.begin() + Memory::index(transfer.source),
                        static_cast<std::ptrdiff_t>(words),
                        memory.values.begin() + Memory::index(transfer.destination));
    return true;
  };
  Memory memory;
  auto *const source_begin = memory.values.begin() + Memory::index(source_samples);
  std::ranges::copy(samples, source_begin);
  auto *const gathered = memory.values.begin() + Memory::index(gathered_samples);
  const blackfin::Io access{.owner = &memory, .read = Memory::read, .write = Memory::write};
  const auto first = dma.deadline(start);
  const auto transfer = dma.linear_transfer(start);
  if (!first || !transfer || dma.advance(clock(*first - 1), access, copy) || *gathered != 0 ||
      dma.advance(clock(transfer->completion - 1), access, copy) ||
      memory.copied_words != samples.size() - 1 ||
      !std::equal(samples.begin(), samples.end() - 1, gathered) ||
      gathered[samples.size() - 1] != 0 || dma.interrupts() != 0 ||
      dma.deadline(clock(transfer->completion - 1)) != transfer->completion) {
    return false;
  }

  // A CPU write between beats must be visible when the final word is read.
  source_begin[samples.size() - 1] = changed_sample;
  const auto end = clock(transfer->completion);
  return dma.advance(end, access, copy) && gathered[samples.size() - 1] == changed_sample &&
         !dma.deadline(end) && dma.interrupts() == stream1_sic;
}

}

int main() {
  if (!gather_and_scatter() || !reject_misaligned_source() || !linear_transfer_boundaries()) {
    std::cerr << "Incorrect MDMA descriptor transfer, status or interrupt\n";
    return EXIT_FAILURE;
  }
  return EXIT_SUCCESS;
}
