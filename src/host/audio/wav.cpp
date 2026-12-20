// SPDX-License-Identifier: GPL-3.0-only
#include "host/audio/wav.hpp"

#include "host/audio/pcm.hpp"
#include "vi/boot.hpp"
#include "vi/little_endian.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <fstream>
#include <ios>
#include <limits>
#include <memory>
#include <ostream>
#include <span>
#include <string>
#include <utility>

namespace sr18::host::audio {
namespace {

constexpr std::size_t sample_bytes = 3;
constexpr std::uint32_t bits_per_sample = 8 * sample_bytes;
constexpr std::uint32_t frame_bytes = pcm_channels * sample_bytes;
constexpr std::uint32_t riff_overhead = 36;
constexpr auto max_payload = std::numeric_limits<std::uint32_t>::max() - riff_overhead;
constexpr auto full_scale = 0x1p23;

template <std::size_t Size> void write_number(std::ostream &file, std::uint32_t value) {
  std::array<std::byte, Size> bytes{};
  write_little(bytes, value);
  file.write(reinterpret_cast<const char *>(bytes.data()), bytes.size());
}

void write_header(std::ostream &file, std::uint32_t payload) {
  file.write("RIFF", 4);
  write_number<4>(file, riff_overhead + payload);
  file.write("WAVEfmt ", 8);
  write_number<4>(file, 16);
  write_number<2>(file, 1); // Linear PCM.
  write_number<2>(file, pcm_channels);
  write_number<4>(file, pcm_rate);
  write_number<4>(file, pcm_rate * frame_bytes);
  write_number<2>(file, frame_bytes);
  write_number<2>(file, bits_per_sample);
  file.write("data", 4);
  write_number<4>(file, payload);
}

}

struct WavOutput::Impl {
  Impl(const char *path, std::uint64_t first)
      : file(path, std::ios::binary | std::ios::noreplace), first_cycle(first) {}

  bool write(std::span<const float> samples) noexcept;

  std::ofstream file;
  SportOutput pcm_input;
  WavRenderStats stats;
  std::uint32_t payload{};
  std::uint64_t first_cycle;
  bool second_slot{};
};

bool WavOutput::Impl::write(std::span<const float> samples) noexcept {
  if (samples.size() > (max_payload - payload) / sample_bytes) { return false; }
  std::array<std::byte, 1024 * sample_bytes> buffer{};
  const auto bytes = std::span(buffer);
  while (!samples.empty()) {
    const auto count = std::min(samples.size(), buffer.size() / sample_bytes);
    for (std::size_t index = 0; index < count; ++index) {
      const auto rounded = std::nearbyint(static_cast<double>(samples[index]) * full_scale);
      stats.clipped_samples +=
          static_cast<std::uint64_t>(rounded < -full_scale || rounded >= full_scale);
      const auto value =
          static_cast<std::int32_t>(std::clamp(rounded, -full_scale, full_scale - 1));
      write_little(bytes.subspan(index * sample_bytes, sample_bytes),
                   static_cast<std::uint32_t>(value));
    }
    const auto size = count * sample_bytes;
    if (!file.write(reinterpret_cast<const char *>(buffer.data()),
                    static_cast<std::streamsize>(size))) {
      return false;
    }
    payload += static_cast<std::uint32_t>(size);
    samples = samples.subspan(count);
  }
  return true;
}

std::expected<WavOutput, std::string> WavOutput::create(const char *path,
                                                        std::uint64_t first_cycle) {
  auto impl = std::make_unique<Impl>(path, first_cycle);
  if (!impl->file) { return std::unexpected("Cannot create WAV"); }
  auto pcm = PcmStream::create(
      {.owner = impl.get(), .write = [](void *owner, std::span<const float> samples) noexcept {
         return static_cast<Impl *>(owner)->write(samples);
       }});
  if (!pcm) { return std::unexpected(std::move(pcm.error())); }
  write_header(impl->file, 0);
  if (!impl->file) { return std::unexpected("Cannot write WAV header"); }
  return WavOutput(std::move(impl), std::move(*pcm));
}

WavOutput::WavOutput(std::unique_ptr<Impl> impl, PcmStream pcm) noexcept
    : impl_(std::move(impl)), pcm_(std::move(pcm)) {}

WavOutput::WavOutput(WavOutput &&) noexcept = default;
WavOutput &WavOutput::operator=(WavOutput &&) noexcept = default;
WavOutput::~WavOutput() = default;

SportOutput WavOutput::input() noexcept {
  impl_->pcm_input = pcm_.input();
  return {.owner = impl_.get(), .emit = [](void *owner, SportWord word) noexcept {
            auto &impl = *static_cast<Impl *>(owner);
            const bool starts_frame = !impl.second_slot;
            impl.second_slot = !impl.second_slot;
            if (impl.stats.sport_words == 0 && (!starts_frame || word.cycle < impl.first_cycle)) {
              return;
            }
            if (impl.stats.sport_words++ == 0) { impl.stats.first_word_cycle = word.cycle; }
            impl.pcm_input.emit(impl.pcm_input.owner, word);
          }};
}

WavRenderStats WavOutput::stats() const noexcept {
  auto result = impl_->stats;
  result.frames = impl_->payload / frame_bytes;
  return result;
}

std::expected<void, std::string> WavOutput::finish() {
  const auto drained = pcm_.finish();
  write_header(impl_->file.seekp(0), impl_->payload);
  impl_->file.close();
  if (!impl_->file) { return std::unexpected("Cannot finalize WAV"); }
  if (!drained) { return std::unexpected(std::string(pcm_.error())); }
  return {};
}

}
