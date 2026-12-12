"""Stock B version descriptors, two independent directions of data flow."""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from d3300_info_bindings import at, bindings, check, word
from d3300_menu_factory import bl


class VersionObjects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.environ.get("D3300_FIRMWARE"):
            raise unittest.SkipTest("Set D3300_FIRMWARE to decoded C 1.02 B")
        cls.data = Path(os.environ["D3300_FIRMWARE"]).read_bytes()
        cls.rows = bindings(cls.data)

    def test_table_selection_and_objects(self):
        d = self.data
        check(d, 0x9013B76E, bytes.fromhex("ca48 50f82110"))
        check(d, 0x9013B786, bytes.fromhex("c748 50f82110"))
        self.assertEqual(word(d, 0x9013BA98), 0x91478498)
        self.assertEqual(word(d, 0x9013BAA4), 0x91478640)
        self.assertEqual(word(d, 0x91516DB4), 0x90166189)
        self.assertEqual(word(d, 0x91516DB8), 0x901661C7)
        check(d, 0x9013B7AA, bytes.fromhex("00206a2937d2dfe801f0363537"))
        check(d, 0x9013B81E, bytes.fromhex("0120704702207047"))
        self.assertEqual(word(d, 0x9013BEE8), 0x10491110)
        check(d, 0x9013BBB2, bytes.fromhex("cd48 10b5"))
        check(d, 0x9013BBC2, bytes.fromhex("c948 1830"))
        for index, site, obj, ctor, table, reg, field, name in [
            (1, 0x9013BBB6, 0x10491110, 0x901A4A34, 0x9151D7E4,
             0x9013B942, 0x14, b"16CKRTCRiscVersion"),
            (2, 0x9013BBC6, 0x10491128, 0x9019B318, 0x91521B68,
             0x9013B952, 0x28, b"18CKRRCCameraVersion"),
        ]:
            pc = 0x9013B7B4 + 2 * at(d, 0x9013B7B4 + index, 1)[0]
            self.assertEqual(at(d, pc, 2), bytes((index, 0x20)))
            self.assertEqual(word(d, (0x91478498 if index == 1 else 0x91478640) + index*4), obj)
            self.assertEqual(bl(d, site), ctor)
            check(d, word(d, word(d, table-4)+4), name + b"\0")
            self.assertIn((reg, obj, field, obj+field, 0x103C92DC), self.rows)

    def test_risc_reads_property_505(self):
        d = self.data
        check(d, 0x901A4A34, bytes.fromhex("10b5032201210ef144fb244a00210260"))
        check(d, 0x902B30C6, bytes.fromhex("024b0171036042717047"))
        self.assertEqual(word(d, 0x901A4AD0), 0x9151D7E4)
        self.assertEqual(word(d, 0x9151D7E4 + 0x1C), 0x901A4A63)
        check(d, 0x901A4A62, bytes.fromhex(
            "feb5044640690a224ff070456b4601680e6840f20551b047a84209d1"
            "9df8040020739df8060060739df80700a07300e0"))

    def test_camera_decodes_three_bytes_for_506(self):
        d = self.data
        check(d, 0x9019B318, bytes.fromhex("10b50622022117f1b3fe00213d4a0162416281620260c16210bd"))
        check(d, 0x902B3088, bytes.fromhex("024b0171036042717047"))
        self.assertEqual(word(d, 0x9019B41C), 0x91521B68)
        self.assertEqual(word(d, 0x91521B68 + 0x1C), 0x9019B379)
        check(d, 0x9019B378, bytes.fromhex(
            "2de9f0430446406ac1b04ff070494d4600686062d0f80c80"
            "d8f800000206c0f30726120fc0f30747360902eb82023f09c0f30301"
            "06eb860607eb8707c0f3032301eb420103eb4602c0f303408df80011"
            "00eb47008df8012140aa8df80201a06a01684b6840f206519847"))
        check(d, 0x9019B3EA, bytes.fromhex(
            "6779414601a83a46d9f08aeb00970023e06a0b2201688f6c6946b847"))

    def test_setup_view_formats_both_properties(self):
        d = self.data
        table = 0x915305FC
        check(d, word(d, word(d, table - 4) + 4), b"22CMENUSetUpFirmwareView\0")
        self.assertEqual(word(d, 0x90073E8C), table)
        check(d, 0x90073AA6, bytes.fromhex("f949 0024 01f53d75 01f53572 c0f8a850 01f53873 0160"))
        self.assertEqual(word(d, table + 0x2C8), 0x90074827)
        check(d, 0x9007482A, bytes.fromhex("0546 87b0 8846 1746"))
        check(d, 0x90074848, bytes.fromhex(
            "0596 0422 286a 05ab 4ff4c661 e7f1e1fd a8f1f040 4ff07049 b838 0ad0 0128 44d0"))
        check(d, 0x9007487A, bytes.fromhex("2078 0028 6cd0 0428 6ad0 0328 68d0 0728 66d0"))
        check(d, 0x9007488C, bytes.fromhex("0128 06d0 0528 04d0 0928 02d0"))
        check(d, 0x900748F2, bytes.fromhex("2078 0128 30d0 0528 2ed0 0328 08d0 0728 06d0 98b1 0428 11d0 0928 0fd0"))
        check(d, 0x9007489E, bytes.fromhex("0598 b0bb"))
        check(d, 0x900748A6, bytes.fromhex("0496 0422 286a 04ab 40f20651"))
        self.assertEqual(bl(d, 0x900748B2), 0x9025C41A)
        check(d, 0x900748B6, bytes.fromhex(
            "049c 0a21 e0b2 b1f1aceb 240a 0d46 0a21 e0b2 b1f1a6eb"
            "0646 200a 0490 8846 c0b2 0a21 b1f19eeb"))
        check(d, 0x900748E6, bytes.fromhex("0721 7ca2 3846"))
        self.assertEqual(bl(d, 0x900748EC), 0x90275C1C)
        check(d, 0x90074ADC, b"%d.%d%d%d%d\0")
        self.assertEqual(word(d, 0x90226018), 0xE51FF004)
        self.assertEqual(word(d, 0x9022601C), 0x1003A8F4)
        check(d, 0x915C4C4C, bytes.fromhex("0020b0e3 203171e0 baffff3a a03271e0"))
        check(d, 0x90074936, bytes.fromhex(
            "00f2a2f8 0096 0a22 0196 6b46 0296 40f20551 286a e7f166fd 01a9 3846"))
        self.assertEqual(bl(d, 0x9007494A), 0x9025C41A)
        self.assertEqual(bl(d, 0x90074952), 0x90159E38)
        self.assertEqual(bl(d, 0x9025C43C), 0x90274A7E)
        check(d, 0x9025C440, bytes.fromhex("0168 2346 3246 0f68 2946 b847"))

    def test_506_uses_manager_update_path(self):
        d = self.data
        self.assertEqual(bl(d, 0x901661EA), 0x901698CA)
        check(d, 0x901661E6, bytes.fromhex("3a46 3146"))
        self.assertEqual(bl(d, 0x901698D8), 0x90169866)
        check(d, 0x901698DC, bytes.fromhex("38b1 0094 0123 3a46 3146 2846"))
        self.assertEqual(bl(d, 0x901698E8), 0x9016976C)

    def test_six_raw_bytes_are_saved_separately(self):
        d = self.data

        def literal(pc):
            op = int.from_bytes(at(d, pc, 2), "little")
            self.assertEqual(op & 0xF800, 0x4800)
            return word(d, ((pc + 4) & ~3) + 4 * (op & 255))

        self.assertEqual(literal(0x9003267C), 0x1035C914)
        self.assertEqual(bl(d, 0x9003267E), 0x9004074C)
        self.assertEqual(literal(0x90040758), 0x91542D00)
        check(d, 0x9004075A, bytes.fromhex("0026 07f5b86c 07f5db61 c0f824c0 01f12c02 0760"))
        self.assertEqual(literal(0x90032692), 0x1035C914)
        check(d, 0x9003269A, bytes.fromhex("6168 01b1 2431"))
        self.assertEqual(bl(d, 0x900326A0), 0x9012B804)
        self.assertEqual(literal(0x9012B7CA), 0x101274C4)
        self.assertEqual(literal(0x9012B7F8), 0x101274C4)
        check(d, 0x9012B7FA, bytes.fromhex("0830 2060 10bd 0068 7047 0160 7047"))
        for pc, dest in [(0x900FD50E, 0x9012B7C8), (0x900FD512, 0x9012B800),
                         (0x900FD520, 0x9013B9D8)]:
            self.assertEqual(bl(d, pc), dest)
        check(d, 0x900FD516, bytes.fromhex("c4f8500c 20b1 0146 4046"))
        self.assertEqual(literal(0x9013B9D8) - 0x30, 0x10491128)
        check(d, 0x9013B9DA, bytes.fromhex("3038 c162"))  # +0x2C
        receiver_table = 0x91542D00 + 0x5C0
        self.assertEqual(word(d, receiver_table - 8), 0xFFFFFFDC)  # -0x24
        self.assertEqual(word(d, receiver_table + 0x48), 0x90045BA5)
        check(d, word(d, word(d, receiver_table - 4) + 4), b"27CSTGCInformationManagerImpl\0")
        check(d, 0x90045BA4, bytes.fromhex("2438 3de7"))
        check(d, 0x90045A2A, bytes.fromhex("0868 0025 4ff07047 fc28 00d8 0546"))
        check(d, 0x90045A38, bytes.fromhex("102a 04f58056 73d2 dfe802f0"))
        self.assertEqual(0x90045A44 + 2 * at(d, 0x90045A44 + 0xB, 1)[0], 0x90045B2A)
        check(d, 0x90045B2A, bytes.fromhex("41f23800 091d 2a46 2044 2ef2e8ef 7563 31e0"))
