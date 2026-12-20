// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "vi/midi.hpp"

#include <cstdint>
#include <filesystem>
#include <vector>

namespace sr18::app {

struct MidiFile {
  std::vector<MidiByte> events;
  std::uint64_t end_cycle;
};

MidiFile load_midi_file(const std::filesystem::path &path, std::uint64_t tail_seconds);

}
