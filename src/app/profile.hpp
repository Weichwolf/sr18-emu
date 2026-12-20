// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <filesystem>
#include <string>

namespace sr18::app {

struct Profile {
  std::string firmware;
  std::string sound_rom;
  std::string device_state;
  std::string aot_cache;
};

Profile load_profile(const std::filesystem::path &path);

}
