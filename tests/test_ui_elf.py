"""Cross-check selected B entries offline. Zword is optional."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import d3300_elf as elf
from d3300_lab import BASE


class UiElfTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("D3300_FIRMWARE"):
            raise unittest.SkipTest("Set D3300_FIRMWARE for C 1.02 B disassembly")
        cls.source = Path(os.environ["D3300_FIRMWARE"]).read_bytes()
        cls.image = elf.export_elf(cls.source, ui_symbols=True)

    def test_only_metadata_changes(self):
        image = self.image
        plain = elf.export_elf(self.source)
        self.assertEqual(image[52:84], plain[52:84])  # PT_LOAD unchanged
        self.assertEqual(image[elf.TEXT_OFFSET:elf.TEXT_OFFSET + len(self.source)], self.source)
        shoff, = struct.unpack_from("<I", image, 32)
        self.assertEqual(struct.unpack_from("<HH", image, 48), (5, 2))
        string_table = struct.unpack_from("<10I", image, shoff + 3 * 40)
        symbol_table = struct.unpack_from("<10I", image, shoff + 4 * 40)
        count = len(elf.UI_ENTRIES) + 1
        self.assertEqual(symbol_table[5:], (16 * count, 3, count, 4, 16))
        self.assertEqual(image[symbol_table[4]:symbol_table[4]+16], bytes(16))
        for index, (tagged, label) in enumerate(elf.UI_ENTRIES, 1):
            row = struct.unpack_from("<IIIBBH", image, symbol_table[4] + index * 16)
            self.assertEqual(row[1:], (tagged, 0, 2, 0, 1))
            start = string_table[4] + row[0]
            self.assertEqual(image[start:start + len(label) + 1], label.encode() + b"\0")

    @unittest.skipUnless(os.environ.get("D3300_ZWORD"), "Set D3300_ZWORD for CLI cross-check")
    def test_zword_graphs(self):
        calls = {
            0x90026FF0: {0x90225FB8},
            0x900271A4: {0x90225FB8},
            0x900272A6: {0x90225F34, 0x90225F3C, 0x902744D0},
            0x90027316: {0x90225FD0},
            0x90032AFA: {0x90031D2A},
            0x9005FEEA: {0x9005FEB8, 0x900F01A8},
            0x90076128: {0x900760F0, 0x900F01A8},
            0x900791A2: {0x90079178, 0x900F01A8},
            0x900EFE0C: {0x90129500, 0x9012A7B6, 0x9012F9D8, 0x9013087A, 0x90130A9E},
            0x9012A7B6: set(),
            0x90256442: {0x90256426},
            0x9025AD54: {0x9025A6C0, 0x9025AD20},
        }
        branches = {
            0x900EE2FC: (0x900EE322, 0x900EE344),
            0x90252D9E: (0x90252DA6,),
            0x90254DD4: (0x90254E18,),
            0x90254F36: (0x90254F60,),
            0x9025A85E: (0x9025A86A,),
        }
        with tempfile.TemporaryDirectory() as td:
            def invoke(*args):
                command = [os.environ["D3300_ZWORD"], *args, "--store", str(Path(td) / "store")]
                return json.loads(subprocess.check_output(command, timeout=30))

            path = Path(td) / "ui.elf"
            path.write_bytes(self.image)
            digest = hashlib.sha256(self.image).hexdigest()
            for tagged, label in elf.UI_ENTRIES:
                with self.subTest(label=label):
                    pc = tagged & ~1
                    result = invoke("analyze", str(path), "--address", hex(pc),
                                    "--max-instructions", "300", "--max-blocks", "80")
                    self.assertEqual(result["binary_id"], digest)
                    graph = invoke("read", digest, hex(pc), "--artifact-id",
                                   result["artifact_id"], "--limit", "80")
                    self.assertEqual(graph["arm_mode"], "thumb" if tagged & 1 else "arm")
                    insns = {i["address"]: i for block in graph["blocks"] for i in block["instructions"]}
                    self.assertIn(pc, insns)
                    for address, insn in insns.items():
                        pos = address - BASE
                        self.assertGreaterEqual(pos, 0)
                        self.assertLessEqual(pos + insn["size"], len(self.source))
                        self.assertEqual(bytes.fromhex(insn["bytes"]), self.source[pos:pos+insn["size"]])
                    if pc in calls:
                        self.assertEqual(set(graph["call_targets"]), calls[pc])
                    for site in branches.get(pc, ()):
                        self.assertEqual(insns[site]["text"].split()[0], "tbb")
                    if pc == 0x900766C0:
                        self.assertTrue({0x90255E56, 0x9026B226, 0x90256208}
                                        .issubset(graph["call_targets"]))
                        self.assertEqual(insns[0x900767D6]["text"].split(), ["blx", "r2"])
                    if pc == 0x9003344E:
                        for site in [0x90033474, 0x90033838]:
                            self.assertIn("pc", insns[site]["text"])
                            self.assertIn("r2", insns[site]["text"])
                    if pc == 0x9005FF36:
                        self.assertIn(0x90255E56, graph["call_targets"])
                    if pc == 0x90074826:
                        self.assertTrue({0x9025C41A, 0x90275C1C, 0x90159E38}
                                        .issubset(graph["call_targets"]))
                    if pc == 0x9017A89C:
                        self.assertEqual(insns[0x9017A8E0]["text"].split(), ["blx", "r3"])
                    if pc == 0x9019B362:
                        self.assertTrue(insns[0x9019B374]["text"].startswith("b"))
                    if pc == 0x9019B378:
                        self.assertEqual(insns[0x9019B3E0]["text"].split(), ["blx", "r3"])
