// SPDX-License-Identifier: GPL-3.0-only
#include "host/aot/cache.hpp"
#include "host/audio/pcm.hpp"
#include "vi/boot.hpp"
#include "vi/midi.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <ctime>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <ratio>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

#ifdef __linux__
#include <sys/resource.h>
extern "C" {
#include <time.h>
}
#if defined(__GLIBC__) && __has_include(<bits/time.h>)
#include <bits/time.h>
#endif
#if defined(__GLIBC__) && __has_include(<bits/types/struct_rusage.h>)
#include <bits/types/struct_rusage.h>
#endif
#endif

namespace {
using Clock = std::chrono::steady_clock;
using sr18::host::audio::PcmStream;
constexpr std::uint64_t rate = sr18::host::audio::pcm_rate;
constexpr std::uint64_t period = 64;
constexpr std::uint64_t core_rate = 400'000'000;
constexpr std::uint64_t end_cycle = 1'220'000'000;
constexpr std::uint64_t boot_cycles = 457'000'000;
constexpr auto first_tick = 500'128'000U;
constexpr auto milliseconds = 1000.0;
constexpr auto deadline_ms = milliseconds * period / rate;

std::vector<sr18::MidiByte> pattern() {
  std::vector<sr18::MidiByte> events;
  const auto packet = [&events](std::uint64_t cycle, std::span<const std::uint8_t> bytes) {
    constexpr auto serial_frame = 128'000U;
    for (const auto value : bytes) {
      cycle += serial_frame;
      events.push_back({.cycle = cycle, .value = value});
    }
  };
  // Parameter writes used by the external clock replay.
  static constexpr auto clock_setup = std::to_array<std::uint8_t>(
      {0xf0, 0, 0, 0x0e, 0x2d, 7, 2, 57, 1, 0, 0, 2, 60, 1, 0, 0, 0xf7});
  static constexpr auto pattern_setup = std::to_array<std::uint8_t>(
      {0xf0, 0, 0, 0x0e, 0x2d, 7, 2, 1, 0, 0, 0, 2, 20, 0, 0, 0, 2, 26, 0, 0, 0, 0xf7});
  constexpr auto setup_start = 460'000'000U;
  constexpr auto select_start = 476'000'000U;
  packet(setup_start, clock_setup);
  packet(select_start, pattern_setup);
  constexpr auto start = sr18::MidiByte{.cycle = 495'128'000, .value = 0xfa};
  constexpr auto stop = sr18::MidiByte{.cycle = 1'170'128'000, .value = 0xfc};
  constexpr auto ticks = 80U;
  constexpr auto ticks_per_second = 48U;
  constexpr auto clock_byte = 0xf8U;
  events.push_back(start);
  for (unsigned i = 0; i < ticks; ++i) {
    events.push_back(
        {.cycle = first_tick + (((i * core_rate) + (ticks_per_second / 2)) / ticks_per_second),
         .value = clock_byte});
  }
  events.push_back(stop);
  return events;
}

std::vector<std::byte> read_file(const std::filesystem::path &path) {
  std::vector<std::byte> contents(std::filesystem::file_size(path));
  std::ifstream stream(path, std::ios::binary);
  if (!stream.read(reinterpret_cast<char *>(contents.data()),
                   static_cast<std::streamsize>(contents.size()))) {
    throw std::runtime_error("Could not read " + path.string());
  }
  return contents;
}

struct Capture {
  std::vector<sr18::SportWord> words;
  std::vector<float> samples;
  bool overflow{};
  PcmStream pcm;
  sr18::SportOutput input;

  static bool write(void *owner, std::span<const float> data) noexcept {
    auto &out = static_cast<Capture *>(owner)->samples;
    if (data.size() > out.capacity() - out.size()) { return false; }
    out.insert(out.end(), data.begin(), data.end());
    return true;
  }

  static void emit(void *owner, sr18::SportWord word) noexcept {
    auto &out = *static_cast<Capture *>(owner);
    if (out.words.size() == out.words.capacity()) {
      out.overflow = true;
      return;
    }
    out.words.push_back(word);
    out.input.emit(out.input.owner, word);
  }

  Capture()
      : pcm(PcmStream::create({.owner = this, .write = write}, sr18::host::audio::PcmMode::live)
                .value()),
        input(pcm.input()) {
    constexpr auto capacity = 280'000U;
    words.reserve(capacity);
    samples.reserve(capacity);
  }
};

using Milliseconds = std::chrono::duration<double, std::milli>;

struct ThreadUsage {
  std::chrono::nanoseconds cpu{};
  long switches{};
};

ThreadUsage thread_usage() {
#ifdef __linux__
  rusage usage{};
  std::timespec value{};
  // Linux can charge ru_utime and ru_stime in ticks longer than a period.
  if (getrusage(RUSAGE_THREAD, &usage) == 0 &&
      clock_gettime(CLOCK_THREAD_CPUTIME_ID, &value) == 0) {
    return {.cpu = std::chrono::seconds{value.tv_sec} + std::chrono::nanoseconds{value.tv_nsec},
            .switches = usage.ru_nvcsw + usage.ru_nivcsw};
  }
#endif
  throw std::runtime_error("Thread resource usage unavailable");
}

struct Profile {
  double cpu_ms{};
  double pcm_ms{};
  std::size_t wall_over{};
  std::size_t cpu_over{};
  std::size_t before_pcm_over{};
  std::size_t both_over{};
  std::size_t switched_over{};

  struct Period {
    double elapsed;
    double cpu;
    double before_pcm;
    bool switched{};
  };

  constexpr void record(Period period_times) {
    const auto [elapsed, cpu, before_pcm, switched] = period_times;
    cpu_ms += cpu;
    pcm_ms += elapsed - before_pcm;
    if (elapsed > deadline_ms) {
      ++wall_over;
      if (switched) { ++switched_over; }
    }
    if (cpu > deadline_ms) { ++cpu_over; }
    if (before_pcm > deadline_ms) { ++before_pcm_over; }
    if (elapsed > deadline_ms && cpu > deadline_ms) { ++both_over; }
  }
};

static_assert([] {
  Profile profile;
  profile.record({.elapsed = 2, .cpu = 1, .before_pcm = 1, .switched = true});
  profile.record({.elapsed = 4, .cpu = 3, .before_pcm = 2});
  profile.record({.elapsed = deadline_ms, .cpu = deadline_ms, .before_pcm = deadline_ms});
  return profile.cpu_ms == 4 + deadline_ms && profile.pcm_ms == 3 && profile.wall_over == 2 &&
         profile.cpu_over == 1 && profile.before_pcm_over == 1 && profile.both_over == 1 &&
         profile.switched_over == 1;
}());

std::vector<double> replay(sr18::Application &app,
                           Capture &capture,
                           sr18::CodePreparation mode,
                           Profile *profile = nullptr) {
  const auto input = pattern();
  std::span<const sr18::MidiByte> events = input;
  std::vector<double> times;
  times.reserve((end_cycle * rate / (period * core_rate)) + 1);
  for (std::uint64_t index = 1; app.cycles() < end_cycle; ++index) {
    const auto deadline = std::min(end_cycle, index * period * core_rate / rate);
    // Include bytes that can fall within the final instruction.
    std::size_t count{};
    while (count < events.size() && events[count].cycle <= deadline + 16) { ++count; }
    // Keep both resource queries outside the measured wall interval.
    const auto cpu_start = profile != nullptr ? thread_usage() : ThreadUsage{};
    const auto then = Clock::now();
    if (!app.queue_midi(events.first(count))) { throw std::runtime_error("MIDI queue full"); }
    events = events.subspan(count);
    const auto result = app.run_until(deadline, mode);
    if (result.stop != sr18::BootStop::requested_cycle) {
      throw std::runtime_error("Pattern replay stopped at cycle " + std::to_string(app.cycles()) +
                               " " + result.detail);
    }
    const auto before_pcm = profile != nullptr ? Clock::now() : Clock::time_point{};
    if (capture.overflow || !capture.pcm.process()) {
      throw std::runtime_error("Audio capture failed");
    }
    const Milliseconds elapsed = Clock::now() - then;
    if (profile != nullptr && deadline >= boot_cycles && deadline < end_cycle) {
      const auto end = thread_usage();
      const Milliseconds cpu = end.cpu - cpu_start.cpu;
      profile->record({.elapsed = elapsed.count(),
                       .cpu = cpu.count(),
                       .before_pcm = Milliseconds(before_pcm - then).count(),
                       .switched = end.switches != cpu_start.switches});
    }
    if (deadline >= boot_cycles) { times.push_back(elapsed.count()); }
  }
  if (!events.empty() || !capture.pcm.finish() || capture.samples.empty() || times.empty()) {
    throw std::runtime_error("Incomplete pattern replay");
  }
  return times;
}

// Verify activity for each quarter note outside the timed region. A ROM
// without the diagnostic pattern can otherwise match two silent passes.
void check_notes(std::span<const sr18::SportWord> words) {
  constexpr auto quarter = core_rate / 2;
  constexpr auto window = core_rate / 20;
  for (unsigned beat = 0; beat < 3; ++beat) {
    const auto start = first_tick + (beat * quarter);
    const auto active = std::ranges::find_if(words, [start](const auto &word) {
      return word.cycle >= start && word.cycle < start + window &&
             (word.primary != 0 || word.secondary.value_or(0) != 0);
    });
    if (active == words.end()) {
      throw std::runtime_error("No SPORT0 audio at beat " + std::to_string(beat + 1));
    }
    std::cout << "Beat " << beat + 1 << " first active cycle=" << active->cycle << '\n';
  }
}

struct PeriodSummary {
  double render_ms{};
  double peak_delay_ms{};
  std::size_t missed{};
};

// Each period becomes available at its nominal start. Finishing early
// cannot buy time for future MIDI input. A late finish delays the next start.
constexpr PeriodSummary summarize(std::span<const double> times, double budget_ms) {
  PeriodSummary result;
  double delay{};
  for (const double elapsed : times) {
    result.render_ms += elapsed;
    delay = std::max(0.0, delay + elapsed - budget_ms);
    result.peak_delay_ms = std::max(result.peak_delay_ms, delay);
    if (delay > 0.0) { ++result.missed; }
  }
  return result;
}

// Early finish, consecutive overruns, a short but late period, then recovery.
constexpr auto example = summarize(std::array{1.0, 4.0, 4.0, 1.0, 1.0, 1.0, 1.0}, 2.0);
static_assert(example.render_ms == 13 && example.peak_delay_ms == 4 && example.missed == 5);

void report(std::vector<double> &times) {
  // The final step stops mid-period. Keep it in the historical percentiles.
  static_assert(end_cycle * rate % (period * core_rate) != 0);
  const auto full = std::span<const double>{times}.first(times.size() - 1);
  const auto summary = summarize(full, deadline_ms);
  if (summary.render_ms <= 0.0) { throw std::runtime_error("No timed full periods"); }
  const double budget = static_cast<double>(full.size()) * deadline_ms;
  std::cout << std::fixed << std::setprecision(3) << "full_periods=" << full.size()
            << " budget_ms=" << budget << " render_ms=" << summary.render_ms
            << " realtime_factor=" << budget / summary.render_ms
            << " simulated_misses=" << summary.missed << " peak_delay_ms=" << summary.peak_delay_ms
            << '\n';

  std::ranges::sort(times);
  constexpr auto percentile = 99U;
  constexpr auto scale = 100U;
  const auto late =
      std::ranges::count_if(times, [](double elapsed) { return elapsed > deadline_ms; });
  std::cout << std::fixed << std::setprecision(3) << "blocks=" << times.size()
            << " median=" << times[times.size() / 2]
            << " ms p99=" << times[(times.size() * percentile - 1) / scale]
            << " ms max=" << times.back() << " ms overdue=" << late << '\n';
}
}

int main(int argc, char **argv) try {
  const bool profiling = argc == 5 && std::string_view(argv[4]) == "--profile";
  if (argc != 4 && !profiling) {
    std::cerr << "Usage: sr18-pattern-bench FIRMWARE SOUND_ROM AOT_CACHE [--profile]\n";
    return 2;
  }
  const auto firmware = read_file(argv[1]);
  const auto rom = read_file(argv[2]);
  auto cache = sr18::host::aot::Cache::open(argv[3]);
  if (!cache) { throw std::runtime_error(cache.error()); }
  Capture cold;
  Capture warm;
  sr18::BootOptions options{};
  options.native_preparation = {
      .owner = &*cache, .prepare = [](void *owner, const auto &image, const auto &settings) {
        return static_cast<sr18::host::aot::Cache *>(owner)->prepare(image, settings);
      }};
  options.sound_rom = rom;
  options.sport_output = {.owner = &cold, .emit = Capture::emit};
  auto app = sr18::Application::create(firmware, options);
  if (!app) { throw std::runtime_error("Cannot start firmware"); }
  replay(*app, cold, sr18::CodePreparation::on_demand);
  options.sport_output = {.owner = &warm, .emit = Capture::emit};
  if (!app->restart(firmware, options)) { throw std::runtime_error("Cannot restart firmware"); }
  (void)cache->preload(*app);
  app->index_prepared_entries();
  Profile profile;
  auto times =
      replay(*app, warm, sr18::CodePreparation::prepared_only, profiling ? &profile : nullptr);
  if (cold.words != warm.words || !std::ranges::equal(std::as_bytes(std::span(cold.samples)),
                                                      std::as_bytes(std::span(warm.samples)))) {
    throw std::runtime_error("Replays differ");
  }
  if (std::ranges::none_of(warm.samples, [](float value) { return value != 0.0F; })) {
    throw std::runtime_error("Silent replay");
  }
  std::cout << "Matched " << warm.words.size() << " SPORT0 words and "
            << warm.samples.size() / sr18::host::audio::pcm_channels << " frames\n";
  std::cout << "Cache loaded=" << cache->stats().loaded << " compiled=" << cache->stats().compiled
            << " write failures=" << cache->stats().write_failures << '\n';
  check_notes(warm.words);
  report(times);
  if (profiling) {
    std::cout << "full_period_cpu_ms=" << profile.cpu_ms << " pcm_wall_ms=" << profile.pcm_ms
              << " wall_over=" << profile.wall_over << " cpu_over=" << profile.cpu_over
              << " before_pcm_over=" << profile.before_pcm_over
              << " both_over=" << profile.both_over << " switched_over=" << profile.switched_over
              << '\n';
  }
  return 0;
} catch (const std::exception &error) {

  std::cerr << error.what() << '\n';
  return 1;
}
