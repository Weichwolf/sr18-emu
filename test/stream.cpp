// SPDX-License-Identifier: GPL-3.0-only
#include "host/linux/jack/preparation.hpp"
#include "vi/board.hpp"
#include "vi/boot.hpp"
#include "vi/little_endian.hpp"
#include "vi/midi.hpp"

#include <algorithm>
#include <array>
#include <blackfin/core.hpp>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <optional>
#include <span>

namespace {

// GNU as 2.42, -mcpu=bf531, from .text.stream in boot.s. The loader
// starts a UART receive loop that writes each byte as a SPORT0 word.
constexpr auto loader = std::to_array<std::uint8_t>(
    {0x00, 0x80, 0xa0, 0xff, 0x2c, 0x00, 0x00, 0x00, 0x00, 0x80, 0x08, 0xe1, 0x00, 0x08,
     0x48, 0xe1, 0xc0, 0xff, 0x78, 0x60, 0x80, 0xb4, 0x18, 0x60, 0x00, 0x8a, 0x09, 0xe1,
     0x00, 0x04, 0x49, 0xe1, 0xc0, 0xff, 0x88, 0xb5, 0x08, 0x60, 0x48, 0xe6, 0x12, 0x00,
     0x89, 0xa6, 0x01, 0x49, 0xfe, 0x13, 0x08, 0x95, 0x00, 0xb6, 0xfb, 0x2f});
constexpr std::array input{sr18::MidiByte{.cycle = 199, .value = 0x90},
                           sr18::MidiByte{.cycle = 512, .value = 0x3c},
                           sr18::MidiByte{.cycle = 767, .value = 0x64}};
constexpr auto final_cycle = 1536U;

struct Capture {
  std::array<sr18::SportWord, input.size()> words{};
  std::size_t count{};

  static void emit(void *owner, sr18::SportWord word) noexcept {
    auto &capture = *static_cast<Capture *>(owner);
    if (capture.count < capture.words.size()) { capture.words[capture.count] = word; }
    ++capture.count;
  }

