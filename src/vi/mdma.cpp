// SPDX-License-Identifier: GPL-3.0-only
#include "mdma.hpp"

#include "peripheral_clock.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace sr18 {
namespace {

using blackfin::MemoryWidth;

constexpr auto base = 0xffc00e00U;
constexpr auto channel_window = 0x40U;
constexpr auto stream_window = 2U * channel_window;
constexpr auto start_address = 0x04U;
constexpr auto configuration = 0x08U;
constexpr auto x_count = 0x10U;
constexpr auto x_modify = 0x14U;
constexpr auto y_count = 0x18U;
constexpr auto y_modify = 0x1cU;
constexpr auto descriptor = 0x20U;
constexpr auto current_address = 0x24U;
constexpr auto irq_status = 0x28U;
constexpr auto current_x = 0x30U;
constexpr auto current_y = 0x38U;

constexpr auto enable = 1U;
constexpr auto direction = 1U << 1U;
constexpr auto size_mask = 3U << 2U;
constexpr auto halfword_size = 1U << 2U;
constexpr auto word_size = 2U << 2U;
constexpr auto two_dimensions = 1U << 4U;
constexpr auto interrupt_on_row = 1U << 5U;
constexpr auto interrupt_enable = 1U << 7U;
constexpr auto descriptor_size_mask = 0xf00U;
constexpr auto descriptor_size_shift = 8U;
constexpr auto flow_mask = 0x7000U;
constexpr auto array_flow = 0x4000U;
constexpr std::size_t max_array_words = 7;
constexpr auto done = 1U;
constexpr auto error = 1U << 1U;
constexpr auto descriptor_fetch = 1U << 2U;
constexpr auto dma_run = 1U << 3U;
constexpr auto dma_error_interrupt = 1U << 7U;
constexpr auto first_stream_interrupt = 1U << 21U;

constexpr auto startup_delay = 3U;
constexpr auto descriptor_to_data_delay = 4U;
constexpr auto read_to_write_delay = 2U;

auto stream_index(std::uint32_t address) noexcept {
  return (address - base) / stream_window;
}

auto side_index(std::uint32_t address) noexcept {
  return ((address - base) / channel_window) % 2U;
}

std::uint32_t count(std::uint16_t programmed) noexcept {
  constexpr auto full_count = 0x10000U;
  return programmed == 0 ? full_count : programmed;
}

std::uint32_t displacement(std::uint16_t raw) noexcept {
  return static_cast<std::uint32_t>(std::bit_cast<std::int16_t>(raw));
}

auto array_words(std::uint16_t config) noexcept {
  return (config & descriptor_size_mask) >> descriptor_size_shift;
}

bool valid_config(std::uint16_t config, bool destination) noexcept {
  const auto flow = config & flow_mask;
  const auto size = array_words(config);
  return (flow == 0 ? size == 0 : flow == array_flow && size != 0 && size <= max_array_words) &&
         (config & size_mask) != size_mask && ((config & direction) != 0) == destination;
}

}

bool Mdma::contains(std::uint32_t address) noexcept {
  return stream_index(address) < 2U;
}

std::optional<std::uint32_t> Mdma::read(std::uint32_t address, MemoryWidth width) const noexcept {
  if (!contains(address)) { return std::nullopt; }
  const auto &channel = streams_[stream_index(address)].channels[side_index(address)];
  const auto offset = (address - base) % channel_window;
  if (width == MemoryWidth::word) {
    switch (offset) {
      case start_address: return channel.start_address;
      case descriptor: return channel.descriptor;
      case current_address: return channel.address;
      default: return std::nullopt;
    }
  }
  if (width != MemoryWidth::halfword) { return std::nullopt; }
  switch (offset) {
    case configuration: return channel.config;
    case x_count: return channel.x_count;
    case x_modify: return channel.x_modify;
    case y_count: return channel.y_count;
    case y_modify: return channel.y_modify;
    case irq_status:
      return channel.status | (channel.running ? dma_run : 0U) |
             (channel.fetching ? descriptor_fetch : 0U);
    case current_x: return static_cast<std::uint16_t>(channel.columns);
    case current_y: return static_cast<std::uint16_t>(channel.rows);
    default: return std::nullopt;
  }
}

