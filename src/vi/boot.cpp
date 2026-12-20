// SPDX-License-Identifier: GPL-3.0-only
#include "boot.hpp"

#include "board.hpp"
#include "little_endian.hpp"
#include "midi.hpp"
#include "panel.hpp"
#include "serial_flash.hpp"
#include "sound_rom.hpp"
#include "transfer_profile.hpp"

#include <algorithm>
#include <array>
#include <blackfin/core.hpp>
#include <blackfin/memory.hpp>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <expected>
#include <format>
#include <memory>
#include <optional>
#include <ostream>
#include <span>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>

namespace sr18 {
namespace {

constexpr std::size_t header_size = 10;
constexpr auto zero_fill = 0x0001U;
constexpr auto ignored = 0x0010U;
constexpr auto final_block = 0x8000U;
constexpr auto supported_flags = zero_fill | ignored | final_block;
constexpr std::size_t halfword_size = 2;
constexpr std::uint64_t instruction_budget = 4096;
constexpr std::size_t block_instruction_limit = 96;
constexpr std::size_t max_instruction_bytes = 8;
constexpr auto block_bytes = block_instruction_limit * max_instruction_bytes;
constexpr auto steady_execution = 800'000'000U;

struct NativeRegion {
  struct Source {
    std::span<const std::byte> memory;
    std::vector<std::byte> bytes;
  };

  [[nodiscard]] bool matches() noexcept {
    if (invalidated) { return false; }
    for (std::size_t index = 0; index < versions.size(); ++index) {
      const auto *version = versions[index];
      if (version == nullptr || *version == verified[index]) { continue; }
      if (*version == 0 || std::ranges::any_of(sources, [](const Source &source) {
            return !std::ranges::equal(source.memory, source.bytes);
          })) {
        invalidated = true;
        return false;
      }
      verified[index] = *version;
    }
    return true;
  }

  blackfin::NativeImage image;
  std::vector<Source> sources;
  std::array<const std::uint64_t *, 2> versions{};
  std::array<std::uint64_t, 2> verified{};
  std::uint32_t first{};
  std::uint32_t end{};
  bool invalidated{};
};

struct CachedBlock {
  std::span<const std::byte> source;
  const std::uint64_t *bank_version{};
  std::uint64_t verified_version{};
  std::uint32_t address{};
  std::uint32_t window_end{};
  blackfin::NativeImage image;
  std::vector<std::byte> bytes;
  NativeRegion *region{};

  [[nodiscard]] const blackfin::NativeImage &select_image(Board &board,
                                                          std::uint32_t pc) const noexcept {
    if (region != nullptr &&
        (pc == address || region->image.accepts_entry({.variant = 0, .address = pc})) &&
        region->matches()) {
      // Versioned spans are below the deferred SDRAM write range or in L1.
      board.watch_instructions(region->first, region->end);
      return region->image;
    }
    board.watch_instructions(address, window_end);
    return image;
  }

  [[nodiscard]] bool version_matches() const noexcept {
    // Only spans with a bank counter receive a nonzero verified version.
    return verified_version != 0 && *bank_version == verified_version;
  }

  [[nodiscard]] bool matches() noexcept {
    if (version_matches()) { return true; }
    if (std::memcmp(source.data(), bytes.data(), source.size()) != 0) { return false; }
    verified_version = bank_version != nullptr ? *bank_version : 0;
    return true;
  }

  std::expected<void, blackfin::PreparationError> prepare(std::uint32_t pc,
                                                          std::span<const std::byte> code,
                                                          const Board &board,
                                                          std::optional<std::uint32_t> stop_before,
                                                          NativePreparation native_preparation) {
    const std::array spans{blackfin::CodeSpan{.address = pc, .bytes = code}};
    const std::array variants{blackfin::CodeVariant{.id = 0, .spans = spans}};
    const blackfin::CodeImage program{.identity = "sr18-application", .variants = variants};
    const blackfin::CompileOptions options{.selection = blackfin::CodeSelection::extended_blocks,
                                           .block_instruction_limit = block_instruction_limit,
                                           .stop_before = stop_before};
    auto prepared = native_preparation.prepare == nullptr
                        ? blackfin::Core::compile(program, options)
                        : native_preparation.prepare(native_preparation.owner, program, options);
    if (!prepared) { return std::unexpected(prepared.error()); }
    const auto prepared_source =
        code.first(prepared->prepared_span_size({.variant = 0, .address = pc}));
    bytes.assign(prepared_source.begin(), prepared_source.end());
    source = prepared_source;
    address = pc;
    window_end = Board::instruction_window_end(pc, source.size());
    bank_version = board.instruction_bank_version(pc, source.size());
    verified_version = bank_version != nullptr ? *bank_version : 0;
    image = std::move(*prepared);
    region = nullptr;
    return {};
  }
};

class BlockCache {
public:
  [[nodiscard]] CachedBlock *find(std::uint32_t pc) noexcept {
    if (auto *block = set_for(pc).find(pc)) { return block; }
    return alternate_for(pc).find(pc);
  }

