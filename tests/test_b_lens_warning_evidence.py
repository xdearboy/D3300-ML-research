"""Decoder controls and exact selected-resource regression."""

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_lens_warning_evidence import decode_units, read_layout, verify


class LensWarningTests(unittest.TestCase):
    def test_compact_text_indexing(self):
        units = {0x12: ord("A"), 0x234: ord("Ж"), 0x2: 0xD83D, 0x3: 0xDCF7}
        self.assertEqual(decode_units(bytes.fromhex("12 82 34 02 03"), units.__getitem__), "AЖ📷")

    def test_text_truncation_and_locale_bounds(self):
        with self.assertRaisesRegex(ValueError, "truncated"):
            decode_units(bytes.fromhex("7f 80"), lambda _: 0)
        for index in (-1, 36):
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "table index"):
                read_layout(b"", index)

    def test_rejects_a_different_build(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"unverified")

    @unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE"), "requires authorized C1.02 B artifact")
    def test_translations_and_known_calls(self):
        actual = verify(Path(os.environ["D3300_B_FIRMWARE"]).read_bytes())
        self.assertEqual(actual, json.loads((ROOT / "reports/verified-lens-warning.json").read_text()))
        resources = {(item["language"], item["id"]): item for item in actual["captions"]}
        self.assertEqual(resources["en", 150]["text"], "Lens not attached")
        self.assertEqual(resources["ru", 150]["text"], "Объектив не присоединен")
        self.assertEqual(resources["en", 150]["payload"]["rom"], "0x90679961")
        self.assertEqual(resources["ru", 150]["payload"]["rom"], "0x9071F8F8")
        for lang in ("en", "ru"):
            for other in (149, 151, 217):
                self.assertNotEqual(resources[lang, 150]["utf8_sha256"], resources[lang, other]["utf8_sha256"])
        self.assertEqual(actual["info_table"]["excluded_ids"], [150, 217])
        self.assertCountEqual(
            [row["class"] for row in actual["verified_non_info_owners"]],
            ["CPLAYPlayingMovie", "CMENUPhotoCusPicDelView"],
        )


if __name__ == "__main__":
    unittest.main()
