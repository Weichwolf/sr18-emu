// SPDX-License-Identifier: GPL-3.0-only
#include "host/audio/pcm.hpp"

#include "vi/boot.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <samplerate.h>
#include <span>

namespace {

using sr18::host::audio::pcm_channels;
using sr18::host::audio::PcmMode;
using sr18::host::audio::PcmOutput;
using sr18::host::audio::PcmStream;

constexpr std::uint64_t cadence = 4608;
constexpr auto capacity = 2048 * pcm_channels;
constexpr auto ratio = 15876.0 / 15625.0;
constexpr auto signed_scale = 0x1p31F;

struct Capture {
  std::array<float, capacity> samples{};
  std::size_t used{};

  static bool write(void *owner, std::span<const float> chunk) noexcept {
    auto &capture = *static_cast<Capture *>(owner);
    auto space = std::span(capture.samples).subspan(capture.used);
    if (chunk.size() > space.size()) { return false; }
    std::ranges::copy(chunk, space.begin());
    capture.used += chunk.size();
    return true;
  }

  [[nodiscard]] PcmOutput output() noexcept { return {.owner = this, .write = write}; }
};

bool matches_reference(std::span<const std::int32_t> words,
                       std::size_t words_per_cut,
                       PcmMode mode = PcmMode::offline) {
  Capture capture;
  auto stream = PcmStream::create(capture.output(), mode);
  if (!stream) { return false; }
  const auto input = stream->input();
  std::uint64_t cycle = cadence;
  for (std::size_t index = 0; index < words.size(); ++index, cycle += cadence) {
    input.emit(input.owner,
               {.cycle = cycle,
                .primary = std::bit_cast<std::uint32_t>(words[index]),
                .secondary = static_cast<std::uint32_t>(index)});
    if ((index + 1) % words_per_cut == 0) {
      if (!stream->process()) { return false; }
      if (mode == PcmMode::live && index == 1 && capture.used != 2 * pcm_channels) { return false; }
    }
  }
  if (!stream->finish()) { return false; }

  if (mode == PcmMode::live) {
    // FNV over float words from resample_live on the same signed stereo ramp.
    constexpr std::uint64_t prime = 1099511628211ULL;
    constexpr std::uint64_t expected = 0x3e64b23e835ad283ULL;
    constexpr std::size_t frames = 1220;
    constexpr std::uint64_t basis = 14695981039346656037ULL;
    auto hash = basis;
    for (const float value : std::span(capture.samples).first(capture.used)) {
      hash = (hash ^ std::bit_cast<std::uint32_t>(value)) * prime;
    }
    return capture.used == frames * pcm_channels && hash == expected;
  }
  std::array<float, capacity> source{};
  std::array<float, capacity> reference{};
  std::ranges::transform(words, source.begin(), [](std::int32_t word) {
    return static_cast<float>(word) / signed_scale;
  });
  SRC_DATA data{};
  data.data_in = source.data();
  data.data_out = reference.data();
  data.input_frames = static_cast<long>(words.size() / pcm_channels);
  data.output_frames = static_cast<long>(reference.size() / pcm_channels);
  data.src_ratio = ratio;
  const auto converter = SRC_SINC_BEST_QUALITY;
  return src_simple(&data, converter, static_cast<int>(pcm_channels)) == 0 &&
         capture.used == static_cast<std::size_t>(data.output_frames_gen) * pcm_channels &&
         std::ranges::equal(std::span(capture.samples).first(capture.used),
                            std::span(reference).first(capture.used));
}

bool rejects_broken_cadence() {
  Capture capture;
  auto stream = PcmStream::create(capture.output());
  if (!stream) { return false; }
  const auto input = stream->input();
  input.emit(input.owner, {.cycle = cadence, .primary = 0, .secondary = {}});
  input.emit(input.owner, {.cycle = 3 * cadence, .primary = 0, .secondary = {}});
  return !stream->process() && !stream->finish() && !stream->error().empty() && capture.used == 0;
}

bool publishes_when_output_is_ready(std::span<const std::int32_t> words) {
  Capture triggered;
  Capture manual;
  auto stream = PcmStream::create(triggered.output(), PcmMode::live);
  auto reference = PcmStream::create(manual.output(), PcmMode::live);
  if (!stream || !reference) { return false; }
  const auto input = stream->input();
  const auto control = reference->input();
  constexpr std::array request_sizes{1U, 17U, 64U, 9U};
  constexpr std::size_t output_phase = 15876;
  constexpr std::size_t input_step = 15625;
  std::size_t request_index{};
  auto requested = request_sizes[0];
  std::size_t delivered{};
  stream->process_after_frames(requested);
  for (std::size_t i = 0; i < words.size(); ++i) {
    const sr18::SportWord word{.cycle = (i + 1) * cadence,
                               .primary = std::bit_cast<std::uint32_t>(words[i]),
                               .secondary = {}};
    input.emit(input.owner, word);
    control.emit(control.owner, word);
    const auto complete_frames = (i + 1) / pcm_channels;
    const auto ready = ((complete_frames * output_phase) + input_step - 1) / input_step;
    if (ready >= delivered + requested) {
      delivered = ready;
      request_index = (request_index + 1) % request_sizes.size();
      requested = request_sizes[request_index];
      stream->process_after_frames(requested);
    }
    if (triggered.used != delivered * pcm_channels) { return false; }
  }
  return stream->finish() && reference->finish() && triggered.used == manual.used &&
         std::ranges::equal(std::as_bytes(std::span(triggered.samples).first(triggered.used)),
                            std::as_bytes(std::span(manual.samples).first(manual.used)));
}
}

int main() {
  constexpr std::size_t odd_word_count = 2401;
  constexpr auto two_words = std::array{std::numeric_limits<std::int32_t>::min(),
                                        std::numeric_limits<std::int32_t>::max()};
  std::array<std::int32_t, odd_word_count> words{};
  words.front() = two_words.front();
  words.back() = two_words.back();
  for (std::size_t index = 1; index < words.size() - 1; ++index) {
    constexpr auto amplitude = 1 << 25;
    constexpr auto period = 31U;
    words[index] = (static_cast<std::int32_t>(index % period) - 15) * amplitude;
  }
  constexpr std::size_t irregular_cut = 127;
  if (!matches_reference(two_words, 1) || !matches_reference(words, 1) ||
      !matches_reference(words, irregular_cut) || !matches_reference(words, words.size()) ||
      !matches_reference(words, 1, PcmMode::live) ||
      !matches_reference(words, irregular_cut, PcmMode::live) ||
      !matches_reference(words, words.size(), PcmMode::live) ||
      !publishes_when_output_is_ready(words) || !rejects_broken_cadence()) {
    std::cerr << "Streaming SPORT0 PCM differs from the offline reference\n";
    return EXIT_FAILURE;
  }
  return EXIT_SUCCESS;
}
