// SPDX-License-Identifier: GPL-3.0-only
.text
  P0.L = 0x124;
  P0.H = 0xffc0;
  R0 = 1;
  [P0 + 0] = R0;
  P0.L = 0;
  R0.L = 0x6400;
  W[P0] = R0.L;
  SSYNC;
  IDLE;
  P1.L = 0x100;
  P1.H = 0;
  R1 = [P1 + 0];
  R2 = [P1 + 4];
  .short 0xffff; // Reserved instruction for the boot fault diagnostic.
  .short 0x0000;

.section .text.gpio,"ax",@progbits
  P0.L = 0x0700;
  P0.H = 0xffc0;
  R0 = 0x3c (Z);
  W[P0] = R0.L;
  R0 = 0x0c;
  W[P0 + 0x04] = R0;
  R0 = 0x05;
  W[P0 + 0x08] = R0;
  R0 = 0x15;
  W[P0 + 0x0c] = R0;
  R1 = W[P0] (Z);
  R0 = 0x40;
  W[P0 + 0x18] = R0;
  R1 = W[P0 + 0x10] (Z);
  R1 = W[P0 + 0x20] (Z);
  R0 = 0xc3e0 (Z);
  W[P0 + 0x40] = R0;
  R1 = W[P0 + 0x40] (Z);
  P0.L = 0x0014;
  [P0] = R0;
  R1 = [P0];
  NOP;

.section .text.panel_contacts,"ax",@progbits
  P0.L = 0xa000;
  P0.H = 0x2030;
  P1.L = 0xc000;
  P1.H = 0x2030;
  R0 = 2;
  B[P0] = R0;
  R1 = B[P1] (Z);
  R0 = 0x14;
  B[P0] = R0;
  R1 = B[P1] (Z);
  R0 = 0x10;
  B[P0] = R0;
  R1 = B[P1] (Z);
  P2 = 200 (Z);
  LSETUP(panel_wait, panel_wait) LC0 = P2;
panel_wait:
  NOP;
  R1 = B[P1] (Z);
  R0 = 4;
  B[P0] = R0;
  R1 = B[P1] (Z);
  NOP;

.section .text.timer_uart,"ax",@progbits
  P0.L = 0x0400;
  P0.H = 0xffc0;
  R0 = 3;
  W[P0 + 0x04] = R0;
  R0 = 0x83 (Z);
  W[P0 + 0x0c] = R0;
  R1 = W[P0] (Z);
  R0 = 1;
  W[P0 + 0x04] = R0;
  R0 = 10;
  W[P0] = R0.L;
  R1 = W[P0 + 0x04] (Z);
  R0 = 3;
  W[P0 + 0x0c] = R0;
  R1 = W[P0 + 0x04] (Z);
  P0.L = 0x0640;
  R0 = 5;
  W[P0] = R0.L;
  R0 = 0;
  W[P0] = R0.L;
  R1 = [P0];
  R0 = 4;
  [P0 + 0x04] = R0;
  R1 = W[P0 + 0x04] (Z);
  NOP;

.section .text.midi_out,"ax",@progbits
  P0.L = 0x0400;
  P0.H = 0xffc0;
  R0 = 3;
  W[P0 + 0x0c] = R0;
  R0 = 1;
  W[P0 + 0x24] = R0;
  R0 = 0xfa (Z);
  W[P0] = R0.L;
midi_out_wait:
  R1 = W[P0 + 0x14] (Z);
  CC = BITTST(R1, 5);
  IF !CC JUMP midi_out_wait;
  R0 = 0xf8 (Z);
  W[P0] = R0.L;
midi_out_done:
  JUMP.S midi_out_done;

.section .text.sport,"ax",@progbits
  P0.L = 0x0800;
  P0.H = 0xffc0;
  P1.L = 0x0900;
  P1.H = 0xffc0;
  R0 = 0x17;
  W[P0 + 0x08] = R0;
  R0 = 0x29 (Z);
  W[P1 + 0x08] = R0;
  R1 = W[P0 + 0x08] (Z);
  R2 = W[P1 + 0x08] (Z);
  R0 = 0x1f;
  W[P0 + 0x24] = R0;
  R1 = W[P0 + 0x24] (Z);
  R1 = W[P1 + 0x24] (Z);
  NOP;

.section .text.cache_entry,"ax",@progbits
  P2.L = 0x0200;
  P2.H = 0;
  JUMP (P2);

