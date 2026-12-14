// SPDX-License-Identifier: GPL-3.0-only
#include "host/audio/pcm.hpp"

#include "vi/boot.hpp"

#include <algorithm>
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
#include <vector>

namespace sr18::host::audio {
namespace {

constexpr auto core_rate = 400'000'000.0;
constexpr std::uint64_t word_cycles = 4'608;
constexpr auto ratio = pcm_rate * static_cast<double>(word_cycles * pcm_channels) / core_rate;
constexpr std::size_t input_frames = 256;
constexpr std::size_t output_frames = 512;
constexpr auto full_scale = 0x1p31F;
using Converter = std::unique_ptr<SRC_STATE, decltype(&src_delete)>;

// One output frame advances the source clock by exactly 15625/15876.
constexpr std::size_t phases = 15876;
constexpr std::size_t advance = 15625;
constexpr std::size_t taps = 128;
constexpr std::size_t terms = 10;
static_assert(ratio == static_cast<double>(phases) / advance);
static_assert(input_frames * 2 <= output_frames);
constexpr std::array<std::array<double, terms>, taps> polynomial{{
#include "host/audio/live_filter.inc"
}};

struct LiveFilter {
  using Frame = std::array<float, pcm_channels>;
  using Row = std::array<float, taps>;

  LiveFilter() : table(phases) {
    // Expand once before activation. No floating-point clock or interpolation in the worker.
    for (std::size_t index = 0; index < phases; ++index) {
      const auto x = (static_cast<double>(index) * (2.0 / phases)) - 1.0;
      for (std::size_t tap = 0; tap < taps; ++tap) {
        double value{};
        for (auto term = terms; term > 0; --term) { value = value * x + polynomial[tap][term - 1]; }
        table[index][tap] = static_cast<float>(value);
      }
    }
  }

  [[nodiscard]] std::size_t input_for_output(std::size_t frames) const noexcept {
    return ((phase + ((frames - 1) * advance)) / phases) + 1;
  }

  std::size_t convert(std::span<const float> input, std::span<float> output) noexcept {
    std::size_t count{};
    for (std::size_t i = 0; i < input.size(); i += pcm_channels) {
      // Mirror the ring so each dot product sees contiguous newest-first frames.
      cursor = (cursor == 0 ? taps : cursor) - 1;
      history[cursor] = {input[i], input[i + 1]};
      history[cursor + taps] = history[cursor];
      while (phase < phases) {
        const auto &row = table[phase];
        double left{};
        double right{};
        for (std::size_t tap = 0; tap < taps; ++tap) {
          const auto &frame = history[cursor + tap];
          left += static_cast<double>(frame[0]) * row[tap];
          right += static_cast<double>(frame[1]) * row[tap];
        }
        output[count++] = static_cast<float>(left);
        output[count++] = static_cast<float>(right);
        phase += advance;
      }
      phase -= phases;
    }
    return count;
  }

  std::vector<Row> table;
  std::array<Frame, taps * 2> history{};
  std::size_t cursor{};
  std::size_t phase{};
};

}

struct PcmStream::Impl {
  Impl(Converter source, PcmOutput destination) noexcept
      : converter(std::move(source)), output(destination) {}

  void put(SportWord word) noexcept;
  bool convert(std::span<const float> input, bool final) noexcept;
  bool process() noexcept;
  bool finish() noexcept;

  std::unique_ptr<LiveFilter> live;
  Converter converter;
  PcmOutput output;
  std::array<float, input_frames * pcm_channels> native{};
  std::array<float, output_frames * pcm_channels> converted{};
  std::size_t used{};
  std::size_t flush_at{native.size()};
  std::optional<float> first_slot;
  std::optional<std::uint64_t> previous_cycle;
  std::string_view error;
  bool received_frame{};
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
  received_frame = true;
  if (used >= flush_at) { static_cast<void>(process()); }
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
  flush_at = native.size();
  if (!error.empty()) { return false; }
  if (live) {
    if (used == 0) { return true; }
    const auto count = live->convert(std::span(native).first(used), converted);
    used = 0;
    if (!output.write(output.owner, std::span(converted).first(count))) {
      error = "Cannot write stereo PCM";
      return false;
    }
    return true;
  }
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
  if (!received_frame) {
    error = "SPORT0 did not supply a complete stereo frame";
    return false;
  }
  if (!(live ? process() : convert(std::span(native).first(used), true))) { return false; }
  used = 0;
  finished = true;
  return true;
}

std::expected<PcmStream, std::string> PcmStream::create(PcmOutput output, PcmMode mode) {
  if (output.write == nullptr) { return std::unexpected("Missing PCM destination"); }
  if (mode == PcmMode::live) {
    auto impl = std::make_unique<Impl>(Converter(nullptr, src_delete), output);
    impl->live = std::make_unique<LiveFilter>();
    return PcmStream(std::move(impl));
  }
  int status{};
  Converter converter(src_new(SRC_SINC_BEST_QUALITY, static_cast<int>(pcm_channels), &status),
                      src_delete);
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

void PcmStream::process_after_frames(std::size_t frames) noexcept {
  auto &stream = *impl_;
  if (!stream.live) { return; }
  if (frames == 0 || frames > output_frames) {
    stream.flush_at = stream.native.size();
    return;
  }
  const auto samples = stream.live->input_for_output(frames) * pcm_channels;
  stream.flush_at = std::min(samples, stream.native.size());
  if (stream.used >= stream.flush_at) { static_cast<void>(stream.process()); }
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
