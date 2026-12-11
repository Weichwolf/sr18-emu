// SPDX-License-Identifier: GPL-3.0-only
#include "host/audio/pcm.hpp"

#include "vi/boot.hpp"

#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <memory>
#include <optional>
#include <samplerate.h>
#include <span>
#include <string>
#include <string_view>
#include <utility>

namespace sr18::host::audio {
namespace {

constexpr auto core_rate = 400'000'000.0;
constexpr std::uint64_t word_cycles = 4'608;
constexpr auto ratio = pcm_rate * static_cast<double>(word_cycles * pcm_channels) / core_rate;
constexpr std::size_t input_frames = 256;
constexpr std::size_t output_frames = 512;
constexpr auto full_scale = 0x1p31F;
using Converter = std::unique_ptr<SRC_STATE, decltype(&src_delete)>;

}

struct PcmStream::Impl {
  Impl(Converter source, PcmOutput destination) noexcept
      : converter(std::move(source)), output(destination) {}

  void put(SportWord word) noexcept;
  bool convert(std::span<const float> input, bool final) noexcept;
  bool process() noexcept;
  bool finish() noexcept;

  Converter converter;
  PcmOutput output;
  std::array<float, input_frames * pcm_channels> native{};
  std::array<float, output_frames * pcm_channels> converted{};
  std::size_t used{};
  std::optional<float> first_slot;
  std::optional<std::uint64_t> previous_cycle;
  std::string_view error;
  bool finished{};
};

void PcmStream::Impl::put(SportWord word) noexcept {
  if (!error.empty()) { return; }
  if (finished) {
    error = "SPORT0 input arrived after the PCM stream ended";
    return;
  }
  if (previous_cycle &&
      (word.cycle < *previous_cycle || word.cycle - *previous_cycle != word_cycles)) {
    error = "Unsupported change in SPORT0 word cadence";
    return;
  }
  previous_cycle = word.cycle;
  const auto sample = static_cast<float>(std::bit_cast<std::int32_t>(word.primary)) / full_scale;
  if (!first_slot) {
    first_slot = sample;
    return;
  }
  native[used++] = *first_slot;
  native[used++] = sample;
  first_slot.reset();
  if (used == native.size()) { static_cast<void>(process()); }
}

bool PcmStream::Impl::convert(std::span<const float> input, bool final) noexcept {
  // Input and output lengths in the libsamplerate interface are stereo frames.
  std::size_t generated{};
  do {
    SRC_DATA data{};
    data.data_in = input.data();
    data.data_out = converted.data();
    data.input_frames = static_cast<long>(input.size() / pcm_channels);
    data.output_frames = static_cast<long>(output_frames);
    data.end_of_input = static_cast<int>(final);
    data.src_ratio = ratio;
    if (const auto status = src_process(converter.get(), &data); status != 0) {
      error = src_strerror(status);
      return false;
    }
    generated = static_cast<std::size_t>(data.output_frames_gen);
    if (generated == 0 && data.input_frames_used == 0 && !input.empty()) {
      error = "PCM conversion did not consume the input";
      return false;
    }
    if (generated != 0 &&
        !output.write(output.owner, std::span(converted).first(generated * pcm_channels))) {
      error = "Cannot write stereo PCM";
      return false;
    }
    input = input.subspan(static_cast<std::size_t>(data.input_frames_used) * pcm_channels);
  } while (!input.empty() || generated == output_frames);
  return true;
}

bool PcmStream::Impl::process() noexcept {
  if (!error.empty()) { return false; }
  if (used <= pcm_channels) { return true; }
  // Keep one complete frame so the final call can flag the end of real input.
  const auto count = used - pcm_channels;
  if (!convert(std::span(native).first(count), false)) { return false; }
  native[0] = native[count];
  native[1] = native[count + 1];
  used = pcm_channels;
  return true;
}

bool PcmStream::Impl::finish() noexcept {
  if (!error.empty()) { return false; }
  if (finished) { return true; }
  if (used == 0) {
    error = "SPORT0 did not supply a complete stereo frame";
    return false;
  }
  if (!convert(std::span(native).first(used), true)) { return false; }
  used = 0;
  finished = true;
  return true;
}

std::expected<PcmStream, std::string> PcmStream::create(PcmOutput output, PcmMode mode) {
  if (output.write == nullptr) { return std::unexpected("Missing PCM destination"); }
  int status{};
  const auto converter_type = mode == PcmMode::live ? SRC_SINC_FASTEST : SRC_SINC_BEST_QUALITY;
  Converter converter(src_new(converter_type, static_cast<int>(pcm_channels), &status), src_delete);
  if (!converter) { return std::unexpected(src_strerror(status)); }
  return PcmStream(std::make_unique<Impl>(std::move(converter), output));
}

PcmStream::PcmStream(std::unique_ptr<Impl> impl) noexcept : impl_(std::move(impl)) {}

PcmStream::PcmStream(PcmStream &&) noexcept = default;
PcmStream &PcmStream::operator=(PcmStream &&) noexcept = default;
PcmStream::~PcmStream() = default;

SportOutput PcmStream::input() noexcept {
  return {.owner = impl_.get(), .emit = [](void *owner, SportWord word) noexcept {
            static_cast<Impl *>(owner)->put(word);
          }};
}

bool PcmStream::process() noexcept {
  return impl_->process();
}

bool PcmStream::finish() noexcept {
  return impl_->finish();
}

std::string_view PcmStream::error() const noexcept {
  return impl_->error;
}

}
