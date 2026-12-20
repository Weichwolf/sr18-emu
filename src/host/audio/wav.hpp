// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "host/audio/pcm.hpp"
#include "vi/boot.hpp"

#include <cstdint>
#include <expected>
#include <memory>
#include <string>

namespace sr18::host::audio {

struct WavRenderStats {
  std::uint64_t first_word_cycle{};
  std::uint64_t sport_words{};
  std::uint64_t clipped_samples{};
  std::uint32_t frames{};
};

class WavOutput {
public:
  static std::expected<WavOutput, std::string> create(const char *path,
                                                      std::uint64_t first_cycle = 0);
  WavOutput(WavOutput &&) noexcept;
  WavOutput &operator=(WavOutput &&) noexcept;
  ~WavOutput();

  [[nodiscard]] SportOutput input() noexcept;
  [[nodiscard]] WavRenderStats stats() const noexcept;
  [[nodiscard]] std::expected<void, std::string> finish();

private:
  struct Impl;
  WavOutput(std::unique_ptr<Impl> impl, PcmStream pcm) noexcept;
  std::unique_ptr<Impl> impl_;
  PcmStream pcm_;
};

}
