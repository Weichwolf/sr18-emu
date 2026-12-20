// SPDX-License-Identifier: GPL-3.0-only
#include "app/midi_file.hpp"
#include "app/profile.hpp"
#include "host/aot/cache.hpp"
#include "host/audio/pcm.hpp"
#include "host/guest_clock.hpp"
#include "host/macos/runtime.hpp"
#include "host/render_timing.hpp"
#include "vi/boot.hpp"

#include <algorithm>
#include <blackfin/core.hpp>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <ctime>
#include <exception>
#include <filesystem>
#include <format>
#include <fstream>
#include <iostream>
#include <span>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

using Clock = std::chrono::steady_clock;
using sr18::host::audio::pcm_channels;
constexpr auto rate = sr18::host::audio::pcm_rate_48k;
constexpr auto period = sr18::host::macos::default_audio_frames;
constexpr auto boot = sr18::host::boot_cycles;
constexpr auto core_rate = sr18::host::core_rate;
constexpr auto budget = std::chrono::duration<double>(double(period) / rate);

std::vector<std::byte> read(const std::string &path) {
  if (path.empty()) { return {}; }
  std::ifstream input(path, std::ios::binary | std::ios::ate);
  const auto size = input.tellg();
  if (size <= 0) { throw std::runtime_error("Cannot size " + path); }
  std::vector<std::byte> bytes(static_cast<std::size_t>(size));
  if (!input.seekg(0).read(reinterpret_cast<char *>(bytes.data()), size)) {
    throw std::runtime_error("Cannot read " + path);
  }
  return bytes;
}

struct Capture {
  sr18::SportOutput pcm_input;
  std::vector<sr18::SportWord> words;
  std::vector<float> samples;
  std::vector<blackfin::State> guest;
  bool active{};
  bool overflow{};

  [[nodiscard]] sr18::SportOutput sport() noexcept {
    return {.owner = this, .emit = [](void *owner, sr18::SportWord word) noexcept {
              auto &capture = *static_cast<Capture *>(owner);
              capture.pcm_input.emit(capture.pcm_input.owner, word);
              if (!capture.active) { return; }
              if (capture.words.size() == capture.words.capacity()) {
                capture.overflow = true;
              } else {
                capture.words.push_back(word);
              }
            }};
  }

  [[nodiscard]] sr18::host::audio::PcmOutput pcm() noexcept {
    return {.owner = this, .write = [](void *owner, std::span<const float> samples) noexcept {
              auto &capture = *static_cast<Capture *>(owner);
              if (!capture.active) { return true; }
              if (samples.size() > capture.samples.capacity() - capture.samples.size()) {
                return false;
              }
              capture.samples.insert(capture.samples.end(), samples.begin(), samples.end());
              return true;
            }};
  }

