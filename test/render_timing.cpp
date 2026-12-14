// SPDX-License-Identifier: GPL-3.0-only
#include "host/linux/jack/render_timing.hpp"

#include "host/linux/jack/midi_clock.hpp"
#include "host/linux/jack/midi_period.hpp"
#include "host/linux/jack/period_clock.hpp"

#include <array>
#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <thread>

namespace {

using sr18::host::jack::RenderTiming;
using std::chrono::microseconds;
using std::chrono::nanoseconds;
constexpr auto budget = std::chrono::duration<double>(64.0 / 44'100.0);

bool check_midi_clock() {
  using sr18::host::jack::MidiClock;
  using sr18::host::jack::MidiTiming;
  constexpr auto note = std::to_array<std::uint8_t>({0x99, 36, 100});
  constexpr auto program = std::to_array<std::uint8_t>({0xc9, 10});
  constexpr auto sysex = std::to_array<std::uint8_t>({0xf0, 1, 0xf7});
  constexpr auto truncated = std::to_array<std::uint8_t>({0x99, 36});
  constexpr auto interleaved = std::to_array<std::uint8_t>({0x99, 0xf8, 100});
  constexpr auto timestamp = 800'000'000ULL;
  constexpr auto wire = 128'000ULL;
  constexpr auto packet = 32'000ULL;
  MidiClock din;
  MidiClock packets;
  const auto standard = din.schedule(timestamp, note, MidiTiming::din);
  const auto first = packets.schedule(timestamp, note, MidiTiming::packets);
  const auto second = packets.schedule(timestamp, program, MidiTiming::packets);
  const auto system = packets.schedule(timestamp, sysex, MidiTiming::packets);
  const auto wire_free = packets.wire_free_cycle();
  const auto later = timestamp + (10 * wire);
  return standard.first == timestamp && standard.spacing == wire && first.first == timestamp &&
         first.spacing == packet && second.first == timestamp + note.size() * wire &&
         second.spacing == packet && system.first == second.first + program.size() * wire &&
         system.spacing == wire && wire_free == system.first + sysex.size() * wire &&
         packets.schedule(later, note, MidiTiming::packets).first == later &&
         packets.schedule(later, truncated, MidiTiming::packets).spacing == wire &&
         packets.schedule(later, interleaved, MidiTiming::packets).spacing == wire;
}

bool check_midi_period() {
  using sr18::host::jack::MidiPeriod;
  using Event = MidiPeriod<16>::Event;
  constexpr auto note = std::to_array<std::uint8_t>({0x99, 36, 100});
  constexpr auto program = std::to_array<std::uint8_t>({0xc9, 10});
  constexpr auto sysex = std::to_array<std::uint8_t>({0xf0, 0x7d, 0x11, 0x22, 0xf7});
  constexpr auto other_sysex = std::to_array<std::uint8_t>({0xf0, 0x7d, 0x11, 0x23, 0xf7});
  MidiPeriod<16> period;
  period.begin(false);
  period.accepted(4, program);
  period.accepted(8, note);
  if (period.classify(8, note) != Event::fresh) { return false; }
  period.accepted(8, note);
  period.accepted(8, sysex);

  period.begin(true);
  if (period.classify(4, program) != Event::repeated ||
      period.classify(8, sysex) != Event::repeated || period.classify(8, note) != Event::repeated ||
      period.classify(8, note) != Event::repeated || period.classify(9, note) != Event::fresh ||
      period.classify(8, other_sysex) != Event::fresh) {
    return false;
  }
  period.accepted(9, note);
  if (period.classify(9, note) != Event::fresh) { return false; }
  period.accepted(8, other_sysex);

  period.begin(true);
  if (period.classify(9, note) != Event::repeated ||
      period.classify(8, other_sysex) != Event::unknown ||
      period.classify(8, sysex) != Event::repeated) {
    return false;
  }
  period.begin(false);
  return period.classify(9, note) == Event::fresh;
}

bool check_period_clock() {
  sr18::host::jack::PeriodClock clock;
  constexpr std::uint64_t frames = 64;
  constexpr std::uint64_t boundary = std::uint64_t{1} << 32;
  constexpr auto timeout = std::chrono::milliseconds(1);
  // Timeouts and skipped periods must not synthesize output requests.
  clock.wait(0, timeout);
  if (clock.frames() != 0 || clock.wire_reserved_through(0)) { return false; }
  clock.publish(boundary - frames, boundary - frames);
  clock.publish(boundary, boundary);
  clock.wait(boundary - frames, timeout);
  if (clock.frames() != boundary || !clock.wire_reserved_through(boundary - 1) ||
      clock.wire_reserved_through(boundary)) {
    return false;
  }

  // Model MIDI payload publication. The writer cannot reuse its slot
  // until the renderer has consumed the preceding period.
  constexpr std::uint64_t count = 1024;
  std::atomic<std::uint64_t> consumed{};
  std::uint64_t payload{};
  const std::jthread callback([&] {
    for (std::uint64_t i = 0; i < count; ++i) {
      while (consumed.load(std::memory_order_acquire) != i) { std::this_thread::yield(); }
      payload = i + 1;
      clock.publish(boundary + ((i + 1) * frames), boundary + i + 1);
    }
  });
  bool valid = true;
  for (std::uint64_t i = 0; i < count; ++i) {
    const auto previous = boundary + (i * frames);
    while (clock.frames() == previous) { clock.wait(previous, timeout); }
    valid = valid && clock.frames() == previous + frames && payload == i + 1 &&
            clock.wire_reserved_through(boundary + i) &&
            !clock.wire_reserved_through(boundary + i + 1);
    consumed.store(i + 1, std::memory_order_release);
  }
  return valid;
}

bool check_playback_clock() {
  using sr18::host::jack::PlaybackClock;
  constexpr auto frames = 64U;
  constexpr auto last_period = std::uint32_t{0} - frames;
  constexpr std::array stamps{last_period, 0U, 0U, 0U, frames, 3 * frames, frames, 2 * frames};
  constexpr std::array starts{
      0U, frames, frames, frames, 2 * frames, 4 * frames, 5 * frames, 6 * frames};
  constexpr std::array discontinuities{false, false, true, true, false, true, true, false};
  PlaybackClock clock;
  for (std::size_t i = 0; i < stamps.size(); ++i) {
    const auto period = clock.observe(stamps[i], frames);
    const bool repeated = i != 0 && stamps[i] == stamps[i - 1];
    if (period.start != starts[i] || period.first != (i == 0) ||
        period.discontinuity != discontinuities[i] || period.repeated != repeated) {
      return false;
    }
  }
  return true;
}

bool check_render_timing() {
  constexpr auto half_us = 500U;
  constexpr auto whole_us = 1451U;
  constexpr auto first_peak = 20'000U;
  constexpr auto second_peak = 30'000U;
  RenderTiming timing;
  if (timing.summary().periods != 0 || timing.summary().p99_us != 0) { return false; }

  // Both truncate to 1451 us. Only the second exceeds 64 frames at 44.1 kHz.
  timing.record(3, microseconds{whole_us}, budget);
  timing.record(0, microseconds{whole_us} + nanoseconds{half_us}, budget);
  const auto pair = timing.summary();
  if (pair.periods != 2 || pair.late_starts != 1 || pair.max_backlog != 3 ||
      pair.over_budget != 1 || pair.p99_us != whole_us || pair.max_us != whole_us) {
    return false;
  }

  constexpr std::size_t hundred = 100;
  for (std::size_t i = 2; i < hundred - 1; ++i) {
    timing.record(0, std::chrono::milliseconds{1}, budget);
  }
  timing.record(0, microseconds{first_peak}, budget);
  const auto first = timing.summary();
  if (first.periods != hundred || first.p99_us != whole_us || first.max_us != first_peak ||
      first.over_budget != 2 || first.late_starts != 1) {
    return false;
  }
  timing.record(1, microseconds{second_peak}, budget);
  const auto next = timing.summary();
  return next.periods == hundred + 1 && next.p99_us == RenderTiming::overflow_us &&
         next.max_us == second_peak && next.late_starts == 2 && next.max_backlog == 3 &&
         next.over_budget == 3;
}

}

int main() {
  if (!check_midi_clock() || !check_midi_period()) {
    std::cerr << "Unexpected JACK MIDI byte schedule\n";
    return EXIT_FAILURE;
  }
  if (!check_period_clock() || !check_playback_clock()) {
    std::cerr << "Unexpected JACK period publication\n";
    return EXIT_FAILURE;
  }
  if (!check_render_timing()) {
    std::cerr << "Unexpected JACK render timing summary\n";
    return EXIT_FAILURE;
  }
  return EXIT_SUCCESS;
}
