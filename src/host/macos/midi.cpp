// SPDX-License-Identifier: GPL-3.0-only
#include "host/macos/midi.hpp"

#include "host/macos/spsc_queue.hpp"

#include <CoreFoundation/CFString.h>
#include <CoreMIDI/MIDIServices.h>
#include <MacTypes.h>
#include <array>
#include <atomic>
#include <format>
#include <mach/mach_time.h>
#include <span>
#include <stdexcept>
#include <string_view>

namespace sr18::host::macos {
namespace {

constexpr std::array ump_sizes{1U, 1U, 1U, 2U, 2U, 4U, 1U, 1U, 2U, 2U, 2U, 3U, 3U, 4U, 4U, 4U};

void require(OSStatus status, std::string_view operation) {
  if (status != noErr) { throw std::runtime_error(std::format("{} ({})", operation, status)); }
}

MIDIEndpointRef endpoint(MIDIUniqueID id, MIDIObjectType expected) {
  MIDIObjectRef object{};
  MIDIObjectType kind{};
  require(MIDIObjectFindByUniqueID(id, &object, &kind), "Find CoreMIDI endpoint");
  if (object == 0 || (kind != expected && kind != (expected | kMIDIObjectType_ExternalMask))) {
    throw std::runtime_error(std::format("Unexpected CoreMIDI endpoint type for ID {}", id));
  }
  return object;
}

}

struct Midi::Receiver {
  explicit Receiver(std::uint8_t group) : decoder(group) {}

  static_assert(std::atomic<std::uint64_t>::is_always_lock_free);
  SpscQueue<midi::Packet, midi_capacity + 1> messages;
  std::atomic<std::uint64_t> lost;
  std::atomic_flag receiving;
  midi::Ump decoder;

  void receive(const MIDIEventList &list) noexcept {
    if (receiving.test_and_set(std::memory_order_acquire)) {
      lost.fetch_add(1, std::memory_order_relaxed);
      return;
    }
    enqueue(list);
    receiving.clear(std::memory_order_release);
  }

  void enqueue(const MIDIEventList &list) noexcept {
    auto budget = midi_capacity;
    const auto now = mach_absolute_time();
    const auto *packet = &list.packet[0];
    for (UInt32 index = 0; index < list.numPackets; ++index) {
      if (budget == 0) {
        lost.fetch_add(1, std::memory_order_relaxed);
        return;
      }
      --budget;
      auto words = std::span(packet->words, packet->wordCount);
      const auto ticks = packet->timeStamp == 0 ? now : packet->timeStamp;
      while (!words.empty()) {
        const auto size = ump_sizes[words.front() >> 28U];
        if (budget == 0 || words.size() < size) {
          lost.fetch_add(1, std::memory_order_relaxed);
          return;
        }
        --budget;
        const auto message = decoder.decode(words.first(size), ticks);
        if (decoder.error() != nullptr || (message && !messages.push(*message))) {
          decoder.reset();
          lost.fetch_add(1, std::memory_order_relaxed);
          return;
        }
        words = words.subspan(size);
      }
      if (index + 1 < list.numPackets) { packet = MIDIEventPacketNext(packet); }
    }
  }
};

Midi::Midi(MidiRoutes routes)
    : routes_(routes),
      receiver_(std::make_shared<Receiver>(routes_.group)),
      encoder_(routes_.group) {}

Midi::~Midi() {
  if (input_ != 0) { MIDIPortDispose(input_); }
  if (output_ != 0) { MIDIPortDispose(output_); }
  if (virtual_input_ != 0) { MIDIEndpointDispose(virtual_input_); }
  if (client_ != 0) { MIDIClientDispose(client_); }
}

void Midi::open() {
  require(MIDIClientCreate(CFSTR("sr18-emu"), nullptr, nullptr, &client_),
          "Create CoreMIDI client");
  const auto owner = receiver_;
  auto *const receiver = owner.get();
  MIDIReceiveBlock callback = ^(const MIDIEventList *list, void *)__attribute__((nonblocking)) {
    // Retain the queue for the callback's lifetime.
    static_cast<void>(&owner);
    if (list != nullptr && list->protocol == kMIDIProtocol_1_0) { receiver->receive(*list); }
  };

  if (routes_.source) {
    const auto source = endpoint(*routes_.source, kMIDIObjectType_Source);
    require(MIDIInputPortCreateWithProtocol(
                client_, CFSTR("SR-18 MIDI In"), kMIDIProtocol_1_0, &input_, callback),
            "Create SR-18 CoreMIDI input port");
    require(MIDIPortConnectSource(input_, source, nullptr), "Connect CoreMIDI source");
  } else {
    require(MIDIDestinationCreateWithProtocol(
                client_, CFSTR("SR-18 MIDI In"), kMIDIProtocol_1_0, &virtual_input_, callback),
            "Create SR-18 CoreMIDI destination");
  }
  if (routes_.destination) {
    destination_ = endpoint(*routes_.destination, kMIDIObjectType_Destination);
    require(MIDIOutputPortCreate(client_, CFSTR("SR-18 MIDI Out"), &output_),
            "Create SR-18 CoreMIDI output port");
  }
}

bool Midi::read(midi::Packet &message) noexcept {
  return receiver_->messages.pop(message);
}

std::uint64_t Midi::dropped() const noexcept {
  return receiver_->lost.load(std::memory_order_relaxed);
}

void Midi::send(std::uint8_t byte, std::uint64_t host_ticks) {
  const auto batch = encoder_.push(byte);
  if (batch.size == 0) { return; }
  MIDIEventList list{};
  auto *packet = MIDIEventListInit(&list, kMIDIProtocol_1_0);
  packet =
      MIDIEventListAdd(&list, sizeof(list), packet, host_ticks, batch.size, batch.words.data());
  if (packet == nullptr) { throw std::runtime_error("CoreMIDI output event exceeds packet space"); }
  require(MIDISendEventList(output_, destination_, &list), "Send SR-18 MIDI output");
}

}
