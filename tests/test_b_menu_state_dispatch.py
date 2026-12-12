"""Static D3300 C 1.02 B: ordinary MENU request, SYSC port and state dispatch."""
import struct
import unittest

from tests.test_b_kr_transport import at, bl, check, half, stock, word
from tools.d3300_menu_routes import branch_target
from tools.d3300_recon import thumb_branches


class MenuStateDispatch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = stock("D3300_FIRMWARE", "b860_102.bin")

    def literal(self, pc, reg):
        op = half(self.b, pc)
        self.assertEqual(op >> 8, 0x48 | reg)
        return word(self.b, ((pc + 4) & ~3) + 4 * (op & 255))

    def target(self, pc, kind="b"):
        (branch,) = thumb_branches(at(self.b, pc, 4), base=pc)
        self.assertEqual(branch[2], f"t32_{kind}_candidate")
        return branch[1]

    def narrow(self, pc):
        return branch_target(pc, half(self.b, pc))

    def rtti(self, vt, name):
        p = word(self.b, word(self.b, vt - 4) + 4)
        expected = f"{len(name)}{name}".encode() + b"\0"
        self.assertEqual(at(self.b, p, len(expected)), expected)

    def test_change_mode_links_to_object_three_secondary_interface(self):
        b = self.b
        self.assertEqual(word(b, 0x9151D23C + 0x14), 0x9032614F)
        self.assertEqual(bl(b, 0x90326152), 0x902415A0)
        self.assertEqual(half(b, 0x902415A0), 0x2003)
        self.assertEqual(self.target(0x902415A2), 0x90320B7E)
        self.assertEqual(half(b, 0x9032615A), 0x3020)
        self.assertEqual(self.target(0x9032615C), 0x9024151E)
        self.assertEqual(self.target(0x9024151E), 0x903239F4)
        self.assertEqual(bl(b, 0x903239F8), 0x900ECE8A)
        self.assertEqual(bl(b, 0x9025B38C), 0x900ECE8A)
        self.rtti(0x9151B07C, "CJAPFChangeMode")
        self.assertEqual(struct.unpack("<II", at(b, 0x9151B07C, 8)), (0x900ECE8F, 0x900ECE93))
        check(b, 0x900ECE8E, bytes.fromhex("4160 7047 4068 7047"))
        check(b, 0x90321BF0, bytes.fromhex("01f59072"))
        check(b, 0x90321C10, bytes.fromhex("0160 00f12001 a1e8fc50"))
        self.assertEqual(word(b, self.literal(0x90321BEE, 1) + 0x120), 0x9032263F)
        self.assertEqual(half(b, 0x9032263E), 0x3820)
        self.assertEqual(self.narrow(0x90322640), 0x90322534)
        self.assertEqual(self.literal(0x903225A4, 5), 0x20030010)
        self.assertEqual(bl(b, 0x903225A6), 0x9032D530)
        check(b, 0x90322624, bytes.fromhex("d7e90001 cde90401 6946"))
        self.assertEqual(self.literal(0x9032262E, 0), 0x1035C0C4)
        self.assertEqual(bl(b, 0x90322630), 0x902416E8)

    def test_control_main_binds_two_interfaces_of_one_port(self):
        b = self.b
        self.assertEqual(self.literal(0x9031F9C4, 0), 0x1035C0C4)
        self.assertEqual(bl(b, 0x9031F9C8), 0x90241786)
        self.assertEqual(self.literal(0x9031F9D4, 1), 0x10125778)
        self.assertEqual(self.literal(0x9002D7E8, 0), 0x10125778)
        check(b, 0x9031F9D6, bytes.fromhex("0148 0860"))
        self.assertEqual(self.literal(0x90022700, 0), 0x102FD540)
        self.assertEqual(bl(b, 0x90022702), 0x90024ED4)
        control = self.literal(0x90024EDC, 1)
        self.rtti(control, "CSYSCControlMain")
        self.assertEqual(bl(b, 0x90021380), 0x90022722)
        check(b, 0x90021384, bytes.fromhex("0168 8a68 2946 9047"))
        self.assertEqual(word(b, control + 8), 0x90024F2D)
        self.assertEqual(bl(b, 0x90024F3E), 0x9002D7E8)
        check(b, 0x90024F42, bytes.fromhex("211d 2064 04f11400 0446"))
        self.assertEqual(bl(b, 0x90024F4C), 0x9011BC48)
        check(b, 0x9011BC5C, bytes.fromhex("04f11400 1834 c5e90204"))
        task = control + 0x20
        self.assertEqual(word(b, task + 8), 0x9015B251)
        self.assertEqual(word(b, task + 0x1C), 0x90024FCB)
        self.assertEqual(self.narrow(0x90024FCC), 0x90024FAE)
        self.assertEqual(word(b, control + 0x0C), 0x90024FAB)
        check(b, 0x90024FAA, bytes.fromhex("c068 7047"))
        check(b, 0x90024FBC, bytes.fromhex("d4e91002 0368 1b68"))
        main = self.literal(0x9024178E, 1)
        self.rtti(main, "CSYSCMain")
        self.assertEqual(word(b, main), 0x90241635)
        check(b, 0x9024163C, bytes.fromhex("c0e90d12"))
        self.assertEqual(word(b, task + 0x10), 0x90024FDD)
        self.assertEqual(self.narrow(0x90024FDE), 0x90024FCE)
        check(b, 0x90024FD0, bytes.fromhex("006c 0268 5268 9047"))
        self.assertEqual(word(b, main + 4), 0x902416A7)

    def test_port_preserves_both_request_words(self):
        b = self.b
        self.assertEqual(bl(b, 0x90024EE8), 0x9011BBF0)
        self.assertEqual(bl(b, 0x9011BBFC), 0x9027457C)
        port = self.literal(0x9027457C, 2)
        self.rtti(port, "CJAFFMessageComPort")
        check(b, 0x90274580, bytes.fromhex("02f12803 0260 c0e90131"))
        self.assertEqual(struct.unpack("<III", at(b, port, 12)),
                         (0x90274631, 0x9027469D, 0x9027466F))
        check(b, 0x90241708, bytes.fromhex("0098 2022 3946"))
        self.assertEqual(self.target(0x9024170E, "blx"), 0x90274B08)
        check(b, 0x90241718, bytes.fromhex("8b68 0121 9847"))
        check(b, 0x90274676, bytes.fromhex("42f8081c"))
        check(b, 0x90241726, bytes.fromhex("4a68 0099 9047"))
        check(b, 0x902746A6, bytes.fromhex("8068 0c39"))
        self.assertEqual(self.target(0x902746AA, "blx"), 0x90225E2C)
        self.assertEqual(word(b, port + 0x28 + 4), 0x902746FB)
        self.assertEqual(half(b, 0x902746FA), 0x1F00)
        self.assertEqual(self.narrow(0x902746FC), 0x902746BC)
        check(b, 0x902746CC, bytes.fromhex("8068 6946"))
        self.assertEqual(self.target(0x902746D0, "blx"), 0x90225E24)
        check(b, 0x902746EA, bytes.fromhex("0098 0c30 0090 2860"))
        check(b, 0x9015B27A, bytes.fromhex("0099 0269 2046 9047"))
        check(b, 0x902416C8, bytes.fromhex("2022 2946 06f11000"))
        self.assertEqual(self.target(0x902416D0, "blx"), 0x90274B08)
        self.assertEqual(bl(b, 0x902416D8), 0x9024165A)

    def test_event_routes_to_one_manager_and_one_state_slot(self):
        b = self.b
        self.assertEqual(bl(b, 0x902416B2), 0x903207B8)
        source = self.literal(0x903207BA, 1) + 16
        msg, _, fn, event = struct.unpack("<4I", at(b, source, 16))
        self.assertEqual((msg, fn, event), (0x20030010, 0, 0x77))
        self.assertEqual(bl(b, 0x90241666), 0x90320802)
        self.assertLess(event, word(b, self.literal(0x90320802, 1)))
        row = self.literal(0x9032080A, 1) + 16 * event
        self.assertEqual(word(b, row), event)
        self.assertEqual(at(b, row + 8, 7), bytes((3, 0, 0, 0, 0, 0, 7)))
        self.assertEqual(bl(b, 0x90241676), 0x90320B7E)
        check(b, 0x9024167A, bytes.fromhex("0168 8a68 3146 9047"))
        obj = self.literal(0x90320B86, 1) + 3 * 12
        self.assertEqual(word(b, obj), 3)
        src, dst, size = struct.unpack("<III", at(b, 0x903531F8, 12))
        off = word(b, obj + 8) - dst
        self.assertTrue(0 <= off <= size - 4)
        self.assertEqual(word(b, src + off), 0x103DBFD8)
        self.assertEqual(self.literal(0x90320BCC, 0), 0x103DBFD8)
        self.assertEqual(bl(b, 0x90320BCE), 0x90321BE4)
        manager = self.literal(0x90321BEE, 1)
        self.rtti(manager, "CSYSCAppManager")
        self.assertEqual(word(b, manager + 8), 0x90321F19)
        table = self.literal(0x90321F18, 3)
        self.assertEqual(half(b, 0x90321F3E), 0x2A68)
        rows = list(struct.iter_unpack("<B3xII", at(b, table, 104 * 12)))
        self.assertEqual([r for r in rows if r[0] == event], [(0x77, 0x14C, 1)])
        self.assertEqual(rows[62], (0x78, 0x150, 1))
        check(b, 0x90321F4E, bytes.fromhex("d0f87802 cb07 00eb6100 01d0 0168 8a58 9047"))

    def test_state_matrix_and_request_address(self):
        b = self.b
        states = (
            (0x90321C1E, "Initial", 0x9033285D),
            (0x90321C28, "Starting", 0x90328FF1),
            (0x90321C32, "Run", 0x90328BEF),
            (0x90321C3C, "Stopping", 0x9033285D),
            (0x90321C46, "Suspend", 0x9033285D),
            (0x90321C50, "LVPreDisplay", 0x9033285D),
            (0x90321C5A, "LVDisplay", 0x90327E03),
        )
        for sid, (caller, name, handler) in enumerate(states, 1):
            with self.subTest(state=name):
                ctor = bl(b, caller)
                self.assertEqual(half(b, ctor + 2), 0x2200 | sid)
                vt = self.literal(ctor + 10, 1)
                self.rtti(vt, f"CSYSCApp{name}State")
                self.assertEqual(word(b, vt + 0x14C), handler)
                self.assertNotEqual(word(b, vt + 0x150), handler)
        payload = self.literal(0x9032262E, 0) + 0x10 + 0x10
        for pc, inc in ((0x90328BEE, 0x10), (0x90327E02, 0x20)):
            self.assertEqual(half(b, pc + 2), 0x3100 | inc)
            self.assertEqual(self.literal(pc, 1) + inc, payload)
        self.assertEqual(payload, 0x1035C0E4)
        self.assertEqual(self.narrow(0x90328BF2), 0x903287AA)
        self.assertEqual(self.narrow(0x903287AA), 0x9032878A)
        self.assertEqual(self.narrow(0x90327E06), 0x90327DE2)
        for entry, pc in ((0x9032878A, 0x90328794), (0x90327DE2, 0x90327DE8)):
            self.assertEqual(half(b, entry + 4), 0x6980)
            self.assertEqual(bl(b, pc), 0x9032D4AC)
        for pc in (0x903287A2, 0x90327DFA):
            check(b, pc - 4, bytes.fromhex("00f18c01"))
            self.assertEqual(bl(b, pc), 0x90321FF8)
        self.assertEqual(self.literal(0x9033285C, 0), payload)
        self.assertEqual(half(b, 0x9033285E), 0x6840)
        self.assertEqual(self.target(0x90332860), 0x90241506)

    def test_starting_state_stages_the_pair_for_run_entry(self):
        b = self.b
        payload = self.literal(0x9032262E, 0) + 0x10 + 0x10
        self.assertEqual(self.narrow(0x90328FF0), 0x90328FBA)
        self.assertEqual(self.literal(0x90328FBE, 4) + 32, payload)
        self.assertEqual(half(b, 0x90328FC6), 0x3420)
        check(b, 0x90328FD0, bytes.fromhex("0120 2c22 0090 8df80400"))
        check(b, 0x90328FDA, bytes.fromhex("d4e90001 cde90701 6946 2869 3c30"))
        self.assertEqual(self.target(0x90328FE8, "blx"), 0x90274B08)
        check(b, 0x90328F68, bytes.fromhex("6068 00f1d801"))
        self.assertEqual(bl(b, 0x90328F6E), 0x90321FF8)
        check(b, 0x9032200E, bytes.fromhex("c6f87842 2046 2168 8a68"))
        self.assertEqual(word(b, 0x9151EB44 + 8), 0x90328921)
        check(b, 0x90328930, bytes.fromhex("2169 2c22 6846 0d46 3c31"))
        self.assertEqual(self.target(0x9032893A, "blx"), 0x90274B08)
        check(b, 0x903289DE, bytes.fromhex("0098 b8b1 9df80400 0128 02d0"))
        check(b, 0x903289F0, bytes.fromhex("9df81c00 0e28 19d2 0428 06d0 0528 18d0"))
        check(b, 0x90328A00, bytes.fromhex("07a9 2046"))
        self.assertEqual(bl(b, 0x90328A04), 0x903287AA)

    def test_sender_guards_and_non_menu_type_on_same_channel(self):
        b = self.b
        for vt in (0x91516850, 0x91519194):
            self.assertEqual(word(b, vt + 0xA0), 0x9025B337)
            self.assertEqual(word(b, vt + 0xA4), 0x9025B3DB)
        check(b, 0x9025B348, bytes.fromhex("0120 0021 8df80000 8df80110"))
        self.assertEqual(bl(b, 0x9025B354), 0x901007EC)
        self.assertEqual(self.narrow(0x90100814), 0x901007DC)
        self.rtti(self.literal(0x901007E2, 1), "CPLAYActivateParam")
        self.assertEqual(at(b, 0x9025B362, 12), at(b, 0x9025B3B4, 12))
        cases = [half(b, pc) for pc in range(0x90322584, 0x903225A0, 4)]
        self.assertEqual(cases, [0x2900 | t for t in (7, 6, 8, 12, 13, 4, 5)])
        self.assertEqual(struct.unpack("<4I", at(b, 0x9145FA24, 16)),
                         (0, 0x40000003, 1, 0x40000005))
        table = self.literal(0x9032D536, 6)
        self.assertEqual(list(struct.iter_unpack("<II", at(b, table, 24))),
                         [(0x9032D7BF, 0), (0x9032D7D1, 0), (0x9032D7E7, 0)])
        self.assertEqual(bl(b, 0x9032D7C2), 0x9032A7D0)
        check(b, 0x9032A7D0, bytes.fromhex("4068 0128 00d0 0020 7047"))
        check(b, 0x9032D7D2, bytes.fromhex("90f86800 0228 03d0 0328 01d0"))
        self.assertEqual(bl(b, 0x9032D7EA), 0x902415A6)
        lv = self.literal(0x903251DC, 5)
        self.rtti(lv, "CSYSCLiveViewManager")
        self.assertEqual(word(b, lv + 0x60), 0x903255CF)
        check(b, 0x903255D6, bytes.fromhex("0429 01d0 0629 00d1 0120"))
        self.rtti(self.literal(0x9032A1A2, 1), "CSYSCLiveViewSuspendingState")
        self.rtti(self.literal(0x90329A9E, 1), "CSYSCLiveViewResumingState")

    def test_start_controller_and_same_app_rejection(self):
        b = self.b
        self.assertEqual(bl(b, 0x90321C92), 0x9032D374)
        check(b, 0x90321D86, bytes.fromhex("08f58260"))
        self.assertEqual(half(b, 0x90321DA2), 0x9006)
        for pc in (0x90321DE2, 0x90321E0A):
            self.assertEqual(bl(b, pc), 0x90350AD0)
        check(b, 0x90350AD8, bytes.fromhex("8a68 8261"))
        self.rtti(self.literal(0x9032D374, 3), "CSYSCAppStartController")
        self.assertEqual(bl(b, 0x9032D4BE), 0x9024150E)
        self.assertEqual(self.target(0x9024150E), 0x9032492C)
        self.assertEqual(bl(b, 0x9032D4E8), 0x90241502)
        self.assertEqual(self.target(0x90241502), 0x90324956)
        self.assertEqual(bl(b, 0x9032495E), 0x9032492C)
        check(b, 0x90324964, bytes.fromhex("a842 04d1 6068"))
        self.assertEqual(bl(b, 0x9032496A), 0x903247D2)
        self.assertEqual(self.narrow(0x9032497C), 0x9032481E)
