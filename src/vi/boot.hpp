// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "midi.hpp"
#include "panel.hpp"

#include <cstddef>
#include <cstdint>
#include <expected>
#include <iosfwd>
#include <optional>
#include <span>
#include <string>

namespace sr18 {

enum class BootStop : std::uint8_t {
  requested_address,
  requested_cycle,
  waiting_for_wakeup,
  diagnostic
};

struct BootResult {
  BootStop stop;
  std::uint32_t pc;
  std::string detail;
  std::uint64_t cycles{};
};

struct BootOptions {
  std::optional<std::uint32_t> stop_before;
  std::optional<std::uint64_t> stop_cycle;
  std::span<const std::byte> sound_rom;
  std::ostream *trace{};
  std::ostream *sport_out{};
  std::span<const MidiByte> midi_input;
  // Seed the serial flash and receive its contents at a requested stop.
  std::span<std::byte> flash_image;
  std::span<const PanelContact> panel_input;
};

std::expected<BootResult, std::string> run_application(std::span<const std::byte> loader,
                                                       const BootOptions &options = {});

}
