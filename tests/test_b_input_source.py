"""SHA-gated byte checks for the D3300 B-image input producer path."""
import hashlib
import os
from pathlib import Path
import struct
import unittest

BASE = 0x90020000
SHA256 = "c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"


def firmware() -> bytes:
    path = os.environ.get("D3300_FIRMWARE")
    if not path:
        raise unittest.SkipTest("set D3300_FIRMWARE to decoded b860_102.bin")
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise AssertionError("unexpected firmware SHA-256")
    return data


class BInputSourceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = firmware()

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "image"):
            del cls.image

    def code(self, address: int, length: int) -> bytes:
        offset = address - BASE
        return self.image[offset:offset + length]

    def test_queue_button_vtable_slots(self):
        # Slots +0x08, +0x28 and +0x2C, including stored Thumb bits.
        raw = self.code(0x9151DE74, 4) + self.code(0x9151DE94, 8)
        self.assertEqual(struct.unpack("<III", raw),
                         (0x901AA6FB, 0x9013DDBF, 0x9013DDCD))

    def test_slot_28_predicate_compares_object_and_input_word(self):
        self.assertEqual(self.code(0x9013DDBE, 0x0E),
                         bytes.fromhex("4268002049688a4200d001207047"))

    def test_producer_gate_copy_and_unconditional_slot_2c_call(self):
        producer = self.code(0x901AA6FA, 0x42)
        self.assertEqual(producer, bytes.fromhex(
            "feb50446c0690f46067b2068826a20469047042e05460dd066b15db1"
            "97e807008de807006946608aadf80200e06903f1d7fc054620683946"
            "c26a204690472846febd"))

    def test_queue_threshold_override_record_and_followup_call(self):
        # Complete instructions through the full copy-function call at 0x902AE13E.
        self.assertEqual(self.code(0x902AE0F0, 0x52), bytes.fromhex(
            "b6f6b1fd216811b1217981422bd36179814203d801204ff6ff762060"
            "2046fff7c0ff07001fd0"
            "a0680168496888470c2815d3adf80060688810226946adf802006868"
            "0190a8680290206903903846c6f73eed"))
        # BL 0x90164BE6 follows the completed 4-byte BLX to 0x90274BBC, then
        # compare against 0xF0000000 and select slot +0x10 on inequality.
        self.assertEqual(self.code(0x902AE142, 0x28), bytes.fromhex(
            "a1685046b6f64efd404506d0a068016809698847484604b05de7"
            "217b01200129f9d102212173f6e7"))

    def test_followup_routine_entry_instructions(self):
        self.assertEqual(self.code(0x90164BE6, 0x34), bytes.fromhex(
            "70b50446c0680d46a0b1a06801688a6c29469047a560284629688a6c"
            "00219047e068401ce0602868016f284688474ff0704070bd"))


if __name__ == "__main__":
    unittest.main()