bool Mdma::write(std::uint32_t address,
                 MemoryWidth width,
                 std::uint32_t value,
                 PeripheralClock clock) noexcept {
  if (!contains(address)) { return false; }
  auto &stream = streams_[stream_index(address)];
  const auto side = side_index(address);
  auto &channel = stream.channels[side];
  const auto offset = (address - base) % channel_window;
  if (width == MemoryWidth::word) {
    switch (offset) {
      case start_address:
        if (!channel.running) { channel.start_address = value; }
        return true;
      case descriptor:
        if (!channel.running) { channel.descriptor = value; }
        return true;
      default: return false;
    }
  }
  if (width != MemoryWidth::halfword) { return false; }
  const auto half = static_cast<std::uint16_t>(value);
  if (offset == configuration) {
    stream.configure(static_cast<Side>(side), half, clock);
    return true;
  }
  if (offset == irq_status) {
    channel.status &= static_cast<std::uint16_t>(~(half & (done | error)));
    return true;
  }
  std::uint16_t *parameter{};
  switch (offset) {
    case x_count: parameter = &channel.x_count; break;
    case x_modify: parameter = &channel.x_modify; break;
    case y_count: parameter = &channel.y_count; break;
    case y_modify: parameter = &channel.y_modify; break;
    default: return false;
  }
  if (!channel.running) { *parameter = half; }
  return true;
}

void Mdma::Channel::start(bool destination) noexcept {
  running = (config & enable) != 0;
  fetching = running && (config & flow_mask) == array_flow;
  if (!running) { return; }
  if (!valid_config(config, destination)) {
    fail();
  } else if (!fetching) {
    load_work();
  }
}

void Mdma::Channel::load_work() noexcept {
  fetching = false;
  address = start_address;
  columns = count(x_count);
  rows = (config & two_dimensions) != 0 ? count(y_count) : 1U;
}

bool Mdma::Channel::fetch(const blackfin::Io &memory, bool destination) noexcept {
  constexpr auto high_half_shift = 16U;
  std::array<std::uint16_t, max_array_words> fields{
      static_cast<std::uint16_t>(start_address),
      static_cast<std::uint16_t>(start_address >> high_half_shift),
      config,
      x_count,
      x_modify,
      y_count,
      y_modify};
  const auto words = array_words(config);
  for (std::size_t index = 0; index < words; ++index) {
    std::uint32_t value{};
    if ((descriptor % sizeof(std::uint16_t)) != 0 ||
        !memory.read(memory.owner, descriptor, MemoryWidth::halfword, value)) {
      fail();
      return false;
    }
    fields[index] = static_cast<std::uint16_t>(value);
    descriptor += sizeof(std::uint16_t);
  }
  start_address = fields[0] | (static_cast<std::uint32_t>(fields[1]) << high_half_shift);
  config = fields[2];
  x_count = fields[3];
  x_modify = fields[4];
  y_count = fields[5];
  y_modify = fields[6];
  if ((config & enable) == 0) {
    stop();
    return true;
  }
  if (!valid_config(config, destination)) {
    fail();
    return false;
  }
  load_work();
  return true;
}

bool Mdma::Channel::consume() noexcept {
  --columns;
  const bool end_row = columns == 0;
  const bool end_work = end_row && rows == 1;
  const bool signals_done = (config & interrupt_enable) != 0 &&
                            (end_work || (end_row && (config & interrupt_on_row) != 0));
  if (signals_done) { status |= done; }
  if (end_row && !end_work) {
    --rows;
    columns = count(x_count);
    address += displacement(y_modify);
    return signals_done;
  }
  address += displacement(x_modify);
  if (end_work) {
    rows = 0;
    fetching = (config & flow_mask) == array_flow;
    running = fetching;
  }
  return signals_done;
}

void Mdma::Channel::stop() noexcept {
  running = false;
  fetching = false;
}

void Mdma::Channel::fail() noexcept {
  status |= error;
  stop();
}

MemoryWidth Mdma::Channel::width() const noexcept {
  switch (config & size_mask) {
    case word_size: return MemoryWidth::word;
    case halfword_size: return MemoryWidth::halfword;
    default: return MemoryWidth::byte;
  }
}

void Mdma::Stream::configure(Side side, std::uint16_t value, PeripheralClock clock) noexcept {
  auto &channel = channels[static_cast<std::size_t>(side)];
  if ((value & enable) == 0) {
    channel.config = value;
    stop();
    return;
  }
  if (next_cycle) {
    channel.fail();
    stop();
    return;
  }
  channel.config = value;
  auto &[destination, source] = channels;
  if (side != Side::destination || (source.config & enable) == 0) { return; }
  destination.start(true);
  source.start(false);
  if (!destination.running || !source.running) {
    stop();
    return;
  }
  next_cycle = clock.system_cycles(clock.cycles) + startup_delay + read_to_write_delay;
}

void Mdma::Stream::stop() noexcept {
  for (auto &channel : channels) { channel.stop(); }
  next_cycle.reset();
}

