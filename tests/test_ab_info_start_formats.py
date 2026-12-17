"""Check four stock A-TX/B-RX formats without writing firmware components."""
import json
import os
from pathlib import Path
import struct
import unittest

from .test_b_kr_transport import ROOT, kr_constructors, word
from decode_nikon_package import find_components, sha256, unxor


class InfoStartFormats(unittest.TestCase):
    def test_stock_container_matches_four_opposite_direction_rows(self):
        source = os.environ.get("D3300_STOCK_CONTAINER")
        if not source:
            self.skipTest("Set D3300_STOCK_CONTAINER to the stock D3300_0102.bin")
        manifest = json.loads((ROOT / "reports/verified-container-manifest.json").read_text())
        raw = Path(source).read_bytes()
        self.assertEqual((len(raw), sha256(raw)), (manifest["input_bytes"], manifest["input_sha256"]))
        decoded = unxor(raw, manifest["decode_offset"])
        self.assertEqual(sha256(decoded), manifest["decoded_sha256"])
        observed = find_components(decoded)
        self.assertEqual(observed["count"], 2)
        accepted = {entry["name"]: entry for entry in manifest["entries"]}
        blobs = {}
        for row in observed["entries"]:
            name = row["name"]
            pinned = accepted[name]
            self.assertEqual((row["offset"], row["length"]), (pinned["offset"], pinned["length"]))
            blob = decoded[row["offset"]:row["offset"] + row["length"]]
            self.assertEqual(sha256(blob), pinned["sha256"])
            blobs[name] = blob

        a, b = blobs["a860_010101.bin"], blobs["b860_102.bin"]
        constructors = kr_constructors(b)
        for ident, length, priority, pc in (
            (0x2D, 50, 30, 0x9019CC6A),
            (0x18, 4, 20, 0x9019F036),
            (0x03, 15, 30, 0x9019EB2E),
            (0x11, 18, 30, 0x9019A8B2),
        ):
            with self.subTest(id=hex(ident)):
                tx, rx, prio, _, buf, prev = struct.unpack_from(">4BII", a, 0xAB69C + 12 * ident)
                self.assertEqual((tx, rx, prio), (length, 0, priority))
                self.assertNotEqual(buf, 0)
                self.assertNotEqual(prev, 0)
                self.assertEqual(constructors["rx", ident], (length, pc))
                self.assertNotEqual(word(b, 0x91478640 + 4 * ident), 0)

        # TX16 base literal BFCA417C, then LW s1,12(v0).
        def half(pc):
            return struct.unpack_from(">H", a, pc - 0xBFC00000)[0]

        def imm(pc):
            prefix, insn = half(pc), half(pc + 2)
            self.assertEqual(prefix & 0xF800, 0xF000)
            return ((prefix & 31) << 11) | (prefix & 0x7E0) | (insn & 31)

        self.assertEqual((half(0xBFC3C594), half(0xBFC3C598)), (0x4AEA, 0x4A1C))
        literal_table = (imm(0xBFC3C592) << 16) + imm(0xBFC3C596)
        self.assertEqual(literal_table, 0xBFCA417C)
        load = half(0xBFC3C5CE)
        self.assertEqual(load, 0x9A23)
        payload, = struct.unpack_from(">I", a, literal_table - 0xBFC00000 + 4 * (load & 31))
        self.assertEqual(payload, 0xFFFF4C04)
        self.assertEqual(struct.unpack_from(">I", a, 0xAB69C + 12 * 3 + 4)[0], payload)
        for pc, offset in ((0xBFC3C5D8, 0), (0xBFC3C784, 3), (0xBFC3C7E2, 11),
                           (0xBFC3C7E8, 12), (0xBFC3C7EE, 4), (0xBFC3C7F2, 5),
                           (0xBFC3C7FC, 6)):
            # Compact store byte, register map slot 1 = s1; ignore source reg.
            insn = half(pc)
            self.assertEqual(insn & 0xFF00, 0xC100)
            self.assertEqual(insn & 31, offset)

        def check_call(pc, dest, slot=0x6500):  # NOP unless specified
            hi, lo = half(pc), half(pc + 2)
            self.assertEqual(hi & 0xFC00, 0x1800)  # compact JAL is not JALX
            target = (pc & 0xF0000000) | ((hi & 31) << 23) | ((hi & 0x3E0) << 13) | (lo << 2)
            self.assertEqual((target, half(pc + 4)), (dest, slot))

        for pc, arg in ((0xBFC16304, 1), (0xBFC3C3AC, 0)):
            check_call(pc, 0xBFC3C58C, 0x6C00 | arg)  # LI a0 in delay slot

        # InfoDispData: calls in the conditional field-builder path, not TX.
        info, = struct.unpack_from(">I", a, 0xAB69C + 12 * 0x2D + 4)
        self.assertEqual(info, 0xFFFF4E58)
        check_call(0xBFC2EF7A, 0xBFC33FC4)
        check_call(0xBFC33FEC, 0xBFC34138)
        check_call(0xBFC33FF2, 0xBFC3415C)
        check_call(0xBFC340BE, 0xBFC351EC)
        check_call(0xBFC351EE, 0xBFC31FF4)

        # Both routines build their own literal base in v0 and LW v1,0(v0).
        for pc, table in ((0xBFC3413C, 0xBFCA36B4), (0xBFC3415C, 0xBFCA36BC)):
            self.assertEqual((half(pc + 2), half(pc + 6) & 0xFFE0, half(pc + 8)),
                             (0x4AEA, 0x4A00, 0x9A60))
            self.assertEqual((imm(pc) << 16) + imm(pc + 4), table)
            self.assertEqual(struct.unpack_from(">I", a, table - 0xBFC00000)[0], info)
        # LW v0,4(v0); BEXT byte 12 bit 2 via v0; BINS byte 0 bit 5 via v1.
        self.assertEqual(struct.unpack_from(">I", a, 0xA36B8)[0], 0xFFFF4BD4)
        self.assertEqual(tuple(half(p) for p in range(0xBFC34146, 0xBFC34150, 2)),
                         (0x9A41, 0x65DA, 0xFD4C, 0x65DB, 0xFBA0))
        self.assertEqual(half(0xBFC34180), 0xC3E0)  # SB a3,0(v1)

        # Separate direct store: LUI v0,0xFFFF; SB a3,0x4E7E(v0).
        self.assertEqual((half(0xBFC35218), half(0xBFC3521C)), (0x4AFF, 0xC2FE))
        self.assertEqual((imm(0xBFC35216) << 16) + imm(0xBFC3521A), info + 38)