.section .text.cache_code,"ax",@progbits
  // Loaded at 0x0200. The target instruction starts at 0x0218.
  P0.L = 0x0218;
  P0.H = 0;
  P1.L = 0x0100;
  P1.H = 0;
  R1 = 0x6010 (Z); // Encoding of R0 = 2.
  R2 = 0;
  JUMP.S cached_target;
cached_target:
  R0 = 1;
  [P1++] = R0;
  CC = R2 == 0;
  IF !CC JUMP cache_done;
  W[P0] = R1.L;
  R2 = 1;
  JUMP.S cached_target;
cache_done:
  NOP;

.section .text.spi,"ax",@progbits
  P0.L = 0x0004;
  P0.H = 0xffc0;
  R0 = 3;
  W[P0] = R0.L;
  P0.L = 0x0500;
  R1 = W[P0 + 0x08] (Z);
  R0 = 2;
  W[P0 + 0x14] = R0;
  R0 = 0x5000 (Z);
  W[P0] = R0.L;
  R0 = 0x2a;
  W[P0 + 0x0c] = R0;
  R1 = W[P0 + 0x08] (Z);
  R1 = W[P0 + 0x10] (Z);
  R1 = W[P0 + 0x08] (Z);
  P1 = 63;
  LSETUP(spi_wait_short, spi_wait_short) LC0 = P1;
spi_wait_short:
  NOP;
  R1 = W[P0 + 0x08] (Z);
  P1 = 31;
  LSETUP(spi_wait_more, spi_wait_more) LC0 = P1;
spi_wait_more:
  NOP;
  R1 = W[P0 + 0x08] (Z);
  R1 = W[P0 + 0x18] (Z);
  R1 = W[P0 + 0x08] (Z);
  R0 = 0;
  W[P0] = R0.L;
  R1 = W[P0 + 0x10] (Z);
  R1 = W[P0 + 0x08] (Z);
  R0 = 0x5101 (Z);
  W[P0] = R0.L;
  R0 = 0x2b;
  W[P0 + 0x0c] = R0;
  R0 = 0x2c;
  W[P0 + 0x0c] = R0;
  R1 = W[P0 + 0x08] (Z);
  P1 = 0x180 (Z);
  LSETUP(spi_wait_queue, spi_wait_queue) LC0 = P1;
spi_wait_queue:
  NOP;
  R1 = W[P0 + 0x08] (Z);
  R0 = 0x10;
  W[P0 + 0x08] = R0;
  R1 = W[P0 + 0x08] (Z);
  R1 = W[P0 + 0x10] (Z);
  R1 = W[P0 + 0x08] (Z);
  NOP;

.macro flash_setup
  P0.L = 0x0500;
  P0.H = 0xffc0;
  R0 = 2;
  W[P0 + 0x14] = R0;
  R0 = 0x5409 (Z);
  W[P0] = R0.L;
.endm

.macro flash_select flag
  R0 = \flag (Z);
  W[P0 + 0x04] = R0;
.endm

.macro flash_send byte
  R0 = \byte (Z);
  W[P0 + 0x0c] = R0;
flash_wait\@:
  R1 = W[P0 + 0x08] (Z);
  CC = BITTST(R1, 0);
  IF !CC JUMP flash_wait\@;
  R1 = W[P0 + 0x10] (Z);
.endm

.section .text.flash_program,"ax",@progbits
  flash_setup
  flash_select 0xfb06
  flash_send 0x06
  flash_select 0xff06
  flash_select 0xfb06
  flash_send 0x02
  flash_send 0x03
  flash_send 0xa5
  flash_send 0x17
  flash_send 0x5a
  flash_select 0xff06
flash_in_flight:
  JUMP.S flash_in_flight;

.section .text.flash_read,"ax",@progbits
  flash_setup
  flash_select 0xfb06
  flash_send 0x03
  flash_send 0x03
  flash_send 0xa5
  flash_send 0x17
  flash_send 0x00
  flash_select 0xff06
  NOP;

.section .text.sport_transmit,"ax",@progbits
  P0.L = 0x0800;
  P0.H = 0xffc0;
  P1.L = 0x0900;
  P1.H = 0xffc0;
  R1 = W[P0 + 0x30] (Z);
  R0 = 15;
  W[P0 + 0x04] = R0;
  P2 = 8;
  LSETUP(sport_fill_short, sport_fill_short) LC0 = P2;
