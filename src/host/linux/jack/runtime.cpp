// SPDX-License-Identifier: GPL-3.0-only
#include "host/linux/jack/runtime.hpp"

#include "host/aot/cache.hpp"
#include "host/audio/pcm.hpp"
#include "host/linux/jack/midi_clock.hpp"
#include "host/linux/jack/period_clock.hpp"
#include "host/linux/jack/preparation.hpp"
#include "host/linux/jack/render_timing.hpp"
#include "vi/boot.hpp"
#include "vi/midi.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <format>
#include <iostream>
#include <jack/jack.h>
#include <jack/midiport.h>
#include <jack/ringbuffer.h>
#include <jack/types.h>
#include <memory>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace sr18::host::jack {
namespace {

constexpr jack_nframes_t max_period_frames = 512;
constexpr std::uint64_t core_rate = 400'000'000;
constexpr std::uint64_t boot_cycles = 2 * core_rate;
constexpr std::size_t midi_capacity = 4096;
constexpr std::size_t audio_capacity = 16;
static_assert(std::atomic<std::uint64_t>::is_always_lock_free);
static_assert(std::atomic<bool>::is_always_lock_free);

std::uint64_t guest_cycles(std::uint64_t frame) noexcept {
  const auto whole_seconds = frame / audio::pcm_rate;
  const auto remaining_frames = frame % audio::pcm_rate;
  return (whole_seconds * core_rate) + (remaining_frames * core_rate / audio::pcm_rate);
}

volatile std::sig_atomic_t interrupted{};

void interrupt([[maybe_unused]] int signal_number) noexcept {
  interrupted = 1;
}

struct Signals {
  Signals()
      : previous_int(std::signal(SIGINT, interrupt)),
        previous_term(std::signal(SIGTERM, interrupt)) {}

  ~Signals() {
    if (previous_int != SIG_ERR) { static_cast<void>(std::signal(SIGINT, previous_int)); }
    if (previous_term != SIG_ERR) { static_cast<void>(std::signal(SIGTERM, previous_term)); }
  }

  using Handler = void (*)(int);
  Handler previous_int;
  Handler previous_term;
};

template <typename T> class Ring {
public:
  explicit Ring(std::size_t capacity)
      : buffer_(jack_ringbuffer_create((capacity + 1) * sizeof(T)), jack_ringbuffer_free) {}

  [[nodiscard]] explicit operator bool() const noexcept { return buffer_ != nullptr; }

  [[nodiscard]] std::size_t available() const noexcept {
    return jack_ringbuffer_read_space(buffer_.get()) / sizeof(T);
  }

  [[nodiscard]] std::size_t space() const noexcept {
    return jack_ringbuffer_write_space(buffer_.get()) / sizeof(T);
  }

  void push(const T &item) noexcept {
    jack_ringbuffer_write(buffer_.get(), reinterpret_cast<const char *>(&item), sizeof(item));
  }

  void peek(T &item) const noexcept {
    jack_ringbuffer_peek(buffer_.get(), reinterpret_cast<char *>(&item), sizeof(item));
  }

  void pop() noexcept { jack_ringbuffer_read_advance(buffer_.get(), sizeof(T)); }

private:
  std::unique_ptr<jack_ringbuffer_t, decltype(&jack_ringbuffer_free)> buffer_;
};

struct AudioBlock {
  std::uint64_t frame{};
  std::array<float, max_period_frames * audio::pcm_channels> pcm{};
};

struct Runtime {
  explicit Runtime(jack_nframes_t frames)
      : period_frames(frames),
        period_time(double(frames) / audio::pcm_rate),
        block{.frame = frames} {}

  int process(jack_nframes_t frames) noexcept;
  void receive_midi(jack_nframes_t frames) noexcept;
  bool receive_audio(std::span<const float> pcm) noexcept;
  std::expected<void, std::string>
  render(Application &application, audio::PcmStream &pcm, std::uint64_t backlog);

