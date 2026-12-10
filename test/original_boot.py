#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check the original application startup against the GNU BF531 trace."""

import re
import subprocess
import sys
import unittest


EXE, LOADER = sys.argv[1:3]
del sys.argv[1:3]


class OriginalStartupTest(unittest.TestCase):
    def test_startup_through_first_spi_status_read(self):
        checkpoint = "0x00012bee"
        proc = subprocess.run(
            [EXE, "--firmware", LOADER, "--stop-at", checkpoint, "--trace"],
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertIn(f"Reached {checkpoint}", lines)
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
            "R 2 ffc00700 0",
        ])
        self.assertEqual(lines.count("R 4 ffc00014 27a50cb"), 7)
        setup_write = re.compile(r"^W [24] ffc00(?:[45689][0-9a-f]{2}|c88) ")
        peripherals = [line for line in lines if setup_write.match(line)]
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
        for width, address, value in re.findall(r"^W (\d+) ([0-9a-f]+) ([0-9a-f]+)$", proc.stdout, re.M):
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
        self.assertEqual([line for line in lines if line.startswith("R 2 ffc00508 ")],
                         ["R 2 ffc00508 1"])


if __name__ == "__main__":
    unittest.main()
