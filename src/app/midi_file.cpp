// SPDX-License-Identifier: GPL-3.0-only
#include "app/midi_file.hpp"

#include "host/guest_clock.hpp"
#include "host/midi/smf.hpp"
#include "host/midi_clock.hpp"

#include <algorithm>
#include <limits>
#include <optional>
#include <stdexcept>

namespace sr18::app {

MidiFile load_midi_file(const std::filesystem::path &path, std::uint64_t tail_seconds) {
  using host::midi::Smf;
  constexpr auto maximum = std::numeric_limits<std::uint64_t>::max();
  constexpr auto rate = static_cast<std::uint32_t>(host::core_rate);
  constexpr std::uint8_t sysex_start = 0xf0, sysex_end = 0xf7, realtime = 0xf8;
  Smf file(path);
  MidiFile result{};
  std::optional<std::uint16_t> exclusive_track;
  auto next = host::boot_cycles;
  while (const auto event = file.next()) {
    if (event->kind == Smf::Kind::meta) { continue; }
    const auto elapsed = event->time.ceil_ticks(rate);
    if (elapsed > maximum - host::boot_cycles) {
      throw std::runtime_error("MIDI file event exceeds emulated time");
    }
    next = std::max(next, host::boot_cycles + elapsed);
    for (const auto byte : event->bytes) {
      if (byte == sysex_start) {
        if (exclusive_track) { throw std::runtime_error("MIDI tracks overlap inside SysEx"); }
        exclusive_track = event->track;
      } else if (exclusive_track && byte < realtime) {
        if (*exclusive_track != event->track || (byte >= 0x80 && byte != sysex_end)) {
          throw std::runtime_error("MIDI tracks overlap inside SysEx");
        }
        if (byte == sysex_end) { exclusive_track.reset(); }
      }
      if (maximum - next < host::MidiClock::serial) {
        throw std::runtime_error("MIDI file exceeds emulated time");
      }
      next += host::MidiClock::serial;
      result.events.push_back({.cycle = next, .value = byte});
    }
  }
  if (exclusive_track) { throw std::runtime_error("MIDI file ends inside SysEx"); }
  const auto end = file.time().ceil_ticks(rate);
  if (end > maximum - host::boot_cycles) { throw std::runtime_error("MIDI file is too long"); }
  const auto finish = std::max(host::boot_cycles + end, next);
  if (tail_seconds > (maximum - finish) / host::core_rate) {
    throw std::runtime_error("MIDI file tail exceeds emulated time");
  }
  result.end_cycle = finish + tail_seconds * host::core_rate;
  return result;
}

}
