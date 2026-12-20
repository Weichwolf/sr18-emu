// SPDX-License-Identifier: GPL-3.0-only
#include "cache.hpp"

#include "vi/boot.hpp"

#include <algorithm>
#include <blackfin/core.hpp>
#include <cerrno>
#include <charconv>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <expected>
#include <fcntl.h>
#include <filesystem>
#include <format>
#include <fstream>
#include <ios>
#include <set>
#include <span>
#include <sstream>
#include <string>
#include <system_error>
#include <unistd.h>
#include <utility>
#include <vector>

namespace sr18::host::aot {
namespace {

std::uint64_t locator(std::span<const std::byte> bytes) noexcept {
  constexpr std::uint64_t offset = 14695981039346656037ULL;
  constexpr std::uint64_t prime = 1099511628211ULL;
  auto hash = offset;
  for (const auto byte : bytes) { hash = (hash ^ std::to_integer<std::uint8_t>(byte)) * prime; }
  return hash;
}

std::vector<std::byte> read_artifact(const std::filesystem::path &path) {
  std::error_code error;
  if (!std::filesystem::is_regular_file(path, error)) { return {}; }
  std::ifstream file(path, std::ios::binary | std::ios::ate);
  const auto size = file.tellg();
  // A cached file contains the native object for one firmware block or region.
  constexpr std::streamsize limit = 4L * 1024L * 1024L;
  if (size <= 0 || size > limit) { return {}; }
  std::vector<std::byte> artifact(static_cast<std::size_t>(size));
  if (!file.seekg(0).read(reinterpret_cast<char *>(artifact.data()), size)) { return {}; }
  return artifact;
}

bool write_all(int descriptor, std::span<const std::byte> bytes) {
  while (!bytes.empty()) {
    const auto count = ::write(descriptor, bytes.data(), bytes.size());
    if (count < 0 && errno == EINTR) { continue; }
    if (count <= 0) { return false; }
    bytes = bytes.subspan(static_cast<std::size_t>(count));
  }
  return true;
}

bool write_artifact(const std::filesystem::path &path, std::span<const std::byte> artifact) {
  const auto temporary = path.string() + ".part." + std::to_string(::getpid());
  constexpr unsigned private_mode = 0600;
  const auto descriptor =
      ::open(temporary.c_str(), O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, private_mode);
  if (descriptor < 0) { return false; }
  const auto written = write_all(descriptor, artifact);
  const auto closed = ::close(descriptor) == 0;
  // Readers see either the prior artifact or a complete replacement.
  if (written && closed && std::rename(temporary.c_str(), path.c_str()) == 0) { return true; }
  ::unlink(temporary.c_str());
  return false;
}

}

Cache::Cache(std::filesystem::path directory) : directory_(std::move(directory)) {}

std::expected<Cache, std::string> Cache::open(const std::filesystem::path &directory) {
  if (directory.empty()) { return std::unexpected("The AOT cache directory must not be empty"); }
  const auto compiler = blackfin::Core::compiler_identity();
  const auto key = locator(std::as_bytes(std::span(compiler.data(), compiler.size())));
  const auto path = directory / std::format("blackfin-{:016x}", key);
  std::error_code error;
  std::filesystem::create_directories(path, error);
  if (error) {
    return std::unexpected(
        std::format("Cannot open AOT cache {} ({})", path.string(), error.message()));
  }
  return Cache(path);
}

std::expected<blackfin::NativeImage, blackfin::PreparationError>
Cache::prepare(const blackfin::CodeImage &image, blackfin::CompileOptions options) {
  return resolve(image, options, true);
}

std::size_t Cache::preload(Application &application) {
  constexpr std::size_t digits = 8;
  constexpr int hex = 16;
  std::set<std::uint32_t> addresses;
  std::error_code error;
  for (std::filesystem::directory_iterator it(directory_, error), end; !error && it != end;
       it.increment(error)) {
    const auto name = it->path().filename().string();
    if (!name.ends_with(".bfa") || name.size() <= digits || name[digits] != '-') { continue; }
    std::uint32_t address{};
    const auto *last = name.data() + digits;
    const auto parsed = std::from_chars(name.data(), last, address, hex);
    if (parsed.ec == std::errc{} && parsed.ptr == last) { addresses.insert(address); }
  }
  // Directory entries only suggest PCs. Resolve the exact path from the
  // booted board and require Core::load to validate the complete artifact.
  const NativePreparation load{.owner = this,
                               .prepare = [](void *owner, const auto &image, const auto &options) {
                                 return static_cast<Cache *>(owner)->resolve(image, options, false);
                               }};
  std::size_t loaded{};
  for (const auto address : addresses) {
    if (application.preload(address, load)) { ++loaded; }
  }
  return loaded;
}

NativeRegionPlan Cache::load_region_plan(std::span<const std::byte> loader) const {
  const auto file = directory_ / std::format("regions-{:016x}.txt", locator(loader));
  const auto bytes = read_artifact(file);
  constexpr std::size_t maximum_plan_bytes = 4096;
  if (bytes.empty() || bytes.size() > maximum_plan_bytes) { return {}; }
  const std::string text(reinterpret_cast<const char *>(bytes.data()), bytes.size());
  std::istringstream lines(text);
  NativeRegionPlan plan;
  std::string line;
  while (std::getline(lines, line)) {
    if (plan.size() == native_region_limit) { return {}; }
    std::istringstream fields(line);
    auto &addresses = plan.emplace_back();
    std::uint32_t address{};
    while (fields >> address) {
      if (addresses.size() == native_region_span_limit || (address & 1U) != 0 ||
          (!addresses.empty() && addresses.back() >= address)) {
        return {};
      }
      addresses.push_back(address);
    }
    if (!fields.eof() || addresses.size() < 2) { return {}; }
  }
  return plan;
}

bool Cache::save_region_plan(std::span<const std::byte> loader, const NativeRegionPlan &plan) {
  std::ostringstream text;
  for (const auto &region : plan) {
    for (const auto address : region) { text << address << ' '; }
    text << '\n';
  }
  const auto data = std::move(text).str();
  const auto file = directory_ / std::format("regions-{:016x}.txt", locator(loader));
  return write_artifact(file, std::as_bytes(std::span(data)));
}

std::expected<blackfin::NativeImage, blackfin::PreparationError> Cache::resolve(
    const blackfin::CodeImage &image, blackfin::CompileOptions options, bool compile_missing) {
  const auto span = image.variants.front().spans.front();
  auto code_key = locator(span.bytes);
  if (options.link_spans) {
    constexpr auto prime = 1099511628211ULL;
    for (const auto &variant : image.variants) {
      code_key = (code_key ^ variant.id) * prime;
      for (const auto &part : variant.spans) {
        code_key = (code_key ^ part.address) * prime;
        code_key = (code_key ^ locator(part.bytes)) * prime;
      }
    }
  }
  const auto stop = options.stop_before ? std::format("{:08x}", *options.stop_before) : "none";
  const auto path = directory_ / std::format("{:08x}-{:016x}-{:x}-{:x}-{}.{}",
                                             span.address,
                                             code_key,
                                             static_cast<unsigned>(options.selection),
                                             options.block_instruction_limit,
                                             stop,
                                             options.link_spans ? "bfr" : "bfa");
  // The filename locates a candidate. Blackfin validates its full identity and contents.
  if (const auto artifact = read_artifact(path); !artifact.empty()) {
    if (auto loaded = blackfin::Core::load(image, options, artifact)) {
      ++stats_.loaded;
      return loaded;
    }
  }
  if (!compile_missing) {
    return std::unexpected(blackfin::PreparationError{.address = span.address,
                                                      .detail = "No matching native artifact"});
  }
  options.retain_artifact = true;
  auto compiled = blackfin::Core::compile(image, options);
  if (compiled) {
    ++stats_.compiled;
    if (!write_artifact(path, compiled->artifact())) { ++stats_.write_failures; }
  }
  return compiled;
}

}
