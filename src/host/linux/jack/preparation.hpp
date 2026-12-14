// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "vi/boot.hpp"

#include <cstddef>
#include <cstdint>
#include <expected>
#include <format>
#include <limits>
#include <span>
#include <string>

namespace sr18::host::jack {

// Run only the emulated board. No rehearsal output may reach a live sink.
inline std::expected<Application, std::string> prepare_session(std::span<const std::byte> loader,
                                                               const BootOptions &live,
                                                               std::span<const MidiByte> rehearsal,
                                                               std::uint64_t tail_cycles) {
  if (rehearsal.empty()) { return Application::create(loader, live); }
  if (rehearsal.back().cycle > std::numeric_limits<std::uint64_t>::max() - tail_cycles) {
    return std::unexpected("MIDI preparation deadline overflow");
  }
  BootOptions training{};
  training.sound_rom = live.sound_rom;
  training.flash_image = live.flash_image;
  training.native_preparation = live.native_preparation;
  training.midi_input = rehearsal;
  training.profile_transfers = true;
  auto session = Application::create(loader, training);
  if (!session) { return session; }
  const auto stop = session->run_until(rehearsal.back().cycle + tail_cycles);
  if (stop.stop != BootStop::requested_cycle) {
    return std::unexpected(
        std::format("MIDI preparation stopped at 0x{:08x} ({})", stop.pc, stop.detail));
  }
  // Restore the original flash seed and empty UART, retaining validated native images.
  if (auto reset = session->restart(loader, live); !reset) {
    return std::unexpected(reset.error());
  }
  return session;
}

}
