// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <blackfin/core.hpp>
#include <cstddef>
#include <expected>
#include <filesystem>
#include <string>

namespace sr18::host::aot {

struct CacheStats {
  std::size_t loaded{};
  std::size_t compiled{};
  std::size_t write_failures{};
};

class Cache {
public:
  static std::expected<Cache, std::string> open(const std::filesystem::path &directory);

  // The SR-18 runner supplies one variant containing a single block.
  std::expected<blackfin::NativeImage, blackfin::PreparationError>
  prepare(const blackfin::CodeImage &image, blackfin::CompileOptions options);

  [[nodiscard]] CacheStats stats() const noexcept { return stats_; }

private:
  explicit Cache(std::filesystem::path directory);

  std::filesystem::path directory_;
  CacheStats stats_;
};

}
