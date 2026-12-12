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
    "09 e1 00 01 49 e1 00 00 09 a0 4a a0 ff ff 00 00"
)
GPIO_CODE = bytes.fromhex(
    "08 e1 00 07 48 e1 c0 ff 80 e1 3c 00 00 8a 60 60 80 b4 28 60 00 b5 a8 60 80 b5 "
    "01 95 20 e1 40 00 00 b7 01 a6 41 e4 10 00 80 e1 e0 c3 40 e6 20 00 41 e4 20 00 "
    "08 e1 14 00 00 93 01 91 00 00"
)
PANEL_CONTACT_CODE = bytes.fromhex(
    "08 e1 00 a0 48 e1 30 20 09 e1 00 c0 49 e1 30 20 10 60 00 9b 09 99 a0 60 "
    "00 9b 09 99 80 60 00 9b 09 99 8a e1 c8 00 a2 e0 02 20 00 00 09 99 20 60 "
    "00 9b 09 99 00 00"
)
TIMER_UART_CODE = bytes.fromhex(
    "08 e1 00 04 48 e1 c0 ff 18 60 80 b4 80 e1 83 00 80 b5 01 95 08 60 80 b4 50 60 00 8a "
    "81 a4 18 60 80 b5 81 a4 08 e1 40 06 28 60 00 8a 00 60 00 8a 01 91 20 60 40 b0 81 a4 00 00"
)
MIDI_OUT_CODE = bytes.fromhex(
    "08 e1 00 04 48 e1 c0 ff 18 60 80 b5 08 60 40 e6 12 00 80 e1 fa 00 00 8a "
    "81 a6 29 49 fe 13 80 e1 f8 00 00 8a 00 20"
)
SPORT_CODE = bytes.fromhex(
    "08 e1 00 08 48 e1 c0 ff 09 e1 00 09 49 e1 c0 ff b8 60 00 b5 80 e1 29 00 "
    "08 b5 01 a5 0a a5 f8 60 40 e6 12 00 41 e4 12 00 49 e4 12 00 00 00"
)
SPORT_TRANSMIT_CODE = bytes.fromhex(
    "08 e1 00 08 48 e1 c0 ff 09 e1 00 09 49 e1 c0 ff 41 e4 18 00 78 60 80 b4 42 68 a2 e0 "
    "02 20 00 b6 41 e4 18 00 00 b6 41 e4 18 00 49 e4 18 00 f8 60 88 b4 40 e1 cd ab 22 68 "
    "a2 e0 02 20 08 b1 49 e4 18 00 08 b1 49 e4 18 00 00 61 48 e6 18 00 49 e4 18 00 18 60 "
    "09 8a 49 e4 18 00 8a e1 78 05 a2 e0 02 20 00 00 49 e4 18 00 80 60 48 e6 18 00 49 e4 "
    "18 00 09 a1"
)
CACHE_ENTRY = bytes.fromhex("0a e1 00 02 4a e1 00 00 52 00")
CACHE_CODE = bytes.fromhex(
    "08 e1 18 02 48 e1 00 00 09 e1 00 01 49 e1 00 00 81 e1 10 60 02 60 01 20 "
    "08 60 08 92 02 0c 04 10 40 8a 0a 60 fa 2f 00 00"
)
CACHE_FALLTHROUGH = bytes.fromhex(
    "08 e1 12 02 48 e1 00 00 80 e1 11 60 00 97 24 00 23 00 09 60 11 0c 03 18 ff ff ff ff 00 00"
)
SPI_CODE = bytes.fromhex(
    "08 e1 04 00 48 e1 c0 ff 18 60 00 8a 08 e1 00 05 01 a5 10 60 80 b6 80 e1 00 50 00 8a "
    "50 61 80 b5 01 a5 01 a6 01 a5 f9 69 a2 e0 02 10 00 00 01 a5 f9 68 a2 e0 02 10 00 00 "
    "01 a5 01 a7 01 a5 00 60 00 8a 01 a6 01 a5 80 e1 01 51 00 8a 58 61 80 b5 60 61 80 b5 "
    "01 a5 89 e1 80 01 a2 e0 02 10 00 00 01 a5 80 60 00 b5 01 a5 01 a6 01 a5 00 00"
)
FLASH_PROGRAM_CODE = bytes.fromhex(
    "08 e1 00 05 48 e1 c0 ff 10 60 80 b6 80 e1 09 54 00 8a 80 e1 06 fb 80"
    " b4 80 e1 06 00 80 b5 01 a5 01 49 fe 13 01 a6 80 e1 06 ff 80 b4 80 e1"
    " 06 fb 80 b4 80 e1 02 00 80 b5 01 a5 01 49 fe 13 01 a6 80 e1 03 00 80"
    " b5 01 a5 01 49 fe 13 01 a6 80 e1 a5 00 80 b5 01 a5 01 49 fe 13 01 a6"
    " 80 e1 17 00 80 b5 01 a5 01 49 fe 13 01 a6 80 e1 5a 00 80 b5 01 a5 01"
    " 49 fe 13 01 a6 80 e1 06 ff 80 b4 00 20"
)
FLASH_READ_CODE = bytes.fromhex(
    "08 e1 00 05 48 e1 c0 ff 10 60 80 b6 80 e1 09 54 00 8a 80 e1 06 fb 80"
    " b4 80 e1 03 00 80 b5 01 a5 01 49 fe 13 01 a6 80 e1 03 00 80 b5 01 a5"
    " 01 49 fe 13 01 a6 80 e1 a5 00 80 b5 01 a5 01 49 fe 13 01 a6 80 e1 17"
    " 00 80 b5 01 a5 01 49 fe 13 01 a6 80 e1 00 00 80 b5 01 a5 01 49 fe 13"
    " 01 a6 80 e1 06 ff 80 b4 00 00"
)
SOUND_ROM_CODE = bytes.fromhex(
    "08 e1 00 00 48 e1 00 20 09 e1 00 00 49 e1 10 20 01 91 81 e4 03 00 0a e1 fc ff "
    "4a e1 0f 20 11 91 80 e1 f0 00 00 97 0b e1 aa 00 4b e1 00 20 80 e1 98 00 18 97 "
    "41 e4 10 00 41 e4 11 00 41 e4 12 00 41 e4 27 00 80 e1 f0 00 00 97 41 e4 10 00 "
    "80 e1 00 01 08 97 01 91 80 e1 00 1f 08 97 01 91 11 91 00 60 08 97 01 91 80 e1 "
    "00 20 08 97"
)
SIC_CODE = bytes.fromhex(
    "08 e1 0c 01 48 e1 c0 ff 01 91 41 a0 81 a0 c1 a0 41 a1 81 a1 08 60 40 b1 41 a1 "
    "00 e1 30 82 40 e1 54 76 80 b0 81 a0 00 00"
)
AUDIO_DMA_CODE = bytes.fromhex(
    "0e e1 00 00 4e e1 10 00 00 e3 16 00 0b e1 20 01 4b e1 c0 ff 1e 91 27 95 0e 60 "
    "26 97 05 0c 0a 10 0d 60 0b e1 84 0c 86 e1 00 11 1e 93 86 e1 99 00 9e b4 11 00 "
    "08 e1 28 20 48 e1 e0 ff 07 31 00 93 08 e1 0c 01 48 e1 c0 ff 80 e1 00 03 80 b0 "
    "80 e1 00 04 00 93 40 00 08 e1 04 00 18 60 00 97 08 e1 00 08 80 e1 1f 03 80 b4 "
    "f8 60 80 b5 09 e1 84 0c 49 e1 c0 ff 80 e1 00 10 08 93 20 60 88 b5 80 60 08 b6 "
    "20 60 88 b6 a0 62 08 b7 0c e1 a8 0c 4c e1 c0 ff 80 e1 99 00 88 b4 80 e1 03 06 "
    "00 97 00 e3 0c 00 8a e1 90 01 a2 e0 02 20 24 00 21 95 08 e1 20 01 01 91 04 20 "
    "07 31 18 3e 11 00 00 00"
)
MEMORY_DMA_CODE = bytes.fromhex(
    "0e e1 00 00 4e e1 10 00 00 e3 0b 00 0b e1 20 01 4b e1 c0 ff 1e 91 27 95 0e 60 26 97 "
    "11 00 08 e1 34 20 48 e1 e0 ff 07 31 00 93 08 e1 0c 01 48 e1 c0 ff 00 e1 00 00 40 e1 "
    "20 00 00 93 80 e1 00 20 40 00 08 e1 04 00 18 60 00 97 08 e1 00 00 48 e1 10 20 80 e1 "
    "00 01 00 97 08 e1 00 0e 48 e1 c0 ff 09 e1 40 0e 49 e1 c0 ff 10 60 80 b6 88 b6 80 e1 "
    "00 10 08 b2 80 e1 00 11 00 b2 0c e1 28 0e 4c e1 c0 ff 00 e3 18 00 80 e1 05 44 08 b5 "
    "80 e1 07 44 00 b5 8a e1 64 00 a2 e0 02 20 24 00 08 e1 00 20 48 e1 00 00 00 95 40 a4 "
    "00 a5 40 a5 80 a5 20 95 04 20 07 31 18 3e 11 00 00 00"
)
CACHED_L1_DMA_CODE = bytes.fromhex(
    "0e e1 00 00 4e e1 10 00 00 e3 05 00 0e 60 26 97 11 00 08 e1 34 20 48 e1 "
    "e0 ff 07 31 00 93 08 e1 0c 01 48 e1 c0 ff 00 e1 00 00 40 e1 20 00 00 93 "
    "80 e1 00 20 40 00 08 e1 04 00 18 60 00 97 08 e1 00 0e 09 e1 40 0e 49 e1 "
    "c0 ff 10 60 80 b6 88 b6 80 e1 00 10 08 b2 80 e1 00 11 00 b2 0c e1 28 0e "
    "4c e1 c0 ff 00 e3 18 00 0d e1 00 90 4d e1 a0 ff 65 00 8b e1 00 23 18 97 "
    "80 e1 05 44 08 b5 80 e1 07 44 00 b5 8a e1 64 00 a2 e0 02 20 24 00 65 00 "
    "58 b4 04 20 07 31 18 3e 11 00 00 00"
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

    def test_jack_requires_rom_and_excludes_an_offline_deadline(self):
        loader = loader_fixture(CODE)
        for args in (("--jack",),
                     ("--jack-prepare", "schedule"),
                     ("--jack", "--sound-rom", "unused.rom", "--jack-prepare"),
                     ("--jack", "--sound-rom", "unused.rom", "--jack-prepare", "a", "--jack-prepare", "b"),
                     ("--jack", "--sound-rom", "unused.rom", "--jack-prepare", "a", "--midi-in", "b"),
                     ("--jack", "--sound-rom", "unused.rom", "--stop-cycle", "1000")):
            with self.subTest(args=args):
                proc = self.launch(loader, *args)
                self.assertNotEqual(proc.returncode, 0)
                self.assertIn("Invalid arguments", proc.stderr)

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

    def test_native_artifacts_reopen_and_repair(self):
        loader = loader_fixture(CODE)
        args = ("--stop-at", "0xffa08026", "--trace")
        reference = self.launch(loader, *args)
        self.assertEqual(reference.returncode, 0, reference.stderr)
        with TemporaryDirectory() as directory:
            cache = Path(directory) / "native objects"

            def run():
                proc = self.launch(loader, *args, "--aot-cache", str(cache))
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout, reference.stdout)
                return proc.stderr

            self.assertRegex(run(), r"AOT cache: 0 loaded, [1-9]\d* compiled, 0 write failures")
            artifacts = list(cache.glob("*/*.bfa"))
            self.assertGreater(len(artifacts), 1)
            warm = f"AOT cache: {len(artifacts)} loaded, 0 compiled, 0 write failures"
            self.assertIn(warm, run())

            damaged = artifacts[0]
            damaged.write_bytes(b"interrupted write")
            self.assertIn(
                f"AOT cache: {len(artifacts) - 1} loaded, 1 compiled, 0 write failures",
                run(),
            )
            self.assertIn(warm, run())

    def test_native_artifact_write_failure_keeps_firmware_running(self):
        loader = loader_fixture(CODE)
        with TemporaryDirectory() as directory:
            args = ("--stop-at", "0xffa08026", "--aot-cache", directory)
            cold = self.launch(loader, *args)
            self.assertEqual(cold.returncode, 0, cold.stderr)
            artifacts = list(Path(directory).glob("*/*.bfa"))
            self.assertGreater(len(artifacts), 0)
            blocked = artifacts[0]
            blocked.unlink()
            blocked.mkdir()
            result = self.launch(loader, *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, cold.stdout)
            self.assertIn("1 compiled, 1 write failures", result.stderr)
            self.assertEqual(sorted(blocked.parent.iterdir()), sorted(artifacts))

    def test_masked_wake(self):
        # Encode R0 = 0 in the place of R0 = 1, keeping the PLL wake disabled.
        masked = CODE[:8] + bytes.fromhex("00 60") + CODE[10:]
        proc = self.launch(loader_fixture(masked), "--trace")
        self.assertEqual(proc.returncode, 1)
        self.assertNotIn("WAKE PLL", proc.stdout)
        self.assertIn("Waiting for a board wakeup at 0xffa0801a", proc.stderr)

    def test_store_changes_instruction_in_current_block(self):
        loader = block(0x200, CACHE_FALLTHROUGH) + block(ENTRY, CACHE_ENTRY, 0x8000)
        for trace in ((), ("--trace",)):
            with self.subTest(trace=bool(trace)):
                proc = self.launch(loader, "--stop-at", "0x21c", *trace)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.splitlines()[-1], "Reached 0x0000021c")

    def test_gpio_flag_aliases_and_chip_id(self):
        checkpoint = f"{ENTRY + len(GPIO_CODE) - 2:#010x}"
        proc = self.launch(loader_fixture(GPIO_CODE), "--stop-at", checkpoint, "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "W 2 ffc00700 3c",
            "W 2 ffc00704 c",
            "W 2 ffc00708 5",
            "W 2 ffc0070c 15",
            "R 2 ffc00700 20",
            "W 2 ffc00718 40",
            "R 2 ffc00710 40",
            "R 2 ffc00720 0",
            "W 2 ffc00740 c3e0",
            "R 2 ffc00740 c3e0",
            "W 4 ffc00014 c3e0",
            "R 4 ffc00014 27a50cb",
            f"Reached {checkpoint}",
        ])

    def test_timed_panel_contacts_follow_the_scan_rows(self):
        image = loader_fixture(PANEL_CONTACT_CODE)
        checkpoint = f"{ENTRY + len(PANEL_CONTACT_CODE) - 2:#010x}"
        with TemporaryDirectory() as directory:
            schedule = Path(directory) / "panel contacts.txt"
            schedule.write_text("0 0 1 1\n0 2 7 1\n100 2 7 0\n")
            proc = self.launch(image, "--panel-in", str(schedule), "--stop-at", checkpoint, "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "W 1 2030a000 2",
            "R 1 2030c000 ff",
            "W 1 2030a000 14",
            "R 1 2030c000 7d",
            "W 1 2030a000 10",
            "R 1 2030c000 7f",
            "R 1 2030c000 ff",
            "W 1 2030a000 4",
            "R 1 2030c000 fd",
            f"Reached {checkpoint}",
        ])

    def test_panel_input_rejects_bad_coordinates_states_and_order(self):
        image = loader_fixture(PANEL_CONTACT_CODE)
        with TemporaryDirectory() as directory:
            schedule = Path(directory) / "panel contacts.txt"
            for contents in ("0 6 0 1\n", "0 0 8 1\n", "0 0 0 2\n", "5 0 0 1\n3 0 0 0\n"):
                with self.subTest(contents=contents):
                    schedule.write_text(contents)
                    proc = self.launch(image, "--panel-in", str(schedule), "--stop-cycle", "0")
                    self.assertNotEqual(proc.returncode, 0)
                    self.assertIn("Invalid panel input", proc.stderr)

    def test_timer_mask_and_uart_divisor_aliases(self):
        checkpoint = f"{ENTRY + len(TIMER_UART_CODE) - 2:#010x}"
        proc = self.launch(loader_fixture(TIMER_UART_CODE), "--stop-at", checkpoint, "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "W 2 ffc00404 3",
            "W 2 ffc0040c 83",
            "R 2 ffc00400 1",
            "W 2 ffc00404 1",
            "W 2 ffc00400 a",
            "R 2 ffc00404 1",
            "W 2 ffc0040c 3",
            "R 2 ffc00404 3",
            "W 2 ffc00640 5",
            "W 2 ffc00640 0",
            "R 4 ffc00640 5",
            "W 4 ffc00644 4",
            "R 2 ffc00644 1",
            f"Reached {checkpoint}",
        ])

    def test_system_interrupt_reset_values_and_read_only_status(self):
        checkpoint = f"{ENTRY + len(SIC_CODE) - 2:#010x}"
        proc = self.launch(loader_fixture(SIC_CODE), "--stop-at", checkpoint, "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "R 4 ffc0010c 0",
            "R 4 ffc00110 10000000",
            "R 4 ffc00114 33322221",
            "R 4 ffc00118 66655444",
            "R 4 ffc00120 0",
            "R 4 ffc00124 ffffffff",
            "W 4 ffc00120 1",
            "R 4 ffc00120 0",
            "W 4 ffc00114 76548230",
            "R 4 ffc00114 76548230",
            f"Reached {checkpoint}",
        ])

    def test_midi_out_exports_serial_frame_completions(self):
        loader = loader_fixture(MIDI_OUT_CODE)
        with TemporaryDirectory() as directory:
            output = Path(directory) / "midi out.txt"
            deadline = ("--stop-cycle", "4000")
            args = (*deadline, "--midi-out", str(output))
            proc = self.launch(loader, *args)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("MIDI-TX", proc.stdout)
            received = output.read_text()
            records = [tuple(map(int, row.split())) for row in received.splitlines()]
            self.assertEqual([value for _, value in records], [0xfa, 0xf8])
            # Reset clock divider is 5, UART divisor is 1, and 8N1 uses ten bits.
            self.assertEqual(records[1][0] - records[0][0], 5 * 16 * 10)

            traced = self.launch(loader, *deadline, "--trace")
            self.assertEqual(traced.returncode, 0, traced.stderr)
            self.assertEqual([row for row in traced.stdout.splitlines() if row.startswith("MIDI-TX ")],
                             [f"MIDI-TX {cycle} {value:02x}" for cycle, value in records])

            refused = self.launch(loader, *args)
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("Cannot create MIDI output", refused.stderr)
            self.assertEqual(output.read_text(), received)

    def test_independent_sport_registers(self):
        checkpoint = f"{ENTRY + len(SPORT_CODE) - 2:#010x}"
        proc = self.launch(loader_fixture(SPORT_CODE), "--stop-at", checkpoint, "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "W 2 ffc00808 17",
            "W 2 ffc00908 29",
            "R 2 ffc00808 17",
            "R 2 ffc00908 29",
            "W 2 ffc00824 1f",
            "R 2 ffc00824 1f",
            "R 2 ffc00924 0",
            f"Reached {checkpoint}",
        ])

    def test_sport_transmit_fifo_and_clock(self):
        checkpoint = f"{ENTRY + len(SPORT_TRANSMIT_CODE) - 2:#010x}"
        proc = self.launch(loader_fixture(SPORT_TRANSMIT_CODE), "--trace")
        self.assertEqual(proc.returncode, 1)
        self.assertIn(f"Stopped at {checkpoint} with unmapped memory", proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "R 2 ffc00830 40",
            "W 2 ffc00804 f",
            *["W 2 ffc00810 f"] * 8,
            "R 2 ffc00830 48",
            "W 2 ffc00810 f",
            "R 2 ffc00830 68",
            "R 2 ffc00930 40",
            "W 2 ffc00904 1f",
            *["W 4 ffc00910 abcd001f"] * 4,
            "R 2 ffc00930 48",
            "W 4 ffc00910 abcd001f",
            "R 2 ffc00930 68",
            "W 2 ffc00930 20",
            "R 2 ffc00930 48",
            "W 2 ffc00900 3",
            "R 2 ffc00930 0",
            "R 2 ffc00930 50",
            "W 2 ffc00930 10",
            "R 2 ffc00930 40",
        ])

    def test_l1_store_changes_dormant_sdram_function(self):
        # From L1, call a function that sets R0 to 1. Rewrite its immediate
        # to 2 while L1 is active and branch past an illegal opcode only if
        # the second call sees the replacement. Exercise both sides of the
        # watched prefix and a block whose second instruction lies outside.
        for address in (0x200, 0x1fffc, 0x1fffe, 0x20000):
            target = bytes.fromhex("00 00 08 60 10 00")  # NOP; R0 = 1; RTS
            store = address + 2
            entry = struct.pack("<8H", 0xe10a, address & 0xffff, 0xe14a, address >> 16,
                                0xe108, store & 0xffff, 0xe148, store >> 16)
            entry += bytes.fromhex("81 e1 10 60 62 00 40 8a 62 00 10 0c 03 18 ff ff ff ff 00 00")
            image = block(address, target) + block(ENTRY, entry, 0x8000)
            checkpoint = f"{ENTRY + len(entry) - 2:#010x}"
            for trace in ((), ("--trace",)):
                with self.subTest(address=address, trace=bool(trace)):
                    proc = self.launch(image, "--stop-at", checkpoint, *trace)
                    self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
                    self.assertEqual(proc.stdout.splitlines()[-1], f"Reached {checkpoint}")

    def test_reentering_changed_sdram_code_uses_current_bytes(self):
        image = block(0x200, CACHE_CODE) + block(ENTRY, CACHE_ENTRY, 0x8000)
        proc = self.launch(image, "--stop-at", "0x226", "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "W 4 100 1",
            "W 2 218 6010",
            "W 4 104 2",
            "Reached 0x00000226",
        ])

    def test_audio_dma_reorders_words_and_rearms_without_a_gap(self):
        buffers = {
            0x1000: [0x81000000 + index for index in range(16)],
            0x1100: [0x82000000 + index for index in range(16)],
        }
        image = b"".join(block(address, struct.pack("<16I", *values))
                         for address, values in buffers.items()) + loader_fixture(AUDIO_DMA_CODE)
        checkpoint = f"{ENTRY + len(AUDIO_DMA_CODE) - 2:#010x}"
        result = self.launch(image, "--stop-at", checkpoint, "--trace")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        order = [0, 4, 8, 12, 1, 5, 9, 13, 2, 6, 10, 14, 3, 7, 11, 15]
        reads = [line for line in lines if line.startswith("D 4 ")]
        self.assertEqual(reads, [
            f"D 4 {address + 4 * index:x} {values[index]:x}"
            for address, values in buffers.items() for index in order
        ])
        slots = [tuple(map(int, line.split()[1:])) for line in lines if line.startswith("TX0 ")]
        transmitted = [word for _, primary, secondary in slots for word in (primary, secondary)]
        self.assertEqual(transmitted, [values[index] for values in buffers.values() for index in order])
        self.assertEqual([b[0] - a[0] for a, b in zip(slots[:-1], slots[1:], strict=True)], [192] * 15)
        self.assertEqual(lines.count("R 2 ffc00ca8 9"), 2)
        self.assertEqual(lines.count("R 4 ffc00120 400"), 2)
        self.assertEqual(lines.count("W 2 ffc00ca8 1"), 2)
        self.assertIn("R 2 ffc00ca8 0", lines)
        self.assertIn("R 4 ffc00120 0", lines)

        cutoff = slots[5][0]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sport capture.txt"
            captured = self.launch(image, "--stop-cycle", str(cutoff), "--sport-out", str(path))
            self.assertEqual(captured.returncode, 0, captured.stderr)
            self.assertRegex(captured.stdout, r"^Reached cycle \d+ at 0x[0-9a-f]{8}\n$")
            actual_cycle = int(captured.stdout.split()[2])
            self.assertGreaterEqual(actual_cycle, cutoff)
            self.assertLess(actual_cycle, slots[6][0])
            expected = [line for line in lines if line.startswith("TX0 ")][:6]
            self.assertEqual(path.read_text().splitlines(), expected)

            collision = self.launch(image, "--stop-cycle", "0", "--sport-out", str(path))
            self.assertNotEqual(collision.returncode, 0)
            self.assertIn("Cannot create SPORT0 output", collision.stderr)
            self.assertEqual(path.read_text().splitlines(), expected)

    def test_polled_spi_word_completion(self):
        checkpoint = f"{ENTRY + len(SPI_CODE) - 2:#010x}"
        proc = self.launch(loader_fixture(SPI_CODE), "--stop-at", checkpoint, "--trace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "W 2 ffc00004 3",
            "R 2 ffc00508 1",
            "W 2 ffc00514 2",
            "W 2 ffc00500 5000",
            "W 2 ffc0050c 2a",
            "R 2 ffc00508 9",
            "R 2 ffc00510 0",
            "R 2 ffc00508 0",
            "R 2 ffc00508 0",
            "R 2 ffc00508 21",
            "R 2 ffc00518 0",
            "R 2 ffc00508 21",
            "W 2 ffc00500 0",
            "R 2 ffc00510 0",
            "R 2 ffc00508 1",
            "W 2 ffc00500 5101",
            "W 2 ffc0050c 2b",
            "W 2 ffc0050c 2c",
            "R 2 ffc00508 8",
            "R 2 ffc00508 31",
            "W 2 ffc00508 10",
            "R 2 ffc00508 21",
            "R 2 ffc00510 0",
            "R 2 ffc00508 1",
            f"Reached {checkpoint}",
        ])

    def test_serial_flash_snapshot_and_restart(self):
        flash_size = 1 << 20
        address = 0x03A517
        program = loader_fixture(FLASH_PROGRAM_CODE)
        busy = f"{ENTRY + len(FLASH_PROGRAM_CODE) - 2:#010x}"
        read = loader_fixture(FLASH_READ_CODE)
        read_stop = f"{ENTRY + len(FLASH_READ_CODE) - 2:#010x}"
        with TemporaryDirectory() as directory:
            root = Path(directory)
            early = root / "early flash.bin"
            checkpoint = self.launch(program, "--stop-at", busy, "--flash-out", str(early))
            self.assertEqual(checkpoint.returncode, 0, checkpoint.stderr)
            erased = b"\xff" * flash_size
            self.assertEqual(early.read_bytes(), erased)
            seed = bytearray(erased)
            seed[address + 1] = 0x24
            early.write_bytes(seed)
            saved = root / "written flash.bin"
            completion = self.launch(program, "--stop-cycle", "400000",
                                     "--flash-in", str(early), "--flash-out", str(saved))
            self.assertEqual(completion.returncode, 0, completion.stderr)
            expected = bytearray(seed)
            expected[address] = 0x5A
            self.assertEqual(saved.read_bytes(), expected)
            self.assertEqual(early.read_bytes(), seed)

            restarted = self.launch(read, "--flash-in", str(saved), "--stop-at", read_stop, "--trace")
            self.assertEqual(restarted.returncode, 0, restarted.stderr)
            self.assertIn("R 2 ffc00510 5a", restarted.stdout.splitlines())
            collision = self.launch(read, "--stop-cycle", "0", "--flash-out", str(saved))
            self.assertNotEqual(collision.returncode, 0)
            self.assertIn("Cannot create serial flash image", collision.stderr)
            self.assertEqual(saved.read_bytes(), expected)

            invalid = self.launch(read, "--flash-in", str(root / "short flash.bin"))
            self.assertIn("Cannot open serial flash image", invalid.stderr)
            short = root / "short flash.bin"
            short.write_bytes(b"\xff")
            invalid = self.launch(read, "--flash-in", str(short))
            self.assertNotEqual(invalid.returncode, 0)
            self.assertIn("The serial flash image must be exactly 1 MiB", invalid.stderr)

            uncommitted = root / "faulted flash.bin"
            fault = self.launch(loader_fixture(CODE), "--flash-out", str(uncommitted))
            self.assertNotEqual(fault.returncode, 0)
            self.assertFalse(uncommitted.exists())

    def test_memory_dma_copies_banked_rom_and_delivers_interrupt(self):
        source = struct.pack("<IHHIHH", 0x20000100, 0x4405, 2, 0x20000110, 0x0005, 2)
        destination = struct.pack("<IHHIHH", 0x2000, 0x4407, 1, 0x2008, 0x0087, 3)
        loader = block(0x1000, source) + block(0x1100, destination) + loader_fixture(MEMORY_DMA_CODE)
        checkpoint = f"{ENTRY + len(MEMORY_DMA_CODE) - 2:#010x}"
        with TemporaryDirectory() as directory:
            image = Path(directory) / "MDMA sound bank.rom"
            with image.open("wb") as stream:
                stream.truncate(32 << 20)
                stream.seek((1 << 20) + 0x100)
                stream.write(struct.pack("<2H", 0xa001, 0xa002))
                stream.seek((1 << 20) + 0x110)
                stream.write(struct.pack("<2H", 0xb001, 0xb002))
            result = self.launch(loader, "--sound-rom", str(image), "--stop-at", checkpoint, "--trace")
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines.count("R 4 ffc00120 200000"), 1)
        self.assertEqual(lines.count("R 2 ffc00e28 1"), 1)
        self.assertEqual(lines.count("W 2 ffc00e28 1"), 1)
        self.assertEqual(lines[-8:-2], [
            "R 2 2000 a001", "R 2 2002 0", "R 2 2008 a002",
            "R 2 200a b001", "R 2 200c b002", "R 2 ffc00e28 0",
        ])

    def test_memory_dma_replaces_the_next_prepared_instruction(self):
        # Replace the immediate in P0.L = 0x2000 after the MDMA wait loop.
        load_sequence = bytes.fromhex("24 00 08 e1 00 20 48 e1 00 00 00 95")
        at = MEMORY_DMA_CODE.index(load_sequence)
        immediate_address = ENTRY + at + 4
        checkpoint = f"{ENTRY + at + len(load_sequence):#010x}"
        source = struct.pack("<IHH", 0x2200, 0x0005, 1)
        destination = struct.pack("<IHH", immediate_address, 0x0007, 1)
        loader = (
            block(0x1000, source) + block(0x1100, destination)
            + block(0x2200, struct.pack("<H", 0x2100))
            + block(0x2100, struct.pack("<H", 0xbeef)) + loader_fixture(MEMORY_DMA_CODE)
        )
        with TemporaryDirectory() as directory:
            image = Path(directory) / "MDMA instruction fixture.rom"
            with image.open("wb") as stream:
                stream.truncate(32 << 20)
            result = self.launch(loader, "--sound-rom", str(image), "--stop-at", checkpoint, "--trace")
        self.assertEqual(result.returncode, 0, result.stderr)
        reads_and_stop = [line for line in result.stdout.splitlines()
                          if line.startswith(("R 2 2", "Reached "))]
        self.assertEqual(reads_and_stop, ["R 2 2100 beef", f"Reached {checkpoint}"])

    def test_memory_dma_invalidates_an_already_executed_entry(self):
        source = struct.pack("<IHH", 0x2200, 0x0005, 1)
        stop = f"{ENTRY + len(CACHED_L1_DMA_CODE) - 2:#010x}"
        for callee in (0xffa09000, 0x9000):
            with self.subTest(callee=callee):
                # Relocate the high half of P5 to call the same code in L1 or SDRAM.
                code = CACHED_L1_DMA_CODE.replace(bytes.fromhex("4d e1 a0 ff"),
                                                  struct.pack("<HH", 0xe14d, callee >> 16))
                destination = struct.pack("<IHH", callee, 0x0007, 1)
                loader = (block(0x1000, source) + block(0x1100, destination)
                          + block(0x2200, bytes.fromhex("10 60"))  # R0 = 2
                          + block(callee, bytes.fromhex("08 60 10 00"))
                          + loader_fixture(code))
                result = self.launch(loader, "--stop-at", stop, "--trace")
                self.assertEqual(result.returncode, 0, result.stderr)
                writes = [line for line in result.stdout.splitlines() if line.startswith("W 2 230")]
                self.assertEqual(writes, ["W 2 2300 1", "W 2 2302 2"])

    def test_exact_diagnostic_pc(self):
        proc = self.launch(loader_fixture(CODE))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Stopped at 0xffa08026 with unsupported instruction encoding (bytes ff ff", proc.stderr)

    def test_banked_sound_rom_and_cfi(self):
        bank_size = 1 << 20
        with TemporaryDirectory() as directory:
            image = Path(directory) / "test sound bank.rom"
            with image.open("wb") as stream:
                for position, data in (
                    (0, "12 34 56 78"),
                    (0x20, "b2 a1"),
                    (bank_size - 4, "ef be ad de"),
                    (bank_size, "ef cd ab 89"),
                    (31 * bank_size, "fe ed fa ce"),
                    (32 * bank_size - 4, "13 37 aa 01"),
                ):
                    stream.seek(position)
                    stream.write(bytes.fromhex(data))
            proc = self.launch(loader_fixture(SOUND_ROM_CODE), "--sound-rom", str(image), "--trace")

        invalid_write = f"{ENTRY + len(SOUND_ROM_CODE) - 2:#010x}"
        self.assertEqual(proc.returncode, 1)
        self.assertIn(f"Stopped at {invalid_write} with unmapped memory", proc.stderr)
        self.assertEqual(proc.stdout.splitlines(), [
            "R 4 20000000 78563412",
            "R 1 20000003 78",
            "R 4 200ffffc deadbeef",
            "W 2 20000000 f0",
            "W 2 200000aa 98",
            "R 2 20000020 51",
            "R 2 20000022 52",
            "R 2 20000024 59",
            "R 2 2000004e 19",
            "W 2 20000000 f0",
            "R 2 20000020 a1b2",
            "W 2 20100000 100",
            "R 4 20000000 89abcdef",
            "W 2 20100000 1f00",
            "R 4 20000000 cefaedfe",
            "R 4 200ffffc 1aa3713",
            "W 2 20100000 0",
            "R 4 20000000 78563412",
        ])

    def test_sound_rom_size_is_exact(self):
        with TemporaryDirectory() as directory:
            image = Path(directory) / "wrong size.rom"
            for invalid_size in (0, (32 << 20) - 1, (32 << 20) + 1):
                with self.subTest(size=invalid_size):
                    with image.open("wb") as stream:
                        stream.truncate(invalid_size)
                    proc = self.launch(loader_fixture(CODE), "--sound-rom", str(image))
                    self.assertEqual(proc.returncode, 1)
                    self.assertIn("The sound ROM must be exactly 32 MiB", proc.stderr)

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
