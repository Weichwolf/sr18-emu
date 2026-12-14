// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <array>
#include <bit>
#include <filesystem>
#include <fstream>
#include <istream>
#include <jack/midiport.h>
#include <jack/types.h>
#include <limits>
#include <span>
#include <stdexcept>
#include <utility>
#include <vector>

namespace sr18::probe {
inline constexpr jack_nframes_t period = 64;
inline constexpr jack_nframes_t rate = 44100;
inline constexpr auto periods = 23000U;
inline constexpr auto capture_frame_limit = 2 * periods * period;
inline constexpr auto first = 21056U;
inline constexpr auto spacing = 22017U;
inline constexpr auto gate = 17200U;
static_assert(first % period == 0 && spacing % period == 1);
static_assert(first + (period - 1) * spacing + gate < periods * period);
using Byte = jack_midi_data_t;
using Frame = std::array<jack_default_audio_sample_t, 2>;

struct Block {
  jack_nframes_t start;
  std::array<Frame, period> samples;
};

inline constexpr auto record_bytes = 516U;
static_assert(sizeof(Block) == record_bytes && std::endian::native == std::endian::little);

struct Event {
  unsigned frame;
  std::span<const Byte> message;
  jack_nframes_t timestamp{};
};

struct MidiRow {
  unsigned frame;
  std::vector<Byte> message;
};

inline std::vector<MidiRow> read_midi_rows(const std::filesystem::path &path) {
  std::ifstream input(path);
  if (!input) { throw std::runtime_error("Cannot open MIDI events"); }
  std::vector<MidiRow> rows;
  while (input >> std::ws && !input.eof()) {
    unsigned frame{};
    unsigned count{};
    if (!(input >> frame >> count) || count == 0) {
      throw std::runtime_error("Invalid MIDI event header");
    }
    MidiRow row{.frame = frame, .message = {}};
    for (unsigned i = 0; i < count; ++i) {
      unsigned value{};
      if (!(input >> value) || value > std::numeric_limits<Byte>::max()) {
        throw std::runtime_error("Invalid MIDI byte");
      }
      row.message.push_back(static_cast<Byte>(value));
    }
    rows.push_back(std::move(row));
  }
  if (!input.eof() || rows.empty()) { throw std::runtime_error("Invalid MIDI event list"); }
  return rows;
}

// Channel 10, drum pad 1, multisample 10. Bypass effects and center the dry pad.
inline std::vector<Event> stimulus() {
  static constexpr auto enable = std::to_array<Byte>({240, 0, 0, 14, 45, 7, 2, 60, 1, 0, 0, 247});
  static constexpr auto select = std::to_array<Byte>(
      {240, 0, 0, 14, 45, 7, 2, 37, 0, 0, 0, 2, 38, 0, 0, 0, 2, 39, 10, 0, 0, 247});
  static constexpr auto pad =
      std::to_array<Byte>({240, 0,  0, 14, 45, 7, 2,  40, 72, 0,  0, 2,  41, 50, 0,  0,  2, 42,
                           0,   0,  0, 2,  43, 0, 0,  0,  2,  44, 0, 0,  0,  2,  46, 99, 0, 0,
                           2,   48, 0, 0,  0,  2, 49, 0,  0,  0,  2, 50, 0,  0,  0,  247});
  static constexpr auto dry = std::to_array<Byte>(
      {240, 0, 0, 14, 45, 7, 2, 1, 0, 0, 0, 2, 20, 0, 0, 0, 2, 26, 0, 0, 0, 247});
  static constexpr auto on = std::to_array<Byte>({153, 36, 100});
  static constexpr auto off = std::to_array<Byte>({137, 36, 0});
  constexpr auto setup_start = 5056U;
  constexpr auto setup_interval = 3000U;
  std::vector<Event> events;
  unsigned at = setup_start;
  for (auto message : {std::span<const Byte>(enable),
                       std::span<const Byte>(select),
                       std::span<const Byte>(pad),
                       std::span<const Byte>(dry)}) {
    events.push_back({.frame = at, .message = message});
    at += setup_interval;
  }
  for (unsigned i = 0; i < period; ++i) {
    const auto frame = first + (i * spacing);
    events.push_back({.frame = frame, .message = on});
    events.push_back({.frame = frame + gate, .message = off});
  }
  return events;
}

}
