// SPDX-License-Identifier: GPL-3.0-only
#include <cstdlib>
#include <iostream>
#include <string_view>

int main(int argc, char *argv[]) {
  const std::string_view option = argc == 2 ? argv[1] : "";
  if (argc == 1 || option == "--help" || option == "-h") {
    std::cout << "Usage: sr18-emu [--help | --version]\n"
                 "Alesis SR-18 emulator scaffold.\n";
    return EXIT_SUCCESS;
  }
  if (option == "--version") {
    std::cout << "sr18-emu " SR18_EMU_VERSION "\n";
    return EXIT_SUCCESS;
  }
  std::cerr << "Invalid arguments. Run sr18-emu --help.\n";
  return EXIT_FAILURE;
}
