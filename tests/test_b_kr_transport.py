"""Static D3300 C 1.02 KrDriver, and an independent A/B length comparison."""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from d3300_info_bindings import at, check, half, word
from d3300_menu_factory import bl
from d3300_lab import BASE


def stock(env, name):
    if not os.environ.get(env):
        raise unittest.SkipTest(f"Set {env} to decoded {name}")
    data = Path(os.environ[env]).read_bytes()
    manifest = json.loads((ROOT / "reports/verified-container-manifest.json").read_text())
    row = next(r for r in manifest["entries"] if r["name"] == name)
    if len(data) != row["length"] or hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise AssertionError(f"Unexpected C 1.02 image: {name}")
    return data


def kr_constructors(data):
    """Match PUSH {r4,lr}; MOVS r2,len; MOVS r1,id; BL to one of two base ctors."""
    tables = {0x902B30C6: "tx", 0x902B3088: "rx"}
    result = {}
    for match in re.finditer(rb"\x10\xb5(.)\x22(.)\x21", data, re.DOTALL):
        pc = BASE + match.end()
        if pc & 1 or half(data, pc) & 0xF800 != 0xF000 or half(data, pc+2) & 0xD000 != 0xD000:
            continue
        direction = tables.get(bl(data, pc))
        if not direction:
            continue
        key = direction, match[2][0]
        if key in result:
            raise ValueError(f"Duplicate constructor: {key}")
        result[key] = (match[1][0], pc)
    return result


