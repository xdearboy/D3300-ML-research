"""Static D3300 B checks: Kr logical events, queue-button objects and masks."""
import unittest

from tests.test_b_kr_transport import bl, check, half, stock, word


class KrQueueMask(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = stock("D3300_FIRMWARE", "b860_102.bin")

    def test_registered_objects_and_masks(self):
        d = self.data
        for event, site, obj, mask in (
            (0x0C, 0x900FDE2A, 0x103E3CAC, 0x200),
            (0x16, 0x900FDEDC, 0x103E3DEC, 0x80000),
            (0x17, 0x900FDEEE, 0x103E3E0C, 0x100000),
        ):
            with self.subTest(event=hex(event)):
                op = half(d, site)
                self.assertEqual(op >> 8, 0x48)
                literal = ((site+4) & ~3) + 4*(op & 255)
                add = half(d, site+4)
                self.assertEqual(add >> 8, 0x30)
                self.assertEqual(word(d, literal) + (add & 255), obj)
                self.assertEqual(half(d, site+2), 0x2100 + event)
                self.assertEqual(bl(d, site+6), 0x9013DD94)
                slot = 0x916B5888 + 8*event
                self.assertEqual((word(d, slot), word(d, slot+4)), (obj, mask))
        check(d, 0x9013DD9C, bytes.fromhex("2149 0022 4ff0ff33 8260 c0e90013"))
        self.assertEqual(word(d, 0x9013DE24), 0x9151DE6C)
        self.assertEqual(word(d, 0x9151DE6C+0x28), 0x9013DDBF)
        self.assertEqual(word(d, 0x9151DE6C+0x2C), 0x9013DDCD)

    def test_mask_update_and_queue_snapshot(self):
        d = self.data
        self.assertEqual(word(d, 0x91524B04+0x34), 0x900FDBD3)
        check(d, 0x900FDBD2, bytes.fromhex("a1f13e00 1128 15d2"))
        check(d, 0x900FDC06, bytes.fromhex("1180 7047"))
        self.assertEqual(word(d, 0x91524B04+0x40), 0x900FDC13)
        check(d, 0x900FDC12, bytes.fromhex("4968 0020 0129 01d0 0329 00d1 0120 7047"))
        for site in (0x90151D92, 0x90151DCE):
            check(d, site, bytes.fromhex("bdf80020 0146 6369 0aebc200 1a58 4846"))
            self.assertEqual(bl(d, site+16), 0x902AE16A)
        check(d, 0x902AE16A, bytes.fromhex("0029 0169 01d0 1143 00e0 9143 0161 7047"))
        self.assertEqual(bl(d, 0x90151E06), 0x902AE0DA)
        check(d, 0x902AE138, bytes.fromhex("2069 0390"))
