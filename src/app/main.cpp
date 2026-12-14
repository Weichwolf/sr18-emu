// SPDX-License-Identifier: GPL-3.0-only
#ifdef SR18_HAS_WAV
#include "host/audio/wav.hpp"
#endif
#ifdef SR18_HAS_JACK
#include "host/linux/jack/midi_clock.hpp"
#include "host/linux/jack/render_timing.hpp"
#include "host/linux/jack/runtime.hpp"
#endif

#include "host/aot/cache.hpp"
#include "vi/boot.hpp"
#include "vi/midi.hpp"
#include "vi/panel.hpp"
#include "vi/serial_flash.hpp"
#include "vi/sound_rom.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <expected>
#include <format>
#include <fstream>
#include <iostream>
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

struct FilePaths {
  const char *aot_cache{};
  const char *sound_rom{};
  const char *midi_input{};
  const char *jack_prepare{};
  const char *midi_output{};
  const char *panel_input{};
  const char *sport_output{};
  const char *wav_output{};
  const char *flash_input{};
  const char *flash_output{};
  bool jack{};
  bool jack_packets{};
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

std::expected<sr18::BootResult, std::string> launch_firmware(std::span<const std::byte> loader,
                                                             sr18::BootOptions options,
                                                             const char *wav_path) {
  if (wav_path == nullptr) { return sr18::run_application(loader, options); }
#ifdef SR18_HAS_WAV
  auto wav = sr18::host::audio::WavOutput::create(wav_path);
  if (!wav) { return std::unexpected(std::format("{} ({})", wav.error(), wav_path)); }
  options.sport_output = wav->input();
  auto result = sr18::run_application(loader, options);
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
  return std::unexpected("--wav-out requires a build with libsamplerate");
#endif
}

int execute_live(std::span<const std::byte> loader,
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
  using sr18::host::jack::MidiTiming;
  const auto timing = files.jack_packets ? MidiTiming::packets : MidiTiming::din;
  const auto result = sr18::host::jack::run(loader, options, cache, rehearsal, timing);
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
  if (result->repeated_midi_events != 0) {
    std::cerr << std::format("JACK MIDI events ignored on repeated callbacks: {}\n",
                             result->repeated_midi_events);
  }
  const auto &render = result->render;
  if (render.periods != 0) {
    const auto *const bound =
        render.p99_us == sr18::host::jack::RenderTiming::overflow_us ? ">=" : "";
    std::cerr << std::format(
        "JACK renders: {}; late starts: {}; max backlog: {} periods; p99 render: {}{} us; "
        "ahead periods: {}\n",
        render.periods,
        render.late_starts,
        render.max_backlog,
        bound,
        render.p99_us,
        result->ahead_periods);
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

  if (files.jack) {
    return execute_live(loader, options, files, aot_cache ? &*aot_cache : nullptr);
  }

  std::ofstream sport_output;
  std::ofstream midi_output;
  if (!open_output(sport_output, files.sport_output, "SPORT0") ||
      !open_output(midi_output, files.midi_output, "MIDI")) {
    return EXIT_FAILURE;
  }
  if (sport_output.is_open()) { options.sport_out = &sport_output; }
  if (midi_output.is_open()) { options.midi_out = &midi_output; }
  const auto result = launch_firmware(loader, options, files.wav_output);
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
  if (files.midi_input != nullptr) {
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

bool valid_jack_options(const sr18::BootOptions &options, const FilePaths &files) {
  if (!files.jack) { return files.jack_prepare == nullptr && !files.jack_packets; }
  return (files.sound_rom != nullptr && files.midi_input == nullptr &&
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
      FileOption{.name = "--aot-cache", .path = &FilePaths::aot_cache},
      FileOption{.name = "--sound-rom", .path = &FilePaths::sound_rom},
      FileOption{.name = "--jack-prepare", .path = &FilePaths::jack_prepare},
      FileOption{.name = "--midi-in", .path = &FilePaths::midi_input},
      FileOption{.name = "--midi-out", .path = &FilePaths::midi_output},
      FileOption{.name = "--panel-in", .path = &FilePaths::panel_input},
      FileOption{.name = "--flash-in", .path = &FilePaths::flash_input},
      FileOption{.name = "--flash-out", .path = &FilePaths::flash_output},
      FileOption{.name = "--sport-out", .path = &FilePaths::sport_output},
      FileOption{.name = "--wav-out", .path = &FilePaths::wav_output},
  };
  for (std::size_t index = 0; index < args.size(); ++index) {
    const std::string_view argument = args[index];
    if (argument == "--trace" && options.trace == nullptr) {
      options.trace = &std::cout;
    } else if (argument == "--jack" && !files.jack) {
      files.jack = true;
    } else if (argument == "--jack-packets" && !files.jack_packets) {
      files.jack_packets = true;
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
  return valid_jack_options(options, files);
}

}

int main(int argc, char *argv[]) {
  const std::string_view option = argc == 2 ? argv[1] : "";
  if (argc == 1 || option == "--help" || option == "-h") {
    std::cout
        << "Usage: sr18-emu [--help | --version]\n"
           "       sr18-emu --firmware FILE.ldr [--sound-rom FILE.rom]\n"
           "                [--aot-cache DIRECTORY]\n"
           "                [--stop-at ADDRESS] [--stop-cycle CYCLE] [--panel-in FILE]\n"
           "                [--midi-in FILE] [--midi-out NEW_FILE]\n"
           "                [--flash-in FILE] [--flash-out NEW_FILE]\n"
           "                [--sport-out NEW_FILE] [--wav-out NEW_FILE] [--trace]\n"
           "       sr18-emu --firmware FILE.ldr --sound-rom FILE.rom --jack [--jack-packets]\n"
           "                [--jack-prepare MIDI_FILE] [--aot-cache DIRECTORY]\n"
           "                [--flash-in FILE] [--flash-out NEW_FILE]\n"
           "Load and run the original SR-18 application.\n";
    return EXIT_SUCCESS;
  }
  if (option == "--version") {
    std::cout << "sr18-emu " SR18_EMU_VERSION "\n";
    return EXIT_SUCCESS;
  }
  if (argc < 3 || std::string_view(argv[1]) != "--firmware") { return invalid_arguments(); }
  sr18::BootOptions options{};
  FilePaths files;
  const auto arguments = std::span(argv, static_cast<std::size_t>(argc)).subspan<3>();
  if (!parse_run_options(arguments, options, files)) { return invalid_arguments(); }
  return run_firmware(argv[2], options, files);
}
