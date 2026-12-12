// SPDX-License-Identifier: GPL-3.0-only
#include "vi/uart.hpp"

#include "vi/peripheral_clock.hpp"

#include <cstdint>
#include <cstdlib>
#include <iostream>

namespace {

constexpr auto data = 0xffc00400U;
constexpr auto ier = 0xffc00404U;
constexpr auto iir = 0xffc00408U;
constexpr auto lcr = 0xffc0040cU;
constexpr auto lsr = 0xffc00414U;
constexpr auto gctl = 0xffc00424U;
constexpr auto receive_irq = 1U << 14U;
constexpr auto transmit_irq = 1U << 15U;
constexpr auto error_irq = 1U << 6U;
constexpr std::uint8_t divisor_access = 0x83U;
constexpr std::uint8_t midi_format = 3;
constexpr std::uint8_t transmit_status = 0x60U;
constexpr std::uint8_t available_and_overrun = 3;
constexpr std::uint8_t status_receive_error = 6;
constexpr std::uint8_t status_receive_ready = 4;
constexpr std::uint8_t status_transmit_ready = 2;
constexpr std::uint8_t status_no_interrupt = 1;
constexpr std::uint8_t note_on = 0x90U;
constexpr std::uint8_t note = 36;
constexpr std::uint8_t velocity = 100;

sr18::PeripheralClock clock(std::uint64_t cycles) {
  return {.cycles = cycles, .pll_divider = 3};
}

bool configure(sr18::Uart &uart) {
  return uart.read(lsr) == transmit_status && uart.read(iir) == status_no_interrupt &&
         uart.write(lcr, clock(0), divisor_access) && uart.read(data) == 1 &&
         uart.write(data, clock(0), 10) && uart.write(ier, clock(0), 1) && uart.read(data) == 10 &&
         uart.read(ier) == 1 && uart.write(lcr, clock(0), midi_format) && uart.read(ier) == 0 &&
         uart.write(gctl, clock(0), 1);
}

bool ignored_input() {
  constexpr auto modem_control = 0xffc00410U;
  constexpr std::uint8_t loopback = 0x10U;
  sr18::Uart uart;
  uart.receive(note_on);
  if (uart.dropped_bytes() != 1 || !configure(uart) ||
      !uart.write(modem_control, clock(0), loopback)) {
    return false;
  }
  uart.receive(note);
  return uart.dropped_bytes() == 2 && uart.read(lsr) == transmit_status;
}

bool receive_buffer() {
  sr18::Uart uart;
  if (!configure(uart) || !uart.write(ier, clock(0), 7)) { return false; }
  uart.receive(note_on);
  if (uart.dropped_bytes() != 0) { return false; }
  uart.receive(note);
  if (uart.interrupts() != (receive_irq | transmit_irq | error_irq) ||
      uart.read(iir) != status_receive_error ||
      uart.read(lsr) != (transmit_status | available_and_overrun) ||
      uart.interrupts() != (receive_irq | transmit_irq) || uart.read(iir) != status_receive_ready ||
      uart.read(data) != note || uart.interrupts() != transmit_irq ||
      uart.read(iir) != status_transmit_ready) {
    return false;
  }
  return uart.dropped_bytes() == 1 && uart.read(iir) == status_no_interrupt &&
         uart.read(data) == note && uart.read(lsr) == transmit_status && uart.interrupts() == 0;
}

bool transmit_timing() {
  sr18::Uart uart;
  constexpr auto first_write = 100U;
  constexpr auto first_shift = first_write + 3U;
  constexpr auto frame_cycles = 3U * 266U * 16U * 10U;
  constexpr auto first_done = first_shift + frame_cycles;
  constexpr auto second_done = first_done + frame_cycles;
  if (!configure(uart) || !uart.write(ier, clock(0), 2) || uart.interrupts() != transmit_irq ||
      !uart.write(data, clock(first_write), note_on) || uart.interrupts() != 0 ||
      uart.deadline() != first_shift || uart.read(lsr) != 0 ||
      uart.service(clock(first_shift - 1)) || uart.service(clock(first_shift)) ||
      uart.interrupts() != transmit_irq || uart.deadline() != first_done) {
    return false;
  }
  if (!uart.write(data, clock(first_shift), velocity) || uart.interrupts() != 0 ||
      uart.deadline() != first_done || uart.service(clock(first_done - 1))) {
    return false;
  }
  const auto first = uart.service(clock(first_done));
  if (!first || first->value != note_on || first->cycle != first_done ||
      uart.interrupts() != transmit_irq || uart.deadline() != second_done ||
      uart.read(iir) != status_transmit_ready) {
    return false;
  }
  const auto second = uart.service(clock(second_done));
  return second && second->value == velocity && second->cycle == second_done && !uart.deadline() &&
         uart.read(lsr) == transmit_status && uart.interrupts() == 0;
}

}

int main() {
  if (!ignored_input() || !receive_buffer() || !transmit_timing()) {
    std::cerr << "Blackfin UART register or timing test failed\n";
    return EXIT_FAILURE;
  }
  return EXIT_SUCCESS;
}
