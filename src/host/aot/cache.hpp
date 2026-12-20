// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "vi/boot.hpp"

#include <blackfin/core.hpp>
#include <cstddef>
#include <cstdint>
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

  // The SR-18 runner supplies one variant with a block or linked block region.
  std::expected<blackfin::NativeImage, blackfin::PreparationError>
  prepare(const blackfin::CodeImage &image, blackfin::CompileOptions options);

  // Load matching artifacts into unused application slots before live activation.
  [[nodiscard]] std::size_t preload(Application &application);
  [[nodiscard]] NativeRegionPlan load_region_plan(std::span<const std::byte> loader) const;
  [[nodiscard]] bool save_region_plan(std::span<const std::byte> loader,
                                      const NativeRegionPlan &plan);

  [[nodiscard]] CacheStats stats() const noexcept { return stats_; }

private:
  std::expected<blackfin::NativeImage, blackfin::PreparationError>
  resolve(const blackfin::CodeImage &image, blackfin::CompileOptions options, bool compile_missing);

  explicit Cache(std::filesystem::path directory);

  std::filesystem::path directory_;
  CacheStats stats_;
};

}
