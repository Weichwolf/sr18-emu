// SPDX-License-Identifier: GPL-3.0-only
#include "jack_stimulus.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cstddef>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <jack/jack.h>
#include <jack/midiport.h>
#include <jack/types.h>
#include <memory>
#include <span>
#include <stdexcept>
#include <string_view>
#include <thread>
#include <vector>

namespace sr18::probe {
namespace {
// Two strikes on a disposable board warm the note and release paths.
void rehearsal() {
  constexpr auto cycles = std::to_array<unsigned>({840'000'000,
                                                   872'000'000,
                                                   904'000'000,
                                                   936'000'000,
                                                   1'000'000'000,
                                                   1'140'000'000,
                                                   1'192'000'000,
                                                   1'332'000'000});
  constexpr auto serial_frame = 128'000U;
  const auto events = stimulus();
  for (std::size_t i = 0; i < cycles.size(); ++i) {
    auto cycle = cycles[i];
    for (auto byte : events[i].message) {
      std::cout << cycle << ' ' << static_cast<unsigned>(byte) << '\n';
      cycle += serial_frame;
    }
  }
}

struct Probe {
  jack_client_t *source{};
  jack_client_t *sink{};
  jack_port_t *midi{};
  jack_port_t *left{};
  jack_port_t *right{};
  std::vector<Block> audio;
  std::vector<MidiRow> rows;
  std::vector<Event> events;
  std::atomic<bool> armed, done, failed;
  unsigned elapsed{}, sent{}, captured{};
};

int send(jack_nframes_t count, void *owner) noexcept {
  auto &p = *static_cast<Probe *>(owner);
  void *port = jack_port_get_buffer(p.midi, count);
  jack_midi_clear_buffer(port);
  if (!p.armed || p.sent == p.events.size()) { return 0; }
  if (count != period) {
    p.failed = true;
    return 0;
  }
  while (p.sent < p.events.size()) {
    auto &event = p.events[p.sent];
    const auto offset = event.frame - p.elapsed;
    if (offset >= count) { break; }
    if (jack_midi_event_write(port, offset, event.message.data(), event.message.size()) != 0) {
      p.failed = true;
      return 0;
    }
    event.timestamp = jack_last_frame_time(p.source) + offset;
    ++p.sent;
  }
  p.elapsed += count;
  return 0;
}

int receive(jack_nframes_t count, void *owner) noexcept {
  auto &p = *static_cast<Probe *>(owner);
  if (!p.armed || p.done) { return 0; }
  if (count != period) {
    p.failed = true;
    return 0;
  }
  auto &block = p.audio[p.captured++];
  block.start = jack_last_frame_time(p.sink);
  auto channel = [count](jack_port_t *port) {
    return std::span(static_cast<const float *>(jack_port_get_buffer(port, count)), period);
  };
  const auto l = channel(p.left);
  const auto r = channel(p.right);
  for (unsigned i = 0; i < count; ++i) { block.samples[i] = {l[i], r[i]}; }
  if (p.captured == p.audio.size()) { p.done = true; }
  return 0;
}

using Client = std::unique_ptr<jack_client_t, decltype(&jack_client_close)>;

Client open_client(const char *name) {
  Client client(jack_client_open(name, JackNoStartServer, nullptr), jack_client_close);
  if (!client || jack_get_sample_rate(client.get()) != rate ||
      jack_get_buffer_size(client.get()) != period) {
    throw std::runtime_error("Expected a running JACK server at 44100 Hz and 64 frames");
  }
  return client;
}

void capture(Probe &p) {
  auto source = open_client("sr18-probe-source");
  auto sink = open_client("sr18-probe-sink");
  p.source = source.get();
  p.sink = sink.get();
  p.midi = jack_port_register(p.source, "out", JACK_DEFAULT_MIDI_TYPE, JackPortIsOutput, 0);
  p.left = jack_port_register(p.sink, "left", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
  p.right = jack_port_register(p.sink, "right", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
  if (p.midi == nullptr || p.left == nullptr || p.right == nullptr ||
      jack_set_process_callback(p.source, send, &p) != 0 ||
      jack_set_process_callback(p.sink, receive, &p) != 0 || jack_activate(p.source) != 0 ||
      jack_activate(p.sink) != 0 ||
      jack_connect(p.sink, "sr18-emu:left", jack_port_name(p.left)) != 0 ||
      jack_connect(p.sink, "sr18-emu:right", jack_port_name(p.right)) != 0 ||
      jack_connect(p.source, jack_port_name(p.midi), "sr18-emu:midi_in") != 0) {
    throw std::runtime_error("Cannot connect JACK probe to sr18-emu");
  }
  p.armed = true;
  constexpr auto poll_interval = std::chrono::milliseconds(20);
  const auto capture_time = std::chrono::seconds(p.audio.size() * period / rate);
  constexpr auto grace = std::chrono::seconds(12);
  const auto deadline =
      std::chrono::steady_clock::now() + std::max(std::chrono::seconds(60), capture_time + grace);
  while (!p.done && !p.failed && std::chrono::steady_clock::now() < deadline) {
    std::this_thread::sleep_for(poll_interval);
  }
  if (jack_deactivate(p.source) != 0 || jack_deactivate(p.sink) != 0 || !p.done || p.failed ||
      p.sent != p.events.size()) {
    throw std::runtime_error("Incomplete capture or failed MIDI write");
  }
}

void load_stimulus(Probe &probe, const std::filesystem::path &path) {
  probe.rows = read_midi_rows(path);
  if (!std::ranges::is_sorted(probe.rows, {}, &MidiRow::frame) ||
      probe.rows.back().frame >= capture_frame_limit - rate - period) {
    throw std::runtime_error("Stimulus frames must be in order and within the capture limit");
  }
  probe.events.reserve(probe.rows.size());
  for (const auto &row : probe.rows) {
    probe.events.push_back({.frame = row.frame, .message = row.message});
  }
  const auto end = probe.rows.back().frame + rate;
  probe.audio.resize((end + period - 1) / period);
}
}
}

int main(int argc, char **argv) try {
  const bool custom = argc == 4 && std::string_view(argv[2]) == "--stimulus";
  if (argc != 2 && !custom) {
    throw std::runtime_error(
        "Usage: sr18-jack-probe NEW_CAPTURE [--stimulus MIDI_EVENTS] | --rehearsal");
  }
  if (std::string_view(argv[1]) == "--rehearsal") {
    if (custom) { throw std::runtime_error("Use the rehearsal from the custom stimulus"); }
    sr18::probe::rehearsal();
    return std::cout.good() ? 0 : 1;
  }
  sr18::probe::Probe probe;
  if (custom) {
    sr18::probe::load_stimulus(probe, argv[3]);
  } else {
    probe.events = sr18::probe::stimulus();
    probe.audio.resize(sr18::probe::periods);
  }
  std::ofstream file(argv[1], std::ios::binary | std::ios::noreplace);
  file.exceptions(std::ios::badbit | std::ios::failbit);
  capture(probe);
  auto audio = std::as_bytes(std::span(probe.audio));
  file.write(reinterpret_cast<const char *>(audio.data()),
             static_cast<std::streamsize>(audio.size()));
  file.close();
  for (const auto &event : probe.events) {
    std::cout << event.timestamp;
    if (custom) {
      std::cout << ' ' << event.message.size();
      for (const auto byte : event.message) { std::cout << ' ' << static_cast<unsigned>(byte); }
    } else {
      std::cout << ' ' << event.frame % sr18::probe::period << ' '
                << static_cast<unsigned>(event.message.front());
    }
    std::cout << '\n';
  }
  return 0;
} catch (const std::exception &e) {

  std::cerr << e.what() << '\n';
  return 1;
}
