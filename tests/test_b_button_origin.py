"""SHA-gated checks for the D3300 B-image button-origin boundary."""
import hashlib
import os
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from d3300_recon import thumb_branches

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


class BButtonOriginTest(unittest.TestCase):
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

    def test_shared_method_is_only_in_three_vtable_slots(self):
        slots = (0x91519FC4, 0x9151DD68, 0x9151DE74)
        observed = []
        for offset in range(0, len(self.image) - 3, 4):
            if struct.unpack_from("<I", self.image, offset)[0] == 0x901AA6FB:
                observed.append(BASE + offset)
        self.assertEqual(observed, list(slots))
        for slot, name in zip(slots, (b"14COPNOQueueBase", b"16COPNOCommandDial", b"16COPNOQueueButton")):
            rtti, = struct.unpack("<I", self.code(slot - 12, 4))
            label, = struct.unpack("<I", self.code(rtti + 4, 4))
            self.assertEqual(self.code(label, len(name) + 1), name + b"\0")

    def test_no_thumb2_branch_to_queue_button_slot_method(self):
        direct_targets = {
            BASE + pos for pos, target, _kind, _raw in thumb_branches(self.image)
            if target == 0x901AA6FA
        }
        self.assertEqual(direct_targets, set())
        # The callee consumes caller-owned bytes through R1/R7 and LDM.
        self.assertEqual(self.code(0x901AA6FA, 0x24), bytes.fromhex(
            "feb50446c0690f46067b2068826a20469047042e05460dd066b15db1"
            "97e807008de80700"))

    def test_example_local_record_and_ram_observer_handoff(self):
        self.assertEqual(self.code(0x9013D7BC, 0x24), bytes.fromhex(
            "0eb500203822009001900290adf8002011b10120019000e000200a490860"
            "68466cf0f0fe"))
        # The callback gateway loads global 0x101410D4, returns if it is null,
        # otherwise passes the original R0 as R1 to observer slot zero.
        self.assertEqual(self.code(0x901AA5C0, 0x12), bytes.fromhex(
            "01460448006810b102681268104702487047"))
        literal = struct.unpack("<I", self.code(0x901AA5D4, 4))[0]
        self.assertEqual(literal, 0x101410D4)
        self.assertEqual(self.code(0x90151EB6, 4), bytes.fromhex("10380ce7"))

    def test_observer_manager_dispatches_other_button_slots(self):
        # ProductManager selects its object and invokes slots +0x28/+0x2C,
        # which bounds this known ingress away from slot +0x08.
        self.assertEqual(self.code(0x90151D36, 0x20), bytes.fromhex(
            "51f8300001688a6a3946904780b1bdf80000616951f830000168ca6a39469047"))


if __name__ == "__main__":
    unittest.main()
