// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "vi/boot.hpp"

#include <cstddef>
#include <cstdint>
#include <expected>
#include <memory>
#include <span>
#include <string>
#include <string_view>

namespace sr18::host::audio {

inline constexpr auto pcm_rate = 44'100U;
inline constexpr std::size_t pcm_channels = 2;

struct PcmOutput {
  void *owner;
  // Receives interleaved stereo samples for the duration of the call.
  bool (*write)(void *owner, std::span<const float> samples) noexcept;
};

enum class PcmMode : std::uint8_t { offline, live };

class PcmStream {
public:
  static std::expected<PcmStream, std::string> create(PcmOutput output,
                                                      PcmMode mode = PcmMode::offline);
  PcmStream(PcmStream &&) noexcept;
  PcmStream &operator=(PcmStream &&) noexcept;
  ~PcmStream();

  [[nodiscard]] SportOutput input() noexcept;
  // Flush a live batch as soon as the requested output is ready, within the
  // normal buffer limit. An explicit process call ends the request.
  void process_after_frames(std::size_t frames) noexcept;
  // Deliver available PCM without ending the stream.
  bool process() noexcept;
  // Drain the converter at the end of a finite render.
  bool finish() noexcept;
  [[nodiscard]] std::string_view error() const noexcept;

private:
  struct Impl;
  explicit PcmStream(std::unique_ptr<Impl> impl) noexcept;
  std::unique_ptr<Impl> impl_;
};

}
