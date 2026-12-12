"""Read-only comparison of stock D3300 MENU-candidate anchors."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import sys

BASE = 0x90020000
HASHES = (
    "f1007011d53f9679d8447ddc5d02c2b8ddc42b6a342c75427b15ead39d3d0149",
    "c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff",
)

def at(image, start, end):
    return image[start - BASE:end - BASE]

def target(image, table, index):
    return table + 2 * image[table - BASE + index]

def check(old, new):
    # The switch comparison and its record marshaller are identical here.
    for p, q in ((0x9019A98A, 0x9019B30E), (0x900FDBD2, 0x900FDC22),
                 (0x90252D9E, 0x90252E56), (0x90254DD4, 0x90255040)):
        assert at(old, p, q) == at(new, p, q), hex(p)
    for image in (old, new):
        aliases = [i for i in range(59) if target(image, 0x90252DAA, i)
                   == target(image, 0x90252DAA, 5)]
        assert aliases == [5]
        for table, entry, slot, method in (
            (0x90254E1C, 0x90254EEE, 0x164, 0x900778BA),
            (0x90254F64, 0x90255012, 0x1CC, 0x90255B60),
        ):
            assert target(image, table, 18) == entry
            assert unpack_from("<H", image, entry + 4 - BASE)[0] & 0xFFF == slot
            assert unpack_from("<I", image, 0x9151D874 + slot - BASE)[0] == method | 1
        assert unpack_from("<II", image, 0x916B5888 + 5 * 8 - BASE) == (0x103E3BBC, 0x10)
    helper = at(new, 0x902AE16A, 0x902AE17A)
    assert at(old, 0x902AE1D2, 0x902AE1E2) == helper
    assert old.count(helper) == new.count(helper) == 1

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: compare_menu_edges.py B101 B102")
    images = [Path(p).read_bytes() for p in sys.argv[1:]]
    if any(sha256(data).hexdigest() != h for data, h in zip(images, HASHES)):
        raise SystemExit("unexpected stock B image SHA-256")
    check(*images)
    print("Both versions: switch comparison, ID mapping, press/release slots, mask helper OK")