  void write(const std::filesystem::path &directory, sr18::Application &application) const {
    if (!std::filesystem::create_directory(directory)) {
      throw std::runtime_error("Benchmark output directory must be new");
    }
    const auto pcm_bytes = std::as_bytes(std::span(samples));
    std::ofstream audio(directory / "stereo.f32", std::ios::binary);
    audio.write(reinterpret_cast<const char *>(pcm_bytes.data()),
                static_cast<std::streamsize>(pcm_bytes.size()));
    std::ofstream sport(directory / "sport.txt");
    for (const auto &word : words) {
      sport << word.cycle << ' ' << word.primary;
      if (word.secondary) { sport << ' ' << *word.secondary; }
      sport << '\n';
    }
    std::ofstream progress(directory / "guest.txt");
    std::ofstream core(directory / "core.txt");
    for (const auto &state : guest) {
      const auto &events = state.events;
      const auto &registers = state.registers;
      const auto &timer = state.timer;
      progress << state.progress.cycles << ' ' << state.progress.instructions << ' ' << registers.pc
               << ' ' << events.mask << ' ' << events.latched << ' ' << events.active << '\n';
      core << state.progress.cycles << ' ' << state.progress.instructions << ' ' << registers.pc
           << ' ' << registers.cycles_high;
      for (const auto value : registers.values) { core << ' ' << value; }
      for (const auto vector : events.vectors) { core << ' ' << vector; }
      core << ' ' << events.override_to_reset << ' ' << events.mask << ' ' << events.active << ' '
           << events.latched << ' ' << events.supervisor_sp << ' '
           << static_cast<unsigned>(state.execution) << ' '
           << static_cast<unsigned>(state.fault.reason) << ' ' << state.fault.address << ' '
           << timer.deadline << ' ' << timer.control << ' ' << timer.period << ' ' << timer.count
           << ' ' << static_cast<unsigned>(timer.scale) << ' ' << timer.initialized << '\n';
    }
    std::ofstream memory(directory / "ram.bin", std::ios::binary);
    application.write_memory_snapshot(memory);
    std::ofstream flash(directory / "flash.bin", std::ios::binary);
    const auto contents = application.flash_contents();
    flash.write(reinterpret_cast<const char *>(contents.data()),
                static_cast<std::streamsize>(contents.size()));
    audio.close();
    sport.close();
    progress.close();
    core.close();
    memory.close();
    flash.close();
    if (!audio || !sport || !progress || !core || !memory || !flash) {
      throw std::runtime_error("Cannot write benchmark comparison files");
    }
  }
};

