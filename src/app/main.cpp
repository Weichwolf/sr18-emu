// SPDX-License-Identifier: GPL-3.0-only
#include "vi/boot.hpp"

#include <charconv>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <format>
#include <fstream>
#include <iostream>
#include <optional>
#include <string_view>
#include <system_error>
#include <vector>

namespace {

std::optional<std::uint32_t> address(std::string_view text) {
  constexpr int hex = 16;
  const bool hexadecimal = text.starts_with("0x") || text.starts_with("0X");
  if (hexadecimal) { text.remove_prefix(2); }
  if (text.empty()) { return std::nullopt; }
  std::uint32_t value{};
  const auto *const start = text.data();
  const auto *const stop = start + text.size();
  const auto result = std::from_chars(start, stop, value, hexadecimal ? hex : 10);
  if (result.ec != std::errc{} || result.ptr != stop || (value & 1U) != 0) { return std::nullopt; }
  return value;
}

int run_firmware(const char *path, const sr18::BootOptions &options) {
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
                 "       sr18-emu --firmware FILE.ldr [--stop-at ADDRESS] [--trace]\n"
                 "Load and run the original SR-18 application.\n";
    return EXIT_SUCCESS;
  }
  if (option == "--version") {
    std::cout << "sr18-emu " SR18_EMU_VERSION "\n";
    return EXIT_SUCCESS;
  }
  if (argc < 3 || std::string_view(argv[1]) != "--firmware") { return invalid_arguments(); }
  sr18::BootOptions options;
  for (int index = 3; index < argc; ++index) {
    const std::string_view argument = argv[index];
    if (argument == "--trace" && options.trace == nullptr) {
      options.trace = &std::cout;
    } else if (argument == "--stop-at" && !options.stop_before && index + 1 < argc) {
      options.stop_before = address(argv[++index]);
      if (!options.stop_before) { return invalid_arguments(); }
    } else {
      return invalid_arguments();
    }
  }
  return run_firmware(argv[2], options);
}
