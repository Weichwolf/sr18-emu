// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "peripheral_clock.hpp"

#include <array>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace sr18 {

class Mdma {
public:
  [[nodiscard]] static bool contains(std::uint32_t address) noexcept;
  [[nodiscard]] std::optional<std::uint32_t> read(std::uint32_t address,
                                                  blackfin::MemoryWidth width) const noexcept;
  bool write(std::uint32_t address,
             blackfin::MemoryWidth width,
             std::uint32_t value,
             PeripheralClock clock) noexcept;

  struct RamCopy {
    std::uint32_t source;
    std::uint32_t destination;
    std::size_t bytes;
  };

  struct LinearTransfer {
    RamCopy copy;
    std::uint64_t completion;
  };

  // A contiguous transfer without observable row boundaries or competing streams.
  [[nodiscard]] std::optional<LinearTransfer> linear_transfer(PeripheralClock clock) const noexcept;
  using CopyRam = bool (*)(void *, RamCopy) noexcept;
  // Returns true when a completed transfer or an error can assert an interrupt.
  [[nodiscard]] bool
  advance(PeripheralClock clock, const blackfin::Io &memory, CopyRam copy = nullptr) noexcept;
  [[nodiscard]] std::optional<std::uint64_t> deadline(PeripheralClock clock) const noexcept;
  [[nodiscard]] std::uint32_t interrupts() const noexcept;

private:
  enum class Side : std::uint8_t { destination, source };

  struct Channel {
    std::uint32_t start_address{};
    std::uint32_t descriptor{};
    std::uint32_t address{};
    std::uint32_t columns{};
    std::uint32_t rows{};
    std::uint16_t config{};
    std::uint16_t x_count{};
    std::uint16_t x_modify{};
    std::uint16_t y_count{};
    std::uint16_t y_modify{};
    std::uint16_t status{};
    bool running{};
    bool fetching{};

    void start(bool destination) noexcept;
    void load_work() noexcept;
    bool fetch(const blackfin::Io &memory, bool destination) noexcept;
    bool consume() noexcept;
    void stop() noexcept;
    void fail() noexcept;
    [[nodiscard]] blackfin::MemoryWidth width() const noexcept;
  };

  struct Stream {
    std::array<Channel, 2> channels{};
    std::optional<std::uint64_t> next_cycle;

    void configure(Side side, std::uint16_t value, PeripheralClock clock) noexcept;
    bool step(const blackfin::Io &memory, std::uint64_t cycle) noexcept;
    void stop() noexcept;
  };

  struct Scheduled {
    std::size_t stream;
    std::uint64_t cycle;
  };

  struct LinearBeats {
    std::uint32_t count;
    std::uint32_t bytes;
    std::uint64_t interval;
  };

  [[nodiscard]] std::optional<LinearBeats> linear_beats(std::size_t index) const noexcept;
  [[nodiscard]] std::optional<Scheduled> next_stream() const noexcept;

  std::array<Stream, 2> streams_{};
};

}
