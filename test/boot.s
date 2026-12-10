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
