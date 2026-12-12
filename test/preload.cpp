// SPDX-License-Identifier: GPL-3.0-only
#include "host/aot/cache.hpp"
#include "vi/boot.hpp"

#include <algorithm>
#include <array>
#include <blackfin/core.hpp>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <span>
#include <string>
#include <unistd.h>

namespace {

using sr18::host::aot::Cache;

// A final loader record containing JUMP.L to itself at the L1 entry.
constexpr auto loader = std::to_array<std::uint8_t>(
    {0x00, 0x80, 0xa0, 0xff, 0x04, 0x00, 0x00, 0x00, 0x00, 0x80, 0x00, 0xe2, 0x00, 0x00});
constexpr auto deadline = 64U;
constexpr auto prepared = sr18::CodePreparation::prepared_only;

bool check_colliding_entries() {
  // Two JUMP.L instructions 1024 halfwords apart alternate in one lookup slot.
  constexpr auto records = std::to_array<std::uint8_t>(
      {0x00, 0x80, 0xa0, 0xff, 4, 0, 0, 0, 0, 0,    0x00, 0xe2, 0x00, 0x04,
       0x00, 0x88, 0xa0, 0xff, 4, 0, 0, 0, 0, 0x80, 0xff, 0xe2, 0x00, 0xfc});
  constexpr auto target = 0xffa08800U;
  const auto image = std::as_bytes(std::span(records));
  auto app = sr18::Application::create(image);
  if (!app || app->run_until(deadline).stop != sr18::BootStop::requested_cycle ||
      !app->restart(image)) {
    return false;
  }
  if (app->run_until(deadline, prepared).stop != sr18::BootStop::requested_cycle) { return false; }

  // Keep the entry jump unchanged and replace the return jump with a self-loop.
  auto changed = records;
  std::ranges::copy(std::span(loader).last<4>(), std::span(changed).last<4>().begin());
  if (!app->restart(std::as_bytes(std::span(changed)))) { return false; }
  const auto stale = app->run_until(deadline, prepared);
  return stale.stop == sr18::BootStop::preparation_required && stale.pc == target;
}

bool check_continuation() {
  // JUMP.L to the third instruction of a separate span. The first two
  // halfwords are NOPs and the third instruction jumps to itself.
  constexpr auto records =
      std::to_array<std::uint8_t>({0x00, 0x80, 0xa0, 0xff, 0x04, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
                                   0xe2, 0x82, 0x00, 0x00, 0x81, 0xa0, 0xff, 0x08, 0x00, 0x00, 0x00,
                                   0x00, 0x80, 0x00, 0x00, 0x00, 0x00, 0x00, 0xe2, 0x00, 0x00});
  constexpr auto entry = 0xffa08000U;
  constexpr auto target = 0xffa08100U;
  const auto image = std::as_bytes(std::span(records));
  const sr18::NativePreparation compile{
      .prepare = [](void *, const auto &program, const auto &settings) {
        return blackfin::Core::compile(program, settings);
      }};
  auto app = sr18::Application::create(image);
  if (!app || !app->preload(entry, compile) || !app->preload(target, compile) ||
      app->preload(target + 1, compile) || app->preload(target + 2, {})) {
    return false;
  }
  const auto missing = app->run_until(deadline, prepared);
  if (missing.stop != sr18::BootStop::preparation_required || missing.pc != target + 4) {
    return false;
  }
  app->index_prepared_entries();
  const auto resumed = app->run_until(deadline, prepared);
  if (resumed.stop != sr18::BootStop::requested_cycle || resumed.pc != target + 4 ||
      !app->restart(image)) {
    return false;
  }
  app->index_prepared_entries();
  const auto direct = app->run_until(deadline, prepared);
  if (direct.stop != resumed.stop || direct.pc != resumed.pc || direct.cycles != resumed.cycles) {
    return false;
  }

  // A change before the continuation invalidates the full cached span.
  auto changed = records;
  constexpr auto prefix_byte = 24U;
  changed[prefix_byte] = 8;
  if (!app->restart(std::as_bytes(std::span(changed)))) { return false; }
  app->index_prepared_entries();
  const auto stale = app->run_until(deadline, prepared);
  return stale.stop == sr18::BootStop::preparation_required && stale.pc == target + 4;
}

bool check_preload(const std::filesystem::path &directory) {
  auto cache = Cache::open(directory);
  if (!cache) { return false; }
  const auto image = std::as_bytes(std::span(loader));
  sr18::BootOptions options{};
  options.native_preparation = {
      .owner = &*cache, .prepare = [](void *owner, const auto &program, const auto &settings) {
        return static_cast<Cache *>(owner)->prepare(program, settings);
      }};
  auto training = sr18::Application::create(image, options);
  if (!training) { return false; }
  const auto first = training->run_until(deadline);
  if (first.stop != sr18::BootStop::requested_cycle || cache->stats().compiled != 1) {
    return false;
  }
  auto fresh = sr18::Application::create(image);
  if (!fresh || cache->preload(*fresh) != 1 || cache->preload(*fresh) != 0 ||
      fresh->cycles() != 0 || cache->stats().loaded != 1) {
    return false;
  }
  const auto replay = fresh->run_until(deadline, prepared);
  const auto sample = fresh->execution_sample();
  if (sample.cycles != replay.cycles || sample.pc != replay.pc || sample.instructions == 0) {
    return false;
  }
  if (replay.stop != first.stop || replay.cycles != first.cycles || replay.pc != first.pc) {
    return false;
  }

  auto changed = loader;
  changed[changed.size() - 2] = 2;
  auto different = sr18::Application::create(std::as_bytes(std::span(changed)));
  if (!different || cache->preload(*different) != 0 ||
      different->run_until(deadline, prepared).stop != sr18::BootStop::preparation_required) {
    return false;
  }

  for (const auto &entry : std::filesystem::recursive_directory_iterator(directory)) {
    if (entry.path().extension() == ".bfa") { std::ofstream(entry.path()) << "truncated"; }
  }
  auto damaged = sr18::Application::create(image);
  return damaged && cache->preload(*damaged) == 0 && cache->stats().compiled == 1 &&
         damaged->run_until(deadline, prepared).stop == sr18::BootStop::preparation_required;
}

}

int main() {
  const auto pattern =
      std::filesystem::temp_directory_path() / ("sr18-preload-" + std::to_string(::getpid()));
  if (!std::filesystem::create_directory(pattern)) { return EXIT_FAILURE; }
  const auto passed = check_preload(pattern) && check_continuation() && check_colliding_entries();
  std::filesystem::remove_all(pattern);
  if (!passed) { std::cerr << "Native preloading did not preserve the booted image\n"; }
  return passed ? EXIT_SUCCESS : EXIT_FAILURE;
}
