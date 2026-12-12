"""SHA-gated static checks for the B-side InfoDisp receiver path."""
import hashlib
import os
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import d3300_info_bindings as info
from d3300_menu_factory import bl

EXPECTED_SHA256 = "c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"
BASE = 0x90020000


def load_firmware() -> bytes:
    path = os.environ.get("D3300_FIRMWARE")
    if not path:
        raise unittest.SkipTest("set D3300_FIRMWARE to decoded b860_102.bin")
    data = Path(path).read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise AssertionError(f"D3300_FIRMWARE SHA mismatch: {digest}")
    return data


def at(data: bytes, address: int, size: int) -> bytes:
    offset = address - BASE
    if offset < 0 or offset + size > len(data):
        raise AssertionError(f"address out of image: {address:#x}")
    return data[offset:offset + size]


class TestBStatusTransport(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = load_firmware()

    def test_receiver_rtti_and_vtable_slot(self) -> None:
        # RTTI type descriptor at 0x91500EB4 -> name pointer at +4.
        self.assertEqual(struct.unpack("<I", at(self.data, 0x91500EB8, 4))[0], 0x91508E97)
        self.assertEqual(at(self.data, 0x91508E97, len(b"12CINFOManager\0")), b"12CINFOManager\0")
        # The vtable's preceding word points at this RTTI descriptor;
        # slot +0x0C is Thumb method 0x90166253.
        self.assertEqual(struct.unpack("<I", at(self.data, 0x91516DB0, 4))[0], 0x91500EB4)
        self.assertEqual(struct.unpack("<I", at(self.data, 0x91516DC0, 4))[0], 0x90166253)

    def test_registration_matches_static_object(self):
        for pc, target in [(0x90166D16, 0x90166BFC), (0x900FD4CC, 0x90274A7E),
                           (0x900FD4DA, 0x9013B91C), (0x9013BDFA, 0x9019CC64)]:
            self.assertEqual(bl(self.data, pc), target)
        self.assertEqual(at(self.data, 0x90166D12, 4), bytes.fromhex("0948 10b5"))
        self.assertEqual(info.word(self.data, 0x90166D38), 0x103C92DC)
        self.assertEqual(at(self.data, 0x90166BFC, 12), bytes.fromhex("4a49 10b5 01f1b402 e0e80212"))
        self.assertEqual(info.word(self.data, 0x90166D28), 0x91516DB4)
        self.assertEqual(at(self.data, 0x9013BDF8, 2), bytes.fromhex("3648"))
        self.assertEqual(info.word(self.data, 0x9013BED4), 0x10492714)
        rows = info.bindings(self.data)
        self.assertEqual(len(rows), 24)
        self.assertIn((0x9013B998, 0x10492714, 0x2C0, 0x104929D4, 0x103C92DC), rows)

    def test_all_stores_with_capstone(self):
        try:
            from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
        except ImportError:
            self.skipTest("Optional Capstone cross-check")
        cpu = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        cpu.detail = True
        start = 0x9013B91C
        actual = []
        for i in cpu.disasm(at(self.data, start, 0x8E), start):
            op = i.mnemonic.split(".")[0]
            if op == "ldr":
                base = info.word(self.data, ((i.address + 4) & ~3) + i.operands[1].mem.disp)
            elif op in ("add", "adds", "sub", "subs"):
                base += i.operands[-1].imm * (-1 if op.startswith("sub") else 1)
            elif op == "str":
                self.assertTrue(i.op_str.startswith("r1, [r0"))
                actual.append((i.address, base, i.operands[1].mem.disp))
            else:
                self.assertEqual((op, i.address), ("bx", 0x9013B9A8))
        self.assertEqual(actual, list(info.stores(self.data)))

    def test_updated_group_is_passed_to_rtti_receiver(self) -> None:
        # R0 is advanced to +2BC. Post-call STRs clear +2C0 and +2C4.
        self.assertEqual(at(self.data, 0x902AFFCC, 6), bytes.fromhex("0249 0160 7047"))
        self.assertEqual(info.word(self.data, 0x902AFFD8), 0x9152826C)
        self.assertEqual(info.word(self.data, 0x9152826C), 0x903513AD)
        self.assertEqual(
            at(self.data, 0x9019CC64, 0x2E),
            bytes.fromhex("10b532222d2116f10dfa0024be49c0f8b042c0f8b442c0f8b842016000f52f7013f1a2f944608460a0f52f7010bd"),
        )
        self.assertEqual(at(self.data, 0x9019DE44, 12), bytes.fromhex("01a9 4e48 4ff49e72 d6f05cee"))
        self.assertEqual(info.word(self.data, 0x9019DF80), 0x104B9044)
        # Update loads [this+0x2C0], resolves vtable slot +0x0C,
        # forms this+0x2BC, then makes the indirect call.
        self.assertEqual(at(self.data, 0x9019DE50, 14), bytes.fromhex("daf8c0020168ca680af52f719047"))
        self.assertEqual(at(self.data, 0x90166252, 26), bytes.fromhex(
            "2de9f041 0f46 0646 4ff07044 fff748ff 524d a042 01d0 2846 62e7"))
        # CINFOManager method passes its group argument to 0x90169A28.
        self.assertEqual(at(self.data, 0x90166270, 6), bytes.fromhex("394603f0d9fb"))

    def test_property_dispatch_reads_descriptor_entries(self) -> None:
        # Group method #0 returns the 79-entry descriptor table.
        self.assertEqual(at(self.data, 0x903513AC, 10), bytes.fromhex("4f20 0860 0148 1060 7047"))
        self.assertEqual(at(self.data, 0x90169A62, 14), bytes.fromhex("b842 0546 03d1 641c 0198 8442 ebd3"))
        self.assertEqual(struct.unpack("<I", at(self.data, 0x903513B8, 4))[0], 0x914ED324)
        # CINFOManager loops over the count, loads property ID and RAM value
        # pointer from each 12-byte entry, and calls the property dispatcher.
        self.assertEqual(at(self.data, 0x90169A48, 22), bytes.fromhex("029904eb44000096012301eb800251f8201040469268"))
        self.assertEqual(at(self.data, 0x90169A5A, 8), bytes.fromhex("40469268fff785fe"))

    def test_subscriber_targets_remain_runtime_data(self) -> None:
        # The dispatcher derives its registry base from this RAM literal.
        self.assertEqual(struct.unpack("<I", at(self.data, 0x90169B24, 4))[0], 0x10138B84)
        # It then subtracts 0x70 before indexing runtime 8-byte entries.
        self.assertEqual(at(self.data, 0x901697BC, 16), bytes.fromhex("dff864e3dff85c93aef1700e5ef831c0"))
        self.assertEqual(0x10138B84 - 0x70, 0x10138B14)


if __name__ == "__main__":
    unittest.main()
