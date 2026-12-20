// SPDX-License-Identifier: GPL-3.0-only
#include "host/macos/audio.hpp"

#include "host/audio/pcm.hpp"

#include <AudioToolbox/AUComponent.h>
#include <AudioToolbox/AudioComponent.h>
#include <AudioToolbox/AudioOutputUnit.h>
#include <AudioToolbox/AudioUnitProperties.h>
#include <CoreAudio/AudioHardware.h>
#include <CoreAudio/AudioHardwareBase.h>
#include <CoreAudioTypes/CoreAudioBaseTypes.h>
#include <MacTypes.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <mach/mach_time.h>
#include <ostream>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>

namespace sr18::host::macos {
namespace {

constexpr unsigned channels = 2;
constexpr auto stereo_bytes = channels * sizeof(float);
static_assert(std::atomic<const char *>::is_always_lock_free);
static_assert(std::atomic<unsigned>::is_always_lock_free);
static_assert(std::atomic<std::uint64_t>::is_always_lock_free);

constexpr unsigned largest_quantum = 8192;
constexpr double nanoseconds_per_second = 1'000'000'000;

void require(OSStatus status, std::string_view operation) {
  if (status != noErr) {
    throw std::runtime_error(std::string(operation) + " (" + std::to_string(status) + ")");
  }
}

constexpr AudioObjectPropertyAddress address(AudioObjectPropertySelector selector) noexcept {
  return {selector, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain};
}

constexpr auto buffer_size = address(kAudioDevicePropertyBufferFrameSize);

template <typename Value> Value property(AudioObjectID object, AudioObjectPropertyAddress key) {
  Value value{};
  UInt32 bytes = sizeof(value);
  require(AudioObjectGetPropertyData(object, &key, 0, nullptr, &bytes, &value),
          "Read CoreAudio device property");
  if (bytes != sizeof(value)) { throw std::runtime_error("Invalid CoreAudio device property"); }
  return value;
}

AudioDeviceID default_device() {
  return property<AudioDeviceID>(kAudioObjectSystemObject,
                                 address(kAudioHardwarePropertyDefaultOutputDevice));
}

unsigned buffer_frames(AudioDeviceID device) {
  const auto fixed = property<UInt32>(device, buffer_size);
  const auto variable = address(kAudioDevicePropertyUsesVariableBufferFrameSizes);
  if (AudioObjectHasProperty(device, &variable) != 0) {
    return std::max(fixed, property<UInt32>(device, variable));
  }
  return fixed;
}

template <typename Value>
Value unit_property(AudioUnit unit,
                    AudioUnitPropertyID key,
                    AudioUnitScope scope = kAudioUnitScope_Global) {
  Value value{};
  UInt32 bytes = sizeof(value);
  require(AudioUnitGetProperty(unit, key, scope, 0, &value, &bytes),
          "Read output audio unit property");
  return value;
}

} // namespace

Audio::~Audio() {
  stop();
  if (initialized_) { AudioUnitUninitialize(unit_); }
  if (unit_ != nullptr) { AudioComponentInstanceDispose(unit_); }
  restore_buffer();
}

void Audio::open(unsigned frames) {
  device_ = default_device();
  if (device_ == kAudioObjectUnknown) {
    throw std::runtime_error("No default CoreAudio output device");
  }
  const auto rate = property<Float64>(device_, address(kAudioDevicePropertyNominalSampleRate));
  if (rate != audio::pcm_rate && rate != audio::pcm_rate_48k) {
    throw std::runtime_error("CoreAudio requires a device at 44.1 or 48 kHz");
  }
  rate_ = static_cast<unsigned>(rate);
  mach_timebase_info_data_t timebase{};
  require(mach_timebase_info(&timebase), "Read host clock timebase");
  if (timebase.numer == 0 || timebase.denom == 0) {
    throw std::runtime_error("Invalid host clock timebase");
  }
  frames_per_tick_ = rate * timebase.numer / (timebase.denom * nanoseconds_per_second);

  const AudioComponentDescription description{.componentType = kAudioUnitType_Output,
                                              .componentSubType = kAudioUnitSubType_DefaultOutput,
                                              .componentManufacturer = kAudioUnitManufacturer_Apple,
                                              .componentFlags = 0,
                                              .componentFlagsMask = 0};
  auto *const component = AudioComponentFindNext(nullptr, &description);
  if (component == nullptr) {
    throw std::runtime_error("CoreAudio default output unit unavailable");
  }
  require(AudioComponentInstanceNew(component, &unit_), "Create default output unit");
  constexpr auto format_flags =
      kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked | kAudioFormatFlagsNativeEndian;
  const AudioStreamBasicDescription format{.mSampleRate = rate,
                                           .mFormatID = kAudioFormatLinearPCM,
                                           .mFormatFlags = format_flags,
                                           .mBytesPerPacket = stereo_bytes,
                                           .mFramesPerPacket = 1,
                                           .mBytesPerFrame = stereo_bytes,
                                           .mChannelsPerFrame = channels,
                                           .mBitsPerChannel = sizeof(float) * 8,
                                           .mReserved = 0};
  require(AudioUnitSetProperty(unit_,
                               kAudioUnitProperty_StreamFormat,
                               kAudioUnitScope_Input,
                               0,
                               &format,
                               sizeof(format)),
          "Set stereo float output format");
  const AURenderCallbackStruct render{.inputProc = callback, .inputProcRefCon = this};
  require(AudioUnitSetProperty(unit_,
                               kAudioUnitProperty_SetRenderCallback,
                               kAudioUnitScope_Input,
                               0,
                               &render,
                               sizeof(render)),
          "Set CoreAudio render callback");
  require(AudioUnitInitialize(unit_), "Initialize CoreAudio output");
  initialized_ = true;
  const auto granted = unit_property<AudioStreamBasicDescription>(
      unit_, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input);
  if (granted.mSampleRate != rate || granted.mFormatID != format.mFormatID ||
      granted.mFormatFlags != format.mFormatFlags || granted.mBytesPerFrame != stereo_bytes ||
      granted.mChannelsPerFrame != channels) {
    throw std::runtime_error("CoreAudio did not grant interleaved stereo "
                             "float at the device rate");
  }
  if (device_ != unit_property<AudioDeviceID>(unit_, kAudioOutputUnitProperty_CurrentDevice)) {
    throw std::runtime_error("CoreAudio output changed while opening");
  }
  request_buffer(frames);
  device_frames_ = property<UInt32>(device_, buffer_size);
  quantum_ = buffer_frames(device_);
  maximum_slice_ = unit_property<UInt32>(unit_, kAudioUnitProperty_MaximumFramesPerSlice);
  if (quantum_ == 0 || quantum_ > largest_quantum || maximum_slice_ < quantum_) {
    throw std::runtime_error("Unsupported CoreAudio device buffer size");
  }
  audio_.prepare([this](Block &block) { block.samples.resize(std::size_t{quantum_} * channels); });
}

void Audio::request_buffer(unsigned frames) {
  const auto current = property<UInt32>(device_, buffer_size);
  if (current == frames) { return; }
  Boolean settable{};
  require(AudioObjectIsPropertySettable(device_, &buffer_size, &settable),
          "Check CoreAudio device buffer access");
  if (settable == 0) { return; }
  const auto range =
      property<AudioValueRange>(device_, address(kAudioDevicePropertyBufferFrameSizeRange));
  const auto minimum = std::ceil(range.mMinimum);
  const auto maximum = std::floor(range.mMaximum);
  if (!std::isfinite(minimum) || !std::isfinite(maximum) || minimum < 1 || minimum > maximum ||
      minimum > largest_quantum) {
    throw std::runtime_error("Invalid CoreAudio device buffer range");
  }
  frames = static_cast<unsigned>(
      std::clamp(double(frames), minimum, std::min(maximum, double(largest_quantum))));
  if (current == frames) { return; }
  require(AudioObjectSetPropertyData(device_, &buffer_size, 0, nullptr, sizeof(frames), &frames),
          "Set CoreAudio device buffer");
  previous_buffer_ = current;
  requested_buffer_ = frames;
  constexpr auto timeout = std::chrono::seconds(1);
  constexpr auto poll = std::chrono::milliseconds(2);
  const auto deadline = std::chrono::steady_clock::now() + timeout;
  do {
    if (property<UInt32>(device_, buffer_size) == frames) { return; }
    std::this_thread::sleep_for(poll);
  } while (std::chrono::steady_clock::now() < deadline);
  throw std::runtime_error("CoreAudio did not grant the requested frame count");
}

void Audio::restore_buffer() noexcept {
  if (previous_buffer_) {
    UInt32 current{};
    UInt32 bytes = sizeof(current);
    if (AudioObjectGetPropertyData(device_, &buffer_size, 0, nullptr, &bytes, &current) == noErr &&
        current == requested_buffer_) {
      AudioObjectSetPropertyData(
          device_, &buffer_size, 0, nullptr, sizeof(current), &*previous_buffer_);
    }
  }
}

void Audio::start() {
  require(AudioOutputUnitStart(unit_), "Start CoreAudio output");
  running_ = true;
}

void Audio::stop() noexcept {
  if (running_) {
    AudioOutputUnitStop(unit_);
    running_ = false;
  }
}

void Audio::check() const {
  if (const auto *error = error_.load(std::memory_order_acquire)) {
    throw std::runtime_error(error);
  }
  if (default_device() != device_ ||
      property<UInt32>(device_, address(kAudioDevicePropertyDeviceIsAlive)) == 0 ||
      property<Float64>(device_, address(kAudioDevicePropertyNominalSampleRate)) != rate_ ||
      property<UInt32>(device_, buffer_size) != device_frames_ ||
      buffer_frames(device_) != quantum_ ||
      unit_property<UInt32>(unit_, kAudioOutputUnitProperty_IsRunning) == 0) {
    throw std::runtime_error("CoreAudio output changed or stopped");
  }
}

void Audio::prepare_capture() {
  constexpr auto capture_seconds = 12U;
  const auto frames = rate_ * capture_seconds;
  captured_samples_.resize(std::size_t{frames} * channels);
  captured_slices_.resize(frames);
}

void Audio::capture(std::uint64_t ticks, std::span<const float> samples) noexcept {
  auto destination = std::span(captured_samples_).subspan(capture_samples_);
  const auto count = std::min(destination.size(), samples.size());
  if (count == 0) { return; }
  std::ranges::copy(samples.first(count), destination.begin());
  captured_slices_[capture_slices_++] = {.ticks = ticks,
                                         .frames = static_cast<std::uint32_t>(count / channels)};
  capture_samples_ += count;
}

void Audio::save_capture(std::ostream &stream) const {
  mach_timebase_info_data_t timebase{};
  require(mach_timebase_info(&timebase), "Read capture clock timebase");
  stream << rate_ << ' ' << timebase.numer << ' ' << timebase.denom << '\n';
  const auto write = [&stream](auto data) {
    const auto bytes = std::as_bytes(data);
    stream.write(reinterpret_cast<const char *>(bytes.data()),
                 static_cast<std::streamsize>(bytes.size()));
  };
  std::size_t offset{};
  for (const auto &slice : std::span(captured_slices_).first(capture_slices_)) {
    write(std::span(&slice.ticks, 1));
    write(std::span(&slice.frames, 1));
    write(std::span(captured_samples_).subspan(offset, std::size_t{slice.frames} * channels));
    offset += std::size_t{slice.frames} * channels;
  }
}

bool Audio::write(std::uint64_t first, std::span<const float> samples) noexcept {
  return audio_.produce([&](Block &block) noexcept {
    block.first = first;
    block.frames = static_cast<unsigned>(samples.size() / channels);
    std::ranges::copy(samples, block.samples.begin());
  });
}

OSStatus Audio::callback(void *context,
                         AudioUnitRenderActionFlags *flags,
                         const AudioTimeStamp *time,
                         UInt32 bus,
                         UInt32 frames,
                         AudioBufferList *buffers) noexcept [[clang::nonblocking]] {
  auto &audio = *static_cast<Audio *>(context);
  if (frames == 0) { return noErr; }
  if (bus != 0 || frames > audio.maximum_slice_ || buffers == nullptr ||
      buffers->mNumberBuffers != 1 || buffers->mBuffers[0].mNumberChannels != channels ||
      buffers->mBuffers[0].mData == nullptr ||
      buffers->mBuffers[0].mDataByteSize / stereo_bytes < frames) {
    audio.error_.store("Unexpected CoreAudio render buffer", std::memory_order_release);
    return kAudio_ParamError;
  }
  const std::span samples(static_cast<float *>(buffers->mBuffers[0].mData),
                          static_cast<std::size_t>(frames) * channels);
  if (time == nullptr ||
      (time->mFlags & kAudioTimeStampSampleHostTimeValid) != kAudioTimeStampSampleHostTimeValid ||
      !std::isfinite(time->mSampleTime) || time->mHostTime == 0) {
    std::ranges::fill(samples, 0.F);
    if (flags != nullptr) { *flags |= kAudioUnitRenderAction_OutputIsSilence; }
    if (audio.next_frame_ != 0) {
      audio.next_frame_ += frames;
      audio.clock_discontinuities_.fetch_add(1, std::memory_order_relaxed);
      audio.underruns_.fetch_add(1, std::memory_order_relaxed);
    }
    audio.next_sample_.reset();
    return noErr;
  }
  const auto skipped = time->mSampleTime - audio.next_sample_.value_or(time->mSampleTime);
  if (std::abs(skipped) >= 0.5 || time->mHostTime <= audio.last_ticks_) {
    // Keep a forward gap on the PCM timeline. Reanchor a restarted device
    // clock at the next frame and allow the renderer to catch up.
    if (skipped >= 1 && skipped <= audio.rate_) {
      audio.next_frame_ += static_cast<std::uint64_t>(std::round(skipped));
    }
    audio.clock_discontinuities_.fetch_add(1, std::memory_order_relaxed);
  }
  const bool supplied = audio.play(*time, samples);
  if (flags != nullptr) {
    if (supplied) {
      *flags &= ~kAudioUnitRenderAction_OutputIsSilence;
    } else {
      *flags |= kAudioUnitRenderAction_OutputIsSilence;
    }
  }
  return noErr;
}

bool Audio::play(const AudioTimeStamp &time, std::span<float> samples) noexcept {
  const auto observed = mach_absolute_time();
  const auto frames = static_cast<unsigned>(samples.size() / channels);
  const auto first = next_frame_;
  const auto end = first + frames;
  next_frame_ = end;
  next_sample_ = time.mSampleTime + frames;
  last_ticks_ = time.mHostTime;
  if (frames > largest_callback_.load(std::memory_order_relaxed)) {
    largest_callback_.store(frames, std::memory_order_relaxed);
  }

  std::size_t covered = 0;
  std::ranges::fill(samples, 0.F);
  const auto copy = [&](const Block &block) noexcept {
    const auto block_end = block.first + block.frames;
    if (block_end <= first) { return true; }
    if (block.first >= end) { return false; }
    const auto start = std::max(first, block.first);
    const auto length = static_cast<std::size_t>(std::min(end, block_end) - start);
    std::ranges::copy(
        std::span(block.samples)
            .subspan(static_cast<std::size_t>(start - block.first) * channels, length * channels),
        samples.subspan(static_cast<std::size_t>(start - first) * channels).begin());
    covered += length;
    return block_end <= end;
  };
  for (std::size_t slot = 0; slot < queue_slots && audio_.consume(copy); ++slot) {}
  if (covered < frames) { underruns_.fetch_add(1, std::memory_order_relaxed); }
  if (!captured_samples_.empty()) { capture(time.mHostTime, samples); }
  // If the renderer is stalled, the next callback after it catches up publishes
  // a fresh position. Frame labels keep the queued PCM aligned through the gap.
  static_cast<void>(clocks_.push(
      {.first = first, .ticks = time.mHostTime, .observed_ticks = observed, .frames = frames}));
  return covered != 0;
}

} // namespace sr18::host::macos
