// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "host/macos/runtime.hpp"
#include "host/midi/ump.hpp"

#include <CoreMIDI/MIDIServices.h>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>

namespace sr18::host::macos {

inline constexpr std::size_t midi_capacity = 4096;

class Midi {
public:
  explicit Midi(MidiRoutes routes);
  ~Midi();
  Midi(const Midi &) = delete;
  Midi &operator=(const Midi &) = delete;

  void open();
  [[nodiscard]] bool read(midi::Packet &message) noexcept;
  [[nodiscard]] std::uint64_t dropped() const noexcept;

  [[nodiscard]] bool has_output() const noexcept { return routes_.destination.has_value(); }

  void send(std::uint8_t byte, std::uint64_t host_ticks);

private:
  struct Receiver;
  MidiRoutes routes_;
  std::shared_ptr<Receiver> receiver_;
  midi::DinEncoder encoder_;
  MIDIClientRef client_{};
  MIDIEndpointRef virtual_input_{};
  MIDIPortRef input_{};
  MIDIPortRef output_{};
  MIDIEndpointRef destination_{};
};

}
