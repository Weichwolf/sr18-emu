// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstddef>

namespace sr18::host::jack {

// A short lead for publishing a stereo block on the 64-frame live profile.
// This is PCM presentation time. MIDI and the guest cycle clock keep their origin.
constexpr std::size_t playback_prefill_frames(std::size_t period) noexcept {
  constexpr std::size_t live_period = 64;
  constexpr std::size_t prefill = 20;
  return period == live_period ? prefill : 0;
}

}
