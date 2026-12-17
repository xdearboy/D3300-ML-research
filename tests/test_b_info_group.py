"""Cross the two INFO branches using one synthetic snapshot and the full stock group."""
import importlib.util
import os
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from d3300_info_table_evidence import SIZE
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_info_group import publish_group
from d3300_unicorn_info_property596 import (
    FIRST, STORAGE, VALUE, callback_pointer, constructors, normalize, read_key, row45,
)
from tests.test_b_info_lens_status import BANK, decode_snapshot, fetch, query, sample, scan


@unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                     "requires authorized C1.02 B artifact and Unicorn")
class JointGate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with Path(os.environ["D3300_B_FIRMWARE"]).open("rb") as stream:
            cls.data = stream.read(SIZE+1)
        exact_image(cls.data)

    def test_snapshot_to_row45(self):
        data = self.data
        pointer, obj, _, _ = constructors(data)
        cb = callback_pointer(data)
        selectors = {0: 0, 2: 1, 4: 3, 5: 4, 6: 5, 7: 6, 22: 8, 23: 9, 24: 10}
        allowed = []
        for bits in range(32):
            with self.subTest(bits=bits):
                snapshot = bytearray(sample(2))
                snapshot[0] = bits
                normalized, status = decode_snapshot(data, snapshot)
                self.assertEqual(struct.unpack_from("<I", normalized, 8)[0], selectors.get(bits, 0))
                self.assertEqual(struct.unpack_from("<I", normalized, 188)[0], 2)
                if bits not in selectors:
                    self.assertEqual(status, 0xF0000009)
                    continue  # Discard decoder-error inputs; a zero value alone is not valid evidence.
                self.assertEqual(status, 0xF0000000)
                bank = publish_group(data, normalized, snapshot=snapshot)
                raw = struct.unpack_from("<I", bank, VALUE-STORAGE)[0]
                prop = normalize(data, read_key(data, pointer, obj, raw)["output"])
                self.assertEqual(prop, FIRST+selectors[bits])
                self.assertEqual(fetch(data, struct.unpack_from("<I", bank, BANK-STORAGE)[0]), 2)
                index, reads = scan(data, bank)
                self.assertEqual((index, reads), (34, 39))
                # Isolate row 45 even for denied gates: supply the strongest possible row-44
                # result, not a claim that row 44 itself would run in those views.
                candidate = query(data, index)
                self.assertEqual(candidate, 0x7800005C)
                steps = row45(data, cb, cache=prop, status=candidate, language=15)
                self.assertEqual(steps, 536 if bits in (0, 24) else 68)
                # A second execution starts with no cached property and reads the actual bank.
                uncached = row45(data, cb, bank=bank, status=candidate, language=15)
                if bits in (0, 24):
                    self.assertEqual(uncached, 860 if bits == 0 else 930)
                    allowed.append(bits)
        self.assertEqual(allowed, [0, 24])

    def test_full_bank_with_nonzero_canary(self):
        # A transport canary, not a decoded sensor snapshot or claim of valid values.
        self.assertEqual(len(publish_group(self.data, b"\xFF"*316)), 4008)
