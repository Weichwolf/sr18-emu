// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "midi.hpp"

#include <cstddef>
#include <cstdint>
#include <expected>
#include <iosfwd>
#include <optional>
#include <span>
#include <string>

namespace sr18 {

enum class BootStop : std::uint8_t { requested_address, waiting_for_wakeup, diagnostic };

struct BootResult {
  BootStop stop;
  std::uint32_t pc;
  std::string detail;
};

struct BootOptions {
  std::optional<std::uint32_t> stop_before;
  std::span<const std::byte> sound_rom;
  std::ostream *trace{};
  std::span<const MidiByte> midi_input;
};

std::expected<BootResult, std::string> run_application(std::span<const std::byte> loader,
                                                       const BootOptions &options = {});

}
