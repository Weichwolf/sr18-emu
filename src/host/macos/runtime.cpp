// SPDX-License-Identifier: GPL-3.0-only
#include "host/macos/runtime.hpp"

#include "host/aot/cache.hpp"
#include "host/audio/pcm.hpp"
#include "host/guest_clock.hpp"
#include "host/macos/audio.hpp"
#include "host/macos/midi.hpp"
#include "host/midi_clock.hpp"
#include "host/render_timing.hpp"
#include "vi/boot.hpp"
#include "vi/midi.hpp"

#include <AudioToolbox/AudioWorkInterval.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <bit>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <expected>
#include <format>
#include <fstream>
#include <iostream>
#include <latch>
#include <mach/mach_time.h>
#include <mach/thread_act.h>
#include <mach/thread_policy.h>
#include <os/object.h>
#include <os/workgroup.h>
#include <pthread.h>
#include <pthread/qos.h>
#include <span>
#include <stdexcept>
#include <string>
#include <thread>
#include <tuple>
#include <vector>

namespace sr18::host::macos {
namespace {

using namespace std::chrono_literals;
constexpr unsigned render_ahead = 3;
constexpr unsigned midi_delay_periods = render_ahead + 1;
constexpr auto callback_timeout = 1500ms;
constexpr auto device_check_interval = 100ms;
constexpr auto minimum_poll = 50us;
constexpr auto maximum_poll = 500us;
std::atomic<bool> interrupted{};
static_assert(std::atomic<bool>::is_always_lock_free);

extern "C" void interrupt(int /*signal*/) noexcept {
  interrupted.store(true, std::memory_order_relaxed);
}

class Signals {
public:
  Signals() {
    interrupted.store(false, std::memory_order_relaxed);
    struct sigaction action{};
    action.sa_handler = interrupt;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGINT, &action, &interrupt_) != 0) {
      throw std::runtime_error("Cannot install CoreAudio SIGINT handler");
    }
    if (sigaction(SIGTERM, &action, &terminate_) != 0) {
      sigaction(SIGINT, &interrupt_, nullptr);
      throw std::runtime_error("Cannot install CoreAudio SIGTERM handler");
    }
  }

  ~Signals() {
    sigaction(SIGTERM, &terminate_, nullptr);
    sigaction(SIGINT, &interrupt_, nullptr);
  }

  Signals(const Signals &) = delete;
  Signals &operator=(const Signals &) = delete;

private:
  struct sigaction interrupt_{};
  struct sigaction terminate_{};
};

class RenderPriority {
public:
  explicit RenderPriority(const Audio &output)
      : period_(static_cast<std::uint32_t>(output.quantum() / output.frames_per_tick())) {}

  void start() noexcept {
    const thread_time_constraint_policy_data_t policy{
        .period = period_, .computation = period_ / 2, .constraint = period_, .preemptible = 1};
    auto words = std::bit_cast<std::array<integer_t, THREAD_TIME_CONSTRAINT_POLICY_COUNT>>(policy);
    realtime_ =
        thread_policy_set(pthread_mach_thread_np(pthread_self()),
                          THREAD_TIME_CONSTRAINT_POLICY,
                          words.data(),
                          static_cast<mach_msg_type_number_t>(words.size())) == KERN_SUCCESS;
    if (!realtime_) {
      static_cast<void>(pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0));
    }
  }

  void lower() noexcept {
    if (!realtime_) { return; }
    std::array<integer_t, THREAD_STANDARD_POLICY_COUNT> policy{};
    thread_policy_set(pthread_mach_thread_np(pthread_self()),
                      THREAD_STANDARD_POLICY,
                      policy.data(),
                      static_cast<mach_msg_type_number_t>(policy.size()));
    realtime_ = false;
  }

  [[nodiscard]] bool realtime() const noexcept { return realtime_; }

  [[nodiscard]] std::uint32_t period() const noexcept { return period_; }

private:
  std::uint32_t period_;
  bool realtime_{};
};

class AudioInterval {
public:
  explicit AudioInterval(bool enabled) {
    if (!enabled) { return; }
    group_ = AudioWorkIntervalCreate("SR-18 renderer", OS_CLOCK_MACH_ABSOLUTE_TIME, nullptr);
    if (group_ != nullptr && os_workgroup_join(group_, &token_) != 0) {
      os_release(group_);
      group_ = nullptr;
    }
  }

  ~AudioInterval() {
    end();
    if (group_ != nullptr) {
      os_workgroup_leave(group_, &token_);
      os_release(group_);
    }
  }

  AudioInterval(const AudioInterval &) = delete;
  AudioInterval &operator=(const AudioInterval &) = delete;