  void index_entries() {
    continuations_.clear();
    for (auto &set : sets_) {
      for (auto &block : set.blocks) {
        for (std::size_t offset = halfword_size; offset < block.source.size();
             offset += halfword_size) {
          const auto pc = block.address + static_cast<std::uint32_t>(offset);
          if (block.image.accepts_entry({.variant = 0, .address = pc})) {
            continuations_.try_emplace(pc, &block);
          }
        }
      }
    }
  }

  [[nodiscard]] CachedBlock *find_entry(std::uint32_t pc) noexcept {
    if (auto *block = find(pc)) { return block; }
    if (continuations_.empty()) { return nullptr; }
    const auto position = continuations_.find(pc);
    if (position == continuations_.end()) { return nullptr; }
    // The slot may have been replaced since indexing. Recheck the current
    // image's instruction boundary before the caller validates its bytes.
    auto *block = position->second;
    return block->image.accepts_entry({.variant = 0, .address = pc}) ? block : nullptr;
  }

  CachedBlock *empty_slot(std::uint32_t pc) noexcept {
    if (auto *slot = set_for(pc).empty_slot()) { return slot; }
    return alternate_for(pc).empty_slot();
  }

  CachedBlock &replacement(std::uint32_t pc) noexcept {
    if (auto *slot = empty_slot(pc)) { return *slot; }
    auto &set = set_for(pc);
    auto &replacement = set.blocks[set.next];
    set.next = (set.next + 1) % set.blocks.size();
    return replacement;
  }

  void rebind(const Board &board) noexcept {
    continuations_.clear();
    for (auto &set : sets_) {
      for (auto &block : set.blocks) {
        const auto size = block.source.size();
        if (size == 0) { continue; }
        const auto code = board.instructions(block.address);
        block.source = code.size() >= size ? code.first(size) : std::span<const std::byte>{};
        block.window_end = Board::instruction_window_end(block.address, block.source.size());
        block.bank_version = board.instruction_bank_version(block.address, size);
        block.verified_version = 0;
        block.region = nullptr;
      }
    }
  }

private:
  struct Set {
    std::array<CachedBlock, 4> blocks;
    std::size_t next{};

    CachedBlock *find(std::uint32_t pc) noexcept {
      for (auto &block : blocks) {
        if (!block.source.empty() && block.address == pc) { return &block; }
      }
      return nullptr;
    }

    CachedBlock *empty_slot() noexcept {
      for (auto &block : blocks) {
        if (block.source.empty()) { return &block; }
      }
      return nullptr;
    }
  };

  Set &set_for(std::uint32_t pc) noexcept { return sets_[(pc / halfword_size) % set_count]; }

  // Conflicting PCs share a remainder. Use the quotient to place them in
  // different alternate sets without moving any installed native images.
  Set &alternate_for(std::uint32_t pc) noexcept {
    const auto word = pc / halfword_size;
    const auto step = 1 + ((word / set_count) % (set_count - 1));
    return sets_[(word + step) % set_count];
  }

  // Leave room for the application's boot and steady-state working sets.
  // A prime index also distinguishes matching low bits in different banks.
  static constexpr std::size_t set_count = 4093;
  std::vector<Set> sets_ = std::vector<Set>(set_count);
  std::unordered_map<std::uint32_t, CachedBlock *> continuations_;
};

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

std::string_view fault_detail(blackfin::FaultReason reason) {
  using blackfin::FaultReason;
  switch (reason) {
    case FaultReason::unprepared_entry: return "wrong native block entry";
    case FaultReason::misaligned_store: return "unaligned memory store";
    case FaultReason::memory: return "unmapped memory or peripheral access";
    case FaultReason::misaligned_target: return "unaligned branch destination";
    case FaultReason::illegal_supervisor_resource: return "illegal supervisor resource";
    case FaultReason::misaligned_load: return "unaligned memory load";
    case FaultReason::none: break;
  }
  return "unknown native fault";
}

}

struct Application::Impl {
  explicit Impl(const BootOptions &options)
      : board(options),
        io(board.io()),
        core(board.memory_binding(), &io),
        stop_before(options.stop_before),
        native_preparation(options.native_preparation),
        profile(options.profile_transfers ? std::make_unique<TransferProfile>() : nullptr) {
    board.set_core(core);
  }

