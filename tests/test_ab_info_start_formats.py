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
