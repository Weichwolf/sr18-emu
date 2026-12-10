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
  .short 0xc000;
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
