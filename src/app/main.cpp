// SPDX-License-Identifier: GPL-3.0-only
#ifdef SR18_HAS_WAV
#include "host/audio/wav.hpp"
#endif
#ifdef SR18_HAS_JACK
#include "host/linux/jack/runtime.hpp"
#include "host/midi_clock.hpp"
#include "host/render_timing.hpp"
#endif
#ifdef SR18_HAS_COREAUDIO
#include "host/macos/runtime.hpp"
#endif

#include "app/midi_file.hpp"
#include "app/profile.hpp"
#include "host/aot/cache.hpp"
#include "host/guest_clock.hpp"
#include "vi/boot.hpp"
#include "vi/midi.hpp"
#include "vi/panel.hpp"
#include "vi/serial_flash.hpp"
#include "vi/sound_rom.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <exception>
#include <expected>
#include <format>
#include <fstream>
#include <iostream>
#include <limits>
#include <optional>
#include <span>
#include <sstream>
#include <string>
#include <string_view>
#include <system_error>
#include <utility>
#include <vector>

namespace {

template <typename Integer> std::optional<Integer> integer(std::string_view text, int base = 10) {
  if (text.empty()) { return std::nullopt; }
  Integer value{};
  const auto *const start = text.data();
  const auto *const stop = start + text.size();
  const auto result = std::from_chars(start, stop, value, base);
  if (result.ec != std::errc{} || result.ptr != stop) { return std::nullopt; }
  return value;
}

std::optional<std::uint32_t> address(std::string_view text) {
  constexpr int hex = 16;
  const bool hexadecimal = text.starts_with("0x") || text.starts_with("0X");
  if (hexadecimal) { text.remove_prefix(2); }
  const auto value = integer<std::uint32_t>(text, hexadecimal ? hex : 10);
  if (!value || (*value & 1U) != 0) { return std::nullopt; }
  return value;
}

std::expected<std::vector<sr18::MidiByte>, std::string> load_midi_input(const char *path) {
  std::ifstream file(path);
  if (!file) { return std::unexpected(std::format("Cannot open MIDI input {}", path)); }
  std::vector<sr18::MidiByte> result;
  std::string line;
  std::size_t line_number = 0;
  while (std::getline(file, line)) {
    ++line_number;
    std::istringstream fields(line);
    std::string time;
    std::string byte;
    std::string extra;
    if (!(fields >> time)) { continue; }
    if ((fields >> byte) && !(fields >> extra)) {
      const auto cycle = integer<std::uint64_t>(time);
      const auto value = integer<std::uint8_t>(byte);
      if (cycle && value && (result.empty() || *cycle >= result.back().cycle)) {
        result.push_back({.cycle = *cycle, .value = *value});
        continue;
      }
    }
    return std::unexpected(std::format("Invalid MIDI input at {}:{}", path, line_number));
  }
  if (file.bad()) { return std::unexpected(std::format("Cannot read MIDI input {}", path)); }
  return result;
}

std::expected<std::vector<sr18::PanelContact>, std::string> load_panel_input(const char *path) {
  std::ifstream file(path);
  if (!file) { return std::unexpected(std::format("Cannot open panel input {}", path)); }
  std::vector<sr18::PanelContact> result;
  std::string line;
  std::size_t line_number = 0;
  while (std::getline(file, line)) {
    ++line_number;
    std::istringstream fields(line);
    std::string time;
    std::string row_text;
    std::string column_text;
    std::string state;
    std::string extra;
    if (!(fields >> time)) { continue; }
    if ((fields >> row_text >> column_text >> state) && !(fields >> extra)) {
      const auto cycle = integer<std::uint64_t>(time);
      const auto row = integer<std::uint8_t>(row_text);
      const auto column = integer<std::uint8_t>(column_text);
      if (cycle && row && *row < sr18::panel_rows && column && *column < sr18::panel_columns &&
          (state == "0" || state == "1") && (result.empty() || *cycle >= result.back().cycle)) {
        result.push_back({.cycle = *cycle, .row = *row, .column = *column, .closed = state == "1"});
        continue;
      }
    }
    return std::unexpected(std::format("Invalid panel input at {}:{}", path, line_number));
  }
  if (file.bad()) { return std::unexpected(std::format("Cannot read panel input {}", path)); }
  return result;
}

std::expected<std::vector<std::byte>, std::string>
load_image(const char *path, std::size_t bytes, std::string_view name, std::string_view capacity) {
  std::ifstream file(path, std::ios::binary | std::ios::ate);
  if (!file) { return std::unexpected(std::format("Cannot open {} {}", name, path)); }
  const auto size = static_cast<std::streamsize>(bytes);
  if (file.tellg() != size) {
    return std::unexpected(std::format("The {} must be exactly {}", name, capacity));
  }
  std::vector<std::byte> image(bytes);
  if (!file.seekg(0).read(reinterpret_cast<char *>(image.data()), size)) {
    return std::unexpected(std::format("Cannot read {} {}", name, path));
  }
  return image;
}

bool save_flash_image(const char *path, std::span<const std::byte> image) {
  std::ofstream output(path, std::ios::binary | std::ios::noreplace);
  if (!output) {
    std::cerr << std::format("Cannot create serial flash image {}\n", path);
    return false;
  }
  output.write(reinterpret_cast<const char *>(image.data()),
               static_cast<std::streamsize>(image.size()));
  output.close();
  if (!output) { std::cerr << std::format("Cannot write serial flash image {}\n", path); }
  return static_cast<bool>(output);
}

constexpr auto standard_tail_seconds = 5U;
constexpr auto default_watchdog_seconds = 600U;

struct FilePaths {
  const char *profile{};
  const char *firmware{};
  const char *midi_file{};
  const char *wav{};
  const char *aot_cache{};
  const char *sound_rom{};
  const char *midi_input{};
  const char *jack_prepare{};
  const char *coreaudio_capture{};
  const char *midi_output{};
  const char *panel_input{};
  const char *sport_output{};
  const char *wav_output{};
  const char *flash_input{};
  const char *flash_output{};
  bool jack{};
  bool jack_packets{};
  bool coreaudio{};
  bool prepare{};
  std::optional<unsigned> audio_buffer;
  std::optional<unsigned> tail_seconds;
  std::optional<unsigned> startup_watchdog;
  std::optional<std::int32_t> midi_source;
  std::optional<std::int32_t> midi_destination;
  std::optional<unsigned> midi_group;
};

std::expected<std::vector<std::byte>, std::string> load_application(const char *path) {
  constexpr auto flash_capacity = static_cast<std::streamsize>(sr18::SerialFlash::size_bytes);
  std::ifstream file(path, std::ios::binary | std::ios::ate);
  if (!file) { return std::unexpected(std::format("Cannot open application loader {}", path)); }
  const auto size = file.tellg();
  if (size <= 0 || size > flash_capacity) {
    return std::unexpected("The application loader must fit in the 1 MiB serial flash");
  }
  std::vector<std::byte> loader(static_cast<std::size_t>(size));
  if (!file.seekg(0).read(reinterpret_cast<char *>(loader.data()), size)) {
    return std::unexpected(std::format("Cannot read application loader {}", path));
  }
  return loader;
}

bool requested_stop(sr18::BootStop stop) noexcept {
  return stop == sr18::BootStop::requested_address || stop == sr18::BootStop::requested_cycle;
}

bool open_output(std::ofstream &stream, const char *path, std::string_view name) {
  if (path == nullptr) { return true; }
  stream.open(path, std::ios::noreplace);
  if (!stream) { std::cerr << std::format("Cannot create {} output {}\n", name, path); }
  return static_cast<bool>(stream);
}

bool close_output(std::ofstream &stream, const char *path, std::string_view name) {
  if (!stream.is_open()) { return true; }
  stream.close();
  if (!stream) { std::cerr << std::format("Cannot write {} output {}\n", name, path); }
  return static_cast<bool>(stream);
}

#ifdef SR18_HAS_WAV
std::expected<sr18::BootResult, std::string> run_score(std::span<const std::byte> loader,
                                                       const sr18::BootOptions &options,
                                                       std::chrono::seconds startup_watchdog,
                                                       sr18::host::aot::Cache *cache) {
  const auto startup = std::chrono::steady_clock::now();
  auto application = sr18::Application::create(loader, options);
  if (!application) { return std::unexpected(application.error()); }
  constexpr auto slice = sr18::host::core_rate / 20;
  for (auto cycle = slice; cycle <= sr18::host::boot_cycles; cycle += slice) {
    if (std::chrono::steady_clock::now() - startup >= startup_watchdog) {
      return std::unexpected("Offline startup watchdog expired");
    }
    const auto boot = application->run_until(cycle);
    if (boot.stop != sr18::BootStop::requested_cycle) { return boot; }
  }
  if (cache != nullptr) {
    static_cast<void>(cache->preload(*application));
    static_cast<void>(application->prepare_native_regions(cache->load_region_plan(loader)));
    application->index_prepared_entries();
  }
  const auto result = application->run_until(options.stop_cycle);
  if (!options.flash_image.empty() && requested_stop(result.stop)) {
    std::ranges::copy(application->flash_contents(), options.flash_image.begin());
  }
  if (application->dropped_midi_bytes() != 0) {
    return std::unexpected("Firmware dropped MIDI bytes during offline score replay");
  }
  return result;
}
#endif

std::expected<sr18::BootResult, std::string> launch_firmware(std::span<const std::byte> loader,
                                                             sr18::BootOptions options,
                                                             const FilePaths &files,
                                                             sr18::host::aot::Cache *cache) {
  const auto *const wav_path = files.wav_output;
  if (wav_path == nullptr) { return sr18::run_application(loader, options); }
#ifdef SR18_HAS_WAV
  const bool score = files.midi_file != nullptr;
  auto wav = sr18::host::audio::WavOutput::create(wav_path, score ? sr18::host::boot_cycles : 0);
  if (!wav) { return std::unexpected(std::format("{} ({})", wav.error(), wav_path)); }
  options.sport_output = wav->input();
  auto result = score ? run_score(loader,
                                  options,
                                  std::chrono::seconds(
                                      files.startup_watchdog.value_or(default_watchdog_seconds)),
                                  cache)
                      : sr18::run_application(loader, options);
  const auto status = wav->finish();
  if (result && requested_stop(result->stop)) {
    if (!status) { return std::unexpected(std::format("{} ({})", status.error(), wav_path)); }
    const auto stats = wav->stats();
    std::cerr << std::format(
        "WAV render: first SPORT0 word cycle {}; words {}; frames {}; clipped samples {}\n",
        stats.first_word_cycle,
        stats.sport_words,
        stats.frames,
        stats.clipped_samples);
  }
  return result;
#else
  static_cast<void>(cache);
  return std::unexpected("--wav-out requires a build with libsamplerate");
#endif
}

int execute_jack(std::span<const std::byte> loader,
                 sr18::BootOptions options,
                 const FilePaths &files,
                 sr18::host::aot::Cache *cache) {
#ifdef SR18_HAS_JACK
  std::vector<sr18::MidiByte> rehearsal;
  if (files.jack_prepare != nullptr) {
    auto events = load_midi_input(files.jack_prepare);
    if (!events || events->empty()) {
      std::cerr << (events ? "Empty JACK preparation file" : events.error()) << '\n';
      return EXIT_FAILURE;
    }
    rehearsal = std::move(*events);
  }
  using sr18::host::MidiTiming;
  const auto timing = files.jack_packets ? MidiTiming::packets : MidiTiming::din;
  const auto result = sr18::host::jack::run(
      loader,
      options,
      cache,
      rehearsal,
      timing,
      std::chrono::seconds(files.startup_watchdog.value_or(default_watchdog_seconds)));
  if (!result) {
    std::cerr << result.error() << '\n';
    return EXIT_FAILURE;
  }
  std::cerr << std::format(
      "JACK first frame: {}; periods: {}; XRuns: {}; missing audio periods: {}; MIDI events: {}; "
      "dropped MIDI events: {}; over-budget renders: {}; max render: {} us; preparation periods: "
      "{}; frame discontinuities: {}\n",
      result->first_frame,
      result->periods,
      result->xruns,
      result->missing_audio_periods,
      result->midi_events,
      result->dropped_midi_events,
      result->render.over_budget,
      result->render.max_us,
      result->preparation_periods,
      result->frame_discontinuities);
  std::cerr << std::format("JACK MIDI timing: {}; dropped UART bytes: {}\n",
                           files.jack_packets ? "packets" : "din",
                           result->dropped_midi_bytes);
  const auto &render = result->render;
  if (render.periods != 0) {
    const auto *const bound = render.p99_us == sr18::host::RenderTiming::overflow_us ? ">=" : "";
    std::cerr << std::format(
        "JACK renders: {}; late starts: {}; max backlog: {} periods; p99 render: {}{} us\n",
        render.periods,
        render.late_starts,
        render.max_backlog,
        bound,
        render.p99_us);
  }
  if (files.flash_output != nullptr && !save_flash_image(files.flash_output, options.flash_image)) {
    return EXIT_FAILURE;
  }
  return result->xruns == 0 && result->missing_audio_periods == 0 &&
                 result->frame_discontinuities == 0 && result->dropped_midi_events == 0 &&
                 result->dropped_midi_bytes == 0
             ? EXIT_SUCCESS
             : EXIT_FAILURE;
#else
  static_cast<void>(loader);
  static_cast<void>(options);
  static_cast<void>(files);
  static_cast<void>(cache);
  std::cerr << "--jack requires a build with JACK and libsamplerate\n";
  return EXIT_FAILURE;
#endif
}

int execute_coreaudio(std::span<const std::byte> loader,
                      sr18::BootOptions options,
                      const FilePaths &files,
                      sr18::host::aot::Cache *cache) {
#ifdef SR18_HAS_COREAUDIO
  using namespace sr18::host;
  const auto result =
      macos::run(loader,
                 options,
                 cache,
                 files.audio_buffer.value_or(macos::default_audio_frames),
                 {.source = files.midi_source,
                  .destination = files.midi_destination,
                  .group = static_cast<std::uint8_t>(files.midi_group.value_or(0))},
                 std::chrono::seconds(files.startup_watchdog.value_or(default_watchdog_seconds)),
                 files.coreaudio_capture);
  if (!result) {
    std::cerr << result.error() << '\n';
    return EXIT_FAILURE;
  }
  std::cerr << std::format(
      "CoreAudio largest callback: {} frames, underruns: {}, MIDI packets: {}, late: {}, "
      "dropped: {}, dropped UART bytes: {}, dropped MIDI output: {}, preparation periods: {}, "
      "clock discontinuities: {}\n",
      result->largest_callback,
      result->underruns,
      result->midi_packets,
      result->late_midi_packets,
      result->dropped_midi_packets,
      result->dropped_midi_bytes,
      result->dropped_midi_output,
      result->preparation_periods,
      result->clock_discontinuities);
  const auto &render = result->render;
  if (render.periods != 0) {
    const auto *const bound = render.p99_us == RenderTiming::overflow_us ? ">=" : "";
    std::cerr << std::format("CoreAudio renders: {}, over budget: {}, p99 render: {}{} us\n",
                             render.periods,
                             render.over_budget,
                             bound,
                             render.p99_us);
  }
  if (files.flash_output != nullptr && !save_flash_image(files.flash_output, options.flash_image)) {
    return EXIT_FAILURE;
  }
  return result->underruns == 0 && result->dropped_midi_packets == 0 &&
                 result->dropped_midi_bytes == 0 && result->dropped_midi_output == 0 &&
                 result->clock_discontinuities == 0
             ? EXIT_SUCCESS
             : EXIT_FAILURE;
#else
  static_cast<void>(loader);
  static_cast<void>(options);
  static_cast<void>(files);
  static_cast<void>(cache);
  std::cerr << "--coreaudio requires macOS and a build with libsamplerate\n";
  return EXIT_FAILURE;
#endif
}

int prepare_firmware(std::span<const std::byte> loader,
                     sr18::BootOptions options,
                     const FilePaths &files,
                     sr18::host::aot::Cache &cache) {
  using namespace sr18::host;
  const auto started = std::chrono::steady_clock::now();
  const auto timeout =
      std::chrono::seconds(files.startup_watchdog.value_or(default_watchdog_seconds));
  options.profile_transfers = files.midi_file != nullptr;
  auto application = sr18::Application::create(loader, options);
  if (!application) {
    std::cerr << application.error() << '\n';
    return EXIT_FAILURE;
  }
  const auto end = options.stop_cycle.value_or(boot_cycles);
  constexpr auto slice = core_rate / 20;
  while (application->cycles() < end) {
    if (std::chrono::steady_clock::now() - started >= timeout) {
      std::cerr << "AOT preparation watchdog expired\n";
      return EXIT_FAILURE;
    }
    const auto deadline = application->cycles() + std::min(slice, end - application->cycles());
    const auto result = application->run_until(deadline);
    if (result.stop != sr18::BootStop::requested_cycle) {
      std::cerr << std::format(
          "AOT preparation stopped at 0x{:08x} ({})\n", result.pc, result.detail);
      return EXIT_FAILURE;
    }
  }
  const auto plan = application->native_region_plan();
  if (!plan.empty()) {
    const auto regions = application->prepare_native_regions(plan);
    if (!cache.save_region_plan(loader, plan)) {
      std::cerr << "Cannot save the native region plan\n";
      return EXIT_FAILURE;
    }
    std::cerr << std::format("Prepared {} linked native regions\n", regions);
  }
  const auto stats = cache.stats();
  if (stats.write_failures != 0) {
    std::cerr << std::format("AOT preparation had {} cache write failures\n", stats.write_failures);
    return EXIT_FAILURE;
  }
  std::cerr << std::format(
      "AOT preparation complete. {} loaded, {} compiled\n", stats.loaded, stats.compiled);
  return EXIT_SUCCESS;
}

int execute_firmware(std::span<const std::byte> loader,
                     sr18::BootOptions options,
                     const FilePaths &files) {
  std::optional<sr18::host::aot::Cache> aot_cache;
  if (files.aot_cache != nullptr) {
    auto cache = sr18::host::aot::Cache::open(files.aot_cache);
    if (!cache) {
      std::cerr << cache.error() << '\n';
      return EXIT_FAILURE;
    }
    aot_cache.emplace(std::move(*cache));
    options.native_preparation = {
        .owner = &*aot_cache, .prepare = [](void *owner, const auto &image, const auto &settings) {
          return static_cast<sr18::host::aot::Cache *>(owner)->prepare(image, settings);
        }};
  }

  if (files.prepare) { return prepare_firmware(loader, options, files, *aot_cache); }
  if (files.jack) {
    return execute_jack(loader, options, files, aot_cache ? &*aot_cache : nullptr);
  }
  if (files.coreaudio) {
    return execute_coreaudio(loader, options, files, aot_cache ? &*aot_cache : nullptr);
  }

  std::ofstream sport_output;
  std::ofstream midi_output;
  if (!open_output(sport_output, files.sport_output, "SPORT0") ||
      !open_output(midi_output, files.midi_output, "MIDI")) {
    return EXIT_FAILURE;
  }
  if (sport_output.is_open()) { options.sport_out = &sport_output; }
  if (midi_output.is_open()) { options.midi_out = &midi_output; }
  const auto result = launch_firmware(loader, options, files, aot_cache ? &*aot_cache : nullptr);
  if (aot_cache) {
    const auto stats = aot_cache->stats();
    std::cerr << std::format("AOT cache: {} loaded, {} compiled, {} write failures\n",
                             stats.loaded,
                             stats.compiled,
                             stats.write_failures);
  }
  const auto sport_ok = close_output(sport_output, files.sport_output, "SPORT0");
  const auto midi_ok = close_output(midi_output, files.midi_output, "MIDI");
  if (!sport_ok || !midi_ok) { return EXIT_FAILURE; }
  if (!result) {
    std::cerr << result.error() << '\n';
    return EXIT_FAILURE;
  }
  if (files.flash_output != nullptr && requested_stop(result->stop) &&
      !save_flash_image(files.flash_output, options.flash_image)) {
    return EXIT_FAILURE;
  }
  switch (result->stop) {
    case sr18::BootStop::requested_address:
      std::cout << std::format("Reached 0x{:08x}\n", result->pc);
      return EXIT_SUCCESS;
    case sr18::BootStop::requested_cycle:
      std::cout << std::format("Reached cycle {} at 0x{:08x}\n", result->cycles, result->pc);
      return EXIT_SUCCESS;
    case sr18::BootStop::waiting_for_wakeup:
      std::cerr << std::format("Waiting for a board wakeup at 0x{:08x}\n", result->pc);
      return EXIT_FAILURE;
    case sr18::BootStop::preparation_required:
      std::cerr << std::format("Native preparation required at 0x{:08x}\n", result->pc);
      return EXIT_FAILURE;
    case sr18::BootStop::diagnostic:
      std::cerr << std::format("Stopped at 0x{:08x} with {}\n", result->pc, result->detail);
      return EXIT_FAILURE;
  }
  return EXIT_FAILURE;
}

int run_firmware(const char *path, sr18::BootOptions options, const FilePaths &files) {
  std::vector<std::byte> sound_rom;
  if (files.sound_rom != nullptr) {
    auto image = load_image(files.sound_rom, sr18::SoundRom::size_bytes, "sound ROM", "32 MiB");
    if (!image) {
      std::cerr << image.error() << '\n';
      return EXIT_FAILURE;
    }
    sound_rom = std::move(*image);
    options.sound_rom = sound_rom;
  }
  std::vector<std::byte> flash;
  if (files.flash_input != nullptr) {
    auto image =
        load_image(files.flash_input, sr18::SerialFlash::size_bytes, "serial flash image", "1 MiB");
    if (!image) {
      std::cerr << image.error() << '\n';
      return EXIT_FAILURE;
    }
    flash = std::move(*image);
  } else if (files.flash_output != nullptr) {
    constexpr auto erased = std::byte{0xff};
    flash.resize(sr18::SerialFlash::size_bytes, erased);
  }
  options.flash_image = flash;
  std::vector<sr18::MidiByte> midi_input;
  if (files.midi_file != nullptr) {
    auto midi = sr18::app::load_midi_file(files.midi_file,
                                          files.tail_seconds.value_or(standard_tail_seconds));
    midi_input = std::move(midi.events);
    options.midi_input = midi_input;
    options.stop_cycle = midi.end_cycle;
  } else if (files.midi_input != nullptr) {
    auto events = load_midi_input(files.midi_input);
    if (!events) {
      std::cerr << events.error() << '\n';
      return EXIT_FAILURE;
    }
    midi_input = std::move(*events);
    options.midi_input = midi_input;
  }
  std::vector<sr18::PanelContact> panel_input;
  if (files.panel_input != nullptr) {
    auto events = load_panel_input(files.panel_input);
    if (!events) {
      std::cerr << events.error() << '\n';
      return EXIT_FAILURE;
    }
    panel_input = std::move(*events);
    options.panel_input = panel_input;
  }

  const auto loader = load_application(path);
  if (!loader) {
    std::cerr << loader.error() << '\n';
    return EXIT_FAILURE;
  }
  return execute_firmware(*loader, options, files);
}

int invalid_arguments() {
  std::cerr << "Invalid arguments. Run sr18-emu --help.\n";
  return EXIT_FAILURE;
}

bool valid_live_options(const sr18::BootOptions &options, const FilePaths &files) {
  if (files.jack && files.coreaudio) { return false; }
  if (!files.jack && (files.jack_prepare != nullptr || files.jack_packets)) { return false; }
  if (!files.coreaudio && (files.audio_buffer || files.midi_source || files.midi_destination ||
                           files.midi_group || files.coreaudio_capture != nullptr)) {
    return false;
  }
  if (files.startup_watchdog && !files.coreaudio && !files.jack && !files.prepare &&
      files.midi_file == nullptr) {
    return false;
  }
  if (files.tail_seconds && files.midi_file == nullptr) { return false; }
  if (files.midi_file != nullptr &&
      (files.midi_input != nullptr || options.stop_cycle || options.stop_before ||
       (!files.prepare && files.wav == nullptr))) {
    return false;
  }
  if (files.wav != nullptr && (files.midi_file == nullptr || files.prepare)) { return false; }
  if (files.prepare) {
    return files.aot_cache != nullptr && !files.jack && !files.coreaudio &&
           files.wav_output == nullptr && files.sport_output == nullptr &&
           files.midi_output == nullptr && files.flash_output == nullptr && !options.stop_before &&
           options.trace == nullptr;
  }
  if (!files.jack && !files.coreaudio) { return true; }
  return (files.sound_rom != nullptr && files.midi_input == nullptr && files.midi_file == nullptr &&
          files.midi_output == nullptr && files.panel_input == nullptr &&
          files.sport_output == nullptr && files.wav_output == nullptr && !options.stop_before &&
          !options.stop_cycle && options.trace == nullptr);
}

bool parse_run_options(std::span<char *const> args, sr18::BootOptions &options, FilePaths &files) {
  struct FileOption {
    std::string_view name;
    const char *FilePaths::*path;
  };

  constexpr std::array file_options{
      FileOption{.name = "--profile", .path = &FilePaths::profile},
      FileOption{.name = "--firmware", .path = &FilePaths::firmware},
      FileOption{.name = "--midi", .path = &FilePaths::midi_file},
      FileOption{.name = "--wav", .path = &FilePaths::wav},
      FileOption{.name = "--aot-cache", .path = &FilePaths::aot_cache},
      FileOption{.name = "--sound-rom", .path = &FilePaths::sound_rom},
      FileOption{.name = "--jack-prepare", .path = &FilePaths::jack_prepare},
      FileOption{.name = "--coreaudio-capture", .path = &FilePaths::coreaudio_capture},
      FileOption{.name = "--midi-in", .path = &FilePaths::midi_input},
      FileOption{.name = "--midi-out", .path = &FilePaths::midi_output},
      FileOption{.name = "--panel-in", .path = &FilePaths::panel_input},
      FileOption{.name = "--flash-in", .path = &FilePaths::flash_input},
      FileOption{.name = "--flash-out", .path = &FilePaths::flash_output},
      FileOption{.name = "--sport-out", .path = &FilePaths::sport_output},
      FileOption{.name = "--wav-out", .path = &FilePaths::wav_output},
  };

  struct NumberOption {
    std::string_view name;
    std::optional<unsigned> FilePaths::*value;
    unsigned minimum;
    unsigned maximum;
  };

  using Limits = std::numeric_limits<unsigned>;
  constexpr std::array number_options{
      NumberOption{"--audio-buffer", &FilePaths::audio_buffer, 1, Limits::max()},
      NumberOption{"--tail", &FilePaths::tail_seconds, 0, Limits::max()},
      NumberOption{"--startup-watchdog", &FilePaths::startup_watchdog, 1, Limits::max()},
      NumberOption{"--midi-group", &FilePaths::midi_group, 0, 15},
  };
  for (std::size_t index = 0; index < args.size(); ++index) {
    const std::string_view argument = args[index];
    if (argument == "--trace" && options.trace == nullptr) {
      options.trace = &std::cout;
    } else if (argument == "--jack" && !files.jack) {
      files.jack = true;
    } else if (argument == "--jack-packets" && !files.jack_packets) {
      files.jack_packets = true;
    } else if (argument == "--coreaudio" && !files.coreaudio) {
      files.coreaudio = true;
    } else if (argument == "--prepare" && !files.prepare) {
      files.prepare = true;
    } else if (argument == "--midi-source" || argument == "--midi-destination") {
      auto &endpoint = argument == "--midi-source" ? files.midi_source : files.midi_destination;
      if (endpoint || index + 1 >= args.size()) { return false; }
      endpoint = integer<std::int32_t>(args[++index]);
      if (!endpoint) { return false; }
    } else if (const auto *const number =
                   std::ranges::find(number_options, argument, &NumberOption::name);
               number != number_options.end()) {
      auto &value = files.*number->value;
      if (value || index + 1 >= args.size()) { return false; }
      value = integer<unsigned>(args[++index]);
      if (!value || *value < number->minimum || *value > number->maximum) { return false; }
    } else if (const auto *const file =
                   std::ranges::find(file_options, argument, &FileOption::name);
               file != file_options.end()) {
      auto &path = files.*file->path;
      if (path != nullptr || index + 1 >= args.size()) { return false; }
      path = args[++index];
    } else if (argument == "--stop-at" && !options.stop_before && index + 1 < args.size()) {
      options.stop_before = address(args[++index]);
      if (!options.stop_before) { return false; }
    } else if (argument == "--stop-cycle" && !options.stop_cycle && index + 1 < args.size()) {
      options.stop_cycle = integer<std::uint64_t>(args[++index]);
      if (!options.stop_cycle) { return false; }
    } else {
      return false;
    }
  }
  return true;
}

}