  void begin(std::uint32_t period) noexcept {
    if (group_ == nullptr) { return; }
    const auto now = mach_absolute_time();
    active_ = os_workgroup_interval_start(group_, now, now + period, nullptr) == 0;
  }

  void end() noexcept {
    if (active_) {
      static_cast<void>(os_workgroup_interval_finish(group_, nullptr));
      active_ = false;
    }
  }

private:
  os_workgroup_interval_t group_{};
  os_workgroup_join_token_s token_{};
  bool active_{};
};

struct PendingMidi {
  midi::Packet message;
  std::uint64_t order;

  static bool later(const PendingMidi &left, const PendingMidi &right) noexcept {
    return std::tie(left.message.timestamp, left.order) >
           std::tie(right.message.timestamp, right.order);
  }
};

class Renderer {
public:
  explicit Renderer(Audio &output)
      : output_(output),
        period_(double(output.quantum()) / output.rate()),
        samples_((std::size_t{output.quantum()} + 2) * audio::pcm_channels) {
    messages_.reserve(midi_capacity);
    bytes_.reserve((guest_cycles(output.quantum() + 1, output.rate()) / MidiClock::serial) +
                   midi::Packet{}.bytes.size());
    replies_.reserve(bytes_.capacity());
  }

  [[nodiscard]] audio::PcmOutput destination() noexcept {
    return {.owner = this, .write = [](void *owner, std::span<const float> samples) noexcept {
              return static_cast<Renderer *>(owner)->collect(samples);
            }};
  }

  [[nodiscard]] MidiOutput midi_output() noexcept {
    return {.owner = this, .emit = [](void *owner, MidiByte byte) noexcept {
              auto &renderer = *static_cast<Renderer *>(owner);
              if (!renderer.collecting_ || renderer.clock_.ticks == 0) { return; }
              if (renderer.replies_.size() < renderer.replies_.capacity()) {
                renderer.replies_.push_back(byte);
              } else {
                ++renderer.stats_.dropped_midi_output;
              }
            }};
  }

  [[nodiscard]] bool ready() const noexcept { return used_ != 0; }

  void activate() noexcept { collecting_ = true; }

  void observe(AudioClock clock) noexcept {
    clock_ = clock;
    if (midi_delay_ == 0) {
      const auto lead = clock.ticks - std::min(clock.ticks, clock.observed_ticks);
      const auto lead_frames = std::ceil(double(lead) * output_.frames_per_tick());
      midi_delay_ = static_cast<unsigned>(std::min(lead_frames, double(output_.rate()))) +
                    midi_delay_periods * output_.quantum();
    }
  }

  void render(Application &application,
              audio::PcmStream &pcm,
              Midi &midi,
              std::uint64_t target,
              RenderPriority *priority = nullptr,
              AudioInterval *interval = nullptr);

  [[nodiscard]] std::uint64_t rendered() const noexcept { return rendered_; }

  [[nodiscard]] std::chrono::duration<double> period() const noexcept { return period_; }

  [[nodiscard]] RunStats stats() const noexcept {
    auto result = stats_;
    result.render = timing_.summary();
    return result;
  }

private:
  bool collect(std::span<const float> samples) noexcept;
  void schedule(Application &application, Midi &midi, std::uint64_t end);
  [[nodiscard]] double event_frame(std::uint64_t ticks) const noexcept;

  Audio &output_;
  const std::chrono::duration<double> period_;
  std::vector<float> samples_;
  std::vector<PendingMidi> messages_;
  std::vector<MidiByte> bytes_;
  std::vector<MidiByte> replies_;
  AudioClock clock_{};
  unsigned midi_delay_{};
  std::uint64_t rendered_{};
  std::uint64_t next_byte_{};
  std::uint64_t order_{};
  std::size_t used_{};
  bool collecting_{};
  RenderTiming timing_;
  RunStats stats_;
};

bool Renderer::collect(std::span<const float> samples) noexcept {
  if (samples.empty()) { return true; }
  if (!collecting_) {
    // Match the JACK stream at the fractional SPORT-to-PCM startup boundary.
    std::ranges::copy(samples.last(audio::pcm_channels), samples_.begin());
    used_ = audio::pcm_channels;
    return true;
  }
  auto destination = std::span(samples_).subspan(used_);
  if (samples.size() > destination.size()) { return false; }
  std::ranges::copy(samples, destination.begin());
  used_ += samples.size();
  return true;
}

double Renderer::event_frame(std::uint64_t ticks) const noexcept {
  const auto elapsed =
      ticks >= clock_.ticks ? double(ticks - clock_.ticks) : -double(clock_.ticks - ticks);
  return double(clock_.first + midi_delay_) + std::round(elapsed * output_.frames_per_tick());
}