bool Mdma::Stream::step(const blackfin::Io &memory, std::uint64_t cycle) noexcept {
  auto &[destination, source] = channels;
  if (destination.fetching || source.fetching) {
    const bool fetch_destination = destination.fetching;
    auto &channel = fetch_destination ? destination : source;
    const auto words = array_words(channel.config);
    const auto fetched = channel.fetch(memory, fetch_destination);
    if (!fetched || !channel.running) {
      stop();
      return !fetched;
    }
    next_cycle = cycle + words + descriptor_to_data_delay;
    return false;
  }

  const auto width = source.width();
  const auto bytes = static_cast<std::uint32_t>(width);
  std::uint32_t value{};
  if (source.address % bytes != 0 || !memory.read(memory.owner, source.address, width, value)) {
    source.fail();
    stop();
    return true;
  }
  if (destination.width() != width || destination.address % bytes != 0 ||
      !memory.write(memory.owner, destination.address, width, value)) {
    destination.fail();
    stop();
    return true;
  }
  const auto source_done = source.consume();
  const auto destination_done = destination.consume();
  if (source.running && destination.running) {
    next_cycle = cycle + (width == MemoryWidth::word ? 2U : 1U);
  } else {
    next_cycle.reset();
  }
  return source_done || destination_done;
}

std::optional<Mdma::Scheduled> Mdma::next_stream() const noexcept {
  std::optional<Scheduled> next;
  for (std::size_t index = 0; index < streams_.size(); ++index) {
    const auto deadline = streams_[index].next_cycle;
    if (deadline && (!next || *deadline < next->cycle)) {
      next = Scheduled{.stream = index, .cycle = *deadline};
    }
  }
  return next;
}

std::optional<Mdma::LinearBeats> Mdma::linear_beats(std::size_t index) const noexcept {
  const auto &[destination, source] = streams_[index].channels;
  const auto width = source.width();
  const auto bytes = static_cast<std::uint32_t>(width);
  if (streams_[1 - index].next_cycle || source.fetching || destination.fetching ||
      source.rows != 1 || destination.rows != 1 || destination.width() != width ||
      source.x_modify != bytes || destination.x_modify != bytes ||
      (source.address | destination.address) % bytes != 0) {
    return std::nullopt;
  }
  return LinearBeats{.count = std::min(source.columns, destination.columns),
                     .bytes = bytes,
                     .interval = width == MemoryWidth::word ? 2U : 1U};
}

std::optional<Mdma::LinearTransfer> Mdma::linear_transfer(PeripheralClock clock) const noexcept {
  const auto next = next_stream();
  if (!next) { return std::nullopt; }
  const auto beats = linear_beats(next->stream);
  if (!beats || beats->count < 2) { return std::nullopt; }
  const auto &[destination, source] = streams_[next->stream].channels;
  return LinearTransfer{
      .copy = {.source = source.address,
               .destination = destination.address,
               .bytes = static_cast<std::size_t>(beats->count) * beats->bytes},
      .completion = clock.core_cycles(next->cycle + ((beats->count - 1) * beats->interval))};
}

bool Mdma::advance(PeripheralClock clock, const blackfin::Io &memory, CopyRam copy) noexcept {
  const auto now = clock.system_cycles(clock.cycles);
  bool signals_interrupt{};
  while (const auto next = next_stream()) {
    if (next->cycle > now) { break; }
    auto &stream = streams_[next->stream];
    if (const auto beats = copy == nullptr ? std::nullopt : linear_beats(next->stream)) {
      const auto ready = static_cast<std::uint32_t>(
          std::min<std::uint64_t>(beats->count, ((now - next->cycle) / beats->interval) + 1));
      auto &[destination, source] = stream.channels;
      if (ready > 1 && copy(memory.owner,
                            {.source = source.address,
                             .destination = destination.address,
                             .bytes = static_cast<std::size_t>(ready) * beats->bytes})) {
        const auto move_prefix = [&](Channel &channel) {
          channel.address += (ready - 1) * beats->bytes;
          channel.columns -= ready - 1;
        };
        move_prefix(source);
        move_prefix(destination);
        const auto source_done = source.consume();
        const auto destination_done = destination.consume();
        signals_interrupt = signals_interrupt || source_done || destination_done;
        if (source.running && destination.running) {
          stream.next_cycle = next->cycle + (ready * beats->interval);
        } else {
          stream.next_cycle.reset();
        }
        continue;
      }
    }
    const auto signaled = stream.step(memory, next->cycle);
    signals_interrupt = signals_interrupt || signaled;
  }
  return signals_interrupt;
}

std::optional<std::uint64_t> Mdma::deadline(PeripheralClock clock) const noexcept {
  if (const auto next = next_stream()) { return clock.core_cycles(next->cycle); }
  return std::nullopt;
}

std::uint32_t Mdma::interrupts() const noexcept {
  auto sources = 0U;
  for (std::size_t index = 0; index < streams_.size(); ++index) {
    const auto &[destination, source] = streams_[index].channels;
    const auto status = static_cast<std::uint32_t>(destination.status) | source.status;
    if ((status & done) != 0) { sources |= first_stream_interrupt << index; }
    if ((status & error) != 0) { sources |= dma_error_interrupt; }
  }
  return sources;
}

}