  [[nodiscard]] sr18::SportOutput destination() noexcept { return {.owner = this, .emit = emit}; }
};

bool check_stream() {
  Capture offline;
  sr18::BootOptions options{};
  options.stop_cycle = final_cycle;
  options.midi_input = input;
  options.sport_output = offline.destination();
  const auto expected = sr18::run_application(std::as_bytes(std::span(loader)), options);
  if (!expected || expected->stop != sr18::BootStop::requested_cycle ||
      offline.count != input.size()) {
    return false;
  }

  Capture streamed;
  sr18::BootOptions streaming_options{};
  streaming_options.sport_output = streamed.destination();
  auto application = sr18::Application::create(std::as_bytes(std::span(loader)), streaming_options);
  if (!application || !application->queue_midi(std::span(input).first(1))) { return false; }
  constexpr auto first_cut = 400U;
  if (application->run_until(first_cut).stop != sr18::BootStop::requested_cycle ||
      streamed.count != 1 || application->queue_midi(std::span(input).first(1)) ||
      !application->queue_midi(std::span(input).subspan(1)) ||
      application->queue_midi(std::span(input).subspan(1, 1))) {
    return false;
  }

  constexpr std::array deadlines{411U, 431U, 512U, 544U, 630U, 766U, 767U, 768U};
  for (const auto deadline : deadlines) {
    if (application->run_until(deadline).stop != sr18::BootStop::requested_cycle) { return false; }
  }
  const auto last = application->run_until(final_cycle);
  if (last.stop != expected->stop || last.pc != expected->pc || last.cycles != expected->cycles ||
      streamed.count != input.size() || streamed.words != offline.words) {
    return false;
  }
  for (std::size_t index = 0; index < input.size(); ++index) {
    if (streamed.words[index].primary != input[index].value || streamed.words[index].secondary) {
      return false;
    }
  }
  return true;
}

bool check_live_preparation() {
  using sr18::host::jack::prepare_session;
  const auto image = std::as_bytes(std::span(loader));
  sr18::BootOptions live{};
  Capture capture;
  live.sport_output = capture.destination();
  auto practice = input;
  practice.back().value = 0;
  const auto tail = final_cycle - practice.back().cycle;
  auto session = prepare_session(image, live, practice, tail);
  if (!session || session->cycles() != 0 || capture.count != 0 || !session->queue_midi(input)) {
    return false;
  }
  const auto result = session->run_until(final_cycle, sr18::CodePreparation::prepared_only);
  if (result.stop != sr18::BootStop::requested_cycle || capture.count != input.size()) {
    return false;
  }
  Capture baseline;
  live.sport_output = baseline.destination();
  live.midi_input = input;
  auto cold = prepare_session(image, live, {}, tail);
  if (!cold || cold->run_until(final_cycle).stop != sr18::BootStop::requested_cycle ||
      baseline.count != capture.count || baseline.words != capture.words) {
    return false;
  }
  practice.back().cycle = std::numeric_limits<std::uint64_t>::max();
  if (prepare_session(image, live, practice, tail)) { return false; }
  practice.back().cycle = 1;
  return !prepare_session(image, live, practice, tail);
}

bool check_prepared_restart() {
  using sr18::BootStop;
  constexpr auto prepared_only = sr18::CodePreparation::prepared_only;
  constexpr auto entry = 0xffa08000U;
  const auto image = std::as_bytes(std::span(loader));
  Capture cold;
  sr18::BootOptions options{};
  options.midi_input = input;
  options.sport_output = cold.destination();
  auto application = sr18::Application::create(image, options);
  if (!application) { return false; }

  const auto missing = application->run_until(final_cycle, prepared_only);
  if (missing.stop != BootStop::preparation_required || missing.pc != entry ||
      missing.cycles != 0 || cold.count != 0) {
    return false;
  }
  const auto first = application->run_until(final_cycle);
  if (first.stop != BootStop::requested_cycle || cold.count != input.size() ||
      application->restart({}) || application->cycles() != first.cycles) {
    return false;
  }

  Capture restarted;
  options.sport_output = restarted.destination();
  if (!application->restart(image, options) || application->cycles() != 0) { return false; }
  const auto second = application->run_until(final_cycle, prepared_only);
  if (second.stop != first.stop || second.pc != first.pc || second.cycles != first.cycles ||
      restarted.count != cold.count || restarted.words != cold.words) {
    return false;
  }

  // Add data just after the UART loop's backward jump.
  std::array<std::uint8_t, loader.size() + 2> with_data{};
  std::ranges::copy(loader, with_data.begin());
  constexpr auto length_byte = 4;
  with_data[length_byte] += 2;
  with_data.back() = 1;
  restarted.count = 0;
  if (!application->restart(std::as_bytes(std::span(with_data)), options)) { return false; }
  const auto adjacent = application->run_until(final_cycle, prepared_only);
  if (adjacent.stop != first.stop || adjacent.pc != first.pc || adjacent.cycles != first.cycles ||
      restarted.count != cold.count || restarted.words != cold.words) {
    return false;
  }

  auto changed = loader;
  constexpr auto first_instruction_byte = 10;
  changed[first_instruction_byte] ^= 1U;
  if (!application->restart(std::as_bytes(std::span(changed)), options) ||
      application->run_until(final_cycle, prepared_only).stop != BootStop::preparation_required) {
    return false;
  }

  options.stop_before = entry + 4;
  if (!application->restart(image, options) ||
      application->run_until(final_cycle, prepared_only).stop != BootStop::preparation_required) {
    return false;
  }
  return application->run_until(final_cycle).stop == BootStop::requested_address;
}

bool check_colliding_entries(std::uint32_t stride) {
  // Chain five JUMP.L sites and branch to the final instruction itself.
  // At the larger stride, skip the unmapped gap between the L1 banks.
  constexpr std::array offsets{0U, 1U, 2U, 5U, 6U};
  constexpr std::size_t record = 14;
  constexpr auto final_flag = 0x8000U;
  constexpr auto jump_long = 0xe200U;
  constexpr auto deadline = 64U;
  std::array<std::byte, record * offsets.size()> image{};
  for (std::size_t i = 0; i < offsets.size(); ++i) {
    const auto bytes = std::span(image).subspan(i * record, record);
    const bool last = i + 1 == offsets.size();
    const auto words = last ? 0U : (offsets[i + 1] - offsets[i]) * stride;
    sr18::write_little(bytes.first<4>(), sr18::application_entry + (2 * offsets[i] * stride));
    sr18::write_little(bytes.subspan<4, 4>(), 4);
    sr18::write_little(bytes.subspan<8, 2>(), last ? final_flag : 0);
    sr18::write_little(bytes.subspan<10, 2>(), jump_long);
    sr18::write_little(bytes.subspan<12, 2>(), words);
  }
  auto application = sr18::Application::create(image);
  if (!application) { return false; }
  const auto first = application->run_until(deadline);
  const auto final_pc = sr18::application_entry + (2 * offsets.back() * stride);
  if (first.stop != sr18::BootStop::requested_cycle || first.pc != final_pc ||
      !application->restart(image)) {
    return false;
  }
  constexpr auto prepared = sr18::CodePreparation::prepared_only;
  const auto replay = application->run_until(deadline, prepared);
  if (replay.stop != first.stop || replay.cycles != first.cycles || replay.pc != first.pc) {
    return false;
  }
  image[image.size() - 2] = std::byte{2};
  if (!application->restart(image)) { return false; }
  const auto changed = application->run_until(deadline, prepared);
  return changed.stop == sr18::BootStop::preparation_required && changed.pc == final_pc;
}

constexpr auto destination_config = 0xffc00e08U;
constexpr auto source_config = 0xffc00e48U;
constexpr auto destination_count = 0xffc00e10U;
constexpr auto source_count = 0xffc00e50U;

bool check_dma_deadline_changes() {
  sr18::Board board({});
  const auto io = board.io();
  blackfin::Core core(board.memory_binding(), &io);
  board.set_core(core);

  constexpr auto pll_divider = 0xffc00004U;
  constexpr auto halfword = blackfin::MemoryWidth::halfword;
  const auto write = [&](auto address, auto value) {
    return io.write(io.owner, address, halfword, value);
  };
  if (board.execution_deadline(std::nullopt) || !write(source_config, 0x0005U) ||
      !write(destination_config, 0x0007U)) {
    return false;
  }

  const auto initial = board.execution_deadline(std::nullopt);
  if (!initial || *initial == 0 || !write(pll_divider, 0x0001U) ||
      board.execution_deadline(std::nullopt) != *initial / 5 || board.execution_deadline(1) != 1 ||
      !write(source_config, 0U)) {
    return false;
  }
  return !board.execution_deadline(std::nullopt);
}

bool check_dma_and_midi_deadlines() {
  sr18::Board board({});
  const auto io = board.io();
  blackfin::Core core(board.memory_binding(), &io);
  board.set_core(core);
  constexpr auto entry = 0x1000U;
  constexpr std::array<std::byte, 128> nops{};
  const std::array spans{blackfin::CodeSpan{.address = entry, .bytes = nops}};
  const std::array variants{blackfin::CodeVariant{.id = 0, .spans = spans}};
  const auto image = blackfin::Core::compile({.identity = "dma-midi", .variants = variants});
  if (!image) { return false; }
  core.install(*image, 0);
  const auto write = [&](auto address, auto value) {
    return io.write(io.owner, address, blackfin::MemoryWidth::halfword, value);
  };
  // Four halfwords at cycles 25, 30, 35 and 40. The MIDI queue shares the
  // second deadline and outlives the final transfer.
  constexpr std::array queued{sr18::MidiByte{.cycle = 30, .value = 0x90},
                              sr18::MidiByte{.cycle = 45, .value = 36}};
  if (!board.queue_midi(queued) || !write(source_count, 4U) || !write(destination_count, 4U) ||
      !write(source_config, 5U) || !write(destination_config, 7U)) {
    return false;
  }
  core.reset(entry);
  for (const auto cycle : {25U, 30U, 35U, 40U, 45U}) {
    if (board.execution_deadline(std::nullopt) != cycle) { return false; }
    static_cast<void>(core.run_until(cycle));
    if (core.progress().cycles != cycle) { return false; }
    board.advance_peripherals();
  }
  return !board.execution_deadline(std::nullopt);
}

enum class DeferredDma { to_sdram, to_sram, with_sport };

bool check_deferred_dma_memory(DeferredDma scenario) {
  const bool writes_sdram = scenario == DeferredDma::to_sdram;
  const bool with_sport = scenario == DeferredDma::with_sport;
  Capture capture;
  sr18::BootOptions options{};
  options.sport_output = capture.destination();
  sr18::Board board(options);
  const auto io = board.io();
  blackfin::Core core(board.memory_binding(), &io);
  board.set_core(core);
  constexpr auto entry = 0x1000U;
  constexpr auto sdram = 0x00901200U;
  constexpr auto sram = 0xff804900U;
  const auto source = writes_sdram ? sram : sdram;
  const auto destination = writes_sdram ? sdram : sram;
  constexpr std::array<std::byte, 128> nops{};
  const std::array spans{blackfin::CodeSpan{.address = entry, .bytes = nops}};
  const std::array variants{blackfin::CodeVariant{.id = 0, .spans = spans}};
  const auto image = blackfin::Core::compile({.identity = "deferred-dma", .variants = variants});
  if (!image) { return false; }
  core.install(*image, 0);

  constexpr auto halfword = blackfin::MemoryWidth::halfword;
  const auto write = [&](auto address, auto value) {
    return io.write(io.owner, address, halfword, value);
  };
  const auto reads = [&](auto address, auto expected) {
    std::uint32_t value{};
    return io.read(io.owner, address, halfword, value) && value == expected;
  };
  constexpr auto source_register = 0xffc00e40U;
  constexpr auto destination_register = 0xffc00e00U;
  constexpr auto address_offset = 4U;
  constexpr auto increment_offset = 0x14U;
  constexpr auto word = blackfin::MemoryWidth::word;
  constexpr std::array samples{0x1111U, 0x2222U, 0x3333U, 0x4444U};
  constexpr auto changed_second = 0xaaaaU;
  constexpr auto changed_third = 0xbbbbU;
  constexpr auto second_beat = 30U;
  constexpr auto third_beat = 35U;
  constexpr auto completion = 40U;
  for (std::uint32_t index = 0; index < samples.size(); ++index) {
    if (!write(source + (2 * index), samples[index])) { return false; }
  }
  if (!io.write(io.owner, source_register + address_offset, word, source) ||
      !io.write(io.owner, destination_register + address_offset, word, destination) ||
      !write(source_register + increment_offset, 2U) ||
      !write(destination_register + increment_offset, 2U) || !write(source_count, 4U) ||
      !write(destination_count, 4U) || !write(source_config, 5U) ||
      !write(destination_config, 7U)) {
    return false;
  }

  if (with_sport) {
    constexpr auto sport_base = 0xffc00800U;
    constexpr auto transmit_clock_divider = sport_base + 8U;
    constexpr auto transmit_data = sport_base + 0x10U;
    // One bit at this divider completes at cycle 30, before the coalesced
    // completion and on the same cycle as the second physical DMA beat.
    if (!write(transmit_clock_divider, 2U) || !write(sport_base, 3U) || !write(transmit_data, 1U)) {
      return false;
    }
  }
  core.reset(entry);
  if (board.execution_deadline(std::nullopt) != (with_sport ? second_beat : completion) ||
      core.run_until(second_beat).execution != blackfin::ExecutionState::yielded ||
      core.progress().cycles != second_beat) {
    return false;
  }
  if (with_sport) {
    board.advance_peripherals();
    // Inspect the bytes without an alias read that would service DMA itself.
    const auto copied = board.loader_memory(destination + 2U, sizeof(std::uint16_t));
    if (capture.count != 1 || capture.words.front().cycle != second_beat ||
        capture.words.front().primary != 1U || sr18::read_little(copied) != samples[1]) {
      return false;
    }
  }
  if (!write(source + 2, changed_second) || !write(source + 4, changed_third) ||
      !reads(destination, samples[0]) || !reads(destination + 2, samples[1]) ||
      !reads(destination + 4, 0U) || board.execution_deadline(std::nullopt) != completion) {
    return false;
  }
  if (writes_sdram) {
    if (!board.deferred_dma_writes(destination, destination + 8)) { return false; }
    board.prepare_instruction_fetch(destination, destination + 8);
    if (board.execution_deadline(std::nullopt) != third_beat ||
        board.deferred_dma_writes(destination, destination + 8) ||
        core.run_until(third_beat).execution != blackfin::ExecutionState::yielded) {
      return false;
    }
    board.advance_peripherals();
    if (!reads(destination + 4, changed_third) || !reads(destination + 6, 0U)) { return false; }
  }
  if (core.run_until(completion).execution != blackfin::ExecutionState::yielded) { return false; }
  board.advance_peripherals();
  return reads(destination + 4, changed_third) && reads(destination + 6, samples.back()) &&
         !board.execution_deadline(std::nullopt);
}

}

