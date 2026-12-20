// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "host/macos/spsc_queue.hpp"

#include <AudioToolbox/AUComponent.h>
#include <CoreAudio/AudioHardware.h>
#include <atomic>
#include <cstdint>
#include <iosfwd>
#include <optional>
#include <span>
#include <vector>

namespace sr18::host::macos {

struct AudioClock {
  std::uint64_t first;
  std::uint64_t ticks;
  std::uint64_t observed_ticks;
  unsigned frames;
};

class Audio {
public:
  Audio() = default;
  ~Audio();
  Audio(const Audio &) = delete;
  Audio &operator=(const Audio &) = delete;

  void open(unsigned frames);
  void start();
  void stop() noexcept;
  void check() const;
  void prepare_capture();
  void save_capture(std::ostream &stream) const;

  [[nodiscard]] unsigned rate() const noexcept { return rate_; }

  [[nodiscard]] unsigned device_frames() const noexcept { return device_frames_; }

  [[nodiscard]] unsigned quantum() const noexcept { return quantum_; }

  [[nodiscard]] double frames_per_tick() const noexcept { return frames_per_tick_; }

  [[nodiscard]] unsigned underruns() const noexcept {
    return underruns_.load(std::memory_order_relaxed);
  }

  [[nodiscard]] unsigned largest_callback() const noexcept {
    return largest_callback_.load(std::memory_order_relaxed);
  }

  [[nodiscard]] unsigned clock_discontinuities() const noexcept {
    return clock_discontinuities_.load(std::memory_order_relaxed);
  }

  [[nodiscard]] bool clock(AudioClock &clock) noexcept { return clocks_.pop(clock); }

  [[nodiscard]] bool write(std::uint64_t first, std::span<const float> samples) noexcept;

private:
  struct Block {
    std::uint64_t first{};
    unsigned frames{};
    std::vector<float> samples;
  };

  struct CaptureSlice {
    std::uint64_t ticks;
    std::uint32_t frames;
  };

  static constexpr std::size_t queue_slots = 16;

  static OSStatus callback(void *context,
                           AudioUnitRenderActionFlags *flags,
                           const AudioTimeStamp *time,
                           UInt32 bus,
                           UInt32 frames,
                           AudioBufferList *buffers) noexcept [[clang::nonblocking]];
  bool play(const AudioTimeStamp &time, std::span<float> samples) noexcept;
  void capture(std::uint64_t ticks, std::span<const float> samples) noexcept;
  void request_buffer(unsigned frames);
  void restore_buffer() noexcept;

  AudioUnit unit_{};
  AudioDeviceID device_{kAudioObjectUnknown};
  bool initialized_{};
  bool running_{};
  unsigned rate_{};
  unsigned device_frames_{};
  unsigned quantum_{};
  unsigned maximum_slice_{};
  std::optional<UInt32> previous_buffer_;
  UInt32 requested_buffer_{};
  double frames_per_tick_{};
  std::uint64_t next_frame_{};
  std::optional<double> next_sample_;
  std::uint64_t last_ticks_{};
  SpscQueue<AudioClock, 128> clocks_;
  SpscQueue<Block, queue_slots> audio_;
  std::vector<float> captured_samples_;
  std::vector<CaptureSlice> captured_slices_;
  std::size_t capture_samples_{};
  std::size_t capture_slices_{};
  std::atomic<const char *> error_;
  std::atomic<unsigned> underruns_;
  std::atomic<unsigned> largest_callback_;
  std::atomic<unsigned> clock_discontinuities_;
};

} // namespace sr18::host::macos
