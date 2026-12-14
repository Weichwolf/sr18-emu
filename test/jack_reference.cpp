// SPDX-License-Identifier: GPL-3.0-only
#include "host/aot/cache.hpp"
#include "host/audio/pcm.hpp"
#include "host/linux/jack/midi_clock.hpp"
#include "host/linux/jack/playback_timing.hpp"
#include "jack_stimulus.hpp"
#include "vi/boot.hpp"
#include "vi/midi.hpp"

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>
#include <utility>
#include <vector>

namespace sr18::probe {
namespace {
constexpr std::uint64_t core_rate = 400'000'000;
constexpr std::uint64_t boot = 2 * core_rate;
using host::jack::MidiTiming;
constexpr auto limit = capture_frame_limit;

std::uint64_t cycle(std::uint64_t frame) {
  return boot + (frame * core_rate / rate);
}

std::vector<std::byte> load(const std::filesystem::path &path) {
  std::vector<std::byte> data(std::filesystem::file_size(path));
  std::ifstream input(path, std::ios::binary);
  if (!input.read(reinterpret_cast<char *>(data.data()),
                  static_cast<std::streamsize>(data.size()))) {
    throw std::runtime_error("Cannot read " + path.string());
  }
  return data;
}

std::vector<MidiByte>
schedule(const std::filesystem::path &path, unsigned origin, MidiTiming timing) {
  std::ifstream file(path);
  std::vector<MidiByte> wire;
  host::jack::MidiClock clock;
  for (const auto &event : stimulus()) {
    unsigned stamp{};
    unsigned offset{};
    unsigned status{};
    if (!(file >> stamp >> offset >> status) || offset != event.frame % period ||
        status != event.message.front() || stamp - origin >= limit) {
      throw std::runtime_error("Invalid JACK event");
    }
    const auto when = cycle(stamp - origin + 1U);
    const auto packet = clock.schedule(when, event.message, timing);
    if (when != packet.first) { throw std::runtime_error("Overlapping or unordered probe events"); }
    auto cursor = when;
    for (auto byte : event.message) {
      wire.push_back({.cycle = cursor, .value = byte});
      cursor += packet.spacing;
    }
  }
  if (!(file >> std::ws).eof()) { throw std::runtime_error("Unexpected extra JACK events"); }
  return wire;
}

std::vector<MidiByte>
schedule_recorded(const std::filesystem::path &path, unsigned origin, MidiTiming timing) {
  host::jack::MidiClock clock;
  std::vector<MidiByte> wire;
  unsigned previous{};
  for (const auto &row : read_midi_rows(path)) {
    const auto frame = row.frame - origin;
    if (frame < previous || frame >= limit) { throw std::runtime_error("Invalid JACK event time"); }
    previous = frame;
    const auto packet = clock.schedule(cycle(frame + 1U), row.message, timing);
    auto cursor = packet.first;
    for (const auto byte : row.message) {
      wire.push_back({.cycle = cursor, .value = byte});
      cursor += packet.spacing;
    }
  }
  return wire;
}

std::size_t recorded_periods(const std::filesystem::path &path) {
  const auto bytes = std::filesystem::file_size(path);
  const auto blocks = bytes / sizeof(Block);
  if (blocks == 0 || blocks > limit / period || bytes % sizeof(Block) != 0) {
    throw std::runtime_error("Invalid capture size");
  }
  return static_cast<std::size_t>(blocks);
}

struct Output {
  std::vector<float> samples;