sport_fill_short:
  W[P0 + 0x10] = R0;
  R1 = W[P0 + 0x30] (Z);
  W[P0 + 0x10] = R0;
  R1 = W[P0 + 0x30] (Z);
  R1 = W[P1 + 0x30] (Z);
  R0 = 31;
  W[P1 + 0x04] = R0;
  R0.H = 0xabcd;
  P2 = 4;
  LSETUP(sport_fill_long, sport_fill_long) LC0 = P2;
sport_fill_long:
  [P1 + 0x10] = R0;
  R1 = W[P1 + 0x30] (Z);
  [P1 + 0x10] = R0;
  R1 = W[P1 + 0x30] (Z);
  R0 = 32;
  W[P1 + 0x30] = R0;
  R1 = W[P1 + 0x30] (Z);
  R0 = 3;
  W[P1] = R0.L;
  R1 = W[P1 + 0x30] (Z);
  P2 = 1400 (Z);
  LSETUP(sport_clock_wait, sport_clock_wait) LC0 = P2;
sport_clock_wait:
  NOP;
  R1 = W[P1 + 0x30] (Z);
  R0 = 16;
  W[P1 + 0x30] = R0;
  R1 = W[P1 + 0x30] (Z);
  R1 = [P1 + 0x10]; // The transmit data register is write-only.

.section .text.stream,"ax",@progbits
  P0.L = 0x0800;
  P0.H = 0xffc0;
  R0 = 15;
  W[P0 + 0x04] = R0;
  R0 = 3;
  W[P0] = R0.L;
  P1.L = 0x0400;
  P1.H = 0xffc0;
  W[P1 + 0x0c] = R0;
  R0 = 1;
  W[P1 + 0x24] = R0;
stream_receive:
  R1 = W[P1 + 0x14] (Z);
  CC = BITTST(R1, 0);
  IF !CC JUMP stream_receive;
  R0 = W[P1] (Z);
  W[P0 + 0x10] = R0;
  JUMP stream_receive;

.section .text.sound_rom,"ax",@progbits
  P0.L = 0;
  P0.H = 0x2000;
  P1.L = 0;
  P1.H = 0x2010;
  R1 = [P0];
  R1 = B[P0 + 3] (Z);
  P2.L = 0xfffc;
  P2.H = 0x200f;
  R1 = [P2];
  R0 = 0xf0 (Z);
  W[P0] = R0;
  P3.L = 0xaa;
  P3.H = 0x2000;
  R0 = 0x98 (Z);
  W[P3] = R0;
  R1 = W[P0 + 0x20] (Z);
  R1 = W[P0 + 0x22] (Z);
  R1 = W[P0 + 0x24] (Z);
  R1 = W[P0 + 0x4e] (Z);
  R0 = 0xf0 (Z);
  W[P0] = R0;
  R1 = W[P0 + 0x20] (Z);
  R0 = 0x100 (Z);
  W[P1] = R0;
  R1 = [P0];
  R0 = 0x1f00 (Z);
  W[P1] = R0;
  R1 = [P0];
  R1 = [P2];
  R0 = 0;
  W[P1] = R0;
  R1 = [P0];
  R0 = 0x2000 (Z);
  W[P1] = R0; // Bank 32 is out of range.

.section .text.sic,"ax",@progbits
  P0.L = 0x010c;
  P0.H = 0xffc0;
  R1 = [P0];
  R1 = [P0 + 0x04];
  R1 = [P0 + 0x08];
  R1 = [P0 + 0x0c];
  R1 = [P0 + 0x14];
  R1 = [P0 + 0x18];
  R0 = 1;
  [P0 + 0x14] = R0; // Read-only status.
  R1 = [P0 + 0x14];
  R0.L = 0x8230;
  R0.H = 0x7654;
  [P0 + 0x08] = R0;
  R1 = [P0 + 0x08];
  NOP;

.section .text.audio_dma,"ax",@progbits
  SP.L = 0;
  SP.H = 0x10;
  CALL dma_setup;
dma_handler:
  P3.L = 0x0120;
  P3.H = 0xffc0;
  R6 = [P3];
  R7 = W[P4] (Z);
  R6 = 1;
  W[P4] = R6;
  CC = R5 == 0;
  IF !CC JUMP dma_return;
  R5 = 1;
  P3.L = 0x0c84;
  R6 = 0x1100 (Z);
  [P3] = R6;
  R6 = 0x99 (Z);
  W[P3 + 0x04] = R6;
dma_return:
  RTI;
