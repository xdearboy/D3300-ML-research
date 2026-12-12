"""Static D3300 C 1.02 menu activation and screen selection."""
import unittest

from tests.test_b_kr_transport import at, bl, check, half, stock, word
from tools.d3300_menu_routes import branch_target


class MenuActivation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = stock("D3300_FIRMWARE", "b860_102.bin")

    def test_system_resume_carries_the_two_word_request(self):
        b = self.b
        self.assertEqual(bl(b, 0x90328540), 0x90241522)
        self.assertEqual(bl(b, 0x9032854E), 0x9032D530)
        check(b, 0x90328552, bytes.fromhex("70b9"))
        check(b, 0x90328572, bytes.fromhex("8df81460"))
        self.assertEqual(bl(b, 0x90328594), 0x9032D512)
        check(b, 0x9032D504, bytes.fromhex("d5e90012 6068 c0e90812"))
        check(b, 0x9032D5A4, bytes.fromhex("d2e90801 cde90501 05a9 2046"))
        self.assertEqual(bl(b, 0x9032D5B0), 0x9032D4AC)
        self.assertEqual(bl(b, 0x9032D4E8), 0x90241502)
        self.assertEqual(word(b, 0x9145FA28), 0x40000003)

    def test_application_activation_is_not_the_screen_message(self):
        b = self.b
        self.assertEqual(bl(b, 0x90322630), 0x902416E8)
        check(b, 0x90322624, bytes.fromhex("d7e90001 cde90401"))
        self.assertEqual(word(b, 0x9032293C), 0x20030010)
        self.assertEqual(word(b, 0x9145E904), 0x20030010)
        self.assertEqual(word(b, 0x9145E910), 0x77)
        self.assertEqual(word(b, 0x9002D7DC), 0x00020101)
        self.assertEqual(bl(b, 0x9002D57C), 0x90031938)
        self.assertEqual(word(b, 0x9151B62C + 0x38), 0x9002A401)

    def test_param_one_selects_menu_or_guide(self):
        b = self.b
        check(b, 0x9002A412, bytes.fromhex("0f7b"))
        self.assertEqual(bl(b, 0x9002A430), 0x90033300)
        base = 0x9002A460
        self.assertEqual(base + 2 * at(b, base + 1, 1)[0], 0x9002A46A)
        self.assertEqual(half(b, 0x9002A46C), 0x2408)
        check(b, 0x9002A474, bytes.fromhex("40f21551"))
        check(b, 0x9002A47C, bytes.fromhex("0098 0128 0dd1"))
        check(b, 0x9002A488, bytes.fromhex("40f26514"))
        self.assertEqual(branch_target(0x9002A49E, half(b, 0x9002A49E)), 0x9002A586)
        check(b, 0x9002A5C4, bytes.fromhex("2146 5046"))
        self.assertEqual(bl(b, 0x9002A5C8), 0x90031B90)

    def test_empty_stack_path_and_top_menu_constructor(self):
        b = self.b
        check(b, 0x90031BA6, bytes.fromhex("0090 38b9"))
        self.assertEqual(bl(b, 0x90031BB2), 0x9004005E)
        self.assertEqual(bl(b, 0x900400BC), 0x9003FFD8)
        check(b, 0x9003FFF4, bytes.fromhex("ca68 4146 9047"))
        self.assertEqual(word(b, 0x9151DB70 + 0x0C), 0x900E5371)
        self.assertEqual(word(b, 0x9151DB70 + 0x10), 0x9003344F)

        base = 0x90033478
        self.assertEqual(base + word(b, base + 8 * 4), 0x90033B8A)
        check(b, 0x90033B96, bytes.fromhex("b0f5af7f 73d0"))
        self.assertEqual(bl(b, 0x90033BA0), 0x90076128)
        self.assertEqual(bl(b, 0x9007614A), 0x900760F0)
        check(b, 0x90076150, bytes.fromhex("c0f89810"))
        rtti = word(b, 0x9151D874 - 4)
        self.assertEqual(at(b, word(b, rtti + 4), 18), b"16CMENUTopMenuView")