  static bool write(void *owner, std::span<const float> data) noexcept {
    auto &out = static_cast<Output *>(owner)->samples;
    if (data.size() > out.capacity() - out.size()) { return false; }
    out.insert(out.end(), data.begin(), data.end());
    return true;
  }
};

using Clock = std::chrono::steady_clock;

struct PeriodSample {
  ExecutionSample state;
  Clock::duration elapsed;
  host::aot::CacheStats cache;
};

void write_profile(const std::filesystem::path &directory,
                   std::span<const PeriodSample> rows,
                   std::span<const float> samples) {
  std::ofstream log(directory / "periods.tsv", std::ios::noreplace);
  log.exceptions(std::ios::badbit | std::ios::failbit);
  log << "end_frame\twall_ns\tcycles\tinstructions\tpc\timask\tilat\tipend\tloaded\tcompiled\n";
  unsigned frame{};
  for (const auto &row : rows) {
    const auto &s = row.state;
    log << frame << '\t'
        << std::chrono::duration_cast<std::chrono::nanoseconds>(row.elapsed).count() << '\t'
        << s.cycles << '\t' << s.instructions << '\t' << s.pc << '\t' << s.imask << '\t' << s.ilat
        << '\t' << s.ipend << '\t' << row.cache.loaded << '\t' << row.cache.compiled << '\n';
    frame += period;
  }
  log.close();
  std::ofstream pcm(directory / "reference.f32", std::ios::noreplace | std::ios::binary);
  pcm.exceptions(std::ios::badbit | std::ios::failbit);
  const auto bytes = std::as_bytes(samples);
  pcm.write(reinterpret_cast<const char *>(bytes.data()),
            static_cast<std::streamsize>(bytes.size()));
  pcm.close();
}

std::vector<float> render(std::span<const std::byte> firmware,
                          host::aot::Cache &cache,
                          std::span<const std::byte> rom,
                          std::span<const MidiByte> input,
                          unsigned end,
                          std::vector<PeriodSample> *profile) {
  Output out;
  out.samples.reserve((limit + 3 * rate) * host::audio::pcm_channels);
  auto pcm = host::audio::PcmStream::create({.owner = &out, .write = Output::write},
                                            host::audio::PcmMode::live);
  if (!pcm) { throw std::runtime_error(pcm.error()); }
  BootOptions options{};
  options.native_preparation = {
      .owner = &cache, .prepare = [](void *owner, const auto &image, const auto &settings) {
        return static_cast<host::aot::Cache *>(owner)->prepare(image, settings);
      }};
  options.sound_rom = rom;
  options.sport_output = pcm->input();
  auto app = Application::create(firmware, options);
  if (!app) { throw std::runtime_error("Cannot initialize offline firmware"); }
  auto advance = [&](unsigned frames) {
    if (app->run_until(cycle(frames)).stop != BootStop::requested_cycle || !pcm->process()) {
      throw std::runtime_error("Offline firmware or PCM stopped");
    }
  };
  advance(0);
  // Match the JACK pipeline and carry the last boot frame.
  auto &samples = out.samples;
  if (samples.size() < 2) { throw std::runtime_error("No boot PCM"); }
  const Frame last{samples[samples.size() - 2], samples.back()};
  const auto first = period + host::jack::playback_prefill_frames(period);
  samples.assign(first * host::audio::pcm_channels, 0.F);
  samples.insert(samples.end(), last.begin(), last.end());
  if (profile != nullptr) {
    profile->reserve((end / period) + 1);
    profile->push_back({.state = app->execution_sample(), .elapsed = {}, .cache = cache.stats()});
  }
  for (unsigned frame = period; frame <= end; frame += period) {
    const auto start = profile != nullptr ? Clock::now() : Clock::time_point{};
    std::size_t n{};
    while (n < input.size() && input[n].cycle <= cycle(frame + 1)) { ++n; }
    if (!app->queue_midi(input.first(n))) { throw std::runtime_error("Offline MIDI queue full"); }
    input = input.subspan(n);
    advance(frame);
    if (profile != nullptr) {
      const auto elapsed = Clock::now() - start;
      profile->push_back(
          {.state = app->execution_sample(), .elapsed = elapsed, .cache = cache.stats()});
    }
  }
  if (!input.empty() || samples.size() < host::audio::pcm_channels * end) {
    throw std::runtime_error("Incomplete offline output");
  }
  if (app->dropped_midi_bytes() != 0) { throw std::runtime_error("Offline UART lost input"); }
  return std::move(out.samples);
}

bool compare(std::span<const float> samples, std::span<const Block> audio, unsigned origin) {
  unsigned differences{};
  unsigned silent_differences{};
  unsigned discontinuities{};
  auto expected = audio.front().start;
  for (const auto &block : audio) {
    if (block.start != expected) { ++discontinuities; }
    expected = block.start + period;
    const auto at = block.start - origin;
    if (at > limit - period || at + period > samples.size() / 2) {
      throw std::runtime_error("Invalid capture time");
    }
    if (!std::ranges::equal(std::as_bytes(std::span(block.samples)),
                            std::as_bytes(samples.subspan(at * host::audio::pcm_channels,
                                                          period * host::audio::pcm_channels)))) {
      if (differences == 0) {
        std::cout << "First differing period at JACK frame " << block.start << '\n';
      }
      ++differences;
      if (std::ranges::all_of(block.samples, [](const Frame &frame) { return frame == Frame{}; })) {
        ++silent_differences;
      }
    }
  }
  std::cout << differences << " differing periods of " << audio.size() << ", " << silent_differences
            << " of them silent, " << discontinuities << " clock discontinuities\n";
  return differences == 0 && discontinuities == 0;
}
}
}