void Renderer::schedule(Application &application, Midi &midi, std::uint64_t end) {
  midi::Packet message{};
  while (messages_.size() < midi_capacity && midi.read(message)) {
    messages_.push_back({message, order_++});
    std::ranges::push_heap(messages_, PendingMidi::later);
  }

  const auto rate = output_.rate();
  const auto input_deadline = boot_cycles + guest_cycles(end + 1, rate);
  bytes_.clear();
  while (!messages_.empty() && next_byte_ <= input_deadline) {
    const auto requested = event_frame(messages_.front().message.timestamp);
    if (requested >= double(end)) { break; }
    const auto frame = static_cast<std::uint64_t>(std::max(requested, double(rendered_)));
    auto cycle = std::max(
        {next_byte_, application.cycles() + 1, boot_cycles + guest_cycles(frame + 1, rate)});
    if (requested < double(rendered_)) { ++stats_.late_midi_packets; }
    std::ranges::pop_heap(messages_, PendingMidi::later);
    for (const auto value : messages_.back().message.data()) {
      bytes_.push_back({.cycle = cycle, .value = value});
      cycle += MidiClock::serial;
    }
    next_byte_ = cycle;
    messages_.pop_back();
    ++stats_.midi_packets;
  }
  if (!application.queue_midi(bytes_)) {
    throw std::runtime_error("CoreMIDI input arrived after its guest cycle");
  }
}

void Renderer::render(Application &application,
                      audio::PcmStream &pcm,
                      Midi &midi,
                      std::uint64_t target,
                      RenderPriority *priority,
                      AudioInterval *interval) {
  const auto started = std::chrono::steady_clock::now();
  const auto frames = std::min<std::uint64_t>(target - rendered_, output_.quantum());
  const auto end = rendered_ + frames;
  if (clock_.ticks != 0) { schedule(application, midi, end); }
  const auto deadline = boot_cycles + guest_cycles(end, output_.rate());
  auto stop = application.run_until(deadline, CodePreparation::prepared_only);
  if (stop.stop == BootStop::preparation_required) {
    ++stats_.preparation_periods;
    if (interval != nullptr) { interval->end(); }
    const bool was_realtime = priority != nullptr && priority->realtime();
    if (was_realtime) { priority->lower(); }
    stop = application.run_until(deadline);
    if (was_realtime) { priority->start(); }
  }
  if (stop.stop != BootStop::requested_cycle) {
    throw std::runtime_error(
        std::format("Firmware stopped at 0x{:08x} ({})", stop.pc, stop.detail));
  }
  if (!pcm.process()) { throw std::runtime_error(std::string(pcm.error())); }
  const auto count = static_cast<std::size_t>(frames) * audio::pcm_channels;
  if (used_ < count) { throw std::runtime_error("Firmware produced too few live PCM frames"); }
  if (!output_.write(rendered_, std::span(samples_).first(count))) {
    throw std::runtime_error("CoreAudio PCM queue overflow");
  }
  used_ -= count;
  std::ranges::copy(std::span(samples_).subspan(count, used_), samples_.begin());
  const auto playhead = clock_.first + clock_.frames;
  const auto backlog = playhead > rendered_ ? (playhead - rendered_) / output_.quantum() : 0;
  if (clock_.ticks != 0) {
    timing_.record(backlog, std::chrono::steady_clock::now() - started, period_);
  }
  rendered_ = end;
  if (!replies_.empty()) {
    for (const auto byte : replies_) {
      const auto frame = double(byte.cycle - boot_cycles) * output_.rate() / double(core_rate);
      const auto ticks =
          double(clock_.ticks) + (frame - double(clock_.first)) / output_.frames_per_tick();
      midi.send(byte.value, static_cast<std::uint64_t>(std::max(0.0, std::round(ticks))));
    }
    replies_.clear();
  }
}