class KrTransport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = stock("D3300_FIRMWARE", "b860_102.bin")
        cls.rows = kr_constructors(cls.d)

    def test_tables_and_distinct_version_objects(self):
        d = self.d
        for direction, base, size, ctor in [
            ("tx", 0x91478498, 23, 0x902B30C6), ("rx", 0x91478640, 46, 0x902B3088)
        ]:
            check(d, ctor+2, bytes.fromhex("0171 0360 4271 7047"))
            present = {i for i in range(106) if word(d, base + 4*i)}
            self.assertEqual(len(present), size)
            self.assertEqual({i for side, i in self.rows if side == direction}, present)
        self.assertEqual(self.rows["tx", 1], (3, 0x901A4A3A))
        self.assertEqual(self.rows["rx", 2], (6, 0x9019B31E))
        self.assertEqual(word(d, 0x9147849C), 0x10491110)
        self.assertEqual(word(d, 0x91478648), 0x10491128)
        self.assertEqual(word(d, 0x914784A0), 0)
        self.assertEqual(word(d, 0x91478644), 0)

    def test_channel_zero_and_control_channel(self):
        d = self.d
        src, dst, size = struct.unpack("<III", at(d, 0x903531E0, 12))
        self.assertEqual((src, dst, size), (0x915C590C, 0x1003B5B4, 0x179C))

        def rom(pc):
            self.assertTrue(dst <= pc < dst+size)
            return src + pc - dst

        for veneer, target in [(0x902259AC, 0x1003B824), (0x90225CCC, 0x1003B8E4),
                               (0x90225CD4, 0x1003BB54)]:
            self.assertEqual(word(d, veneer), 0xE51FF004)
            self.assertEqual(word(d, veneer+4), target)
        check(d, 0x90161856, bytes.fromhex("c4f0aae8"))
        check(d, 0x9016116A, bytes.fromhex("0020 04f50271 c4f0aced"))
        check(d, 0x9016147A, bytes.fromhex("0599 0020 c4f026ec"))
        check(d, 0x9016148A, bytes.fromhex("bb49 0020 c4f022ec"))
        self.assertEqual(word(d, 0x90161778), 0x90161105)
        for pc, expected in [(0x1003B828, 0x1003B728), (0x1003B870, 0x1003B62C),
                             (0x1003B728, 0xA3100000), (0x1003B62C, 0xA3110000),
                             (0x1003B8F4, 0xA3100000), (0x1003B8FC, 0xA3110000),
                             (0x1003B73C, 0x101252A4), (0x1003B8EC, 0x101252A4),
                             (0x1003BB68, 0x1012529C), (0x1003B7F8, 0x1012529C)]:
            op = word(d, rom(pc))
            self.assertEqual(op & 0x0FFF0000, 0x059F0000)
            self.assertEqual(word(d, rom(pc + 8 + (op & 0xFFF))), expected)
        check(d, rom(0x1003B750), bytes.fromhex(
            "013180e0 084092e5 003293e5 0130c4e7 011081e2 103092e5 010053e1 f7ffff8a"))
        check(d, rom(0x1003BB88), bytes.fromhex(
            "045093e5 014182e0 0150d5e7 011081e2 005484e5 0c4093e5 010054e1 f7ffff8a"))

    def test_header_and_dispatch(self):
        d = self.d
        self.assertEqual(bl(d, 0x90161700), 0x90161226)
        self.assertEqual(bl(d, 0x9016170A), 0x90161186)
        self.assertEqual(word(d, 0x90161BA0), 0x1031BF6C)
        check(d, 0x90161812, bytes.fromhex("e349 0120 7961 0a46 0b46 b961"))
        check(d, 0x901611DA, bytes.fromhex("d0f84c02 6061 a069 d0f84c02 a061"))
        check(d, 0x90161322, bytes.fromhex(
            "94f80411 04f58278 04f10209 ab46 84f80211 04f50270 94f80561 84f80361"))
        check(d, 0x9016134C, bytes.fromhex("c4e98398"))
        check(d, 0x90161436, bytes.fromhex("802e 03d2 0021 c4f81862"))
        check(d, 0x901611A6, bytes.fromhex(
            "6169 91f80201 68b1 ff28 0bd0 4c4a 183a 5568 3db1 9268 0092 0b78 91f80321 01f58271 a847"))
        check(d, 0x9017A9BA, bytes.fromhex("aff21f10 cde90660 06a8 0896"))
        self.assertEqual(((0x9017A9BA + 4) & ~3) - 287, 0x9017A89D)
        self.assertEqual(bl(d, 0x9017A9C6), 0x90161A72)
        check(d, 0x90161A72, bytes.fromhex("5049 3039 38b1 0268 0a60 4268 4a60"))
        self.assertEqual(word(d, 0x90161BB4) - 48 + 4, 0x10320548)
        self.assertEqual(word(d, 0x901612E4) - 24 + 4, 0x10320548)

    def test_rx_version_uses_descriptor_size(self):
        d = self.d
        self.assertEqual(word(d, 0x900FD5E8), 0x1013D91C)
        check(d, 0x900FD4C4, bytes.fromhex("4849 04f16800 0860"))
        self.assertEqual(word(d, 0x900FAC1C) + 464, 0x9151B36C)
        self.assertEqual(word(d, 0x9151B36C+8), 0x900FBB95)
        check(d, 0x900FBB94, bytes.fromhex("6838 e4e7"))
        check(d, 0x900FBB62, bytes.fromhex("062a 0346 4ff00100 0ad0 082a 04d0 142a 05d1"))
        check(d, 0x9017A8A0, bytes.fromhex("8046 654c 9246 8946 0025 1946"))
        check(d, 0x9017A8B0, bytes.fromhex("e068 0268 9668 4246 b047 50b3"))
        check(d, 0x9017A8C2, bytes.fromhex("a068 0168 8b68 4146 9847"))
        self.assertEqual(word(d, 0x915241F8+8), 0x9013B787)
        check(d, 0x9017A8D8, bytes.fromhex("0168 5246 8b69 4946 9847"))
        self.assertEqual(word(d, 0x91521B68+8), 0x9019B345)
        self.assertEqual(word(d, 0x91521B68+24), 0x9019B363)
        check(d, 0x9019B344, bytes.fromhex(
            "00f11001 10b5 4162 0022 0161 00f10803 c0e90512 c0e90731"))
        check(d, 0x9019B362, bytes.fromhex(
            "026a 0123 1268 0262 9360 026a d368 4279 1846 8af078be"))
        check(d, 0x9017A8EC, bytes.fromhex("80f80880"))
        self.assertEqual(bl(d, 0x9017AA0E), 0x9017A852)
        check(d, 0x9017A87A, bytes.fromhex("0168 ca69 01a9 9047"))
        self.assertEqual(word(d, 0x91521B68+28), 0x9019B379)

    def test_tx_version_selects_three_bytes(self):
        d = self.d
        check(d, 0x900FBB30, bytes.fromhex("0121 6a46"))
        self.assertEqual(bl(d, 0x900FBB34), 0x9017AA68)
        self.assertEqual(word(d, 0x915241F8+4), 0x9013B76F)
        self.assertEqual(word(d, 0x9151D7E4+32), 0x901A4A99)
        check(d, 0x901A4ACA, bytes.fromhex("e868 a860 f7e7"))
        self.assertEqual(word(d, 0x9151D7E4+20), 0x90350D6D)
        check(d, 0x90350D6C, bytes.fromhex("0830 7047"))
        check(d, 0x9017AAB2, bytes.fromhex("0679 4779 4969 8847"))
        self.assertEqual(bl(d, 0x9017AAC6), 0x90161AE4)
        check(d, 0x90161B3A, bytes.fromhex("a01c 84f80090 5246 84f801a0 5946 13f138e8"))
        self.assertEqual(bl(d, 0x90161B6A), 0x90161128)

    def test_a_and_b_directional_length_profile(self):
        a = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        records = [struct.unpack_from(">4BII", a, 0xAB69C + i*12) for i in range(106)]
        self.assertEqual(records[1], (0, 3, 30, 1, 0xFFFF4BF8, 0xFFFF5D24))
        self.assertEqual(records[2], (6, 0, 10, 2, 0xFFFF4BFC, 0xFFFF5D28))
        lengths = {(int(side == "tx"), i): size for (side, i), (size, _) in self.rows.items()}
        self.assertEqual({k for k, size in lengths.items() if not size}, {(0, 0x1D), (0, 0x69)})
        self.assertEqual({(col, i): (size, records[i][col]) for (col, i), size in lengths.items()
                          if size != records[i][col]},
                         {(1, 0x1F): (252, 2), (0, 0x20): (250, 1), (0, 0x3F): (252, 0)})
        self.assertEqual(sum(bool(row[c]) and (c, i) not in lengths
                             for i, row in enumerate(records) for c in (0, 1)), 23)

        def score(shift, swap):
            return sum(size == records[(i + shift) % 106][col ^ swap]
                       for (col, i), size in lengths.items() if size)

        self.assertEqual((score(0, 0), score(0, 1)), (64, 0))
        self.assertEqual([max(score(k, swap) for k in range(1, 106)) for swap in (0, 1)], [5, 7])
