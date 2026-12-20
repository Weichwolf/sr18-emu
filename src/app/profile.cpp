// SPDX-License-Identifier: GPL-3.0-only
#include "app/profile.hpp"

#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace sr18::app {

Profile load_profile(const std::filesystem::path &path) {
  constexpr auto max_bytes = 16'384;
  std::ifstream input(path, std::ios::ate);
  const auto size = input.tellg();
  if (size <= 0 || size > max_bytes || !input.seekg(0)) {
    throw std::runtime_error("Cannot read instrument profile " + path.string());
  }
  const auto base = std::filesystem::absolute(path).parent_path();
  Profile profile;

  struct Field {
    std::string_view key;
    std::string Profile::*value;
  };

  constexpr std::array fields{
      Field{.key = "firmware", .value = &Profile::firmware},
      Field{.key = "sound-rom", .value = &Profile::sound_rom},
      Field{.key = "device-state", .value = &Profile::device_state},
      Field{.key = "aot-cache", .value = &Profile::aot_cache},
  };
  std::string line;
  while (std::getline(input, line)) {
    std::istringstream parser(line);
    parser >> std::ws;
    if (parser.eof() || parser.peek() == '#') { continue; }
    std::string key, value, extra;
    if (!(parser >> key >> std::quoted(value)) || value.empty() || value.contains('\0') ||
        (parser >> extra)) {
      throw std::runtime_error("Invalid instrument profile field: " + line);
    }
    const auto *const field = std::ranges::find(fields, key, &Field::key);
    if (field == fields.end() || !(profile.*field->value).empty()) {
      throw std::runtime_error("Unknown or duplicate instrument profile field: " + key);
    }
    profile.*field->value = (base / value).lexically_normal().string();
  }
  if (input.bad() || profile.firmware.empty() || profile.sound_rom.empty()) {
    throw std::runtime_error("Instrument profile requires firmware and sound-rom paths");
  }
  if (profile.aot_cache.empty()) { profile.aot_cache = (base / "sr18-aot").string(); }
  return profile;
}

}
