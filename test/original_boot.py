#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check the original application startup against the GNU BF531 trace."""

import re
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
import unittest


EXE, LOADER = sys.argv[1:3]
del sys.argv[1:3]

# GNU as 2.42 for BF531, from the .text.original_uart section of boot.s.
UART_WRAPPER = bytes.fromhex("""
    0e e1 00 00 4e e1 3f 00 a6 6f 00 e3 26 00 7b 01 a6 6f 09 e1 c4 f2 49 e1 42 00 08 91 18 0c 07 18
    89 e1 c8 00 a2 e0 02 10 00 00 f4 2f 0d e1 9c 56 4d e1 01 00 80 e1 90 00 65 00 80 e1 24 00 65 00
    80 e1 64 00 65 00 08 e1 14 04 48 e1 c0 ff 00 95 30 49 fa 13 30 20 08 e1 34 20 48 e1 e0 ff 07 31
    80 b0 00 e1 18 57 40 e1 01 00 00 93 00 e1 26 58 40 e1 01 00 40 b0 08 e1 0c 01 48 e1 c0 ff 00 e1
    00 03 40 e1 00 67 80 b0 80 e1 00 c0 00 93 80 e1 00 e0 40 00 08 e1 04 00 18 60 00 97 08 e1 18 56
    48 e1 01 00 60 00 9f 00 00 e3 03 00 00 20 07 31 18 3e 11 00 00 00
""")
# GNU as 2.42 for BF531, from the .text.original_banner section of boot.s.
BANNER_WRAPPER = bytes.fromhex("""
    0e e1 00 00 4e e1 3f 00 a6 6f 90 61 10 3e 08 e1 34 23 48 e1 00 00 60 00 08 e1 00 05
    48 e1 c0 ff 80 e1 2c 5c 00 97 08 e1 64 38 48 e1 00 00 60 00 00 00
""")
LOADER_HEADER = struct.Struct("<IIH")
WRAPPER_ADDRESS = 0x003D0000
# P2 = 0x003d0000; JUMP (P2).
WRAPPER_JUMP = bytes.fromhex("0a e1 00 00 4a e1 3d 00 52 00")


def wrapped_loader(original, wrapper):
    cursor = 0
    result = bytearray()
    while cursor < len(original):
        address, size, flags = LOADER_HEADER.unpack_from(original, cursor)
        cursor += LOADER_HEADER.size
        payload_size = 0 if flags & 1 else size
        result.extend(LOADER_HEADER.pack(address, size, flags & ~0x8000))
        result.extend(original[cursor:cursor + payload_size])
        cursor += payload_size
    result.extend(LOADER_HEADER.pack(WRAPPER_ADDRESS, len(wrapper), 0))
    result.extend(wrapper)
    result.extend(LOADER_HEADER.pack(0xFFA08000, len(WRAPPER_JUMP), 0x8000))
    result.extend(WRAPPER_JUMP)
    return result


