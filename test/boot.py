#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the public application loader and board wakeup with independently assembled code."""

from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


EXE = Path(sys.argv.pop(1)).resolve()
ENTRY = 0xFFA08000
# GNU as 2.42, -mcpu=bf531, from boot.s.
CODE = bytes.fromhex(
    "08 e1 24 01 48 e1 c0 ff 08 60 00 b0 08 e1 00 00 00 e1 00 64 00 8a 24 00 20 00 "
    "09 e1 00 01 49 e1 00 00 09 a0 4a a0 00 c0 00 00"
)


def block(address, payload, flags=0):
    return struct.pack("<IIH", address, len(payload), flags) + payload


def loader_fixture(code):
    return (
        block(0xFF800060, b"\x16\0\0\0", 0x10)
        + block(0x100, bytes.fromhex("44 33 22 11 ef be ad de"))
        + struct.pack("<IIH", 0x100, 4, 1)
        + block(ENTRY, code, 0x8000)
    )


class ApplicationBootTest(unittest.TestCase):
    def launch(self, loader, *args):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "application image.ldr"
            path.write_bytes(loader)
            return subprocess.run([str(EXE), "--firmware", str(path), *args],
                                  text=True, capture_output=True, timeout=10)

    def test_after_pll_wake(self):
        proc = self.launch(loader_fixture(CODE), "--stop-at", "0xffa08026", "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "W 4 ffc00124 1",
            "W 2 ffc00000 6400",
            "SSYNC",
            "WAKE PLL",
            "R 4 100 0",
            "R 4 104 deadbeef",
            "Reached 0xffa08026",
        ])

    def test_masked_wake(self):
        # Encode R0 = 0 in the place of R0 = 1, keeping the PLL wake disabled.
        masked = CODE[:8] + bytes.fromhex("00 60") + CODE[10:]
        proc = self.launch(loader_fixture(masked), "--trace")
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn("WAKE PLL", proc.stdout)
        self.assertIn("Waiting for a board wakeup at 0xffa0801a", proc.stderr)

    def test_exact_diagnostic_pc(self):
        proc = self.launch(loader_fixture(CODE))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Stopped at 0xffa08026 with unsupported instruction encoding (bytes 00 c0", proc.stderr)

    def test_loader_rejects_bad_blocks(self):
        bad_images = (
            (loader_fixture(CODE)[:-1], "Invalid loader block"),
            (loader_fixture(CODE) + b"\0", "Unexpected bytes after the final loader block"),
            (block(0xFFA0BFFF, CODE, 0x8000), "outside memory"),
            (block(0x100, CODE, 0x8000), "No application instructions"),
            (block(ENTRY, CODE, 0x8002), "Unsupported loader flags"),
        )
        for loader, diagnostic in bad_images:
            with self.subTest(diagnostic=diagnostic):
                proc = self.launch(loader)
                self.assertEqual(proc.returncode, 1)
                self.assertIn(diagnostic, proc.stderr)


if __name__ == "__main__":
    unittest.main()
