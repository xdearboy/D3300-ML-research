import os
import unittest
from pathlib import Path

from tools.d3300_info_table_evidence import BASE, copied_address, thumb_blx_imm, verify


class TableEvidenceTests(unittest.TestCase):
    def test_exact_span_only(self):
        self.assertEqual(copied_address(0x9000, 0x1000, 0x100, 0x1020, 0xE0), 0x9020)
        for address, count in ((0x0FFF, 1), (0x10FF, 2), (0x1100, 1), (0x1020, 0)):
            with self.subTest(address=address, count=count), self.assertRaises(ValueError):
                copied_address(0x9000, 0x1000, 0x100, address, count)

    def test_thumb_blx_aligns_pc(self):
        # A32 entry at aligned PC+0, with instruction starting at a halfword boundary.
        self.assertEqual(thumb_blx_imm(bytes.fromhex("0000 00f0 00e8"), BASE + 2), BASE + 4)
        with self.assertRaises(ValueError):
            thumb_blx_imm(bytes.fromhex("0000 00f0 00f8"), BASE + 2)

    def test_unrecognized_input_rejected(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"not decoded B firmware")

    @unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE"), "requires authorized C1.02 B artifact")
    def test_exact_stock_artifact(self):
        ledger = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        self.assertEqual(ledger["backing"]["rom"], "0x91691AEC")
        self.assertEqual(ledger["backing"]["file_offset"], "0x01671AEC")
        self.assertEqual(ledger["covering_service_copy"]["dst"], "0x1003CD60")
        self.assertEqual(ledger["reset_copy_overlap"], [])
        self.assertEqual(len(ledger["backing"]["same_content_rom"]), 9)


if __name__ == "__main__":
    unittest.main()
