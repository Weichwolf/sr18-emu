// SPDX-License-Identifier: GPL-3.0-only
#include "board.hpp"

#include "boot.hpp"
#include "dma2.hpp"
#include "little_endian.hpp"
#include "midi.hpp"
#include "peripheral_clock.hpp"
#include "spi.hpp"
#include "sport.hpp"
#include "timers.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <blackfin/core.hpp>
#include <blackfin/memory.hpp>
#include <charconv>
#include <cstddef>
#include <cstdint>
#include <format>
#include <limits>
#include <optional>
#include <ostream>
#include <ranges>
#include <span>
#include <vector>

namespace sr18 {
namespace {

using blackfin::MemoryWidth;

constexpr std::uint32_t pll_control = 0xffc00000;
constexpr std::uint32_t pll_divider = 0xffc00004;
constexpr std::uint32_t chip_id = 0xffc00014;
constexpr std::uint32_t bf531_chip_id = 0x027a50cb;
constexpr std::uint32_t sic_interrupt_mask = 0xffc0010c;
constexpr std::uint32_t sic_assignment0 = 0xffc00110;
constexpr std::uint32_t sic_assignment1 = 0xffc00114;
constexpr std::uint32_t sic_assignment2 = 0xffc00118;
constexpr std::uint32_t sic_status = 0xffc00120;
constexpr std::uint32_t sic_wakeup = 0xffc00124;
constexpr std::uint32_t sic_assignment0_reset = 0x10000000;
constexpr std::uint32_t sic_assignment1_reset = 0x33322221;
constexpr std::uint32_t sic_assignment2_reset = 0x66655444;
constexpr std::uint32_t pll_wakeup_enable = 1U;
constexpr std::uint32_t pll_ctl_reset = 0x1400;
constexpr std::uint32_t pll_div_reset = 0x0005;
constexpr std::uint32_t pll_clock_selection = 0x7e01;
constexpr std::uint32_t sic_wakeup_reset = 0xffffffff;
constexpr std::uint32_t dma_error_source = 1U << 7U;
constexpr std::uint32_t dma2_source = 1U << 10U;
constexpr unsigned sic_assignment_stride = 4;
constexpr unsigned sic_sources_per_assignment = 8;
constexpr unsigned sic_assignment_field_bits = 4;
constexpr unsigned sic_assignment_mask = 0xf;
constexpr unsigned first_ivg = 7;
constexpr unsigned last_ivg = 15;
constexpr std::uint32_t gpio_base = 0xffc00700;
constexpr std::uint32_t gpio_direction = 0xffc00730;
constexpr std::uint32_t gpio_polarity = 0xffc00734;
constexpr std::uint32_t gpio_edge = 0xffc00738;
constexpr std::uint32_t gpio_both = 0xffc0073c;
constexpr std::uint32_t gpio_input_enable = 0xffc00740;
constexpr std::uint16_t sr18_model_select = 1U << 9U;
constexpr std::uint32_t dma5_configuration = 0xffc00d48;
constexpr std::uint32_t data_test_command = 0xffe00300;
constexpr std::uint32_t instruction_test_command = 0xffe01300;
constexpr std::uint32_t ebiu_amgctl = 0xffc00a00;
constexpr std::uint32_t ebiu_ambctl0 = 0xffc00a04;
constexpr std::uint32_t ebiu_ambctl1 = 0xffc00a08;
constexpr std::uint32_t ebiu_sdgctl = 0xffc00a10;
constexpr std::uint32_t ebiu_sdbctl = 0xffc00a14;
constexpr std::uint32_t ebiu_sdrrc = 0xffc00a18;

constexpr std::uint32_t panel_data_latch = 0x20306000;
constexpr std::uint32_t panel_scan_latch = 0x2030a000;
constexpr std::uint32_t panel_inputs = 0x2030c000;

constexpr std::uint32_t data_sram = 0xff804000;
constexpr std::uint32_t instruction_bank_b = 0xffa10000;
constexpr std::uint32_t scratchpad = 0xffb00000;
constexpr std::size_t l1_bank_size = std::size_t{16} * 1024;
constexpr std::size_t scratchpad_size = std::size_t{4} * 1024;

constexpr bool in_instruction_ram(std::uint32_t address) noexcept {
  return address - application_entry < l1_bank_size || address - instruction_bank_b < l1_bank_size;
}

bool overlaps(blackfin::MappedRange range, std::uint32_t address, std::uint64_t end) noexcept {
  return address < end && range.first < range.end && address < range.end && range.first < end;
}

enum class FlagWrite : std::uint8_t { assign, clear, set, toggle };

struct FlagRegister {
  std::size_t group;
  FlagWrite action;
};

std::optional<FlagRegister> flag_register(std::uint32_t address, MemoryWidth width) noexcept {
  constexpr auto register_stride = 4U;
  constexpr auto group_stride = 16U;
  if (width != MemoryWidth::halfword || address < gpio_base || address >= gpio_direction ||
      (address - gpio_base) % register_stride != 0) {
    return std::nullopt;
  }
  const auto offset = address - gpio_base;
  return FlagRegister{.group = offset / group_stride,
                      .action = static_cast<FlagWrite>((offset % group_stride) / register_stride)};
}

void write_flag(std::uint16_t &flag, FlagWrite action, std::uint16_t value) noexcept {
  switch (action) {
    case FlagWrite::assign: flag = value; break;
    case FlagWrite::clear: flag = static_cast<std::uint16_t>(flag & ~value); break;
    case FlagWrite::set: flag |= value; break;
    case FlagWrite::toggle: flag ^= value; break;
  }
}
}

Board::Board(const BootOptions &options)
    : memory_{Region{.base = 0,
                     .code = true,
                     .data = true,
                     .bytes = std::vector<std::byte>(sdram_size)},
              Region{.base = data_sram,
                     .code = false,
                     .data = true,
                     .bytes = std::vector<std::byte>(l1_bank_size)},
              Region{.base = application_entry,
                     .code = true,
                     .data = false,
                     .bytes = std::vector<std::byte>(l1_bank_size)},
              Region{.base = instruction_bank_b,
                     .code = true,
                     .data = false,
                     .bytes = std::vector<std::byte>(l1_bank_size)},
              Region{.base = scratchpad,
                     .code = false,
                     .data = true,
                     .bytes = std::vector<std::byte>(scratchpad_size)}},
      pll_divider_register_{
          .address = pll_divider, .width = MemoryWidth::halfword, .value = pll_div_reset},
      sic_mask_register_{.address = sic_interrupt_mask, .width = MemoryWidth::word},
      registers_{
          Register{.address = pll_control, .width = MemoryWidth::halfword, .value = pll_ctl_reset},
          Register{.address = sic_assignment0,
                   .width = MemoryWidth::word,
                   .value = sic_assignment0_reset},
          Register{.address = sic_assignment1,
                   .width = MemoryWidth::word,
                   .value = sic_assignment1_reset},
          Register{.address = sic_assignment2,
                   .width = MemoryWidth::word,
                   .value = sic_assignment2_reset},
          Register{.address = sic_wakeup, .width = MemoryWidth::word, .value = sic_wakeup_reset},
          Register{.address = gpio_direction, .width = MemoryWidth::halfword},
          Register{.address = gpio_polarity, .width = MemoryWidth::halfword},
          Register{.address = gpio_edge, .width = MemoryWidth::halfword},
          Register{.address = gpio_both, .width = MemoryWidth::halfword},
          Register{.address = gpio_input_enable, .width = MemoryWidth::halfword},
          Register{.address = dma5_configuration, .width = MemoryWidth::halfword},
          Register{.address = data_test_command, .width = MemoryWidth::word},
          Register{.address = instruction_test_command, .width = MemoryWidth::word},
          Register{.address = ebiu_amgctl, .width = MemoryWidth::halfword},
          Register{.address = ebiu_ambctl0, .width = MemoryWidth::word},
          Register{.address = ebiu_ambctl1, .width = MemoryWidth::word},
          Register{.address = ebiu_sdgctl, .width = MemoryWidth::word},
          Register{.address = ebiu_sdbctl, .width = MemoryWidth::halfword},
          Register{.address = ebiu_sdrrc, .width = MemoryWidth::halfword}},
      sound_rom_(options.sound_rom),
      panel_input_(options.panel_input),
      midi_input_(options.midi_input.begin(), options.midi_input.end()),
      spi_(options.flash_image),
      trace_(options.trace),
      sport_out_(options.sport_out),
      midi_out_(options.midi_out),
      midi_output_(options.midi_output),
      sport_output_(options.sport_output) {
  ram_.reserve(memory_.size());
  for (auto &region : memory_ | std::views::reverse) {
    // Firmware initializes SP in the scratchpad. Probe it before the other
    // disjoint RAM windows on native loads and stores.
    if (region.data) {
      // Only the SDRAM data window can overlap the instruction write watch.
      const blackfin::MappedRange *range{};
      if (region.base == data_sram) { range = &dma_sram_; }
      if (region.base == 0) { range = &dma_sdram_; }
      ram_.push_back({.first = region.base,
                      .bytes = region.bytes,
                      .notify_writes = region.base < sdram_size,
                      .access_range = range});
    }
  }
}

std::span<const std::byte> Board::flash_image() noexcept {
  return spi_.flash_image(peripheral_clock());
}

void Board::write_memory_snapshot(std::ostream &output) {
  if (dma_first_beat_) { advance_mdma(); }
  for (const auto &region : memory_) {
    std::array<std::byte, 8> header;
    write_little(std::span(header).first<4>(), region.base);
    write_little(std::span(header).last<4>(), static_cast<std::uint32_t>(region.bytes.size()));
    output.write(reinterpret_cast<const char *>(header.data()),
                 static_cast<std::streamsize>(header.size()));
    output.write(reinterpret_cast<const char *>(region.bytes.data()),
                 static_cast<std::streamsize>(region.bytes.size()));
  }
}

std::span<std::byte> Board::memory(AccessRange range, bool loader) {
  for (auto &region : memory_) {
    const auto offset = static_cast<std::size_t>(range.address - region.base);
    if ((loader || region.data) && offset < region.bytes.size() &&
        range.size <= region.bytes.size() - offset) {
      return std::span(region.bytes).subspan(offset, range.size);
    }
  }
  return {};
}

std::span<std::byte> Board::loader_memory(std::uint32_t address, std::size_t size) {
  if (address < code_prefix && sdram_version_ != 0) { ++sdram_version_; }
  if (in_instruction_ram(address) && instruction_bank_version_ != 0) {
    ++instruction_bank_version_;
  }
  return memory({.address = address, .size = size}, true);
}

std::span<const std::byte> Board::instructions(std::uint32_t address) const noexcept {
  for (const auto &region : memory_) {
    const auto offset = static_cast<std::size_t>(address - region.base);
    if (region.code && offset < region.bytes.size()) {
      return std::span(region.bytes).subspan(offset);
    }
  }
  return {};
}

const std::uint64_t *Board::instruction_bank_version(std::uint32_t address,
                                                     std::size_t size) const noexcept {
  if (address < code_prefix && size <= code_prefix - address) { return &sdram_version_; }
  return in_instruction_ram(address) ? &instruction_bank_version_ : nullptr;
}

bool Board::deferred_dma_writes(std::uint32_t address, std::uint64_t end) const noexcept {
  return overlaps(deferred_code_write_, address, end);
}

void Board::prepare_instruction_fetch(std::uint32_t address, std::uint64_t end) {
  if (!deferred_dma_writes(address, end)) { return; }
  // Apply each due write before the caller checks or compiles instruction bytes.
  // Restore the per-beat schedule while the core can fetch from the destination.
  advance_mdma();
  exact_code_dma_ = true;
}

void Board::invalidate_instructions() noexcept {
  if (!instruction_write_) {
    instruction_write_ = true;
    core_->request_yield();
  }
}

void Board::observe_instruction_write(MemoryWidth width, std::uint32_t address) noexcept {
  if (address < code_prefix && sdram_version_ != 0) { ++sdram_version_; }
  const bool instruction_ram = in_instruction_ram(address);
  if (instruction_ram && instruction_bank_version_ != 0) { ++instruction_bank_version_; }
  if (instruction_ram || instruction_window_.overlaps(address, width)) {
    invalidate_instructions();
  }
}

Board::Register *Board::find_register(std::uint32_t address, MemoryWidth width) {
  if (address == pll_divider_register_.address && width == pll_divider_register_.width) {
    return &pll_divider_register_;
  }
  if (address == sic_mask_register_.address && width == sic_mask_register_.width) {
    return &sic_mask_register_;
  }
  for (auto &reg : registers_) {
    if (reg.address == address && reg.width == width) { return &reg; }
  }
  return nullptr;
}

PeripheralClock Board::peripheral_clock() noexcept {
  return {.cycles = core_->progress().cycles, .pll_divider = pll_divider_register_.value};
}

std::uint16_t Board::read_flags(std::size_t group) noexcept {
  const auto value = gpio_flags_[group];
  if (group != 0) { return value; }
  const auto direction = find_register(gpio_direction, MemoryWidth::halfword)->value;
  const auto input_enable = find_register(gpio_input_enable, MemoryWidth::halfword)->value;
  return static_cast<std::uint16_t>(value | (sr18_model_select & input_enable & ~direction));
}

std::uint8_t Board::read_panel_columns() noexcept {
  const auto cycle = core_->progress().cycles;
  while (!panel_input_.empty() && panel_input_.front().cycle <= cycle) {
    const auto &contact = panel_input_.front();
    const auto column = static_cast<std::uint8_t>(1U << contact.column);
    auto &row = panel_contacts_[contact.row];
    row = contact.closed ? static_cast<std::uint8_t>(row | column)
                         : static_cast<std::uint8_t>(row & ~column);
    panel_input_ = panel_input_.subspan(1);
  }
  // The scan latch selects rows on bits 2 through 7. Closed contacts pull columns low.
  constexpr auto released_columns = std::uint8_t{0xff};
  auto columns = released_columns;
  for (std::size_t row = 0; row < panel_contacts_.size(); ++row) {
    if ((panel_scan_ & (1U << (row + 2))) != 0) {
      columns = static_cast<std::uint8_t>(columns & ~panel_contacts_[row]);
    }
  }
  return columns;
}

std::optional<std::uint64_t> Board::midi_deadline() const noexcept {
  const auto transmit = uart_.deadline();
  if (!midi_input_.empty() && (!transmit || midi_input_.front().cycle < *transmit)) {
    return midi_input_.front().cycle;
  }
  return transmit;
}

std::optional<std::uint64_t> Board::peripheral_deadline() noexcept {
  if (!peripheral_deadline_dirty_) { return next_peripheral_; }

  auto next = sport_.front().transmit_deadline();
  if (const auto timer = timers_.deadline(); timer && (!next || *timer < *next)) { next = timer; }
  if (const auto midi = midi_deadline(); midi && (!next || *midi < *next)) { next = midi; }
  next_non_mdma_ = next;
  update_mdma_deadline();
  return next_peripheral_;
}

void Board::update_mdma_deadline() noexcept {
  next_peripheral_ = next_non_mdma_;
  const auto clock = peripheral_clock();
  auto dma = mdma_.deadline(clock);
  dma_first_beat_.reset();
  dma_sdram_ = {};
  dma_sram_ = {};
  deferred_code_write_ = {};
  if (trace_ == nullptr && dma) {
    const auto transfer = mdma_.linear_transfer(clock);
    if (transfer && can_copy_dma(transfer->copy)) {
      const auto [from, to, bytes] = transfer->copy;
      const blackfin::MappedRange source{.first = from, .end = from + bytes};
      const blackfin::MappedRange destination{.first = to, .end = to + bytes};
      const bool writes_sdram = to < sdram_size;
      if (!writes_sdram || (!exact_code_dma_ &&
                            !overlaps(instruction_window_, destination.first, destination.end))) {
        dma_first_beat_ = dma;
        dma_sdram_ = writes_sdram ? destination : source;
        dma_sram_ = writes_sdram ? source : destination;
        if (writes_sdram) { deferred_code_write_ = destination; }
        dma = transfer->completion;
      }
    }
  }
  if (dma && (!next_peripheral_ || *dma < *next_peripheral_)) { next_peripheral_ = dma; }
  peripheral_deadline_dirty_ = false;
}

std::optional<std::uint64_t>
Board::execution_deadline(std::optional<std::uint64_t> stop_cycle) noexcept {
  const auto next = peripheral_deadline();
  if (stop_cycle && (!next || *stop_cycle < *next)) { return stop_cycle; }
  return next;
}

std::uint32_t Board::peripheral_interrupts() const noexcept {
  return timers_.interrupts() | mdma_.interrupts() | uart_.interrupts() |
         (dma2_.done() ? dma2_source : 0U) | (dma2_.error() ? dma_error_source : 0U);
}

void Board::forward_peripheral_interrupts() {
  const auto mask = sic_mask_register_.value;
  const auto active = peripheral_interrupts() & mask;
  auto newly_active = active & ~forwarded_interrupts_;
  forwarded_interrupts_ = active;
  while (newly_active != 0U) {
    const auto source = static_cast<unsigned>(std::countr_zero(newly_active));
    newly_active &= ~(1U << source);
    const auto register_offset = (source / sic_sources_per_assignment) * sic_assignment_stride;
    auto *const assignment = find_register(sic_assignment0 + register_offset, MemoryWidth::word);
    const auto offset = (source % sic_sources_per_assignment) * sic_assignment_field_bits;
    const auto ivg = first_ivg + ((assignment->value >> offset) & sic_assignment_mask);
    if (ivg <= last_ivg) { core_->latch_interrupt(static_cast<std::uint8_t>(ivg)); }
  }
}

void Board::pump_audio(PeripheralClock clock) {
  auto &port = sport_.front();
  while (true) {
    if (const auto data = dma2_.front(); data && port.can_transmit(dma2_.width())) {
      port.enqueue(*data, clock);
      dma2_.pop();
      continue;
    }
    const auto next = dma2_.next_read();
    if (!next) { break; }
    sync_dma_memory(next->address, next->width);
    const auto size = static_cast<std::size_t>(next->width);
    const auto bytes = memory({.address = next->address, .size = size}, false);
    if (next->address % size != 0 || bytes.empty()) {
      dma2_.fail();
      break;
    }
    const auto value = read_little(bytes);
    trace_access('D', next->width, next->address, value);
    dma2_.prefetch(value);
  }
  forward_peripheral_interrupts();
}

void Board::advance_timers() {
  peripheral_deadline_dirty_ = true;
  timers_.advance(peripheral_clock());
  forward_peripheral_interrupts();
}

void Board::advance_uart() {
  peripheral_deadline_dirty_ = true;
  if (!midi_deadline()) { return; }
  auto clock = peripheral_clock();
  const auto now = clock.cycles;
  while (const auto next = midi_deadline()) {
    if (*next > now) { break; }
    clock.cycles = *next;
    if (const auto byte = uart_.service(clock)) {
      if (trace_ != nullptr) {
        *trace_ << std::format("MIDI-TX {} {:02x}\n", byte->cycle, byte->value);
      }
      if (midi_out_ != nullptr) { *midi_out_ << std::format("{} {}\n", byte->cycle, byte->value); }
      if (midi_output_.emit != nullptr) { midi_output_.emit(midi_output_.owner, *byte); }
    }
    if (!midi_input_.empty() && midi_input_.front().cycle == *next) {
      uart_.receive(midi_input_.front().value);
      midi_input_.pop_front();
    }
    forward_peripheral_interrupts();
  }
}

void Board::advance_peripherals() {
  const auto next = peripheral_deadline();
  if (!next) { return; }
  const auto now = core_->progress().cycles;
  if (*next > now) { return; }

  // Memory DMA only touches RAM and the sound ROM. Keep other deadlines
  // across its beats, but preserve service order on a tie or CPU overshoot.
  if (!next_non_mdma_ || *next_non_mdma_ > now) {
    advance_mdma();
    update_mdma_deadline();
    return;
  }

  advance_timers();
  advance_mdma();
  advance_audio();
  advance_uart();
}

std::span<std::byte> Board::dma_memory(std::uint32_t address, MemoryWidth width) {
  if (address - scratchpad < scratchpad_size) { return {}; }
  return memory({.address = address, .size = static_cast<std::size_t>(width)}, true);
}

bool Board::can_copy_dma(Mdma::RamCopy copy) noexcept {
  const auto [source, destination, bytes] = copy;
  const auto in_sram = [bytes](std::uint32_t at) {
    return at >= data_sram && std::uint64_t{at} + bytes <= data_sram + l1_bank_size;
  };
  // The SDRAM code prefix uses bank-version invalidation for each write.
  return (std::uint64_t{source} + bytes <= sdram_size && in_sram(destination)) ||
         (in_sram(source) && destination >= code_prefix &&
          std::uint64_t{destination} + bytes <= sdram_size);
}

void Board::sync_dma_memory(std::uint32_t address, MemoryWidth width) {
  const auto now = core_->progress().cycles;
  if (dma_first_beat_ && *dma_first_beat_ <= now &&
      (dma_sdram_.overlaps(address, width) || dma_sram_.overlaps(address, width))) {
    const bool was_dirty = peripheral_deadline_dirty_;
    advance_mdma();
    dma_first_beat_ = mdma_.deadline(peripheral_clock());
    if (dma_first_beat_ && next_peripheral_ && now < *next_peripheral_) {
      // A prefix leaves the scheduled completion and other deadlines intact.
      peripheral_deadline_dirty_ = was_dirty;
    }
  }
}

void Board::advance_mdma() {
  peripheral_deadline_dirty_ = true;
  const auto clock = peripheral_clock();
  if (!mdma_.deadline(clock)) { return; }
  const blackfin::Io access{.owner = this,
                            .read =
                                [](void *owner, auto address, auto width, auto &value) noexcept {
                                  auto &board = *static_cast<Board *>(owner);
                                  const auto bytes = board.dma_memory(address, width);
                                  if (bytes.empty()) {
                                    return board.sound_rom_.read(address, width, value);
                                  }
                                  value = read_little(bytes);
                                  return true;
                                },
                            .write =
                                [](void *owner, auto address, auto width, auto value) noexcept {
                                  auto &board = *static_cast<Board *>(owner);
                                  const auto bytes = board.dma_memory(address, width);
                                  if (bytes.empty()) { return false; }
                                  write_little(bytes, value);
                                  board.observe_instruction_write(width, address);
                                  return true;
                                }};
  // Only completion and error events can add an interrupt during a transfer.
  const auto copy = [](void *owner, Mdma::RamCopy transfer) noexcept {
    if (!can_copy_dma(transfer)) { return false; }
    const auto [source, destination, bytes] = transfer;
    auto &board = *static_cast<Board *>(owner);
    if (overlaps(board.instruction_window_, destination, std::uint64_t{destination} + bytes)) {
      return false;
    }
    const auto from = board.memory({.address = source, .size = bytes}, false);
    const auto to = board.memory({.address = destination, .size = bytes}, false);
    std::ranges::copy(from, to.begin());
    return true;
  };
  if (mdma_.advance(clock, access, dma_first_beat_ ? +copy : nullptr)) {
    forward_peripheral_interrupts();
  }
}

void Board::advance_audio() {
  peripheral_deadline_dirty_ = true;
  auto &port = sport_.front();
  if (!port.transmit_deadline()) { return; }
  const auto clock = peripheral_clock();
  while (const auto deadline = port.transmit_deadline()) {
    if (*deadline > clock.cycles) { break; }
    const PeripheralClock event{.cycles = *deadline, .pll_divider = clock.pll_divider};
    const auto words = port.complete_transmit(event);
    if (words) {
      const auto write_words = [&](std::ostream &out) {
        out << "TX0 " << event.cycles << ' ' << words->primary;
        if (words->secondary) { out << ' ' << *words->secondary; }
        out << '\n';
      };
      if (trace_ != nullptr) { write_words(*trace_); }
      if (sport_out_ != nullptr) { write_words(*sport_out_); }
      if (sport_output_.emit != nullptr) {
        sport_output_.emit(
            sport_output_.owner,
            {.cycle = event.cycles, .primary = words->primary, .secondary = words->secondary});
      }
    }
    pump_audio(event);
  }
}

bool Board::write_timer(MemoryWidth width, std::uint32_t address, std::uint32_t value) {
  advance_timers();
  if (!timers_.write(address, width, value, peripheral_clock())) { return false; }
  trace_access('W', width, address, value);
  forward_peripheral_interrupts();
  if (timers_.deadline()) { core_->request_yield(); }
  return true;
}

bool Board::write_audio(MemoryWidth width, std::uint32_t address, std::uint32_t value) {
  const auto port = Sport::port(address);
  const bool shares_dma = !port || *port == 0;
  if (shares_dma) { advance_audio(); }
  const auto clock = peripheral_clock();
  const auto stored =
      port ? sport_[*port].write(address, width, clock, value) : dma2_.write(address, width, value);
  if (!stored) { return false; }
  trace_access('W', width, address, value);
  if (shares_dma) {
    pump_audio(clock);
    if (sport_.front().transmit_deadline()) { core_->request_yield(); }
  }
  return true;
}

bool Board::write_mdma(MemoryWidth width, std::uint32_t address, std::uint32_t value) {
  advance_mdma();
  const auto clock = peripheral_clock();
  if (!mdma_.write(address, width, value, clock)) { return false; }
  exact_code_dma_ = false;
  forward_peripheral_interrupts();
  if (mdma_.deadline(clock)) { core_->request_yield(); }
  trace_access('W', width, address, value);
  return true;
}

bool Board::read_mdma(MemoryWidth width, std::uint32_t address, std::uint32_t &value) {
  advance_mdma();
  const auto result = mdma_.read(address, width);
  if (!result) { return false; }
  value = *result;
  trace_access('R', width, address, value);
  return true;
}

bool Board::read_uart(MemoryWidth width, std::uint32_t address, std::uint32_t &value) {
  if (width != MemoryWidth::halfword) { return false; }
  advance_uart();
  value = uart_.read(address);
  forward_peripheral_interrupts();
  trace_access('R', width, address, value);
  return true;
}

bool Board::write_uart(MemoryWidth width, std::uint32_t address, std::uint32_t value) {
  if (width != MemoryWidth::halfword) { return false; }
  advance_uart();
  if (!uart_.write(address, peripheral_clock(), static_cast<std::uint8_t>(value))) { return false; }
  forward_peripheral_interrupts();
  if (uart_.deadline()) { core_->request_yield(); }
  trace_access('W', width, address, value);
  return true;
}

void Board::trace_access(char direction,
                         MemoryWidth width,
                         std::uint32_t address,
                         std::uint32_t value) {
  if (trace_ == nullptr) { return; }
  constexpr auto hexadecimal = 16;
  constexpr std::size_t record_capacity = 4 + 8 + 1 + 8 + 1;
  std::array<char, record_capacity> record;
  auto *cursor = record.data();
  auto *const end = record.data() + record.size();
  *cursor++ = direction;
  *cursor++ = ' ';
  *cursor++ = static_cast<char>('0' + static_cast<unsigned>(width));
  *cursor++ = ' ';
  cursor = std::to_chars(cursor, end, address, hexadecimal).ptr;
  *cursor++ = ' ';
  cursor = std::to_chars(cursor, end, value, hexadecimal).ptr;
  *cursor++ = '\n';
  trace_->write(record.data(), cursor - record.data());
}

bool Board::read(MemoryWidth width, std::uint32_t address, std::uint32_t &value) {
  if (address == chip_id && width == MemoryWidth::word) {
    value = bf531_chip_id;
  } else if (width == MemoryWidth::halfword && Spi::contains(address)) {
    value = spi_.read(address, peripheral_clock());
  } else if (auto bytes =
                 memory({.address = address, .size = static_cast<std::size_t>(width)}, false);
             !bytes.empty()) {
    sync_dma_memory(address, width);
    value = read_little(bytes);
  } else if (address == panel_inputs && width == MemoryWidth::byte) {
    value = read_panel_columns();
  } else if (address == sic_status && width == MemoryWidth::word) {
    advance_peripherals();
    value = peripheral_interrupts();
  } else if (const auto flag = flag_register(address, width)) {
    value = read_flags(flag->group);
  } else if (Timers::contains(address)) {
    advance_timers();
    const auto result = timers_.read(address, width, peripheral_clock());
    if (!result) { return false; }
    value = *result;
  } else if (Uart::contains(address)) {
    return read_uart(width, address, value);
  } else if (const auto port = Sport::port(address)) {
    if (*port == 0) { advance_audio(); }
    const auto result = sport_[*port].read(address, width, peripheral_clock());
    if (!result) { return false; }
    value = *result;
  } else if (Dma2::contains(address)) {
    advance_audio();
    const auto result = dma2_.read(address, width);
    if (!result) { return false; }
    value = *result;
  } else if (Mdma::contains(address)) {
    return read_mdma(width, address, value);
  } else if (const auto *reg = find_register(address, width)) {
    value = reg->value;
  } else if (!sound_rom_.read(address, width, value)) {
    return false;
  }
  trace_access('R', width, address, value);
  return true;
}

void Board::write_register(Register &reg, std::uint32_t value) {
  const auto previous = reg.value;
  if (reg.address == pll_divider && previous != value && dma_first_beat_) { advance_mdma(); }
  reg.value = value;
  if (reg.address == pll_control && ((previous ^ value) & pll_clock_selection) != 0) {
    pll_pending_ = true;
  }
  if (reg.address == pll_divider && previous != value) {
    peripheral_deadline_dirty_ = true;
    if (mdma_.deadline(peripheral_clock())) { core_->request_yield(); }
  }
}

bool Board::write(MemoryWidth width, std::uint32_t address, std::uint32_t value) {
  if (auto bytes = memory({.address = address, .size = static_cast<std::size_t>(width)}, false);
      !bytes.empty()) {
    sync_dma_memory(address, width);
    write_little(bytes, value);
    observe_instruction_write(width, address);
  } else if (const auto flag = flag_register(address, width)) {
    write_flag(gpio_flags_[flag->group], flag->action, static_cast<std::uint16_t>(value));
  } else if (Timers::contains(address)) {
    return write_timer(width, address, value);
  } else if (Uart::contains(address)) {
    return write_uart(width, address, value);
  } else if (width == MemoryWidth::halfword && Spi::contains(address)) {
    spi_.write(address, peripheral_clock(), static_cast<std::uint16_t>(value));
  } else if (Dma2::contains(address) || Sport::port(address)) {
    return write_audio(width, address, value);
  } else if (Mdma::contains(address)) {
    return write_mdma(width, address, value);
  } else if (width == MemoryWidth::byte && address == panel_data_latch) {
    panel_data_ = static_cast<std::uint8_t>(value);
  } else if (width == MemoryWidth::byte && address == panel_scan_latch) {
    panel_scan_ = static_cast<std::uint8_t>(value);
  } else if (auto *reg = find_register(address, width)) {
    write_register(*reg, value);
  } else if ((width != MemoryWidth::word || (address != chip_id && address != sic_status)) &&
             !sound_rom_.write(address, width, value)) {
    return false;
  }
  trace_access('W', width, address, value);
  if (address == sic_interrupt_mask) { advance_timers(); }
  return true;
}

bool Board::synchronize(blackfin::Synchronization kind) {
  if (trace_ != nullptr) {
    *trace_ << (kind == blackfin::Synchronization::core ? "CSYNC\n" : "SSYNC\n");
  }
  return true;
}

blackfin::Memory Board::memory_binding() const {
  return trace_ == nullptr ? blackfin::Memory::fixed_mapped(ram_) : blackfin::Memory::external();
}

blackfin::Io Board::io() noexcept {
  static constexpr auto always = std::numeric_limits<std::uint64_t>::max();
  const std::array views{
      blackfin::RegisterRead{},
      blackfin::RegisterRead{.address = Spi::status_address,
                             .value = &spi_.status_value(),
                             .valid_until = &spi_.status_deadline()},
      blackfin::RegisterRead{.address = chip_id, .value = &bf531_chip_id, .valid_until = &always}};
  return {.owner = this,
          .read =
              [](void *owner, auto address, auto width, auto &value) noexcept {
                return static_cast<Board *>(owner)->read(width, address, value);
              },
          .write =
              [](void *owner, auto address, auto width, auto value) noexcept {
                return static_cast<Board *>(owner)->write(width, address, value);
              },
          .synchronize =
              [](void *owner, auto kind) noexcept {
                return static_cast<Board *>(owner)->synchronize(kind);
              },
          .on_mapped_write =
              [](void *owner, auto address, auto width) noexcept {
                static_cast<Board *>(owner)->observe_instruction_write(width, address);
              },
          .register_reads = trace_ == nullptr ? views : std::array<blackfin::RegisterRead, 3>{},
          .mapped_write_range = &watched_,
          .before_mapped_access =
              [](void *owner, auto address, auto width) noexcept {
                static_cast<Board *>(owner)->sync_dma_memory(address, width);
              }};
}

void Board::set_core(blackfin::Core &core) noexcept {
  core_ = &core;
}

bool Board::queue_midi(std::span<const MidiByte> bytes) {
  if (bytes.empty()) { return true; }
  if (bytes.front().cycle <= core_->progress().cycles ||
      (!midi_input_.empty() && bytes.front().cycle < midi_input_.back().cycle) ||
      !std::ranges::is_sorted(bytes, {}, &MidiByte::cycle)) {
    return false;
  }
  midi_input_.insert(midi_input_.end(), bytes.begin(), bytes.end());
  peripheral_deadline_dirty_ = true;
  return true;
}

bool Board::wake_from_idle() {
  if (!pll_pending_ ||
      (find_register(sic_wakeup, MemoryWidth::word)->value & pll_wakeup_enable) == 0) {
    return false;
  }
  pll_pending_ = false;
  if (trace_ != nullptr) { *trace_ << "WAKE PLL\n"; }
  return true;
}

}