  const jack_nframes_t period_frames;
  const std::chrono::duration<double> period_time;
  jack_client_t *client{};
  jack_port_t *midi_in{};
  jack_port_t *left_out{};
  jack_port_t *right_out{};
  Ring<MidiByte> midi{midi_capacity};
  Ring<AudioBlock> audio{audio_capacity};
  PeriodClock periods;
  std::atomic<std::uint64_t> xruns;
  std::atomic<bool> clock_changed;
  std::atomic<bool> shutdown;
  // Process callback state, read by the caller after deactivating the client.
  std::optional<jack_nframes_t> previous_frame;
  std::uint64_t period_start{};
  MidiClock midi_clock;
  MidiTiming midi_timing{};
  RunStats stats;
  // Emulator state, only accessed by the rendering thread.
  std::uint64_t rendered_frames{};
  RenderTiming timing;
  AudioBlock block;
  std::size_t block_used{};
  std::vector<MidiByte> pending;
  bool pcm_ready{};
  bool collecting{};
};

void Runtime::receive_midi(jack_nframes_t frames) noexcept {
  auto *const input = jack_port_get_buffer(midi_in, frames);
  stats.dropped_midi_events += jack_midi_get_lost_event_count(input);
  const auto events = jack_midi_get_event_count(input);
  for (std::uint32_t index = 0; index < events; ++index) {
    jack_midi_event_t event{};
    if (jack_midi_event_get(&event, input, index) != 0 || event.time >= frames || event.size == 0 ||
        event.size > midi.space()) {
      ++stats.dropped_midi_events;
      continue;
    }
    ++stats.midi_events;
    // JACK supplies the assembled message. Start within one sample of its timestamp so
    // a guest instruction that crossed the previous deadline cannot overtake the byte.
    const auto first_byte = boot_cycles + guest_cycles(period_start + event.time + 1);
    const auto message = std::span(event.buffer, event.size);
    const auto schedule = midi_clock.schedule(first_byte, message, midi_timing);
    auto cycle = schedule.first;
    for (const auto value : message) {
      midi.push({.cycle = cycle, .value = value});
      cycle += schedule.spacing;
    }
  }
}

int Runtime::process(jack_nframes_t frames) noexcept {
  auto *const left = static_cast<float *>(jack_port_get_buffer(left_out, frames));
  auto *const right = static_cast<float *>(jack_port_get_buffer(right_out, frames));
  std::fill_n(left, frames, 0.F);
  std::fill_n(right, frames, 0.F);
  if (frames != period_frames || clock_changed.load(std::memory_order_relaxed)) {
    clock_changed.store(true, std::memory_order_relaxed);
    return 0;
  }
  const auto frame = jack_last_frame_time(client);
  if (previous_frame) {
    const jack_nframes_t delta = frame - *previous_frame;
    if (delta < frames || delta % frames != 0) {
      clock_changed.store(true, std::memory_order_relaxed);
      return 0;
    }
    period_start += delta;
  } else {
    stats.first_frame = frame;
  }
  previous_frame = frame;
  ++stats.periods;
  receive_midi(frames);

  AudioBlock ready;
  while (audio.available() != 0) {
    audio.peek(ready);
    if (ready.frame > period_start) { break; }
    audio.pop();
    if (ready.frame == period_start) {
      for (std::size_t sample = 0; sample < frames; ++sample) {
        left[sample] = ready.pcm[2 * sample];
        right[sample] = ready.pcm[(2 * sample) + 1];
      }
      periods.publish(period_start + frames);
      return 0;
    }
  }
  if (period_start >= period_frames) { ++stats.missing_audio_periods; }
  periods.publish(period_start + frames);
  return 0;
}

bool Runtime::receive_audio(std::span<const float> pcm) noexcept {
  pcm_ready = true;
  if (!collecting) {
    // Carry one frame through activation to cover the fractional SPORT/PCM boundary.
    std::ranges::copy(pcm.last(audio::pcm_channels), block.pcm.begin());
    block_used = audio::pcm_channels;
    return true;
  }
  auto output = std::span(block.pcm).first(period_frames * audio::pcm_channels);
  while (!pcm.empty()) {
    const auto count = std::min(pcm.size(), output.size() - block_used);
    std::ranges::copy(pcm.first(count), output.begin() + static_cast<std::ptrdiff_t>(block_used));
    pcm = pcm.subspan(count);
    block_used += count;
    if (block_used == output.size()) {
      if (block.frame >= periods.frames() && audio.space() != 0) { audio.push(block); }
      block.frame += period_frames;
      block_used = 0;
    }
  }
  return true;
}

std::expected<void, std::string>
Runtime::render(Application &application, audio::PcmStream &pcm, std::uint64_t backlog) {
  const auto measured_from = std::chrono::steady_clock::now();
  rendered_frames += period_frames;
  const auto deadline = boot_cycles + guest_cycles(rendered_frames);
  // Admit the next sample's worth of serial completions as well, since the guest may
  // cross the deadline by the duration of its last instruction.
  const auto input_deadline = boot_cycles + guest_cycles(rendered_frames + 1);
  pending.clear();
  while (midi.available() != 0) {
    MidiByte byte{};
    midi.peek(byte);
    if (byte.cycle > input_deadline) { break; }
    pending.push_back(byte);
    midi.pop();
  }
  if (!application.queue_midi(pending)) {
    return std::unexpected("Live MIDI arrived after its guest cycle");
  }
  auto stop = application.run_until(deadline, CodePreparation::prepared_only);
  if (stop.stop == BootStop::preparation_required) {
    ++stats.preparation_periods;
    stop = application.run_until(deadline);
  }
  if (stop.stop != BootStop::requested_cycle) {
    return std::unexpected(std::format("Firmware stopped at 0x{:08x} ({})", stop.pc, stop.detail));
  }
  if (!pcm.process()) { return std::unexpected(std::string(pcm.error())); }
  const auto elapsed = std::chrono::steady_clock::now() - measured_from;
  timing.record(backlog, elapsed, period_time);
  return {};
}

std::expected<void, std::string> open_ports(Runtime &state) {
  auto *const client = state.client;
  state.midi_in = jack_port_register(client, "midi_in", JACK_DEFAULT_MIDI_TYPE, JackPortIsInput, 0);
  state.left_out = jack_port_register(client, "left", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
  state.right_out =
      jack_port_register(client, "right", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
  if (state.midi_in == nullptr || state.left_out == nullptr || state.right_out == nullptr) {
    return std::unexpected("Cannot create SR-18 JACK ports");
  }
  const auto process = [](jack_nframes_t frames, void *owner) {
    return static_cast<Runtime *>(owner)->process(frames);
  };
  const auto rate = [](jack_nframes_t sample_rate, void *owner) {
    if (sample_rate != audio::pcm_rate) {
      static_cast<Runtime *>(owner)->clock_changed.store(true, std::memory_order_relaxed);
    }
    return 0;
  };
  const auto xrun = [](void *owner) {
    static_cast<Runtime *>(owner)->xruns.fetch_add(1, std::memory_order_relaxed);
    return 0;
  };
  if (jack_set_process_callback(client, process, &state) != 0 ||
      jack_set_sample_rate_callback(client, rate, &state) != 0 ||
      jack_set_xrun_callback(client, xrun, &state) != 0) {
    return std::unexpected("Cannot register SR-18 JACK callbacks");
  }
  jack_on_shutdown(
      client,
      [](void *owner) {
        static_cast<Runtime *>(owner)->shutdown.store(true, std::memory_order_relaxed);
      },
      &state);
  return {};
}

}

std::expected<RunStats, std::string> run(std::span<const std::byte> loader,
                                         BootOptions options,
                                         aot::Cache *cache,
                                         std::span<const MidiByte> rehearsal,
                                         MidiTiming midi_timing) {
  std::optional<Runtime> runtime;
  std::unique_ptr<jack_client_t, decltype(&jack_client_close)> client(
      jack_client_open("sr18-emu", JackNoStartServer, nullptr), jack_client_close);
  if (!client) { return std::unexpected("Cannot open a client on the running JACK server"); }
  const auto period_frames = jack_get_buffer_size(client.get());
  if (jack_get_sample_rate(client.get()) != audio::pcm_rate) {
    return std::unexpected("Live mode requires JACK at 44.1 kHz");
  }
  if (period_frames == 0 || period_frames > max_period_frames) {
    return std::unexpected("The JACK period must be at most 512 frames");
  }
  auto &state = runtime.emplace(period_frames);
  state.midi_timing = midi_timing;
  if (!state.midi || !state.audio) { return std::unexpected("Cannot allocate JACK queues"); }
  state.client = client.get();
  if (const auto ports = open_ports(state); !ports) { return std::unexpected(ports.error()); }
  auto pcm =
      audio::PcmStream::create({.owner = &state,
                                .write =
                                    [](void *owner, std::span<const float> samples) noexcept {
                                      return static_cast<Runtime *>(owner)->receive_audio(samples);
                                    }},
                               audio::PcmMode::live);
  if (!pcm) { return std::unexpected(pcm.error()); }
  options.sport_output = pcm->input();
  constexpr auto tail_cycles = core_rate / 10;
  auto application = prepare_session(loader, options, rehearsal, tail_cycles);
  if (!application) { return std::unexpected(application.error()); }
  if (!rehearsal.empty()) {
    std::cerr << std::format("Prepared {} MIDI bytes before live boot\n", rehearsal.size());
  }
  const auto boot = application->run_until(boot_cycles);
  if (boot.stop != BootStop::requested_cycle) {
    return std::unexpected(std::format("Live boot stopped at 0x{:08x} ({})", boot.pc, boot.detail));
  }
  if (!pcm->process()) { return std::unexpected(std::string(pcm->error())); }
  if (!state.pcm_ready) { return std::unexpected("Firmware did not initialize SPORT0 audio"); }
  if (cache != nullptr) {
    const auto loaded = cache->preload(*application);
    std::cerr << std::format("Preloaded {} additional native blocks before JACK activation\n",
                             loaded);
  }
  application->index_prepared_entries();
  state.collecting = true;
  state.pending.reserve((guest_cycles(period_frames + 1) / MidiClock::packet) + 1);
  interrupted = 0;
  const Signals signals;
  if (jack_activate(client.get()) != 0) {
    return std::unexpected("Cannot activate SR-18 JACK client");
  }
  std::cerr << std::format("JACK live at 44100 Hz / {} frames: {}:midi_in, {}:left, {}:right\n",
                           period_frames,
                           jack_get_client_name(client.get()),
                           jack_get_client_name(client.get()),
                           jack_get_client_name(client.get()));

  std::expected<void, std::string> status;
  const auto wait_limit = std::chrono::duration_cast<std::chrono::nanoseconds>(state.period_time);
  while (status && interrupted == 0 && !state.shutdown.load(std::memory_order_relaxed) &&
         !state.clock_changed.load(std::memory_order_relaxed)) {
    const auto published = state.periods.frames();
    if (state.rendered_frames < published) {
      const auto pending = (published - state.rendered_frames) / period_frames;
      status = state.render(*application, *pcm, pending - 1);
    } else {
      state.periods.wait(published, wait_limit);
    }
  }
  if (!state.shutdown.load(std::memory_order_relaxed)) { jack_deactivate(client.get()); }
  client.reset();
  if (!status) { return std::unexpected(status.error()); }
  if (state.clock_changed.load(std::memory_order_relaxed)) {
    return std::unexpected("JACK changed the period or the 44.1 kHz clock during playback");
  }
  if (state.shutdown.load(std::memory_order_relaxed)) {
    return std::unexpected("JACK server shut down");
  }
  if (!options.flash_image.empty()) {
    std::ranges::copy(application->flash_contents(), options.flash_image.begin());
  }
  state.stats.xruns = state.xruns.load(std::memory_order_relaxed);
  state.stats.dropped_midi_bytes = application->dropped_midi_bytes();
  state.stats.render = state.timing.summary();
  return state.stats;
}

}
