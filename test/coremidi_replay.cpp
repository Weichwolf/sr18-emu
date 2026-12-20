// SPDX-License-Identifier: GPL-3.0-only
#include "host/midi/smf.hpp"
#include "host/midi/ump.hpp"

#include <CoreFoundation/CFString.h>
#include <CoreMIDI/MIDIServices.h>
#include <MacTypes.h>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <exception>
#include <iostream>
#include <limits>
#include <mach/mach_time.h>
#include <stdexcept>
#include <string_view>
#include <thread>

namespace {

class Sender {
public:
  Sender() = default;
  Sender(const Sender &) = delete;
  Sender &operator=(const Sender &) = delete;

  ~Sender() {
    if (client_ != 0) { MIDIClientDispose(client_); }
  }

  void open() {
    if (MIDIClientCreate(CFSTR("SR-18 load test"), nullptr, nullptr, &client_) != noErr ||
        MIDIOutputPortCreate(client_, CFSTR("Replay"), &port_) != noErr) {
      throw std::runtime_error("Cannot open the CoreMIDI replay port");
    }
    using namespace std::chrono_literals;
    const auto deadline = std::chrono::steady_clock::now() + 2s;
    do {
      for (ItemCount index = 0; index < MIDIGetNumberOfDestinations(); ++index) {
        const auto endpoint = MIDIGetDestination(index);
        CFStringRef name{};
        if (MIDIObjectGetStringProperty(endpoint, kMIDIPropertyName, &name) != noErr) { continue; }
        const auto matches = CFEqual(name, CFSTR("SR-18 MIDI In"));
        CFRelease(name);
        if (matches) {
          if (destination_ != 0) { throw std::runtime_error("Multiple SR-18 MIDI destinations"); }
          destination_ = endpoint;
        }
      }
      if (destination_ != 0) { return; }
      std::this_thread::sleep_for(10ms);
    } while (std::chrono::steady_clock::now() < deadline);
    throw std::runtime_error("Cannot find SR-18 MIDI In");
  }

  void send(const sr18::host::midi::DinEncoder::Batch &batch, MIDITimeStamp when) const {
    MIDIEventList list{};
    auto *packet = MIDIEventListInit(&list, kMIDIProtocol_1_0);
    packet = MIDIEventListAdd(&list, sizeof(list), packet, when, batch.size, batch.words.data());
    if (packet == nullptr || MIDISendEventList(port_, destination_, &list) != noErr) {
      throw std::runtime_error("CoreMIDI did not accept replay packet");
    }
  }

private:
  MIDIClientRef client_{};
  MIDIPortRef port_{};
  MIDIEndpointRef destination_{};
};

}

int main(int argc, char **argv) try {
  const bool report_notes = argc == 3 && std::string_view(argv[2]) == "--note-timestamps";
  if (argc != 2 && !report_notes) {
    throw std::runtime_error("Usage: sr18-coremidi-replay SCORE.mid [--note-timestamps]");
  }
  using namespace std::chrono_literals;
  using sr18::host::midi::Smf;

  Smf file(argv[1]);
  Sender sender;
  sender.open();
  mach_timebase_info_data_t timebase{};
  if (mach_timebase_info(&timebase) != KERN_SUCCESS || timebase.numer == 0 || timebase.denom == 0) {
    throw std::runtime_error("Cannot read the MIDI host clock");
  }
  constexpr auto frequency = 1'000'000'000U;
  const auto origin = mach_absolute_time();
  const auto start = std::chrono::steady_clock::now() + 100ms;
  const auto lead = 2ms;
  sr18::host::midi::DinEncoder encoder(0);
  sr18::host::midi::Ump decoder(0);
  std::size_t packets{};
  while (const auto event = file.next()) {
    if (event->kind == Smf::Kind::meta) { continue; }
    const auto ns = event->time.ceil_ticks(frequency);
    constexpr auto max_duration = std::chrono::nanoseconds(60s).count();
    if (ns > static_cast<std::uint64_t>(max_duration)) {
      throw std::runtime_error("CoreMIDI test score exceeds 60 seconds");
    }
    const auto when = start + std::chrono::nanoseconds(ns);
    std::this_thread::sleep_until(when - lead);
    const auto elapsed = std::chrono::duration_cast<std::chrono::nanoseconds>(100ms).count();
    const auto ticks = (ns + static_cast<std::uint64_t>(elapsed)) * timebase.denom / timebase.numer;
    for (const auto byte : event->bytes) {
      const auto batch = encoder.push(byte);
      if (batch.size == 0) { continue; }
      sender.send(batch, origin + ticks);
      auto words = batch.data();
      while (!words.empty()) {
        const auto size = (words.front() >> 28U) == 3U ? 2U : 1U;
        if (const auto packet = decoder.decode(words.first(size), origin + ticks)) {
          ++packets;
          if (report_notes && packet->size == 3 && (packet->bytes[0] & 0xf0U) == 0x90U &&
              packet->bytes[2] != 0) {
            std::cout << "Note On host ticks: " << packet->timestamp << '\n';
          }
        }
        words = words.subspan(size);
      }
    }
  }
  const auto end = file.time().ceil_ticks(frequency);
  if (end > static_cast<std::uint64_t>(std::chrono::nanoseconds(60s).count())) {
    throw std::runtime_error("CoreMIDI test score exceeds 60 seconds");
  }
  std::this_thread::sleep_until(start + std::chrono::nanoseconds(end));
  std::cout << "CoreMIDI packets sent: " << packets << '\n';
  return EXIT_SUCCESS;
} catch (const std::exception &error) {

  std::cerr << error.what() << '\n';
  return EXIT_FAILURE;
}