dma_setup:
  P0.L = 0x2028;
  P0.H = 0xffe0;
  R0 = RETS;
  [P0] = R0;
  P0.L = 0x010c;
  P0.H = 0xffc0;
  R0 = 0x300 (Z);
  [P0 + 0x08] = R0;
  R0 = 0x400 (Z);
  [P0] = R0;
  STI R0;
  P0.L = 0x0004;
  R0 = 3;
  W[P0] = R0;
  P0.L = 0x0800;
  R0 = 0x31f (Z);
  W[P0 + 0x04] = R0;
  R0 = 31;
  W[P0 + 0x0c] = R0;
  P1.L = 0x0c84;
  P1.H = 0xffc0;
  R0 = 0x1000 (Z);
  [P1] = R0;
  R0 = 4;
  W[P1 + 0x0c] = R0;
  R0 = 16;
  W[P1 + 0x10] = R0;
  R0 = 4;
  W[P1 + 0x14] = R0;
  R0 = -44;
  W[P1 + 0x18] = R0;
  P4.L = 0x0ca8;
  P4.H = 0xffc0;
  R0 = 0x99 (Z);
  W[P1 + 0x04] = R0;
  R0 = 0x603 (Z);
  W[P0] = R0;
  CALL dma_leave_reset;
  P2 = 400 (Z);
  LSETUP(dma_wait, dma_wait) LC0 = P2;
dma_wait:
  SSYNC;
  R1 = W[P4] (Z);
  P0.L = 0x0120;
  R1 = [P0];
  JUMP dma_finished;
dma_leave_reset:
  R0 = RETS;
  RETI = R0;
  RTI;
dma_finished:
  NOP;

.section .text.mdma,"ax",@progbits
  SP.L = 0;
  SP.H = 0x10;
  CALL mdma_setup;
mdma_handler:
  P3.L = 0x0120;
  P3.H = 0xffc0;
  R6 = [P3];
  R7 = W[P4] (Z);
  R6 = 1;
  W[P4] = R6;
  RTI;
mdma_setup:
  P0.L = 0x2034;
  P0.H = 0xffe0;
  R0 = RETS;
  [P0] = R0;
  P0.L = 0x010c;
  P0.H = 0xffc0;
  R0.L = 0;
  R0.H = 0x20;
  [P0] = R0;
  R0 = 0x2000 (Z);
  STI R0;
  P0.L = 0x0004;
  R0 = 3;
  W[P0] = R0;
  P0.L = 0;
  P0.H = 0x2010;
  R0 = 0x0100 (Z);
  W[P0] = R0;
  P0.L = 0x0e00;
  P0.H = 0xffc0;
  P1.L = 0x0e40;
  P1.H = 0xffc0;
  R0 = 2;
  W[P0 + 0x14] = R0;
  W[P1 + 0x14] = R0;
  R0 = 0x1000 (Z);
  [P1 + 0x20] = R0;
  R0 = 0x1100 (Z);
  [P0 + 0x20] = R0;
  P4.L = 0x0e28;
  P4.H = 0xffc0;
  CALL mdma_leave_reset;
  R0 = 0x4405 (Z);
  W[P1 + 0x08] = R0;
  R0 = 0x4407 (Z);
  W[P0 + 0x08] = R0;
  P2 = 100 (Z);
  LSETUP(mdma_wait, mdma_wait) LC0 = P2;
mdma_wait:
  SSYNC;
  P0.L = 0x2000;
  P0.H = 0;
  R0 = W[P0] (Z);
  R0 = W[P0 + 2] (Z);
  R0 = W[P0 + 8] (Z);
  R0 = W[P0 + 10] (Z);
  R0 = W[P0 + 12] (Z);
  R0 = W[P4] (Z);
  JUMP mdma_finished;
mdma_leave_reset:
  R0 = RETS;
  RETI = R0;
  RTI;
mdma_finished:
  NOP;

.section .text.cached_l1_mdma,"ax",@progbits
  SP.L = 0;
  SP.H = 0x10;
  CALL cached_l1_setup;
cached_l1_interrupt:
  R6 = 1;
  W[P4] = R6;
  RTI;
