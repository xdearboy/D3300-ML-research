"""Static D3300 C 1.02 B: UI return port, activation notices and Starting exit."""
import struct
import unittest

from tests.test_b_kr_transport import at, bl, check, half, stock, word
from tools.d3300_menu_routes import branch_target
from tools.d3300_recon import thumb_branches


class MenuAppReturn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = stock("D3300_FIRMWARE", "b860_102.bin")

    def literal(self, pc, reg):
        op = half(self.b, pc)
        self.assertEqual(op >> 8, 0x48 | reg)
        return word(self.b, ((pc + 4) & ~3) + 4 * (op & 255))

    def rtti(self, vt, name):
        p = word(self.b, word(self.b, vt - 4) + 4)
        expected = f"{len(name)}{name}".encode() + b"\0"
        self.assertEqual(at(self.b, p, len(expected)), expected)

    def branch(self, pc):
        return branch_target(pc, half(self.b, pc))

    def wide(self, pc):
        (edge,) = thumb_branches(at(self.b, pc, 4), base=pc)
        self.assertEqual(edge[2], "t32_b_candidate")
        return edge[1]

    def test_return_port_registration_is_not_an_activation_request(self):
        b = self.b
        self.rtti(0x915402C8, "CSYSCSysBootUpReleaseState")
        self.assertEqual(word(b, 0x915402C8 + 0x38), 0x9032C277)
        self.assertEqual(bl(b, 0x9032C27A), 0x902414F2)
        self.assertEqual(self.wide(0x902414F2), 0x90324770)
        for pc in (0x90324772, 0x90324854):
            self.assertEqual(bl(b, pc), 0x90022DC8)
            self.assertEqual(bl(b, pc + 4), 0x90022DF8)
        self.assertEqual(self.literal(0x9032477A, 1), 0x1035C0C4)
        check(b, 0x9032477C, bytes.fromhex("0268 496b 9268"))
        self.assertEqual(half(b, 0x90022E06), 0x302C)
        self.assertEqual(bl(b, 0x90022DB8), 0x90024B48)
        check(b, 0x90024B54, bytes.fromhex("00f16c01 e162"))
        handle = self.literal(0x90024B52, 0) + 0x6C
        self.rtti(handle, "CUIFMJAppManagerHandle")
        self.assertEqual(word(b, handle + 8), 0x90024C33)
        self.assertEqual(word(b, handle + 12), 0x90024CDD)
        self.assertEqual(self.branch(0x90024C34), 0x90024C1A)
        self.assertEqual(self.branch(0x90024CDE), 0x90024C36)
        check(b, 0x90024C1C, bytes.fromhex("0a46 006b"))
        self.assertEqual(self.literal(0x90024C24, 1), 0x00020302)
        self.assertEqual(bl(b, 0x90024C26), 0x90031972)
        self.assertEqual(self.literal(0x90024CA8, 1) - 1, 0x00020301)
        check(b, 0x90024CAC, bytes.fromhex("3e6b 6846 491e"))
        self.assertEqual(bl(b, 0x90024CC2), 0x90031938)

    def test_port_survives_header_translation_and_secondary_dispatch(self):
        b = self.b
        self.assertEqual(bl(b, 0x9003197A), 0x9003FA34)
        self.assertEqual(bl(b, 0x90031982), 0x90031938)
        self.assertEqual(half(b, 0x9003FA3C), 0x4691)
        check(b, 0x9003FB58, bytes.fromhex("4a46 4146 2046"))
        self.assertEqual(bl(b, 0x9003FB5E), 0x9003FA20)
        check(b, 0x9003FA20, bytes.fromhex("00f10c0c 8160 0021 ace80e00"))
        self.assertEqual(bl(b, 0x9003195C), 0x90034EC0)
        check(b, 0x90034EC8, bytes.fromhex("0369 8b60"))
        check(b, 0x90031964, bytes.fromhex("4268 2046 9047"))
        manager = self.literal(0x900235A4, 2)
        self.rtti(manager, "CUIFMJAppManager")
        check(b, 0x900235A8, bytes.fromhex("02f17001 0260 c0e90414"))
        check(b, 0x90023664, bytes.fromhex("00f11001 c0f8bc10"))
        self.assertEqual(word(b, manager + 16), 0x90024AD9)
        self.assertEqual(half(b, 0x90024ADE), 0x30B8)
        self.assertEqual(bl(b, 0x90024AE4), 0x9002D322)
        self.assertEqual(bl(b, 0x9002D334), 0x900F00E2)
        check(b, 0x900F00F4, bytes.fromhex("8268 0a61"))
        self.assertEqual(bl(b, 0x9002D33C), 0x9002D2B2)
        check(b, 0x9002D2D6, bytes.fromhex("b9f1020f 1fd1 032e 02d0"))
        check(b, 0x9002D300, bytes.fromhex("6968 02ebc002 a2f10802 d2e90020 c307"))
        src, dst, size = struct.unpack("<III", at(b, 0x903531F8, 12))
        off = self.literal(0x9002D2EC, 2) - dst
        self.assertTrue(0 <= off <= size - 16)
        self.assertEqual(struct.unpack("<4I", at(b, src + off, 16)), (0, 1, 4, 1))
        self.assertEqual(word(b, manager + 0x70), 0x90024109)
        self.assertEqual(word(b, manager + 0x74), 0x90024121)
        self.assertEqual(self.branch(0x9002410A), 0x90024070)
        self.assertEqual(self.branch(0x90024122), 0x9002410C)
        check(b, 0x9002410C, bytes.fromhex("0969 c0f8c010"))

    def test_completion_and_error_share_one_notice_id(self):
        b = self.b
        self.assertEqual(bl(b, 0x900240C6), 0x90023CB6)
        self.assertEqual(bl(b, 0x900240CC), 0x90023BD6)
        check(b, 0x90023BE6, bytes.fromhex("4ff07045 94f8fc10 0429 07d0"))
        check(b, 0x90023C02, bytes.fromhex("2946 2046"))
        self.assertEqual(bl(b, 0x90023C06), 0x900237C8)
        self.assertEqual(bl(b, 0x900237DE), 0x90023738)
        check(b, 0x9002373C, bytes.fromhex("d0f80401 4ff07045 0128 0bd0"))
        check(b, 0x90023752, bytes.fromhex("dfe802f0"))
        self.assertEqual([0x90023756 + 2*x for x in at(b, 0x90023757, 4)], [0x90023764]*4)
        check(b, 0x90023764, bytes.fromhex("d4f8f820 0b46 0090 d4f8c000 12b1"))
        self.assertEqual(self.literal(0x90023778, 2), 0x20020302)
        self.assertEqual(self.literal(0x90023772, 2) + 6, 0x20020308)
        self.assertEqual(half(b, 0x90023774), 0x1D92)
        self.assertEqual(bl(b, 0x9002377E), 0x90023672)
        check(b, 0x90023782, bytes.fromhex("a842 edd1 0121 c4f80411"))
        self.assertEqual(self.literal(0x90023CBC, 7), 0x20020102)
        check(b, 0x90023CDE, bytes.fromhex("e060 a4f1ec04"))
        check(b, 0x90023CF4, bytes.fromhex("be42 01d1 0128 1ad0"))
        check(b, 0x90023D32, bytes.fromhex("c4f8f850"))
        self.assertEqual(self.literal(0x900240EE, 2) + 0xF7, 0xF00000FF)
        self.assertEqual(half(b, 0x900240F4), 0x32F7)
        self.assertEqual(bl(b, 0x900240F6), 0x900236FA)
        self.assertEqual(self.literal(0x900236FE, 3), 0x00020301)
        check(b, 0x90023700, bytes.fromhex("8d68 9d42 0ed0"))
        self.assertEqual(self.literal(0x90023724, 5), 0x20020302)
        check(b, 0x90023726, bytes.fromhex("d0f8c040 1346 0091 2a46 2146"))
        self.assertEqual(bl(b, 0x90023732), 0x90023672)
        self.assertEqual(self.literal(0x9002367A, 1), 0x20020302)
        self.assertEqual(half(b, 0x900236A6), 0xB14F)
        self.assertEqual(bl(b, 0x900236B4), 0x9003F818)
        check(b, 0x900236BC, bytes.fromhex("d0f8dc00"))
        self.rtti(self.literal(0x900236C2, 1), "CUIFFActivateNoticeData")
        check(b, 0x900236C8, bytes.fromhex("cde90d60"))
        self.assertEqual(bl(b, 0x900236D8), 0x9003F6B2)
        self.assertEqual(bl(b, 0x900236E0), 0x90031938)
        check(b, 0x9003F6B6, bytes.fromhex("4868 631d 0422 0090 8868 6946 0190"))
        self.assertEqual(bl(b, 0x9003F6C6), 0x9003F658)
        self.assertEqual(bl(b, 0x9003F6D4), 0x9003F658)
        self.assertEqual(self.wide(0x90034ED4), 0x9003F810)
        check(b, 0x9003F810, bytes.fromhex("1022 0b46 411d"))

    def test_busy_without_backlog_rejects_another_activation(self):
        b = self.b
        self.assertEqual(bl(b, 0x90024078), 0x90023FAE)
        self.assertEqual(bl(b, 0x90023FBC), 0x90023F68)
        self.assertEqual((-self.literal(0x90023F72, 0)) & 0xFFFFFFFF, 0x00020301)
        check(b, 0x90023F74, bytes.fromhex("0818 0ed0"))
        self.assertEqual(half(b, 0x90023F96), 0x2001)
        self.assertEqual(bl(b, 0x90024044), 0x90023EE0)
        self.assertEqual(bl(b, 0x90024058), 0x90023DBE)
        for table in (self.literal(0x90023F06, 1), self.literal(0x90023E00, 2)):
            self.assertEqual(at(b, table + 9*4, 9*4), bytes(9*4))
        self.assertEqual(bl(b, 0x90024068), 0x90023D70)
        check(b, 0x90023D76, bytes.fromhex("90f8fc00 0028 0dd0 79b1"))
        check(b, 0x90023DB0, bytes.fromhex("02ebc200"))
        check(b, 0x90023DB6, bytes.fromhex("3f39 0844 c05c"))
        table = self.literal(0x90023DB4, 1) - 63
        self.assertEqual(at(b, table + 9, 9), bytes([0] + [2]*8))
        check(b, 0x9002408A, bytes.fromhex("0228 23d0"))

    def test_notice_maps_to_event_by_id_not_status_or_target(self):
        b = self.b
        for i, ident in enumerate((0x20020302, 0x10020305, 0x10020306)):
            row = self.literal(0x903207BA, 1) + 16*(73+i)
            self.assertEqual((word(b, row), word(b, row+8)), (ident, 0x90320A87))
            event = 0x87 + i
            dest = self.literal(0x9032080A, 1) + event*16
            self.assertEqual(at(b, dest+8, 7), bytes((3, 0, 0, 0, 0, 0, 7)))
            slot = self.literal(0x90321F18, 3) + (70+i)*12
            self.assertEqual(struct.unpack("<3I", at(b, slot, 12)), (event, 0x15C+4*i, 1))
        self.assertEqual(self.literal(0x90320A86, 2), 0x20020302)
        check(b, 0x90320A88, bytes.fromhex("0168 0020 9142 01d1 8720 7047"))
        self.assertEqual(word(b, 0x9152EDB8 + 0x15C), 0x90328F1B)
        for vt in (0x9151EB44, 0x915325B8):
            self.assertEqual(word(b, vt + 0x15C), 0x9033286B)
        self.assertEqual(half(b, 0x9033286A), 0x4770)

    def test_starting_uses_saved_type_not_notice_data(self):
        b = self.b
        check(b, 0x9032D4EC, bytes.fromhex("b842 f7d1 0126"))
        check(b, 0x9032D4FA, bytes.fromhex("6a46 3146 2046"))
        self.assertEqual(bl(b, 0x9032D500), 0x90351B1A)
        self.assertEqual(half(b, 0x90351B22), 0x7203)
        check(b, 0x9032D504, bytes.fromhex("d5e90012 6068 c0e90812"))
        self.assertEqual(bl(b, 0x90328F26), 0x9032D666)
        self.assertEqual(bl(b, 0x9032D670), 0x90351B2A)
        check(b, 0x90351B2A, bytes.fromhex("4168 087a 0128 01d0"))
        self.assertEqual(self.wide(0x90351B32), 0x90241512)
        check(b, 0x90351B36, bytes.fromhex("91f82000"))
        self.assertEqual(self.wide(0x90351B3A), 0x9024150E)
        self.assertEqual(self.wide(0x9024150E), 0x9032492C)
        self.assertEqual(half(b, 0x9032D686), 0x628C)
        self.assertEqual(half(b, 0x90324932), 0x32F0)
        src, dst, size = struct.unpack("<III", at(b, 0x903531F8, 12))
        check(b, 0x90324936, bytes.fromhex("083b 5b68"))
        off = self.literal(0x90324930, 3) - 4 - dst
        self.assertTrue(0 <= off <= size - 4)
        self.assertEqual(word(b, src + off), 12)
        table = self.literal(0x9032492C, 2) + 0xF0
        self.assertEqual(list(struct.iter_unpack("<II", at(b, table, 32))),
                         [(0, 0x40000003), (1, 0x40000005), (2, 0x40000002), (3, 0x40000004)])

    def test_menu_and_play_do_not_satisfy_either_lv_id_gate(self):
        b = self.b
        self.assertEqual(word(b, 0x9152EDB8 + 8), 0x90328EA7)
        check(b, 0x90328EB4, bytes.fromhex("a868 0728 05d1"))
        self.assertEqual(bl(b, 0x90328EBC), 0x9032D7AC)
        check(b, 0x90328EC0, bytes.fromhex("08b1 0120 00e0 0020 a064"))
        self.assertEqual(bl(b, 0x9032D7B0), 0x90351B2A)
        self.assertEqual(self.branch(0x9032D7BC), 0x9032D5B6)
        self.assertEqual(bl(b, 0x90328F5A), 0x9032D5C8)
        check(b, 0x9032D5C8, bytes.fromhex("4168 896a"))
        self.assertEqual(self.branch(0x9032D5CC), 0x9032D5B6)
        check(b, 0x9032D5B6, bytes.fromhex("a1f18042 0020 921e 01d0 921e 00d1 0120 7047"))
        check(b, 0x900230E0, bytes.fromhex("a7f18041"))
        check(b, 0x900230E6, bytes.fromhex("891e 0829"))
        check(b, 0x900230F0, bytes.fromhex("dfe801f0"))
        for index, (entry, pc, reg, label) in enumerate((
            (0x900230FC, 0x9002310E, 1, "CSTBLController"),
            (0x90023172, 0x90023186, 1, "CMENUController"),
            (0x90023276, 0x9002328A, 2, "CINFSController"),
            (0x900231F8, 0x9002320C, 1, "CPLAYController"),
        )):
            with self.subTest(controller=label):
                self.assertEqual(0x900230F4 + 2*at(b, 0x900230F4 + index, 1)[0], entry)
                self.rtti(self.literal(bl(b, pc) + 8, reg), label)

    def test_starting_selects_three_distinct_destinations(self):
        b = self.b
        self.assertEqual(bl(b, 0x90328F2C), 0x902415A6)
        check(b, 0x90328F34, bytes.fromhex("416c 2846 8847"))
        check(b, 0x90328F3E, bytes.fromhex("0121 426d 2846 9047"))
        lv = self.literal(0x903251DC, 5)
        self.assertEqual(word(b, lv + 0x44), 0x90325543)
        self.assertEqual(word(b, lv + 0x54), 0x9032557D)
        check(b, 0x90325542, bytes.fromhex("90f87401 0128 00d0 0020 7047"))
        check(b, 0x9032558A, bytes.fromhex("0329 03d0 0629 01d0 0229 00d1 0120 7047"))
        check(b, 0x90328F46, bytes.fromhex("a26c a169 1ab1 6068 00f50171"))
        self.assertEqual(self.branch(0x90328F52), 0x90328F6E)
        check(b, 0x90328F54, bytes.fromhex("46b1 38b1 0846"))
        check(b, 0x90328F5E, bytes.fromhex("18b1 6068 00f5dc71"))
        self.assertEqual(self.branch(0x90328F66), 0x90328F6E)
        check(b, 0x90328F68, bytes.fromhex("6068 00f1d801"))
        self.assertEqual(bl(b, 0x90328F6E), 0x90321FF8)

    def test_controller_returns_activation_status_to_same_ui_handle(self):
        b = self.b
        self.assertEqual(bl(b, 0x90021530), 0x90022DF8)
        self.assertEqual(bl(b, 0x9002153A), 0x90023080)
        self.assertEqual(bl(b, 0x90021544), 0x900230B0)
        check(b, 0x900230B0, bytes.fromhex("19b1 4160"))
        check(b, 0x9002319C, bytes.fromhex("6968 3830"))
        self.assertEqual(bl(b, 0x900231A0), 0x90031AF8)
        self.assertEqual(half(b, 0x90031AFE), 0x61C1)
        self.assertEqual(bl(b, 0x90031B0E), 0x90031AB4)
        check(b, 0x90031AE8, bytes.fromhex("a062 2146"))
        self.assertEqual(bl(b, 0x90031AEC), 0x9003FE46)
        self.assertEqual(half(b, 0x9003FE46), 0x6081)
        self.assertEqual(bl(b, 0x9003FDC0), 0x900F466C)
        check(b, 0x900F4694, bytes.fromhex("926b 9047"))
        self.assertEqual(self.literal(0x900F4698, 4), 0xF0000009)
        check(b, 0x900F46A0, bytes.fromhex("7168 019a cb69 1968 8e6a 0146 1846 b047"))
        self.assertEqual(word(b, 0x91532900 + 0x28), 0x90024E2F)
        self.assertEqual(self.branch(0x90024E30), 0x90024E26)
        self.assertEqual(self.literal(0x90024E2A, 1), 0x10020101)
        self.assertEqual(self.branch(0x90024E2C), 0x90024DE2)
        self.rtti(self.literal(0x90024DF0, 2), "CUIFFResponseSessionData")
        self.assertEqual(bl(b, 0x90024E06), 0x9003F7B4)
        self.assertEqual(bl(b, 0x90024E0E), 0x90031938)

    def test_response_requires_matching_session_kind_and_ui_phase(self):
        b = self.b
        self.assertEqual(bl(b, 0x9002384C), 0x9002D38E)
        self.assertEqual(bl(b, 0x9002386C), 0x9002D3BA)
        self.rtti(self.literal(0x9002D3BE, 0), "CUIFMMapEntrySessionInfo")
        check(b, 0x9002D3D8, bytes.fromhex("606b 411c 6163"))
        self.assertEqual(bl(b, 0x90024660), 0x9003F994)
        self.assertEqual(bl(b, 0x9002466C), 0x90024614)
        self.assertEqual(bl(b, 0x90024626), 0x9002D3E2)
        self.assertEqual(bl(b, 0x9002469E), 0x9002463A)
        check(b, 0x900246AC, bytes.fromhex("9af80810 5945 42d1 94f8fc00 b968"))
        self.assertEqual(bl(b, 0x90024716), 0x9002D41A)
        self.assertEqual(bl(b, 0x9002471C), 0x9002D40E)
        check(b, 0x90024728, bytes.fromhex("4846 d8f80010 8142 01d0 c4f80861"))
        self.assertEqual(bl(b, 0x90024758), 0x90024686)
        self.assertEqual(bl(b, 0x9002476E), 0x90024742)
        self.assertEqual(bl(b, 0x900248A6), 0x90024686)
        self.assertEqual(half(b, 0x90024766), 0x2201)
        self.assertEqual(half(b, 0x9002489A), 0x2204)
        for phase, case, response, delta, next_pc, end_pc in (
            (2, 0x900246D6, 0x10020101, 5, 0x9002478E, 0x90024794),
            (3, 0x900246DC, 0x10020105, 1, 0x90024946, 0x9002494C),
        ):
            self.assertEqual(0x900246C2 + 2 * at(b, 0x900246C2 + phase, 1)[0], case)
            self.assertEqual(self.literal(case, 0) - delta, response)
            self.assertEqual(half(b, case + 2), 0x1E00 | (delta << 6))
            self.assertEqual(self.branch(case + 4), 0x90024704)
            self.assertEqual(bl(b, next_pc), 0x90023BD6)
            self.assertEqual(bl(b, end_pc), 0x900237C8)
        src, dst, _ = struct.unpack("<III", at(b, 0x903531F8, 12))
        table = src + self.literal(0x9002D2FC, 2) - dst + 56
        for index, slot, thunk, handler in ((0, 0x20, 0x9002479C, 0x90024760),
                                           (4, 0x2C, 0x90024954, 0x90024882)):
            self.assertEqual(struct.unpack("<II", at(b, table + index*8, 8)), (slot, 1))
            self.assertEqual(word(b, 0x9151F0CC + slot), thunk + 1)
            self.assertEqual(self.branch(thunk + 2), handler)

    def test_foreground_has_separate_message_and_parameter_flag(self):
        b = self.b
        self.assertEqual(bl(b, 0x90023C70), 0x90023A62)
        self.assertEqual(half(b, 0x90023AD0), 0x2301)
        self.assertEqual(bl(b, 0x90023AD8), 0x90023826)
        check(b, 0x90023AEA, bytes.fromhex("d4f8e010 9847 b842 0646 c4f8e050"))
        self.assertEqual(half(b, 0x90023A6A), 0x2500)
        self.assertEqual(bl(b, 0x90023C78), 0x900239D0)
        self.assertEqual(half(b, 0x90023A1C), 0x2304)
        self.assertEqual(bl(b, 0x90023A22), 0x90023826)
        check(b, 0x90023A32, bytes.fromhex("d4f8e010 21b1 0268 5369 029a 9847"))
        check(b, 0x90023A42, bytes.fromhex("0168 0a69 0299 9047"))
        self.assertEqual(word(b, 0x9151D354 + 0x10), 0x9002D625)
        self.assertEqual(word(b, 0x9151D354 + 0x14), 0x9002D65B)
        self.assertEqual(self.branch(0x9002D626), 0x9002D5F2)
        self.assertEqual(self.branch(0x9002D65C), 0x9002D628)
        self.assertEqual(half(b, 0x9002D5F8), 0x2000)
        self.assertEqual(half(b, 0x9002D62E), 0x2001)
        for pc in (0x9002D60C, 0x9002D642):
            self.assertEqual(bl(b, pc - 4), 0x90038364)
            self.assertEqual(self.literal(pc, 1) + 4, 0x00020105)
            self.assertEqual(half(b, pc + 8), 0x1D09)
            self.assertEqual(bl(b, pc + 10), 0x900384B8)
        self.rtti(self.literal(0x9003836E, 1), "CUIFFForegroundSessionData")
        self.assertEqual(bl(b, 0x900384CA), 0x9003F770)
        self.assertEqual(bl(b, 0x900384D2), 0x90031938)
        self.assertEqual(0x9003FDB0 + 2 * at(b, 0x9003FDB4, 1)[0], 0x9003FDDA)
        self.assertEqual(bl(b, 0x9003FDDE), 0x900F4756)
        self.assertEqual(bl(b, 0x900F477A), 0x9003F946)
        check(b, 0x900F4780, bytes.fromhex("0198 4863 0398 28b1"))
        check(b, 0x900F478E, bytes.fromhex("926c 9047"))
        check(b, 0x900F4798, bytes.fromhex("496c 8847"))
        self.assertEqual(word(b, 0x9151B62C + 0x48), 0x9002A6B7)
        self.assertEqual(word(b, 0x9151B62C + 0x44), 0x9002A62D)
        self.assertEqual(bl(b, 0x900F47B0), 0x90031D90)
        check(b, 0x90031DB0, bytes.fromhex("e069 3246 0168 4b6b 2946 9847"))
        self.assertEqual(word(b, 0x91532900 + 0x34), 0x90024E59)
        self.assertEqual(self.branch(0x90024E5A), 0x90024E4E)
        self.assertEqual(self.literal(0x90024E52, 1) + 4, 0x10020105)
        self.assertEqual(self.branch(0x90024E56), 0x90024DE2)

    def test_created_view_at_position_zero_connects_to_foreground_slot(self):
        b = self.b
        self.assertEqual(bl(b, 0x90031B2A), 0x90031A14)
        self.assertEqual(bl(b, 0x90031A1C), 0x900319EA)
        check(b, 0x900319F6, bytes.fromhex("416b 3046 8847 2060"))
        self.assertEqual(word(b, 0x9151B62C + 0x34), 0x9002A2AB)
        self.assertEqual(bl(b, 0x9002A2C4), 0x9003342C)
        self.rtti(self.literal(0x90033434, 1), "CMENUViewCreator")
        self.assertEqual(half(b, 0x90031A64), 0x61A0)
        check(b, 0x90031A78, bytes.fromhex("0099 0346 a069 3246"))
        self.assertEqual(bl(b, 0x90031A80), 0x9003FEC8)
        self.assertEqual(half(b, 0x9003FEC8), 0xC00E)
        self.assertEqual(bl(b, 0x900400BC), 0x9003FFD8)
        self.assertEqual(bl(b, 0x90040002), 0x90130B3C)
        check(b, 0x90130B3C, bytes.fromhex("c0e90112"))
        check(b, 0x9004013C, bytes.fromhex("0498 0021 6a46"))
        self.assertEqual(bl(b, 0x90040142), 0x9011B7C4)
        self.assertEqual(word(b, self.literal(0x90130B1C, 2) + 8), 0x90130B43)
        check(b, 0x90130B42, bytes.fromhex("4268 4a60 8068 8860"))
        self.assertEqual(bl(b, 0x9002A6B0), 0x900328F0)
        self.assertEqual(bl(b, 0x900328FC), 0x90031E60)
        self.assertEqual(bl(b, 0x90031E62), 0x90031E48)
        self.assertEqual(bl(b, 0x90031E4C), 0x9003FF50)
        self.assertEqual(bl(b, 0x9003FF68), 0x9011B838)
        self.assertEqual(half(b, 0x9003FF62), 0x2100)
        self.assertEqual(half(b, 0x9003FF7C), 0x6880)
        check(b, 0x90031E50, bytes.fromhex("0028 04d0 0168 4969"))
        check(b, 0x90031E66, bytes.fromhex("4ff07040 10bd"))
        top = self.literal(0x900760F6, 5)
        self.rtti(top, "CMENUTopMenuView")
        self.assertEqual(word(b, top + 0x14), 0x900766C1)
        self.assertEqual(bl(b, 0x900766C8), 0x90255E56)

    def test_request_mode_zero_omits_stbl_from_other_app_list(self):
        b = self.b
        check(b, 0x90324972, bytes.fromhex("6178 2a46 6368"))
        self.assertEqual(self.branch(0x9032497C), 0x9032481E)
        self.assertEqual(bl(b, 0x90324848), 0x903247DE)
        check(b, 0x903247EA, bytes.fromhex("0c78 0021 24b1"))
        check(b, 0x903247FE, bytes.fromhex("56f83240 8442 02d0 43f82140"))
        check(b, 0x9032480C, bytes.fromhex("521c 042a f5d3"))
        src, dst, size = struct.unpack("<III", at(b, 0x903531F8, 12))
        off = self.literal(0x903247FA, 6) - dst
        self.assertTrue(0 <= off <= size - 32)
        ids = [word(b, src + off + 8*i) for i in range(4)]
        self.assertEqual(ids, [0x40000003, 0x40000005, 0x40000004, 0x40000009])
        self.assertNotIn(0x40000002, ids)
        check(b, 0x90023CD8, bytes.fromhex("c4e90005 a060 e060"))
        self.assertEqual(bl(b, 0x90023D04), 0x90023880)
        self.assertEqual(bl(b, 0x90023D44), 0x90023880)
        check(b, 0x90023D48, bytes.fromhex("58b1 4845 01d0 c4f8f050"))
        check(b, 0x90023C3C, bytes.fromhex("d4e93b01 0840"))
        self.assertEqual(bl(b, 0x90023C68), 0x90023B0C)
        self.assertEqual(bl(b, 0x90023C80), 0x900238D6)
        check(b, 0x90023B9A, bytes.fromhex("0523 0295 0021"))
        self.assertEqual(bl(b, 0x90023BA6), 0x90023826)
        check(b, 0x90023BB6, bytes.fromhex("8a69 0299 9047"))
        check(b, 0x90023BC8, bytes.fromhex("c4f8d800"))
        check(b, 0x90023960, bytes.fromhex("d4f8d810"))
        self.assertEqual(bl(b, 0x90023968), 0x90023880)
        self.assertEqual(half(b, 0x90023980), 0x2306)
        self.assertEqual(bl(b, 0x90023986), 0x90023826)
        check(b, 0x90023996, bytes.fromhex("ca69 0299 9047"))

    def test_previous_app_brackets_the_two_menu_sessions(self):
        b = self.b
        for n, thunk, pc, ctl, recv, reply, forward in (
            (6, 0x9002D686, 0x9002D670, 0x9002995F, 0x900F47C4, 0x90024E60, 0x90024986),
            (7, 0x9002D6B2, 0x9002D69C, 0x90029A67, 0x900F4812, 0x90024E6E, 0x900249C6),
        ):
            with self.subTest(ordinal=n):
                self.assertEqual(word(b, 0x9151D354 + n*4), thunk + 1)
                self.assertEqual(self.branch(thunk + 2), pc - 18)
                self.assertEqual(self.literal(pc, 1) + n - 1, 0x00020100 + n)
                self.assertEqual(half(b, pc+8), 0x1C09 | ((n-1) << 6))
                self.assertEqual(bl(b, pc+10), 0x9003848C)
                entry = 0x9003FDB0 + 2 * at(b, 0x9003FDB0 + n - 1, 1)[0]
                self.assertEqual(bl(b, entry+4), recv)
                self.assertEqual(word(b, 0x9151CB48 + 0x4C + (n-6)*4), ctl)
                self.assertEqual(word(b, 0x91532900 + 0x38 + (n-6)*4), reply+7)
                self.assertEqual(self.branch(reply+8), reply-4)
                self.assertEqual(self.literal(reply, 1) + n - 1, 0x10020100 + n)
                self.assertEqual(half(b, reply+2), 0x1C09 | ((n-1) << 6))
                self.assertEqual(self.branch(reply+4), 0x90024DE2)
                self.assertEqual(bl(b, forward), 0x90023BD6)
        self.assertEqual(bl(b, 0x900F4802), 0x90031D5C)
        self.assertEqual(half(b, 0x90031D74), 0x6B8B)
        self.assertEqual(half(b, 0x900F4852), 0x6BCB)
        self.assertEqual(self.literal(0x900246CC, 0), 0x10020106)
        self.assertEqual(self.literal(0x900246E2, 0) + 1, 0x10020107)
