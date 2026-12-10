// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "host/audio/pcm.hpp"
#include "vi/boot.hpp"

#include <expected>
#include <memory>
#include <string>

namespace sr18::host::audio {

class WavOutput {
public:
  static std::expected<WavOutput, std::string> create(const char *path);
  WavOutput(WavOutput &&) noexcept;
  WavOutput &operator=(WavOutput &&) noexcept;
  ~WavOutput();

  [[nodiscard]] SportOutput input() noexcept;
  [[nodiscard]] std::expected<void, std::string> finish();

private:
  struct Impl;
  WavOutput(std::unique_ptr<Impl> impl, PcmStream pcm) noexcept;
  std::unique_ptr<Impl> impl_;
  PcmStream pcm_;
};

}