void replay(const sr18::app::Profile &profile,
            const sr18::app::MidiFile &score,
            const std::filesystem::path &directory,
            bool linked) {
  using namespace sr18::host;
  const auto loader = read(profile.firmware);
  const auto rom = read(profile.sound_rom);
  auto flash = read(profile.device_state);
  auto cache = aot::Cache::open(profile.aot_cache);
  if (!cache) { throw std::runtime_error(cache.error()); }
  Capture capture{};
  auto pcm = audio::PcmStream::create(capture.pcm(), audio::PcmMode::live, rate);
  if (!pcm) { throw std::runtime_error(pcm.error()); }
  capture.pcm_input = pcm->input();

  sr18::BootOptions options{};
  options.native_preparation = {
      .owner = &*cache, .prepare = [](void *owner, const auto &image, const auto &settings) {
        return static_cast<aot::Cache *>(owner)->prepare(image, settings);
      }};
  options.sound_rom = rom;
  options.flash_image = flash;
  auto plan = linked ? cache->load_region_plan(loader) : sr18::NativeRegionPlan{};
  const bool needs_rehearsal = linked && plan.empty();
  options.profile_transfers = needs_rehearsal;
  if (!needs_rehearsal) { options.sport_output = capture.sport(); }
  auto app = sr18::Application::create(loader, options);
  if (!app) { throw std::runtime_error(app.error()); }
  if (needs_rehearsal) {
    if (!app->queue_midi(score.events) ||
        app->run_until(score.end_cycle).stop != sr18::BootStop::requested_cycle ||
        app->dropped_midi_bytes() != 0) {
      throw std::runtime_error("Linked playback rehearsal failed");
    }
    plan = app->native_region_plan();
    options.profile_transfers = false;
    options.sport_output = capture.sport();
    if (auto reset = app->restart(loader, options); !reset) {
      throw std::runtime_error(reset.error());
    }
  }
  const auto initialized = app->run_until(boot);
  if (initialized.stop != sr18::BootStop::requested_cycle) {
    throw std::runtime_error("Firmware did not reach the replay origin");
  }
  if (!pcm->process()) { throw std::runtime_error(std::string(pcm->error())); }
  static_cast<void>(cache->preload(*app));
  const auto installed = linked ? app->prepare_native_regions(plan) : 0U;
  if (linked && installed == 0) { throw std::runtime_error("No native spans linked"); }
  app->index_prepared_entries();
  const auto preparation_count = cache->stats().compiled;
  if (preparation_count != 0) {
    throw std::runtime_error(std::format("Prepared {} native regions and compiled {} objects. "
                                         "Repeat with this warm cache.",
                                         installed,
                                         preparation_count));
  }

  const auto duration_cycles = score.end_cycle - boot;
  const auto duration = std::chrono::duration<double>(double(duration_cycles) / core_rate);
  const auto frames = duration_cycles / core_rate * rate +
                      (duration_cycles % core_rate * rate + core_rate - 1) / core_rate;
  constexpr std::size_t tolerance = 8;
  capture.samples.reserve((frames + tolerance) * pcm_channels);
  // There are two 4,608-cycle SPORT words per native stereo frame.
  capture.words.reserve(duration_cycles / 4608 + tolerance);
  capture.guest.reserve(frames / period + 1);
  capture.active = true;
  std::span<const sr18::MidiByte> pending = score.events;
  RenderTiming timing;
  Clock::duration work{};
  const auto cpu_start = std::clock();
  for (std::uint64_t frame = period; app->cycles() < score.end_cycle; frame += period) {
    const auto expected = boot + guest_cycles(frame, rate);
    const auto stop = std::min(score.end_cycle, expected);
    const auto input_limit = boot + guest_cycles(frame + 1, rate);
    const auto due = std::ranges::upper_bound(pending, input_limit, {}, &sr18::MidiByte::cycle);
    const auto count = static_cast<std::size_t>(due - pending.begin());
    const auto begin = Clock::now();
    if (!app->queue_midi(pending.first(count))) {
      throw std::runtime_error("The score missed its guest input deadline");
    }
    pending = pending.subspan(count);
    const auto result = app->run_until(stop, sr18::CodePreparation::prepared_only);
    if (result.stop != sr18::BootStop::requested_cycle) {
      throw std::runtime_error(
          std::format("Prepared replay stopped at 0x{:08x} ({})", result.pc, result.detail));
    }
    if (capture.overflow || !pcm->process()) { throw std::runtime_error("PCM capture failed"); }
    const auto elapsed = Clock::now() - begin;
    work += elapsed;
    if (stop == expected) { timing.record(0, elapsed, budget); }
    capture.guest.push_back(app->core_state());
  }
  const auto cpu_end = std::clock();
  if (!pending.empty() || app->dropped_midi_bytes() != 0 ||
      std::ranges::none_of(capture.samples, [](float value) { return value != 0.0F; })) {
    throw std::runtime_error("Emulator dropped MIDI bytes or rendered silence");
  }
  capture.write(directory, *app);
  const auto stats = timing.summary();
  const auto bound = stats.p99_us == RenderTiming::overflow_us ? ">=" : "";
  const auto elapsed = std::chrono::duration<double>(work).count();
  std::cout << std::format(
      "score_seconds={:.6f} render_seconds={:.6f} realtime_factor={:.3f} cpu_seconds={:.6f} "
      "full_periods={} over_budget={} p99_us={}{} max_us={} pcm_frames={} sport_words={} "
      "guest_samples={} native_compilations={} uart_drops={} linked_regions={}\n",
      duration.count(),
      elapsed,
      duration.count() / elapsed,
      double(cpu_end - cpu_start) / CLOCKS_PER_SEC,
      stats.periods,
      stats.over_budget,
      bound,
      stats.p99_us,
      stats.max_us,
      capture.samples.size() / pcm_channels,
      capture.words.size(),
      capture.guest.size(),
      cache->stats().compiled,
      app->dropped_midi_bytes(),
      installed);
}

}

int main(int argc, char **argv) try {
  const bool linked = argc == 5 && std::string_view(argv[4]) == "--link-spans";
  if (argc != 4 && !linked) {
    throw std::runtime_error(
        "Usage: sr18-score-bench PROFILE SCORE.mid NEW_OUTPUT_DIRECTORY [--link-spans]");
  }
  replay(sr18::app::load_profile(argv[1]), sr18::app::load_midi_file(argv[2], 0), argv[3], linked);
  return EXIT_SUCCESS;
} catch (const std::exception &error) {

  std::cerr << error.what() << '\n';
  return EXIT_FAILURE;
}