int main() {
  if (!check_stream()) {
    std::cerr << "The resumed application did not reproduce the uninterrupted SPORT0 stream\n";
    return EXIT_FAILURE;
  }
  if (!check_live_preparation()) {
    std::cerr << "JACK preparation changed the live stream or lost its native blocks\n";
    return EXIT_FAILURE;
  }
  if (!check_prepared_restart()) {
    std::cerr << "Reset did not preserve exactly the reusable native blocks\n";
    return EXIT_FAILURE;
  }
  constexpr auto set_stride = 4093U;
  constexpr auto hint_stride = 1024U;
  if (!check_colliding_entries(set_stride) || !check_colliding_entries(hint_stride)) {
    std::cerr << "Colliding instruction blocks were evicted or reused after modification\n";
    return EXIT_FAILURE;
  }
  if (!check_dma_deadline_changes()) {
    std::cerr << "The board deadline did not follow memory DMA configuration and PLL_DIV\n";
    return EXIT_FAILURE;
  }
  if (!check_dma_and_midi_deadlines()) {
    std::cerr << "Memory DMA lost a coincident or pending MIDI deadline\n";
    return EXIT_FAILURE;
  }
  if (!check_deferred_dma_memory(DeferredDma::to_sram) ||
      !check_deferred_dma_memory(DeferredDma::to_sdram)) {
    std::cerr << "Deferred memory DMA did not preserve reads and writes between beats\n";
    return EXIT_FAILURE;
  }
  if (!check_deferred_dma_memory(DeferredDma::with_sport)) {
    std::cerr << "A SPORT deadline lost a pending beat of coalesced memory DMA\n";
    return EXIT_FAILURE;
  }
  return EXIT_SUCCESS;
}
