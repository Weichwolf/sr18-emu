// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "midi.hpp"
#include "panel.hpp"

#include <cstddef>
#include <cstdint>
#include <expected>
#include <iosfwd>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace blackfin {
class NativeImage;
struct CodeImage;
struct CompileOptions;
struct PreparationError;
struct State;
}

namespace sr18 {

enum class BootStop : std::uint8_t {
  requested_address,
  requested_cycle,
  waiting_for_wakeup,
  diagnostic,
  preparation_required
};

enum class CodePreparation : std::uint8_t { on_demand, prepared_only };

struct BootResult {
  BootStop stop;
  std::uint32_t pc;
  std::string detail;
  std::uint64_t cycles{};
};

struct ExecutionSample {
  std::uint64_t cycles;
  std::uint64_t instructions;
  std::uint32_t pc;
  std::uint32_t imask;
  std::uint32_t ilat;
  std::uint32_t ipend;
};

struct SportWord {
  std::uint64_t cycle;
  std::uint32_t primary;
  std::optional<std::uint32_t> secondary;
  bool operator==(const SportWord &) const = default;
};

struct SportOutput {
  void *owner{};
  void (*emit)(void *owner, SportWord word) noexcept {};
};

struct MidiOutput {
  void *owner{};
  void (*emit)(void *owner, MidiByte byte) noexcept {};
};

struct NativePreparation {
  using Prepare = std::expected<blackfin::NativeImage, blackfin::PreparationError> (*)(
      void *owner, const blackfin::CodeImage &image, const blackfin::CompileOptions &options);

  void *owner{};
  // Called for a firmware block or a region of linked blocks.
  Prepare prepare{};
};

using NativeRegionPlan = std::vector<std::vector<std::uint32_t>>;
inline constexpr std::size_t native_region_limit = 12;
inline constexpr std::size_t native_region_span_limit = 12;

struct BootOptions {
  std::optional<std::uint32_t> stop_before;
  // The one-shot runner uses this deadline. A session supplies each deadline to run_until.
  std::optional<std::uint64_t> stop_cycle;
  std::span<const std::byte> sound_rom;
  std::ostream *trace{};
  std::ostream *sport_out{};
  std::ostream *midi_out{};
  MidiOutput midi_output;
  std::span<const MidiByte> midi_input;
  // Seed the serial flash and receive its contents at a requested stop.
  std::span<std::byte> flash_image;
  std::span<const PanelContact> panel_input;
  SportOutput sport_output;
  NativePreparation native_preparation;
  bool profile_transfers{};
};

class Application {
public:
  // The sound ROM, panel schedule, output destinations and preparation owner must outlive the
  // session.
  static std::expected<Application, std::string> create(std::span<const std::byte> loader,
                                                        const BootOptions &options = {});
  Application(Application &&) noexcept;
  Application &operator=(Application &&) noexcept;
  ~Application();

  // Populate a free slot without installing the image or advancing the board.
  [[nodiscard]] bool preload(std::uint32_t pc, NativePreparation load);
  // Select frequently traversed blocks from the measured execution.
  [[nodiscard]] NativeRegionPlan native_region_plan() const;
  // Link matching resident blocks with versioned instruction storage.
  [[nodiscard]] std::size_t prepare_native_regions(const NativeRegionPlan &plan);
  // Index decoded continuation PCs before starting a live render.
  void index_prepared_entries();
  [[nodiscard]] std::uint64_t dropped_midi_bytes() const noexcept;
  [[nodiscard]] std::uint64_t cycles() const noexcept;
  // Non-mutating diagnostic sample between calls to run_until.
  [[nodiscard]] ExecutionSample execution_sample() const noexcept;
  [[nodiscard]] const blackfin::State &core_state() const noexcept;
  // Materialize the final due DMA writes and write the board's RAM regions.
  void write_memory_snapshot(std::ostream &output);
  // Replace the CPU and board state, retaining matching prepared blocks.
  std::expected<void, std::string> restart(std::span<const std::byte> loader,
                                           const BootOptions &options = {});
  // Appends ordered serial frame completions strictly after the current cycle.
  [[nodiscard]] bool queue_midi(std::span<const MidiByte> bytes);
  // The view belongs to this session and includes completed flash operations.
  [[nodiscard]] std::span<const std::byte> flash_contents() noexcept;
  // Stop at an instruction boundary at or after the deadline.
  // Prepared-only execution can stop earlier at a PC that needs compilation.
  BootResult run_until(std::optional<std::uint64_t> cycle,
                       CodePreparation preparation = CodePreparation::on_demand);

private:
  struct Impl;
  explicit Application(std::unique_ptr<Impl> impl) noexcept;
  std::unique_ptr<Impl> impl_;

  friend std::expected<BootResult, std::string> run_application(std::span<const std::byte> loader,
                                                                const BootOptions &options);
};

std::expected<BootResult, std::string> run_application(std::span<const std::byte> loader,
                                                       const BootOptions &options = {});

}