RunStats play(std::span<const std::byte> loader,
              BootOptions options,
              aot::Cache *cache,
              unsigned frames,
              MidiRoutes routes,
              std::chrono::seconds startup_watchdog,
              const char *capture_path) {
  Audio output;
  output.open(frames);
  std::ofstream capture;
  if (capture_path != nullptr) {
    capture.exceptions(std::ios::badbit | std::ios::failbit);
    capture.open(capture_path, std::ios::binary | std::ios::noreplace);
    output.prepare_capture();
  }
  Renderer renderer(output);
  Midi midi(routes);
  RenderPriority priority(output);
  auto pcm = audio::PcmStream::create(renderer.destination(), audio::PcmMode::live, output.rate());
  if (!pcm) { throw std::runtime_error(pcm.error()); }

  options.sport_output = pcm->input();
  if (midi.has_output()) { options.midi_output = renderer.midi_output(); }
  const auto startup = std::chrono::steady_clock::now();
  std::cerr << "Preparing SR-18 firmware for CoreAudio\n";
  auto application = Application::create(loader, options);
  if (!application) { throw std::runtime_error(application.error()); }
  constexpr auto boot_slice = core_rate / 20;
  for (auto cycle = boot_slice; cycle <= boot_cycles; cycle += boot_slice) {
    if (interrupted.load(std::memory_order_relaxed)) { return {}; }
    if (std::chrono::steady_clock::now() - startup >= startup_watchdog) {
      throw std::runtime_error("CoreAudio startup watchdog expired");
    }
    const auto boot = application->run_until(cycle);
    if (boot.stop != BootStop::requested_cycle) {
      throw std::runtime_error(
          std::format("Live boot stopped at 0x{:08x} ({})", boot.pc, boot.detail));
    }
  }
  if (interrupted.load(std::memory_order_relaxed)) { return {}; }
  if (!pcm->process()) { throw std::runtime_error(std::string(pcm->error())); }
  if (!renderer.ready()) { throw std::runtime_error("Firmware did not initialize SPORT0 audio"); }
  if (cache != nullptr) {
    const auto loaded = cache->preload(*application);
    std::cerr << std::format("Preloaded {} additional native blocks before CoreAudio activation\n",
                             loaded);
    const auto linked = application->prepare_native_regions(cache->load_region_plan(loader));
    if (linked != 0) { std::cerr << std::format("Prepared {} linked native regions\n", linked); }
  }
  application->index_prepared_entries();
  renderer.activate();
  const auto ahead = std::uint64_t{render_ahead} * output.quantum();
  auto target = ahead + output.quantum();
  while (renderer.rendered() < target) { renderer.render(*application, *pcm, midi, target); }

  midi.open();
  const auto poll =
      std::clamp(std::chrono::duration_cast<std::chrono::microseconds>(renderer.period() / 8),
                 minimum_poll,
                 maximum_poll);
  std::latch renderer_ready(1);
  std::latch audio_started(1);
  bool playing = false;
  std::exception_ptr failure;
  std::thread producer([&] {
    try {
      priority.start();
      AudioInterval interval(priority.realtime());
      renderer_ready.count_down();
      audio_started.wait();
      if (!playing) { return; }
      const auto started = std::chrono::steady_clock::now();
      auto next_check = started;
      AudioClock clock{};
      while (!interrupted.load(std::memory_order_relaxed)) {
        const auto now = std::chrono::steady_clock::now();
        if (now >= next_check) {
          output.check();
          if (clock.ticks == 0 && now - started >= callback_timeout) {
            throw std::runtime_error("No CoreAudio render callbacks received");
          }
          next_check = now + device_check_interval;
        }
        if (output.clock(clock)) {
          AudioClock more{};
          while (output.clock(more)) { clock = more; }
          renderer.observe(clock);
          target = clock.first + clock.frames + ahead;
        }
        if (renderer.rendered() < target) {
          interval.begin(priority.period());
          renderer.render(*application, *pcm, midi, target, &priority, &interval);
          interval.end();
        } else {
          std::this_thread::sleep_for(poll);
        }
      }

      priority.lower();
    } catch (...) { failure = std::current_exception(); }
  });
  renderer_ready.wait();
  try {
    output.start();
    playing = true;
  } catch (...) {
    audio_started.count_down();
    producer.join();
    throw;
  }
  audio_started.count_down();
  std::cerr << std::format("CoreAudio live at {} Hz / {} device frames (requested {})\n",
                           output.rate(),
                           output.device_frames(),
                           frames);
  const auto input = routes.source ? std::format("CoreMIDI source ID {}", *routes.source)
                                   : std::string("SR-18 MIDI In");
  std::cerr << std::format("Live MIDI input active: {}, group {}\n", input, routes.group);
  producer.join();
  if (failure) { std::rethrow_exception(failure); }
  output.stop();
  if (capture.is_open()) {
    output.save_capture(capture);
    capture.close();
  }
  if (!options.flash_image.empty()) {
    std::ranges::copy(application->flash_contents(), options.flash_image.begin());
  }
  auto result = renderer.stats();
  result.underruns = output.underruns();
  result.largest_callback = output.largest_callback();
  result.clock_discontinuities = output.clock_discontinuities();
  result.dropped_midi_packets = midi.dropped();
  result.dropped_midi_bytes = application->dropped_midi_bytes();
  return result;
}

}

std::expected<RunStats, std::string> run(std::span<const std::byte> loader,
                                         BootOptions options,
                                         aot::Cache *cache,
                                         unsigned frames,
                                         MidiRoutes routes,
                                         std::chrono::seconds startup_watchdog,
                                         const char *capture_path) {
  try {
    const Signals signals;
    return play(loader, options, cache, frames, routes, startup_watchdog, capture_path);
  } catch (const std::exception &error) { return std::unexpected(error.what()); }
}

}
