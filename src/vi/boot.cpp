// SPDX-License-Identifier: GPL-3.0-only
#include "boot.hpp"

#include "board.hpp"

#include <algorithm>
#include <array>
#include <blackfin/decode.hpp>
#include <blackfin/execution.hpp>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <format>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <utility>
#include <variant>

namespace sr18 {
namespace {

constexpr std::size_t header_size = 10;
constexpr auto zero_fill = 0x0001U;
constexpr auto ignored = 0x0010U;
constexpr auto final_block = 0x8000U;
constexpr auto supported_flags = zero_fill | ignored | final_block;
constexpr std::size_t halfword_size = 2;
constexpr std::size_t block_instruction_limit = 64;

struct LoaderBlock {
  std::uint32_t address;
  std::uint32_t size;
  std::uint32_t flags;
  std::span<const std::byte> payload;
};

std::expected<LoaderBlock, std::string> read_block(std::span<const std::byte> stream,
                                                   std::size_t offset) {
  const auto address = read_little(stream.first<4>());
  const auto size = read_little(stream.subspan<4, 4>());
  const auto flags = read_little(stream.subspan<8, 2>());
  if ((flags & ~supported_flags) != 0 || (flags & (ignored | zero_fill)) == (ignored | zero_fill)) {
    return std::unexpected(
        std::format("Unsupported loader flags 0x{:04x} at byte {}", flags, offset));
  }
  const auto payload_size = (flags & zero_fill) != 0 ? 0U : size;
  if (payload_size > stream.size() - header_size ||
      static_cast<std::uint64_t>(address) + size > (std::uint64_t{1} << 32U)) {
    return std::unexpected(std::format("Invalid loader block at byte {}", offset));
  }
  return LoaderBlock{.address = address,
                     .size = size,
                     .flags = flags,
                     .payload = stream.subspan(header_size, payload_size)};
}

std::expected<void, std::string> install_block(Board &board,
                                               const LoaderBlock &block,
                                               std::size_t offset,
                                               std::array<bool, halfword_size> &entry_loaded) {
  if ((block.flags & ignored) != 0 || block.size == 0) { return {}; }
  const auto destination = board.loader_memory(block.address, block.size);
  if (destination.size() != block.size) {
    return std::unexpected(std::format(
        "Loader block at byte {} maps outside memory at 0x{:08x}", offset, block.address));
  }
  if (block.payload.empty()) {
    std::ranges::fill(destination, std::byte{});
  } else {
    std::ranges::copy(block.payload, destination.begin());
  }
  for (std::size_t index = 0; index < entry_loaded.size(); ++index) {
    const auto entry_byte = application_entry + static_cast<std::uint32_t>(index);
    if (entry_byte >= block.address && entry_byte - block.address < block.size) {
      entry_loaded[index] = !block.payload.empty();
    }
  }
  return {};
}

std::expected<void, std::string> load(Board &board, std::span<const std::byte> stream) {
  std::array<bool, halfword_size> entry_loaded{};
  std::size_t offset{};
  while (stream.size() >= header_size) {
    const auto block = read_block(stream, offset);
    if (!block) { return std::unexpected(block.error()); }

    if (const auto result = install_block(board, *block, offset, entry_loaded); !result) {
      return std::unexpected(result.error());
    }
    offset += header_size + block->payload.size();
    stream = stream.subspan(header_size + block->payload.size());
    if ((block->flags & final_block) == 0) { continue; }
    if (!stream.empty()) {
      return std::unexpected("Unexpected bytes after the final loader block");
    }
    if (!std::ranges::all_of(entry_loaded, [](bool loaded) { return loaded; })) {
      return std::unexpected("No application instructions at the loader entry 0xffa08000");
    }
    return {};
  }
  return std::unexpected("Missing final loader block");
}

bool is_transfer(const blackfin::Instruction &instruction) {
  const auto *control = std::get_if<blackfin::Control>(&instruction.operation);
  return std::holds_alternative<blackfin::Branch>(instruction.operation) ||
         std::holds_alternative<blackfin::ConditionalBranch>(instruction.operation) ||
         (control != nullptr &&
          (*control == blackfin::Control::return_subroutine ||
           *control == blackfin::Control::return_interrupt || *control == blackfin::Control::idle));
}

std::span<const std::byte> native_block(std::span<const std::byte> bytes,
                                        std::uint32_t start,
                                        std::optional<std::uint32_t> stop_before) {
  auto available = bytes;
  if (stop_before && *stop_before > start) {
    available = bytes.first(std::min<std::size_t>(bytes.size(), *stop_before - start));
  }
  std::size_t count{};
  std::size_t size{};
  while (count < block_instruction_limit && size < available.size()) {
    const auto instruction = blackfin::decode(available.subspan(size));
    if (!instruction) { break; }
    const bool transfer = is_transfer(*instruction);
    if (transfer && size != 0) { break; }
    ++count;
    size += instruction->size_bytes;
    if (transfer) { break; }
  }
  return available.first(size);
}

std::string_view stop_detail(blackfin::Stop stop) {
  using blackfin::Stop;
  switch (stop) {
    case Stop::wrong_entry: return "wrong native block entry";
    case Stop::misaligned_store: return "unaligned memory store";
    case Stop::bus_fault: return "unmapped memory or peripheral access";
    case Stop::misaligned_target: return "unaligned branch destination";
    case Stop::illegal_supervisor_resource: return "illegal supervisor resource";
    case Stop::misaligned_load: return "unaligned memory load";
    case Stop::idle: return "waiting for a board wakeup";
    case Stop::completed: return "completed";
  }
  return "unknown native stop";
}

std::string_view decode_detail(blackfin::DecodeError error) {
  switch (error) {
    case blackfin::DecodeError::invalid_encoding: return "invalid instruction encoding";
    case blackfin::DecodeError::truncated: return "truncated instruction encoding";
    case blackfin::DecodeError::unsupported: return "unsupported instruction encoding";
  }
  return "unknown instruction encoding";
}

BootResult diagnosis(std::uint32_t pc, std::span<const std::byte> bytes) {
  if (bytes.empty()) {
    return {.stop = BootStop::diagnostic, .pc = pc, .detail = "unmapped instruction address"};
  }
  const auto instruction = blackfin::decode(bytes);
  if (instruction) {
    return {.stop = BootStop::diagnostic,
            .pc = pc,
            .detail = "requested address splits an instruction"};
  }
  std::string detail(decode_detail(instruction.error()));
  detail += " (bytes";
  for (const auto byte : bytes.first(std::min<std::size_t>(bytes.size(), 4))) {
    detail += std::format(" {:02x}", std::to_integer<unsigned>(byte));
  }
  detail += ')';
  return {.stop = BootStop::diagnostic, .pc = pc, .detail = std::move(detail)};
}

BootResult execute(Board &board, blackfin::State &state, const BootOptions &options) {
  const auto bus = board.bus();
  while (options.stop_before != state.pc) {
    const auto code = board.instructions(state.pc);
    const auto bytes = native_block(code, state.pc, options.stop_before);
    if (bytes.empty()) { return diagnosis(state.pc, code); }
    const auto block = blackfin::PreparedBlock::prepare(state.pc, bytes);
    if (!block) {
      return {.stop = BootStop::diagnostic,
              .pc = block.error().address,
              .detail = block.error().detail};
    }
    const auto stop = block->run(state, bus);
    if (stop == blackfin::Stop::idle) {
      if (board.wake_from_idle()) { continue; }
      return {.stop = BootStop::waiting_for_wakeup, .pc = state.pc, .detail = {}};
    }
    if (stop != blackfin::Stop::completed) {
      return {
          .stop = BootStop::diagnostic, .pc = state.pc, .detail = std::string(stop_detail(stop))};
    }
  }
  return {.stop = BootStop::requested_address, .pc = state.pc, .detail = {}};
}

}

std::expected<BootResult, std::string> run_application(std::span<const std::byte> loader,
                                                       const BootOptions &options) {
  Board board(options.trace);
  if (auto result = load(board, loader); !result) { return std::unexpected(result.error()); }
  blackfin::State state{.pc = application_entry};
  auto result = execute(board, state, options);
  if (options.trace != nullptr) {
    for (std::size_t index = 0; index < state.events.vectors.size(); ++index) {
      if (const auto value = state.events.vectors[index]; value != 0) {
        *options.trace << std::format("EVT {} {:08x}\n", index, value);
      }
    }
  }
  return result;
}

}
