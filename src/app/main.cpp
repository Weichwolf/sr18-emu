// SPDX-License-Identifier: GPL-3.0-only
#include "vi/boot.hpp"
#include "vi/midi.hpp"
#include "vi/sound_rom.hpp"

#include <charconv>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <expected>
#include <format>
#include <fstream>
#include <iostream>
#include <optional>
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

std::expected<std::vector<std::byte>, std::string> load_sound_rom(const char *path) {
  std::ifstream file(path, std::ios::binary | std::ios::ate);
  if (!file) { return std::unexpected(std::format("Cannot open sound ROM {}", path)); }
  constexpr auto size = static_cast<std::streamsize>(sr18::SoundRom::size_bytes);
  if (file.tellg() != size) { return std::unexpected("The sound ROM must be exactly 32 MiB"); }
  std::vector<std::byte> image(sr18::SoundRom::size_bytes);
  if (!file.seekg(0).read(reinterpret_cast<char *>(image.data()), size)) {
    return std::unexpected(std::format("Cannot read sound ROM {}", path));
  }
  return image;
}

struct InputPaths {
  const char *sound_rom{};
  const char *midi_input{};
};

int run_firmware(const char *path, sr18::BootOptions options, const InputPaths &inputs) {
  std::vector<std::byte> sound_rom;
  if (inputs.sound_rom != nullptr) {
    auto image = load_sound_rom(inputs.sound_rom);
    if (!image) {
      std::cerr << image.error() << '\n';
      return EXIT_FAILURE;
    }
    sound_rom = std::move(*image);
    options.sound_rom = sound_rom;
  }
  std::vector<sr18::MidiByte> midi_input;
  if (inputs.midi_input != nullptr) {
    auto events = load_midi_input(inputs.midi_input);
    if (!events) {
      std::cerr << events.error() << '\n';
      return EXIT_FAILURE;
    }
    midi_input = std::move(*events);
    options.midi_input = midi_input;
  }

  constexpr auto flash_capacity = 1024 * 1024;
  std::ifstream file(path, std::ios::binary | std::ios::ate);
  if (!file) {
    std::cerr << "Cannot open application loader " << path << '\n';
    return EXIT_FAILURE;
  }
  const auto size = file.tellg();
  if (size <= 0 || size > flash_capacity) {
    std::cerr << "The application loader must fit in the 1 MiB serial flash\n";
    return EXIT_FAILURE;
  }
  std::vector<std::byte> loader(static_cast<std::size_t>(size));
  if (!file.seekg(0).read(reinterpret_cast<char *>(loader.data()), size)) {
    std::cerr << "Cannot read application loader " << path << '\n';
    return EXIT_FAILURE;
  }
  const auto result = sr18::run_application(loader, options);
  if (!result) {
    std::cerr << result.error() << '\n';
    return EXIT_FAILURE;
  }
  switch (result->stop) {
    case sr18::BootStop::requested_address:
      std::cout << std::format("Reached 0x{:08x}\n", result->pc);
      return EXIT_SUCCESS;
    case sr18::BootStop::waiting_for_wakeup:
      std::cerr << std::format("Waiting for a board wakeup at 0x{:08x}\n", result->pc);
      return EXIT_FAILURE;
    case sr18::BootStop::diagnostic:
      std::cerr << std::format("Stopped at 0x{:08x} with {}\n", result->pc, result->detail);
      return EXIT_FAILURE;
  }
  return EXIT_FAILURE;
}

int invalid_arguments() {
  std::cerr << "Invalid arguments. Run sr18-emu --help.\n";
  return EXIT_FAILURE;
}

}

int main(int argc, char *argv[]) {
  const std::string_view option = argc == 2 ? argv[1] : "";
  if (argc == 1 || option == "--help" || option == "-h") {
    std::cout << "Usage: sr18-emu [--help | --version]\n"
                 "       sr18-emu --firmware FILE.ldr [--sound-rom FILE.rom]\n"
                 "                [--stop-at ADDRESS] [--midi-in FILE] [--trace]\n"
                 "Load and run the original SR-18 application.\n";
    return EXIT_SUCCESS;
  }
  if (option == "--version") {
    std::cout << "sr18-emu " SR18_EMU_VERSION "\n";
    return EXIT_SUCCESS;
  }
  if (argc < 3 || std::string_view(argv[1]) != "--firmware") { return invalid_arguments(); }
  sr18::BootOptions options{};
  InputPaths inputs;
  for (int index = 3; index < argc; ++index) {
    const std::string_view argument = argv[index];
    if (argument == "--trace" && options.trace == nullptr) {
      options.trace = &std::cout;
    } else if (argument == "--sound-rom" && inputs.sound_rom == nullptr && index + 1 < argc) {
      inputs.sound_rom = argv[++index];
    } else if (argument == "--midi-in" && inputs.midi_input == nullptr && index + 1 < argc) {
      inputs.midi_input = argv[++index];
    } else if (argument == "--stop-at" && !options.stop_before && index + 1 < argc) {
      options.stop_before = address(argv[++index]);
      if (!options.stop_before) { return invalid_arguments(); }
    } else {
      return invalid_arguments();
    }
  }
  return run_firmware(argv[2], options, inputs);
}