int main(int argc, char **argv) try {
  int option = 7;
  const bool packets = argc > option && std::string_view(argv[option]) == "--jack-packets";
  if (packets) { ++option; }
  const bool stamped = argc > option && std::string_view(argv[option]) == "--stamped-midi";
  if (stamped) { ++option; }
  const bool profiling = argc == option + 2 && std::string_view(argv[option]) == "--profile";
  if (argc != option && !profiling) {
    throw std::runtime_error("Usage: sr18-jack-reference FIRMWARE ROM CACHE FIRST_FRAME EVENTS "
                             "CAPTURE [--jack-packets] [--stamped-midi] [--profile NEW_DIRECTORY]");
  }
  unsigned origin{};
  const std::string text(argv[4]);
  const auto *last = text.data() + text.size();
  const auto parsed = std::from_chars(text.data(), last, origin);
  if (parsed.ec != std::errc{} || parsed.ptr != last) {
    throw std::runtime_error("Invalid JACK first frame");
  }
  using sr18::host::jack::MidiTiming;
  const auto timing = packets ? MidiTiming::packets : MidiTiming::din;
  const auto input = stamped ? sr18::probe::schedule_recorded(argv[5], origin, timing)
                             : sr18::probe::schedule(argv[5], origin, timing);
  const auto periods = stamped ? sr18::probe::recorded_periods(argv[6]) : sr18::probe::periods;
  std::vector<sr18::probe::Block> audio(periods);
  auto bytes = std::as_writable_bytes(std::span(audio));
  std::ifstream capture(argv[6], std::ios::binary);
  if (!capture.read(reinterpret_cast<char *>(bytes.data()),
                    static_cast<std::streamsize>(bytes.size())) ||
      capture.peek() != std::char_traits<char>::eof()) {
    throw std::runtime_error("Invalid capture size");
  }
  const auto end = audio.back().start - origin;
  if (end > sr18::probe::limit - sr18::probe::period || end % sr18::probe::period != 0) {
    throw std::runtime_error("Invalid last JACK frame");
  }
  auto cache = sr18::host::aot::Cache::open(argv[3]);
  if (!cache) { throw std::runtime_error(cache.error()); }
  std::vector<sr18::probe::PeriodSample> profile;
  if (profiling && !std::filesystem::create_directory(argv[option + 1])) {
    throw std::runtime_error("Profile directory must be new");
  }
  const auto samples = sr18::probe::render(sr18::probe::load(argv[1]),
                                           *cache,
                                           sr18::probe::load(argv[2]),
                                           input,
                                           end + sr18::probe::period,
                                           profiling ? &profile : nullptr);
  if (profiling) {
    sr18::probe::write_profile(
        argv[option + 1],
        profile,
        std::span(samples).first((end + sr18::probe::period) * sr18::host::audio::pcm_channels));
  }
  return sr18::probe::compare(samples, audio, origin) ? 0 : 1;
} catch (const std::exception &error) {

  std::cerr << error.what() << '\n';
  return 2;
}
