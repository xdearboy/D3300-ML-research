"""Static checks of selected TMP19A44 serial-access sites in D3300 A."""
import hashlib
import os
from pathlib import Path
import struct
import unittest


BASE = 0xBFC00000
SHA256 = "686b727ecc0ec7296772f3cdb0cee48086c60836ea2073e9f6e17e755c36c807"
REG16 = (16, 17, 2, 3, 4, 5, 6, 7)


def imm16(prefix, op):
    if prefix & 0xF800 != 0xF000:
        raise ValueError("not a TX EXTEND prefix")
    return ((prefix & 31) << 11) | (prefix & 0x7E0) | (op & 31)


def signed16(x):
    return (x ^ 0x8000) - 0x8000


def compact_access(raw):
    """Decode only adjacent TX LUI + EXTENDed LBU/SB on the same base."""
    u, v, x, y = struct.unpack(">4H", raw)
    if v & 0xF8E0 != 0x48E0 or (v ^ y) & 0x0700:
        raise ValueError("not TX LUI or different base register")
    kind = {0xA000: "read8", 0xC000: "write8"}.get(y & 0xF800)
    if kind is None:
        raise ValueError("not LBU/SB")
    address = ((imm16(u, v) << 16) + signed16(imm16(x, y))) & 0xFFFFFFFF
    return kind, address, REG16[(y >> 5) & 7]


class CompactDecodeControls(unittest.TestCase):
    def test_signed_offset(self):
        # Synthetic LUI v1,0x1234; SB v0,-1(v1).
        self.assertEqual(compact_access(bytes.fromhex("f222 4bf4 f7ff c35f")),
                         ("write8", 0x1233FFFF, 2))

    def test_different_base_and_missing_extend(self):
        for raw in ("f222 4bf4 f7ff c25f", "f222 4bf4 6500 c35f"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                compact_access(bytes.fromhex(raw))


class StockSerialEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = os.environ.get("D3300_A_FIRMWARE")
        if not path:
            raise unittest.SkipTest("Set D3300_A_FIRMWARE to decoded a860_010101.bin")
        cls.image = Path(path).read_bytes()
        if hashlib.sha256(cls.image).hexdigest() != SHA256:
            raise AssertionError("Unexpected decoded D3300 C 1.02 A image")

    def get(self, address, size):
        return self.image[address - BASE:address - BASE + size]

    def words(self, address, n):
        return struct.unpack(f">{n}I", self.get(address, 4 * n))

    def access32(self, site):
        lui, op = self.words(site - 4, 2)
        self.assertEqual(lui >> 21, 0x1E0)  # LUI with rs=0
        self.assertEqual((lui >> 16) & 31, (op >> 21) & 31)
        address = ((lui & 0xFFFF) << 16) + signed16(op & 0xFFFF)
        return op >> 26, address

    def test_sc0_read_write_and_mode(self):
        for read in (0xBFC05508, 0xBFC0B70C):
            self.assertEqual(self.access32(read), (0x23, 0xFF004C04))  # LW
            self.assertEqual(self.words(read + (8 if read == 0xBFC05508 else 4), 1)[0] >> 26,
                             0x28)  # SB to output
        for write in (0xBFC056E4, 0xBFC0B918):
            self.assertEqual(self.words(write - 8, 1)[0] >> 26, 0x24)  # LBU from input
            self.assertEqual(self.access32(write), (0x2B, 0xFF004C04))  # SW
        for mode in (0xBFC05330, 0xBFC0B2D8):
            self.assertEqual(self.access32(mode), (0x2B, 0xFF004C0C))
            immediate, lui, store = self.words(mode - 8, 3)
            self.assertEqual(immediate >> 21, 0x1A0)  # ORI from zero
            self.assertEqual((immediate >> 16) & 31, (store >> 16) & 31)
            self.assertEqual(immediate & 0xFFFF, 9)

    def test_hsc0_read_write_not_sc0(self):
        for site in (0xBFC0C054, 0xBFC50158):
            self.assertEqual(compact_access(self.get(site, 8)), ("read8", 0xFF001803, 2))
        for site in (0xBFC0BF20, 0xBFC0BF42, 0xBFC50116):
            self.assertEqual(compact_access(self.get(site, 8)), ("write8", 0xFF001803, 2))
        site = 0xBFC0BC3A
        self.assertEqual(self.get(site - 2, 2), bytes.fromhex("6a00"))  # LI v0,0
        self.assertEqual(compact_access(self.get(site, 8)), ("write8", 0xFF00180D, 2))
        # Nearby code writes a different HSIO channel; not an HSC0 access.
        self.assertEqual(compact_access(self.get(0xBFC0E722, 8)),
                         ("write8", 0xFF001823, 2))

    def test_version_buffer_and_two_descriptor_rows(self):
        lui, load = struct.unpack(">8s4s", self.get(0xBFC3C554, 12))
        self.assertEqual(lui[:4], bytes.fromhex("f7d7 4eea"))  # a2 = 0xBFCA0000
        self.assertEqual(imm16(*struct.unpack(">2H", lui[4:])), 0x416C)
        self.assertEqual(load, bytes.fromhex("9e60 9ee1"))
        destination, source = self.words(0xBFCA416C, 2)
        self.assertEqual((destination, source), (0xFFFF4BFC, 0xBFC07FB0))
        self.assertEqual(self.get(0xBFC3C560, 20), bytes.fromhex(
            "a740 c340 a741 c341 a742 c342 6a00 c343 c344 c345"))
        self.assertEqual(self.get(source, 3) + bytes(3), bytes.fromhex("010101000000"))
        for index, fields, address, auxiliary in (
            (1, (0, 3, 30, 1), 0xFFFF4BF8, 0xFFFF5D24),
            (2, (6, 0, 10, 2), 0xFFFF4BFC, 0xFFFF5D28),
        ):
            row = 0xBFCAB69C + index * 12
            self.assertEqual(tuple(self.get(row, 4)), fields)
            self.assertEqual(self.words(row + 4, 2), (address, auxiliary))
        for site in (0xBFCA4E8C, 0xBFCA4ECC, 0xBFCA4EE8, 0xBFCA4F0C):
            self.assertEqual(self.words(site, 1), (0xBFCAB69C,))

    def test_nmi_dispatch_and_normal_path_marker_control(self):
        self.assertEqual(self.words(0xBFC00500, 4),
                         (0x401B6000, 0x3C1A0008, 0x037AD824, 0x13600005))
        for site, target in ((0xBFC0500C, 0xBFC05034), (0xBFC0504C, 0xBFC05214),
                             (0xBFC0B098, 0xBFC0B0C4)):
            call, = self.words(site, 1)
            self.assertEqual(call >> 26, 3)
            self.assertEqual(((site + 4) & 0xF0000000) | ((call & 0x03FFFFFF) << 2), target)
        self.assertEqual(self.words(0xBFC0B0A0, 2), (0x10400005, 0))
        left = self.get(0xBFC07FF8, 8)
        right = self.get(0xBFCBFFF8, 8)
        self.assertEqual(len(left), 8)
        self.assertEqual(left, right)
        self.assertFalse(all(byte == 0xFF for byte in left))