cached_l1_setup:
  P0.L = 0x2034;
  P0.H = 0xffe0;
  R0 = RETS;
  [P0] = R0;
  P0.L = 0x010c;
  P0.H = 0xffc0;
  R0.L = 0;
  R0.H = 0x20;
  [P0] = R0;
  R0 = 0x2000 (Z);
  STI R0;
  P0.L = 0x0004;
  R0 = 3;
  W[P0] = R0;
  P0.L = 0x0e00;
  P1.L = 0x0e40;
  P1.H = 0xffc0;
  R0 = 2;
  W[P0 + 0x14] = R0;
  W[P1 + 0x14] = R0;
  R0 = 0x1000 (Z);
  [P1 + 0x20] = R0;
  R0 = 0x1100 (Z);
  [P0 + 0x20] = R0;
  P4.L = 0x0e28;
  P4.H = 0xffc0;
  CALL cached_l1_leave_reset;
  P5.L = 0x9000;
  P5.H = 0xffa0;
  CALL (P5);
  P3 = 0x2300 (Z);
  W[P3] = R0;
  R0 = 0x4405 (Z);
  W[P1 + 0x08] = R0;
  R0 = 0x4407 (Z);
  W[P0 + 0x08] = R0;
  P2 = 100 (Z);
  LSETUP(cached_l1_wait, cached_l1_wait) LC0 = P2;
cached_l1_wait:
  SSYNC;
  CALL (P5);
  W[P3 + 2] = R0;
  JUMP cached_l1_finished;
cached_l1_leave_reset:
  R0 = RETS;
  RETI = R0;
  RTI;
cached_l1_finished:
  NOP;

.section .text.cached_l1_callee,"ax",@progbits
  R0 = 1;
  RTS;

.section .text.original_uart,"ax",@progbits
  SP.L = 0;
  SP.H = 0x3f;
  SP += -12;
  CALL midi_setup;
midi_supervisor:
  [--SP] = RETI;
  SP += -12;
midi_receive:
  P1.L = 0xf2c4;
  P1.H = 0x42;
  R0 = [P1];
  CC = R0 == 3;
  IF CC JUMP midi_send;
  P1 = 200 (Z);
  LSETUP(midi_poll_wait, midi_poll_wait) LC0 = P1;
midi_poll_wait:
  NOP;
  JUMP.S midi_receive;
midi_send:
  P5.L = 0x569c;
  P5.H = 1;
  R0 = 0x90 (Z);
  CALL (P5);
  R0 = 0x24 (Z);
  CALL (P5);
  R0 = 0x64 (Z);
  CALL (P5);
midi_poll_tx:
  P0.L = 0x0414;
  P0.H = 0xffc0;
  R0 = W[P0] (Z);
  CC = BITTST(R0, 6);
  IF !CC JUMP midi_poll_tx;
  JUMP midi_finished;
midi_setup:
  P0.L = 0x2034;
  P0.H = 0xffe0;
  R0 = RETS;
  [P0 + 8] = R0;
  R0.L = 0x5718;
  R0.H = 1;
  [P0] = R0;
  R0.L = 0x5826;
  R0.H = 1;
  [P0 + 4] = R0;
  P0.L = 0x010c;
  P0.H = 0xffc0;
  R0.L = 0x0300;
  R0.H = 0x6700;
  [P0 + 8] = R0;
  R0 = 0xc000 (Z);
  [P0] = R0;
  R0 = 0xe000 (Z);
  STI R0;
  P0.L = 4;
  R0 = 3;
  W[P0] = R0;
  P0.L = 0x5618;
  P0.H = 1;
  CALL (P0);
  RAISE 15;
  CALL midi_leave_reset;
midi_reset_fallback:
  JUMP.S midi_reset_fallback;
midi_leave_reset:
  R0 = RETS;
  RETI = R0;
  RTI;
midi_finished:
  NOP;

.section .text.original_banner,"ax",@progbits
  SP.L = 0;
  SP.H = 0x3f;
  SP += -12;
  R0 = 0x32;
  SYSCFG = R0;
  P0.L = 0x2334;
  P0.H = 0;
  CALL (P0);
  P0.L = 0x0500;
  P0.H = 0xffc0;
  R0 = 0x5c2c (Z);
  W[P0] = R0;
  P0.L = 0x3864;
  P0.H = 0;
  CALL (P0);
  NOP;

.section .text.cache_fallthrough,"ax",@progbits
  P0.L = 0x212; /* cache_patch in the block loaded at 0x200 */
  P0.H = 0;
  R0 = 0x6011 (Z); /* R1 = 2 */
  W[P0] = R0;
  SSYNC;
  CSYNC;
cache_patch:
  R1 = 1;
  CC = R1 == 2;
  IF CC JUMP cache_success;
  .short 0xffff;
  .short 0xffff;
cache_success:
  NOP;
