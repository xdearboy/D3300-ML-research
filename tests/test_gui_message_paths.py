"""Read-only Thumb anchors for two conditional CGUICTask paths, C 1.02."""

import hashlib
import os
from pathlib import Path
import struct
import unittest


BASE = 0x90020000
SHA256 = "c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"
PRIMARY = 0x9154ADC8
SECONDARY = 0x9154AE7C


class GuiMessagePaths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.environ.get("D3300_FIRMWARE")
        if not path:
            raise unittest.SkipTest("Set D3300_FIRMWARE to decoded b860_102.bin")
        cls.rom = Path(path).read_bytes()
        if hashlib.sha256(cls.rom).hexdigest() != SHA256:
            raise AssertionError("Unexpected D3300 B image SHA-256")

    def word(self, address):
        return struct.unpack_from("<I", self.rom, address - BASE)[0]

    def anchor(self, address, encoding):
        expected = bytes.fromhex(encoding)
        start = address - BASE
        self.assertEqual(self.rom[start:start + len(expected)], expected, hex(address))

    def literal(self, address, register):
        insn, = struct.unpack_from("<H", self.rom, address - BASE)
        self.assertEqual(insn >> 8, 0x48 | register)  # LDR Rt, [PC, #imm8*4]
        return self.word(((address + 4) & ~3) + 4 * (insn & 255))

    def branch(self, address):
        insn, = struct.unpack_from("<H", self.rom, address - BASE)
        self.assertEqual(insn & 0xF800, 0xE000)
        return address + 4 + 2 * ((insn & 0x3FF) - (insn & 0x400))

    def test_two_distinct_screen_fields(self):
        self.assertEqual(self.word(0x9151D874 + 0x1EC), 0x90256443)
        self.anchor(0x90256446, "806a 0e46 4ff07044 30b1 0168 0023 0122 0c6c 3146 a047")
        self.anchor(0x9025645E, "3146 2846 fff7e0ff")  # BL 0x90256426
        self.anchor(0x9025642C, "c06a 30b1 0168 0023 1a46 cc6c 1946 a047")
        self.anchor(0x90255FB0, "a062 28b1 2046 fff798fe")
        self.anchor(0x90255D3C, "0128 04d0 0398 0128 14d0 ec62 81e0 0094 0227")
        self.anchor(0x90255D70, "0327")
        self.anchor(0x90255E44, "c269 3946 4046 9047 e862")
        # Entry getter indices 0/1 and 2/3 select different array elements.
        self.anchor(0x9003EE1C, "dfe801f0 030305050f00 5830 01e0 00f5e360")
        self.assertEqual(self.literal(0x9003E714, 1), 0x900EEA05)
        self.anchor(0x9003E716, "0323 0830 4ff4d862")

    def test_senders(self):
        self.assertEqual(self.word(PRIMARY + 0x40), 0x900EEF19)
        self.anchor(0x900EEF1E, "007b 0e46 1546 9846 50b1 0228 08d0")
        self.anchor(0x900EEF50, "d4f82c06 4ff00109 08b1 012d 2bd0")
        self.assertEqual(self.literal(0x900EEF82, 2) - 0x10, 0x63406)
        self.anchor(0x900EEF84, "0098 103a 694b 211d 0260 00f11002 4560 c0e90253 a2e84201")
        self.anchor(0x900EEF9C, "a069 0168 4a68 0099 9047")
        self.assertEqual(self.word(PRIMARY + 0x4C), 0x900EF14D)
        self.anchor(0x900EF152, "007b b3b0 0f46 1146 1d46 a8b3 0228 34d0")
        self.anchor(0x900EF1A8, "d4f81806 4ff0010a 4ff07049 60b1 c4f81ca6 c4f82076")
        self.anchor(0x900EF1F4, "d4f85c06 06f13c01")
        self.anchor(0x900EF234, "3198 6af0f1ff")  # BL 0x9015A21C
        self.anchor(0x9015A21C, "00f12802 10b5 406b 1cca c1e90240 c1e90023")
        self.anchor(0x900EF256, "3765 3067")  # P+0x50 from saved R1
        self.assertEqual(self.literal(0x900EF272, 6), 0x63404)
        self.anchor(0x900EF274, "231d d14f 01f11000 c1e90068 c1e90287 c0e90035")
        self.anchor(0x900EF288, "a069 0168 4a68 3099 9047")

    def test_task_dispatch(self):
        self.assertEqual(self.word(0x9154AD48 + 0x10), 0x900EE2FD)
        self.anchor(0x900EE300, "0e46 0968")
        self.anchor(0x900EE30E, "06f11005 881a 9142 6bd0 0ddc")
        self.anchor(0x900EE31C, "0844 1028 32d2 dfe800f0")
        table = 0x900EE326
        for code, target in [(0x63406, 0x900EE4D8), (0x63404, 0x900EE50E)]:
            self.assertLess(code, self.literal(0x900EE306, 2))
            index = (code + self.literal(0x900EE31A, 0)) & 0xFFFFFFFF
            self.assertEqual(index, code & 15)
            self.assertEqual(table + 2 * self.rom[table - BASE + index], target)
        self.assertEqual(self.word(SECONDARY), 0x90352D7B)
        self.anchor(0x90352D7A, "c068 7047")  # secondary+0xC = view+0x10
        self.anchor(0x900EE4DC, "2868 0168 0968 8847 30bb 2868 d5e90112 0368 db69")
        self.assertEqual(self.branch(0x900EE4F0), 0x900EE532)
        self.anchor(0x900EE532, "9847")
        self.assertEqual(self.branch(0x900EE50E), 0x900EE544)
        self.anchor(0x900EE548, "2868 0168 0968 8847 40b9 6868 0168 0968 8847")
        self.anchor(0x900EE55A, "0146 2868 0268 926a 9047")

    def test_adjustors_and_gates(self):
        for slot, stub, body in [(0x1C, 0x900EFD6C, 0x900EFD4E),
                                 (0x28, 0x900EFE78, 0x900EFE0C)]:
            self.assertEqual(self.word(SECONDARY + slot), stub | 1)
            self.anchor(stub, "001f")
            self.assertEqual(self.branch(stub + 2), body)
        self.anchor(0x900EFD54, "d0f81046 34b9 d0f81446 1cb9 1430 40f06cfd")
        self.anchor(0x900EFE10, "d0f81026 4ff07041 5abb d0f81426 42bb")
        self.anchor(0x900EFE20, "216d 00f11405 19b9 616c b9b1 a16c a9b1")
        self.anchor(0x900EFE30, "00f12c01 4ec9 8de84e00 04f13c02 9df80410 d0f80406 236d 3af0b5fc")
        self.anchor(0x900EFE4C, "94f84c00 6946 8df80c00 2846 3ff0befd")

    def test_draw_record_layout(self):
        # 19 words per index. STRD writes +78/+7C, STM writes +6C/+70/+74.
        self.anchor(0x9012A7B6, "f0b5 01eb4105 92e8d000 05eb0115 d268 4ff07041"
                               " 00eb8500 c0e91e72 6c30 58c0 0846 f0bd")
        # Peer uses a stack argument at +6C and a separate byte at +84.
        self.anchor(0x9012A756, "ddf830c0 92e8c200 05eb8000 d268 00f1700e c267")
        self.anchor(0x9012A76C, "aee8c200 2146 80f88430 2346 c0f86cc0")
        self.anchor(0x9012A7A4, "fff7abfb 0120 c5f8d401")


if __name__ == "__main__":
    unittest.main()