  BootResult run_until(std::optional<std::uint64_t> stop_cycle, CodePreparation preparation);
  std::optional<BootResult> install_block(CodePreparation preparation);
  // Keep the full cache search and byte comparison off the frequent transfer path.
  [[gnu::noinline]] blackfin::NativeTarget resolve_block(std::uint32_t pc,
                                                         CachedBlock *&hint) noexcept;
  template <bool Linked> blackfin::NativeTarget lookup_block(std::uint32_t pc) noexcept;
  blackfin::RunResult run_slice(std::optional<std::uint64_t> stop_cycle);
  void prepare_region(const TransferProfile::Region &addresses);

  Board board;
  const blackfin::Io io;
  blackfin::Core core;
  BlockCache blocks;
  static constexpr std::size_t recent_count = 8192;
  std::array<CachedBlock *, recent_count> recent{};
  const std::optional<std::uint32_t> stop_before;
  const NativePreparation native_preparation;
  std::unique_ptr<TransferProfile> profile;
  std::vector<std::unique_ptr<NativeRegion>> regions;
  bool resume_block{};
};

Application::Application(std::unique_ptr<Impl> impl) noexcept : impl_(std::move(impl)) {}

Application::Application(Application &&) noexcept = default;
Application &Application::operator=(Application &&) noexcept = default;
Application::~Application() = default;

bool Application::preload(std::uint32_t pc, NativePreparation load) {
  if (load.prepare == nullptr || pc % halfword_size != 0 || impl_->stop_before == pc ||
      impl_->blocks.find(pc) != nullptr) {
    return false;
  }
  auto *slot = impl_->blocks.empty_slot(pc);
  const auto code = impl_->board.instructions(pc);
  if (slot == nullptr || code.empty()) { return false; }
  return slot
      ->prepare(pc,
                code.first(std::min(code.size(), block_bytes)),
                impl_->board,
                impl_->stop_before,
                load)
      .has_value();
}

NativeRegionPlan Application::native_region_plan() const {
  return impl_->profile ? impl_->profile->regions() : NativeRegionPlan{};
}

std::size_t Application::prepare_native_regions(const NativeRegionPlan &plan) {
  if (!impl_->stop_before && impl_->regions.empty()) {
    for (const auto &region : plan) { impl_->prepare_region(region); }
  }
  return impl_->regions.size();
}

void Application::Impl::prepare_region(const TransferProfile::Region &addresses) {
  std::vector<blackfin::CodeSpan> spans;
  std::vector<CachedBlock *> entries;
  for (std::size_t index = 0; index < addresses.size(); ++index) {
    const auto address = addresses[index];
    auto *block = blocks.find(address);
    if (block == nullptr || block->bank_version == nullptr || *block->bank_version == 0 ||
        !block->matches()) {
      continue;
    }
    auto bytes = block->source;
    if (index + 1 < addresses.size()) {
      bytes = bytes.first(std::min<std::size_t>(bytes.size(), addresses[index + 1] - address));
    }
    spans.push_back({.address = address, .bytes = bytes});
    entries.push_back(block);
  }
  if (spans.size() < 2) { return; }
  const std::array variants{blackfin::CodeVariant{.id = 0, .spans = spans}};
  const blackfin::CodeImage code{.identity = "sr18-application-region", .variants = variants};
  const blackfin::CompileOptions options{.selection = blackfin::CodeSelection::extended_blocks,
                                         .block_instruction_limit = block_instruction_limit,
                                         .stop_before = std::nullopt,
                                         .link_spans = true};
  auto image = native_preparation.prepare == nullptr
                   ? blackfin::Core::compile(code, options)
                   : native_preparation.prepare(native_preparation.owner, code, options);
  if (!image) { return; }

  auto region = std::make_unique<NativeRegion>();
  for (std::size_t index = 0; index < spans.size(); ++index) {
    const auto &span = spans[index];
    const auto size = image->prepared_span_size({.variant = 0, .address = span.address});
    if (size == 0 || size > span.bytes.size()) { return; }
    const auto end = Board::instruction_window_end(span.address, size);
    if (end != 0) {
      region->first = region->end == 0 ? span.address : std::min(region->first, span.address);
      region->end = std::max(region->end, end);
    }
    const auto bank = end == 0 ? 1U : 0U;
    region->versions[bank] = entries[index]->bank_version;
    region->verified[bank] = *region->versions[bank];
    const auto bytes = span.bytes.first(size);
    region->sources.push_back({.memory = bytes, .bytes = {bytes.begin(), bytes.end()}});
  }
  region->image = std::move(*image);
  for (auto *block : entries) { block->region = region.get(); }
  regions.push_back(std::move(region));
}

void Application::index_prepared_entries() {
  impl_->blocks.index_entries();
}

ExecutionSample Application::execution_sample() const noexcept {
  const auto &state = impl_->core.state();
  return {.cycles = state.progress.cycles,
          .instructions = state.progress.instructions,
          .pc = state.registers.pc,
          .imask = state.events.mask,
          .ilat = state.events.latched,
          .ipend = state.events.active};
}

const blackfin::State &Application::core_state() const noexcept {
  return impl_->core.state();
}

void Application::write_memory_snapshot(std::ostream &output) {
  impl_->board.write_memory_snapshot(output);
}

std::uint64_t Application::dropped_midi_bytes() const noexcept {
  return impl_->board.dropped_midi_bytes();
}

std::uint64_t Application::cycles() const noexcept {
  return impl_->core.progress().cycles;
}

bool Application::queue_midi(std::span<const MidiByte> bytes) {
  return impl_->board.queue_midi(bytes);
}

std::span<const std::byte> Application::flash_contents() noexcept {
  return impl_->board.flash_image();
}

BootResult Application::run_until(std::optional<std::uint64_t> cycle, CodePreparation preparation) {
  return impl_->run_until(cycle, preparation);
}

std::optional<BootResult> Application::Impl::install_block(CodePreparation preparation) {
  const auto pc = core.state().registers.pc;
  const auto current = core.progress().cycles;
  // Check for writes since this block was last verified.
  auto *block = blocks.find_entry(pc);
  if (block != nullptr) { board.prepare_instruction_fetch(block->address, block->window_end); }
  if (block == nullptr || !block->matches()) {
    board.prepare_instruction_fetch(pc, Board::instruction_window_end(pc, block_bytes));
    const auto code = board.instructions(pc);
    if (code.empty()) {
      return BootResult{.stop = BootStop::diagnostic,
                        .pc = pc,
                        .detail = "unmapped instruction address",
                        .cycles = current};
    }
    if (preparation == CodePreparation::prepared_only) {
      return BootResult{
          .stop = BootStop::preparation_required, .pc = pc, .detail = {}, .cycles = current};
    }
    if (block == nullptr || block->address != pc) { block = &blocks.replacement(pc); }
    if (const auto prepared = block->prepare(pc,
                                             code.first(std::min(code.size(), block_bytes)),
                                             board,
                                             stop_before,
                                             native_preparation);
        !prepared) {
      return BootResult{.stop = BootStop::diagnostic,
                        .pc = prepared.error().address,
                        .detail = prepared.error().detail,
                        .cycles = current};
    }
  }
  if (profile && current >= steady_execution) { profile->enter(block->address); }
  core.install(block->select_image(board, pc), 0);
  return std::nullopt;
}

template <bool Linked>
blackfin::NativeTarget Application::Impl::lookup_block(std::uint32_t pc) noexcept {
  if (stop_before == pc || !board.deadline_is_current()) { return {}; }
  // Slots stay in place but may be reused. Only remember exact entry points
  // so a replacement can be detected from its address.
  auto *&hint = recent[(pc / halfword_size) % recent.size()];
  auto *block = hint;
  if (block != nullptr && block->address == pc && block->version_matches()) {
    if constexpr (Linked) {
      if (block->region != nullptr) {
        return {.image = &block->select_image(board, pc), .variant = 0};
      }
    }
    board.watch_instructions(pc, block->window_end);
    return {.image = &block->image, .variant = 0};
  }
  return resolve_block(pc, hint);
}

blackfin::NativeTarget Application::Impl::resolve_block(std::uint32_t pc,
                                                        CachedBlock *&hint) noexcept {
  auto *block = hint;
  if (block == nullptr || block->address != pc) {
    block = blocks.find_entry(pc);
    if (block == nullptr) { return {}; }
    if (block->address == pc) { hint = block; }
  }
  if (board.deferred_dma_writes(block->address, block->window_end) || !block->matches()) {
    return {};
  }
  return {.image = &block->select_image(board, pc), .variant = 0};
}

blackfin::RunResult Application::Impl::run_slice(std::optional<std::uint64_t> stop_cycle) {
  blackfin::RunResult result;
  if (const auto deadline = board.execution_deadline(stop_cycle)) {
    auto find = +[](void *owner, std::uint32_t pc) noexcept {
      return static_cast<Impl *>(owner)->lookup_block<false>(pc);
    };
    if (profile && core.progress().cycles >= steady_execution) {
      find = +[](void *owner, std::uint32_t pc) noexcept {
        auto &impl = *static_cast<Impl *>(owner);
        const auto target = impl.lookup_block<false>(pc);
        if (target.image != nullptr) { impl.profile->enter(pc); }
        return target;
      };
    } else if (!regions.empty()) {
      find = +[](void *owner, std::uint32_t pc) noexcept {
        return static_cast<Impl *>(owner)->lookup_block<true>(pc);
      };
    }
    const blackfin::NativeLookup lookup{.owner = this, .find = find, .images_stable_for_run = true};
    result = *deadline > core.progress().cycles
                 ? core.run_until(*deadline, instruction_budget, lookup)
                 : core.run(1);
  } else {
    result = core.run(instruction_budget);
  }
  board.advance_peripherals();
  return result;
}

BootResult Application::Impl::run_until(std::optional<std::uint64_t> stop_cycle,
                                        CodePreparation preparation) {
  using blackfin::ExecutionState;
  const auto reached_cycle_limit = [&] {
    return stop_cycle && core.progress().cycles >= *stop_cycle;
  };
  while (stop_before != core.state().registers.pc && !reached_cycle_limit()) {
    if (!resume_block) {
      if (auto stop = install_block(preparation)) { return std::move(*stop); }
    }
    blackfin::RunResult result;
    bool instruction_written{};
    do {
      result = run_slice(stop_cycle);
      instruction_written = board.take_instruction_write();
    } while (result.execution == ExecutionState::yielded && !instruction_written &&
             !reached_cycle_limit());
    resume_block = result.execution == ExecutionState::yielded && !instruction_written;
    if (result.execution == ExecutionState::fault) {
      return {.stop = BootStop::diagnostic,
              .pc = result.fault.address,
              .detail = std::string(fault_detail(result.fault.reason))};
    }
    if (reached_cycle_limit()) { break; }
    if (result.execution == ExecutionState::waiting) {
      if (board.wake_from_idle()) {
        core.resume_from_stop();
        continue;
      }
      return {.stop = BootStop::waiting_for_wakeup, .pc = core.state().registers.pc, .detail = {}};
    }
  }
  const auto pc = core.state().registers.pc;
  return {.stop = pc == stop_before ? BootStop::requested_address : BootStop::requested_cycle,
          .pc = pc,
          .detail = {},
          .cycles = core.progress().cycles};
}

std::expected<Application, std::string> Application::create(std::span<const std::byte> loader,
                                                            const BootOptions &options) {
  if (!options.sound_rom.empty() && options.sound_rom.size() != SoundRom::size_bytes) {
    return std::unexpected("The sound ROM must be exactly 32 MiB");
  }
  if (!options.flash_image.empty() && options.flash_image.size() != SerialFlash::size_bytes) {
    return std::unexpected("The serial flash image must be exactly 1 MiB");
  }
  if (!std::ranges::is_sorted(options.midi_input, {}, &MidiByte::cycle)) {
    return std::unexpected("MIDI input must be ordered by core cycle");
  }
  if (!std::ranges::is_sorted(options.panel_input, {}, &PanelContact::cycle) ||
      std::ranges::any_of(options.panel_input, [](const PanelContact &contact) {
        return contact.row >= panel_rows || contact.column >= panel_columns;
      })) {
    return std::unexpected("Panel input must have valid coordinates and be ordered by core cycle");
  }
  auto impl = std::make_unique<Impl>(options);
  if (auto result = load(impl->board, loader); !result) { return std::unexpected(result.error()); }
  impl->core.reset(application_entry);
  return Application(std::move(impl));
}

std::expected<void, std::string> Application::restart(std::span<const std::byte> loader,
                                                      const BootOptions &options) {
  auto fresh = create(loader, options);
  if (!fresh) { return std::unexpected(std::move(fresh.error())); }
  if (fresh->impl_->stop_before == impl_->stop_before) {
    fresh->impl_->blocks = std::move(impl_->blocks);
    fresh->impl_->blocks.rebind(fresh->impl_->board);
  }
  *this = std::move(*fresh);
  return {};
}

std::expected<BootResult, std::string> run_application(std::span<const std::byte> loader,
                                                       const BootOptions &options) {
  auto application = Application::create(loader, options);
  if (!application) { return std::unexpected(application.error()); }
  auto &impl = *application->impl_;
  auto result = application->run_until(options.stop_cycle);
  if (!options.flash_image.empty() &&
      (result.stop == BootStop::requested_address || result.stop == BootStop::requested_cycle)) {
    std::ranges::copy(application->flash_contents(), options.flash_image.begin());
  }
  const auto &state = impl.core.state();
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