int main(int argc, char *argv[]) try {
  const std::string_view option = argc == 2 ? argv[1] : "";
  if (argc == 1 || option == "--help" || option == "-h") {
    std::cout
        << "Usage: sr18-emu [--help | --version]\n"
           "       sr18-emu --profile FILE [--startup-watchdog SECONDS]\n"
           "                [--midi-source ID] [--midi-destination ID] [--midi-group 0..15]\n"
           "                [--audio-buffer FRAMES (default 48 on macOS)]\n"
           "                [--coreaudio-capture NEW_FILE]\n"
           "       sr18-emu --profile FILE --prepare [--midi FILE.mid] [--tail SECONDS]\n"
           "       sr18-emu --profile FILE --midi FILE.mid --wav NEW_FILE [--tail SECONDS]\n"
           "       sr18-emu --firmware FILE.ldr [--sound-rom FILE.rom]\n"
           "                [--aot-cache DIRECTORY]\n"
           "                [--stop-at ADDRESS] [--stop-cycle CYCLE] [--panel-in FILE]\n"
           "                [--midi-in FILE] [--midi-out NEW_FILE]\n"
           "                [--flash-in FILE] [--flash-out NEW_FILE]\n"
           "                [--sport-out NEW_FILE] [--wav-out NEW_FILE] [--trace]\n"
           "       sr18-emu --firmware FILE.ldr --sound-rom FILE.rom --jack [--jack-packets]\n"
           "                [--jack-prepare MIDI_FILE] [--aot-cache DIRECTORY]\n"
           "                [--flash-in FILE] [--flash-out NEW_FILE]\n"
           "       sr18-emu --firmware FILE.ldr --sound-rom FILE.rom --coreaudio\n"
           "                [--audio-buffer FRAMES (default 48)] [--aot-cache DIRECTORY]\n"
           "                [--flash-in FILE] [--flash-out NEW_FILE]\n"
           "Load and run the original SR-18 application.\n";
    return EXIT_SUCCESS;
  }
  if (option == "--version") {
    std::cout << "sr18-emu " SR18_EMU_VERSION "\n";
    return EXIT_SUCCESS;
  }
  sr18::BootOptions options{};
  FilePaths files;
  const auto arguments = std::span(argv, static_cast<std::size_t>(argc)).subspan<1>();
  if (!parse_run_options(arguments, options, files) ||
      (files.firmware == nullptr && files.profile == nullptr)) {
    return invalid_arguments();
  }

  sr18::app::Profile profile;
  if (files.profile != nullptr) {
    profile = sr18::app::load_profile(files.profile);
    if (files.firmware == nullptr) { files.firmware = profile.firmware.c_str(); }
    if (files.sound_rom == nullptr) { files.sound_rom = profile.sound_rom.c_str(); }
    if (files.flash_input == nullptr && !profile.device_state.empty()) {
      files.flash_input = profile.device_state.c_str();
    }
    if (files.aot_cache == nullptr) { files.aot_cache = profile.aot_cache.c_str(); }
    if (!files.prepare && !files.jack && !files.coreaudio && !options.stop_before &&
        !options.stop_cycle && options.trace == nullptr && files.midi_input == nullptr &&
        files.midi_file == nullptr && files.wav_output == nullptr && files.wav == nullptr &&
        files.sport_output == nullptr && files.midi_output == nullptr &&
        files.panel_input == nullptr) {
#if defined(__APPLE__)
      files.coreaudio = true;
#else
      files.jack = true;
#endif
    }
  }
  if (!valid_live_options(options, files)) { return invalid_arguments(); }
  if (files.wav != nullptr) {
    if (files.wav_output != nullptr) { return invalid_arguments(); }
    files.wav_output = files.wav;
  }
  return run_firmware(files.firmware, options, files);
} catch (const std::exception &error) {

  std::cerr << error.what() << '\n';
  return EXIT_FAILURE;
}