class OriginalStartupTest(unittest.TestCase):
    def test_original_midi_uart_interrupts(self):
        checkpoint = f"{WRAPPER_ADDRESS + len(UART_WRAPPER) - 2:#010x}"
        with TemporaryDirectory() as directory:
            loader = Path(directory) / "uart.ldr"
            loader.write_bytes(wrapped_loader(Path(LOADER).read_bytes(), UART_WRAPPER))
            schedule = Path(directory) / "midi.txt"
            schedule.write_text("128000 144\n256000 36\n384000 100\n")
            proc = subprocess.run(
                [EXE, "--firmware", str(loader), "--midi-in", str(schedule),
                 "--stop-at", checkpoint, "--trace"],
                capture_output=True, text=True, timeout=30,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines()[-1], f"Reached {checkpoint}")
        self.assertEqual(re.findall(r"^R 2 ffc00400 ([0-9a-f]+)$", proc.stdout, re.M),
                         ["90", "24", "64"])
        self.assertEqual(re.findall(r"^W 1 (42f1c[012] [0-9a-f]+)$", proc.stdout, re.M),
                         ["42f1c0 90", "42f1c1 24", "42f1c2 64"])
        transmitted = re.findall(r"^MIDI-TX (\d+) ([0-9a-f]+)$", proc.stdout, re.M)
        self.assertEqual([byte for _, byte in transmitted], ["90", "24", "64"])
        cycles = [int(time) for time, _ in transmitted]
        frame_cycles = 3 * 0x010A * 16 * 10
        self.assertEqual([b - a for a, b in zip(cycles, cycles[1:])], [frame_cycles] * 2)

    def test_original_sr18_banner(self):
        checkpoint = f"{WRAPPER_ADDRESS + len(BANNER_WRAPPER) - 2:#010x}"
        with TemporaryDirectory() as directory:
            loader = Path(directory) / "banner.ldr"
            loader.write_bytes(wrapped_loader(Path(LOADER).read_bytes(), BANNER_WRAPPER))
            proc = subprocess.run(
                [EXE, "--firmware", str(loader), "--stop-at", checkpoint, "--trace"],
                capture_output=True, text=True, timeout=30,
            )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines()[-1], f"Reached {checkpoint}")
        self.assertIn("W 1 42ebe4 0\n", proc.stdout)
        data = re.findall(r"^W 2 ffc0050c ([0-9a-f]+)$", proc.stdout, re.M)
        self.assertEqual(bytes(int(byte, 16) for byte in data), b"\x80Alesis  \x90SR18  ")

    def test_startup_through_sound_dma_enable(self):
        checkpoint = "0x000038fe"
        with TemporaryDirectory() as directory, TemporaryFile(mode="w+t") as trace:
            image = Path(directory) / "empty sound bank.rom"
            with image.open("wb") as stream:
                stream.truncate(32 << 20)
            proc = subprocess.run(
                [EXE, "--firmware", LOADER, "--sound-rom", str(image),
                 "--stop-at", checkpoint, "--trace"],
                text=True,
                stdout=trace,
                stderr=subprocess.PIPE,
                timeout=90,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            trace.seek(0)
            lines = []
            for line in trace:
                lines.append(line.rstrip())
                if line == "R 2 ffc00508 1\n":
                    break
            spi_bytes = []
            startup_outputs = []
            flash_accesses = []
            flash_bus = re.compile(r"^[RW] [124] (?:200[0-9a-f]{5}|20100000) ")
            sic_accesses = []
            sic_bus = re.compile(r"^[RW] 4 ffc001(?:0c|10|14|18|24) ")
            dma_setup = []
            dma_bus = re.compile(r"^W (?:[24] ffc00c[0-9a-f]{2}|2 ffc00800) ")
            dma_reads = []
            panel_tick = []
            vectors = {}
            last = ""
            for line in trace:
                last = line.rstrip()
                if line.startswith("W 2 ffc0050c "):
                    spi_bytes.append(int(line.split()[-1], 16))
                if line.startswith("W 4 ffc00910 "):
                    startup_outputs.append(last)
                elif startup_outputs and line.startswith((
                    "W 1 20306000 ", "W 1 2030a000 ", "W 4 ffc0062c ",
                    "W 2 ffc00704 ", "W 2 ffc0041c ",
                )):
                    startup_outputs.append(last)
                if flash_bus.match(line):
                    flash_accesses.append(last)
                if line.startswith("W 4 ffc00110 ") or (sic_accesses and sic_bus.match(line)):
                    sic_accesses.append(last)
                if line.startswith("W 4 ffc00c84 ") or (dma_setup and dma_bus.match(line)):
                    dma_setup.append(last)
                if line.startswith("D 4 "):
                    dma_reads.append(last)
                if line.startswith(("W 2 ffc00648 ", "R 1 2030c000 ", "W 4 42f0b0 ")):
                    panel_tick.append(last)
                if line.startswith("EVT "):
                    _, index, address = last.split()
                    vectors[int(index)] = int(address, 16)

        self.assertEqual(last, f"Reached {checkpoint}")
        self.assertEqual(lines[-1], "R 2 ffc00508 1")
        # Ordered transmit data from the GNU BF531 reference through 0x00002d86.
        self.assertEqual(spi_bytes, [0x17, 0x50, 0x10, 0x0e, 0x21, 0x80] + [0x20] * 64
                         + [0xc0] + [0] * 64 + [0x40] + [0] * 16 + [0x29, 2, 0xa6, 0, 0xa7, 1])
        self.assertEqual(startup_outputs, [
            "W 4 ffc00910 7ffff",
            "W 1 20306000 ff",
            "W 1 2030a000 0",
            "W 4 ffc0062c 208d5",
            "W 2 ffc00704 1",
            "W 2 ffc0041c 1",
            "W 1 20306000 ff",
            "W 1 2030a000 4",
            "W 1 2030a000 8",
            "W 1 20306000 3f",
        ])
        # The open matrix is the firmware's active-low release baseline.
        self.assertEqual(panel_tick, [
            "W 2 ffc00648 44",
            "R 1 2030c000 ff",
            "W 4 42f0b0 1",
        ])
        self.assertEqual(flash_accesses, [
            "W 2 20100000 0",
            "W 2 20000000 f0",
            "W 2 200000aa 98",
            "R 2 20000020 51",
            "R 2 20000022 52",
            "R 2 20000024 59",
            "R 2 2000004e 19",
            "W 2 20000000 f0",
        ])
        self.assertEqual(sic_accesses, [
            "W 4 ffc00110 0",
            "W 4 ffc00114 67000300",
            "W 4 ffc00118 2205410",
            "W 4 ffc0010c 6fc400",
            "R 4 ffc0010c 6fc400",
            "W 4 ffc00124 6fc400",
        ])
        self.assertEqual({index: vectors.get(index) for index in range(7, 15)}, {
            7: 0xffa09b14,
            8: 0xffa080cc,
            9: 0xffa0bbc4,
            10: 0xffa0b1c8,
            11: 0xffa0b32a,
            12: 0x0000103a,
            13: 0x00015718,
            14: 0x00015826,
        })
        # The DMA reader walks rows of four words with X_MODIFY=32 and Y_MODIFY=-92.
        self.assertEqual(dma_setup, [
            "W 4 ffc00c84 ff804d4c",
            "W 2 ffc00cac 2000",
            "W 2 ffc00c90 4",
            "W 2 ffc00c94 20",
            "W 2 ffc00c98 8",
            "W 2 ffc00c9c ffa4",
            "W 2 ffc00c88 99",
            "W 2 ffc00800 7e03",
        ])
        self.assertEqual(dma_reads[:8], [
            f"D 4 {0xff804d4c + row * 4 + column * 32:x} 0"
            for row in range(2) for column in range(4)
        ])

        self.assertIn("W 4 42edd8 40", lines)
        self.assertIn("W 2 ffc00a14 1", lines)
        high_sdram_stores = [
            line for line in lines if line.startswith("W 4 800000 ")
        ]
        self.assertEqual(high_sdram_stores[:2], ["W 4 800000 200", "W 4 800000 108"])
        self.assertIn("R 4 800000 200", lines)
        gpio_accesses = [line for line in lines if re.match(r"^[RW] 2 ffc007[0-9a-f]{2} ", line)]
        self.assertEqual(gpio_accesses, [
            "W 2 ffc00740 c3e0",
            "W 2 ffc00730 3c1f",
            "W 2 ffc00738 40",
            "W 2 ffc0073c 40",
            "W 2 ffc00718 40",
            "R 2 ffc00700 200",
        ])
        self.assertIn("W 1 42ebe4 0", lines)
        self.assertEqual(lines.count("R 4 ffc00014 27a50cb"), 7)
        setup_write = re.compile(r"^W [24] ffc00(?:[45689][0-9a-f]{2}|c88) ")
        peripherals = [line for line in lines
                       if setup_write.match(line) and not line.startswith("W 2 ffc00648 ")]
        self.assertEqual(peripherals, [
            "W 2 ffc00500 400",
            "W 4 ffc00628 208d5",
            "W 2 ffc00620 19",
            "W 2 ffc00640 4",
            "W 2 ffc00500 5c2c",
            "W 2 ffc00514 29a",
            "W 2 ffc00504 ff06",
            "W 2 ffc0040c 83",
            "W 2 ffc00404 1",
            "W 2 ffc00400 a",
            "W 2 ffc0040c 3",
            "W 2 ffc00424 1",
            "W 2 ffc00404 3",
            "W 2 ffc00c88 0",
            "W 2 ffc00800 0",
            "W 2 ffc00820 0",
            "W 2 ffc00808 17",
            "W 2 ffc0080c 1f",
            "W 2 ffc00828 5",
            "W 2 ffc00804 31f",
            "W 2 ffc00800 7e02",
            "W 2 ffc00824 1f",
            "W 2 ffc00820 203",
            "W 2 ffc00928 29a",
            "W 2 ffc0092c 1",
            "W 2 ffc00924 1f",
            "W 2 ffc00920 203",
            "W 2 ffc0090c 1",
            "W 2 ffc00908 29",
            "W 2 ffc00904 1f",
            "W 2 ffc00900 203",
            "W 2 ffc00504 fd06",
            "W 2 ffc00514 42",
        ])

        first, end = 0xFF804174, 0xFF804444
        actual_fill = []
        for width, address, value in re.findall(r"^W (\d+) ([0-9a-f]+) ([0-9a-f]+)$",
                                                "\n".join(lines), re.M):
            address = int(address, 16)
            if first <= address < end:
                actual_fill.append((int(width), address, int(value, 16)))
        expected_fill = [(4, address, 0) for address in range(first, end, 4)]
        self.assertEqual(actual_fill[:len(expected_fill)], expected_fill)

        counter_pass = re.compile(
            r"W 4 ffb009e0 ([0-9a-f]+)\nW 4 ffb009e4 0\nR 4 ffb009e4 0\nR 4 ffb009e0 \1"
        )
        delay_start = lines.index("W 4 ffb009dc 0") + 1
        ticks = []
        for index in range(delay_start, len(lines), 4):
            match = counter_pass.fullmatch("\n".join(lines[index:index + 4]))
            if match is None:
                break
            ticks.append(int(match[1], 16))
        # The GNU BF531 trace advances by eleven cycles per pass and exits
        # when the low word reaches 400,000. PLL wake timing sets the first tick.
        self.assertGreater(len(ticks), 30_000)
        self.assertEqual({b - a for a, b in zip(ticks[:-1], ticks[1:], strict=True)}, {11})
        self.assertLess(ticks[-2], 400_000)
        self.assertLessEqual(400_000, ticks[-1])


if __name__ == "__main__":
    unittest.main()
