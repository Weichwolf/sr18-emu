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
    def test_startup_fill_and_sdram_heap(self):
        checkpoint = "0x00002344"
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

        first, end = 0xFF804174, 0xFF804444
        actual_fill = []
        for width, address, value in re.findall(r"^W (\d+) ([0-9a-f]+) ([0-9a-f]+)$", proc.stdout, re.M):
            address = int(address, 16)
            if first <= address < end:
                actual_fill.append((int(width), address, int(value, 16)))
        expected_fill = [(4, address, 0) for address in range(first, end, 4)]
        self.assertEqual(actual_fill[:len(expected_fill)], expected_fill)


if __name__ == "__main__":
    unittest.main()
